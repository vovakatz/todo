from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import MemberCreate, MemberOut, MemberUpdate
from app.auth import require_admin
from app.db import get_db
from app.events import notify_board_changed
from app.models import Member

LAST_ADMIN = "There must be at least one admin"

router = APIRouter(prefix="/api")


def _active_admin_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Member)
                     .where(Member.is_admin.is_(True), Member.active.is_(True)))


def _active_member_or_404(db: Session, member_id: int) -> Member:
    member = db.get(Member, member_id)
    if member is None or not member.active:
        raise HTTPException(status_code=404, detail="Family member not found")
    return member


def _is_last_admin(db: Session, member: Member) -> bool:
    return member.is_admin and _active_admin_count(db) <= 1


@router.get("/members", response_model=list[MemberOut])
def list_members(_: Member = Depends(require_admin), db: Session = Depends(get_db)) -> list[Member]:
    return list(db.scalars(select(Member).where(Member.active.is_(True))
                           .order_by(Member.display_name, Member.id)))


@router.post("/members", status_code=201, response_model=MemberOut)
def add_member(body: MemberCreate, request: Request,
               _: Member = Depends(require_admin), db: Session = Depends(get_db)) -> Member:
    email = str(body.email).lower()
    member = db.scalars(select(Member).where(func.lower(Member.email) == email)).first()
    if member is not None and member.active:
        raise HTTPException(status_code=409, detail="Already on the family list")
    if member is not None:
        member.active = True
        member.is_admin = False
    else:
        member = Member(email=email, display_name=email.split("@", 1)[0], is_admin=False, active=True)
        db.add(member)
    db.commit()
    notify_board_changed(request)
    return member


@router.patch("/members/{member_id}", response_model=MemberOut)
def update_member(member_id: int, body: MemberUpdate, request: Request,
                  _: Member = Depends(require_admin), db: Session = Depends(get_db)) -> Member:
    member = _active_member_or_404(db, member_id)
    if not body.is_admin and _is_last_admin(db, member):
        raise HTTPException(status_code=400, detail=LAST_ADMIN)
    member.is_admin = body.is_admin
    db.commit()
    notify_board_changed(request)
    return member


@router.delete("/members/{member_id}", status_code=204)
def remove_member(member_id: int, request: Request,
                  _: Member = Depends(require_admin), db: Session = Depends(get_db)) -> Response:
    member = _active_member_or_404(db, member_id)
    if _is_last_admin(db, member):
        raise HTTPException(status_code=400, detail=LAST_ADMIN)
    member.active = False  # soft delete: their cards keep pointing at them
    db.commit()
    notify_board_changed(request)
    return Response(status_code=204)
