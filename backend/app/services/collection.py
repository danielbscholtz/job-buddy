"""Filters every source applies while collecting. A job that fails one is never saved."""

import re
from datetime import datetime, timedelta

from app.sources.base import JobCandidate
from app.text import detect_language
from app.triage_config import TriageConfig


def rejection(candidate: JobCandidate, config: TriageConfig, now: datetime) -> str | None:
    """Why the candidate is left out, or None to keep it."""
    rules = config.collection
    for pattern in rules.discard_titles:
        if re.search(pattern, candidate.title, re.IGNORECASE):
            return "cargo"
    if candidate.expires_at is not None and candidate.expires_at < now:
        return "expirada"
    too_old = candidate.published_at < now - timedelta(days=rules.max_age_days)
    if too_old and rules.site_for(candidate.company) is None:
        return "antiga"
    language = detect_language(" ".join(filter(None, [candidate.title, candidate.description])))
    if language is not None and language not in rules.languages:
        return "idioma"
    return None
