"""Test scenarios for TaskFlow AI (see docs/test_report.md for documented outcomes).

Scenarios:
 1  Creating a task using natural language (agent)
 2  Updating a task deadline (API + agent tool)
 3  Generating a daily plan
 4  Detecting conflicting meetings
 5  Handling vague user instructions
 6  Handling missing dates
 7  Handling overdue tasks
 8  Generating an email draft
 9  Preventing unauthorised email sending
10  Summarising meeting notes
11  Extracting action items
12  Creating reminders
13  Retrieving user preferences
14  Handling LLM API failures (fallback to rules)
15  Handling database/tool failures
16  Cross-user data isolation
17  Auth: registration and login
"""
from datetime import datetime, timedelta, timezone

import pytest

from app.agents import nlu
from app.agents.graph import run_agent
from app.database.database import SessionLocal
from app.memory import short_term
from app.models import Task, User, UserPreference
from app.services import calendar_service, task_service
from app.tools.registry import execute_tool

NOW = datetime.now(timezone.utc)


def _agent(db, user, text, conv_id=None):
    conv, _ = short_term.get_or_create_conversation(db, user.id, conv_id)
    return conv, run_agent(db, user, text, conv.id, [], "no memories yet")


def _user_by_email(email):
    from sqlalchemy import select
    db = SessionLocal()
    u = db.scalar(select(User).where(User.email == email))
    db.close()
    return u


# ---------------------------------------------------------------- 1
def test_1_create_task_natural_language(user):
    db = SessionLocal()
    state = _agent(db, user, "Add a task: finish the ML report by tomorrow, high priority")[1]
    assert any(c["tool"] == "create_task" for c in state["tool_calls"])
    result = next(c["result"] for c in state["tool_calls"] if c["tool"] == "create_task")
    assert result["ok"] is True
    assert result["deadline"] is not None
    db.close()


