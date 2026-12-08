"""Short-term memory: the rolling conversation window the agent sees."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Conversation, ConversationMessage

WINDOW = 20  # messages kept in agent context


def get_or_create_conversation(db: Session, user_id: int, conversation_id: int | None) -> tuple[Conversation, bool]:
    if conversation_id:
        conv = db.scalar(select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user_id))
        if conv:
            return conv, False
    conv = Conversation(user_id=user_id)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv, True


def add_message(db: Session, conversation_id: int, role: str, content: str,
                tool_name: str | None = None, tool_payload=None) -> ConversationMessage:
    msg = ConversationMessage(
        conversation_id=conversation_id, role=role, content=content,
        tool_name=tool_name, tool_payload=tool_payload,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


def recent_messages(db: Session, conversation_id: int, limit: int = WINDOW) -> list[dict]:
    msgs = db.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == conversation_id)
        .order_by(ConversationMessage.id.desc())
        .limit(limit)
    ).all()
    return [
        {"role": m.role if m.role in ("user", "assistant") else "assistant",
         "content": m.content}
        for m in reversed(msgs)
    ]


def recent_user_instructions(db: Session, user_id: int, limit: int = 5) -> list[str]:
    """Most recent user messages across all conversations (current task context)."""
    msgs = db.execute(
        select(ConversationMessage.content)
        .join(Conversation, ConversationMessage.conversation_id == Conversation.id)
        .where(Conversation.user_id == user_id, ConversationMessage.role == "user")
        .order_by(ConversationMessage.id.desc())
        .limit(limit)
    ).scalars().all()
    return list(reversed(msgs))
