"""Card order inside a column: by priority rank, then `position` inside the
(column, priority) group. Positions are only ever renumbered within one group."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Card, Priority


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


def _rank(db: Session, priority_id: int) -> int:
    return db.get(Priority, priority_id).rank


def place_before(db: Session, card: Card, column_id: int, before_card_id: int | None) -> None:
    """Put `card` into `column_id` just before `before_card_id`, never leaving its
    own priority group: a drop among higher-priority cards lands at the top of the
    group, a drop among lower-priority cards (or no neighbour) at the bottom.
    Neighbours only get new positions; their versions are not bumped."""
    if before_card_id == card.id:
        raise ValueError("A card can't be placed before itself")
    target = None
    if before_card_id is not None:
        target = db.get(Card, before_card_id)
        if target is None or target.deleted_at is not None or target.column_id != column_id:
            raise ValueError("before_card_id must be a card in the target column")

    group = group_cards(db, column_id, card.priority_id, exclude_id=card.id)
    if target is None:
        index = len(group)
    elif target.priority_id == card.priority_id:
        index = group.index(target)
    elif _rank(db, target.priority_id) < _rank(db, card.priority_id):
        index = 0
    else:
        index = len(group)

    group.insert(index, card)
    card.column_id = column_id
    for position, member_card in enumerate(group):
        member_card.position = position
