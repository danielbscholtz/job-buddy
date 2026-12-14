"""Step 7: replies from companies. The fixture holds real replies, anonymized, and
three made-up ones (ids starting with m-) for invitations and tests."""

import json
from datetime import date, datetime
from pathlib import Path

import pytest

from app.domain import EmailCategory
from app.gmail.client import Message
from app.models import Job
from app.services import updates
from app.services.classifiers.rules import RulesClassifier

FIXTURE = Path(__file__).parent / "fixtures" / "replies" / "messages.json"
MESSAGES = {
    m["id"]: Message(
        id=m["id"],
        received_at=datetime.fromisoformat(m["received_at"]),
        sender=m["sender"],
        subject=m["subject"],
        text=m["text"],
        html="",
    )
    for m in json.loads(FIXTURE.read_text())["messages"]
}


class FakeGmail:
    def __init__(self, ids=None):
        self.ids = list(ids if ids is not None else MESSAGES)
        self.queries: list[str] = []

    def search(self, query: str, limit: int = 200) -> list[str]:
        self.queries.append(query)
        return self.ids

    def message(self, message_id: str) -> Message:
        return MESSAGES[message_id]


@pytest.mark.parametrize(
    ("message_id", "category"),
    [
        ("r-superside-rejection", EmailCategory.REJECTION),
        ("r-zapier-rejection", EmailCategory.REJECTION),
        ("r-posthog-rejection", EmailCategory.REJECTION),
        ("r-gupy-soft-rejection", EmailCategory.REJECTION),  # never says "infelizmente"
        ("r-deel-rejection", EmailCategory.REJECTION),
        ("r-remote-rejection", EmailCategory.REJECTION),
        ("r-gitlab-received", EmailCategory.RECEIVED),  # links to "interviews", still received
        ("r-solides-received", EmailCategory.RECEIVED),
        ("r-remote-portal-login", EmailCategory.OTHER),
        ("r-manatal-received", EmailCategory.RECEIVED),
        ("r-posthog-received", EmailCategory.RECEIVED),  # the company between the words
        ("r-lever-received", EmailCategory.RECEIVED),  # "if you are not selected..."
        ("r-spanish-rejection", EmailCategory.REJECTION),
        ("r-gupy-rejection", EmailCategory.REJECTION),
        ("r-job-board-newsletter", EmailCategory.OTHER),
        ("m-interview-invite", EmailCategory.INTERVIEW),
        ("m-assessment", EmailCategory.ASSESSMENT),
        ("m-unfortunately-monday", EmailCategory.INTERVIEW),  # a scheduling link wins
    ],
)
def test_classifies_real_replies(message_id, category):
    message = MESSAGES[message_id]
    result = RulesClassifier().classify(message.subject, message.text)
    assert result.category == category, result.signal


def _job(db, company, title, status, applied=date(2026, 12, 2)) -> Job:
    job = Job(
        source="manual",
        external_id=f"{company}-{title}",
        title=title,
        company=company,
        location="",
        work_mode="remote",
        url=f"https://example.com/{company}/{title}".replace(" ", "-"),
        status=status,
        published_at=datetime(2026, 12, 1),
        applied_at=applied,
        verdict="go",
        verdict_reasons=[],
        fit_score=0,
    )
    db.add(job)
    db.flush()
    return job


