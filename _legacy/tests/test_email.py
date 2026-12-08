from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.dependencies import get_db
from app.email.models import EmailDraftStatus
from app.main import app


def make_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_email_draft_and_hitl_approval_flow():
    client = make_client()

    gen = client.post(
        "/api/emails/drafts/generate",
        json={
            "to": ["mentor@internship.org"],
            "subject": "Weekly sprint update",
            "intent_or_context": "Share progress on email and notes modules and ask about Friday sync",
        },
    )
    assert gen.status_code == 201
    draft = gen.json()
    draft_id = draft["id"]
    assert draft["status"] == EmailDraftStatus.DRAFT.value

    blocked = client.post(f"/api/emails/drafts/{draft_id}/send?mock=true")
    assert blocked.status_code == 200
    assert blocked.json()["status"] != EmailDraftStatus.SENT.value
    assert blocked.json()["provider"] == "blocked_by_hitl"

    req_appr = client.post(f"/api/emails/drafts/{draft_id}/request-approval")
    assert req_appr.status_code == 200
    assert req_appr.json()["status"] == EmailDraftStatus.PENDING_APPROVAL.value

    client.post(f"/api/emails/drafts/{draft_id}/approve")
    sent = client.post(f"/api/emails/drafts/{draft_id}/send?mock=true")
    assert sent.status_code == 200
    assert sent.json()["status"] == EmailDraftStatus.SENT.value
    assert sent.json()["provider_message_id"].startswith("mock_msg_")

    app.dependency_overrides.clear()
