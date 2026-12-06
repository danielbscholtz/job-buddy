"""Automatic triage: verdict (GO, GO with caveats, NO-GO, to review), reasons and fit score.

Rules come from config/triage.yaml. Keyword rules miss context, so the verdict is
a first pass that sorts the board, never the final decision: the person can
override it, and the override is never undone by a new triage.
"""

import re
from dataclasses import dataclass, field

from app.domain import Verdict, WorkMode
from app.triage_config import TriageConfig

_CURRENCY_CODES = r"\b(USD|EUR|BRL|CAD|GBP|AUD|NZD|INR|PHP|MXN|ARS|COP|CLP|PLN|CHF|SGD|ZAR)\b"
_CURRENCY_SYMBOLS = {"R$": "BRL", "€": "EUR", "£": "GBP", "US$": "USD"}
_SECTION_HEADER = re.compile(r"^[^.!?]{2,80}:?$")


@dataclass
class TriageInput:
    title: str
    location: str
    work_mode: str
    description: str | None
    salary_text: str | None = None
    currency: str | None = None
    location_restrictions: list[str] = field(default_factory=list)


@dataclass
class TriageResult:
    verdict: Verdict
    reasons: list[str]
    fit_score: int


def _currencies(job: TriageInput) -> set[str]:
    found = {job.currency.upper()} if job.currency else set()
    text = " ".join(filter(None, [job.salary_text, job.description]))
    found |= {m.upper() for m in re.findall(_CURRENCY_CODES, text)}
    found |= {code for symbol, code in _CURRENCY_SYMBOLS.items() if symbol in text}
    return found


def _is_brazil_job(job: TriageInput) -> bool:
    places = " ".join([job.location, *job.location_restrictions]).lower()
    return "brazil" in places or "brasil" in places


def _check_currency(job: TriageInput, config: TriageConfig) -> tuple[str | None, str | None]:
    """Filter 1. Returns (failure, caveat)."""
    rules = config.currency
    found = _currencies(job)
    if not found:
        return None, None
    accepted = set(rules.accepted)
    if _is_brazil_job(job):
        accepted |= set(rules.accepted_in_brazil)
    if found & accepted:
        return None, None
    if found & set(rules.caveat):
        return None, f"Paga em {', '.join(sorted(found & set(rules.caveat)))}"
    return f"Moeda fora do aceito ({', '.join(sorted(found))})", None


def _check_hiring(job: TriageInput, config: TriageConfig) -> str | None:
    """Filter 2. Returns the failure reason, if any."""
    if job.work_mode in (WorkMode.ONSITE, WorkMode.HYBRID):
        return "Presencial ou híbrida"
    rules = config.hiring
    restrictions = [r.lower() for r in job.location_restrictions]
    if restrictions:
        accepted = {r.lower() for r in rules.accepted_regions}
        if not any(r in accepted for r in restrictions):
            return f"Só contrata em {', '.join(job.location_restrictions[:4])}"
    text = "\n".join(filter(None, [job.location, job.description]))
    for rule in rules.blocked_patterns:
        if rule.search(text):
            return rule.reason
    return None


def _sections(description: str) -> list[tuple[str, str]]:
    """(section header, line) pairs, so a requirement can be told apart from a nice-to-have."""
    header = ""
    pairs = []
    for line in description.splitlines():
        if not line.startswith("- ") and _SECTION_HEADER.match(line):
            header = line
        pairs.append((header, line))
    return pairs


def _optional(text: str, config: TriageConfig) -> bool:
    return any(re.search(marker, text, re.IGNORECASE) for marker in config.optional_markers)


def _check_requirements(description: str, config: TriageConfig) -> list[str]:
    """Filter 3. Each required eliminatory item found is a failure reason."""
    failures = []
    pairs = _sections(description)
    for rule in config.eliminatory:
        for header, line in pairs:
            if rule.search(line) and not _optional(line, config) and not _optional(header, config):
                failures.append(rule.reason)
                break
    return failures


def _travel_caveat(description: str, config: TriageConfig) -> str | None:
    for match in re.finditer(
        r"(\d{1,3})\s?%[^.\n]{0,40}travel|travel[^.\n]{0,40}?(\d{1,3})\s?%",
        description,
        re.IGNORECASE,
    ):
        percent = int(match.group(1) or match.group(2))
        if percent > config.max_travel_percent:
            return f"Viagens de {percent}% do tempo"
    return None


def fit_score(job: TriageInput, config: TriageConfig) -> int:
    title = job.title
    body = " ".join(filter(None, [job.title, job.description]))
    score = 0
    for family in config.fit.families.values():
        if any(re.search(p, title, re.IGNORECASE) for p in family.patterns):
            score += family.weight
            break
    for sector in config.fit.sectors.values():
        if any(re.search(p, body, re.IGNORECASE) for p in sector.patterns):
            score += sector.weight
    for keyword in config.fit.keywords:
        if re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", body, re.IGNORECASE):
            score += config.fit.keyword_weight
    return score


def triage(job: TriageInput, config: TriageConfig) -> TriageResult:
    failures: list[str] = []
    caveats: list[str] = []

    currency_failure, currency_caveat = _check_currency(job, config)
    if currency_failure:
        failures.append(currency_failure)
    if currency_caveat:
        caveats.append(currency_caveat)

    hiring_failure = _check_hiring(job, config)
    if hiring_failure:
        failures.append(hiring_failure)

    if job.description:
        failures += _check_requirements(job.description, config)
        for rule in config.relocation:
            if rule.search(job.description):
                failures.append(rule.reason)
        for rule in config.caveats:
            if rule.search(job.description):
                caveats.append(rule.reason)
        travel = _travel_caveat(job.description, config)
        if travel:
            caveats.append(travel)

    score = fit_score(job, config)
    if failures:
        return TriageResult(Verdict.NO_GO, failures + caveats, score)
    if not job.description:
        return TriageResult(Verdict.REVIEW, ["Sem descrição: triagem só por cargo e local"], score)
    if caveats:
        return TriageResult(Verdict.GO_CAVEATS, caveats, score)
    return TriageResult(Verdict.GO, [], score)
