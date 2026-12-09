from datetime import UTC, date, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints, field_validator

from app.domain import JobStatus, Verdict, WorkMode
from app.urls import clean_job_url


def _as_utc(value: datetime) -> datetime:
    # SQLite returns naive datetimes; they are stored in UTC, so say so in the JSON.
    return value if value.tzinfo else value.replace(tzinfo=UTC)


UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Company = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Location = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
SalaryText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
NoteBody = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class JobCreate(_Input):
    title: Title
    company: Company
    url: str
    location: Location = ""
    work_mode: WorkMode = WorkMode.UNKNOWN
    salary_text: SalaryText | None = None
    description: str | None = None

    @field_validator("url")
    @classmethod
    def _clean_url(cls, value: str) -> str:
        return clean_job_url(value)


class JobUpdate(_Input):
    """Partial update: only the fields sent are changed."""

    title: Title | None = None
    company: Company | None = None
    url: str | None = None
    location: Location | None = None
    work_mode: WorkMode | None = None
    salary_text: SalaryText | None = None
    description: str | None = None
    status: JobStatus | None = None
    verdict_override: Verdict | None = None

    @field_validator("title", "company", "url", "location", "work_mode", "status", mode="before")
    @classmethod
    def _not_null(cls, value: object) -> object:
        # These columns always hold a value: sending null cannot clear them.
        if value is None:
            raise ValueError("Não pode ficar vazio")
        return value

    @field_validator("url")
    @classmethod
    def _clean_url(cls, value: str) -> str:
        return clean_job_url(value)


class NoteCreate(_Input):
    body: NoteBody


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    body: str
    created_at: UtcDatetime


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    title: str
    company: str
    location: str
    work_mode: WorkMode
    url: str
    salary_text: str | None
    status: JobStatus
    published_at: UtcDatetime
    applied_at: date | None
    verdict: Verdict
    verdict_reasons: list[str]
    fit_score: int
    verdict_override: Verdict | None
    created_at: UtcDatetime
    updated_at: UtcDatetime
    status_changed_at: UtcDatetime
    is_favorite: bool


class AiRequirement(BaseModel):
    text: str
    kind: str
    required: bool
    status: str
    evidence: str


class JobDetail(JobOut):
    description: str | None
    notes: list[NoteOut]
    track: str | None
    ai_verdict: Verdict | None
    ai_coverage: int | None
    ai_summary: str | None
    ai_requirements: list[AiRequirement] | None
    ai_model: str | None
    ai_checked_at: UtcDatetime | None
    ai_error: str | None


class JobPage(BaseModel):
    items: list[JobOut]
    total: int
    page: int
    page_size: int


class BoardCard(BaseModel):
    id: int
    title: str
    company: str
    source: str
    status: JobStatus
    verdict: Verdict
    caveat: str | None
    fit_score: int
    # Share of the required items Claude found in the profile, 0-100; None if not analyzed.
    match: int | None
    published_at: UtcDatetime
    applied_at: date | None
    days_since_applied: int | None
    is_favorite: bool
    has_pending_update: bool


class BoardColumn(BaseModel):
    key: str
    title: str
    drop_status: JobStatus
    total: int
    page: int
    page_size: int
    cards: list[BoardCard]


class Board(BaseModel):
    columns: list[BoardColumn]
