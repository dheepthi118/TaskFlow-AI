"""LangGraph agent workflow.

User Input -> Intent Detection -> Context Retrieval -> Planning ->
Tool Selection -> Tool Execution -> Validation (with one retry) ->
Approval Check -> Response.

In mock mode, "intent detection" and "planning" are the deterministic
rule-based NLU in nlu.py, so the whole pipeline runs with no external
API. With a configured provider, the planner node asks the LLM to choose
tools from the registry schemas and parses its function calls.
"""
import logging
from datetime import datetime, timedelta, timezone
from functools import partial

from sqlalchemy.orm import Session

from app.agents import nlu
from app.agents.llm import LLMError, get_llm, SYSTEM_PROMPT
from app.agents.state import AgentState
from app.memory import long_term, short_term
from app.models import User, UserPreference
from app.tools.registry import execute_tool, list_tool_schemas

logger = logging.getLogger("taskflow.agent")

MAX_TOOL_ROUNDS = 3


# ---------------------------------------------------------------- nodes
def node_intent(state: AgentState, llm) -> AgentState:
    intent = nlu.detect_intent(state["text"])
    entities = {
        "duration": nlu.extract_duration(state["text"]),
        "datetime": nlu.extract_datetime(state["text"]),
        "priority": nlu.extract_priority(state["text"]),
        "title": nlu.clean_title(state["text"]),
        "item_count": nlu.count_items(state["text"]),
    }
    return {**state, "intent": intent, "entities": entities}


