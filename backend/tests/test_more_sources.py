"""Gupy, We Work Remotely and the automatic collection (step 5)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from app.services import schedule
from app.services import sync as sync_service
from app.sources.gupy import GupySource
from app.sources.weworkremotely import WeWorkRemotelySource
from app.triage_config import load_config

FIXTURES = Path(__file__).parent / "fixtures"
CONFIG = load_config(Path(__file__).parents[1] / "config" / "triage.example.yaml")
NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)


def gupy(fail: bool = False) -> tuple[GupySource, list[str]]:
    asked: list[str] = []
    page = (FIXTURES / "gupy" / "search.html").read_text()

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        if fail:
            return httpx.Response(200, text="<html>nova página</html>")
        return httpx.Response(200, text=page)

    return GupySource(client=httpx.Client(transport=httpx.MockTransport(handler)), delay=0), asked


def wwr() -> WeWorkRemotelySource:
    feed = (FIXTURES / "weworkremotely" / "feed.rss").read_bytes()
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, content=feed))
    )
    return WeWorkRemotelySource(client=client, delay=0)


def test_gupy_reads_remote_jobs_and_skips_internships():
    source, asked = gupy()
    result = source.fetch(None, CONFIG)

    assert "workplaceTypes[]=remote" in asked[0]
    assert len(asked) == len(CONFIG.search.gupy)  # a short page ends the term
    assert result.items_read == 4
    titles = [c.title for c in result.candidates]
    assert len(titles) == 3
    assert "Estágio em Finanças" not in titles
    job = next(c for c in result.candidates if c.external_id == "12970557")
    assert (job.company, job.currency, job.location_restrictions) == ("Vistra", "BRL", ["Brazil"])
    assert job.url.startswith("https://") and ".gupy.io/job/" in job.url
    assert "\nResponsabilidades e atribuições\n" in job.description


def test_gupy_page_in_another_shape_is_an_error():
    source, _ = gupy(fail=True)
    result = source.fetch(None, CONFIG)
    assert result.candidates == []
    assert "mudou de formato" in result.error


def test_wwr_keeps_worldwide_and_regions_the_profile_accepts():
    result = wwr().fetch(None, CONFIG)

    assert result.items_read == 6 * len(CONFIG.search.weworkremotely)
    by_company = {c.company: c for c in result.candidates}
    # Anywhere in the World and Latin America Only; USA, Canada, UK and Asia are left out.
    assert sorted(by_company) == ["Cosella", "Tilt"]
    tilt = by_company["Tilt"]
    assert tilt.title == "Senior Backend Engineer, Blipay"
    assert tilt.location_restrictions == ["Latin America"]
    assert tilt.url.startswith("https://weworkremotely.com/remote-jobs/")
    assert "utm_" not in tilt.url
    assert by_company["Cosella"].location == "Worldwide"


def test_wwr_skips_jobs_older_than_the_last_run():
    result = wwr().fetch(datetime(2030, 1, 1, tzinfo=UTC), CONFIG)
    assert result.candidates == []


def test_new_sources_save_through_the_common_flow(db_session):
    source, _ = gupy()
    with db_session() as db:
        runs = sync_service.run_sync(db, {"gupy": source, "weworkremotely": wwr()}, CONFIG, now=NOW)
    assert [r.error for r in runs] == [None, None]
    assert runs[0].jobs_created + runs[0].jobs_skipped == 3
    assert runs[1].jobs_created + runs[1].jobs_skipped == 2


def test_schedule_catches_up_on_start_or_waits_for_the_interval():
    every = timedelta(hours=4)
    assert schedule.first_run_at(None, every, NOW) == NOW
    assert schedule.first_run_at(NOW - timedelta(hours=9), every, NOW) == NOW
    last = (NOW - timedelta(hours=1)).replace(tzinfo=None)  # SQLite returns naive UTC
    assert schedule.first_run_at(last, every, NOW) == NOW + timedelta(hours=3)


def test_routine_is_off_at_zero(monkeypatch):
    monkeypatch.setattr(schedule.settings, "sync_interval_hours", 0)
    assert schedule.start() is None


def test_routine_skips_while_a_collection_runs(db_session, monkeypatch):
    calls = []

    def busy(*_a, **_k):
        calls.append(1)
        raise sync_service.ConflictError("Já existe uma coleta em andamento")

    monkeypatch.setattr(schedule.sync_service, "run_sync", busy)
    monkeypatch.setattr(schedule, "active_sources", lambda: {})
    schedule.collect(db_session)  # does not raise
    assert calls == [1]
