from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.cards import bump
from app.api.schemas import ColumnCreate, ColumnMove, ColumnOut, ColumnUpdate
from app.auth import require_admin
from app.db import get_db
from app.events import notify_board_changed
from app.models import BoardColumn, Card, Member, Priority
from app.ordering import place_at_bottom
from app.palette import next_column_color

router = APIRouter(prefix="/api")


def _ordered(db: Session) -> list[BoardColumn]:
    return list(db.scalars(select(BoardColumn).order_by(BoardColumn.position, BoardColumn.id)))


def _renumber(columns: list[BoardColumn]) -> None:
    for position, column in enumerate(columns):
        column.position = position


def _column_or_404(db: Session, column_id: int) -> BoardColumn:
    column = db.get(BoardColumn, column_id)
    if column is None:
        raise HTTPException(status_code=404, detail="Column not found")
    return column


@router.post("/columns", status_code=201, response_model=ColumnOut)
def create_column(body: ColumnCreate, request: Request,
                  _: Member = Depends(require_admin), db: Session = Depends(get_db)) -> BoardColumn:
    highest = db.scalar(select(func.max(BoardColumn.position)))
    colors = list(db.scalars(
        select(BoardColumn.color).order_by(BoardColumn.position, BoardColumn.id)))
    column = BoardColumn(name=body.name, position=0 if highest is None else highest + 1,
                         counts_as_done=False, color=next_column_color(colors))
    db.add(column)
    db.commit()
    notify_board_changed(request)
    return column


@router.patch("/columns/{column_id}", response_model=ColumnOut)
def update_column(column_id: int, body: ColumnUpdate, request: Request,
                  _: Member = Depends(require_admin), db: Session = Depends(get_db)) -> BoardColumn:
    column = _column_or_404(db, column_id)
    if body.name is not None:
        column.name = body.name
    if body.counts_as_done is not None:
        column.counts_as_done = body.counts_as_done
    db.commit()
    notify_board_changed(request)
    return column


@router.post("/columns/{column_id}/move", response_model=list[ColumnOut])
def move_column(column_id: int, body: ColumnMove, request: Request,
                _: Member = Depends(require_admin), db: Session = Depends(get_db)) -> list[BoardColumn]:
    column = _column_or_404(db, column_id)
    columns = _ordered(db)
    i = columns.index(column)
    j = i - 1 if body.direction == "left" else i + 1
    if 0 <= j < len(columns):
        columns[i], columns[j] = columns[j], columns[i]
    _renumber(columns)
    db.commit()
    notify_board_changed(request)
    return columns


@router.delete("/columns/{column_id}", status_code=204)
def delete_column(column_id: int, request: Request, move_cards_to: int | None = None,
                  _: Member = Depends(require_admin), db: Session = Depends(get_db)) -> Response:
    column = _column_or_404(db, column_id)
    remaining = [c for c in _ordered(db) if c.id != column_id]
    if not remaining:
        raise HTTPException(status_code=400, detail="Can't remove the last column")
    if move_cards_to is not None and (move_cards_to == column_id or db.get(BoardColumn, move_cards_to) is None):
        raise HTTPException(status_code=422, detail="Choose another column for the cards")

    visible = list(db.scalars(
        select(Card).join(Priority, Card.priority_id == Priority.id)
        .where(Card.column_id == column_id, Card.deleted_at.is_(None))
        .order_by(Priority.rank, Card.position, Card.id)
    ))
    if visible and move_cards_to is None:
        raise HTTPException(status_code=422, detail="Choose where to move the cards")
    destination = move_cards_to if move_cards_to is not None else remaining[0].id

    for card in visible:  # keeps their order: each lands below the previous one
        place_at_bottom(db, card, destination, card.priority_id)
        bump(card)
        db.flush()
    # Soft-deleted cards follow along so every card points at an existing column.
    db.execute(update(Card).where(Card.column_id == column_id).values(column_id=destination))
    db.flush()
    db.delete(column)
    _renumber(remaining)
    db.commit()
    notify_board_changed(request)
    return Response(status_code=204)
