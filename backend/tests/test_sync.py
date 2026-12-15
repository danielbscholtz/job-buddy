import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app.main import app
from app.models import Job, SyncRun
from app.routers.sync import get_sources, get_triage_config
from app.services import sync as sync_service
from app.sources.base import FetchResult
from app.sources.himalayas import HimalayasSource, to_candidate
from app.triage_config import load_config

FIXTURES = Path(__file__).parent / "fixtures" / "himalayas"
CONFIG = load_config(Path(__file__).parents[1] / "config" / "triage.example.yaml")
NOW = datetime(2026, 12, 6, 12, tzinfo=UTC)


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def himalayas(pages: dict[str, str] | None = None, fail: bool = False) -> HimalayasSource:
    """A Himalayas source whose HTTP calls answer from the saved fixtures."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if fail or request.url.params["q"] in (pages or {}).get("fail", ""):
            return httpx.Response(429, headers={"retry-after": "1"})
        name = (pages or {}).get(request.url.params["q"], "search_brazil.json")
        return httpx.Response(200, json=fixture(name))

    source = HimalayasSource(client=httpx.Client(transport=httpx.MockTransport(handler)), delay=0)
    source.requests = requests
    return source


def test_to_candidate_reads_the_api_fields():
    job = fixture("search_brazil.json")["jobs"][0]
    candidate = to_candidate(job)
    assert candidate.url == job["applicationLink"]
    assert candidate.source_ref == job["guid"]
    assert not candidate.external_id.startswith("companies/")
    assert candidate.location == "Brazil"
    assert candidate.work_mode == "remote"
    assert candidate.description and "<" not in candidate.description
    assert candidate.published_at.tzinfo is not None


def test_fetch_dedupes_across_terms_and_stops_on_short_pages():
    source = himalayas()
    result = source.fetch(None, CONFIG)
    # Two terms, one short page each: two requests, same six jobs.
    assert len(source.requests) == 2
    assert source.requests[0].url.params["country"] == "Brazil"
    assert result.items_read == 12
    assert len(result.candidates) == 6


def test_sync_saves_once_and_counts_skips(db_session):
    source = himalayas()
    with db_session() as db:
        first = sync_service.run_sync(db, {"himalayas": source}, CONFIG, now=NOW)[0]
        assert first.error is None
        assert first.items_read == 12
        assert first.jobs_created + first.jobs_skipped == 6
        assert first.jobs_created > 0
        jobs = db.query(Job).all()
        assert all(job.source == "himalayas" for job in jobs)
        assert all(job.verdict in {"go", "go_caveats", "no_go", "review"} for job in jobs)

        second = sync_service.run_sync(db, {"himalayas": source}, CONFIG, now=NOW)[0]
        assert second.jobs_created == 0
        assert second.jobs_skipped == 6
        assert db.query(Job).count() == first.jobs_created


def test_failing_source_is_logged_and_others_run(db_session):
    class Broken:
        key = "broken"
        label = "Broken"

        def fetch(self, since, config):
            raise RuntimeError("fora do ar")

    with db_session() as db:
        runs = sync_service.run_sync(
            db, {"broken": Broken(), "himalayas": himalayas()}, CONFIG, now=NOW
        )
        assert runs[0].error == "RuntimeError: fora do ar"
        assert runs[0].finished_at is not None
        assert runs[1].error is None and runs[1].jobs_created > 0
        # A failed run is never the starting point of the next one.
        assert sync_service.last_success(db, "broken") is None


def test_since_comes_from_last_successful_run(db_session):
    seen = []

    class Recorder:
        key = "rec"
        label = "Rec"

        def fetch(self, since, config):
            seen.append(since)
            return FetchResult(candidates=[], items_read=0)

    with db_session() as db:
        sync_service.run_sync(db, {"rec": Recorder()}, CONFIG)
        sync_service.run_sync(db, {"rec": Recorder()}, CONFIG)
        first_run = db.query(SyncRun).order_by(SyncRun.id).first()
    assert seen[0] is None
    assert seen[1] == first_run.started_at.replace(tzinfo=UTC)


@pytest.fixture
def sync_client(client, monkeypatch):
    # Fixed clock, so the saved fixtures never age past the 30-day cut.
    monkeypatch.setattr(sync_service, "utcnow", lambda: NOW)
    app.dependency_overrides[get_sources] = lambda: {"himalayas": himalayas()}
    app.dependency_overrides[get_triage_config] = lambda: CONFIG
    yield client


def test_sync_routes(sync_client):
    response = sync_client.post("/api/sync")
    assert response.status_code == 200
    run, replies = response.json()
    assert run["source"] == "himalayas" and run["items_read"] == 12
    # The replies from companies run after the job sources, as one more run.
    assert replies["source"] == "gmail_updates"
    assert replies["error"].startswith("Gmail não conectado")

    assert sync_client.post("/api/sync/himalayas").status_code == 200
    missing = sync_client.post("/api/sync/gupy")
    assert missing.status_code == 404
    assert missing.json()["detail"][0]["message"] == "Fonte não encontrada ou desligada"

    runs = sync_client.get("/api/sync/runs").json()
    assert [r["id"] for r in runs] == sorted((r["id"] for r in runs), reverse=True)
    assert [r["source"] for r in runs] == ["himalayas", "gmail_updates", "himalayas"]


def test_sync_refuses_a_second_run_at_once(sync_client):
    sync_service._lock.acquire()
    try:
        response = sync_client.post("/api/sync")
    finally:
        sync_service._lock.release()
    assert response.status_code == 409
    assert response.json()["detail"][0]["message"] == "Já existe uma coleta em andamento"


def test_rerun_keeps_override(sync_client, db_session):
    sync_client.post("/api/sync")
    with db_session() as db:
        job = db.query(Job).first()
        job.verdict = "review"
        job.verdict_override = "no_go"
        db.commit()
        job_id = job.id
    response = sync_client.post("/api/triage/rerun")
    assert response.status_code == 200
    assert response.json()["jobs_triaged"] >= 1
    detail = sync_client.get(f"/api/jobs/{job_id}").json()
    assert detail["verdict"] != "review"
    assert detail["verdict_override"] == "no_go"


def test_himalayas_is_active(client):
    sources = {s["key"]: s["active"] for s in client.get("/api/sources").json()}
    assert sources["himalayas"] is True


def test_rate_limit_keeps_what_was_read(db_session):
    # The second term is always refused: the first term's jobs are saved anyway.
    source = himalayas(pages={"fail": "customer success"})
    with db_session() as db:
        run = sync_service.run_sync(db, {"himalayas": source}, CONFIG, now=NOW)[0]
        assert run.items_read == 6
        assert run.jobs_created > 0
        assert run.error == "Parou em “customer success”, página 1: limite de pedidos (HTTP 429)"
        assert sync_service.last_success(db, "himalayas") is None
    # One try for the first term, three for the refused one.
    assert len(source.requests) == 4


def test_dates_go_out_with_timezone(sync_client):
    sync_client.post("/api/sync")
    run = sync_client.get("/api/sync/runs").json()[0]
    assert run["started_at"].endswith("Z") or run["started_at"].endswith("+00:00")


def test_old_jobs_age_out_of_found(db_session):
    """The source lists jobs for weeks after they close, so old ones leave Encontradas."""
    with db_session() as db:
        sync_service.run_sync(db, {"himalayas": himalayas()}, CONFIG, now=NOW)
        jobs = db.query(Job).all()
        assert len(jobs) >= 2
        for job in jobs:
            job.verdict = "go"
        old, fresh = jobs[0], jobs[1:]
        old.published_at = NOW - timedelta(days=CONFIG.collection.max_age_days + 1)
        for job in fresh:
            job.published_at = NOW - timedelta(days=1)
        db.commit()

        assert sync_service.age_out(db, CONFIG, NOW) == 1
        assert old.verdict == "no_go"
        assert old.verdict_reasons[0].startswith("Publicada há mais de")
        assert all(job.verdict != "no_go" for job in fresh)


def test_a_repost_with_a_new_id_on_the_same_source_is_skipped(db_session):
    with db_session() as db:
        sync_service.run_sync(db, {"himalayas": himalayas()}, CONFIG, now=NOW)
        before = db.query(Job).count()
        original = db.query(Job).order_by(Job.id).first()
        repost = to_candidate(fixture("search_brazil.json")["jobs"][0])
        repost.external_id, repost.url = "new-id", "https://example.com/repost"
        repost.title, repost.company = original.title.upper(), original.company
        source = himalayas()
        source.fetch = lambda since, config: FetchResult([repost], 1)
        run = sync_service.run_sync(db, {"himalayas": source}, CONFIG, now=NOW)[0]
        assert (run.jobs_created, run.jobs_skipped) == (0, 1)
        assert db.query(Job).count() == before


def test_repeats_saved_before_become_no_go_and_the_oldest_stays(db_session):
    with db_session() as db:

        def add(external_id: str, status: str = "new") -> Job:
            job = Job(
                source="glassdoor",
                external_id=external_id,
                title="Analista de Suporte",
                company="Moot",
                url=f"https://example.com/{external_id}",
                status=status,
                verdict="go_caveats",
            )
            db.add(job)
            db.flush()
            return job

        first, second, third = add("1"), add("2"), add("3")
        db.commit()
        assert sync_service.mark_repeats(db) == 2
        assert first.verdict == "go_caveats"
        assert second.verdict == third.verdict == "no_go"
        assert second.verdict_reasons[0] == f"Repetida da vaga #{first.id}"
        assert sync_service.mark_repeats(db) == 0  # runs again without piling up reasons

        first.status = "applied"
        fourth = add("4")
        db.commit()
        sync_service.mark_repeats(db)
        assert first.verdict == "go_caveats" and fourth.verdict == "no_go"
