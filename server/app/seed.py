from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Member


def seed_initial_admin(db: Session, email: str | None) -> Member | None:
    """Insert the first admin, but only into an empty members table."""
    if not email or not email.strip():
        return None
    if db.scalar(select(func.count()).select_from(Member)):
        return None
    normalized = email.strip().lower()
    member = Member(
        email=normalized,
        display_name=normalized.split("@", 1)[0],
        is_admin=True,
        active=True,
    )
    db.add(member)
    db.flush()
    return member
