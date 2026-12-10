"""LinkedIn, Glassdoor and Indeed through their alert emails in Gmail.

These sites have no public search API, and fetching their pages would break
their terms. The alerts carry title, company and place only, no description,
so these jobs are triaged by title and place.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx

from app.gmail.client import GmailClient, Message, NotConnected, load_credentials
from app.sources.base import FetchResult, JobCandidate
from app.triage_config import TriageConfig

Parser = Callable[[Message], list[JobCandidate]]
MAX_EMAILS = 200


def query(senders: list[str], since: datetime) -> str:
    return f"from:({' OR '.join(senders)}) after:{int(since.timestamp())}"


class GmailAlertSource:
    def __init__(
        self,
        key: str,
        label: str,
        senders: list[str],
        parser: Parser,
        client_factory: Callable[[], GmailClient] | None = None,
    ):
        self.key = key
        self.label = label
        self._senders = senders
        self._parse = parser
        self._client_factory = client_factory or (lambda: GmailClient(load_credentials()))

    def fetch(self, since: datetime | None, config: TriageConfig) -> FetchResult:
        # First run: only alerts young enough to pass the age limit.
        start = since or datetime.now(UTC) - timedelta(days=config.collection.max_age_days)
        try:
            gmail = self._client_factory()
            ids = gmail.search(query(self._senders, start), limit=MAX_EMAILS)
        except NotConnected as error:
            return FetchResult([], 0, str(error))
        except httpx.HTTPError as error:
            return FetchResult([], 0, f"Gmail: {type(error).__name__}")
        candidates: dict[str, JobCandidate] = {}
        errors = 0
        for message_id in ids:
            try:
                message = gmail.message(message_id)
                jobs = self._parse(message)
            except (httpx.HTTPError, ValueError, KeyError):
                errors += 1
                continue
            for job in jobs:
                candidates.setdefault(job.external_id, job)
        error = f"{errors} e-mail(s) não lidos" if errors else None
        return FetchResult(list(candidates.values()), len(ids), error)
