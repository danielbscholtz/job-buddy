"""What a reply from a company means. The services call the Classifier interface
and do not know which one is active: rules by default, free and local."""

from dataclasses import dataclass
from typing import Protocol

from app.domain import EmailCategory, JobStatus

# The status each category suggests; "other" suggests nothing.
SUGGESTED_STATUS: dict[EmailCategory, JobStatus | None] = {
    EmailCategory.REJECTION: JobStatus.REJECTED,
    EmailCategory.INTERVIEW: JobStatus.INTERVIEWING,
    EmailCategory.ASSESSMENT: JobStatus.IN_PROGRESS,
    EmailCategory.RECEIVED: JobStatus.APPLIED,
    EmailCategory.OTHER: None,
}


@dataclass(frozen=True)
class Classification:
    category: EmailCategory
    signal: str | None  # the phrase that decided it, shown to the person


class Classifier(Protocol):
    def classify(self, subject: str, text: str) -> Classification: ...
