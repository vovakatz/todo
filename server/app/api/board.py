from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.schemas import BoardOut
from app.auth import current_member
from app.db import get_db
from app.models import BoardColumn, Card, Member, Priority

router = APIRouter(prefix="/api")


@router.get("/board", response_model=BoardOut)
def get_board(_: Member = Depends(current_member), db: Session = Depends(get_db)) -> dict:
    columns = list(db.scalars(select(BoardColumn).order_by(BoardColumn.position)))
    priorities = list(db.scalars(select(Priority).order_by(Priority.rank)))
    cards = list(db.scalars(
        select(Card)
        .join(BoardColumn, Card.column_id == BoardColumn.id)
        .join(Priority, Card.priority_id == Priority.id)
        .where(Card.deleted_at.is_(None))
        .order_by(BoardColumn.position, Priority.rank, Card.position, Card.id)
    ))
    referenced = {c.created_by_id for c in cards} | {c.assignee_id for c in cards if c.assignee_id}
    members = list(db.scalars(
        select(Member)
        .where(or_(Member.active.is_(True), Member.id.in_(referenced)))
        .order_by(Member.display_name, Member.id)
    ))
    return {"columns": columns, "priorities": priorities, "members": members, "cards": cards}
