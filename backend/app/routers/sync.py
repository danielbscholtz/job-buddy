from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal, get_db
from app.errors import ApiError, ConflictError
from app.schemas import UtcDatetime
from app.services import ai_triage
from app.services import sync as sync_service
from app.services import updates as updates_service
from app.sources.base import Source
from app.sources.registry import active_sources
from app.triage_config import TriageConfig, config_path, load_config

router = APIRouter(prefix="/api", tags=["sync"])

Db = Annotated[Session, Depends(get_db)]


def get_sources() -> dict[str, Source]:
    return active_sources()


def get_reply_checker():
    # Replies from companies: one more run in sync_runs, after the job sources.
    return updates_service.check


def get_triage_config() -> TriageConfig:
    # Read on every request, so edits to the file count without a restart.
    return load_config(config_path(settings.triage_config))


Sources = Annotated[dict[str, Source], Depends(get_sources)]
Config = Annotated[TriageConfig, Depends(get_triage_config)]


class SyncRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    started_at: UtcDatetime
    finished_at: UtcDatetime | None
    items_read: int
    jobs_created: int
    jobs_skipped: int
    error: str | None


class RerunOut(BaseModel):
    jobs_triaged: int


class AiStatusOut(BaseModel):
    enabled: bool
    model: str
    running: bool
    pending: int
    analyzed: int
    failed: int
    last_error: str | None


def get_session_factory():
    return SessionLocal


def get_analyzer_factory():
    key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
    return lambda: ai_triage.make_analyzer(key, settings.ai_model, settings.ai_effort)


SessionFactory = Annotated[object, Depends(get_session_factory)]
AnalyzerFactory = Annotated[object, Depends(get_analyzer_factory)]
ReplyChecker = Annotated[object, Depends(get_reply_checker)]


def _start_ai(
    session_factory, analyzer_factory, config: TriageConfig, retry_failed: bool = False
) -> bool:
    """After a collection only new jobs; the button also retries the failed ones."""
    return ai_triage.start_in_background(
        session_factory,
        analyzer_factory,
        config.profile,
        settings.ai_max_jobs_per_run,
        settings.ai_workers,
        retry_failed,
    )


@router.post("/sync", response_model=list[SyncRunOut])
def sync_all(
    db: Db,
    sources: Sources,
    config: Config,
    factory: SessionFactory,
    analyzer: AnalyzerFactory,
    check_replies: ReplyChecker,
):
    """Collect from every active source now, then read the replies from companies.
    Slow: one request per term and page. With the Claude analysis on, the new jobs
    that pass the rules are analyzed afterwards."""
    runs = sync_service.run_sync(db, sources, config)
    runs.append(check_replies(db))
    if settings.ai_triage_enabled:
        _start_ai(factory, analyzer, config)
    return runs


@router.post("/sync/{source}", response_model=list[SyncRunOut])
def sync_one(
    source: str,
    db: Db,
    sources: Sources,
    config: Config,
    factory: SessionFactory,
    analyzer: AnalyzerFactory,
    check_replies: ReplyChecker,
):
    if source == updates_service.SOURCE_KEY:
        return [check_replies(db)]
    runs = sync_service.run_sync(db, sources, config, only=source)
    if settings.ai_triage_enabled:
        _start_ai(factory, analyzer, config)
    return runs


@router.get("/sync/runs", response_model=list[SyncRunOut])
def list_runs(db: Db):
    """The last 50 runs, newest first."""
    return sync_service.list_runs(db)


@router.post("/triage/rerun", response_model=RerunOut)
def rerun_triage(db: Db, config: Config) -> RerunOut:
    """Triage the jobs in Encontradas again, after editing config/triage.yaml."""
    return RerunOut(jobs_triaged=sync_service.rerun_triage(db, config))


@router.get("/triage/ai", response_model=AiStatusOut)
def ai_status(db: Db) -> AiStatusOut:
    """Whether the Claude analysis is on, how many jobs wait for it and the last run's counts."""
    state = ai_triage.state
    return AiStatusOut(
        enabled=settings.ai_triage_enabled,
        model=settings.ai_model,
        running=ai_triage.is_running(),
        pending=ai_triage.count_pending(db),
        analyzed=state.analyzed,
        failed=state.failed,
        last_error=state.last_error,
    )


@router.post("/triage/ai", response_model=AiStatusOut, status_code=status.HTTP_202_ACCEPTED)
def start_ai(
    db: Db, config: Config, factory: SessionFactory, analyzer: AnalyzerFactory
) -> AiStatusOut:
    """Analyze the pending jobs with Claude, in the background. Paid: see AI_* in .env."""
    if not settings.ai_triage_enabled:
        raise ApiError("A análise com Claude está desligada (AI_TRIAGE_ENABLED no backend/.env)")
    if not config.profile.strip():
        raise ApiError("Escreva o perfil em config/triage.yaml antes de usar a análise")
    if not _start_ai(factory, analyzer, config, retry_failed=True):
        raise ConflictError("Já existe uma análise em andamento")
    return ai_status(db)