def node_context(db: Session, user: User) -> None:
    """Context is loaded in run_agent before graph execution (state stays JSON-serialisable)."""


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def node_plan_mock(state: AgentState, db: Session, user: User) -> AgentState:
    """Deterministic plan from intent + entities."""
    intent = state["intent"]
    e = state["entities"]
    text = state["text"].lower()
    plan: list[dict] = []

    if intent == "create_task":
        count = e["item_count"] or 1
        base_title = e["title"]
        dl = e["datetime"]
        if dl is None and "this week" in text:
            dl = datetime.now(timezone.utc) + timedelta(days=5)
        for i in range(max(count, 1)):
            title = base_title if count == 1 else f"{base_title} (part {i + 1})"
            args = {
                "title": title,
                "priority": e["priority"],
                "deadline": _iso(dl),
            }
            if e["duration"]:
                args["estimated_minutes"] = e["duration"] if count == 1 else max(30, e["duration"] // count)
            plan.append({"tool": "create_task", "args": args})
        if "remind me" in text and dl:
            plan.append({"tool": "create_reminder", "args": {
                "title": f"Reminder: {base_title}",
                "remind_at": _iso(max(dl - timedelta(hours=2), datetime.now(timezone.utc) + timedelta(minutes=10))),
                "kind": "task",
            }})

    elif intent == "update_task":
        plan.append({"tool": "get_tasks", "args": {"suggest_next": True}})

    elif intent == "delete_task":
        plan.append({"tool": "get_tasks", "args": {}})

    elif intent == "list_tasks":
        args: dict = {}
        if "overdue" in text:
            args["overdue"] = True
        if "pending" in text or "complete first" not in text:
            args["status"] = "pending"
        plan.append({"tool": "get_tasks", "args": {**args, "suggest_next": True}})

    elif intent == "next_task":
        plan.append({"tool": "get_tasks", "args": {"suggest_next": True}})

    elif intent == "plan_day":
        plan.append({"tool": "generate_daily_plan", "args": {}})

    elif intent == "calendar_create":
        when = e["datetime"] or datetime.now(timezone.utc) + timedelta(days=1)
        duration = e["duration"] or 60
        import re as _re
        m = _re.search(r"(?:for|of)\s+(.+)$", state["text"], _re.IGNORECASE)
        title = m.group(1).strip().rstrip(".!?") if m else e["title"]
        title = _re.sub(r"\s+(on|at|by|from)\s+\d.*$", "", title, flags=_re.IGNORECASE)
        plan.append({"tool": "create_calendar_event", "args": {
            "title": title or "Study session",
            "start_time": _iso(when),
            "end_time": _iso(when + timedelta(minutes=duration)),
            "event_type": "meeting" if "meeting" in text else "study",
        }})

    elif intent == "calendar_query":
        when = e["datetime"]
        if when is None:
            start = datetime.now(timezone.utc).replace(hour=0, minute=0)
            end = start + timedelta(days=1)
        else:
            start = when.replace(hour=0, minute=0)
            end = start + timedelta(days=1)
        plan.append({"tool": "get_calendar_events", "args": {"start": _iso(start), "end": _iso(end)}})

    elif intent == "conflict_check":
        when = e["datetime"] or datetime.now(timezone.utc) + timedelta(days=1)
        duration = e["duration"] or 60
        plan.append({"tool": "detect_schedule_conflicts", "args": {
            "start_time": _iso(when), "end_time": _iso(when + timedelta(minutes=duration)),
        }})

    elif intent == "draft_email":
        purpose = "internship" if "internship" in text else (
            "meeting_request" if "meeting" in text else (
                "follow_up" if "follow" in text else (
                    "reply" if "repl" in text else "custom")))
        plan.append({"tool": "create_email_draft", "args": {
            "purpose": purpose,
            "key_points": text[:600],
        }})

    elif intent == "summarise_notes":
        plan.append({"tool": "summarise_notes", "args": {"text": state["text"]}})

    elif intent == "extract_actions":
        plan.append({"tool": "extract_action_items", "args": {"text": state["text"], "create_tasks": False}})

    elif intent == "create_reminder":
        when = e["datetime"] or datetime.now(timezone.utc) + timedelta(hours=24)
        plan.append({"tool": "create_reminder", "args": {
            "title": e["title"],
            "remind_at": _iso(when),
            "kind": "deadline" if "deadline" in text else "custom",
        }})

    elif intent == "preferences":
        plan.append({"tool": "get_user_preferences", "args": {}})

    # long-term learning: detect preference statements
    if long_term.learn_preference(db, user, state["text"]):
        plan.append({"tool": "get_user_preferences", "args": {}})

    return {**state, "plan": plan}


def node_plan_llm(state: AgentState, db: Session, user: User, llm) -> AgentState:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT.format(today=datetime.now(timezone.utc).date().isoformat())},
        *state.get("history", []),
        {"role": "user", "content": state["text"]},
    ]
    context = (
        f"Known user memories:\n{state.get('long_term_memory', 'none')}\n"
        f"Current intent guess: {state['intent']}\n"
        f"Extracted entities: {state['entities']}\n"
        "Decide which tools to call (or none) to fulfil the user's request. "
        "For calendar changes use create_calendar_event (it will create an approval). "
        "For deletions use delete_task. Never invent tool names."
    )
    messages.append({"role": "system", "content": context})
    response = llm.chat(messages, tools=list_tool_schemas())
    plan = []
    for tc in response["tool_calls"]:
        plan.append({"tool": tc["name"], "args": tc["args"] or {}})
    state = {**state, "plan": plan, "llm_content": response.get("content", "")}
    return state


def node_execute(state: AgentState, db: Session, user: User) -> AgentState:
    executed: list[dict] = []
    approval = None
    for call in state.get("plan", []):
        name, args = call["tool"], call.get("args", {})
        result = execute_tool(db, user, name, args)
        record = {"tool": name, "args": args, "result": result}
        executed.append(record)
        if result.get("requires_approval"):
            approval = {
                "approval_id": result["pending_approval_id"],
                "message": result.get("message", ""),
                "tool": name,
            }
        if not result.get("ok"):
            logger.warning("Tool %s returned error: %s", name, result.get("error"))
    return {**state, "tool_calls": executed, "approval": approval}


