"""Notes endpoints with AI summarisation."""
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, log_activity
from app.core.config import settings
from app.database.database import get_db
from app.models import Note, NoteDocument, User
from app.schemas.schemas import (
    DocumentAnswerOut, DocumentQuestionIn, DocumentSummary, NoteIn, NoteOut,
    NoteUpdate, SummaryOut,
)
from app.services import note_service, task_service

router = APIRouter(prefix="/api/notes", tags=["notes"])


class SummariseIn(BaseModel):
    note_id: int | None = None
    text: str | None = None


class ActionItemsIn(BaseModel):
    note_id: int | None = None
    text: str | None = None
    create_tasks: bool = False


def _get_note(db: Session, user: User, note_id: int) -> Note:
    note = db.scalar(select(Note).where(Note.id == note_id, Note.user_id == user.id))
    if not note:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note not found")
    return note


def _note_out(note: Note) -> NoteOut:
    result = NoteOut.model_validate(note)
    document = note.document
    if document is None:
        return result
    return result.model_copy(update={
        "is_pdf": True,
        "document_filename": document.filename,
        "document_size_bytes": document.file_size_bytes,
        "document_summary": (
            DocumentSummary.model_validate(document.summary_data)
            if document.summary_data is not None else None
        ),
    })


@router.get("", response_model=list[NoteOut])
def list_notes(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notes = db.scalars(
        select(Note).options(selectinload(Note.document))
        .where(Note.user_id == user.id)
        .order_by(Note.updated_at.desc())
    )
    return [_note_out(note) for note in notes]


@router.post("/pdf", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def upload_pdf(file: UploadFile = File(...), user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Choose a PDF file.")
    if settings.MAX_PDF_UPLOAD_BYTES <= 0:
        raise RuntimeError("MAX_PDF_UPLOAD_BYTES must be greater than zero.")

    pdf_data = file.file.read(settings.MAX_PDF_UPLOAD_BYTES + 1)
    if not pdf_data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The selected PDF is empty.")
    if len(pdf_data) > settings.MAX_PDF_UPLOAD_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"PDF exceeds the configured {settings.MAX_PDF_UPLOAD_BYTES}-byte upload limit.",
        )
    try:
        extracted_text = note_service.extract_pdf_text(pdf_data)
    except note_service.PDFExtractionError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    note = Note(user_id=user.id, title=filename[:300], content="")
    note.document = NoteDocument(
        filename=filename[:255],
        file_size_bytes=len(pdf_data),
        pdf_data=pdf_data,
        extracted_text=extracted_text,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    log_activity(db, user.id, "user", "upload_pdf_note", filename[:255])
    return _note_out(note)


@router.post("", response_model=NoteOut, status_code=201)
def create_note(payload: NoteIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    note = Note(user_id=user.id, **payload.model_dump())
    db.add(note)
    db.commit()
    db.refresh(note)
    log_activity(db, user.id, "user", "create_note", note.title)
    return _note_out(note)


@router.get("/{note_id}", response_model=NoteOut)
def get_note(note_id: int, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    return _note_out(_get_note(db, user, note_id))


@router.put("/{note_id}", response_model=NoteOut)
def update_note(note_id: int, payload: NoteUpdate,
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    note = _get_note(db, user, note_id)
    if note.document is not None and payload.content is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "PDF text is extracted from the original document and cannot be edited.",
        )
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(note, key, value)
    if note.document is None:
        note.summary = None
        note.key_points = None
    db.commit()
    db.refresh(note)
    return _note_out(note)


@router.post("/{note_id}/summarise-pdf", response_model=NoteOut)
def summarise_pdf(note_id: int, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    note = _get_note(db, user, note_id)
    if note.document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "PDF document not found.")
    try:
        summary = note_service.summarise_document(note.document.extracted_text)
    except note_service.DocumentAIUnavailable as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except note_service.DocumentAIError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc

    note.summary = summary["summary"]
    note.key_points = summary["important_points"]
    note.document.summary_data = summary
    db.commit()
    db.refresh(note)
    log_activity(db, user.id, "user", "summarise_pdf_note", f"id={note_id}")
    return _note_out(note)


@router.post("/{note_id}/ask", response_model=DocumentAnswerOut)
def ask_about_pdf(note_id: int, payload: DocumentQuestionIn,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    note = _get_note(db, user, note_id)
    if note.document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "PDF document not found.")
    question = payload.question.strip()
    if not question:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Enter a question.")
    try:
        result = note_service.answer_document_question(note.document.extracted_text, question)
    except note_service.DocumentAIUnavailable as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except note_service.DocumentAIError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
    return result


@router.get("/{note_id}/pdf")
def get_pdf(note_id: int, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    note = _get_note(db, user, note_id)
    if note.document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "PDF document not found.")
    filename = quote(note.document.filename, safe="")
    return Response(
        content=note.document.pdf_data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'inline; filename="document.pdf"; filename*=UTF-8\'\'{filename}'
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{note_id}", status_code=204)
def delete_note(note_id: int, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    note = _get_note(db, user, note_id)
    db.delete(note)
    db.commit()
    return None


@router.post("/summarise", response_model=SummaryOut)
def summarise(payload: SummariseIn, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    if payload.note_id:
        note = _get_note(db, user, payload.note_id)
        text = note.document.extracted_text if note.document else note.content
    elif payload.text:
        text = payload.text
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "Provide note_id or text")
    result = note_service.summarise(text)
    if payload.note_id:
        note.summary = result["summary"]
        note.key_points = result["key_points"]
        db.commit()
        log_activity(db, user.id, "user", "summarise_note", f"id={payload.note_id}")
    return SummaryOut(
        summary=result["summary"],
        key_points=result["key_points"],
        action_items=result["action_items"],
        action_item_count=len(result["action_items"]),
    )


@router.post("/action-items")
def action_items(payload: ActionItemsIn, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    if payload.note_id:
        note = _get_note(db, user, payload.note_id)
        text = note.document.extracted_text if note.document else note.content
    elif payload.text:
        text = payload.text
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Provide note_id or text")
    items = note_service.extract_action_items(text)
    created = []
    if payload.create_tasks:
        for item in items:
            task = task_service.create_task(db, user.id, title=item[:280],
                                            category="From notes", estimated_minutes=45)
            created.append(task.id)
        log_activity(db, user.id, "user", "convert_action_items",
                     f"{len(created)} tasks created")
    return {"action_items": items, "created_task_ids": created}
