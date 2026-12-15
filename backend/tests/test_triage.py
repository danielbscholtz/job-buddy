from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.domain import Verdict, WorkMode
from app.services.collection import rejection
from app.services.triage import ALWAYS_GO_REASON, TriageInput, triage
from app.sources.base import JobCandidate
from app.text import detect_language, html_to_text
from app.triage_config import load_config

CONFIG = load_config(Path(__file__).parents[1] / "config" / "triage.example.yaml")
NOW = datetime(2026, 12, 6, tzinfo=UTC)
ENGLISH = (
    "You will join our team and work with the finance group to build reports for "
    "customers. This is a remote role and you will report to the head of data."
)


def job(**fields) -> TriageInput:
    base = {
        "title": "Data Analyst",
        "location": "Worldwide",
        "work_mode": WorkMode.REMOTE,
        "description": ENGLISH,
    }
    return TriageInput(**(base | fields))


def test_clean_job_is_go():
    result = triage(job(currency="USD"), CONFIG)
    assert result.verdict == Verdict.GO
    assert result.reasons == []
    assert result.fit_score >= 5


def test_no_description_is_a_caveat():
    """Some careers sites show only the title and place."""
    result = triage(job(description=None), CONFIG)
    assert result.verdict == Verdict.GO_CAVEATS
    assert result.reasons[0].startswith("Sem descrição")


@pytest.mark.parametrize(
    ("fields", "verdict"),
    [
        ({"currency": "GBP"}, Verdict.NO_GO),
        ({"currency": "BRL"}, Verdict.NO_GO),
        ({"currency": "BRL", "location_restrictions": ["Brazil"]}, Verdict.GO),
        ({"currency": "CAD"}, Verdict.GO_CAVEATS),
        ({"salary_text": "R$ 8.000 / month", "location": "Brazil"}, Verdict.GO),
    ],
)
def test_currency_filter(fields, verdict):
    assert triage(job(**fields), CONFIG).verdict == verdict


def test_hybrid_and_country_lists_fail():
    assert triage(job(work_mode=WorkMode.HYBRID), CONFIG).verdict == Verdict.NO_GO
    blocked = triage(job(location_restrictions=["United States"]), CONFIG)
    assert blocked.reasons == ["Só contrata em United States"]
    assert triage(job(location_restrictions=["Brazil", "Chile"]), CONFIG).verdict == Verdict.GO
    us_only = triage(job(description=ENGLISH + "\nYou must be located in the US."), CONFIG)
    assert us_only.reasons == ["Só contrata nos EUA"]


def test_required_item_fails_but_nice_to_have_does_not():
    required = ENGLISH + "\nRequirements:\n- 6+ years in analytics"
    assert triage(job(description=required), CONFIG).reasons == ["Pede 5+ anos de experiência"]
    optional_line = ENGLISH + "\nRequirements:\n- 6+ years in analytics is a plus"
    assert triage(job(description=optional_line), CONFIG).verdict == Verdict.GO
    optional_section = ENGLISH + "\nNice to have:\n- 6+ years in analytics"
    assert triage(job(description=optional_section), CONFIG).verdict == Verdict.GO


def test_relocation_fails_and_caveats_stay_go():
    moving = triage(job(description=ENGLISH + "\nYou must relocate to Toronto."), CONFIG)
    assert moving.verdict == Verdict.NO_GO
    travel = triage(job(description=ENGLISH + "\nUp to 25% travel."), CONFIG)
    assert travel.verdict == Verdict.GO_CAVEATS
    assert travel.reasons == ["Viagens de 25% do tempo"]
    light = triage(job(description=ENGLISH + "\nTravel up to 5% of the time."), CONFIG)
    assert light.verdict == Verdict.GO


def candidate(**fields) -> JobCandidate:
    base = {
        "external_id": "x",
        "title": "Data Analyst",
        "company": "Acme",
        "url": "https://acme.example/jobs/1",
        "published_at": NOW - timedelta(days=2),
        "description": ENGLISH,
    }
    return JobCandidate(**(base | fields))


def test_collection_filters():
    assert rejection(candidate(), CONFIG, NOW) is None
    assert rejection(candidate(title="Head of Data"), CONFIG, NOW) == "cargo"
    assert rejection(candidate(title="VP, Finance"), CONFIG, NOW) == "cargo"
    assert rejection(candidate(title="Senior Data Analyst"), CONFIG, NOW) is None
    old = candidate(published_at=NOW - timedelta(days=31))
    assert rejection(old, CONFIG, NOW) == "antiga"
    expired = candidate(expires_at=NOW - timedelta(days=1))
    assert rejection(expired, CONFIG, NOW) == "expirada"
    spanish = (
        "Buscamos una persona con experiencia en datos para el equipo de finanzas y "
        "los clientes de la empresa en toda la región con las mejores prácticas del sector"
    )
    assert rejection(candidate(description=spanish), CONFIG, NOW) == "idioma"


def test_text_helpers():
    text = html_to_text("<p>About</p><ul><li>SQL</li><li>Python</li></ul>")
    assert text == "About\n- SQL\n- Python"
    assert detect_language(ENGLISH) == "en"
    assert detect_language("Curto") is None