def node_validate(state: AgentState) -> AgentState:
    """Check for failures; one retry pass is handled by the caller."""
    failures = [c for c in state.get("tool_calls", []) if not c["result"].get("ok")]
    if failures:
        return {**state, "error": "; ".join(
            f"{c['tool']}: {c['result'].get('error')}" for c in failures)}
    return {**state, "error": None}


def node_respond(state: AgentState, db: Session, user: User, llm) -> AgentState:
    reply = compose_reply(state)

    # If the rule-based composer produced nothing (e.g. smalltalk / general
    # questions) AND we have a real LLM, ask it directly.
    if not reply and state.get("mode") != "mock":
        try:
            from datetime import datetime, timezone
            today = datetime.now(timezone.utc).date().isoformat()
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT.format(today=today)},
                *state.get("history", []),
                {"role": "user", "content": state["text"]},
            ]
            if state.get("llm_content"):
                reply = state["llm_content"]
            else:
                llm_resp = llm.chat(messages)
                reply = llm_resp.get("content", "")
        except Exception as exc:
            logger.warning("LLM fallback response failed: %s", exc)
            reply = ""

    if not reply:
        if state.get("mode") == "mock":
            reply = (
                "I'm in mock mode (no LLM configured). I can handle tasks, "
                "planning, calendar, emails, notes and reminders with built-in rules. "
                "To enable full AI responses, set LLM_PROVIDER=ollama in backend/.env "
                "and run: ollama serve"
            )
        else:
            reply = "I didn't quite understand that. Could you rephrase it?"

    if state.get("mode") == "mock" and state.get("intent") not in ("smalltalk",):
        reply += "\n\n_(Mock mode: responses are rule-based; set LLM_PROVIDER=ollama for full AI reasoning.)_"
    return {**state, "reply": reply}


# ---------------------------------------------------------------- reply composition
def _deadline_str(result_tasks: list[dict]) -> str:
    return "\n".join(
        f"- {t['title']} ({t['priority']} priority, due {t['deadline'][:16] if t['deadline'] else 'no deadline'}"
        + (", OVERDUE" if t.get("overdue") else "") + ")"
        for t in result_tasks[:10]
    )


