"""Bounded conversation context preparation for agent requests."""

from collections.abc import Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ConversationMessage(BaseModel):
    """A message already loaded by the caller from the conversation store."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    role: Literal["user", "assistant", "tool"]
    content: str


class AgentContext(BaseModel):
    """Context passed to the LLM without coupling the agent to database setup."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    conversation_id: str | None = Field(default=None, alias="conversationId")
    timezone: str | None = None
    preferences: dict[str, Any] = Field(default_factory=dict)
    messages: list[ConversationMessage] = Field(default_factory=list)


def load_context(
    conversation_id: str | None,
    messages: Sequence[ConversationMessage | Mapping[str, Any]] = (),
    *,
    timezone: str | None = None,
    preferences: Mapping[str, Any] | None = None,
    max_messages: int = 12,
    max_characters: int = 12_000,
) -> AgentContext:
    """Validate and bound caller-supplied conversation history.

    Database reads are intentionally left to the integration layer because the
    shared database session and conversation service are not implemented yet.
    """
    if max_messages < 0:
        raise ValueError("max_messages cannot be negative.")
    if max_characters < 1:
        raise ValueError("max_characters must be greater than zero.")

    validated_messages = [
        message
        if isinstance(message, ConversationMessage)
        else ConversationMessage.model_validate(message)
        for message in messages
    ]

    bounded_messages: list[ConversationMessage] = []
    remaining_characters = max_characters
    for message in reversed(validated_messages[-max_messages:] if max_messages else []):
        if remaining_characters <= 0:
            break
        content = message.content
        if len(content) > remaining_characters:
            content = content[-remaining_characters:]
        bounded_messages.append(message.model_copy(update={"content": content}))
        remaining_characters -= len(content)

    bounded_messages.reverse()
    return AgentContext(
        conversation_id=conversation_id,
        timezone=timezone,
        preferences=dict(preferences or {}),
        messages=bounded_messages,
    )


def render_context(context: AgentContext) -> str:
    """Serialize bounded context for a prompt without exposing database objects."""
    return context.model_dump_json(by_alias=True, exclude_none=True)
