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
