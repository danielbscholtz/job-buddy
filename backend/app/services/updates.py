"""Replies from companies: read them in Gmail, classify them, link each to a job and
keep it as a suggestion. Nothing changes on the board until the person accepts.

Runs with every collection as one more source in sync_runs (gmail_updates). Only
sender, subject, date, a short snippet and the message id are stored, never the body.
"""

import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parseaddr

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.domain import EmailCategory, JobStatus, UpdateState
from app.errors import ApiError, ConflictError, NotFoundError
from app.gmail.client import GmailClient, Message, NotConnected, load_credentials
from app.models import EmailEvent, Job, JobNote, SyncRun, utcnow
from app.services.classifiers import SUGGESTED_STATUS, Classifier
from app.services.classifiers.rules import RulesClassifier, normalize
from app.services.jobs import change_status, get_job
from app.services.sync import last_success
from app.text import html_to_text

SOURCE_KEY = "gmail_updates"
MAX_EMAILS = 300
SNIPPET_LENGTH = 300

# Recruiting systems that send on behalf of many companies.
ATS_SENDERS = [
    "greenhouse-mail.io",
    "greenhouse.io",
    "greenhouse-jobs.com",
    "hire.lever.co",
    "ashbyhq.com",
    "myworkday.com",
    "smartrecruiters.com",
    "gupy.com.br",
    "solides.com",
    "bamboohr.com",
    "pandape.com.br",
    "manatal.com",
    "bizneo.com",
    "workable.com",
    "recruitee.com",
    "teamtailor.com",
    "jobs-noreply@linkedin.com",
]
# Mail hosts and ATS domains say nothing about the company.
_GENERIC_DOMAIN_PARTS = {
    "com", "br", "io", "co", "net", "org", "mail", "email", "mg", "apply", "hire", "jobs",
    "us", "eu", "app", "notifications", "gmail", "greenhouse", "lever", "ashbyhq",
    "myworkday", "smartrecruiters", "gupy", "solides", "bamboohr", "pandape", "manatal",
    "bizneo", "workable", "recruitee", "teamtailor", "linkedin",
}  # fmt: skip
_AUTOMATED_SENDER = re.compile(r"no-?reply|do-?not-?reply|notifications?|system@|mailer", re.I)
_COMPANY_SUFFIX = re.compile(
    r"[,.]?\s+(inc|llc|ltd|ltda|s\.?a\.?|gmbh|corp|co|plc|me|eireli)\.?$", re.I
)
_TITLE_STOPWORDS = {"and", "the", "for", "de", "da", "do", "em", "com", "e", "of", "a", "o"}
# Statuses a reply can be about.
LINKABLE = (
    JobStatus.APPLIED,
    JobStatus.IN_PROGRESS,
    JobStatus.INTERVIEWING,
    JobStatus.OFFER,
    JobStatus.REJECTED,
)
_RANK = {
    JobStatus.APPLIED: 1,
    JobStatus.IN_PROGRESS: 2,
    JobStatus.INTERVIEWING: 3,
    JobStatus.OFFER: 4,
}

_lock = threading.Lock()


# --- linking -------------------------------------------------------------------------


def company_key(company: str) -> str:
    return _COMPANY_SUFFIX.sub("", company.strip()).lower()


def _domain_words(sender: str) -> set[str]:
    """The company-looking parts of the sender's domain: "jobs.acme-fintech.com" gives
    acme, fintech and acmefintech."""
    address = parseaddr(sender)[1].lower()
    labels = address.rpartition("@")[2].split(".")
    words = {part for label in labels for part in label.split("-")}
    words |= {label.replace("-", "") for label in labels}
    return {w for w in words if w and w not in _GENERIC_DOMAIN_PARTS}


def _mentions(text: str, phrase: str) -> bool:
    return bool(re.search(rf"(?<![\w]){re.escape(phrase)}(?![\w])", text))


def _title_words(title: str) -> list[str]:
    return [
        w
        for w in re.findall(r"[\w&+#.]+", title.lower())
        if len(w) > 1 and w not in _TITLE_STOPWORDS
    ]


def _title_overlap(title: str, text: str) -> float:
    words = _title_words(title)
    if not words:
        return 0.0
    return sum(1 for w in words if _mentions(text, w)) / len(words)


