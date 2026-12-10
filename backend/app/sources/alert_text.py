"""Small helpers shared by the alert email parsers."""

import re
from datetime import datetime, timedelta

from app.domain import WorkMode

_REMOTE = re.compile(r"\b(remot[eo]|home ?office|trabalho remoto|100% remoto)\b", re.I)
_HYBRID = re.compile(r"\b(h[ií]brid[oa]|hybrid)\b", re.I)
_ONSITE = re.compile(r"\b(presencial|on-?site)\b", re.I)


def work_mode(*texts: str) -> WorkMode:
    text = " ".join(texts)
    if _HYBRID.search(text):
        return WorkMode.HYBRID
    if _ONSITE.search(text):
        return WorkMode.ONSITE
    if _REMOTE.search(text):
        return WorkMode.REMOTE
    return WorkMode.UNKNOWN


_AGE = re.compile(
    r"^(?:(\d+)\s*(h|hr|hours?|horas?|d|dias?|dia\(s\)|days?)(?:\s+ago)?|just posted|today|hoje"
    r"|(\d+)\+?\s*d(?:ays?)?\+?(?:\s+ago)?)$",
    re.I,
)


def age(text: str) -> timedelta | None:
    """'6 dia(s)', '17h', '30d+', '2 days ago', 'Just posted' -> how long ago."""
    match = _AGE.match(text.strip())
    if not match:
        return None
    number, unit, days = match.groups()
    if days:
        return timedelta(days=int(days))
    if not number:
        return timedelta(0)
    if unit.lower().startswith("h"):
        return timedelta(hours=int(number))
    return timedelta(days=int(number))


def published(received_at: datetime, ago: str | None) -> datetime:
    delta = age(ago) if ago else None
    return received_at - delta if delta else received_at
