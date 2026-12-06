"""Business rules for jobs. Routers only parse the request and call these functions."""

from datetime import date
from uuid import uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.domain import MANUAL_SOURCE, JobStatus
from app.errors import ApiError, ConflictError, NotFoundError
from app.models import Job, utcnow
from app.schemas import JobCreate, JobUpdate

PAGE_SIZE = 50


def like_pattern(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def list_jobs(
    db: Session,
    *,
    status: JobStatus | None = None,
    source: str | None = None,
    q: str | None = None,
    page: int = 1,
) -> tuple[list[Job], int]:
    """Jobs newest first. Discarded jobs live in the trash and only show when asked for."""
    query = select(Job)
    if status is None:
        query = query.where(Job.status != JobStatus.DISCARDED)
    else:
        query = query.where(Job.status == status)
    if source:
        query = query.where(Job.source == source)
    if q and q.strip():
        pattern = like_pattern(q.strip())
        query = query.where(
            or_(Job.title.ilike(pattern, escape="\\"), Job.company.ilike(pattern, escape="\\"))
        )

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.scalars(
        query.options(selectinload(Job.favorite))
        .order_by(Job.created_at.desc(), Job.id.desc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
    ).all()
    return list(items), total


def get_job(db: Session, job_id: int, *, with_notes: bool = False) -> Job:
    query = select(Job).where(Job.id == job_id).options(selectinload(Job.favorite))
    if with_notes:
        query = query.options(selectinload(Job.notes))
    job = db.scalar(query)
    if job is None:
        raise NotFoundError("Vaga não encontrada")
    return job


def _ensure_url_is_new(db: Session, url: str, *, except_id: int | None = None) -> None:
    query = select(Job.id).where(Job.url == url)
    if except_id is not None:
        query = query.where(Job.id != except_id)
    if db.scalar(query) is not None:
        raise ConflictError("Essa vaga já está cadastrada", field="url")


def create_manual_job(db: Session, data: JobCreate) -> Job:
    _ensure_url_is_new(db, data.url)
    job = Job(source=MANUAL_SOURCE, external_id=uuid4().hex, **data.model_dump())
    db.add(job)
    db.commit()
    return get_job(db, job.id, with_notes=True)


def change_status(job: Job, new_status: JobStatus) -> None:
    if new_status == JobStatus.DISCARDED:
        raise ApiError("Para descartar, mande a vaga para a Lixeira", field="status")
    if job.status == JobStatus.DISCARDED:
        raise ApiError("Restaure a vaga da Lixeira antes de mudar o status", field="status")
    if new_status == job.status:
        return
    if new_status == JobStatus.APPLIED and job.applied_at is None:
        job.applied_at = date.today()
    job.status = new_status
    job.status_changed_at = utcnow()


def update_job(db: Session, job_id: int, data: JobUpdate) -> Job:
    job = get_job(db, job_id)
    changes = data.model_dump(exclude_unset=True)

    if "url" in changes:
        _ensure_url_is_new(db, changes["url"], except_id=job.id)
    if "status" in changes:
        change_status(job, changes.pop("status"))
    for field, value in changes.items():
        setattr(job, field, value)

    db.commit()
    return get_job(db, job.id, with_notes=True)


def delete_job(db: Session, job_id: int) -> None:
    job = get_job(db, job_id)
    db.delete(job)
    db.commit()
