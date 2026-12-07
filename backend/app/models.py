from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.domain import JobStatus, UpdateState, Verdict, WorkMode


def utcnow() -> datetime:
    return datetime.now(UTC)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        # The rule that keeps each listing once, even if a source sends it again.
        UniqueConstraint("source", "external_id", name="uq_jobs_source_external_id"),
        Index("ix_jobs_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(40))
    external_id: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(300))
    company: Mapped[str] = mapped_column(String(200))
    location: Mapped[str] = mapped_column(String(200), default="")
    work_mode: Mapped[str] = mapped_column(String(20), default=WorkMode.UNKNOWN)
    url: Mapped[str] = mapped_column(String(2000))
    salary_text: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default=JobStatus.NEW)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    applied_at: Mapped[date | None] = mapped_column(Date)
    source_ref: Mapped[str | None] = mapped_column(String(200))
    verdict: Mapped[str] = mapped_column(String(20), default=Verdict.REVIEW)
    verdict_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    fit_score: Mapped[int] = mapped_column(default=0)
    verdict_override: Mapped[str | None] = mapped_column(String(20))
    # Profile track the title falls in (config/triage.yaml), None when outside them.
    track: Mapped[str | None] = mapped_column(String(40))
    # Optional Claude analysis of the jobs that pass the rules. When present it
    # decides the verdict unless the rules said NO-GO.
    ai_verdict: Mapped[str | None] = mapped_column(String(20))
    ai_coverage: Mapped[int | None] = mapped_column()
    ai_summary: Mapped[str | None] = mapped_column(Text)
    ai_requirements: Mapped[list[dict] | None] = mapped_column(JSON)
    ai_model: Mapped[str | None] = mapped_column(String(60))
    ai_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ai_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    # When the job last moved between statuses: orders the board columns
    # and drives the 30-day cut in Rejeitadas.
    status_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now()
    )

    notes: Mapped[list["JobNote"]] = relationship(
        back_populates="job",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="JobNote.created_at",
    )
    favorite: Mapped["Favorite | None"] = relationship(passive_deletes=True)

    @property
    def is_favorite(self) -> bool:
        return self.favorite is not None


class JobNote(Base):
    __tablename__ = "job_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    job: Mapped[Job] = relationship(back_populates="notes")


class SyncRun(Base):
    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(40), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    items_read: Mapped[int] = mapped_column(default=0)
    jobs_created: Mapped[int] = mapped_column(default=0)
    jobs_skipped: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(Text)


class EmailEvent(Base):
    __tablename__ = "email_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    gmail_message_id: Mapped[str] = mapped_column(String(100), unique=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sender: Mapped[str] = mapped_column(String(300))
    subject: Mapped[str] = mapped_column(String(500))
    snippet: Mapped[str] = mapped_column(String(500))
    category: Mapped[str] = mapped_column(String(20))
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="SET NULL"), index=True
    )
    suggested_status: Mapped[str | None] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(20), default=UpdateState.PENDING, index=True)


class Favorite(Base):
    __tablename__ = "favorites"

    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DiscardedJob(Base):
    __tablename__ = "discarded_jobs"

    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    previous_status: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(20))
    discarded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
