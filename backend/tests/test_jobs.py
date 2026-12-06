from datetime import date

from app.domain import JobStatus
from app.models import Job


def test_create_manual_job(client):
    response = client.post(
        "/api/jobs",
        json={
            "title": "  FP&A Analyst ",
            "company": "Deel",
            "url": "https://jobs.example.com/42?utm_source=linkedin&ref=abc&gclid=x#apply",
            "work_mode": "remote",
        },
    )

    assert response.status_code == 201
    job = response.json()
    assert job["title"] == "FP&A Analyst"
    assert job["source"] == "manual"
    assert job["status"] == "new"
    assert job["verdict"] == "review"
    assert job["url"] == "https://jobs.example.com/42?ref=abc"
    assert job["notes"] == []


def test_validation_errors_use_one_format_in_portuguese(client):
    response = client.post(
        "/api/jobs", json={"title": " ", "url": "not a link", "work_mode": "space"}
    )

    assert response.status_code == 422
    errors = {e["field"]: e["message"] for e in response.json()["detail"]}
    assert errors["title"] == "Não pode ficar vazio"
    assert errors["company"] == "Campo obrigatório"
    assert errors["url"] == "Link inválido"
    assert errors["work_mode"].startswith("Valor inválido")


def test_unknown_fields_are_refused(client):
    response = client.post(
        "/api/jobs",
        json={"title": "A", "company": "B", "url": "https://x.example/1", "status": "offer"},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == [{"field": "status", "message": "Campo não permitido"}]


def test_same_link_twice_is_a_conflict(client, make_job):
    make_job(url="https://jobs.example.com/7")

    response = client.post(
        "/api/jobs",
        json={"title": "A", "company": "B", "url": "https://jobs.example.com/7?utm_medium=email"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == [
        {"field": "url", "message": "Essa vaga já está cadastrada"}
    ]


def test_source_and_external_id_are_unique(db_session):
    import pytest
    from sqlalchemy.exc import IntegrityError

    fields = {"source": "himalayas", "external_id": "123", "title": "A", "company": "B"}
    with db_session() as db:
        db.add(Job(url="https://a.example/1", **fields))
        db.commit()
        db.add(Job(url="https://a.example/2", **fields))
        with pytest.raises(IntegrityError):
            db.commit()


def test_get_job_and_404(client, make_job):
    job = make_job()

    assert client.get(f"/api/jobs/{job['id']}").json()["id"] == job["id"]

    missing = client.get("/api/jobs/9999")
    assert missing.status_code == 404
    assert missing.json() == {"detail": [{"field": None, "message": "Vaga não encontrada"}]}


def test_list_filters_search_and_hides_discarded(client, make_job, db_session):
    make_job(title="Treasury Analyst", company="Wise")
    applied = make_job(title="Payroll Specialist", company="Deel")
    discarded = make_job(title="Treasury Ops", company="Remote")
    client.patch(f"/api/jobs/{applied['id']}", json={"status": "applied"})
    with db_session() as db:
        db.get(Job, discarded["id"]).status = JobStatus.DISCARDED
        db.commit()

    everything = client.get("/api/jobs").json()
    assert everything["total"] == 2
    assert everything["page_size"] == 50

    assert client.get("/api/jobs?q=treasury").json()["total"] == 1
    assert client.get("/api/jobs?q=deel").json()["items"][0]["id"] == applied["id"]
    assert client.get("/api/jobs?status=applied").json()["total"] == 1
    assert client.get("/api/jobs?status=discarded").json()["total"] == 1
    assert client.get("/api/jobs?source=gupy").json()["total"] == 0


def test_search_treats_percent_as_text(client, make_job):
    make_job(title="Analyst")

    assert client.get("/api/jobs", params={"q": "%"}).json()["total"] == 0


def test_list_pages_of_fifty_newest_first(client, make_job):
    created = [make_job() for _ in range(51)]

    first = client.get("/api/jobs").json()
    second = client.get("/api/jobs?page=2").json()

    assert first["total"] == 51
    assert len(first["items"]) == 50
    assert first["items"][0]["id"] == created[-1]["id"]
    assert [j["id"] for j in second["items"]] == [created[0]["id"]]


def test_page_must_be_positive(client):
    response = client.get("/api/jobs?page=0")

    assert response.status_code == 422
    assert response.json()["detail"] == [{"field": "page", "message": "Deve ser no mínimo 1"}]


def test_moving_to_applied_fills_applied_at_once(client, make_job):
    job = make_job()

    applied = client.patch(f"/api/jobs/{job['id']}", json={"status": "applied"}).json()
    assert applied["status"] == "applied"
    assert applied["applied_at"] == date.today().isoformat()

    interviewing = client.patch(f"/api/jobs/{job['id']}", json={"status": "interviewing"}).json()
    assert interviewing["applied_at"] == applied["applied_at"]


def test_patch_changes_only_fields_sent(client, make_job):
    job = make_job(location="Remote, Brazil")

    updated = client.patch(
        f"/api/jobs/{job['id']}", json={"salary_text": "USD 4k", "verdict_override": "go"}
    ).json()

    assert updated["salary_text"] == "USD 4k"
    assert updated["verdict_override"] == "go"
    assert updated["location"] == "Remote, Brazil"
    assert updated["title"] == job["title"]


def test_patch_cannot_clear_required_fields(client, make_job):
    job = make_job()

    response = client.patch(f"/api/jobs/{job['id']}", json={"title": None})

    assert response.status_code == 422
    assert response.json()["detail"] == [{"field": "title", "message": "Não pode ficar vazio"}]


def test_patch_refuses_discarded_status(client, make_job):
    job = make_job()

    response = client.patch(f"/api/jobs/{job['id']}", json={"status": "discarded"})

    assert response.status_code == 422
    assert response.json()["detail"][0]["field"] == "status"
    assert client.get(f"/api/jobs/{job['id']}").json()["status"] == "new"


def test_discarded_job_must_be_restored_before_status_change(client, make_job, db_session):
    job = make_job()
    with db_session() as db:
        db.get(Job, job["id"]).status = JobStatus.DISCARDED
        db.commit()

    response = client.patch(f"/api/jobs/{job['id']}", json={"status": "applied"})

    assert response.status_code == 422
    assert "Restaure" in response.json()["detail"][0]["message"]


def test_patch_url_conflict_with_other_job(client, make_job):
    first = make_job(url="https://jobs.example.com/a")
    second = make_job(url="https://jobs.example.com/b")

    conflict = client.patch(f"/api/jobs/{second['id']}", json={"url": first["url"]})
    same = client.patch(f"/api/jobs/{first['id']}", json={"url": first["url"]})

    assert conflict.status_code == 409
    assert same.status_code == 200


def test_delete_job_removes_its_notes(client, make_job, db_session):
    job = make_job()
    note = client.post(f"/api/jobs/{job['id']}/notes", json={"body": "Sent CV"}).json()

    assert client.delete(f"/api/jobs/{job['id']}").status_code == 204
    assert client.get(f"/api/jobs/{job['id']}").status_code == 404
    assert client.delete(f"/api/notes/{note['id']}").status_code == 404
