"""Pytest fixtures: isolated test DB, app client, per-test user."""
import os
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_taskflow.db")
os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("SECRET_KEY", "test-secret")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.database.database import Base, SessionLocal, engine
from app.main import app
from app.core.security import create_access_token, hash_password
from app.models import User


@pytest.fixture(scope="session", autouse=True)
def _setup_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def _clean_users():
    """Remove test users before and after each test (cascade deletes data)."""
    def _purge():
        db = SessionLocal()
        try:
            for u in db.scalars(select(User)).all():
                if u.email != "demo@taskflow.ai":
                    db.delete(u)
            db.commit()
        finally:
            db.close()
    _purge()
    yield
    _purge()


@pytest.fixture
def user():
    db = SessionLocal()
    u = User(
        email=f"tester-{uuid.uuid4().hex[:8]}@taskflow.ai",
        full_name="Tester",
        hashed_password=hash_password("Test1234!"),
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    db.close()
    return u


@pytest.fixture
def auth_headers(user):
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
