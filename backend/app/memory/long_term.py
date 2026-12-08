"""Long-term memory: agent facts and preferences, always per-user."""
import re

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import AgentMemory, User, UserPreference

PREFERENCE_PATTERNS = [
    (r"i(?:'m| am) (?:a )?morning person", {"morning_person": True}),
    (r"i(?:'m| am) (?:a )?night owl", {"morning_person": False}),
    (r"i (?:usually )?work (?:from )?(\d{1,2}(?::\d{2})?)\s*(?:am)?\s*(?:to|-|until)\s*(\d{1,2}(?::\d{2})?)\s*pm", "hours"),
    (r"i prefer (\d+)\s*minute (?:meetings?|meetings)", "meeting_minutes"),
    (r"i prefer (\d+)\s*minute breaks?", "break_minutes"),
    (r"i (?:like|prefer|want) (?:short|shorter) meetings", "meeting_minutes", 25),
    (r"i (?:can'?t|don'?t) (?:work|study) (?:on )?weekends?", "weekend_study", False),
    (r"i study on weekends", "weekend_study", True),
    (r"i(?:'m| am) (?:most )?productive (?:in the )?morning", "morning_person", True),
    (r"i(?:'m| am) (?:most )?productive (?:in the |at )?night", "morning_person", False),
]


def learn_preference(db: Session, user: User, text: str) -> bool:
    """Detect preference statements and persist them. Returns True if learned."""
    lowered = text.lower()
    learned = False
    p = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    for pattern in PREFERENCE_PATTERNS:
        match = re.search(pattern[0], lowered)
        if not match:
            continue
        spec = pattern[1]
        if spec == "hours":
            start, end = match.group(1), match.group(2)
            if not p:
                p = UserPreference(user_id=user.id)
                db.add(p)
            p.work_start = f"{int(match.group(1).split(':')[0]):02d}:00"
            end_h = int(match.group(2).split(':')[0])
            p.work_end = f"{end_h + 12 if end_h < 12 else end_h:02d}:00"
        elif spec == "meeting_minutes":
            if not p:
                p = UserPreference(user_id=user.id)
                db.add(p)
            p.preferred_meeting_minutes = min(int(match.group(1)), 240)
        elif spec == "break_minutes":
            if not p:
                p = UserPreference(user_id=user.id)
                db.add(p)
            p.break_minutes = min(int(match.group(1)), 60)
        elif isinstance(spec, dict):
            if not p:
                p = UserPreference(user_id=user.id)
                db.add(p)
            for key, value in spec.items():
                setattr(p, key, value)
        else:
            # (key, value) form
            if not p:
                p = UserPreference(user_id=user.id)
                db.add(p)
            setattr(p, pattern[1], pattern[2])
        learned = True
    if learned and p in db.new:
        db.flush()
    if learned:
        db.commit()
    return learned


def remember_fact(db: Session, user_id: int, content: str, kind: str = "fact") -> None:
    db.add(AgentMemory(user_id=user_id, kind=kind, content=content))
    db.commit()


def list_memories(db: Session, user_id: int) -> list[AgentMemory]:
    return list(db.scalars(
        select(AgentMemory).where(AgentMemory.user_id == user_id)
        .order_by(AgentMemory.created_at.desc())))


def delete_memory(db: Session, user_id: int, memory_id: int) -> bool:
    m = db.scalar(select(AgentMemory).where(AgentMemory.id == memory_id, AgentMemory.user_id == user_id))
    if not m:
        return False
    db.delete(m)
    db.commit()
    return True


def memory_context(db: Session, user_id: int) -> str:
    """Render long-term memory for the agent prompt."""
    rows = list(db.scalars(
        select(AgentMemory).where(AgentMemory.user_id == user_id)
        .order_by(AgentMemory.created_at.desc()).limit(15)).all())
    if not rows:
        return "No stored memories yet."
    return "\n".join(f"- {m.content}" for m in rows)
