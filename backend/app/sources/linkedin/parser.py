"""LinkedIn job alert emails (job alerts and "jobs similar to").

Reads the text/plain part: each job is a block of lines ending in
"View job: https://www.linkedin.com/comm/jobs/view/<id>/...". The id comes from
that link and the job links to linkedin.com/jobs/view/<id>.
"""

import re

from app.gmail.client import Message
from app.sources.alert_text import work_mode
from app.sources.base import JobCandidate

_VIEW = re.compile(r"View job:\s*https://www\.linkedin\.com/(?:comm/)?jobs/view/(\d+)")
_NOISE = re.compile(
    r"^(apply with resume.*|easy apply|this company is actively hiring|actively recruiting"
    r"|promoted|be an early applicant|\d+ (school )?alumni|hi \w+|.* is hiring for .*"
    r"|.*based on your alert.*|jobs similar to .*|.*https?://.*|-+)$",
    re.I,
)


def parse(message: Message) -> list[JobCandidate]:
    jobs: dict[str, JobCandidate] = {}
    lines: list[str] = []
    for raw in message.text.splitlines():
        line = raw.strip()
        found = _VIEW.search(line)
        if not found:
            if line and not _NOISE.match(line):
                lines.append(line)
            elif line.startswith("---"):
                lines = []
            continue
        if len(lines) >= 3:
            title, company, location = lines[-3:]
            job_id = found.group(1)
            jobs.setdefault(
                job_id,
                JobCandidate(
                    external_id=job_id,
                    title=title,
                    company=company,
                    url=f"https://www.linkedin.com/jobs/view/{job_id}/",
                    published_at=message.received_at,
                    location=location,
                    work_mode=work_mode(title, location),
                    source_ref=f"gmail:{message.id}",
                ),
            )
        lines = []
    return list(jobs.values())
