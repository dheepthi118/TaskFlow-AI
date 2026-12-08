"""AI chat endpoints: conversation history + agent invocation."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.graph import run_agent
from app.api.deps import get_current_user, log_activity
from app.database.database import get_db
from app.memory import long_term, short_term
from app.models import Conversation, User
from app.schemas.schemas import (
    ChatIn, ChatOut, ConversationOut, MessageOut, ToolCallRecord,
)

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.post("/chat", response_model=ChatOut)
def chat(payload: ChatIn, user: User = Depends(get_current_user),
         db: Session = Depends(get_db)):
    conv, _created = short_term.get_or_create_conversation(db, user.id, payload.conversation_id)
    if conv.title == "New conversation":
        conv.title = payload.message[:60]
        db.commit()

    short_term.add_message(db, conv.id, "user", payload.message)
    history = short_term.recent_messages(db, conv.id, limit=12)
    memory_ctx = long_term.memory_context(db, user.id)

    state = run_agent(db, user, payload.message, conv.id, history, memory_ctx)

    for call in state.get("tool_calls", []):
        short_term.add_message(db, conv.id, "tool", f"Called {call['tool']}",
                               tool_name=call["tool"], tool_payload=call)
    short_term.add_message(db, conv.id, "assistant", state.get("reply", ""))
    from datetime import datetime, timezone
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()

    log_activity(db, user.id, "agent", "chat",
                 f"intent={state.get('intent')} tools={[c['tool'] for c in state.get('tool_calls', [])]}")

    approval = state.get("approval")
    return ChatOut(
        conversation_id=conv.id,
        reply=state.get("reply", ""),
        tool_calls=[ToolCallRecord(**c) for c in state.get("tool_calls", [])],
        approval=approval,
        intent=state.get("intent", ""),
        mode=state.get("mode", "mock"),
    )


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    return list(db.scalars(
        select(Conversation).where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())))


@router.get("/conversations/{conversation_id}", response_model=list[MessageOut])
def get_conversation(conversation_id: int, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    conv = db.scalar(select(Conversation).where(
        Conversation.id == conversation_id, Conversation.user_id == user.id))
    if not conv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return [MessageOut.model_validate(m) for m in conv.messages]


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    conv = db.scalar(select(Conversation).where(
        Conversation.id == conversation_id, Conversation.user_id == user.id))
    if not conv:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    db.delete(conv)
    db.commit()
    return None
