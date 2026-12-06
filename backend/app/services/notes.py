from sqlalchemy.orm import Session

from app.errors import NotFoundError
from app.models import JobNote
from app.services.jobs import get_job


def add_note(db: Session, job_id: int, body: str) -> JobNote:
    get_job(db, job_id)
    note = JobNote(job_id=job_id, body=body)
    db.add(note)
    db.commit()
    return note


def delete_note(db: Session, note_id: int) -> None:
    note = db.get(JobNote, note_id)
    if note is None:
        raise NotFoundError("Nota não encontrada")
    db.delete(note)
    db.commit()
