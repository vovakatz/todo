"""Reminder emails: one per card, sent through Gmail at 8 am the day before its
deadline. The assignee gets it, or the card's creator when nobody is assigned."""
import asyncio
import logging
import smtplib
import ssl
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from email.headerregistry import Address
from email.message import EmailMessage
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, aliased, sessionmaker

from app.config import Settings
from app.models import BoardColumn, Card, Member

log = logging.getLogger(__name__)

SEND_FROM_HOUR = 8


@dataclass(frozen=True)
class Reminder:
    card_id: int
    title: str
    description: str | None
    deadline: date
    column: str
    to: str
    to_creator: bool


def _due_reminders(db: Session, deadline: date) -> list[Reminder]:
    assignee, creator = aliased(Member), aliased(Member)
    rows = db.execute(
        select(Card, BoardColumn.name, assignee, creator)
        .join(BoardColumn, BoardColumn.id == Card.column_id)
        .join(creator, creator.id == Card.created_by_id)
        .outerjoin(assignee, assignee.id == Card.assignee_id)
        .where(
            Card.deadline == deadline,
            Card.deleted_at.is_(None),
            BoardColumn.counts_as_done.is_(False),
            or_(Card.reminded_for.is_(None), Card.reminded_for != deadline),
        )
        .order_by(Card.id)
    ).all()
    found = []
    for card, column, assigned, created_by in rows:
        to_creator = assigned is None or not assigned.active
        recipient = created_by if to_creator else assigned
        if recipient.active:
            found.append(Reminder(card.id, card.title, card.description, deadline, column,
                                  recipient.email, to_creator))
    return found


def _build_message(reminder: Reminder, settings: Settings) -> EmailMessage:
    message = EmailMessage()
    # Titles may hold unusual line separators, which email headers refuse.
    message["Subject"] = f"Due tomorrow: {' '.join(reminder.title.split())}"
    message["From"] = Address(settings.app_name, addr_spec=settings.gmail_address)
    message["To"] = reminder.to
    day = reminder.deadline
    parts = [f"{reminder.title}\nDue tomorrow, {day:%A, %B} {day.day}\nColumn: {reminder.column}"]
    if reminder.description:
        parts.append(reminder.description)
    if reminder.to_creator:
        parts.append("Nobody is assigned to this card, so the reminder came to you because you added it.")
    parts.append(f"Open the board: {settings.base_url}")
    message.set_content("\n\n".join(parts) + "\n")
    return message


@contextmanager
def open_gmail(settings: Settings) -> Iterator[smtplib.SMTP]:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30,
                          context=ssl.create_default_context()) as smtp:
        smtp.login(settings.gmail_address, settings.gmail_app_password)
        yield smtp


def send_due_reminders(session_factory: sessionmaker[Session], settings: Settings,
                       now: datetime, connect=open_gmail) -> int:
    """Send what's due and return how many went out. `now` is the family's local time.
    Every transaction takes SQLite's write lock, so none stays open while mail is sent."""
    if now.hour < SEND_FROM_HOUR:
        return 0
    with session_factory.begin() as db:
        due = _due_reminders(db, now.date() + timedelta(days=1))
    if not due:
        return 0
    sent = 0
    with connect(settings) as smtp:
        for reminder in due:
            try:
                smtp.send_message(_build_message(reminder, settings))
            except Exception:
                log.exception("Reminder for card %s failed; it will be retried", reminder.card_id)
                continue
            # Not an edit: the card's version stays, so nobody's open dialog goes stale.
            with session_factory.begin() as db:
                db.execute(update(Card).where(Card.id == reminder.card_id)
                           .values(reminded_for=reminder.deadline))
            log.info("Reminder sent to %s for card %s, due %s", reminder.to, reminder.card_id, reminder.deadline)
            sent += 1
    return sent


async def reminder_loop(session_factory: sessionmaker[Session], settings: Settings,
                        interval_seconds: float = 600) -> None:
    timezone = ZoneInfo(settings.timezone)
    log.info("Reminder emails are on: from %s, at %s:00 %s the day before a deadline",
             settings.gmail_address, SEND_FROM_HOUR, settings.timezone)
    while True:
        try:
            await asyncio.to_thread(send_due_reminders, session_factory, settings,
                                    datetime.now(timezone))
        except Exception:
            log.exception("Sending reminders failed; trying again later")
        await asyncio.sleep(interval_seconds)