def test_tracks_by_title_level_and_years():
    outside = triage(job(title="Video Editor"), CONFIG)
    assert outside.verdict == Verdict.NO_GO
    assert outside.reasons == ["Fora das áreas do perfil"]

    senior = triage(job(title="Senior Data Analyst"), CONFIG)
    assert senior.track == "data"
    assert senior.reasons == ["Nível acima do perfil em Dados"]

    too_many = triage(job(description=ENGLISH + "\nYou have 4+ years of experience."), CONFIG)
    assert too_many.reasons == ["Pede 4+ anos; em Dados o limite é 3"]
    within = triage(job(description=ENGLISH + "\n2-3 years of experience in SQL."), CONFIG)
    assert within.verdict == Verdict.GO
    optional = triage(job(description=ENGLISH + "\nNice to have:\n- 6 years of experience"), CONFIG)
    assert optional.verdict == Verdict.GO

    support = triage(job(title="Customer Support Lead", description=ENGLISH), CONFIG)
    assert support.track == "customer" and support.verdict == Verdict.GO


def test_required_years_ignores_company_age():
    from app.services.triage import required_years

    assert required_years("We were founded 10 years ago.", CONFIG) is None
    assert required_years("- 3 anos de experiência com folha", CONFIG) == 3


def test_discarded_title_is_no_go_on_rerun():
    """Jobs saved before a title was added to discard_titles fall out on the next triage."""
    result = triage(job(title="Estágio em Data Analytics"), CONFIG)
    assert result.verdict == Verdict.NO_GO
    assert "Cargo descartado pelas regras da coleta" in result.reasons


def test_onsite_or_hybrid_is_a_caveat():
    description = ENGLISH + " Hybrid role: two days a week in our office."
    result = triage(job(description=description), CONFIG)
    assert result.verdict == Verdict.GO_CAVEATS
    assert "Menciona trabalho presencial ou híbrido" in result.reasons


def test_caveats_read_the_title_too():
    result = triage(job(title="Data Analyst | Remoto, Híbrido ou Presencial"), CONFIG)
    assert "Menciona trabalho presencial ou híbrido" in result.reasons


def test_recruiter_listing_is_a_caveat():
    description = ENGLISH + " Our client is a fast-growing fintech."
    result = triage(job(description=description), CONFIG)
    assert "Vaga via recrutadora: empresa final não informada" in result.reasons


def test_always_go_title_wins_over_level_rules_but_not_discards():
    long_ask = ENGLISH + " Requirements: 6+ years of experience with Python."
    result = triage(job(title="Junior Data Analyst", description=long_ask), CONFIG)
    assert result.verdict == "go_caveats"  # the years asked show as a caveat
    assert result.reasons[0] == ALWAYS_GO_REASON
    assert result.reasons[1].startswith("Pede 6+ anos")
    assert triage(job(title="Junior Data Analyst"), CONFIG).verdict == "go"
    assert triage(job(title="Data Analyst", description=long_ask), CONFIG).verdict == "no_go"
    assert triage(job(title="Junior Data Analyst Intern"), CONFIG).verdict == "no_go"


def test_old_listing_of_a_checked_company_is_still_collected():
    config = CONFIG.model_copy(deep=True)
    old = datetime.now(UTC) - timedelta(days=config.collection.max_age_days + 5)
    candidate = JobCandidate(
        external_id="1",
        title="Data Analyst",
        company="Example Co",
        url="https://jobs.example.com/1",
        published_at=old,
        description="We need a data analyst for reports.",
    )
    assert rejection(candidate, config, datetime.now(UTC)) is None
    config.collection.company_sites = []
    assert rejection(candidate, config, datetime.now(UTC)) == "antiga"


@pytest.mark.parametrize(
    ("location", "title", "blocked"),
    [
        ("United States, Canada", "Payroll Analyst", True),
        ("", "Payroll Specialist Lead - United States", True),
        ("Canada, Brazil", "Payroll Analyst", False),
        ("Remote", "Payroll Analyst", False),
        ("", "Trusted States Analyst", False),
        ("Spain", "Payroll Expert", True),  # foreign countries only
        ("Germany, Poland", "Payroll Associate", True),
        ("São Paulo", "Analista", False),  # an unknown place is not judged
        ("Latin America", "Junior Engineer (Mexico)", True),  # the title is narrower
        ("Latin America", "Junior Engineer (Brazil)", False),
    ],
)
def test_blocked_country_in_location_or_title(location, title, blocked):
    config = CONFIG.model_copy(deep=True)
    config.hiring.blocked_countries = ["United States", "Canada"]
    config.hiring.accepted_regions = ["Brazil"]
    result = triage(job(location=location, title=title), config)
    assert ("Só contrata em" in " ".join(result.reasons)) is blocked


def test_always_go_job_still_fails_the_hard_rules():
    onsite = job(title="Junior Data Analyst", work_mode=WorkMode.ONSITE)
    assert triage(onsite, CONFIG).verdict == "no_go"


@pytest.mark.parametrize(
    ("location", "work_mode", "first_reason"),
    [
        ("Ancaster", WorkMode.UNKNOWN, "Local não reconhecido como Brasil (Ancaster)"),
        ("Florianópolis, Santa Catarina", WorkMode.UNKNOWN, "Modalidade não informada"),
        ("Brasília, DF", WorkMode.UNKNOWN, "Modalidade não informada"),
        ("Brasil (remoto)", WorkMode.REMOTE, "Sem descrição"),
        ("Porto Alegre", WorkMode.REMOTE, "Sem descrição"),
    ],
)
def test_alert_jobs_say_what_place_to_confirm(location, work_mode, first_reason):
    alert = job(title="Data Analyst", location=location, work_mode=work_mode, description=None)
    result = triage(alert, CONFIG)
    assert result.verdict == "go_caveats"
    assert result.reasons[0].startswith(first_reason)
