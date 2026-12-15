"""Runs the sources: fetch, filter, save new jobs once, triage them, log each run."""

import threading
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain import MANUAL_SOURCE, JobStatus, Verdict
from app.errors import ConflictError, NotFoundError
from app.models import Job, SyncRun, utcnow
from app.services.ai_triage import ai_reasons, claude_note, merged_verdict
from app.services.collection import rejection
from app.services.company_sites import SiteReader, SiteState, make_reader, state_of
from app.services.triage import ALWAYS_GO_REASON, TriageInput, triage
from app.sources.base import JobCandidate, Source
from app.triage_config import TriageConfig
from app.urls import clean_job_url

# One run at a time: two runs could both read a job as new and insert it twice.
_lock = threading.Lock()


def _aware(value: datetime) -> datetime:
    # SQLite gives back naive datetimes; they were stored in UTC.
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def last_success(db: Session, source: str) -> datetime | None:
    started = db.scalar(
        select(SyncRun.started_at)
        .where(SyncRun.source == source, SyncRun.error.is_(None), SyncRun.finished_at.is_not(None))
        .order_by(SyncRun.started_at.desc())
        .limit(1)
    )
    return _aware(started) if started else None


def _triage_input(job: Job, candidate: JobCandidate | None = None) -> TriageInput:
    return TriageInput(
        title=job.title,
        location=job.location,
        work_mode=job.work_mode,
        description=job.description,
        salary_text=job.salary_text,
        currency=candidate.currency if candidate else None,
        location_restrictions=candidate.location_restrictions if candidate else [],
    )


def _apply(job: Job, config: TriageConfig, candidate: JobCandidate | None = None) -> None:
    result = triage(_triage_input(job, candidate), config)
    job.track = result.track
    job.fit_score = result.fit_score
    if result.verdict != Verdict.NO_GO and job.ai_verdict:
        # Passed the rules and Claude already read it: the stricter of the two decides,
        # except that a job its track always lets in drops to GO with caveats at most.
        always_go = ALWAYS_GO_REASON in result.reasons
        job.verdict = merged_verdict(result.verdict, job.ai_verdict, always_go)
        note = claude_note(job.ai_verdict, job.ai_coverage) if always_go else []
        job.verdict_reasons = note + ai_reasons(job.ai_requirements) + result.reasons
    else:
        job.verdict = result.verdict
        job.verdict_reasons = result.reasons


def _clean_url(url: str) -> str | None:
    try:
        return clean_job_url(url)
    except ValueError:
        return None


def _save(
    db: Session, source: Source, candidates: list[JobCandidate], config: TriageConfig, now: datetime
) -> tuple[int, int]:
    created = skipped = 0
    for candidate in candidates:
        url = _clean_url(candidate.url)
        exists = db.scalar(
            select(Job.id).where(
                (Job.source == source.key) & (Job.external_id == candidate.external_id)
                | (Job.url == url)
            )
        )
        # The same job again: from another source (Himalayas and the company's own
        # site) or reposted on the same one under a new id (Glassdoor does this).
        twin = db.scalar(
            select(Job.id).where(
                func.lower(Job.company) == candidate.company.strip().lower(),
                func.lower(Job.title) == candidate.title.strip().lower(),
            )
        )
        if url is None or exists or twin or rejection(candidate, config, now):
            skipped += 1
            continue
        job = Job(
            source=source.key,
            external_id=candidate.external_id,
            title=candidate.title[:300],
            company=candidate.company[:200],
            location=candidate.location[:200],
            work_mode=candidate.work_mode,
            url=url,
            salary_text=candidate.salary_text,
            description=candidate.description,
            published_at=candidate.published_at,
            source_ref=(candidate.source_ref or "")[:200] or None,
        )
        _apply(job, config, candidate)
        db.add(job)
        db.flush()
        created += 1
    return created, skipped


