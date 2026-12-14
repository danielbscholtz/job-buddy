import importlib.util
import sys
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import make_engine
from app.models import EmailEvent, Job

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "seed.py"


def load_seed():
    spec = importlib.util.spec_from_file_location("seed", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_seed_builds_a_demo_database(tmp_path, monkeypatch):
    path = tmp_path / "demo.db"
    monkeypatch.setattr(sys, "argv", ["seed.py", "--db", str(path)])
    load_seed().main()
    load_seed().main()  # runs again over the same file

    engine = make_engine(f"sqlite:///{path}")
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Job)) == 18
        assert db.scalar(select(func.count()).select_from(EmailEvent)) == 2
        assert all(job.url.startswith("https://example.com/") for job in db.scalars(select(Job)))
    engine.dispose()


def test_seed_never_overwrites_the_real_database(tmp_path, monkeypatch):
    real = tmp_path / "job_buddy.db"
    real.write_text("real data")
    monkeypatch.setattr(sys, "argv", ["seed.py", "--db", str(real)])
    with pytest.raises(SystemExit):
        load_seed().main()
    assert real.read_text() == "real data"
