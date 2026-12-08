"""Agent workflow coordinating local reasoning and public module tools."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .context_manager import ConversationMessage, load_context
from .planner import DailyPlanRequest, DailyPlanResponse, generate_daily_plan
from .prioritizer import TaskForPriority
from .task_decomposer import TaskDecompositionRequest, decompose_task
from .tool_selector import ToolCall, ToolSelection, select_tool


class ChatRequest(BaseModel):
    """Input shape matching the documented agent chat request."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    conversation_id: str | None = Field(default=None, alias="conversationId")
    message: str = Field(min_length=1)
    timezone: str = "UTC"


class AgentAction(BaseModel):
    """Outcome of a planner operation or a confirmed module tool call."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    module: str
    name: str
    status: Literal[
        "completed", "pending_approval", "unavailable", "invalid_request"
    ]
    result_id: str | None = Field(default=None, alias="resultId")


class ChatResponse(BaseModel):
    """Chat response using the documented camelCase envelope fields."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    conversation_id: str = Field(alias="conversationId")
    message_id: str = Field(alias="messageId")
    reply: str
    actions: list[AgentAction]
    approval_required: bool = Field(alias="approvalRequired")


ToolHandler = Callable[[BaseModel], Any]


@dataclass(frozen=True)
class ToolAdapter:
    """Injected adapter to an owning module's public service function."""

    module: str
    request_model: type[BaseModel]
    handler: ToolHandler


ToolRegistry = Mapping[str, ToolAdapter]

_TOOL_MODULES: dict[str, str] = {
    "list_tasks": "tasks",
    "create_task": "tasks",
    "update_task": "tasks",
    "delete_task": "tasks",
    "list_events": "calendar",
    "propose_event_change": "calendar",
    "create_draft": "email",
    "request_send": "email",
    "list_notes": "notes",
    "create_note": "notes",
    "update_note": "notes",
    "summarize_note": "notes",
    "get_preferences": "memory",
    "update_preferences": "memory",
    "list_reminders": "reminders",
    "create_reminder": "reminders",
}


def _result_mapping(result: Any) -> dict[str, Any]:
    if isinstance(result, BaseModel):
        return result.model_dump(mode="json", by_alias=True)
    if isinstance(result, Mapping):
        return dict(result)
    return {}


def _result_id(result: Any) -> str | None:
    data = _result_mapping(result)
    for key in ("resultId", "approvalId", "taskId", "noteId", "reminderId", "id"):
        value = data.get(key)
        if isinstance(value, str):
            return value
    return None


def _task_rows(result: Any) -> list[dict[str, Any]]:
    """Extract validated task records from the task-list service response."""
    if isinstance(result, BaseModel):
        data: Any = result.model_dump(mode="json", by_alias=True)
    elif isinstance(result, Mapping):
        data = dict(result)
    elif isinstance(result, Sequence) and not isinstance(result, (str, bytes)):
        data = result
    else:
        raise ValueError("The task-list tool returned an unsupported response.")

    if isinstance(data, Mapping) and "data" in data:
        data = data["data"]
    if isinstance(data, Mapping):
        if "tasks" in data:
            data = data["tasks"]
        elif "items" in data:
            data = data["items"]
        else:
            raise ValueError("The task-list tool response has no task collection.")
    if not isinstance(data, Sequence) or isinstance(data, (str, bytes)):
        raise ValueError("The task-list tool did not return a task list.")

    rows = []
    for row in data:
        if isinstance(row, BaseModel):
            row = row.model_dump(mode="json", by_alias=True)
        if not isinstance(row, Mapping):
            raise ValueError("The task-list tool returned an invalid task record.")
        candidate = {
            "taskId": row.get("taskId", row.get("id")),
            "title": row.get("title"),
            "description": row.get("description"),
            "priority": row.get("priority"),
            "urgency": row.get("urgency"),
            "importance": row.get("importance"),
            "dueAt": row.get("dueAt", row.get("due_at")),
            "dependsOn": row.get("dependsOn", []),
        }
        validated = TaskForPriority.model_validate(candidate)
        rows.append(validated.model_dump(by_alias=True, exclude_none=True))
    return rows


def _run_tools(
    calls: Sequence[ToolCall], tool_registry: ToolRegistry
) -> tuple[list[AgentAction], list[tuple[str, Any]]]:
    actions: list[AgentAction] = []
    results: list[tuple[str, Any]] = []
    for call in calls:
        adapter = tool_registry.get(call.name)
        if adapter is None:
            actions.append(
                AgentAction(
                    module=_TOOL_MODULES[call.name],
                    name=call.name,
                    status="unavailable",
                )
            )
            continue
        if adapter.module != _TOOL_MODULES[call.name]:
            raise ValueError(
                f"The {call.name} tool must be provided by "
                f"the {_TOOL_MODULES[call.name]} module."
            )

        try:
            tool_request = adapter.request_model.model_validate(call.arguments)
        except ValidationError:
            actions.append(
                AgentAction(
                    module=adapter.module,
                    name=call.name,
                    status="invalid_request",
                )
            )
            continue

        # A handler returning normally confirms its operation. Exceptions are
        # deliberately allowed to surface instead of being reported as success.
        result = adapter.handler(tool_request)
        result_data = _result_mapping(result)
        protected_proposal = call.name in {"request_send", "propose_event_change"}
        pending = protected_proposal or result_data.get("status") in {
            "pending",
            "pending_approval",
        }
        if protected_proposal and (
            result_data.get("status") not in {"pending", "pending_approval"}
            or _result_id(result) is None
        ):
            raise ValueError(
                f"The {call.name} module did not return a pending approval request."
            )
        actions.append(
            AgentAction(
                module=adapter.module,
                name=call.name,
                status="pending_approval" if pending else "completed",
                result_id=_result_id(result),
            )
        )
        results.append((call.name, result))
    return actions, results


