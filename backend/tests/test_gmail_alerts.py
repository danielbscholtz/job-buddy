"""Step 6: the Gmail job alerts (LinkedIn, Glassdoor, Indeed). The fixtures follow
real alert emails with names, addresses and tokens replaced."""

import base64
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from app.domain import WorkMode
from app.gmail.client import Message, NotConnected, to_message
from app.services import sync as sync_service
from app.sources.glassdoor import parser as glassdoor
from app.sources.gmail_alerts import GmailAlertSource, query
from app.sources.indeed import parser as indeed
from app.sources.linkedin import parser as linkedin
from app.triage_config import load_config

FIXTURES = Path(__file__).parent / "fixtures" / "gmail"
CONFIG = load_config(Path(__file__).parents[1] / "config" / "triage.example.yaml")
RECEIVED = datetime(2026, 12, 9, 20, 0, tzinfo=UTC)


def message(name: str, html: bool = False) -> Message:
    body = (FIXTURES / name).read_text()
    return Message(
        id=f"msg-{name}",
        received_at=RECEIVED,
        sender="alerts@example.com",
        subject="Alert",
        text="" if html else body,
        html=body if html else "",
    )


def test_linkedin_alert_gives_title_company_place_and_the_job_id():
    jobs = linkedin.parse(message("linkedin_alert.txt"))

    assert [(j.external_id, j.title, j.company, j.location) for j in jobs] == [
        ("4400000001", "Payroll Analyst", "Example Corp", "Brazil"),
        ("4400000002", "Business Analyst | Mid (Remoto)", "Acme Brasil", "Brazil"),
        ("4400000003", "Implementation Specialist (Hybrid)", "Northwind", "São Paulo"),
    ]
    assert jobs[0].url == "https://www.linkedin.com/jobs/view/4400000001/"
    assert jobs[0].published_at == RECEIVED
    assert jobs[0].source_ref == "gmail:msg-linkedin_alert.txt"
    assert jobs[0].description is None
    assert [j.work_mode for j in jobs] == [WorkMode.UNKNOWN, WorkMode.REMOTE, WorkMode.HYBRID]


def test_linkedin_similar_jobs_email_skips_the_header_link_and_repeats():
    jobs = linkedin.parse(message("linkedin_similar.txt"))
    assert [(j.external_id, j.title, j.company) for j in jobs] == [
        ("4400000010", "Payroll Specialist| Remoto", "Contoso")
    ]


def test_glassdoor_alert_reads_each_job_link_and_its_age():
    jobs = glassdoor.parse(message("glassdoor_alert.html", html=True))

    assert [(j.external_id, j.company, j.title) for j in jobs] == [
        ("1010000000001", "Example Corp", "Analista de Sistemas Pleno"),
        ("1010000000002", "ACME SISTEMAS LTDA", "Analista Desenvolvedor | ASP Clássico"),
        ("1010000000003", "Northwind", "Consultor SAP FI/CO"),
    ]
    assert jobs[0].location == "Brasil (remoto)"
    assert jobs[0].work_mode == WorkMode.REMOTE
    assert jobs[0].published_at == RECEIVED - timedelta(days=6)
    assert jobs[2].published_at == RECEIVED - timedelta(hours=17)
    assert "jobListingId=1010000000001" in jobs[0].url


def test_indeed_alert_reads_blocks_and_keeps_the_id_stable():
    jobs = indeed.parse(message("indeed_alert.txt"))

    assert [(j.title, j.company, j.location) for j in jobs] == [
        ("Purchasing Analyst", "Example Foods", "Remote"),
        ("Accounts Payable Clerk", "Example Foods", "Laval, QC"),
    ]
    assert jobs[0].salary_text == "$60,000 a year"
    assert jobs[0].published_at == RECEIVED - timedelta(days=2)
    assert jobs[1].published_at == RECEIVED
    assert jobs[0].url.startswith("https://engage.indeed.com/")
    # The link is personal; the id must match the same job in a later alert.
    again = indeed.parse(message("indeed_alert.txt"))
    assert [j.external_id for j in again] == [j.external_id for j in jobs]


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def test_gmail_message_parts_are_decoded():
    raw = {
        "id": "m1",
        "internalDate": str(int(RECEIVED.timestamp() * 1000)),
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": "LinkedIn <JobAlerts-noreply@linkedin.com>"},
                {"name": "Subject", "value": "Novas vagas"},
            ],
            "parts": [
                {"mimeType": "text/plain", "body": {"data": _b64("olá texto")}},
                {"mimeType": "text/html", "body": {"data": _b64("<p>olá</p>")}},
            ],
        },
    }
    msg = to_message(raw)
    assert (msg.sender, msg.subject, msg.text, msg.html) == (
        "jobalerts-noreply@linkedin.com",
        "Novas vagas",
        "olá texto",
        "<p>olá</p>",
    )
    assert msg.received_at == RECEIVED


class FakeGmail:
    def __init__(self, messages: dict[str, Message]):
        self.messages = messages
        self.queries: list[str] = []

    def search(self, q: str, limit: int = 200) -> list[str]:
        self.queries.append(q)
        return list(self.messages)

    def message(self, message_id: str) -> Message:
        return self.messages[message_id]


def test_query_asks_only_for_the_alert_senders_since_the_last_run():
    since = datetime(2026, 12, 1, tzinfo=UTC)
    assert query(["a@x.com", "b@x.com"], since) == (
        f"from:(a@x.com OR b@x.com) after:{int(since.timestamp())}"
    )


def test_alert_source_merges_emails_and_saves_through_the_common_flow(db_session):
    first = message("linkedin_alert.txt")
    second = message("linkedin_similar.txt")
    gmail = FakeGmail({first.id: first, second.id: second})
    source = GmailAlertSource("linkedin", "LinkedIn", ["a@x.com"], linkedin.parse, lambda: gmail)

    result = source.fetch(None, CONFIG)
    assert result.items_read == 2
    assert len(result.candidates) == 4
    assert "after:" in gmail.queries[0]

    with db_session() as db:
        run = sync_service.run_sync(db, {"linkedin": source}, CONFIG, now=RECEIVED)[0]
    assert run.error is None
    assert run.jobs_created + run.jobs_skipped == 4


def test_not_connected_is_reported_not_raised():
    def missing():
        raise NotConnected("Gmail não conectado: rode `uv run python -m app.gmail login`")

    source = GmailAlertSource("indeed", "Indeed", ["a@x.com"], indeed.parse, missing)
    result = source.fetch(None, CONFIG)
    assert result.candidates == []
    assert "não conectado" in result.error


def test_gmail_http_error_is_reported():
    class Broken(FakeGmail):
        def search(self, q, limit=200):
            raise httpx.ConnectError("offline")

    source = GmailAlertSource("indeed", "Indeed", ["a@x.com"], indeed.parse, lambda: Broken({}))
    assert source.fetch(None, CONFIG).error == "Gmail: ConnectError"
