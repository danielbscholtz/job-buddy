from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.routers.sync import get_triage_config
from app.schemas import Board
from app.services import board as board_service
from app.triage_config import TriageConfig

router = APIRouter(prefix="/api/board", tags=["board"])

ColumnKey = Literal["found", "applied", "active", "interview", "rejected"]
VerdictFilter = Literal["go", "go_caveats", "no_go"]


@router.get("", response_model=Board)
def get_board(
    db: Annotated[Session, Depends(get_db)],
    config: Annotated[TriageConfig, Depends(get_triage_config)],
    source: Annotated[str | None, Query(max_length=40)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    # Which verdict Encontradas shows. Jobs still to review always show.
    verdict: VerdictFilter = "go",
    show_old_rejected: bool = False,
    column: ColumnKey | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
) -> Board:
    """The board ready to draw. Pass column and page to load more cards of one column."""
    filters = board_service.BoardFilters(
        source=source,
        q=q,
        verdict=verdict,
        show_old_rejected=show_old_rejected,
        saved_companies=tuple(s.company for s in config.collection.company_sites),
    )
    return board_service.build_board(db, filters, column=column, page=page)