def match_job(jobs: list[Job], sender: str, subject: str, text: str) -> Job | None:
    """The job the reply is about: its company in the sender's domain, the subject or
    the text, then the title to choose among jobs at the same company."""
    subject_n, text_n = normalize(subject), normalize(text)
    domain = _domain_words(sender)
    best: tuple[float, datetime, Job] | None = None
    for job in jobs:
        key = company_key(job.company)
        if not key:
            continue
        compact = re.sub(r"[^a-z0-9]", "", key)
        overlap = _title_overlap(job.title, f"{subject_n} {text_n}")
        strong = (4 if compact and compact in domain else 0) + (
            3 if _mentions(subject_n, key) else 0
        )
        # The name in the text alone is weak: "Remote" is a company and a word. It
        # counts only when the text also names the job.
        weak = 1 if _mentions(text_n, key) and (strong or overlap >= 0.5) else 0
        # Without the company, only the whole title, three words or more, is enough
        # ("Accountant (Latin America - Remote)" sent by a recruiting agency).
        exact_title = overlap == 1 and len(_title_words(job.title)) >= 3
        if strong + weak == 0 and not exact_title:
            continue
        score = strong + weak + 3 * overlap
        when = job.applied_at or job.created_at
        order = datetime(when.year, when.month, when.day) if when else datetime.min
        if best is None or (score, order) > (best[0], best[1]):
            best = (score, order, job)
    return best[2] if best else None


def _from_the_company(job: Job | None, sender: str) -> bool:
    """A person at the company's own domain: an unclear reply worth a look."""
    if job is None or _AUTOMATED_SENDER.search(parseaddr(sender)[1]):
        return False
    compact = re.sub(r"[^a-z0-9]", "", company_key(job.company))
    return bool(compact) and compact in _domain_words(sender)


def worth_suggesting(job: Job | None, suggested: JobStatus | None) -> bool:
    """Only moves forward: a confirmation for a job already in Entrevista, or a
    rejection for one already rejected, is news to nobody."""
    if job is None or suggested is None:
        return True
    if job.status == JobStatus.REJECTED:
        return False
    if suggested == JobStatus.REJECTED:
        return True
    return _RANK.get(suggested, 0) > _RANK.get(JobStatus(job.status), 0)


# --- reading Gmail -------------------------------------------------------------------


def query(companies: list[str], exclude: list[str], since: datetime) -> str:
    wanted = [f"from:({' OR '.join(ATS_SENDERS)})"]
    wanted += [f'"{c}"' for c in companies if c]
    excluded = " ".join(f"-from:{s}" for s in exclude)
    return f"after:{int(since.timestamp())} -in:sent {excluded} ({' OR '.join(wanted)})".replace(
        "  ", " "
    )


def snippet(text: str) -> str:
    flat = re.sub(r"\[[^\]]*\]\([^)]*\)|https?://\S+", "", text)  # links say nothing here
    flat = re.sub(r"\s+", " ", flat).strip()
    return flat if len(flat) <= SNIPPET_LENGTH else flat[: SNIPPET_LENGTH - 1].rstrip() + "…"


def _body(message: Message) -> str:
    return message.text.strip() or html_to_text(message.html)


@dataclass
class CheckResult:
    read: int
    created: int
    skipped: int
    error: str | None = None


def save_message(
    db: Session, message: Message, jobs: list[Job], classifier: Classifier
) -> EmailEvent | None:
    """Classifies one email and keeps it as a suggestion; None when it says nothing new."""
    if db.scalar(select(EmailEvent.id).where(EmailEvent.gmail_message_id == message.id)):
        return None
    text = _body(message)
    found = classifier.classify(message.subject, text)
    job = match_job(jobs, message.sender, message.subject, text)
    suggested = SUGGESTED_STATUS[found.category]
    if found.category == EmailCategory.OTHER and not _from_the_company(job, message.sender):
        return None  # newsletters, job boards, portal logins, ATS marketing
    if not worth_suggesting(job, suggested):
        return None
    event = EmailEvent(
        gmail_message_id=message.id,
        received_at=message.received_at,
        sender=message.sender[:300],
        subject=message.subject[:500],
        snippet=snippet(text),
        category=found.category,
        job_id=job.id if job else None,
        suggested_status=suggested,
        state=UpdateState.PENDING,
    )
    db.add(event)
    db.flush()
    return event


def check(
    db: Session,
    client_factory: Callable[[], GmailClient] | None = None,
    classifier: Classifier | None = None,
    first_days: int | None = None,
) -> SyncRun:
    """Reads the replies since the last good check and logs the run in sync_runs."""
    if not _lock.acquire(blocking=False):
        raise ConflictError("Já existe uma verificação de respostas em andamento")
    try:
        run = SyncRun(source=SOURCE_KEY, started_at=utcnow())
        db.add(run)
        db.commit()
        result = _check(db, client_factory, classifier or RulesClassifier(), first_days)
        run.items_read, run.jobs_created, run.jobs_skipped = (
            result.read,
            result.created,
            result.skipped,
        )
        run.error = result.error
        run.finished_at = utcnow()
        db.commit()
        return run
    finally:
        _lock.release()


