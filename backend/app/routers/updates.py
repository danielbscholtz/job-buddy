"""The Atualizações screen: replies from companies waiting for a decision."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.db import get_db
from app.domain import EmailCategory, JobStatus, UpdateState
from app.schemas import UtcDatetime
from app.services import updates as service

router = APIRouter(prefix="/api/updates", tags=["updates"])

Db = Annotated[Session, Depends(get_db)]


class LinkedJob(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    company: str
    status: JobStatus


class UpdateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    gmail_message_id: str
    gmail_url: str
    received_at: UtcDatetime
    sender: str
    subject: str
    snippet: str
    category: EmailCategory
    suggested_status: JobStatus | None
    state: UpdateState
    job: LinkedJob | None


class UpdateCount(BaseModel):
    pending: int


class UpdateEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: int | None = None
    category: EmailCategory | None = None
    unlink: bool = False


def _out(db: Session, event) -> UpdateOut:
    job = db.get(service.Job, event.job_id) if event.job_id else None
    return UpdateOut(
        id=event.id,
        gmail_message_id=event.gmail_message_id,
        gmail_url=f"https://mail.google.com/mail/u/0/#all/{event.gmail_message_id}",
        received_at=event.received_at,
        sender=event.sender,
        subject=event.subject,
        snippet=event.snippet,
        category=event.category,
        suggested_status=event.suggested_status,
        state=event.state,
        job=LinkedJob.model_validate(job) if job else None,
    )


@router.get("", response_model=list[UpdateOut])
def list_updates(db: Db, state: UpdateState | None = UpdateState.PENDING):
    """Replies to review, newest first. state=accepted or dismissed shows the history."""
    return [_out(db, e) for e in service.list_updates(db, state)]


@router.get("/count", response_model=UpdateCount)
def count(db: Db) -> UpdateCount:
    """How many replies wait for a decision: the counter in the menu."""
    return UpdateCount(pending=service.count_pending(db))


@router.post("/{update_id}/accept", response_model=UpdateOut)
def accept(update_id: int, db: Db):
    """Moves the linked job to the suggested status and adds a note with the email."""
    return _out(db, service.accept(db, update_id))


@router.post("/{update_id}/dismiss", response_model=UpdateOut)
def dismiss(update_id: int, db: Db):
    return _out(db, service.dismiss(db, update_id))


@router.patch("/{update_id}", response_model=UpdateOut)
def edit(update_id: int, data: UpdateEdit, db: Db):
    """Links the reply to another job (job_id), unlinks it, or corrects the category."""
    return _out(db, service.edit(db, update_id, data.job_id, data.category, data.unlink))