def compose_reply(state: AgentState) -> str:
    intent = state.get("intent", "smalltalk")
    calls = state.get("tool_calls", [])
    by_tool = {c["tool"]: c["result"] for c in calls if isinstance(c, dict)}

    if intent in ("list_tasks", "next_task") and "get_tasks" in by_tool:
        r = by_tool["get_tasks"]
        lines = [f"You have {r['count']} matching task(s):", _deadline_str(r["tasks"])]
        if r.get("overdueFlag") is None and any(t.get("overdue") for t in r["tasks"]):
            lines.append("Some tasks are overdue — I'd start with those.")
        if r.get("next_best"):
            nb = r["next_best"]
            lines.append(
                f"**Recommended next task:** {nb['title']} "
                f"({nb['priority']} priority, due {nb['deadline'][:16] if nb['deadline'] else 'no deadline'}).")
        return "\n".join(lines)

    if intent == "create_task" and "create_task" in by_tool:
        r = by_tool["create_task"]
        if r.get("ok"):
            return f"Created task **{r['title']}**" + (
                f" (deadline {r['deadline'][:16]})." if r.get("deadline") else ".")
        return "I couldn't create that task: " + str(r.get("error"))

    if intent == "plan_day" and "generate_daily_plan" in by_tool:
        r = by_tool["generate_daily_plan"]
        lines = [f"Here's your plan for {r['date']}:"]
        last_part = None
        for b in r["blocks"]:
            if b["part"] != last_part:
                lines.append(f"\n**{b['part'].upper()}**")
                last_part = b["part"]
            lines.append(f"- {b['start']}–{b['end']} · {b['title']} ({b['block_type']}) — {b['reason']}")
        if r.get("unscheduled"):
            lines.append("\nUnscheduled (not enough free time today): "
                         + ", ".join(u["title"] for u in r["unscheduled"]))
        for n in r.get("notes", []):
            lines.append(f"Note: {n}")
        return "\n".join(lines)

    if intent == "calendar_create" and "create_calendar_event" in by_tool:
        r = by_tool["create_calendar_event"]
        if r.get("requires_approval"):
            return r.get("message", "Proposed a calendar event — awaiting your approval.")
        if r.get("error") == "Scheduling conflict detected":
            clash = ", ".join(c["title"] for c in r.get("conflicts", []))
            return f"That time conflicts with **{clash}**. Want me to find another slot?"
        return "Couldn't create the event: " + str(r.get("error", ""))

    if intent == "calendar_query" and "get_calendar_events" in by_tool:
        r = by_tool["get_calendar_events"]
        if r["count"] == 0:
            return "You have no calendar events in that range."
        return "Your events:\n" + "\n".join(
            f"- {e['start_time'][5:16]} · {e['title']} ({e['event_type']})" for e in r["events"][:10])

    if intent == "conflict_check" and "detect_schedule_conflicts" in by_tool:
        r = by_tool["detect_schedule_conflicts"]
        if r["has_conflicts"]:
            return "Yes, there's a clash with: " + "; ".join(
                f"{c['title']} ({c['start'][11:16]}–{c['end'][11:16]})" for c in r["conflicts"])
        return "No conflicts at that time."

    if intent == "draft_email" and "create_email_draft" in by_tool:
        r = by_tool["create_email_draft"]
        if r.get("ok"):
            return (
                f"Draft saved (**{r['subject']}**):\n\n---\n{r['body']}\n---\n"
                "Sending requires your explicit approval, and no real email provider is configured "
                "(mock mode), so nothing can be sent.")
        return "Draft generation failed: " + str(r.get("error"))

    if intent == "summarise_notes" and "summarise_notes" in by_tool:
        r = by_tool["summarise_notes"]
        if r.get("ok"):
            parts = ["**Summary (extracted from your notes):**", r["summary"], "", "**Key points:**"]
            parts += [f"- {p}" for p in r["key_points"][:6]]
            if r.get("action_items"):
                parts.append("\n**Action items found:**")
                parts += [f"- {a}" for a in r["action_items"]]
            return "\n".join(parts)
        return "Summarisation failed: " + str(r.get("error"))

    if intent == "extract_actions" and "extract_action_items" in by_tool:
        r = by_tool["extract_action_items"]
        items = r.get("action_items", [])
        if items:
            return ("Action items extracted from your notes:\n"
                    + "\n".join(f"- {i}" for i in items)
                    + "\nWant me to create tasks for these? Say 'create tasks from those action items'.")
        return "I didn't find explicit action items in that text."

    if intent == "create_reminder" and "create_reminder" in by_tool:
        r = by_tool["create_reminder"]
        if r.get("ok"):
            return f"Reminder set for {r['remind_at'][:16].replace('T', ' ')}."
        return "Couldn't set the reminder: " + str(r.get("error"))

    if intent == "preferences" and "get_user_preferences" in by_tool:
        r = by_tool["get_user_preferences"]
        if r.get("preferences"):
            p = r["preferences"]
            return (f"Your saved preferences: work hours {p['work_start']}–{p['work_end']}, "
                    f"{p['preferred_meeting_minutes']}-minute meetings, {p['break_minutes']}-minute breaks, "
                    f"{'morning' if p['morning_person'] else 'evening'} focus, "
                    f"{p['study_goal_minutes_per_day']} min study/day.")
        return "You haven't set preferences yet. Tell me things like 'I work 9 to 6' or 'I prefer 15-minute breaks'."

    if intent in ("update_task", "delete_task"):
        # these tools gather info; the agent should tell the user what it found
        if "get_tasks" in by_tool:
            r = by_tool["get_tasks"]
            if r["count"] == 0:
                return "I couldn't find matching tasks. Could you give me the task title or ID?"
            items = "\n".join(f"- #{t['id']}: {t['title']} ({t['status']})" for t in r["tasks"][:5])
            return f"Which task do you mean?\n{items}"

    if state.get("error"):
        return "Something went wrong while executing that: " + state["error"]

    if state.get("llm_content"):
        return state["llm_content"]

    return ""


