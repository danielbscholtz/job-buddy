from sqlalchemy.orm import Session

from app.models import Favorite
from app.services.jobs import get_job


def set_favorite(db: Session, job_id: int, favorite: bool) -> None:
    """Mark or unmark a job. Repeating the same call changes nothing."""
    get_job(db, job_id)
    current = db.get(Favorite, job_id)
    if favorite and current is None:
        db.add(Favorite(job_id=job_id))
    elif not favorite and current is not None:
        db.delete(current)
    db.commit()