def _format_plan(plan: DailyPlanResponse) -> str:
    lines = [
        f"Daily plan for {plan.date.isoformat()} ({plan.timezone}):",
        plan.summary,
    ]
    for item in plan.items:
        deadline = (
            f"; due {item.due_at.isoformat()}" if item.due_at is not None else ""
        )
        description = f" - {item.description}" if item.description else ""
        lines.append(
            f"{item.rank}. {item.title} [{item.priority}]{deadline}{description}"
        )
    lines.append("This is a proposal; no tasks were created or changed.")
    return "\n".join(lines)


def _format_decomposition(subtasks: Sequence[Any]) -> str:
    lines = ["I broke the goal into these proposed subtasks:"]
    for task in subtasks:
        dependencies = (
            f"; depends on {', '.join(task.depends_on)}" if task.depends_on else ""
        )
        lines.append(
            f"- {task.title} [{task.priority}]{dependencies}: {task.description}"
        )
    lines.append("These subtasks have not been added to your task list.")
    return "\n".join(lines)


def _response(
    request: ChatRequest,
    reply: str,
    actions: list[AgentAction],
    approval_required: bool,
) -> ChatResponse:
    return ChatResponse(
        conversationId=request.conversation_id or str(uuid4()),
        messageId=str(uuid4()),
        reply=reply,
        actions=actions,
        approvalRequired=approval_required,
    )


def handle_chat(
    request: ChatRequest,
    *,
    tool_registry: ToolRegistry | None = None,
    conversation_messages: Sequence[ConversationMessage | Mapping[str, Any]] = (),
    preferences: Mapping[str, Any] | None = None,
    llm_call: Callable[..., str] | None = None,
) -> ChatResponse:
    """Process a chat request without directly mutating protected systems."""
    if not isinstance(request, ChatRequest):
        request = ChatRequest.model_validate(request)

    registry = tool_registry or {}
    context = load_context(
        request.conversation_id,
        conversation_messages,
        timezone=request.timezone,
        preferences=preferences,
    )
    selection: ToolSelection = select_tool(
        request.message,
        context,
        available_tools=registry,
        llm_call=llm_call,
    )

    if selection.needs_clarification:
        return _response(
            request,
            selection.clarification_question or "Could you clarify your request?",
            [],
            False,
        )
    if selection.intent == "task_decomposition" and selection.calls:
        raise ValueError("Task decomposition must not execute module tools.")
    if selection.intent == "daily_plan" and any(
        call.name != "list_tasks" for call in selection.calls
    ):
        raise ValueError("Daily planning may only read tasks from module tools.")

    actions, tool_results = _run_tools(selection.calls, registry)
    approval_required = any(
        action.status == "pending_approval" for action in actions
    )

    if selection.intent == "task_decomposition":
        decomposition = decompose_task(
            TaskDecompositionRequest(
                goal=request.message,
                timezone=request.timezone,
            ),
            llm_call=llm_call,
        )
        actions.append(
            AgentAction(module="agent", name="decomposeTask", status="completed")
        )
        return _response(
            request,
            _format_decomposition(decomposition.subtasks),
            actions,
            approval_required,
        )

    if selection.intent == "daily_plan":
        failed_task_read = any(
            action.name == "list_tasks" and action.status != "completed"
            for action in actions
        )
        if failed_task_read:
            return _response(
                request,
                "I could not validate the task list, so I did not generate a plan.",
                actions,
                approval_required,
            )
        try:
            timezone_info = ZoneInfo(request.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone: {request.timezone}") from exc

        existing_tasks: list[dict[str, Any]] = []
        for tool_name, result in tool_results:
            if tool_name == "list_tasks":
                existing_tasks.extend(_task_rows(result))
        plan = generate_daily_plan(
            DailyPlanRequest(
                date=datetime.now(timezone_info).date(),
                timezone=request.timezone,
                goals=[request.message],
                existingTasks=existing_tasks,
            ),
            llm_call=llm_call,
        )
        actions.append(
            AgentAction(
                module="planner",
                name="generateDailyPlan",
                status="completed",
            )
        )
        return _response(request, _format_plan(plan), actions, approval_required)

    if actions:
        status_messages = []
        for action in actions:
            if action.status == "pending_approval":
                status_messages.append(
                    f"{action.name} was proposed and is awaiting your approval."
                )
            elif action.status == "completed":
                status_messages.append(
                    f"{action.name} was completed by the {action.module} module."
                )
            elif action.status == "invalid_request":
                status_messages.append(
                    f"{action.name} needs more valid details; no action was taken."
                )
            else:
                status_messages.append(
                    f"{action.module} is not connected; no action was taken."
                )
        reply = " ".join(status_messages)
    else:
        reply = (
            "I couldn't identify a supported action. Please clarify what you want "
            "to do."
        )
    return _response(request, reply, actions, approval_required)