# ---------------------------------------------------------------- orchestration
def _build_nodes(db: Session, user: User, llm):
    """Bind db/user/llm into node callables."""
    def _intent(state: AgentState) -> AgentState:
        return node_intent(state, llm)

    def _plan(state: AgentState) -> AgentState:
        mode = getattr(llm, "provider", "mock")
        try:
            if mode == "mock":
                return node_plan_mock(state, db, user)
            planned = node_plan_llm(state, db, user, llm)
            if not planned.get("plan"):
                planned = node_plan_mock(state, db, user)
            return planned
        except LLMError as exc:
            logger.warning("LLM planning failed, falling back to rules: %s", exc)
            return node_plan_mock({**state, "mode": "mock"}, db, user)

    def _execute(state: AgentState) -> AgentState:
        return node_execute(state, db, user)

    def _respond(state: AgentState) -> AgentState:
        return node_respond(state, db, user, llm)
    return _intent, _plan, _execute, _respond


def _run_sequential(state: AgentState, db, user, llm) -> AgentState:
    _intent, _plan, _execute, _respond = _build_nodes(db, user, llm)
    state = _intent(state)
    state = _plan(state)
    state = _execute(state)
    state = node_validate(state)
    if state.get("error") and state.get("retries", 0) < 1:
        state = {**state, "retries": 1}
        state = _execute(state)
        state = node_validate(state)
    return _respond(state)


def run_agent(db: Session, user: User, text: str, conversation_id: int,
              history: list[dict], long_term_memory: str) -> AgentState:
    llm = get_llm()
    mode = getattr(llm, "provider", "mock")

    # Re-attach the user to this session (callers may pass a detached object).
    db_user = db.get(User, user.id)
    if db_user is None:
        db_user = user

    state: AgentState = {
        "user_id": db_user.id, "user_name": db_user.full_name, "text": text,
        "conversation_id": conversation_id, "history": history,
        "long_term_memory": long_term_memory, "mode": mode, "retries": 0,
    }

    try:
        from langgraph.graph import END, StateGraph
        _intent, _plan, _execute, _respond = _build_nodes(db, db_user, llm)

        def _retry(state: AgentState) -> AgentState:
            state["retries"] = state.get("retries", 0) + 1
            return state

        graph = StateGraph(AgentState)
        graph.add_node("detect_intent", _intent)
        graph.add_node("plan_tools", _plan)
        graph.add_node("run_tools", _execute)
        graph.add_node("check_results", node_validate)
        graph.add_node("mark_retry", _retry)
        graph.add_node("build_reply", _respond)

        graph.set_entry_point("detect_intent")
        graph.add_edge("detect_intent", "plan_tools")
        graph.add_edge("plan_tools", "run_tools")
        graph.add_edge("run_tools", "check_results")
        graph.add_conditional_edges(
            "check_results",
            lambda s: "mark_retry" if (s.get("error") and s.get("retries", 0) < 1) else "build_reply",
            {"mark_retry": "mark_retry", "build_reply": "build_reply"},
        )
        graph.add_edge("mark_retry", "run_tools")
        graph.add_edge("build_reply", END)

        app = graph.compile()
        result = app.invoke(state, config={"recursion_limit": 10})
        return result
    except ImportError:
        logger.info("langgraph not installed; using sequential fallback workflow")
        return _run_sequential(state, db, db_user, llm)
    except Exception:
        logger.exception("LangGraph execution failed; falling back to sequential workflow")
        return _run_sequential(state, db, db_user, llm)