@pytest.fixture
def board(db_session):
    with db_session() as db:
        jobs = {
            "superside": _job(db, "Superside", "AI Enablement and Learning Specialist", "applied"),
            "zapier": _job(db, "Zapier", "Finance Manager (Marketing FP&A)", "applied"),
            "posthog": _job(db, "PostHog", "Technical Support Engineer", "applied"),
            "deel_ops": _job(db, "Deel", "Operations Manager | LATAM", "applied"),
            "deel_impl": _job(db, "Deel", "Implementation Consultant | LATAM", "rejected"),
            "remote_gtm": _job(db, "Remote", "GTM Product Specialist", "rejected"),
            "remote_treasury": _job(db, "Remote", "Senior Treasury Analyst", "applied"),
            "gitlab": _job(db, "GitLab", "Customer Success LATAM", "applied"),
            "ahlex": _job(db, "Ahlex", "Desenvolvedor(a) Júnior (C# / .NET)", "applied"),
            "acme": _job(db, "Acme Fintech", "Treasury Analyst", "applied"),
            "found": _job(db, "Zapier", "Something still in Encontradas", "new", None),
        }
        db.commit()
        return {k: v.id for k, v in jobs.items()}


def _check(db_session, gmail=None):
    gmail = gmail or FakeGmail()
    with db_session() as db:
        run = updates.check(db, client_factory=lambda: gmail, first_days=30)
        events = {e.gmail_message_id: e for e in updates.list_updates(db, None)}
    return run, events, gmail


def test_check_suggests_only_what_is_new(db_session, board):
    run, events, gmail = _check(db_session)

    assert (run.source, run.items_read, run.error) == ("gmail_updates", 18, None)
    assert run.jobs_created == len(events) == 11
    expected = {
        "r-superside-rejection": ("superside", "rejected"),
        "r-zapier-rejection": ("zapier", "rejected"),
        "r-posthog-rejection": ("posthog", "rejected"),
        "r-gupy-soft-rejection": (None, "rejected"),  # no such job: to link by hand
        "r-manatal-received": (None, "applied"),
        "r-lever-received": (None, "applied"),  # no Okendo job on this board
        "r-spanish-rejection": (None, "rejected"),
        "r-gupy-rejection": (None, "rejected"),
        "m-interview-invite": ("acme", "interviewing"),
        "m-assessment": ("acme", "in_progress"),
        "m-unfortunately-monday": ("acme", "interviewing"),
    }
    assert set(events) == set(expected)
    for message_id, (job, status) in expected.items():
        event = events[message_id]
        assert event.job_id == (board[job] if job else None), message_id
        assert event.suggested_status == status
        assert len(event.snippet) <= updates.SNIPPET_LENGTH

    # Left out: the rejections already on the board (Deel, Remote), the confirmations
    # for jobs already in Candidatei (GitLab, Ahlex) and the portal login.
    query = gmail.queries[0]
    assert '"zapier"' in query and "hire.lever.co" in query
    assert "-from:jobalerts-noreply@linkedin.com" in query
    assert "-from:jobs-noreply@linkedin.com" not in query


def test_title_picks_the_job_at_the_same_company(db_session, board):
    message = MESSAGES["r-deel-rejection"]
    with db_session() as db:
        jobs = list(db.query(Job).filter(Job.company == "Deel"))
        job = updates.match_job(jobs, message.sender, message.subject, message.text)
    assert job.id == board["deel_impl"]


def test_a_common_word_in_the_text_does_not_link_a_company(db_session, board):
    message = MESSAGES["r-manatal-received"]  # "(Latin America - Remote)"
    with db_session() as db:
        jobs = list(db.query(Job))
        assert updates.match_job(jobs, message.sender, message.subject, message.text) is None
        # The agency never names the company, but the whole title is there.
        hive = _job(db, "TheHiveCareers", "Accountant (Latin America - Remote)", "applied")
        found = updates.match_job([*jobs, hive], message.sender, message.subject, message.text)
        assert found is hive


def test_a_second_check_reads_from_the_last_one_and_adds_nothing(db_session, board):
    gmail = FakeGmail()
    _check(db_session, gmail)
    run, events, _ = _check(db_session, gmail)
    assert (run.jobs_created, len(events)) == (0, 11)
    first, second = (int(q.split()[0].removeprefix("after:")) for q in gmail.queries)
    assert second > first  # the first looked 30 days back, the second from the first


