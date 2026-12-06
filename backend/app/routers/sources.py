from fastapi import APIRouter
from pydantic import BaseModel

from app.domain import SOURCES

router = APIRouter(prefix="/api/sources", tags=["sources"])


class SourceOut(BaseModel):
    key: str
    label: str
    active: bool


@router.get("", response_model=list[SourceOut])
def list_sources() -> list[SourceOut]:
    """Every source the app knows and whether its collector is on."""
    return [SourceOut(key=key, label=label, active=active) for key, label, active in SOURCES]