def _check(db, client_factory, classifier, first_days) -> CheckResult:
    days = first_days if first_days is not None else settings.gmail_updates_first_days
    since = last_success(db, SOURCE_KEY) or datetime.now(UTC) - timedelta(days=days)
    jobs = list(db.scalars(select(Job).where(Job.status.in_(LINKABLE))))
    companies = sorted({company_key(j.company) for j in jobs} - {""})
    exclude = [
        s
        for s in settings.gmail_glassdoor_senders
        + settings.gmail_indeed_senders
        + settings.gmail_linkedin_senders
        if s != "jobs-noreply@linkedin.com"  # also sends "your application was sent"
    ]
    factory = client_factory or (lambda: GmailClient(load_credentials()))
    try:
        gmail = factory()
        ids = gmail.search(query(companies, exclude, since), limit=MAX_EMAILS)
    except NotConnected as error:
        return CheckResult(0, 0, 0, str(error))
    except httpx.HTTPError as error:
        return CheckResult(0, 0, 0, f"Gmail: {type(error).__name__}")
    created = skipped = failed = 0
    for message_id in ids:
        try:
            message = gmail.message(message_id)
        except (httpx.HTTPError, ValueError, KeyError):
            failed += 1
            continue
        if save_message(db, message, jobs, classifier):
            created += 1
        else:
            skipped += 1
    db.commit()
    error = f"{failed} e-mail(s) não lidos" if failed else None
    return CheckResult(len(ids), created, skipped, error)


# --- the Atualizações screen -----------------------------------------------------------


def list_updates(db: Session, state: UpdateState | None = UpdateState.PENDING) -> list[EmailEvent]:
    query_ = select(EmailEvent).order_by(EmailEvent.received_at.desc())
    if state is not None:
        query_ = query_.where(EmailEvent.state == state)
    return list(db.scalars(query_))


def count_pending(db: Session) -> int:
    return db.scalar(
        select(func.count()).select_from(EmailEvent).where(EmailEvent.state == UpdateState.PENDING)
    )


def get_update(db: Session, update_id: int) -> EmailEvent:
    event = db.get(EmailEvent, update_id)
    if event is None:
        raise NotFoundError("Atualização não encontrada")
    return event


def _pending(event: EmailEvent) -> None:
    if event.state != UpdateState.PENDING:
        raise ConflictError("Essa atualização já foi resolvida")


def accept(db: Session, update_id: int) -> EmailEvent:
    """Moves the job to the suggested status and notes where that came from."""
    event = get_update(db, update_id)
    _pending(event)
    if event.job_id is None:
        raise ApiError("Vincule o e-mail a uma vaga antes de aceitar", field="job_id")
    job = get_job(db, event.job_id)
    if event.suggested_status:
        had_date = job.applied_at is not None
        change_status(job, JobStatus(event.suggested_status))
        if event.suggested_status == JobStatus.APPLIED and not had_date:
            job.applied_at = event.received_at.date()  # the day the company confirmed
    day = event.received_at.strftime("%d/%m/%Y")
    db.add(JobNote(job_id=job.id, body=f"E-mail de {day} ({_label(event)}): {event.subject}"))
    event.state = UpdateState.ACCEPTED
    db.commit()
    return event


def dismiss(db: Session, update_id: int) -> EmailEvent:
    event = get_update(db, update_id)
    _pending(event)
    event.state = UpdateState.DISMISSED
    db.commit()
    return event


def edit(
    db: Session,
    update_id: int,
    job_id: int | None = None,
    category: EmailCategory | None = None,
    unlink: bool = False,
) -> EmailEvent:
    """Links the reply to another job, or corrects its category (and so the status)."""
    event = get_update(db, update_id)
    _pending(event)
    if job_id is not None:
        get_job(db, job_id)
        event.job_id = job_id
    elif unlink:
        event.job_id = None
    if category is not None:
        event.category = category
        event.suggested_status = SUGGESTED_STATUS[category]
    db.commit()
    return event


_LABELS = {
    EmailCategory.REJECTION: "recusa",
    EmailCategory.INTERVIEW: "entrevista",
    EmailCategory.ASSESSMENT: "teste técnico",
    EmailCategory.RECEIVED: "candidatura recebida",
    EmailCategory.OTHER: "outro",
}


def _label(event: EmailEvent) -> str:
    return _LABELS.get(EmailCategory(event.category), event.category)
