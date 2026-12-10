"""Closed sets of values shared by models, schemas and services."""

from enum import StrEnum


class JobStatus(StrEnum):
    NEW = "new"
    APPLIED = "applied"
    IN_PROGRESS = "in_progress"
    INTERVIEWING = "interviewing"
    OFFER = "offer"
    REJECTED = "rejected"
    DISCARDED = "discarded"


class WorkMode(StrEnum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    UNKNOWN = "unknown"


class Verdict(StrEnum):
    GO = "go"
    GO_CAVEATS = "go_caveats"
    NO_GO = "no_go"
    REVIEW = "review"


class EmailCategory(StrEnum):
    REJECTION = "rejection"
    INTERVIEW = "interview"
    ASSESSMENT = "assessment"
    RECEIVED = "received"
    OTHER = "other"


class UpdateState(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DISMISSED = "dismissed"


class DiscardReason(StrEnum):
    MANUAL = "manual"
    NO_GO = "no_go"
    EXPIRED = "expired"


MANUAL_SOURCE = "manual"


# Every source the app knows, in the order the filter shows them.
# "active" turns true as each source's collector is built (steps 4 to 6).
SOURCES: tuple[tuple[str, str, bool], ...] = (
    ("manual", "Cadastro manual", True),
    ("himalayas", "Himalayas", True),
    ("empresas", "Empresas salvas", True),
    ("gupy", "Gupy", True),
    ("solides", "Sólides", True),
    ("weworkremotely", "We Work Remotely", True),
    ("linkedin", "LinkedIn", True),
    ("glassdoor", "Glassdoor", True),
    ("indeed", "Indeed", True),
)
