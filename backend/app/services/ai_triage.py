"""Optional second pass: Claude reads each job that passed the rules and checks its
requirements one by one against the profile in config/triage.yaml.

The model only extracts and matches requirements. The verdict comes from code
(coverage of the required items), so it is predictable and every NO-GO names
the requirement that caused it. Tools and education never lower the coverage:
the person learns tools quickly and a related degree counts.
"""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Literal, Protocol

import anthropic
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain import JobStatus, Verdict
from app.models import Job, utcnow
from app.services.triage import ALWAYS_GO_REASON

# Coverage of required items needed for each verdict, in percent.
GO_COVERAGE = 90
CAVEATS_COVERAGE = 75
# Kinds of requirement that never count against the person.
NEVER_BLOCKING = {"tool", "education", "trait"}
MAX_DESCRIPTION_CHARS = 30_000

SYSTEM_PROMPT = """You screen job listings for one person, described in the profile below.
For the listing you receive, list its requirements and check each one against the profile.

For each requirement:
- text: the requirement in a few words, in the listing's language.
- kind: experience (years or kind of past work), skill (an ability or domain knowledge),
  tool (a named software, language or platform), education (a degree or field of study),
  certification (a named professional certification or license), language (spoken
  language), trait (a soft skill, personal quality or work arrangement: communication,
  proactivity, autonomy, organization, remote work, schedule, equipment, contract
  type), other.
- required: false when the listing marks it as nice to have, preferred, a plus, a bonus,
  or similar; true otherwise.
- status: met, partial or missing, judged only from facts in the profile.
- evidence: the part of the profile that supports the status, or an empty string.

Then:
- competitive: true when this person has a real chance against other applicants: they
  meet the core of the job and nothing central to the job is missing. Seniority fits
  when the job asks for no more experience than the profile has in that track; asking
  for less is fine, and being over-qualified is never a reason to say false. Missing
  tools, software or education never make it false. Follow the profile's own rules
  for judging fit.
- summary: one or two sentences in Brazilian Portuguese explaining the decision. Refer to
  the person as "o perfil" or "a pessoa", never by a gendered word.

Coursework, internships and portfolio projects in the profile are evidence: they meet
skills they show and the experience a junior role asks for. A trait is met unless the
profile contradicts it. Do not invent experience. Do not count a missing tool or a
degree in another related field as a reason to rule the job out.

<profile>
{profile}
</profile>"""


class Requirement(BaseModel):
    text: str
    kind: Literal[
        "experience", "skill", "tool", "education", "certification", "language", "trait", "other"
    ]
    required: bool
    status: Literal["met", "partial", "missing"]
    evidence: str


class JobAnalysis(BaseModel):
    requirements: list[Requirement] = Field(default_factory=list)
    competitive: bool
    summary: str


class AnalysisError(Exception):
    """This job could not be analyzed; the others go on."""


class StopRun(Exception):
    """No job can be analyzed (credentials, model, billing): the run stops."""


class Analyzer(Protocol):
    model: str

    def analyze(self, profile: str, listing: str) -> JobAnalysis: ...


