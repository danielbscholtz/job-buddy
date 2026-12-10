"""Sólides Vagas (vagas.solides.com.br), a Brazilian ATS. No key.

The portal's own search API: remote jobs only (jobsType=remoto), 14 per page as
the site asks (larger pages fail on their side). Undocumented: it may change
without notice, and a response in another shape stops the run with an error.
It uses the same Portuguese search terms as Gupy (search.gupy in triage.yaml).
"""

import re
import time
from datetime import UTC, date, datetime

import httpx

from app.domain import WorkMode
from app.sources.base import FetchResult, JobCandidate
from app.text import html_to_text
from app.triage_config import TriageConfig

SEARCH_URL = "https://vagas.solides.com.br/api/vacancies"
USER_AGENT = "job-buddy (personal job tracker; https://github.com/danielbscholtz/job-buddy)"
PAGE_SIZE = 14
MAX_PAGES = 3
# Contracts that are not a job someone is hired into.
SKIPPED_CONTRACTS = re.compile(r"est[áa]gi|aprendiz|trainee|volunt", re.I)


def _date(value: str | None) -> datetime:
    if not value:
        return datetime.now(UTC)
    day = date.fromisoformat(value[:10])
    return datetime(day.year, day.month, day.day, 12, tzinfo=UTC)


def _salary(salary: dict | None) -> str | None:
    if not salary or salary.get("showRangeToApplicant") is False:
        return None
    low, high = salary.get("initialRange") or 0, salary.get("finalRange") or 0
    if not low and not high:
        return None
    if low and high and low != high:
        return f"R$ {low:,.0f}–{high:,.0f} / mês".replace(",", ".")
    return f"R$ {(low or high):,.0f} / mês".replace(",", ".")


def _url(job: dict) -> str:
    slug = (job.get("slug") or "").strip()
    job_id = str(job["id"])
    if slug and job_id.isdigit():
        return f"https://{slug}.vagas.solides.com.br/vaga/{job_id}"
    # Older jobs live in another system whose link the API does not give:
    # the company's job page is the closest link that opens.
    if slug:
        return f"https://{slug}.vagas.solides.com.br/"
    return "https://vagas.solides.com.br/"


def _names(items: list | None) -> list[str]:
    return [i.get("name", "") if isinstance(i, dict) else str(i) for i in items or []]


def to_candidate(job: dict) -> JobCandidate | None:
    if job.get("pcdOnly") or job.get("isHiddenJob") or job.get("isDisabled"):
        return None
    if job.get("currentState") not in (None, "em_andamento"):
        return None
    contracts = _names(job.get("recruitmentContractType"))
    if any(SKIPPED_CONTRACTS.search(c) for c in contracts):
        return None
    if job.get("jobType") not in (None, "remoto") and not job.get("homeOffice"):
        return None
    description = html_to_text(job["description"]) if job.get("description") else None
    if description and contracts:
        description = f"Contrato: {', '.join(contracts)}\n{description}"
    city = (job.get("city") or {}).get("name") or ""
    state = (job.get("state") or {}).get("code") or ""
    based = ", ".join(p for p in (city, state) if p)
    return JobCandidate(
        external_id=str(job["id"]),
        title=job["title"].strip(),
        company=(job.get("companyName") or "").strip() or "Empresa na Sólides",
        url=_url(job),
        published_at=_date(job.get("createdAt")),
        location=f"Brasil (remoto{', sede em ' + based if based else ''})",
        work_mode=WorkMode.REMOTE,
        salary_text=_salary(job.get("salary")),
        description=description,
        source_ref=f"solides:{job['id']}",
        currency="BRL",
        location_restrictions=["Brazil"],
    )


class SolidesSource:
    key = "solides"
    label = "Sólides"

    def __init__(self, client: httpx.Client | None = None, delay: float = 1.0):
        self._client = client or httpx.Client(
            timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=True
        )
        self._delay = delay

    def _search(self, term: str, page: int) -> tuple[list[dict], int]:
        params = {
            "page": page,
            "take": PAGE_SIZE,
            "jobsType": "remoto",
            "title": term,
            "locations": "",
        }
        response = self._client.get(SEARCH_URL, params=params)
        response.raise_for_status()
        body = response.json()
        return body["data"], int(body.get("totalPages") or 1)

    def fetch(self, since: datetime | None, config: TriageConfig) -> FetchResult:
        seen: dict[str, JobCandidate] = {}
        items_read = 0
        first = True
        for term in config.search.gupy:
            for page in range(1, MAX_PAGES + 1):
                if not first and self._delay:
                    time.sleep(self._delay)
                first = False
                try:
                    jobs, pages = self._search(term, page)
                except (httpx.HTTPError, ValueError, KeyError) as error:
                    reason = (
                        f"HTTP {error.response.status_code}"
                        if isinstance(error, httpx.HTTPStatusError)
                        else type(error).__name__
                    )
                    return FetchResult(
                        list(seen.values()),
                        items_read,
                        f"Parou em “{term}”, página {page}: {reason}",
                    )
                items_read += len(jobs)
                for job in jobs:
                    candidate = to_candidate(job)
                    if candidate:
                        seen.setdefault(candidate.external_id, candidate)
                reached_old = since is not None and any(
                    _date(job.get("createdAt")) < since for job in jobs
                )
                if page >= pages or reached_old:
                    break
        return FetchResult(list(seen.values()), items_read)
