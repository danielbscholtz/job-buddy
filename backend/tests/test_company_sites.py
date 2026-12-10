from datetime import timedelta

import httpx

from app.models import Job
from app.services import sync as sync_service
from app.services.company_sites import SiteState, board_of, read_site, state_of
from app.triage_config import CompanySite
from tests.test_sync import CONFIG, NOW


def site(**fields) -> CompanySite:
    return CompanySite(**({"company": "Example Co", "url": "https://example.com/careers"} | fields))


def test_board_comes_from_the_url_or_the_board_field():
    assert board_of(site(url="https://jobs.ashbyhq.com/zapier")) == ("ashby", "zapier")
    assert board_of(site(url="https://job-boards.greenhouse.io/sezzle")) == ("greenhouse", "sezzle")
    assert board_of(site(board="lever:superside")) == ("lever", "superside")
    assert board_of(site()) is None


def test_reads_titles_from_the_job_board_api():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "boards-api.greenhouse.io"
        return httpx.Response(200, json={"jobs": [{"title": "Junior Software Engineer"}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    text = read_site(site(url="https://job-boards.greenhouse.io/example"), client)
    assert state_of("Junior Software Engineer (Brazil)", text) == SiteState.OPEN
    assert state_of("Senior Accountant", text) == SiteState.CLOSED


def test_a_site_that_cannot_be_read_keeps_the_job():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(403)))
    assert read_site(site(), client) is None
    assert state_of("Anything", None) == SiteState.UNKNOWN


def test_a_short_page_is_not_a_job_list():
    client = httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text="Checking your browser"))
    )
    assert read_site(site(), client) is None


def test_page_text_matches_without_accents_or_case():
    assert state_of("Analista Financeiro Júnior", "vagas analista financeiro junior sp") == "open"


def test_listed_companies_skip_the_age_limit_and_use_their_site(db_session):
    config = CONFIG.model_copy(deep=True)
    config.collection.company_sites = [site(company="Open Co"), site(company="Closed Co")]
    old = NOW - timedelta(days=config.collection.max_age_days + 10)
    with db_session() as db:
        for company in ("Open Co", "Closed Co", "Other Co"):
            db.add(
                Job(
                    source="himalayas",
                    external_id=company,
                    title="Data Analyst",
                    company=company,
                    url=f"https://jobs.example.com/{company.replace(' ', '-')}",
                    published_at=old,
                    verdict="go",
                )
            )
        db.commit()

        def reader(s: CompanySite) -> str:
            return "data analyst" if s.company == "Open Co" else "nothing here"

        assert sync_service.age_out(db, config, NOW, read_site=reader) == 2
        verdicts = {j.company: (j.verdict, j.verdict_reasons) for j in db.query(Job)}
        assert verdicts["Open Co"] == ("go", [])
        assert verdicts["Closed Co"] == ("no_go", ["Não está mais no site da empresa"])
        assert verdicts["Other Co"][1][0].startswith("Publicada há mais de")
