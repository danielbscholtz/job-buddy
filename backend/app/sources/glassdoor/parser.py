"""Glassdoor job alert emails ("Alerta de vaga").

The email is HTML only. Each job is a link to /partner/jobListing.htm carrying
jobListingId; inside it, in order: company (sometimes twice), rating, title,
place and age. The CSS class names are generated, so only the text is read.
"""

import re
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup

from app.gmail.client import Message
from app.sources.alert_text import age, published, work_mode
from app.sources.base import JobCandidate

_RATING = re.compile(r"^\d[.,]\d\s*★?$")
_SKIP = re.compile(r"^(candidatura rápida|easy apply|novo|new|★)$", re.I)


def _company(text: str) -> str:
    # Without a logo the name comes twice: "ACME LTDAACME LTDA".
    half = len(text) // 2
    if len(text) % 2 == 0 and text[:half] == text[half:]:
        return text[:half]
    return text


def _place(text: str) -> str:
    return "Brasil (remoto)" if text.lower() in ("trabalho remoto", "remote") else text


def parse(message: Message) -> list[JobCandidate]:
    soup = BeautifulSoup(message.html, "html.parser")
    jobs: dict[str, JobCandidate] = {}
    for link in soup.find_all("a", href=True):
        query = parse_qs(urlsplit(link["href"]).query)
        job_id = (query.get("jobListingId") or [None])[0]
        if not job_id or job_id in jobs:
            continue
        parts = [
            " ".join(s.split())
            for s in link.stripped_strings
            if s.strip() and not _RATING.match(s.strip()) and not _SKIP.match(s.strip())
        ]
        ago = next((p for p in reversed(parts) if age(p) is not None), None)
        parts = [p for p in parts if p != ago]
        if len(parts) < 3:
            continue
        company, title, place = _company(parts[0]), parts[1], parts[2]
        jobs[job_id] = JobCandidate(
            external_id=job_id,
            title=title,
            company=company,
            # The link from the email: it is the one sure to open the job.
            url=link["href"],
            published_at=published(message.received_at, ago),
            location=_place(place),
            work_mode=work_mode(title, place),
            source_ref=f"gmail:{message.id}",
        )
    return list(jobs.values())
