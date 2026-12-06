def test_notes_are_listed_oldest_first(client, make_job):
    job = make_job()
    client.post(f"/api/jobs/{job['id']}/notes", json={"body": "Applied via site"})
    client.post(f"/api/jobs/{job['id']}/notes", json={"body": "  Recruiter replied  "})

    notes = client.get(f"/api/jobs/{job['id']}").json()["notes"]

    assert [n["body"] for n in notes] == ["Applied via site", "Recruiter replied"]


def test_note_needs_text_and_an_existing_job(client, make_job):
    job = make_job()

    empty = client.post(f"/api/jobs/{job['id']}/notes", json={"body": "   "})
    orphan = client.post("/api/jobs/9999/notes", json={"body": "hi"})

    assert empty.status_code == 422
    assert empty.json()["detail"] == [{"field": "body", "message": "Não pode ficar vazio"}]
    assert orphan.status_code == 404


def test_delete_note(client, make_job):
    job = make_job()
    note = client.post(f"/api/jobs/{job['id']}/notes", json={"body": "x"}).json()

    assert client.delete(f"/api/notes/{note['id']}").status_code == 204
    assert client.get(f"/api/jobs/{job['id']}").json()["notes"] == []
    assert client.delete(f"/api/notes/{note['id']}").status_code == 404