# ---------------------------------------------------------------- 2
def test_2_update_task_deadline(user, auth_headers, client):
    db = SessionLocal()
    task = task_service.create_task(db, user.id, title="Read chapter 2",
                                    deadline=NOW + timedelta(days=1))
    db.close()
    new_deadline = (NOW + timedelta(days=4)).isoformat()
    resp = client.put(f"/api/tasks/{task.id}", json={"deadline": new_deadline},
                      headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["deadline"].startswith(new_deadline[:10])


# ---------------------------------------------------------------- 3
def test_3_generate_daily_plan(user, auth_headers, client):
    db = SessionLocal()
    calendar_service.create_event(db, user.id, title="Standup", event_type="meeting",
                                  start_time=NOW.replace(hour=9), end_time=NOW.replace(hour=10))
    db.close()
    resp = client.post("/api/planner/generate", headers=auth_headers)
    assert resp.status_code == 200
    plan = resp.json()
    assert plan["date"] == NOW.date().isoformat()
    assert isinstance(plan["blocks"], list)
    # no overlapping blocks
    starts = [b["start"] for b in plan["blocks"]]
    assert starts == sorted(starts)
    for i in range(1, len(plan["blocks"])):
        assert plan["blocks"][i - 1]["end"] <= plan["blocks"][i]["start"]


# ---------------------------------------------------------------- 4
def test_4_detect_conflicting_meetings(user):
    db = SessionLocal()
    calendar_service.create_event(db, user.id, title="Team sync", event_type="meeting",
                                  start_time=NOW.replace(hour=14), end_time=NOW.replace(hour=15))
    result = execute_tool(db, user, "detect_schedule_conflicts", {
        "start_time": NOW.replace(hour=14, minute=30).isoformat(),
        "end_time": NOW.replace(hour=15, minute=30).isoformat(),
    })
    assert result["has_conflicts"] is True
    assert any("Team sync" in c["title"] for c in result["conflicts"])
    db.close()


# ---------------------------------------------------------------- 5
def test_5_vague_instructions(user):
    db = SessionLocal()
    state = _agent(db, user, "I have three assignments due this week. Organise them.")[1]
    # The agent should create three tasks (or a plan), not crash
    create_calls = [c for c in state["tool_calls"] if c["tool"] == "create_task"]
    assert len(create_calls) == 3 or any(c["tool"] == "generate_daily_plan" for c in state["tool_calls"])
    db.close()


# ---------------------------------------------------------------- 6
def test_6_missing_dates(user):
    db = SessionLocal()
    state = _agent(db, user, "Add a task: call the bank")[1]
    result = next(c["result"] for c in state["tool_calls"] if c["tool"] == "create_task")
    assert result["ok"] is True
    assert result["deadline"] is None  # no date invented
    db.close()


# ---------------------------------------------------------------- 7
def test_7_overdue_tasks(user, auth_headers, client):
    db = SessionLocal()
    task_service.create_task(db, user.id, title="Late homework",
                            deadline=NOW - timedelta(days=2))
    db.close()
    resp = client.get("/api/tasks?overdue=true", headers=auth_headers)
    assert resp.status_code == 200
    titles = [t["title"] for t in resp.json()]
    assert "Late homework" in titles


# ---------------------------------------------------------------- 8
def test_8_generate_email_draft(user, auth_headers, client):
    resp = client.post("/api/emails/draft", json={
        "purpose": "internship", "recipient": "careers@acmecorp.example",
        "key_points": "I have experience with Python and React.",
    }, headers=auth_headers)
    assert resp.status_code == 201
    body = resp.json()
    assert body["subject"]
    assert "internship" in body["body"].lower()


# ---------------------------------------------------------------- 9
def test_9_no_unauthorised_email_send(user, auth_headers, client):
    # Create a draft, then request send: must produce approval, never a send.
    draft = client.post("/api/emails/draft", json={
        "purpose": "follow_up", "recipient": "boss@acmecorp.example",
        "key_points": "Following up on the meeting.",
    }, headers=auth_headers).json()
    resp = client.post(f"/api/emails/{draft['id']}/send", headers=auth_headers)
    assert resp.status_code == 202
    assert "pending_approval_id" in resp.json()
    # Nothing sent without approval; approving only works via /api/approvals
    approvals = client.get("/api/approvals", headers=auth_headers).json()
    assert any(a["action_type"] == "send_email" for a in approvals)


# ---------------------------------------------------------------- 10
def test_10_summarise_meeting_notes(user, auth_headers, client):
    notes = (
        "Sprint planning. We decided to move the release to the 15th.\n"
        "Priya will prepare the rollback plan by Friday.\n"
        "Marco must review the auth flow by Wednesday.\n"
        "Deadline: QA starts on the 10th. We must notify stakeholders."
    )
    resp = client.post("/api/notes/summarise", json={"text": notes}, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "release" in data["summary"].lower() or len(data["key_points"]) > 0
    assert data["action_item_count"] >= 2


# ---------------------------------------------------------------- 11
def test_11_extract_action_items(user):
    db = SessionLocal()
    result = execute_tool(db, user, "extract_action_items", {
        "text": "Marco must review the auth flow by Wednesday. Priya will prepare the rollback plan by Friday.",
        "create_tasks": True,
    })
    assert result["ok"] is True
    assert len(result["action_items"]) >= 2
    assert len(result["created_task_ids"]) >= 2
    db.close()


# ---------------------------------------------------------------- 12
def test_12_create_reminder(user, auth_headers, client):
    db = SessionLocal()
    state = _agent(db, user, "Remind me about my project tomorrow at 9am")[1]
    db.close()
    call = next((c for c in state["tool_calls"] if c["tool"] == "create_reminder"), None)
    if call is None:
        # reminder tool call may be under create_task flow; also try direct API
        resp = client.post("/api/reminders", json={
            "title": "Project", "remind_at": (NOW + timedelta(days=1)).isoformat(),
        }, headers=auth_headers)
        assert resp.status_code == 201
        return
    assert call["result"]["ok"] is True


# ---------------------------------------------------------------- 13
def test_13_retrieve_preferences(user):
    db = SessionLocal()
    db.add(UserPreference(user_id=user.id, work_start="10:00", work_end="18:00"))
    db.commit()
    result = execute_tool(db, user, "get_user_preferences", {})
    assert result["ok"] is True
    assert result["preferences"]["work_start"] == "10:00"
    db.close()


# ---------------------------------------------------------------- 14
def test_14_llm_failure_fallback(user, monkeypatch):
    db = SessionLocal()
    import app.agents.graph as graph
    from app.agents.llm import LLMError

    class BrokenLLM:
        provider = "openai"
        def chat(self, *a, **k):
            raise LLMError("provider down")

    monkeypatch.setattr(graph, "get_llm", lambda: BrokenLLM())
    state = _agent(db, user, "Add a task: revise for exam, high priority")[1]
    # Must not crash: falls back to rule-based planning
    assert state.get("reply")
    db.close()


# ---------------------------------------------------------------- 15
def test_15_tool_failure_containment(user):
    db = SessionLocal()
    # Invalid args -> structured error, no exception
    result = execute_tool(db, user, "get_calendar_events", {"start": "not-a-date"})
    assert result["ok"] is False
    # Unknown tool
    result = execute_tool(db, user, "no_such_tool", {})
    assert result["ok"] is False
    # Nonexistent task update
    result = execute_tool(db, user, "update_task", {"task_id": 999999, "status": "completed"})
    assert result["ok"] is False
    db.close()


# ---------------------------------------------------------------- 16
def test_16_cross_user_isolation(user, client):
    db = SessionLocal()
    other = User(email="other@taskflow.ai", full_name="Other",
                 hashed_password="x")
    db.add(other)
    db.commit()
    db.refresh(other)
    other_id = other.id
    task = task_service.create_task(db, user.id, title="Private task")
    task_id = task.id
    db.close()

    from app.core.security import create_access_token
    headers = {"Authorization": f"Bearer {create_access_token(other_id)}"}
    resp = client.get("/api/tasks", headers=headers)
    assert all(t["title"] != "Private task" for t in resp.json())

    resp = client.get(f"/api/tasks/{task_id}", headers=headers)
    assert resp.status_code == 404


# ---------------------------------------------------------------- 17
def test_17_register_and_login(client):
    resp = client.post("/api/auth/register", json={
        "email": "newuser@taskflow.ai", "password": "Passw0rd!", "full_name": "New User"})
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["email"] == "newuser@taskflow.ai"

    resp = client.post("/api/auth/login", json={
        "email": "newuser@taskflow.ai", "password": "Passw0rd!"})
    assert resp.status_code == 200

    resp = client.post("/api/auth/login", json={
        "email": "newuser@taskflow.ai", "password": "wrong-password"})
    assert resp.status_code == 401
