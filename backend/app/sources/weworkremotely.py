"""We Work Remotely RSS feeds, one per category. No key.

Terms we follow: free use with a link back, so each job links to its page on
We Work Remotely. The feeds are read once per run.
"""

import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx

from app.domain import WorkMode
from app.sources.base import FetchResult, JobCandidate
from app.text import html_to_text
from app.triage_config import TriageConfig

FEED_URL = "https://weworkremotely.com/categories/{category}.rss"
USER_AGENT = "job-buddy (personal job tracker; https://github.com/danielbscholtz/job-buddy)"

# The feed's <region>, as the countries triage compares with accepted_regions.
REGIONS = {
    "anywhere in the world": [],
    "latin america only": ["Latin America"],
    "north america only": ["North America"],
    "usa only": ["United States"],
    "canada only": ["Canada"],
    "uk only": ["United Kingdom"],
    "europe only": ["Europe"],
    "asia only": ["Asia"],
    "oceania only": ["Australia", "New Zealand"],
    "africa only": ["Africa"],
}


def _text(item: ElementTree.Element, tag: str) -> str:
    return (item.findtext(tag) or "").strip()


def to_candidate(item: ElementTree.Element) -> JobCandidate:
    company, _, title = _text(item, "title").partition(": ")
    if not title:
        company, title = "", company
    url = _text(item, "guid") or _text(item, "link").split("?")[0]
    region = _text(item, "region")
    restrictions = REGIONS.get(region.lower(), [region] if region else [])
    description = _text(item, "description")
    published = _text(item, "pubDate")
    return JobCandidate(
        external_id=urlsplit(url).path.removeprefix("/remote-jobs/")[:200],
        title=title.strip(),
        company=company.strip() or "Empresa no We Work Remotely",
        url=url,
        published_at=parsedate_to_datetime(published) if published else datetime.now(UTC),
        location=", ".join(restrictions) or "Worldwide",
        work_mode=WorkMode.REMOTE,
        description=html_to_text(description) if description else None,
        source_ref=url,
        location_restrictions=restrictions,
    )


def open_to(candidate: JobCandidate, accepted: list[str]) -> bool:
    """Most of the feed hires in one country: keep only what the profile can take."""
    if not candidate.location_restrictions:
        return True
    wanted = {region.lower() for region in accepted}
    return any(r.lower() in wanted for r in candidate.location_restrictions)


class WeWorkRemotelySource:
    key = "weworkremotely"
    label = "We Work Remotely"

    def __init__(self, client: httpx.Client | None = None, delay: float = 1.0):
        self._client = client or httpx.Client(
            timeout=30, headers={"User-Agent": USER_AGENT}, follow_redirects=True
        )
        self._delay = delay

    def fetch(self, since: datetime | None, config: TriageConfig) -> FetchResult:
        seen: dict[str, JobCandidate] = {}
        items_read = 0
        errors = []
        for n, category in enumerate(config.search.weworkremotely):
            if n and self._delay:
                time.sleep(self._delay)
            try:
                response = self._client.get(FEED_URL.format(category=category))
                response.raise_for_status()
                items = ElementTree.fromstring(response.content).iter("item")
                candidates = [to_candidate(item) for item in items]
            except (httpx.HTTPError, ElementTree.ParseError) as error:
                errors.append(f"{category}: {type(error).__name__}")
                continue
            items_read += len(candidates)
            for candidate in candidates:
                if since and candidate.published_at < since:
                    continue
                if open_to(candidate, config.hiring.accepted_regions):
                    seen.setdefault(candidate.external_id, candidate)
        return FetchResult(list(seen.values()), items_read, "; ".join(errors) or None)
