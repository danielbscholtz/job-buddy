"""Is a job still open on the company's own careers site?

Used instead of the age limit for the companies listed in collection.company_sites:
the job boards (Himalayas) keep listing jobs for weeks after they close.
"""

import re
import unicodedata
from collections.abc import Callable
from enum import StrEnum

import httpx

from app.sources.company_boards import USER_AGENT, list_jobs
from app.triage_config import CompanySite

MIN_PAGE_CHARS = 2000


class SiteState(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    UNKNOWN = "unknown"  # the site could not be read: the job is kept


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def read_site(site: CompanySite, client: httpx.Client) -> str | None:
    """Normalized text that lists the open jobs, or None if it could not be read."""
    try:
        jobs = list_jobs(site, client)
        if jobs is not None:
            return " | ".join(normalize(job.title) for job in jobs)
        response = client.get(site.url)
        response.raise_for_status()
        text = normalize(response.text)
        # A short page is a block or error page, not a list of jobs.
        return text if len(text) >= MIN_PAGE_CHARS else None
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None


def state_of(title: str, site_text: str | None) -> SiteState:
    if not site_text:
        return SiteState.UNKNOWN
    # Job boards often add or drop a location in parentheses: try both.
    candidates = {normalize(title), normalize(re.sub(r"\([^)]*\)", " ", title))}
    if any(c and c in site_text for c in candidates):
        return SiteState.OPEN
    return SiteState.CLOSED


SiteReader = Callable[[CompanySite], str | None]


def make_reader() -> SiteReader:
    """Reads each site once per run."""
    client = httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    cache: dict[str, str | None] = {}

    def read(site: CompanySite) -> str | None:
        if site.url not in cache:
            cache[site.url] = read_site(site, client)
        return cache[site.url]

    return read
