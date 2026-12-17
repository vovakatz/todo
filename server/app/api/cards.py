from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import CardCreate, CardMove, CardOut, CardUpdate
from app.auth import current_member
from app.db import get_db, utcnow
from app.events import notify_board_changed
from app.models import BoardColumn, Card, Member, Priority
from app.ordering import place_at_bottom, place_before

VERSION_CONFLICT = "Your version is outdated, please get the latest version before continuing."
CARD_DELETED = "This card was deleted"

router = APIRouter(prefix="/api")


def _visible_card(db: Session, card_id: int) -> Card:
    card = db.get(Card, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found")
    if card.deleted_at is not None:
        raise HTTPException(status_code=404, detail=CARD_DELETED)
    return card


def load_card_for_change(db: Session, card_id: int, version: int) -> Card:
    """The session's transaction holds SQLite's write lock (BEGIN IMMEDIATE), so
    nobody can change the card between this check and the commit."""
    card = _visible_card(db, card_id)
    if card.version != version:
        raise HTTPException(status_code=409, detail=VERSION_CONFLICT)
    return card


def bump(card: Card) -> None:
    card.version += 1
    card.updated_at = utcnow()


def _check_column(db: Session, column_id: int) -> None:
    if db.get(BoardColumn, column_id) is None:
        raise HTTPException(status_code=422, detail="Column not found")


def _check_priority(db: Session, priority_id: int) -> None:
    if db.get(Priority, priority_id) is None:
        raise HTTPException(status_code=422, detail="Priority not found")


def _check_assignee(db: Session, assignee_id: int | None) -> None:
    if assignee_id is None:
        return
    member = db.get(Member, assignee_id)
    if member is None or not member.active:
        raise HTTPException(status_code=422, detail="Assignee must be an active family member")


@router.get("/cards/{card_id}", response_model=CardOut)
def get_card(card_id: int, _: Member = Depends(current_member), db: Session = Depends(get_db)) -> Card:
    return _visible_card(db, card_id)


@router.post("/cards", status_code=201, response_model=CardOut)
def create_card(body: CardCreate, request: Request,
                member: Member = Depends(current_member), db: Session = Depends(get_db)) -> Card:
    _check_column(db, body.column_id)
    if body.priority_id is None:
        priority_id = db.scalar(select(Priority.id).where(Priority.is_default.is_(True)))
    else:
        _check_priority(db, body.priority_id)
        priority_id = body.priority_id
    _check_assignee(db, body.assignee_id)
    now = utcnow()
    card = Card(
        title=body.title, description=body.description, deadline=body.deadline,
        assignee_id=body.assignee_id, version=1, created_by_id=member.id,
        created_at=now, updated_at=now,
    )
    place_at_bottom(db, card, body.column_id, priority_id)
    db.add(card)
    db.commit()
    notify_board_changed(request)
    return card


@router.patch("/cards/{card_id}", response_model=CardOut)
def update_card(card_id: int, body: CardUpdate, request: Request,
                _: Member = Depends(current_member), db: Session = Depends(get_db)) -> Card:
    card = load_card_for_change(db, card_id, body.version)
    fields = body.model_fields_set
    if "title" in fields:
        card.title = body.title
    if "description" in fields:
        card.description = body.description
    if "deadline" in fields:
        card.deadline = body.deadline
    if "assignee_id" in fields:
        _check_assignee(db, body.assignee_id)
        card.assignee_id = body.assignee_id
    column_id = body.column_id if "column_id" in fields else card.column_id
    priority_id = body.priority_id if "priority_id" in fields else card.priority_id
    if (column_id, priority_id) != (card.column_id, card.priority_id):
        _check_column(db, column_id)
        _check_priority(db, priority_id)
        place_at_bottom(db, card, column_id, priority_id)
    bump(card)
    db.commit()
    notify_board_changed(request)
    return card


@router.delete("/cards/{card_id}", status_code=204)
def delete_card(card_id: int, version: int, request: Request,
                member: Member = Depends(current_member), db: Session = Depends(get_db)) -> Response:
    card = load_card_for_change(db, card_id, version)
    card.deleted_at = utcnow()
    card.deleted_by_id = member.id
    bump(card)
    db.commit()
    notify_board_changed(request)
    return Response(status_code=204)


@router.post("/cards/{card_id}/move", response_model=CardOut)
def move_card(card_id: int, body: CardMove, request: Request,
              _: Member = Depends(current_member), db: Session = Depends(get_db)) -> Card:
    card = load_card_for_change(db, card_id, body.version)
    _check_column(db, body.column_id)
    try:
        place_before(db, card, body.column_id, body.before_card_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    bump(card)
    db.commit()
    notify_board_changed(request)
    return card
