from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.domain import JobStatus
from app.schemas import JobCreate, JobDetail, JobPage, JobUpdate, NoteCreate, NoteOut
from app.services import favorites as favorite_service
from app.services import jobs as job_service
from app.services import notes as note_service

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

Db = Annotated[Session, Depends(get_db)]


@router.get("", response_model=JobPage)
def list_jobs(
    db: Db,
    status_: Annotated[JobStatus | None, Query(alias="status")] = None,
    source: Annotated[str | None, Query(max_length=40)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
) -> JobPage:
    """List jobs with filter, search by title or company, and pages of 50."""
    items, total = job_service.list_jobs(db, status=status_, source=source, q=q, page=page)
    return JobPage.model_validate(
        {"items": items, "total": total, "page": page, "page_size": job_service.PAGE_SIZE},
        from_attributes=True,
    )


@router.get("/{job_id}", response_model=JobDetail)
def get_job(job_id: int, db: Db):
    """Job detail with its notes, oldest first."""
    return job_service.get_job(db, job_id, with_notes=True)


@router.post("", response_model=JobDetail, status_code=status.HTTP_201_CREATED)
def create_job(data: JobCreate, db: Db):
    """Add a job by hand, for listings that come from no source."""
    return job_service.create_manual_job(db, data)


@router.patch("/{job_id}", response_model=JobDetail)
def update_job(job_id: int, data: JobUpdate, db: Db):
    """Change the status or other fields. Only the fields sent are changed."""
    return job_service.update_job(db, job_id, data)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(job_id: int, db: Db) -> None:
    """Delete the job and its notes for good."""
    job_service.delete_job(db, job_id)


@router.post("/{job_id}/notes", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def add_note(job_id: int, data: NoteCreate, db: Db):
    return note_service.add_note(db, job_id, data.body)


@router.put("/{job_id}/favorite", status_code=status.HTTP_204_NO_CONTENT)
def mark_favorite(job_id: int, db: Db) -> None:
    favorite_service.set_favorite(db, job_id, True)


@router.delete("/{job_id}/favorite", status_code=status.HTTP_204_NO_CONTENT)
def unmark_favorite(job_id: int, db: Db) -> None:
    favorite_service.set_favorite(db, job_id, False)
