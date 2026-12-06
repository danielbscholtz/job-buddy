from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.db import Base, get_db, make_engine
from app.main import app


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
