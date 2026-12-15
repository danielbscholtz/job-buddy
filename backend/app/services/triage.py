"""Automatic triage: verdict (GO, GO with caveats, NO-GO, to review), reasons and fit score.

Rules come from config/triage.yaml. Keyword rules miss context, so the verdict is
a first pass that sorts the board, never the final decision: the person can
override it, and the override is never undone by a new triage.
"""

import re
from dataclasses import dataclass, field

from app.domain import Verdict, WorkMode
from app.places import FOREIGN_PLACES, OPEN_PLACES, names, place_is_known, split_places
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


# Marks a job whose title the track always lets in: its level and the years it asks
# never rule it out (a caveat at most), but hard rules (place, currency, relocation)
# and Claude's analysis still count.
ALWAYS_GO_REASON = "Entra sempre como GO (regra da trilha)"


@dataclass
class TriageResult:
    verdict: Verdict
    reasons: list[str]
    fit_score: int
    track: str | None = None


# "5+ years", "3-5 years of experience", "at least 4 years", "3 anos de experiência".
_YEARS = re.compile(
    r"(?:at least|minimum(?: of)?|min\.?|mínimo(?: de)?)?\s*\b(\d{1,2})\s*\+?"
    r"(?:\s*(?:-|–|to|a)\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?|anos?)\b",
    re.IGNORECASE,
)
_EXPERIENCE = re.compile(
    r"experi[eê]n|\bexp\b|\byears? of\b|\banos? de\b|\bworking\b", re.IGNORECASE
)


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


def _blocked_place(job: TriageInput, accepted: list[str], blocked: list[str]) -> str | None:
    """Where the job hires, when that leaves the person out: a blocked country in the
    location or at the end of the title ("Payroll Lead - Canada"), or a location of
    foreign countries only. Needed on re-triage, which no longer has the source's
    location_restrictions."""
    location = split_places(job.location)
    in_title = split_places(job.title)[1:]
    # A country in the title is narrower than a region in the location:
    # "Engineer (Mexico)" listed for "Latin America" is a job for Mexico.
    if not any(names(in_title, region) for region in accepted):
        country = next((p for p in in_title if p in FOREIGN_PLACES), None)
        if country:
            return country.title()
    places = location + in_title
    if any(names(places, region) for region in accepted):
        return None
    country = next((c for c in blocked if names(places, c)), None)
    if country:
        return country
    if (
        not job.location_restrictions
        and location
        and all(p in FOREIGN_PLACES or any(w in p for w in OPEN_PLACES) for p in location)
    ):
        foreign = [p.title() for p in location if p in FOREIGN_PLACES]
        return ", ".join(foreign[:4]) or None
    return None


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
    blocked = _blocked_place(job, rules.accepted_regions, rules.blocked_countries)
    if blocked:
        return f"Só contrata em {blocked}"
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


def track_of(title: str, config: TriageConfig) -> str | None:
    for key, track in config.tracks.items():
        if track.matches(title):
            return key
    return None


def required_years(description: str, config: TriageConfig) -> int | None:
    """Most years of experience a required line asks for; nice-to-have lines don't count."""
    found = []
    for header, line in _sections(description):
        if _optional(line, config) or _optional(header, config) or not _EXPERIENCE.search(line):
            continue
        found += [int(m.group(1)) for m in _YEARS.finditer(line) if int(m.group(1)) <= 20]
    return max(found) if found else None


def _check_track(job: TriageInput, config: TriageConfig) -> tuple[str | None, str | None]:
    """Filter 0: is this a kind of job the profile competes for? Returns (track, failure)."""
    if not config.tracks:
        return None, None
    key = track_of(job.title, config)
    if key is None:
        return None, "Fora das áreas do perfil"
    track = config.tracks[key]
    if track.blocked(job.title):
        return key, f"Nível acima do perfil em {track.label}"
    if job.description:
        years = required_years(job.description, config)
        if years is not None and years > track.max_years:
            return key, f"Pede {years}+ anos; em {track.label} o limite é {track.max_years}"
    return key, None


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


def _place_caveat(job: TriageInput, config: TriageConfig) -> str | None:
    """Alert jobs carry no description, only a place: say what is left to confirm."""
    if job.description:
        return None
    if not place_is_known(job.location, config.hiring.accepted_regions):
        return f"Local não reconhecido como Brasil ({job.location or 'sem local'}); confira o país"
    if job.work_mode == WorkMode.UNKNOWN:
        return f"Modalidade não informada (local: {job.location}); confira se é remota"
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

    discarded = any(
        re.search(p, job.title, re.IGNORECASE) for p in config.collection.discard_titles
    )
    if discarded:
        failures.append("Cargo descartado pelas regras da coleta")

    track, track_failure = _check_track(job, config)
    if track_failure:
        failures.append(track_failure)

    currency_failure, currency_caveat = _check_currency(job, config)
    if currency_failure:
        failures.append(currency_failure)
    if currency_caveat:
        caveats.append(currency_caveat)

    hiring_failure = _check_hiring(job, config)
    if hiring_failure:
        failures.append(hiring_failure)

    requirement_failures = _check_requirements(job.description, config) if job.description else []
    failures += requirement_failures
    if job.description:
        for rule in config.relocation:
            if rule.search(job.description):
                failures.append(rule.reason)
        travel = _travel_caveat(job.description, config)
        if travel:
            caveats.append(travel)

    # Caveats read the title too: some only say "híbrido" there.
    title_and_text = f"{job.title}\n{job.description or ''}"
    caveats += [rule.reason for rule in config.caveats if rule.search(title_and_text)]
    place = _place_caveat(job, config)
    if place:
        caveats.insert(0, place)

    score = fit_score(job, config)
    always_go = bool(track) and config.tracks[track].always_go(job.title) and not discarded
    if always_go:
        # Level and experience never rule out a job the track always lets in; what the
        # listing asks still shows as a caveat. Place, currency and relocation still count.
        soft = [f for f in [track_failure, *requirement_failures] if f]
        failures = [f for f in failures if f not in soft]
        caveats = [f for f in soft if not f.startswith("Nível acima")] + caveats
    if failures:
        return TriageResult(Verdict.NO_GO, failures + caveats, score, track)
    if always_go:
        verdict = Verdict.GO_CAVEATS if caveats else Verdict.GO
        return TriageResult(verdict, [ALWAYS_GO_REASON, *caveats], score, track)
    if not job.description:
        # Some careers sites show only the title and place: worth a look, not a GO.
        reason = "Sem descrição: triagem só por cargo e local; confira no site"
        # The place to confirm comes first: it is what the card shows.
        first = caveats[:1] if place else []
        rest = caveats[1:] if place else caveats
        return TriageResult(Verdict.GO_CAVEATS, [*first, reason, *rest], score, track)
    if caveats:
        return TriageResult(Verdict.GO_CAVEATS, caveats, score, track)
    return TriageResult(Verdict.GO, [], score, track)
