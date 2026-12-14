"""Fill a separate demo database with made-up jobs, so the app runs without Gmail.

    cd backend
    uv run python scripts/seed.py            # creates demo.db (replaced if it exists)
    DATABASE_URL=sqlite:///./demo.db SYNC_INTERVAL_HOURS=0 \
        uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

Every company, person and listing here is fictional. The script never touches
job_buddy.db, the database with your real applications.
"""

import argparse
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.db import make_engine  # noqa: E402
from app.domain import (  # noqa: E402
    DiscardReason,
    EmailCategory,
    JobStatus,
    UpdateState,
    Verdict,
    WorkMode,
)
from app.models import (  # noqa: E402
    DiscardedJob,
    EmailEvent,
    Favorite,
    Job,
    JobNote,
    SyncRun,
)

NOW = datetime.now(UTC).replace(microsecond=0)
TODAY = date.today()

# title, company, source, location, salary, days since published, track, verdict,
# fit score, reasons, status, days since applied (None: not applied)
JOBS: list[tuple] = [
    (
        "Junior Data Analyst",
        "Tallybird",
        "himalayas",
        "Remote, Brazil",
        "USD 2,500/month",
        1,
        "data",
        Verdict.GO,
        11,
        [],
        JobStatus.NEW,
        None,
    ),
    (
        "Data Analyst, Payments",
        "Orbita Pay",
        "weworkremotely",
        "Remote, Americas",
        "USD 40k-55k/year",
        2,
        "data",
        Verdict.GO,
        9,
        [],
        JobStatus.NEW,
        None,
    ),
    (
        "Analista de Dados Jr",
        "Brasa Pagamentos",
        "gupy",
        "Remoto, Brasil",
        "R$ 5.500",
        0,
        "data",
        Verdict.GO,
        8,
        [],
        JobStatus.NEW,
        None,
    ),
    (
        "Customer Success Specialist",
        "Lumen Payroll",
        "linkedin",
        "Remote, LATAM",
        None,
        3,
        "customer",
        Verdict.GO_CAVEATS,
        7,
        ["Falta: HubSpot admin experience"],
        JobStatus.NEW,
        None,
    ),
    (
        "Analytics Engineer (Junior)",
        "Cobalto Bank",
        "empresas",
        "Remote, Brazil",
        "USD 3,000/month",
        4,
        "data",
        Verdict.GO_CAVEATS,
        7,
        ["Parcial: dbt in production"],
        JobStatus.NEW,
        None,
    ),
    (
        "Technical Support Analyst",
        "Nimbo Software",
        "glassdoor",
        "Remote",
        None,
        5,
        "customer",
        Verdict.GO,
        6,
        [],
        JobStatus.NEW,
        None,
    ),
    (
        "Support Specialist, Billing",
        "Quillpay",
        "indeed",
        "Remote, worldwide",
        "USD 2,200/month",
        6,
        "customer",
        Verdict.GO_CAVEATS,
        5,
        ["Falta: weekend on-call rotation"],
        JobStatus.NEW,
        None,
    ),
    (
        "Data Analyst",
        "Arara Saúde",
        "solides",
        "Remoto, Brasil",
        "R$ 6.000",
        2,
        "data",
        Verdict.GO,
        6,
        [],
        JobStatus.NEW,
        None,
    ),
    (
        "Analista de BI",
        "Veridia Logística",
        "manual",
        "Remoto, Brasil",
        None,
        7,
        None,
        Verdict.REVIEW,
        0,
        [],
        JobStatus.NEW,
        None,
    ),
    (
        "Senior Data Analyst",
        "Mapletree Analytics",
        "himalayas",
        "Remote, Brazil",
        None,
        1,
        "data",
        Verdict.NO_GO,
        0,
        ["Título bloqueado: senior"],
        JobStatus.NEW,
        None,
    ),
    (
        "Data Analyst",
        "Pinecrest Credit",
        "himalayas",
        "Remote, Brazil",
        "USD 3,200/month",
        12,
        "data",
        Verdict.GO,
        9,
        [],
        JobStatus.APPLIED,
        9,
    ),
    (
        "Customer Success Associate",
        "Fernweh Labs",
        "weworkremotely",
        "Remote, Americas",
        None,
        15,
        "customer",
        Verdict.GO,
        7,
        [],
        JobStatus.APPLIED,
        12,
    ),
    (
        "Junior Analytics Analyst",
        "Copperfield Credit",
        "linkedin",
        "Remote, LATAM",
        None,
        20,
        "data",
        Verdict.GO_CAVEATS,
        6,
        ["Parcial: Looker"],
        JobStatus.APPLIED,
        4,
    ),
    (
        "Analista de Dados Pleno",
        "Ipê Investimentos",
        "gupy",
        "Remoto, Brasil",
        "R$ 8.000",
        18,
        "data",
        Verdict.GO,
        8,
        [],
        JobStatus.IN_PROGRESS,
        14,
    ),
    (
        "Support Operations Analyst",
        "Harborline",
        "empresas",
        "Remote, Brazil",
        "USD 2,800/month",
        25,
        "customer",
        Verdict.GO,
        7,
        [],
        JobStatus.INTERVIEWING,
        19,
    ),
    (
        "Data Analyst, Risk",
        "Saguaro Finance",
        "glassdoor",
        "Remote, Americas",
        "USD 45k/year",
        30,
        "data",
        Verdict.GO,
        9,
        [],
        JobStatus.OFFER,
        26,
    ),
    (
        "Customer Support Analyst",
        "Kestrel HR",
        "himalayas",
        "Remote, worldwide",
        None,
        28,
        "customer",
        Verdict.GO,
        6,
        [],
        JobStatus.REJECTED,
        22,
    ),
    (
        "Data Analyst",
        "Bluefjord",
        "indeed",
        "Remote, Europe time zones",
        None,
        9,
        "data",
        Verdict.GO_CAVEATS,
        4,
        ["Fuso: Europe only"],
        JobStatus.DISCARDED,
        None,
    ),
]

