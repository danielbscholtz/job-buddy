from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.db import make_engine

BACKEND = Path(__file__).resolve().parents[1]


def _config(url: str) -> Config:
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", url)
    return config


def test_migrations_match_models_and_roll_back(tmp_path):
    url = f"sqlite:///{tmp_path / 'migrate.db'}"
    config = _config(url)

    command.upgrade(config, "head")
    command.check(config)  # fails if models.py has changes with no migration

    tables = set(inspect(make_engine(url)).get_table_names())
    assert {
        "jobs",
        "job_notes",
        "sync_runs",
        "email_events",
        "favorites",
        "discarded_jobs",
    } <= tables

    command.downgrade(config, "base")
    assert set(inspect(make_engine(url)).get_table_names()) == {"alembic_version"}
