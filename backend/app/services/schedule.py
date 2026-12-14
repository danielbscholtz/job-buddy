"""The automatic collection: every active source every few hours, the same flow
as the Buscar agora button. It runs only while the backend is open; on start it
collects what was missed since the last run."""

import logging
from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal
from app.errors import ConflictError
from app.models import SyncRun
from app.services import ai_triage, updates
from app.services import sync as sync_service
from app.sources.registry import active_sources
from app.triage_config import config_path, load_config

log = logging.getLogger(__name__)


def collect(session_factory=SessionLocal) -> None:
    config = load_config(config_path(settings.triage_config))
    with session_factory() as db:
        try:
            sync_service.run_sync(db, active_sources(), config)
            updates.check(db)
        except ConflictError:
            return  # a collection started by the button is already running
    if settings.ai_triage_enabled:
        key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
        ai_triage.start_in_background(
            session_factory,
            lambda: ai_triage.make_analyzer(key, settings.ai_model, settings.ai_effort),
            config.profile,
            settings.ai_max_jobs_per_run,
            settings.ai_workers,
        )


def first_run_at(last_run: datetime | None, interval: timedelta, now: datetime) -> datetime:
    """Right away when the last run is older than the interval, else when it falls due."""
    if last_run is None:
        return now
    if last_run.tzinfo is None:
        last_run = last_run.replace(tzinfo=UTC)
    return max(now, last_run + interval)


def start() -> BackgroundScheduler | None:
    """Starts the routine; SYNC_INTERVAL_HOURS=0 in .env turns it off."""
    if settings.sync_interval_hours <= 0:
        return None
    interval = timedelta(hours=settings.sync_interval_hours)
    with SessionLocal() as db:
        last_run = db.scalar(select(func.max(SyncRun.started_at)))
    scheduler = BackgroundScheduler(timezone=UTC)
    scheduler.add_job(
        collect,
        "interval",
        seconds=interval.total_seconds(),
        next_run_time=first_run_at(last_run, interval, datetime.now(UTC)),
        id="collect",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    log.info("Coleta automática a cada %s h", settings.sync_interval_hours)
    return scheduler
