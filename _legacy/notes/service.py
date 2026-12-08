from datetime import datetime
import json
import re
from typing import List, Optional

from sqlalchemy.orm import Session

from app.notes.models import Note
from app.notes.schemas import NoteCreate, NoteResponse, NoteSummaryRequest, NoteUpdate

try:
    from app.agent.llm_service import generate_response  # type: ignore
except ImportError:
    generate_response = None


class NotesService:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _dump_list(items: Optional[List[str]]) -> str:
        return json.dumps(items or [])

    @staticmethod
    def _load_list(raw: Optional[str]) -> List[str]:
        if not raw:
            return []
        try:
            data = json.loads(raw)
            return data if isinstance(data, list) else [str(data)]
        except json.JSONDecodeError:
            return [line.strip() for line in raw.splitlines() if line.strip()]

    def _to_response(self, note: Note) -> NoteResponse:
        return NoteResponse(
            id=note.id,
            title=note.title,
            content=note.content,
            tags=self._load_list(note.tags),
            summary=note.summary,
            key_points=self._load_list(note.key_points),
            action_items=self._load_list(note.action_items),
            summarized_at=note.summarized_at,
            created_at=note.created_at,
            updated_at=note.updated_at,
        )

    def create_note(self, payload: NoteCreate) -> NoteResponse:
        note = Note(
            title=payload.title,
            content=payload.content,
            tags=self._dump_list(payload.tags),
        )
        self.db.add(note)
        self.db.commit()
        self.db.refresh(note)
        return self._to_response(note)

    def list_notes(self, tag: Optional[str] = None, query: Optional[str] = None) -> List[NoteResponse]:
        q = self.db.query(Note)
        if query:
            pattern = f"%{query}%"
            q = q.filter((Note.title.ilike(pattern)) | (Note.content.ilike(pattern)))
        notes = q.order_by(Note.updated_at.desc()).all()
        results = [self._to_response(n) for n in notes]
        if tag:
            tag_lower = tag.lower()
            results = [r for r in results if any(t.lower() == tag_lower for t in r.tags)]
        return results

    def get_note(self, note_id: str) -> Optional[NoteResponse]:
        note = self.db.query(Note).filter(Note.id == note_id).first()
        return self._to_response(note) if note else None

    def update_note(self, note_id: str, payload: NoteUpdate) -> Optional[NoteResponse]:
        note = self.db.query(Note).filter(Note.id == note_id).first()
        if not note:
            return None

        if payload.title is not None:
            note.title = payload.title
        if payload.content is not None:
            note.content = payload.content
        if payload.tags is not None:
            note.tags = self._dump_list(payload.tags)

        note.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(note)
        return self._to_response(note)

    def delete_note(self, note_id: str) -> bool:
        note = self.db.query(Note).filter(Note.id == note_id).first()
        if not note:
            return False
        self.db.delete(note)
        self.db.commit()
        return True

    def summarize_note(self, note_id: str, req: NoteSummaryRequest) -> Optional[NoteResponse]:
        note = self.db.query(Note).filter(Note.id == note_id).first()
        if not note:
            return None

        prompt = (
            "Summarize the following notes and return ONLY valid JSON with keys:\n"
            '  "summary": string (2-3 sentence concise overview),\n'
            f'  "key_points": list of strings (at most {req.max_bullet_points} items),\n'
            '  "action_items": list of strings (concrete tasks/follow-ups mentioned)\n\n'
            f"Title: {note.title}\n"
            f"Notes:\n{note.content}"
        )

        summary_text: Optional[str] = None
        key_points: List[str] = []
        action_items: List[str] = []

        if generate_response is not None:
            try:
                raw_llm = (generate_response(prompt) or "").strip()
                cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_llm, flags=re.DOTALL).strip()
                parsed = json.loads(cleaned)
                if isinstance(parsed, dict):
                    summary_text = str(parsed.get("summary") or "").strip() or None
                    kp = parsed.get("key_points")
                    if isinstance(kp, list):
                        key_points = [str(x).strip() for x in kp if str(x).strip()][: req.max_bullet_points]
                    ai = parsed.get("action_items")
                    if isinstance(ai, list):
                        action_items = [str(x).strip() for x in ai if str(x).strip()]
            except Exception:
                pass

        if not summary_text or not key_points:
            sentences = [
                s.strip()
                for s in re.split(r"(?<=[.!?])\s+|\n+", note.content.strip())
                if s.strip()
            ]
            if not summary_text:
                summary_text = " ".join(sentences[:2])[:400] if sentences else note.title
            if not key_points:
                key_points = sentences[: req.max_bullet_points]

        if req.extract_action_items and not action_items:
            action_items = [
                line.strip()
                for line in note.content.splitlines()
                if re.search(r"\b(todo|action|follow up|submit|email|send|prepare|review|deadline)\b", line, re.I)
            ]

        now = datetime.utcnow()
        note.summary = summary_text
        note.key_points = self._dump_list(key_points)
        note.action_items = self._dump_list(action_items if req.extract_action_items else [])
        note.summarized_at = now
        note.updated_at = now

        self.db.commit()
        self.db.refresh(note)
        return self._to_response(note)
