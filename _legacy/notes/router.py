from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.notes.schemas import NoteCreate, NoteResponse, NoteSummaryRequest, NoteUpdate
from app.notes.service import NotesService

router = APIRouter(prefix="/notes", tags=["notes"])


@router.post("", response_model=NoteResponse, status_code=201)
def create_note(payload: NoteCreate, db: Session = Depends(get_db)):
    return NotesService(db).create_note(payload)


@router.get("", response_model=List[NoteResponse])
def list_notes(
    tag: Optional[str] = None,
    q: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    return NotesService(db).list_notes(tag=tag, query=q)


@router.get("/{note_id}", response_model=NoteResponse)
def get_note(note_id: str, db: Session = Depends(get_db)):
    note = NotesService(db).get_note(note_id)
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    return note


@router.patch("/{note_id}", response_model=NoteResponse)
def update_note(note_id: str, payload: NoteUpdate, db: Session = Depends(get_db)):
    note = NotesService(db).update_note(note_id, payload)
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    return note


@router.delete("/{note_id}", status_code=204)
def delete_note(note_id: str, db: Session = Depends(get_db)):
    deleted = NotesService(db).delete_note(note_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Note not found")
    return None


@router.post("/{note_id}/summarize", response_model=NoteResponse)
def summarize_note(
    note_id: str,
    payload: NoteSummaryRequest = NoteSummaryRequest(),
    db: Session = Depends(get_db),
):
    note = NotesService(db).summarize_note(note_id, payload)
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    return note
