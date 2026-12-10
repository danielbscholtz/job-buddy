"""Search terms, collection filters and triage rules, read from config/triage.yaml.

The real file holds a personal profile and stays out of Git; the repository
ships config/triage.example.yaml with made-up data, used when the real one is missing.
"""

import re
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator

BACKEND = Path(__file__).resolve().parents[1]


class Pattern(BaseModel):
    """A rule: any of its regular expressions (case-insensitive) triggers it."""

    reason: str
    patterns: list[str]

    @field_validator("patterns")
    @classmethod
    def _valid_regex(cls, value: list[str]) -> list[str]:
        for pattern in value:
            re.compile(pattern)
        return value

    def search(self, text: str) -> re.Match[str] | None:
        for pattern in self.patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match
        return None


class Weighted(BaseModel):
    weight: int
    patterns: list[str]


class Search(BaseModel):
    himalayas: list[str] = Field(default_factory=list)
    gupy: list[str] = Field(default_factory=list)
    # We Work Remotely category feeds, e.g. remote-management-and-finance-jobs.
    weworkremotely: list[str] = Field(default_factory=list)


class Collection(BaseModel):
    """Filters applied while collecting: a job that fails one is never saved."""

    discard_titles: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=lambda: ["en", "pt"])
    max_age_days: int = 30
    # Companies whose own careers site is checked instead of max_age_days.
    company_sites: list["CompanySite"] = Field(default_factory=list)

    def site_for(self, company: str) -> "CompanySite | None":
        name = company.strip().casefold()
        return next((s for s in self.company_sites if s.company.casefold() == name), None)


class CompanySite(BaseModel):
    """A company's careers site. board names its public job board when the site
    itself is drawn by script: ashby:<slug>, greenhouse:<slug> or lever:<slug>.
    Without board, the job boards are read from the url, or else the page text."""

    company: str
    url: str
    board: str | None = None


class Currency(BaseModel):
    accepted: list[str] = Field(default_factory=lambda: ["USD", "EUR"])
    accepted_in_brazil: list[str] = Field(default_factory=lambda: ["BRL"])
    caveat: list[str] = Field(default_factory=lambda: ["CAD"])


class Hiring(BaseModel):
    """Filter 2: who the company hires, and where."""

    accepted_regions: list[str] = Field(default_factory=list)
    blocked_countries: list[str] = Field(default_factory=list)
    blocked_patterns: list[Pattern] = Field(default_factory=list)


class Track(BaseModel):
    """A kind of job the person competes for, told apart by the title.

    max_years: the most experience a listing may require and still be worth
    applying to. blocked_titles: seniority words that put the job out of reach
    in this track (a senior developer job, a sales manager job). always_go_titles:
    titles that enter as GO whatever the other checks or Claude say (a junior
    developer job); only discarded titles and companies that can't hire there stop them.
    """

    label: str
    title_patterns: list[str]
    max_years: int
    blocked_titles: list[str] = Field(default_factory=list)
    always_go_titles: list[str] = Field(default_factory=list)

    @field_validator("title_patterns", "blocked_titles", "always_go_titles")
    @classmethod
    def _valid_regex(cls, value: list[str]) -> list[str]:
        for pattern in value:
            re.compile(pattern)
        return value

    def matches(self, title: str) -> bool:
        return any(re.search(p, title, re.IGNORECASE) for p in self.title_patterns)

    def blocked(self, title: str) -> bool:
        return any(re.search(p, title, re.IGNORECASE) for p in self.blocked_titles)

    def always_go(self, title: str) -> bool:
        return any(re.search(p, title, re.IGNORECASE) for p in self.always_go_titles)


class Fit(BaseModel):
    families: dict[str, Weighted] = Field(default_factory=dict)
    sectors: dict[str, Weighted] = Field(default_factory=dict)
    keyword_weight: int = 1
    keywords: list[str] = Field(default_factory=list)


class TriageConfig(BaseModel):
    search: Search = Field(default_factory=Search)
    collection: Collection = Field(default_factory=Collection)
    move_date: date
    currency: Currency = Field(default_factory=Currency)
    hiring: Hiring = Field(default_factory=Hiring)
    # Filter 3: fails the job when required; "nice to have" mentions do not count.
    eliminatory: list[Pattern] = Field(default_factory=list)
    optional_markers: list[str] = Field(default_factory=list)
    # Filter 4: works only by moving and staying abroad.
    relocation: list[Pattern] = Field(default_factory=list)
    # Extra checks: become caveats, never NO-GO.
    caveats: list[Pattern] = Field(default_factory=list)
    max_travel_percent: int = 10
    # Checked in order; the first track whose title matches decides. A job that
    # matches none is out of profile. Empty: every title passes.
    tracks: dict[str, Track] = Field(default_factory=dict)
    fit: Fit = Field(default_factory=Fit)
    # Free text about the person, read by the Claude analysis (never by the rules).
    profile: str = ""


def config_path(explicit: str | None = None) -> Path:
    if explicit:
        return Path(explicit)
    real = BACKEND / "config" / "triage.yaml"
    return real if real.exists() else BACKEND / "config" / "triage.example.yaml"


def load_config(path: Path) -> TriageConfig:
    with path.open(encoding="utf-8") as handle:
        return TriageConfig.model_validate(yaml.safe_load(handle))


@lru_cache
def get_config(path: str | None = None) -> TriageConfig:
    """Cached; call get_config.cache_clear() after editing the file."""
    return load_config(config_path(path))
