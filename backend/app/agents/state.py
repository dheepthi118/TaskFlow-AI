"""Shared agent state (TypedDict) used by the LangGraph workflow."""
from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    user_id: int
    user_name: str
    text: str
    conversation_id: int
    history: list[dict]
    long_term_memory: str
    preferences: dict | None
    intent: str
    entities: dict
    plan: list[dict]          # [{"tool": name, "args": {...}}]
    tool_calls: list[dict]    # executed records
    approval: dict | None
    reply: str
    mode: str
    error: str | None
    retries: int
