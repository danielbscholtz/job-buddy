from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.schemas import UtcDatetime
from app.services import sync as sync_service
from app.sources.base import Source
from app.sources.registry import active_sources
from app.triage_config import TriageConfig, config_path, load_config

router = APIRouter(prefix="/api", tags=["sync"])

Db = Annotated[Session, Depends(get_db)]


def get_sources() -> dict[str, Source]:
    return active_sources()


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


@router.post("/sync", response_model=list[SyncRunOut])
def sync_all(db: Db, sources: Sources, config: Config):
    """Collect from every active source now. Slow: one request per term and page."""
    return sync_service.run_sync(db, sources, config)


@router.post("/sync/{source}", response_model=list[SyncRunOut])
def sync_one(source: str, db: Db, sources: Sources, config: Config):
    return sync_service.run_sync(db, sources, config, only=source)


@router.get("/sync/runs", response_model=list[SyncRunOut])
def list_runs(db: Db):
    """The last 50 runs, newest first."""
    return sync_service.list_runs(db)


@router.post("/triage/rerun", response_model=RerunOut)
def rerun_triage(db: Db, config: Config) -> RerunOut:
    """Triage the jobs in Encontradas again, after editing config/triage.yaml."""
    return RerunOut(jobs_triaged=sync_service.rerun_triage(db, config))
