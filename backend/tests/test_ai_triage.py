from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app.domain import Verdict
from app.main import app
from app.models import Job
from app.routers import sync as sync_router
from app.services import ai_triage
from app.services.ai_triage import (
    AnalysisError,
    ClaudeAnalyzer,
    JobAnalysis,
    Requirement,
    StopRun,
    analyze_pending,
    coverage,
    verdict_for,
)
from app.triage_config import load_config

CONFIG = load_config(Path(__file__).parents[1] / "config" / "triage.example.yaml")


def req(text, status="met", kind="skill", required=True):
    return Requirement(text=text, kind=kind, required=required, status=status, evidence="")


def analysis(*requirements, competitive=True):
    return JobAnalysis(requirements=list(requirements), competitive=competitive, summary="ok")


def test_coverage_ignores_tools_education_and_nice_to_have():
    result = analysis(
        req("SQL"),
        req("Python", status="partial"),
        req("Looker", status="missing", kind="tool"),
        req("CS degree", status="missing", kind="education"),
        req("Spanish", status="missing", kind="language", required=False),
    )
    assert coverage(result) == 75
    assert verdict_for(result) == Verdict.GO_CAVEATS


@pytest.mark.parametrize(
    ("requirements", "competitive", "verdict"),
    [
        ([req("a")] * 10, True, Verdict.GO),
        ([req("a")] * 9 + [req("b", status="missing")], True, Verdict.GO),
        ([req("a")] * 3 + [req("b", status="missing")], True, Verdict.GO_CAVEATS),
        ([req("a"), req("b", status="missing")], True, Verdict.NO_GO),
        ([req("a")] * 10, False, Verdict.NO_GO),
        ([req("CPA", kind="certification", status="missing")], True, Verdict.NO_GO),
    ],
)
def test_verdict_from_coverage(requirements, competitive, verdict):
    assert verdict_for(analysis(*requirements, competitive=competitive)) == verdict


class FakeMessages:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.calls = response, error, []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def claude(response=None, error=None):
    messages = FakeMessages(response, error)
    return ClaudeAnalyzer(SimpleNamespace(messages=messages), "claude-haiku-5-5"), messages


def api_error(cls, status):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("erro", response=httpx.Response(status, request=request), body=None)


def test_claude_analyzer_sends_profile_and_reads_parsed_output():
    parsed = analysis(req("SQL"))
    analyzer, messages = claude(SimpleNamespace(stop_reason="end_turn", parsed_output=parsed))
    assert analyzer.analyze("Perfil X", "Title: Analyst") is parsed
    call = messages.calls[0]
    assert call["model"] == "claude-haiku-5-5"
    assert call["output_format"] is JobAnalysis
    assert "Perfil X" in call["system"][0]["text"]
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert call["messages"] == [{"role": "user", "content": "Title: Analyst"}]


def test_claude_analyzer_errors():
    refused, _ = claude(SimpleNamespace(stop_reason="refusal", parsed_output=None))
    with pytest.raises(AnalysisError, match="recusou"):
        refused.analyze("p", "l")
    cut, _ = claude(SimpleNamespace(stop_reason="max_tokens", parsed_output=None))
    with pytest.raises(AnalysisError, match="incompleta"):
        cut.analyze("p", "l")
    no_key, _ = claude(error=api_error(anthropic.AuthenticationError, 401))
    with pytest.raises(StopRun, match="ant auth login"):
        no_key.analyze("p", "l")
    busy, _ = claude(error=api_error(anthropic.InternalServerError, 529))
    with pytest.raises(AnalysisError, match="529"):
        busy.analyze("p", "l")


class FakeAnalyzer:
    model = "fake-model"

    def __init__(self, results):
        self.results = results  # title -> JobAnalysis or exception
        self.seen = []

    def analyze(self, profile, listing):
        title = listing.splitlines()[0].removeprefix("Title: ")
        self.seen.append(title)
        result = self.results[title]
        if isinstance(result, Exception):
            raise result
        return result


def add_job(db, title, verdict="go", description="Some text", **fields):
    job = Job(
        source="himalayas",
        external_id=title,
        title=title,
        company="Acme",
        url=f"https://jobs.example.com/{title.replace(' ', '-')}",
        description=description,
        verdict=verdict,
        verdict_reasons=["Paga em CAD"] if verdict == "go_caveats" else [],
        published_at=datetime(2026, 12, 1, tzinfo=UTC),
        **fields,
    )
    db.add(job)
    db.commit()
    return job.id


def test_analyze_pending_only_touches_jobs_that_passed_the_rules(db_session):
    with db_session() as db:
        good = add_job(db, "Good", verdict="go_caveats")
        weak = add_job(db, "Weak")
        broken = add_job(db, "Broken")
        add_job(db, "Ruled out", verdict="no_go")
        add_job(db, "No description", description=None)
        add_job(db, "Applied", status="applied")

    analyzer = FakeAnalyzer(
        {
            "Good": analysis(req("SQL")),
            "Weak": analysis(req("SQL"), req("Sales quota", status="missing")),
            "Broken": AnalysisError("Resposta incompleta do Claude"),
        }
    )
    run = analyze_pending(db_session, analyzer, "perfil", limit=10, workers=2)
    assert sorted(analyzer.seen) == ["Broken", "Good", "Weak"]
    assert (run.analyzed, run.failed) == (2, 1)

    with db_session() as db:
        g, w, b = db.get(Job, good), db.get(Job, weak), db.get(Job, broken)
        # Claude found everything, but the rules' caveat (paid in CAD) still stands.
        assert (g.verdict, g.ai_coverage, g.ai_model) == ("go_caveats", 100, "fake-model")
        assert g.verdict_reasons == ["Paga em CAD"]
        assert w.verdict == "no_go" and w.verdict_reasons == ["Falta: Sales quota"]
        assert b.ai_checked_at is None and b.ai_error == "Resposta incompleta do Claude"
        assert ai_triage.count_pending(db) == 1  # the failed one is tried again next run


