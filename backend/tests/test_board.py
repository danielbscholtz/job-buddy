from datetime import timedelta

from app.domain import EmailCategory, JobStatus, UpdateState
from app.models import EmailEvent, Job, utcnow


def _column(board: dict, key: str) -> dict:
    return next(c for c in board["columns"] if c["key"] == key)


def _set(db_session, job_id: int, **fields) -> None:
    with db_session() as db:
        job = db.get(Job, job_id)
        for name, value in fields.items():
            setattr(job, name, value)
        db.commit()


def test_board_has_five_columns_in_order(client):
    board = client.get("/api/board").json()

    assert [(c["key"], c["title"], c["drop_status"]) for c in board["columns"]] == [
        ("found", "Vagas encontradas", "new"),
        ("applied", "Aplicações", "applied"),
        ("active", "Aplicações ativas", "in_progress"),
        ("interview", "Entrevista", "interviewing"),
        ("rejected", "Rejeitadas", "rejected"),
    ]


def test_found_orders_by_verdict_then_fit_and_hides_no_go(client, make_job, db_session):
    review = make_job(title="Review")
    caveats = make_job(title="Caveats")
    go_low = make_job(title="Go low")
    go_high = make_job(title="Go high")
    no_go = make_job(title="No go")
    _set(db_session, caveats["id"], verdict="go_caveats", verdict_reasons=["Pede diploma em TI"])
    _set(db_session, go_low["id"], verdict="go", fit_score=3)
    _set(db_session, go_high["id"], verdict="go", fit_score=9)
    _set(db_session, no_go["id"], verdict="no_go")

    found = _column(client.get("/api/board").json(), "found")

    assert [c["id"] for c in found["cards"]] == [
        go_high["id"],
        go_low["id"],
        caveats["id"],
        review["id"],
    ]
    assert found["total"] == 4
    assert found["cards"][2]["caveat"] == "Pede diploma em TI"
    assert found["cards"][0]["match"] is None

    every = _column(client.get("/api/board?verdict=all").json(), "found")
    assert every["cards"][-1]["id"] == no_go["id"]

    only = {
        v: [
            c["id"] for c in _column(client.get(f"/api/board?verdict={v}").json(), "found")["cards"]
        ]
        for v in ("go", "go_caveats", "no_go")
    }
    assert only == {
        "go": [go_high["id"], go_low["id"]],
        "go_caveats": [caveats["id"]],
        "no_go": [no_go["id"]],
    }
    assert client.get("/api/board?verdict=maybe").status_code == 422


def test_found_puts_the_highest_match_first_within_a_verdict(client, make_job, db_session):
    unchecked = make_job(title="Not analyzed")
    low = make_job(title="Low match")
    high = make_job(title="High match")
    caveats = make_job(title="Caveats")
    _set(db_session, unchecked["id"], verdict="go", fit_score=9)
    _set(db_session, low["id"], verdict="go", ai_coverage=90)
    _set(db_session, high["id"], verdict="go", ai_coverage=100)
    _set(db_session, caveats["id"], verdict="go_caveats", ai_coverage=88)

    found = _column(client.get("/api/board").json(), "found")

    assert [c["id"] for c in found["cards"]] == [
        high["id"],
        low["id"],
        unchecked["id"],
        caveats["id"],
    ]
    assert [c["match"] for c in found["cards"]] == [100, 90, None, 88]


def test_manual_override_wins_over_triage(client, make_job, db_session):
    job = make_job()
    _set(db_session, job["id"], verdict="no_go")
    client.patch(f"/api/jobs/{job['id']}", json={"verdict_override": "go"})

    found = _column(client.get("/api/board").json(), "found")

    assert found["cards"][0]["verdict"] == "go"


