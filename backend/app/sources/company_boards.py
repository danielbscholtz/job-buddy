"""Jobs read straight from the companies' own careers sites (collection.company_sites).

Ashby, Greenhouse and Lever have public job-board APIs with the full description.
Deel and Remote draw their careers pages from data in the page itself: only the
title (and the countries, on Deel) can be read there, so those jobs are triaged by
title and place alone. A site with none of these can be checked by page text
(services/company_sites.py) but not collected.
"""

import html
import json
import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx

from app.domain import WorkMode
from app.sources.base import FetchResult, JobCandidate
from app.text import html_to_text
from app.triage_config import CompanySite, TriageConfig

USER_AGENT = "job-buddy (personal job tracker; https://github.com/danielbscholtz/job-buddy)"
COLLECTABLE = ("ashby", "greenhouse", "lever", "deel", "remote")

_WORK_MODE = {
    "remote": WorkMode.REMOTE,
    "hybrid": WorkMode.HYBRID,
    "onsite": WorkMode.ONSITE,
    "on-site": WorkMode.ONSITE,
}


def board_of(site: CompanySite) -> tuple[str, str] | None:
    """(kind, slug) of the site's job board, from board or from the url."""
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


def _date(value: str | int | None) -> datetime:
    if isinstance(value, int):
        return datetime.fromtimestamp(value / 1000, UTC)
    if value:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return datetime.now(UTC)


def _mode(value: str | None) -> WorkMode:
    return _WORK_MODE.get((value or "").strip().lower(), WorkMode.UNKNOWN)


def _ashby(client: httpx.Client, site: CompanySite, slug: str) -> list[JobCandidate]:
    data = client.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}").json()
    jobs = []
    for job in data["jobs"]:
        if job.get("isListed") is False:
            continue
        places = [job.get("location") or ""] + [
            s.get("location") or "" for s in job.get("secondaryLocations") or []
        ]
        jobs.append(
            JobCandidate(
                external_id=f"ashby:{slug}:{job['id']}",
                title=job["title"].strip(),
                company=site.company,
                url=job["jobUrl"],
                published_at=_date(job.get("publishedAt")),
                location=", ".join(p for p in places if p)[:200],
                work_mode=WorkMode.REMOTE
                if job.get("isRemote")
                else _mode(job.get("workplaceType")),
                description=job.get("descriptionPlain") or None,
                source_ref=job["jobUrl"],
            )
        )
    return jobs


def _greenhouse(client: httpx.Client, site: CompanySite, slug: str) -> list[JobCandidate]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    data = client.get(url).json()
    return [
        JobCandidate(
            external_id=f"greenhouse:{slug}:{job['id']}",
            title=job["title"].strip(),
            company=site.company,
            url=job["absolute_url"],
            published_at=_date(job.get("first_published") or job.get("updated_at")),
            location=((job.get("location") or {}).get("name") or "")[:200],
            description=html_to_text(html.unescape(job["content"])) if job.get("content") else None,
            source_ref=job["absolute_url"],
        )
        for job in data["jobs"]
    ]


def _lever(client: httpx.Client, site: CompanySite, slug: str) -> list[JobCandidate]:
    data = client.get(f"https://api.lever.co/v0/postings/{slug}?mode=json").json()
    jobs = []
    for job in data:
        lists = [
            f"{item.get('text', '')}\n{html_to_text(item.get('content') or '')}"
            for item in job.get("lists") or []
        ]
        parts = [job.get("descriptionPlain"), *lists, job.get("additionalPlain")]
        places = job.get("categories", {}).get("allLocations") or [
            job.get("categories", {}).get("location") or ""
        ]
        jobs.append(
            JobCandidate(
                external_id=f"lever:{slug}:{job['id']}",
                title=job["text"].strip(),
                company=site.company,
                url=job["hostedUrl"],
                published_at=_date(job.get("createdAt")),
                location=", ".join(p for p in places if p)[:200],
                work_mode=_mode(job.get("workplaceType")),
                description="\n".join(p for p in parts if p) or None,
                source_ref=job["hostedUrl"],
            )
        )
    return jobs


def _deel(client: httpx.Client, site: CompanySite, _slug: str) -> list[JobCandidate]:
    response = client.get(site.url)
    response.raise_for_status()
    page = response.text.replace('\\"', '"')
    jobs = {}
    for match in re.finditer(r'\{"ashby_id":"[0-9a-f-]{36}".*?"slug":"[^"]*"\}', page):
        try:
            job = json.loads(match.group(0))
        except json.JSONDecodeError:
            continue
        if not job.get("is_listed", True):
            continue
        places = job.get("all_locations") or [job.get("location_name") or ""]
        jobs[job["ashby_id"]] = JobCandidate(
            external_id=f"deel:{job['ashby_id']}",
            title=html.unescape(job["title"]).strip(),
            company=site.company,
            url=job.get("external_link") or site.url,
            published_at=_date(job.get("ashby_published_date")),
            location=", ".join(places)[:200],
            location_restrictions=[p for p in places if p],
            source_ref=site.url,
        )
    if not jobs:
        raise ValueError("Nenhuma vaga encontrada na página (o formato pode ter mudado)")
    return list(jobs.values())


