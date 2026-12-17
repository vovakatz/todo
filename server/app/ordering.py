"""Card order inside a column: by priority rank, then `position` inside the
(column, priority) group. Positions are only ever renumbered within one group."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Card


def _group_filter(column_id: int, priority_id: int):
    return (Card.column_id == column_id, Card.priority_id == priority_id, Card.deleted_at.is_(None))


def group_cards(db: Session, column_id: int, priority_id: int,
                exclude_id: int | None = None) -> list[Card]:
    stmt = select(Card).where(*_group_filter(column_id, priority_id))
    if exclude_id is not None:
        stmt = stmt.where(Card.id != exclude_id)
    return list(db.scalars(stmt.order_by(Card.position, Card.id)))


def place_at_bottom(db: Session, card: Card, column_id: int, priority_id: int) -> None:
    stmt = select(func.max(Card.position)).where(*_group_filter(column_id, priority_id))
    if card.id is not None:
        stmt = stmt.where(Card.id != card.id)
    highest = db.scalar(stmt)
    card.column_id = column_id
    card.priority_id = priority_id
    card.position = 0 if highest is None else highest + 1
