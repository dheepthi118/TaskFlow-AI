from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.dependencies import get_db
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


def test_create_and_summarize_note():
    client = make_client()

    created = client.post(
        "/api/notes",
        json={
            "title": "Distributed Systems Lecture",
            "content": (
                "Covered Raft consensus and leader election timeouts. "
                "Action: Finish homework 4 before Wednesday. "
                "Follow up with team on API contract."
            ),
            "tags": ["lecture", "systems"],
        },
    )
    assert created.status_code == 201
    note_id = created.json()["id"]

    summarized = client.post(
        f"/api/notes/{note_id}/summarize",
        json={"max_bullet_points": 4, "extract_action_items": True},
    )
    assert summarized.status_code == 200
    body = summarized.json()
    assert body["summary"]
    assert len(body["key_points"]) >= 1
    assert len(body["action_items"]) >= 1

    app.dependency_overrides.clear()
