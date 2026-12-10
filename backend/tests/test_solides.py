"""Sólides source. The fixture is a real search response, trimmed, plus three
made-up jobs that must be skipped (PcD only, internship, closed)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.services import sync as sync_service
from app.sources.solides import SolidesSource
from app.triage_config import load_config

FIXTURE = Path(__file__).parent / "fixtures" / "solides" / "search.json"
CONFIG = load_config(Path(__file__).parents[1] / "config" / "triage.example.yaml")


def source(status: int = 200) -> tuple[SolidesSource, list[httpx.Request]]:
    asked: list[httpx.Request] = []
    body = json.loads(FIXTURE.read_text())

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        if status != 200:
            return httpx.Response(status, json={"count": 0, "data": [], "error": "x"})
        return httpx.Response(200, json=body)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return SolidesSource(client=client, delay=0), asked


def test_reads_remote_jobs_and_skips_pcd_only_internships_and_closed():
    src, asked = source()
    result = src.fetch(None, CONFIG)

    params = asked[0].url.params
    assert (params["jobsType"], params["take"], params["title"]) == (
        "remoto",
        "14",
        CONFIG.search.gupy[0],
    )
    assert len(asked) == len(CONFIG.search.gupy)  # one page per term here
    assert result.items_read == 6 * len(CONFIG.search.gupy)
    by_id = {c.external_id: c for c in result.candidates}
    assert sorted(by_id) == ["955303", "960867", "TlKCHXDeh6"]

    job = by_id["960867"]
    assert job.company == "WEPAYMENTS"
    assert job.url == "https://wepayments.vagas.solides.com.br/vaga/960867"
    assert job.salary_text == "R$ 5.000–7.000 / mês"
    assert job.description.startswith("Contrato: Cooperado\n")
    assert (job.currency, job.location_restrictions) == ("BRL", ["Brazil"])
    assert job.location == "Brasil (remoto, sede em Curitiba, PR)"
    assert job.published_at == datetime(2026, 12, 1, 12, tzinfo=UTC)
    # An older job id: the link goes to the company's job page.
    assert by_id["TlKCHXDeh6"].url == "https://secran.vagas.solides.com.br/"
    assert by_id["TlKCHXDeh6"].salary_text is None


def test_server_error_stops_with_a_message():
    src, _ = source(status=500)
    result = src.fetch(None, CONFIG)
    assert result.candidates == []
    assert result.error.endswith("HTTP 500")


def test_saves_through_the_common_flow(db_session):
    src, _ = source()
    with db_session() as db:
        run = sync_service.run_sync(
            db, {"solides": src}, CONFIG, now=datetime(2026, 12, 10, tzinfo=UTC)
        )[0]
    assert run.error is None
    assert run.jobs_created + run.jobs_skipped == 3
