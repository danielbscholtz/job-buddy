"""The kanban board, ready to render: columns, ordered cards, totals and pages.

The frontend draws exactly what comes back here and computes nothing itself.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.domain import JobStatus, UpdateState, Verdict
from app.models import EmailEvent, Job, utcnow
from app.schemas import Board, BoardCard, BoardColumn
from app.services.jobs import like_pattern

PAGE_SIZE = 50
REJECTED_WINDOW = timedelta(days=30)


@dataclass(frozen=True)
class ColumnSpec:
    key: str
    title: str
    statuses: tuple[JobStatus, ...]
    drop_status: JobStatus


COLUMNS = (
    ColumnSpec("found", "Vagas encontradas", (JobStatus.NEW,), JobStatus.NEW),
    ColumnSpec("applied", "Aplicações", (JobStatus.APPLIED,), JobStatus.APPLIED),
    ColumnSpec("active", "Aplicações ativas", (JobStatus.IN_PROGRESS,), JobStatus.IN_PROGRESS),
    ColumnSpec(
        "interview",
        "Entrevista",
        (JobStatus.INTERVIEWING, JobStatus.OFFER),
        JobStatus.INTERVIEWING,
    ),
    ColumnSpec("rejected", "Rejeitadas", (JobStatus.REJECTED,), JobStatus.REJECTED),
)
COLUMN_KEYS = tuple(c.key for c in COLUMNS)
SAVED_COMPANIES_SOURCE = "empresas"

_effective_verdict = func.coalesce(Job.verdict_override, Job.verdict)
_verdict_rank = case(
    (_effective_verdict == Verdict.GO, 0),
    (_effective_verdict == Verdict.GO_CAVEATS, 1),
    (_effective_verdict == Verdict.REVIEW, 2),
    else_=3,
)


@dataclass(frozen=True)
class BoardFilters:
    source: str | None = None
    q: str | None = None
    verdict: str = "go"
    # Companies in collection.company_sites: "empresas" shows their jobs from any source.
    saved_companies: tuple[str, ...] = ()
    show_old_rejected: bool = False


def _column_query(spec: ColumnSpec, filters: BoardFilters) -> Select[tuple[Job]]:
    query = select(Job).where(Job.status.in_(spec.statuses))
    if filters.source == SAVED_COMPANIES_SOURCE:
        query = query.where(
            or_(
                Job.source == SAVED_COMPANIES_SOURCE,
                func.lower(Job.company).in_([c.lower() for c in filters.saved_companies]),
            )
        )
    elif filters.source:
        query = query.where(Job.source == filters.source)
    if filters.q and filters.q.strip():
        pattern = like_pattern(filters.q.strip())
        query = query.where(
            or_(Job.title.ilike(pattern, escape="\\"), Job.company.ilike(pattern, escape="\\"))
        )
    if spec.key == "found":
        # Jobs to review (added by hand, not triaged) have no verdict yet: always shown.
        query = query.where(_effective_verdict.in_([Verdict(filters.verdict), Verdict.REVIEW]))
    if spec.key == "rejected" and not filters.show_old_rejected:
        query = query.where(Job.status_changed_at >= utcnow() - REJECTED_WINDOW)
    return query


def _ordered(spec: ColumnSpec, query: Select[tuple[Job]]) -> Select[tuple[Job]]:
    if spec.key == "found":
        # GO first, then GO with caveats, then to review; within each, the highest share
        # of requirements met (Claude's analysis) first, then the keyword fit.
        return query.order_by(
            _verdict_rank,
            Job.ai_coverage.desc().nulls_last(),
            Job.fit_score.desc(),
            Job.published_at.desc(),
            Job.id.desc(),
        )
    return query.order_by(Job.status_changed_at.desc(), Job.id.desc())


def _card(job: Job, pending_ids: set[int]) -> BoardCard:
    verdict = Verdict(job.verdict_override or job.verdict)
    caveat = (
        job.verdict_reasons[0] if verdict == Verdict.GO_CAVEATS and job.verdict_reasons else None
    )
    return BoardCard(
        id=job.id,
        title=job.title,
        company=job.company,
        source=job.source,
        status=JobStatus(job.status),
        verdict=verdict,
        caveat=caveat,
        fit_score=job.fit_score,
        match=job.ai_coverage,
        published_at=job.published_at,
        applied_at=job.applied_at,
        days_since_applied=(date.today() - job.applied_at).days if job.applied_at else None,
        is_favorite=job.is_favorite,
        has_pending_update=job.id in pending_ids,
    )


def _build_column(db: Session, spec: ColumnSpec, filters: BoardFilters, page: int) -> BoardColumn:
    query = _column_query(spec, filters)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    jobs = db.scalars(
        _ordered(spec, query)
        .options(selectinload(Job.favorite))
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
    ).all()
    pending_ids = set(
        db.scalars(
            select(EmailEvent.job_id).where(
                EmailEvent.state == UpdateState.PENDING,
                EmailEvent.job_id.in_([j.id for j in jobs]),
            )
        )
    )
    return BoardColumn(
        key=spec.key,
        title=spec.title,
        drop_status=spec.drop_status,
        total=total,
        page=page,
        page_size=PAGE_SIZE,
        cards=[_card(job, pending_ids) for job in jobs],
    )


def build_board(
    db: Session, filters: BoardFilters, *, column: str | None = None, page: int = 1
) -> Board:
    """All five columns at page 1, or one column at any page (for "load more")."""
    specs = [c for c in COLUMNS if column is None or c.key == column]
    return Board(
        columns=[_build_column(db, spec, filters, page if column else 1) for spec in specs]
    )