def test_stop_run_ends_the_run(db_session):
    with db_session() as db:
        for title in ["A", "B", "C"]:
            add_job(db, title)
    analyzer = FakeAnalyzer({t: StopRun("Sem credencial") for t in ["A", "B", "C"]})
    run = analyze_pending(db_session, analyzer, "perfil", limit=10, workers=1)
    assert run.last_error == "Sem credencial"
    assert len(analyzer.seen) == 1


def test_rule_rerun_keeps_the_analysis(client, db_session):
    with db_session() as db:
        job_id = add_job(db, "Data Analyst", description="Remote role with SQL and reports.")
    analyze_pending(
        db_session,
        FakeAnalyzer({"Data Analyst": analysis(req("SQL"), req("dbt", status="missing"))}),
        "perfil",
        limit=10,
    )
    app.dependency_overrides[sync_router.get_triage_config] = lambda: CONFIG
    client.post("/api/triage/rerun")
    detail = client.get(f"/api/jobs/{job_id}").json()
    assert detail["verdict"] == "no_go"
    assert detail["ai_coverage"] == 50
    assert detail["verdict_reasons"][0] == "Falta: dbt"
    assert detail["ai_requirements"][1]["status"] == "missing"


def test_ai_routes(client, db_session, monkeypatch):
    app.dependency_overrides[sync_router.get_triage_config] = lambda: CONFIG
    monkeypatch.setattr(sync_router.settings, "ai_triage_enabled", False)
    off = client.post("/api/triage/ai")
    assert off.status_code == 422
    assert "desligada" in off.json()["detail"][0]["message"]

    with db_session() as db:
        add_job(db, "Data Analyst")
    started = []
    monkeypatch.setattr(sync_router.settings, "ai_triage_enabled", True)
    monkeypatch.setattr(
        ai_triage, "start_in_background", lambda *args: started.append(args) or True
    )
    response = client.post("/api/triage/ai")
    assert response.status_code == 202
    assert response.json()["pending"] == 1 and response.json()["model"] == "claude-haiku-5-5"
    assert started

    monkeypatch.setattr(ai_triage, "start_in_background", lambda *args: False)
    assert client.post("/api/triage/ai").status_code == 409
    assert client.get("/api/triage/ai").json()["enabled"] is True


def test_a_caveat_from_the_rules_survives_a_go_from_claude():
    assert ai_triage.combined_verdict(Verdict.GO_CAVEATS, Verdict.GO) == Verdict.GO_CAVEATS
    assert ai_triage.combined_verdict(Verdict.GO, Verdict.GO_CAVEATS) == Verdict.GO_CAVEATS
    assert ai_triage.combined_verdict(Verdict.GO, Verdict.GO) == Verdict.GO
    assert ai_triage.combined_verdict(Verdict.GO_CAVEATS, Verdict.NO_GO) == Verdict.NO_GO


def test_claude_turns_an_always_go_job_into_a_caveat_not_a_no_go(db_session):
    from app.services.triage import ALWAYS_GO_REASON

    with db_session() as db:
        junior = add_job(db, "Junior", verdict="go")
        db.get(Job, junior).verdict_reasons = [ALWAYS_GO_REASON]
        db.commit()
    analyzer = FakeAnalyzer({"Junior": analysis(req("Java", status="missing"))})
    analyze_pending(db_session, analyzer, "perfil", limit=10, workers=1)
    with db_session() as db:
        job = db.get(Job, junior)
        assert job.ai_verdict == "no_go"
        assert job.verdict == "go_caveats"
        assert job.verdict_reasons[0].startswith("Claude: NO-GO")
        assert ALWAYS_GO_REASON in job.verdict_reasons


def test_automatic_runs_skip_failed_jobs_and_the_button_retries_them(db_session):
    with db_session() as db:
        failed = add_job(db, "Refused", verdict="go")
        db.get(Job, failed).ai_error = "O Claude recusou analisar esta vaga"
        fresh = add_job(db, "Fresh", verdict="go")
        db.commit()
    analyzer = FakeAnalyzer({"Refused": analysis(), "Fresh": analysis()})
    run = analyze_pending(db_session, analyzer, "perfil", limit=10, workers=1, retry_failed=False)
    assert run.analyzed == 1
    with db_session() as db:
        assert db.get(Job, fresh).ai_checked_at is not None
        assert db.get(Job, failed).ai_checked_at is None
    run = analyze_pending(db_session, analyzer, "perfil", limit=10, workers=1, retry_failed=True)
    assert run.analyzed == 1
    with db_session() as db:
        assert db.get(Job, failed).ai_error is None
