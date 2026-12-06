"""The interface every job source implements.

A source fetches listings and converts them to JobCandidate, the shape of the
jobs table. The rest of the app never knows where a job came from, so adding a
source is adding one module here and one line in registry.py.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from app.domain import WorkMode
from app.triage_config import TriageConfig


@dataclass
class JobCandidate:
    external_id: str
    title: str
    company: str
    url: str
    published_at: datetime
    location: str = ""
    work_mode: WorkMode = WorkMode.UNKNOWN
    salary_text: str | None = None
    description: str | None = None
    source_ref: str | None = None
    # Facts the triage needs that the jobs table does not keep.
    currency: str | None = None
    location_restrictions: list[str] = field(default_factory=list)
    expires_at: datetime | None = None


@dataclass
class FetchResult:
    candidates: list[JobCandidate]
    items_read: int
    # Set when the source stopped early: what was read so far is still saved.
    error: str | None = None


class Source(Protocol):
    key: str
    label: str

    def fetch(self, since: datetime | None, config: TriageConfig) -> FetchResult:
        """Listings published or updated since the last successful run (all when None)."""
        ...
