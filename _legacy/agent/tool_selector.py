"""Structured selection of documented module tools."""

from collections.abc import Callable, Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .context_manager import AgentContext, render_context
from .llm_service import generate_response, load_system_prompt, parse_structured_response

TOOL_NAMES = (
    "list_tasks",
    "create_task",
    "update_task",
    "delete_task",
    "list_events",
    "propose_event_change",
    "create_draft",
    "request_send",
    "list_notes",
    "create_note",
    "update_note",
    "summarize_note",
    "get_preferences",
    "update_preferences",
    "list_reminders",
    "create_reminder",
)

ToolName = Literal[
    "list_tasks",
    "create_task",
    "update_task",
    "delete_task",
    "list_events",
    "propose_event_change",
    "create_draft",
    "request_send",
    "list_notes",
    "create_note",
    "update_note",
    "summarize_note",
    "get_preferences",
    "update_preferences",
    "list_reminders",
    "create_reminder",
]

IntentName = Literal[
    "daily_plan",
    "task_decomposition",
    "task",
    "calendar",
    "email",
    "notes",
    "memory",
    "reminder",
    "conversation",
    "unknown",
]


class ToolCall(BaseModel):
    """A proposed call to a public service defined in the integration contract."""

    model_config = ConfigDict(extra="forbid")

    name: ToolName
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolSelection(BaseModel):
    """Validated intent and proposed public tool calls."""

    model_config = ConfigDict(extra="forbid")

    intent: IntentName
    calls: list[ToolCall] = Field(default_factory=list)
    reason: str
    needs_clarification: bool = False
    clarification_question: str | None = None

    @model_validator(mode="after")
    def validate_clarification(self) -> "ToolSelection":
        if self.needs_clarification:
            if not self.clarification_question:
                raise ValueError(
                    "A clarification question is required when clarification is needed."
                )
            if self.calls:
                raise ValueError(
                    "Do not propose tool calls while awaiting clarification."
                )
        return self

    @property
    def approval_required(self) -> bool:
        """Whether the selected public tool only proposes a protected action."""
        return any(
            call.name in {"request_send", "propose_event_change"}
            for call in self.calls
        )


def select_tool(
    user_message: str,
    context: AgentContext | None = None,
    *,
    available_tools: Mapping[str, Any] | None = None,
    llm_call: Callable[..., str] | None = None,
) -> ToolSelection:
    """Ask the local model for a constrained, validated tool selection.

    The result includes arguments, but the orchestrator must validate those
    arguments with the owning service's request model before invoking it.
    """
    if not user_message.strip():
        raise ValueError("user_message must not be empty.")

    tool_names = sorted(available_tools) if available_tools is not None else list(
        TOOL_NAMES
    )
    context_json = render_context(context) if context is not None else "{}"
    prompt = (
        "Classify the user's request and select zero or more tools from this exact "
        f"allowlist: {tool_names}.\n"
        "Return one JSON object with fields: intent, calls, reason, "
        "intent must be daily_plan, task_decomposition, task, calendar, email, "
        "notes, memory, reminder, conversation, or unknown. "
        "needs_clarification, clarification_question. Each call has name and "
        "arguments. Never invent missing values; ask a concise clarification when "
        "a required detail is missing. For email sending select request_send only; "
        "for calendar changes select propose_event_change only. Never claim these "
        "protected actions are already executed.\n"
        f"Bounded context: {context_json}\n"
        f"User request: {user_message}"
    )
    response = (llm_call or generate_response)(
        prompt, system_prompt=load_system_prompt()
    )
    selection = parse_structured_response(response, ToolSelection)

    allowed_by_intent: dict[str, set[str]] = {
        "daily_plan": {"list_tasks"},
        "task_decomposition": set(),
        "task": {"list_tasks", "create_task", "update_task", "delete_task"},
        "calendar": {"list_events", "propose_event_change"},
        "email": {"create_draft", "request_send"},
        "notes": {"list_notes", "create_note", "update_note", "summarize_note"},
        "memory": {"get_preferences", "update_preferences"},
        "reminder": {"list_reminders", "create_reminder"},
        "conversation": set(),
        "unknown": set(),
    }
    if any(
        call.name not in allowed_by_intent[selection.intent]
        for call in selection.calls
    ):
        raise ValueError("A selected tool is not allowed for the classified intent.")

    disallowed_calls = [
        call.name for call in selection.calls if call.name not in tool_names
    ]
    if disallowed_calls:
        raise ValueError("The model selected a tool outside the available allowlist.")
    return selection