def test_gmail_not_connected_is_logged_on_the_run(db_session, board):
    def not_connected():
        raise updates.NotConnected("Gmail não conectado")

    with db_session() as db:
        run = updates.check(db, client_factory=not_connected)
    assert (run.items_read, run.error) == (0, "Gmail não conectado")


@pytest.fixture
def checked(client, db_session, board):
    _check(db_session)
    pending = client.get("/api/updates").json()
    return {u["gmail_message_id"]: u for u in pending}


def test_list_and_count(client, checked):
    assert client.get("/api/updates/count").json() == {"pending": 11}
    update = checked["r-zapier-rejection"]
    assert update["category"] == "rejection" and update["suggested_status"] == "rejected"
    assert update["job"]["company"] == "Zapier" and update["job"]["status"] == "applied"
    assert update["gmail_url"].endswith("#all/r-zapier-rejection")
    received = [u["received_at"] for u in checked.values()]
    assert list(checked.values()) and received == sorted(received, reverse=True)


def test_board_marks_the_card_with_a_reply(client, checked, board):
    cards = {c["id"]: c for col in client.get("/api/board").json()["columns"] for c in col["cards"]}
    assert cards[board["zapier"]]["has_pending_update"] is True
    assert cards[board["gitlab"]]["has_pending_update"] is False


def test_accept_moves_the_job_and_notes_the_email(client, checked, board):
    update = checked["r-zapier-rejection"]
    response = client.post(f"/api/updates/{update['id']}/accept")
    assert response.status_code == 200 and response.json()["state"] == "accepted"

    job = client.get(f"/api/jobs/{board['zapier']}").json()
    assert job["status"] == "rejected"
    assert job["notes"][-1]["body"] == "E-mail de 07/12/2026 (recusa): Zapier Application Update"
    assert client.get("/api/updates/count").json() == {"pending": 10}

    again = client.post(f"/api/updates/{update['id']}/accept")
    assert again.status_code == 409


def test_unlinked_reply_must_be_linked_before_accepting(client, checked, board):
    update = checked["r-gupy-soft-rejection"]
    refused = client.post(f"/api/updates/{update['id']}/accept")
    assert refused.status_code == 422
    assert refused.json()["detail"][0] == {
        "field": "job_id",
        "message": "Vincule o e-mail a uma vaga antes de aceitar",
    }

    linked = client.patch(f"/api/updates/{update['id']}", json={"job_id": board["found"]})
    assert linked.json()["job"]["id"] == board["found"]
    client.post(f"/api/updates/{update['id']}/accept")
    assert client.get(f"/api/jobs/{board['found']}").json()["status"] == "rejected"


def test_correct_the_category_or_dismiss(client, checked, board):
    update = checked["m-unfortunately-monday"]
    fixed = client.patch(f"/api/updates/{update['id']}", json={"category": "rejection"})
    assert fixed.json()["suggested_status"] == "rejected"

    dismissed = client.post(f"/api/updates/{update['id']}/dismiss").json()
    assert dismissed["state"] == "dismissed"
    assert client.get(f"/api/jobs/{board['acme']}").json()["status"] == "applied"
    history = client.get("/api/updates", params={"state": "dismissed"}).json()
    assert [u["id"] for u in history] == [update["id"]]


def test_accepting_a_confirmation_dates_the_application(client, db_session, board):
    message = MESSAGES["r-gitlab-received"]
    with db_session() as db:
        job = db.get(Job, board["found"])
        job.company = "GitLab"  # a job still in Encontradas, linked by the reply
        event = updates.save_message(db, message, [job], RulesClassifier())
        db.commit()
    client.post(f"/api/updates/{event.id}/accept")
    job = client.get(f"/api/jobs/{board['found']}").json()
    assert (job["status"], job["applied_at"]) == ("applied", "2026-12-03")


def test_sync_one_runs_only_the_replies(client):
    runs = client.post("/api/sync/gmail_updates").json()
    assert [r["source"] for r in runs] == ["gmail_updates"]
