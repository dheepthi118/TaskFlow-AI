"""Focused tests for validated agent planning behavior."""

import json
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import BaseModel

from app.agent.context_manager import ConversationMessage, load_context
from app.agent.llm_service import (
    InvalidOllamaResponse,
    OllamaConnectionError,
    parse_structured_response,
    generate_response,
)
from app.agent.orchestrator import ChatRequest, ToolAdapter, handle_chat
from app.agent.planner import DailyPlanRequest, generate_daily_plan
from app.agent.prioritizer import prioritize_tasks
from app.agent.task_decomposer import TaskDecompositionRequest, decompose_task
from app.agent.tool_selector import ToolSelection


class _Result(BaseModel):
    ok: bool


def test_structured_response_rejects_malformed_json() -> None:
    with pytest.raises(InvalidOllamaResponse):
        parse_structured_response("not json", _Result)


def test_ollama_connection_failure_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    def fail_request(*_args: object, **_kwargs: object) -> None:
        raise httpx.ConnectError("unavailable")

    monkeypatch.setattr("app.agent.llm_service.httpx.post", fail_request)
    with pytest.raises(OllamaConnectionError, match="could not be reached"):
        generate_response("test", base_url="http://127.0.0.1:11434")


def test_ollama_rejects_remote_endpoint() -> None:
    with pytest.raises(ValueError, match="local loopback"):
        generate_response("test", base_url="https://example.com")


def test_context_keeps_newest_messages_within_limit() -> None:
    context = load_context(
        "conversation-1",
        [
            ConversationMessage(role="user", content="older"),
            ConversationMessage(role="assistant", content="newer"),
        ],
        max_messages=1,
    )

    assert [message.content for message in context.messages] == ["newer"]


def test_task_decomposition_rejects_dependency_cycle() -> None:
    response = json.dumps(
        {
            "subtasks": [
                {
                    "taskId": "step-1",
                    "title": "First",
                    "description": "First step",
                    "priority": "medium",
                    "dueAt": None,
                    "dependsOn": ["step-2"],
                },
                {
                    "taskId": "step-2",
                    "title": "Second",
                    "description": "Second step",
                    "priority": "medium",
                    "dueAt": None,
                    "dependsOn": ["step-1"],
                },
            ]
        }
    )

    with pytest.raises(InvalidOllamaResponse):
        decompose_task(
            TaskDecompositionRequest(goal="Prepare a project"),
            llm_call=lambda *_args, **_kwargs: response,
        )


def test_task_decomposition_orders_prerequisites_first() -> None:
    response = json.dumps(
        {
            "subtasks": [
                {
                    "taskId": "step-1",
                    "title": "Write",
                    "description": "Write the report",
                    "priority": "high",
                    "dueAt": None,
                    "dependsOn": ["step-2"],
                },
                {
                    "taskId": "step-2",
                    "title": "Research",
                    "description": "Gather supporting facts",
                    "priority": "low",
                    "dueAt": None,
                    "dependsOn": [],
                },
            ]
        }
    )

    decomposition = decompose_task(
        TaskDecompositionRequest(goal="Prepare a report"),
        llm_call=lambda *_args, **_kwargs: response,
    )

    assert [task.task_id for task in decomposition.subtasks] == ["step-2", "step-1"]


def test_prioritizer_ranks_overdue_task_before_unsignalled_task() -> None:
    now = datetime(2026, 12, 2, tzinfo=timezone.utc)
    tasks = prioritize_tasks(
        [
            {"title": "Unsignalled", "importance": "low"},
            {
                "title": "Overdue",
                "dueAt": (now - timedelta(hours=1)).isoformat(),
            },
        ],
        now=now,
    )

    assert tasks[0].title == "Overdue"
    assert tasks[0].priority == "urgent"
    assert "overdue" in tasks[0].priority_reason.lower()


def test_daily_plan_respects_dependencies_when_ordering() -> None:
    response = json.dumps(
        {
            "summary": "Complete the prerequisite before drafting.",
            "tasks": [
                {
                    "proposalId": "plan-1",
                    "taskId": None,
                    "title": "Draft report",
                    "description": "Write the report draft",
                    "priority": "urgent",
                    "urgency": "critical",
                    "importance": "high",
                    "dueAt": None,
                    "reason": "It is urgent",
                    "dependsOn": ["plan-2"],
                },
                {
                    "proposalId": "plan-2",
                    "taskId": None,
                    "title": "Gather results",
                    "description": "Collect the source results",
                    "priority": "low",
                    "urgency": "low",
                    "importance": "low",
                    "dueAt": None,
                    "reason": "This is a prerequisite",
                    "dependsOn": [],
                },
            ],
        }
    )

    plan = generate_daily_plan(
        DailyPlanRequest(date="2026-12-02", timezone="UTC"),
        llm_call=lambda *_args, **_kwargs: response,
    )

    assert [item.proposal_id for item in plan.items] == ["plan-2", "plan-1"]
    assert [item.rank for item in plan.items] == [1, 2]


def test_tool_selection_requires_question_when_missing() -> None:
    with pytest.raises(ValueError, match="clarification question"):
        ToolSelection.model_validate(
            {
                "intent": "email",
                "calls": [],
                "reason": "Recipient is unclear",
                "needs_clarification": True,
            }
        )


def test_orchestrator_keeps_email_send_pending_until_approval() -> None:
    class SendDraftRequest(BaseModel):
        draft_id: str

    def select_send(_prompt: str, **_kwargs: object) -> str:
        return json.dumps(
            {
                "intent": "email",
                "calls": [
                    {
                        "name": "request_send",
                        "arguments": {"draft_id": "draft-1"},
                    }
                ],
                "reason": "User requested sending a draft.",
                "needs_clarification": False,
                "clarification_question": None,
            }
        )

    called: list[str] = []

    def request_send(request: SendDraftRequest) -> dict[str, str]:
        called.append(request.draft_id)
        return {"approvalId": "approval-1", "status": "pending"}

    response = handle_chat(
        ChatRequest(message="Send the draft"),
        tool_registry={
            "request_send": ToolAdapter(
                "email", SendDraftRequest, request_send
            )
        },
        llm_call=select_send,
    )

    assert called == ["draft-1"]
    assert response.approval_required is True
    assert response.actions[0].status == "pending_approval"
    assert "awaiting your approval" in response.reply


def test_orchestrator_rejects_protected_tool_without_pending_approval() -> None:
    class SendDraftRequest(BaseModel):
        draft_id: str

    def select_send(_prompt: str, **_kwargs: object) -> str:
        return json.dumps(
            {
                "intent": "email",
                "calls": [
                    {
                        "name": "request_send",
                        "arguments": {"draft_id": "draft-1"},
                    }
                ],
                "reason": "User requested sending a draft.",
                "needs_clarification": False,
                "clarification_question": None,
            }
        )

    with pytest.raises(ValueError, match="pending approval request"):
        handle_chat(
            ChatRequest(message="Send the draft"),
            tool_registry={
                "request_send": ToolAdapter(
                    "email",
                    SendDraftRequest,
                    lambda _request: {"status": "sent", "id": "draft-1"},
                )
            },
            llm_call=select_send,
        )
