"""Is a job still open on the company's own careers site?

Used instead of the age limit for the companies listed in collection.company_sites:
the job boards (Himalayas) keep listing jobs for weeks after they close.
"""

import re
import unicodedata
from collections.abc import Callable
from enum import StrEnum
from urllib.parse import urlsplit

import httpx

from app.triage_config import CompanySite

MIN_PAGE_CHARS = 2000
USER_AGENT = "job-buddy (personal job tracker; https://github.com/danielbscholtz/job-buddy)"


class SiteState(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    UNKNOWN = "unknown"  # the site could not be read: the job is kept


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def board_of(site: CompanySite) -> tuple[str, str] | None:
    """(kind, slug) of a public job board, from board or from the url."""
    if site.board:
        kind, _, slug = site.board.partition(":")
        return kind, slug
    parts = urlsplit(site.url)
    slug = parts.path.strip("/").split("/")[0]
    if parts.netloc == "jobs.ashbyhq.com":
        return "ashby", slug
    if parts.netloc in ("job-boards.greenhouse.io", "boards.greenhouse.io"):
        return "greenhouse", slug
    if parts.netloc == "jobs.lever.co":
        return "lever", slug
    return None


def _titles(client: httpx.Client, kind: str, slug: str) -> list[str]:
    if kind == "ashby":
        data = client.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}").json()
        return [job["title"] for job in data["jobs"]]
    if kind == "greenhouse":
        data = client.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs").json()
        return [job["title"] for job in data["jobs"]]
    if kind == "lever":
        data = client.get(f"https://api.lever.co/v0/postings/{slug}?mode=json").json()
        return [job["text"] for job in data]
    raise ValueError(f"Unknown job board: {kind}")


def read_site(site: CompanySite, client: httpx.Client) -> str | None:
    """Normalized text that lists the open jobs, or None if it could not be read."""
    try:
        board = board_of(site)
        if board:
            return " | ".join(normalize(t) for t in _titles(client, *board))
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
