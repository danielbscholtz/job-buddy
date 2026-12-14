from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.db import Base, get_db, make_engine
from app.gmail.client import NotConnected
from app.main import app
from app.routers import sync as sync_router
from app.services import ai_triage, updates
from app.triage_config import load_config

EXAMPLE_CONFIG = load_config(Path(__file__).parents[1] / "config" / "triage.example.yaml")


@pytest.fixture(autouse=True)
def no_real_claude(monkeypatch):
    """Tests never read the developer's .env for Claude, never call the paid API."""
    monkeypatch.setattr(settings, "ai_triage_enabled", False)
    monkeypatch.setattr(settings, "anthropic_api_key", None)

    def refuse(*args, **kwargs):
        raise AssertionError("A test tried to create a real Claude client")

    monkeypatch.setattr(ai_triage, "make_analyzer", refuse)


def _not_connected():
    raise NotConnected("Gmail não conectado (teste)")


def _offline_reply_check(db):
    return updates.check(db, client_factory=_not_connected)


@pytest.fixture
def db_session(tmp_path) -> Iterator[sessionmaker[Session]]:
    """A fresh SQLite file per test, with the same foreign-key setup as the app."""
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def client(db_session) -> Iterator[TestClient]:
    def _get_db() -> Iterator[Session]:
        db = db_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    # No automatic collection while testing.
    settings.sync_interval_hours = 0
    # The fictional example profile, never the developer's own triage.yaml.
    app.dependency_overrides[sync_router.get_triage_config] = lambda: EXAMPLE_CONFIG
    # Background analysis must write to the test database, never the real one.
    app.dependency_overrides[sync_router.get_session_factory] = lambda: db_session
    # Replies are never read from the developer's real Gmail.
    app.dependency_overrides[sync_router.get_reply_checker] = lambda: _offline_reply_check
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def make_job(client):
    """Create a manual job through the API and return its JSON."""
    counter = iter(range(1, 10_000))

    def _make(**fields) -> dict:
        n = next(counter)
        payload = {
            "title": f"Treasury Analyst {n}",
            "company": "Acme",
            "url": f"https://jobs.example.com/{n}",
        } | fields
        response = client.post("/api/jobs", json=payload)
        assert response.status_code == 201, response.json()
        return response.json()

    return _make