DESCRIPTION = (
    "{company} is a made-up company used by the Job Buddy demo.\n\n"
    "What you will do\n"
    "- Build and maintain dashboards for the operations and finance teams.\n"
    "- Answer ad hoc questions with SQL and Python.\n"
    "- Work with support to find patterns in customer tickets.\n\n"
    "What we look for\n"
    "- 1 to 3 years in a similar role.\n"
    "- SQL and spreadsheets; Python is a plus.\n"
    "- Good written English; we work async across time zones.\n\n"
    "Fully remote, paid in USD, flexible hours."
)

AI_REQUIREMENTS = [
    {
        "text": "1 to 3 years in a similar role",
        "kind": "experience",
        "required": True,
        "status": "met",
        "evidence": "2 years as data analyst",
    },
    {
        "text": "SQL",
        "kind": "skill",
        "required": True,
        "status": "met",
        "evidence": "SQL (PostgreSQL)",
    },
    {
        "text": "Good written English",
        "kind": "language",
        "required": True,
        "status": "met",
        "evidence": "English: advanced",
    },
    {
        "text": "dbt in production",
        "kind": "tool",
        "required": True,
        "status": "partial",
        "evidence": "dbt in a personal project",
    },
    {
        "text": "Python",
        "kind": "skill",
        "required": False,
        "status": "met",
        "evidence": "Python (pandas)",
    },
]


def database_url(path: Path) -> str:
    return f"sqlite:///{path}"


