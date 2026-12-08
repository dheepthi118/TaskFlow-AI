import json
from io import BytesIO
import uuid

from pypdf import PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
)

from app.agents.llm import MockLLM
from app.core.security import create_access_token
from app.database.database import SessionLocal
from app.models import User
from app.services import note_service


SUMMARY = {
    "overview": "A release plan for Project Aurora.",
    "summary": "The launch deadline is Friday.",
    "important_points": ["Project Aurora launches Friday."],
    "key_takeaways": ["The release plan must be sent before launch."],
    "action_items": ["Mira must send the release plan."],
    "deadlines": ["Launch deadline: Friday."],
}


class DocumentTestLLM:
    provider = "test"

    def chat(self, messages, tools=None):
        prompt = messages[-1]["content"]
        if prompt.startswith("QUESTION:"):
            if "budget" in prompt.casefold():
                return {
                    "content": json.dumps({
                        "answer": "The project budget is 500 dollars.",
                        "not_found": False,
                        "evidence": [{"page": 1, "quote": "Project Aurora launch deadline Friday"}],
                    }),
                    "tool_calls": [],
                }
            return {
                "content": json.dumps({
                    "answer": "Project Aurora launch deadline Friday.",
                    "not_found": False,
                    "evidence": [{"page": 1, "quote": "launch deadline Friday"}],
                }),
                "tool_calls": [],
            }
        return {"content": json.dumps(SUMMARY), "tool_calls": []}


def make_pdf(text: str | None = None) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    if text:
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        font_ref = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})
        })
        stream = DecodedStreamObject()
        escaped_text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({escaped_text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def upload(client, headers, pdf=None, filename="roadmap.pdf"):
    return client.post(
        "/api/notes/pdf",
        headers=headers,
        files={"file": (filename, pdf if pdf is not None else make_pdf(
            "Project Aurora launch deadline Friday. Mira must send the release plan."
        ), "application/pdf")},
    )


def test_pdf_upload_summary_reopen_and_grounded_questions(
    client, auth_headers, monkeypatch
):
    monkeypatch.setattr(note_service, "get_llm", lambda: DocumentTestLLM())

    uploaded = upload(client, auth_headers)
    assert uploaded.status_code == 201
    note = uploaded.json()
    assert note["is_pdf"] is True
    assert note["document_filename"] == "roadmap.pdf"
    assert note["document_size_bytes"] > 0
    assert note["document_summary"] is None
    assert note["content"] == ""

    actions = client.post(
        "/api/notes/action-items",
        headers=auth_headers,
        json={"note_id": note["id"]},
    )
    assert actions.status_code == 200
    assert "Mira must send the release plan" in actions.json()["action_items"]

    summarized = client.post(
        f"/api/notes/{note['id']}/summarise-pdf", headers=auth_headers
    )
    assert summarized.status_code == 200
    assert summarized.json()["document_summary"] == SUMMARY

    reopened = client.get(f"/api/notes/{note['id']}", headers=auth_headers)
    assert reopened.status_code == 200
    assert reopened.json()["document_summary"] == SUMMARY
    listed = client.get("/api/notes", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()[0]["document_filename"] == "roadmap.pdf"
    assert listed.json()[0]["document_summary"] == SUMMARY

    pdf_response = client.get(f"/api/notes/{note['id']}/pdf", headers=auth_headers)
    assert pdf_response.status_code == 200
    assert pdf_response.content.startswith(b"%PDF-")
    assert "application/pdf" in pdf_response.headers["content-type"]

    answer = client.post(
        f"/api/notes/{note['id']}/ask",
        headers=auth_headers,
        json={"question": "When is the launch deadline?"},
    )
    assert answer.status_code == 200
    assert answer.json()["not_found"] is False
    assert answer.json()["evidence"] == [
        {"page": 1, "quote": "launch deadline Friday"}
    ]

    missing = client.post(
        f"/api/notes/{note['id']}/ask",
        headers=auth_headers,
        json={"question": "What is the project budget?"},
    )
    assert missing.status_code == 200
    assert missing.json()["not_found"] is True
    assert "couldn't find" in missing.json()["answer"].lower()


def test_pdf_upload_rejects_empty_invalid_and_scanned_documents(client, auth_headers):
    empty = upload(client, auth_headers, pdf=b"")
    assert empty.status_code == 400
    assert "empty" in empty.json()["detail"].lower()

    invalid = upload(client, auth_headers, pdf=b"not a pdf")
    assert invalid.status_code == 422
    assert "valid pdf" in invalid.json()["detail"].lower()

    scanned = upload(client, auth_headers, pdf=make_pdf())
    assert scanned.status_code == 422
    assert "ocr is not supported" in scanned.json()["detail"].lower()


def test_pdf_upload_enforces_configured_limit_and_extension(
    client, auth_headers, monkeypatch
):
    from app.core.config import settings

    monkeypatch.setattr(settings, "MAX_PDF_UPLOAD_BYTES", 10)
    oversized = upload(client, auth_headers)
    assert oversized.status_code == 413
    assert "configured" in oversized.json()["detail"].lower()

    wrong_extension = upload(client, auth_headers, filename="roadmap.txt")
    assert wrong_extension.status_code == 415


def test_pdf_endpoints_are_owner_scoped(client, auth_headers):
    uploaded = upload(client, auth_headers)
    note_id = uploaded.json()["id"]

    db = SessionLocal()
    other_user = User(
        email=f"other-{uuid.uuid4().hex[:8]}@taskflow.ai",
        hashed_password="unused",
    )
    db.add(other_user)
    db.commit()
    db.refresh(other_user)
    other_headers = {"Authorization": f"Bearer {create_access_token(other_user.id)}"}
    db.close()

    assert client.get(f"/api/notes/{note_id}/pdf", headers=other_headers).status_code == 404
    assert client.post(
        f"/api/notes/{note_id}/ask",
        headers=other_headers,
        json={"question": "When is the deadline?"},
    ).status_code == 404
    assert client.delete(f"/api/notes/{note_id}", headers=auth_headers).status_code == 204
    assert client.get(f"/api/notes/{note_id}/pdf", headers=auth_headers).status_code == 404


def test_pdf_summary_requires_a_real_configured_provider(
    client, auth_headers, monkeypatch
):
    uploaded = upload(client, auth_headers)
    note_id = uploaded.json()["id"]
    monkeypatch.setattr(note_service, "get_llm", MockLLM)

    response = client.post(
        f"/api/notes/{note_id}/summarise-pdf", headers=auth_headers
    )
    assert response.status_code == 503
    assert "configured provider" in response.json()["detail"].lower()
    assert client.get(f"/api/notes/{note_id}", headers=auth_headers).json()[
        "document_summary"
    ] is None


def test_existing_note_action_items_route_uses_the_selected_note(client, auth_headers):
    note = client.post(
        "/api/notes",
        headers=auth_headers,
        json={
            "title": "Meeting",
            "content": "Mira must send the release plan by Friday.",
        },
    )
    assert note.status_code == 201

    response = client.post(
        "/api/notes/action-items",
        headers=auth_headers,
        json={"note_id": note.json()["id"]},
    )
    assert response.status_code == 200
    assert response.json()["action_items"] == [
        "Mira must send the release plan by Friday"
    ]