def _run_one(db: Session, source: Source, config: TriageConfig, now: datetime | None) -> SyncRun:
    run = SyncRun(source=source.key, started_at=utcnow())
    db.add(run)
    db.commit()
    try:
        result = source.fetch(last_success(db, source.key), config)
        run.items_read = result.items_read
        run.jobs_created, run.jobs_skipped = _save(
            db, source, result.candidates, config, now or utcnow()
        )
        # A partial read keeps its jobs but is not a success, so the next run starts
        # from the last complete one and finds what this one missed.
        run.error = result.error[:2000] if result.error else None
    except Exception as error:  # noqa: BLE001 - any failure is logged on the run, not raised
        db.rollback()
        run = db.get(SyncRun, run.id)
        first_line = next(iter(str(error).splitlines()), "")
        run.error = f"{type(error).__name__}: {first_line}"[:2000]
    run.finished_at = utcnow()
    db.commit()
    return run


def run_sync(
    db: Session,
    sources: dict[str, Source],
    config: TriageConfig,
    only: str | None = None,
    now: datetime | None = None,
) -> list[SyncRun]:
    """Runs every source (or only one). A failing source is logged and the others go on."""
    if only is not None and only not in sources:
        raise NotFoundError("Fonte não encontrada ou desligada")
    if not _lock.acquire(blocking=False):
        raise ConflictError("Já existe uma coleta em andamento")
    try:
        chosen = [sources[only]] if only else list(sources.values())
        runs = [_run_one(db, source, config, now) for source in chosen]
        mark_repeats(db)
        age_out(db, config, now)
        return runs
    finally:
        _lock.release()


def list_runs(db: Session, limit: int = 50) -> list[SyncRun]:
    return list(db.scalars(select(SyncRun).order_by(SyncRun.id.desc()).limit(limit)))


def rerun_triage(db: Session, config: TriageConfig) -> int:
    """Triage again every collected job still in Encontradas, after the rules change.

    Facts only the source knew (currency code, country list) are not stored, so
    those come from the saved text alone. Overrides stay as the person set them.
    """
    jobs = db.scalars(
        select(Job).where(Job.status == JobStatus.NEW, Job.source != MANUAL_SOURCE)
    ).all()
    for job in jobs:
        _apply(job, config)
    db.commit()
    mark_repeats(db)
    age_out(db, config)
    return len(jobs)


REPEAT_REASON = "Repetida da vaga #{}"


def mark_repeats(db: Session) -> int:
    """Jobs in Encontradas that repeat an older one (same company and title, any status),
    saved before the twin check covered reposts on the same source, become NO-GO. The
    person can still set the verdict by hand."""
    jobs = db.scalars(select(Job).order_by(Job.id)).all()
    first: dict[tuple[str, str], int] = {}
    changed = 0
    for job in jobs:
        key = (job.company.strip().lower(), job.title.strip().lower())
        original = first.setdefault(key, job.id)
        if original == job.id or job.status != JobStatus.NEW or job.verdict == Verdict.NO_GO:
            continue
        job.verdict = Verdict.NO_GO
        job.verdict_reasons = [REPEAT_REASON.format(original), *(job.verdict_reasons or [])]
        changed += 1
    db.commit()
    return changed


def age_out(
    db: Session,
    config: TriageConfig,
    now: datetime | None = None,
    read_site: SiteReader | None = None,
) -> int:
    """Collected jobs still in Encontradas past max_age_days become NO-GO: the source
    keeps listing them for weeks, but many have already closed at the company.

    For the companies in collection.company_sites the age does not count: their own
    site is read instead, and only a job no longer there becomes NO-GO.
    """
    days = config.collection.max_age_days
    cutoff = (now or utcnow()) - timedelta(days=days)
    jobs = db.scalars(
        select(Job).where(
            Job.status == JobStatus.NEW,
            Job.source != MANUAL_SOURCE,
            Job.verdict != Verdict.NO_GO,
        )
    ).all()
    if config.collection.company_sites and read_site is None:
        read_site = make_reader()
    changed = 0
    for job in jobs:
        site = config.collection.site_for(job.company)
        if site is not None:
            if state_of(job.title, read_site(site)) != SiteState.CLOSED:
                continue
            reason = "Não está mais no site da empresa"
        elif _as_utc(job.published_at) < cutoff:
            reason = f"Publicada há mais de {days} dias (pode estar encerrada)"
        else:
            continue
        job.verdict = Verdict.NO_GO
        job.verdict_reasons = [reason, *(job.verdict_reasons or [])]
        changed += 1
    db.commit()
    return changed


def _as_utc(value: datetime) -> datetime:
    """SQLite gives back naive datetimes; they are UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)