def test_columns_group_statuses_and_put_latest_move_on_top(client, make_job):
    first = make_job()
    second = make_job()
    offer = make_job()
    client.patch(f"/api/jobs/{first['id']}", json={"status": "applied"})
    client.patch(f"/api/jobs/{second['id']}", json={"status": "applied"})
    client.patch(f"/api/jobs/{offer['id']}", json={"status": "offer"})

    board = client.get("/api/board").json()

    assert [c["id"] for c in _column(board, "applied")["cards"]] == [second["id"], first["id"]]
    assert _column(board, "applied")["cards"][0]["days_since_applied"] == 0
    assert _column(board, "interview")["cards"][0]["days_since_applied"] is None
    assert _column(board, "interview")["cards"][0]["status"] == "offer"
    assert _column(board, "found")["total"] == 0


def test_rejected_shows_last_30_days_unless_asked(client, make_job, db_session):
    recent = make_job()
    old = make_job()
    for job in (recent, old):
        client.patch(f"/api/jobs/{job['id']}", json={"status": "rejected"})
    _set(db_session, old["id"], status_changed_at=utcnow() - timedelta(days=31))

    rejected = _column(client.get("/api/board").json(), "rejected")
    everything = _column(client.get("/api/board?show_old_rejected=true").json(), "rejected")

    assert [c["id"] for c in rejected["cards"]] == [recent["id"]]
    assert everything["total"] == 2


def test_discarded_jobs_leave_the_board(client, make_job, db_session):
    job = make_job()
    _set(db_session, job["id"], status=JobStatus.DISCARDED)

    board = client.get("/api/board").json()

    assert sum(c["total"] for c in board["columns"]) == 0


def test_board_filters_by_source_and_search(client, make_job, db_session):
    wise = make_job(company="Wise")
    gupy = make_job(company="Nubank")
    _set(db_session, gupy["id"], source="gupy")

    by_source = _column(client.get("/api/board?source=gupy").json(), "found")
    by_text = _column(client.get("/api/board?q=wis").json(), "found")

    assert [c["id"] for c in by_source["cards"]] == [gupy["id"]]
    assert [c["id"] for c in by_text["cards"]] == [wise["id"]]


def test_one_column_loads_more_pages(client, make_job):
    for _ in range(51):
        make_job()

    first = client.get("/api/board").json()
    more = client.get("/api/board?column=found&page=2").json()

    assert len(_column(first, "found")["cards"]) == 50
    assert [c["key"] for c in more["columns"]] == ["found"]
    assert len(more["columns"][0]["cards"]) == 1
    assert client.get("/api/board?column=lixo").status_code == 422


def test_cards_flag_favorites_and_pending_replies(client, make_job, db_session):
    job = make_job()
    assert client.put(f"/api/jobs/{job['id']}/favorite").status_code == 204
    assert client.put(f"/api/jobs/{job['id']}/favorite").status_code == 204
    with db_session() as db:
        db.add(
            EmailEvent(
                gmail_message_id="m1",
                received_at=utcnow(),
                sender="talent@acme.com",
                subject="Next steps",
                snippet="We'd like to schedule",
                category=EmailCategory.INTERVIEW,
                job_id=job["id"],
                state=UpdateState.PENDING,
            )
        )
        db.commit()

    card = _column(client.get("/api/board").json(), "found")["cards"][0]
    assert card["is_favorite"] is True
    assert card["has_pending_update"] is True
    assert client.get(f"/api/jobs/{job['id']}").json()["is_favorite"] is True

    assert client.delete(f"/api/jobs/{job['id']}/favorite").status_code == 204
    assert client.get(f"/api/jobs/{job['id']}").json()["is_favorite"] is False


def test_favorite_needs_an_existing_job(client):
    assert client.put("/api/jobs/9999/favorite").status_code == 404


def test_sources_list(client):
    sources = client.get("/api/sources").json()

    assert sources[0] == {"key": "manual", "label": "Cadastro manual", "active": True}
    assert {s["key"] for s in sources} >= {"himalayas", "gupy", "linkedin"}
