from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import Board
from app.services import board as board_service

router = APIRouter(prefix="/api/board", tags=["board"])

ColumnKey = Literal["found", "applied", "active", "interview", "rejected"]
VerdictFilter = Literal["pass", "go", "go_caveats", "no_go", "all"]


@router.get("", response_model=Board)
def get_board(
    db: Annotated[Session, Depends(get_db)],
    source: Annotated[str | None, Query(max_length=40)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    # Which verdicts Encontradas shows. pass: GO, GO with caveats and to review.
    verdict: VerdictFilter = "pass",
    show_old_rejected: bool = False,
    column: ColumnKey | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
) -> Board:
    """The board ready to draw. Pass column and page to load more cards of one column."""
    filters = board_service.BoardFilters(
        source=source, q=q, verdict=verdict, show_old_rejected=show_old_rejected
    )
    return board_service.build_board(db, filters, column=column, page=page)
