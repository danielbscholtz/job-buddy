from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.services import notes as note_service

router = APIRouter(prefix="/api/notes", tags=["notes"])


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: int, db: Annotated[Session, Depends(get_db)]) -> None:
    note_service.delete_note(db, note_id)