def _remote(client: httpx.Client, site: CompanySite, _slug: str) -> list[JobCandidate]:
    response = client.get(site.url)
    response.raise_for_status()
    found = re.findall(
        r'href="(https://apply\.remote\.com/jobs/([0-9a-f-]{36}))"[^>]*>.*?'
        r'class="[^"]*_title"[^>]*>([^<]+)<',
        response.text,
        re.S,
    )
    jobs = {
        job_id: JobCandidate(
            external_id=f"remote:{job_id}",
            title=html.unescape(title).strip(),
            company=site.company,
            url=url,
            # The page shows no date: the first time it is seen stands in.
            published_at=datetime.now(UTC),
            source_ref=site.url,
        )
        for url, job_id, title in found
    }
    if not jobs:
        raise ValueError("Nenhuma vaga encontrada na página (o formato pode ter mudado)")
    return list(jobs.values())


_READERS = {
    "ashby": _ashby,
    "greenhouse": _greenhouse,
    "lever": _lever,
    "deel": _deel,
    "remote": _remote,
}


def list_jobs(site: CompanySite, client: httpx.Client) -> list[JobCandidate] | None:
    """Every job the site lists now, or None when it has no board this app can read."""
    board = board_of(site)
    if board is None or board[0] not in _READERS:
        return None
    kind, slug = board
    return _READERS[kind](client, site, slug)


# Words in a location that leave the country open.
_OPEN_PLACES = ("worldwide", "anywhere", "global", "americas", "remote")


# Places some sites name only in the title ("Payroll Lead - Hungary").
_FOREIGN_PLACES = (
    "united states",
    "us",
    "north america",
    "nam",
    "usa",
    "us only",
    "uk",
    "united kingdom",
    "ireland",
    "europe",
    "emea",
    "eastern europe",
    "nordics",
    "apac",
    "asia",
    "india",
    "japan",
    "australia",
    "singapore",
    "philippines",
    "israel",
    "germany",
    "austria",
    "switzerland",
    "france",
    "netherlands",
    "belgium",
    "spain",
    "portugal",
    "italy",
    "poland",
    "hungary",
    "romania",
    "czech",
    "sweden",
    "norway",
    "denmark",
    "finland",
    "turkey",
    "türkiye",
    "mexico",
    "argentina",
    "chile",
    "colombia",
    "peru",
    "africa",
    "nigeria",
    "kenya",
    "egypt",
)


def _split_places(text: str) -> list[str]:
    parts = (p.strip().lower() for p in re.split(r"[,;|/]| - | – |\(|\)", text))
    return [p for p in parts if p]


def open_to_profile(candidate: JobCandidate, accepted: list[str]) -> bool:
    """Keep jobs whose place could include the person; triage decides the rest.

    A named place wins over "Remote": "Argentina, Remote" is a job for Argentina.
    With no location, a country at the end of the title counts.
    """
    if candidate.location_restrictions:
        return True
    in_title = _split_places(candidate.title)[1:]
    if any(region.lower() == part for part in in_title for region in accepted):
        return True
    if any(part in _FOREIGN_PLACES for part in in_title):
        return False
    if not candidate.location:
        return True
    places = _split_places(candidate.location)
    if any(region.lower() in place for place in places for region in accepted):
        return True
    named = [p for p in places if not any(word in p for word in _OPEN_PLACES)]
    return not named


class CompanyBoardsSource:
    key = "empresas"
    label = "Empresas salvas"

    def __init__(self, client: httpx.Client | None = None):
        self._client = client or httpx.Client(
            timeout=30, headers={"User-Agent": USER_AGENT}, follow_redirects=True
        )

    def fetch(self, since: datetime | None, config: TriageConfig) -> FetchResult:
        """Every listed job of every saved site, each run: the boards are small and the
        jobs already saved are skipped."""
        candidates: list[JobCandidate] = []
        errors: list[str] = []
        read = 0
        hiring = config.hiring
        for site in config.collection.company_sites:
            try:
                jobs = list_jobs(site, self._client)
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
                errors.append(f"{site.company}: {str(error).splitlines()[0][:120]}")
                continue
            if jobs is None:
                continue
            read += len(jobs)
            candidates += [job for job in jobs if open_to_profile(job, hiring.accepted_regions)]
        return FetchResult(candidates, read, "; ".join(errors) or None)
