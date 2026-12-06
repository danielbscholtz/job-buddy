"""Himalayas public jobs API (no key): https://himalayas.app/docs/remote-jobs-api

Terms we follow: the Apply link is always the API's applicationLink, the app
credits Himalayas with a link back, and requests stay well under the shared
rate limit (one search per term, a short pause between calls, few pages).
"""

import time
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx

from app.domain import WorkMode
from app.sources.base import FetchResult, JobCandidate
from app.text import html_to_text
from app.triage_config import TriageConfig

SEARCH_URL = "https://himalayas.app/jobs/api/search"
USER_AGENT = "job-buddy (personal job tracker; https://github.com/danielbscholtz/job-buddy)"
# Country search also returns worldwide jobs and jobs open to lists of
# countries that include Brazil, which covers LATAM-wide hiring too.
COUNTRY = "Brazil"
MAX_PAGES = 3
PAGE_SIZE = 20
# On 429 the API sends Retry-After; wait that long, a few times at most.
MAX_RETRIES = 3
MAX_WAIT = 60


def _describe(error: httpx.HTTPError) -> str:
    if isinstance(error, httpx.HTTPStatusError):
        code = error.response.status_code
        return "limite de pedidos (HTTP 429)" if code == 429 else f"HTTP {code}"
    return type(error).__name__


def _timestamp(value: int | None) -> datetime | None:
    return datetime.fromtimestamp(value, UTC) if value else None


def _location(restrictions: list[str]) -> str:
    if not restrictions:
        return "Worldwide"
    if len(restrictions) <= 3:
        return ", ".join(restrictions)
    return f"{len(restrictions)} países, incluindo Brasil"


def _salary(job: dict) -> str | None:
    low, high = job.get("minSalary"), job.get("maxSalary")
    if not low and not high:
        return None
    currency = job.get("currency") or ""
    period = job.get("salaryPeriod") or "annual"
    amount = f"{low:,.0f}–{high:,.0f}" if low and high and low != high else f"{(low or high):,.0f}"
    return f"{currency} {amount} / {period}".strip()


def _external_id(job: dict) -> str:
    # guid is the job's Himalayas URL: /companies/<company>/jobs/<slug>
    path = urlsplit(job["guid"]).path.strip("/")
    return path.removeprefix("companies/")[:200]


def to_candidate(job: dict) -> JobCandidate:
    restrictions = job.get("locationRestrictions") or []
    description = html_to_text(job["description"]) if job.get("description") else None
    return JobCandidate(
        external_id=_external_id(job),
        title=job["title"].strip(),
        company=job["companyName"].strip(),
        url=job["applicationLink"],
        published_at=_timestamp(job.get("pubDate")) or datetime.now(UTC),
        location=_location(restrictions),
        work_mode=WorkMode.REMOTE,
        salary_text=_salary(job),
        description=description,
        source_ref=job["guid"],
        currency=job.get("currency") or None,
        location_restrictions=restrictions,
        expires_at=_timestamp(job.get("expiryDate")),
    )


class HimalayasSource:
    key = "himalayas"
    label = "Himalayas"

    def __init__(self, client: httpx.Client | None = None, delay: float = 1.0):
        self._client = client or httpx.Client(
            timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=True
        )
        self._delay = delay

    def _search(self, term: str, page: int) -> list[dict]:
        params = {
            "q": term,
            "country": COUNTRY,
            "sort": "recent",
            "ai_training": "hide",
            "page": page,
        }
        for _ in range(MAX_RETRIES):
            response = self._client.get(SEARCH_URL, params=params)
            if response.status_code != 429:
                break
            time.sleep(self._retry_wait(response))
        response.raise_for_status()
        return response.json().get("jobs", [])

    def _retry_wait(self, response: httpx.Response) -> float:
        try:
            wait = float(response.headers.get("retry-after", "10"))
        except ValueError:
            wait = 10.0
        return min(wait, MAX_WAIT) if self._delay else 0

    def fetch(self, since: datetime | None, config: TriageConfig) -> FetchResult:
        seen: dict[str, JobCandidate] = {}
        items_read = 0
        first = True
        for term in config.search.himalayas:
            for page in range(1, MAX_PAGES + 1):
                if not first and self._delay:
                    time.sleep(self._delay)
                first = False
                try:
                    jobs = self._search(term, page)
                except httpx.HTTPError as error:
                    return FetchResult(
                        candidates=list(seen.values()),
                        items_read=items_read,
                        error=f"Parou em “{term}”, página {page}: {_describe(error)}",
                    )
                items_read += len(jobs)
                candidates = [to_candidate(job) for job in jobs]
                for candidate in candidates:
                    seen.setdefault(candidate.external_id, candidate)
                # Results come newest first: stop once a page reaches older jobs.
                reached_old = since is not None and any(c.published_at < since for c in candidates)
                if len(jobs) < PAGE_SIZE or reached_old:
                    break
        return FetchResult(candidates=list(seen.values()), items_read=items_read)
