"""Indeed job alert emails.

Reads the text/plain part: per job, title, "Company - Place", then optional
salary, "Easily apply", a snippet and the age, and last a personal redirect
link. The link hides the job key, so the id is a hash of company, title and
place, which stays the same across alerts.
"""

import hashlib
import re

from app.gmail.client import Message
from app.sources.alert_text import age, published, work_mode
from app.sources.base import JobCandidate

_LINK = re.compile(r"^https://(?:engage|www|[a-z]{2})\.indeed\.com/\S+$")
_SALARY = re.compile(r"(\$|R\$|€|£)\s?[\d.,]+|\ban? (year|hour|month)\b|por (ano|hora|mês)", re.I)
_STOP = re.compile(r"^(do not share this email|não compartilhe)", re.I)


def parse(message: Message) -> list[JobCandidate]:
    jobs: dict[str, JobCandidate] = {}
    block: list[str] = []
    for raw in message.text.splitlines():
        line = raw.strip()
        if _STOP.match(line):
            break
        if not _LINK.match(line):
            if "http" in line:
                block = []  # header or footer links, not a job
            elif line:
                block.append(line)
            continue
        candidate = _job(block, line, message)
        if candidate:
            jobs.setdefault(candidate.external_id, candidate)
        block = []
    return list(jobs.values())


def _job(block: list[str], link: str, message: Message) -> JobCandidate | None:
    where = next((i for i, text in enumerate(block) if " - " in text and i > 0), None)
    if where is None:
        return None
    title = block[where - 1]
    company, _, place = block[where].partition(" - ")
    rest = block[where + 1 :]
    ago = next((text for text in rest if age(text) is not None), None)
    salary = next((text for text in rest if _SALARY.search(text)), None)
    key = f"{company.lower()}|{title.lower()}|{place.lower()}"
    return JobCandidate(
        external_id=hashlib.sha1(key.encode()).hexdigest()[:16],
        title=title,
        company=company.strip(),
        url=link,
        published_at=published(message.received_at, ago),
        location=place.strip(),
        work_mode=work_mode(title, place),
        salary_text=salary,
        source_ref=f"gmail:{message.id}",
    )