def build(db: Session) -> None:
    jobs: dict[str, Job] = {}
    for n, row in enumerate(JOBS, start=1):
        (
            title,
            company,
            source,
            location,
            salary,
            days_ago,
            track,
            verdict,
            fit,
            reasons,
            status,
            applied_days,
        ) = row
        published = NOW - timedelta(days=days_ago, hours=n)
        changed = NOW - timedelta(days=applied_days or days_ago, hours=n)
        job = Job(
            source=source,
            external_id=f"demo-{n}",
            title=title,
            company=company,
            location=location,
            work_mode=WorkMode.REMOTE,
            url=f"https://example.com/jobs/demo-{n}",
            salary_text=salary,
            description=DESCRIPTION.format(company=company),
            status=status,
            published_at=published,
            applied_at=TODAY - timedelta(days=applied_days) if applied_days else None,
            verdict=verdict,
            verdict_reasons=reasons,
            fit_score=fit,
            track=track,
            created_at=published,
            status_changed_at=changed,
        )
        db.add(job)
        jobs[company] = job
    db.flush()

    analysed = jobs["Cobalto Bank"]
    analysed.ai_verdict = Verdict.GO_CAVEATS
    analysed.ai_coverage = 88
    analysed.ai_summary = (
        "Strong match on SQL, English and years of experience; dbt is only from a personal project."
    )
    analysed.ai_requirements = AI_REQUIREMENTS
    analysed.ai_model = "claude-haiku-5-5"
    analysed.ai_checked_at = NOW - timedelta(days=3)
    for company, coverage in (("Tallybird", 100), ("Orbita Pay", 95), ("Lumen Payroll", 80)):
        jobs[company].ai_coverage = coverage

    for company in ("Orbita Pay", "Harborline"):
        db.add(Favorite(job_id=jobs[company].id))

    db.add(
        DiscardedJob(
            job_id=jobs["Bluefjord"].id, previous_status=JobStatus.NEW, reason=DiscardReason.MANUAL
        )
    )

    notes = {
        "Pinecrest Credit": "Applied with the data CV. Referral from a former colleague.",
        "Ipê Investimentos": "Teste técnico de SQL enviado; prazo de 5 dias.",
        "Harborline": "First call went well. Next: panel with the support lead on Thursday.",
        "Saguaro Finance": "Offer: USD 45k/year, start next month. Answer by Friday.",
        "Kestrel HR": "Rejected after the take-home. Feedback: more SQL window functions.",
    }
    for company, body in notes.items():
        db.add(
            JobNote(job_id=jobs[company].id, body=body, created_at=jobs[company].status_changed_at)
        )

    db.add_all(
        [
            EmailEvent(
                gmail_message_id="demo-reply-1",
                received_at=NOW - timedelta(hours=5),
                sender="Fernweh Labs Recruiting <no-reply@fernweh-labs.example>",
                subject="Next steps for Customer Success Associate",
                snippet="Hi Alex, thanks for applying! We would like to invite you to a 30 minute "
                "call with our team. Please pick a time that works for you.",
                category=EmailCategory.INTERVIEW,
                job_id=jobs["Fernweh Labs"].id,
                suggested_status=JobStatus.INTERVIEWING,
                state=UpdateState.PENDING,
            ),
            EmailEvent(
                gmail_message_id="demo-reply-2",
                received_at=NOW - timedelta(days=1, hours=2),
                sender="Copperfield Credit <jobs@copperfield-credit.example>",
                subject="Your application to Copperfield Credit",
                snippet="Thank you for your interest. Unfortunately we have decided to move "
                "forward with other candidates for this position.",
                category=EmailCategory.REJECTION,
                job_id=jobs["Copperfield Credit"].id,
                suggested_status=JobStatus.REJECTED,
                state=UpdateState.PENDING,
            ),
        ]
    )

    sources = (
        "himalayas",
        "gupy",
        "solides",
        "weworkremotely",
        "empresas",
        "linkedin",
        "glassdoor",
        "indeed",
        "gmail_updates",
    )
    for hours_ago in (4, 8):
        for i, source in enumerate(sources):
            started = NOW - timedelta(hours=hours_ago, minutes=10 - i)
            created = (
                sum(1 for job in jobs.values() if job.source == source) if hours_ago == 8 else 0
            )
            db.add(
                SyncRun(
                    source=source,
                    started_at=started,
                    finished_at=started + timedelta(seconds=20 + 3 * i),
                    items_read=12 + 7 * i,
                    jobs_created=created,
                    jobs_skipped=3 + i,
                )
            )
    db.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--db",
        default=str(BACKEND / "demo.db"),
        help="SQLite file to create (default: backend/demo.db)",
    )
    path = Path(parser.parse_args().db).resolve()
    if path.name == "job_buddy.db":
        sys.exit("Refusing to overwrite job_buddy.db: pick another file with --db.")
    path.unlink(missing_ok=True)

    url = database_url(path)
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    engine = make_engine(url)
    with Session(engine) as db:
        build(db)
    engine.dispose()
    print(f"Demo database ready: {path} ({len(JOBS)} made-up jobs).")


if __name__ == "__main__":
    main()
