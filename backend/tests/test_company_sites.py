from datetime import timedelta

import httpx

from app.models import Job
from app.services import sync as sync_service
from app.services.company_sites import SiteState, read_site, state_of
from app.sources.company_boards import CompanyBoardsSource, board_of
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
        job = {"id": 1, "title": "Junior Software Engineer", "absolute_url": "https://x.io/1"}
        return httpx.Response(200, json={"jobs": [job]})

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


SITES = [
    site(company="Ashby Co", url="https://jobs.ashbyhq.com/ashbyco"),
    site(company="Lever Co", url="https://careers.lever.example/jobs", board="lever:leverco"),
    site(company="Deel", url="https://deel.example/careers", board="deel"),
    site(company="Remote", url="https://remote.example/openings", board="remote"),
    site(company="Blocked Co", url="https://blocked.example/careers"),
]

DEEL_PAGE = (
    '<script>self.__next_f.push([1,"{\\"id\\":0,\\"attributes\\":{\\"ashby_id\\":'
    '\\"11111111-1111-1111-1111-111111111111\\",\\"title\\":\\"Payroll Specialist\\",'
    '\\"location_name\\":\\"Brazil\\",\\"is_listed\\":true,'
    '\\"ashby_published_date\\":\\"2026-12-01T10:00:00.000Z\\",'
    '\\"external_link\\":\\"https://jobs.deel.example/1/application\\",'
    '\\"all_locations\\":[\\"Brazil\\",\\"Mexico\\"],\\"slug\\":\\"/careers/position/1\\"}}"])</script>'
)
REMOTE_PAGE = (
    '<li><a href="https://apply.remote.com/jobs/22222222-2222-2222-2222-222222222222"'
    ' class="x_link">'
    '<span class="x_content"><span class="x_titleRow"><span class="x_title">Payroll Analyst</span>'
    "</span></span></a></li>"
)


def boards_handler(request: httpx.Request) -> httpx.Response:
    if request.url.host == "api.ashbyhq.com":
        job = {
            "id": "a1",
            "title": "Junior Backend Engineer",
            "location": "Remote - Brazil",
            "isRemote": True,
            "publishedAt": "2026-12-02T10:00:00Z",
            "jobUrl": "https://jobs.ashbyhq.com/ashbyco/a1",
            "descriptionPlain": "Build APIs in Python.",
        }
        office = job | {"id": "a2", "title": "Office Manager", "location": "Berlin, Germany"}
        return httpx.Response(200, json={"jobs": [job, office]})
    if request.url.host == "api.lever.co":
        job = {
            "id": "l1",
            "text": "Accounts Payable Specialist",
            "categories": {"location": "Americas"},
            "workplaceType": "remote",
            "createdAt": 1796000000000,
            "hostedUrl": "https://jobs.lever.co/leverco/l1",
            "descriptionPlain": "Process invoices.",
            "lists": [{"text": "Requirements", "content": "<li>2 years in AP</li>"}],
        }
        us_only = job | {
            "id": "l2",
            "text": "Bookkeeper",
            "categories": {"location": "United States"},
        }
        # A named country wins over "Remote".
        other = job | {
            "id": "l3",
            "text": "AP Clerk",
            "categories": {"location": "Argentina, Remote"},
        }
        # With no location, a country at the end of the title counts.
        titled = job | {"id": "l4", "text": "Payroll Lead - Hungary", "categories": {}}
        return httpx.Response(200, json=[job, us_only, other, titled])
    if request.url.host == "deel.example":
        return httpx.Response(200, text=DEEL_PAGE)
    if request.url.host == "remote.example":
        return httpx.Response(200, text=REMOTE_PAGE)
    return httpx.Response(403)


def test_saved_sites_source_reads_each_board_and_keeps_jobs_open_to_the_profile():
    config = CONFIG.model_copy(deep=True)
    config.collection.company_sites = SITES
    client = httpx.Client(transport=httpx.MockTransport(boards_handler))

    result = CompanyBoardsSource(client=client).fetch(None, config)

    by_title = {c.title: c for c in result.candidates}
    assert sorted(by_title) == [
        "Accounts Payable Specialist",
        "Junior Backend Engineer",
        "Payroll Analyst",
        "Payroll Specialist",
    ]
    assert result.items_read == 8  # Berlin, US, Argentina and Hungary are read, not kept
    assert result.error is None  # a site with no readable board is skipped quietly
    ashby = by_title["Junior Backend Engineer"]
    assert (ashby.company, ashby.work_mode, ashby.description) == (
        "Ashby Co",
        "remote",
        "Build APIs in Python.",
    )
    assert "2 years in AP" in by_title["Accounts Payable Specialist"].description
    assert by_title["Payroll Specialist"].location_restrictions == ["Brazil", "Mexico"]
    assert by_title["Payroll Analyst"].url.startswith("https://apply.remote.com/jobs/")


def test_a_failing_site_is_reported_and_the_others_still_count():
    config = CONFIG.model_copy(deep=True)
    config.collection.company_sites = [
        site(company="Broken", url="https://broken.example", board="deel"),
        SITES[0],
    ]
    client = httpx.Client(transport=httpx.MockTransport(boards_handler))
    result = CompanyBoardsSource(client=client).fetch(None, config)
    assert [c.title for c in result.candidates] == ["Junior Backend Engineer"]
    assert result.error.startswith("Broken:")


def test_same_job_from_another_source_is_not_saved_twice(db_session):
    config = CONFIG.model_copy(deep=True)
    config.collection.company_sites = [SITES[0]]
    client = httpx.Client(transport=httpx.MockTransport(boards_handler))
    with db_session() as db:
        db.add(
            Job(
                source="himalayas",
                external_id="ashby-co/junior",
                title="Junior Backend Engineer",
                company="Ashby Co",
                url="https://himalayas.example/ashby-co/junior",
                published_at=NOW,
            )
        )
        db.commit()
        sync_service.run_sync(db, {"empresas": CompanyBoardsSource(client=client)}, config, now=NOW)
        assert db.query(Job).filter(Job.title == "Junior Backend Engineer").count() == 1


def test_board_filter_shows_saved_companies_from_any_source(client, db_session):
    from app.main import app
    from app.routers.sync import get_triage_config

    config = CONFIG.model_copy(deep=True)
    config.collection.company_sites = [site(company="Sezzle")]
    app.dependency_overrides[get_triage_config] = lambda: config
    with db_session() as db:
        for n, (source, company) in enumerate(
            [("empresas", "Zapier"), ("himalayas", "Sezzle"), ("himalayas", "Other Co")]
        ):
            db.add(
                Job(
                    source=source,
                    external_id=str(n),
                    title=f"Job {n}",
                    company=company,
                    url=f"https://jobs.example.com/{n}",
                    published_at=NOW,
                    verdict="go",
                )
            )
        db.commit()
    found = client.get("/api/board?source=empresas").json()["columns"][0]["cards"]
    assert sorted(c["company"] for c in found) == ["Sezzle", "Zapier"]
