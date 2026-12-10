"""Gupy job search (portal.gupy.io), the largest ATS in Brazil. No key.

The public search page carries its results in the page itself (__NEXT_DATA__),
12 per page. Only fully remote jobs are asked for. This is undocumented and may
change without notice: a page in another shape stops the run with an error.
"""

import json
import re
import time
from datetime import UTC, datetime
from urllib.parse import quote

import httpx

from app.domain import WorkMode
from app.sources.base import FetchResult, JobCandidate
from app.triage_config import TriageConfig

SEARCH_URL = "https://portal.gupy.io/job-search/term={term}&workplaceTypes[]=remote&page={page}"
USER_AGENT = "job-buddy (personal job tracker; https://github.com/danielbscholtz/job-buddy)"
MAX_PAGES = 3
PAGE_SIZE = 12
# Not a job someone is hired into: internships, talent pools and the like.
SKIPPED_TYPES = ("internship", "apprentice", "trainee", "talent_pool", "volunteer", "summer")
_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
# Gupy joins its standard sections with no line break: put one back, so triage
# can tell requirements from the rest.
_SECTIONS = re.compile(
    r"(Responsabilidades e atribuições|Requisitos e qualificações|Informações adicionais"
    r"|Etapas do processo)"
)


def _date(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def _description(text: str | None) -> str | None:
    if not text:
        return None
    return _SECTIONS.sub(r"\n\1\n", text).strip()


def to_candidate(job: dict) -> JobCandidate | None:
    kind = job.get("type") or ""
    if any(skipped in kind for skipped in SKIPPED_TYPES):
        return None
    return JobCandidate(
        external_id=str(job["id"]),
        title=job["name"].strip(),
        company=(job.get("careerPageName") or "").strip() or "Empresa na Gupy",
        url=job["jobUrl"],
        published_at=_date(job.get("publishedDate")) or datetime.now(UTC),
        location="Brasil (remoto)",
        work_mode=WorkMode.REMOTE,
        description=_description(job.get("description")),
        source_ref=job["jobUrl"],
        currency="BRL",
        location_restrictions=["Brazil"],
        expires_at=_date(job.get("applicationDeadline")),
    )


def parse_page(html: str) -> list[dict]:
    match = _NEXT_DATA.search(html)
    if not match:
        raise ValueError("a página de busca mudou de formato")
    return json.loads(match.group(1))["props"]["pageProps"]["initialJobList"]["data"]


class GupySource:
    key = "gupy"
    label = "Gupy"

    def __init__(self, client: httpx.Client | None = None, delay: float = 1.0):
        self._client = client or httpx.Client(
            timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=True
        )
        self._delay = delay

    def _search(self, term: str, page: int) -> list[dict]:
        response = self._client.get(SEARCH_URL.format(term=quote(term), page=page))
        response.raise_for_status()
        return parse_page(response.text)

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
                    jobs = self._search(term, page)
                except (httpx.HTTPError, ValueError, KeyError) as error:
                    reason = (
                        f"HTTP {error.response.status_code}"
                        if isinstance(error, httpx.HTTPStatusError)
                        else str(error) or type(error).__name__
                    )
                    return FetchResult(
                        candidates=list(seen.values()),
                        items_read=items_read,
                        error=f"Parou em “{term}”, página {page}: {reason}",
                    )
                items_read += len(jobs)
                for job in jobs:
                    candidate = to_candidate(job)
                    if candidate:
                        seen.setdefault(candidate.external_id, candidate)
                dates = [_date(job.get("publishedDate")) for job in jobs]
                reached_old = since is not None and any(d and d < since for d in dates)
                if len(jobs) < PAGE_SIZE or reached_old:
                    break
        return FetchResult(candidates=list(seen.values()), items_read=items_read)