class ClaudeAnalyzer:
    def __init__(self, client: anthropic.Anthropic, model: str, effort: str = "low"):
        self._client = client
        self.model = model
        self._effort = effort

    def analyze(self, profile: str, listing: str) -> JobAnalysis:
        try:
            response = self._client.messages.parse(
                model=self.model,
                max_tokens=8000,
                # The profile is the same on every call: cached after the first one.
                system=[
                    {
                        "type": "text",
                        "text": SYSTEM_PROMPT.format(profile=profile),
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=[{"role": "user", "content": listing}],
                output_format=JobAnalysis,
                output_config={"effort": self._effort},
            )
        except (
            anthropic.AuthenticationError,
            anthropic.PermissionDeniedError,
            anthropic.NotFoundError,
        ) as error:
            raise StopRun(_stop_message(error)) from error
        except anthropic.CredentialsError as error:
            raise StopRun(_stop_message(error)) from error
        except anthropic.APIStatusError as error:
            if error.status_code == 402:
                raise StopRun("Sem crédito na conta da API do Claude") from error
            raise AnalysisError(f"Erro da API ({error.status_code})") from error
        except anthropic.APIConnectionError as error:
            raise AnalysisError("Sem conexão com a API do Claude") from error

        if response.stop_reason == "refusal":
            raise AnalysisError("O Claude recusou analisar esta vaga")
        if response.stop_reason == "max_tokens" or response.parsed_output is None:
            raise AnalysisError("Resposta incompleta do Claude")
        return response.parsed_output


def _stop_message(error: Exception) -> str:
    if isinstance(error, anthropic.NotFoundError):
        return "Modelo do Claude não encontrado: confira AI_MODEL no backend/.env"
    return (
        "Sem credencial válida do Claude: rode `ant auth login` ou defina "
        "ANTHROPIC_API_KEY no backend/.env"
    )


def make_analyzer(api_key: str | None, model: str, effort: str) -> ClaudeAnalyzer:
    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    return ClaudeAnalyzer(client, model, effort)


def coverage(analysis: JobAnalysis) -> int:
    """Share of the required, blocking items the profile covers (partial counts half)."""
    counted = [r for r in analysis.requirements if r.required and r.kind not in NEVER_BLOCKING]
    if not counted:
        return 100 if analysis.competitive else 0
    points = sum(1.0 if r.status == "met" else 0.5 if r.status == "partial" else 0 for r in counted)
    return round(100 * points / len(counted))


def verdict_for(analysis: JobAnalysis) -> Verdict:
    score = coverage(analysis)
    if not analysis.competitive or score < CAVEATS_COVERAGE:
        return Verdict.NO_GO
    return Verdict.GO if score >= GO_COVERAGE else Verdict.GO_CAVEATS


def ai_reasons(requirements: list[dict] | None) -> list[str]:
    """Reasons shown on the card: what is missing first, then what is partial."""
    blocking = [r for r in requirements or [] if r["required"] and r["kind"] not in NEVER_BLOCKING]
    missing = [f"Falta: {r['text']}" for r in blocking if r["status"] == "missing"]
    partial = [f"Parcial: {r['text']}" for r in blocking if r["status"] == "partial"]
    return missing + partial


def listing_text(job: Job) -> str:
    parts = [
        f"Title: {job.title}",
        f"Company: {job.company}",
        f"Location: {job.location}",
        f"Salary: {job.salary_text or 'not informed'}",
        "",
        (job.description or "")[:MAX_DESCRIPTION_CHARS],
    ]
    return "\n".join(parts)


def pending_query():
    """Collected jobs still in Encontradas that passed the rules and were never analyzed."""
    return select(Job.id).where(
        Job.status == JobStatus.NEW,
        Job.ai_checked_at.is_(None),
        Job.verdict != Verdict.NO_GO,
        Job.description.is_not(None),
    )


def count_pending(db: Session) -> int:
    return len(db.scalars(pending_query()).all())


_SEVERITY = {Verdict.GO: 0, Verdict.GO_CAVEATS: 1, Verdict.REVIEW: 1, Verdict.NO_GO: 2}


def combined_verdict(rules: Verdict, ai: Verdict) -> Verdict:
    """The stricter of the two: a caveat from the rules survives a GO from Claude."""
    return max(Verdict(rules), Verdict(ai), key=_SEVERITY.__getitem__)


def save_analysis(job: Job, analysis: JobAnalysis, model: str) -> None:
    requirements = [r.model_dump() for r in analysis.requirements]
    job.ai_verdict = verdict_for(analysis)
    job.ai_coverage = coverage(analysis)
    job.ai_summary = analysis.summary
    job.ai_requirements = requirements
    job.ai_model = model
    job.ai_checked_at = utcnow()
    job.ai_error = None
    # The rules already passed this job (its verdict is still theirs here). A job the
    # rules let in as GO no matter what stays GO; the analysis only adds the match.
    if ALWAYS_GO_REASON not in (job.verdict_reasons or []):
        job.verdict = combined_verdict(job.verdict, job.ai_verdict)
    job.verdict_reasons = ai_reasons(requirements) + [
        r for r in job.verdict_reasons or [] if not r.startswith(("Falta:", "Parcial:"))
    ]


@dataclass
class RunState:
    running: bool = False
    analyzed: int = 0
    failed: int = 0
    last_error: str | None = None
    errors: list[str] = field(default_factory=list)


state = RunState()
_run_lock = threading.Lock()
# SQLite takes one writer at a time; the Claude calls themselves run in parallel.
_write_lock = threading.Lock()


def analyze_pending(
    session_factory: Callable[[], Session],
    analyzer: Analyzer,
    profile: str,
    limit: int,
    workers: int = 4,
) -> RunState:
    """Analyzes up to `limit` pending jobs. One run at a time; returns this run's counts."""
    if not _run_lock.acquire(blocking=False):
        raise RuntimeError("Já existe uma análise em andamento")
    run = RunState(running=True)
    state.running, state.analyzed, state.failed, state.last_error = True, 0, 0, None
    stop = threading.Event()
    try:
        with session_factory() as db:
            ids = list(db.scalars(pending_query().order_by(Job.fit_score.desc()).limit(limit)))

        def work(job_id: int) -> None:
            if stop.is_set():
                return
            with session_factory() as db:
                job = db.get(Job, job_id)
                listing = listing_text(job)
                try:
                    analysis = analyzer.analyze(profile, listing)
                except StopRun as error:
                    stop.set()
                    run.last_error = state.last_error = str(error)
                    return
                except AnalysisError as error:
                    with _write_lock:
                        job.ai_error = str(error)
                        db.commit()
                        run.failed += 1
                        state.failed += 1
                    return
                with _write_lock:
                    save_analysis(job, analysis, analyzer.model)
                    db.commit()
                    run.analyzed += 1
                    state.analyzed += 1

        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            list(pool.map(work, ids))
    finally:
        run.running = state.running = False
        _run_lock.release()
    return run


def is_running() -> bool:
    return _run_lock.locked()


def start_in_background(
    session_factory: Callable[[], Session],
    analyzer_factory: Callable[[], Analyzer],
    profile: str,
    limit: int,
    workers: int,
) -> bool:
    """Starts a run on a thread; False when one is already going."""
    if is_running():
        return False

    def target() -> None:
        try:
            analyzer = analyzer_factory()
        except Exception as error:  # noqa: BLE001 - missing credentials surface here
            state.last_error = _stop_message(error)
            return
        try:
            analyze_pending(session_factory, analyzer, profile, limit, workers)
        except RuntimeError:
            pass  # another run started in between
        except Exception as error:  # noqa: BLE001 - the thread must report, not crash silently
            state.last_error = f"{type(error).__name__}: {error}"

    threading.Thread(target=target, name="ai-triage", daemon=True).start()
    return True
