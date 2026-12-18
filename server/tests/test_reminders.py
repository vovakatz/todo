import logging
import smtplib
import ssl
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app import reminders
from app.config import Settings
from app.models import BoardColumn, Card, Member
from app.reminders import open_gmail, send_due_reminders

NEW_YORK = ZoneInfo("America/New_York")
EIGHT_AM = datetime(2026, 12, 18, 8, 0, tzinfo=NEW_YORK)
TOMORROW = "2026-12-19"


@pytest.fixture
def mail_settings(settings):
    return settings.model_copy(update={
        "gmail_address": "family@gmail.com",
        "gmail_app_password": "abcdefghijklmnop",
        "timezone": "America/New_York",
    })


class Outbox:
    """Stands in for the Gmail connection: keeps what was sent, can refuse some."""

    def __init__(self):
        self.sent = []
        self.refuse = set()
        self.connections = 0

    @contextmanager
    def connect(self, settings):
        self.connections += 1
        yield self

    def send_message(self, message):
        if message["To"] in self.refuse:
            raise smtplib.SMTPRecipientsRefused({message["To"]: (550, b"no such user")})
        self.sent.append(message)

    @property
    def recipients(self):
        return [m["To"] for m in self.sent]


@pytest.fixture
def outbox():
    return Outbox()


@pytest.fixture
def run(dbs, mail_settings, outbox):
    def _run(now=EIGHT_AM):
        return send_due_reminders(dbs, mail_settings, now, connect=outbox.connect)

    return _run


# ---- who gets it ----

def test_assignee_gets_the_reminder(admin_client, add_member, make_card, run, outbox):
    make_card(admin_client, "Book dentist", deadline=TOMORROW, assignee_id=add_member("mom@example.com"))
    assert run() == 1
    assert outbox.recipients == ["mom@example.com"]


def test_unassigned_card_goes_to_its_creator(as_member, make_card, run, outbox):
    make_card(as_member("dad@example.com"), "Book dentist", deadline=TOMORROW)
    run()
    assert outbox.recipients == ["dad@example.com"]


def test_removed_assignee_falls_back_to_the_creator(admin_client, add_member, make_card, dbs, run, outbox):
    mom = add_member("mom@example.com")
    make_card(admin_client, "Book dentist", deadline=TOMORROW, assignee_id=mom)
    with dbs.begin() as s:
        s.get(Member, mom).active = False
    run()
    assert outbox.recipients == ["admin@example.com"]


def test_nobody_is_emailed_once_everyone_involved_was_removed(as_member, make_card, dbs, run, outbox):
    make_card(as_member("dad@example.com"), "Book dentist", deadline=TOMORROW)
    with dbs.begin() as s:
        s.scalars(select(Member).filter_by(email="dad@example.com")).one().active = False
    assert run() == 0
    assert outbox.sent == []


# ---- which cards, and when ----

@pytest.mark.parametrize("deadline", ["2026-12-17", "2026-12-18", "2026-12-20", None])
def test_only_cards_due_tomorrow(admin_client, make_card, run, outbox, deadline):
    make_card(admin_client, "Not tomorrow", deadline=deadline)
    run()
    assert outbox.sent == []


def test_cards_in_a_done_column_are_skipped(admin_client, make_card, run, outbox):
    make_card(admin_client, "Finished", column="Done", deadline=TOMORROW)
    run()
    assert outbox.sent == []


def test_any_column_that_counts_as_done_is_skipped(admin_client, make_card, dbs, cols, run, outbox):
    with dbs.begin() as s:
        s.get(BoardColumn, cols["In Progress"]).counts_as_done = True
    make_card(admin_client, "Finished", column="In Progress", deadline=TOMORROW)
    run()
    assert outbox.sent == []


def test_deleted_cards_are_skipped(admin_client, make_card, run, outbox):
    card = make_card(admin_client, "Gone", deadline=TOMORROW)
    admin_client.delete(f"/api/cards/{card['id']}?version={card['version']}")
    run()
    assert outbox.sent == []


def test_nothing_goes_out_before_8am(admin_client, make_card, run, outbox):
    make_card(admin_client, "Book dentist", deadline=TOMORROW)
    run(datetime(2026, 12, 18, 7, 59, tzinfo=NEW_YORK))
    assert outbox.sent == []


def test_a_late_start_the_same_day_still_sends(admin_client, make_card, run, outbox):
    make_card(admin_client, "Book dentist", deadline=TOMORROW)
    run(datetime(2026, 12, 18, 21, 30, tzinfo=NEW_YORK))
    assert len(outbox.sent) == 1


def test_gmail_is_not_contacted_when_there_is_nothing_to_send(admin_client, make_card, run, outbox):
    make_card(admin_client, "No deadline")
    run()
    assert outbox.connections == 0


# ---- exactly once ----

def test_a_reminder_is_sent_only_once(admin_client, make_card, run, outbox):
    make_card(admin_client, "Book dentist", deadline=TOMORROW)
    run()
    run()
    assert len(outbox.sent) == 1


def test_a_new_deadline_gets_its_own_reminder(admin_client, make_card, run, outbox):
    card = make_card(admin_client, "Book dentist", deadline=TOMORROW)
    run()
    r = admin_client.patch(f"/api/cards/{card['id']}", json={"version": card["version"], "deadline": "2026-12-25"})
    assert r.status_code == 200
    run(datetime(2026, 12, 24, 8, 0, tzinfo=NEW_YORK))
    assert len(outbox.sent) == 2


def test_sending_does_not_disturb_someone_editing_the_card(admin_client, make_card, run):
    card = make_card(admin_client, "Book dentist", deadline=TOMORROW)
    run()
    r = admin_client.patch(f"/api/cards/{card['id']}", json={"version": card["version"], "title": "Call dentist"})
    assert r.status_code == 200


def test_one_refused_address_does_not_block_the_others_and_is_retried(
        admin_client, add_member, make_card, run, outbox):
    make_card(admin_client, "A", deadline=TOMORROW, assignee_id=add_member("typo@example.com"))
    make_card(admin_client, "B", deadline=TOMORROW, assignee_id=add_member("mom@example.com"))
    outbox.refuse = {"typo@example.com"}
    assert run() == 1
    assert outbox.recipients == ["mom@example.com"]
    outbox.refuse = set()
    assert run() == 1
    assert outbox.recipients == ["mom@example.com", "typo@example.com"]


def test_board_stays_usable_while_mail_is_being_sent(admin_client, make_card, dbs, mail_settings):
    """Every transaction takes SQLite's write lock, so none may be open during the slow part."""
    make_card(admin_client, "Book dentist", deadline=TOMORROW)
    statuses = []

    class EditsTheBoard:
        def send_message(self, message):
            with dbs.begin() as s:
                statuses.append(s.scalar(select(Card.title)))

    @contextmanager
    def connect(settings):
        yield EditsTheBoard()

    assert send_due_reminders(dbs, mail_settings, EIGHT_AM, connect=connect) == 1
    assert statuses == ["Book dentist"]


# ---- the email itself ----

def test_email_contents(admin_client, add_member, make_card, run, outbox):
    make_card(admin_client, "Book dentist", deadline=TOMORROW, column="In Progress",
              description="Ask about\nthe crown", assignee_id=add_member("mom@example.com"))
    run()
    message = outbox.sent[0]
    assert message["Subject"] == "Due tomorrow: Book dentist"
    assert message["From"] == "Family ToDo <family@gmail.com>"
    assert message.get_content() == (
        "Book dentist\n"
        "Due tomorrow, Saturday, December 19\n"
        "Column: In Progress\n"
        "\n"
        "Ask about\n"
        "the crown\n"
        "\n"
        "Open the board: https://testserver\n"
    )


def test_unassigned_email_says_why_you_got_it(admin_client, make_card, run, outbox):
    make_card(admin_client, "Book dentist", deadline=TOMORROW)
    run()
    assert "Nobody is assigned to this card, so the reminder came to you because you added it." \
        in outbox.sent[0].get_content()


def test_title_with_an_odd_line_break_still_sends(admin_client, make_card, run, outbox):
    make_card(admin_client, "Book\u2028dentist", deadline=TOMORROW)
    run()
    assert outbox.sent[0]["Subject"] == "Due tomorrow: Book dentist"


# ---- Gmail connection ----

def test_open_gmail_signs_in_over_verified_tls(mail_settings, monkeypatch):
    calls = {}

    class FakeSmtp:
        def __init__(self, host, port, *, timeout, context):
            calls.update(host=host, port=port, timeout=timeout, verify=context.verify_mode)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            calls["closed"] = True

        def login(self, user, password):
            calls.update(user=user, password=password)

    monkeypatch.setattr(reminders.smtplib, "SMTP_SSL", FakeSmtp)
    with open_gmail(mail_settings):
        assert "closed" not in calls
    assert calls == {"host": "smtp.gmail.com", "port": 465, "timeout": 30, "verify": ssl.CERT_REQUIRED,
                     "user": "family@gmail.com", "password": "abcdefghijklmnop", "closed": True}


# ---- settings ----

def _settings(tmp_path, **extra):
    return Settings(_env_file=None, google_client_id="cid", google_client_secret="secret",
                    session_secret="s" * 40, base_url="https://testserver",
                    database_path=tmp_path / "todo.db", backups_enabled=False, **extra)


def test_app_password_can_be_pasted_the_way_google_shows_it(tmp_path):
    s = _settings(tmp_path, gmail_address=" family@gmail.com ", gmail_app_password="abcd efgh ijkl mnop")
    assert (s.gmail_address, s.gmail_app_password) == ("family@gmail.com", "abcdefghijklmnop")


@pytest.mark.parametrize("extra, enabled", [
    ({}, False),
    ({"gmail_address": "", "gmail_app_password": ""}, False),
    ({"gmail_address": "family@gmail.com"}, False),
    ({"gmail_app_password": "abcdefghijklmnop"}, False),
    ({"gmail_address": "family@gmail.com", "gmail_app_password": "abcdefghijklmnop"}, True),
])
def test_reminders_need_both_gmail_settings(tmp_path, extra, enabled):
    assert _settings(tmp_path, **extra).reminders_enabled is enabled


@pytest.mark.parametrize("name", ["New York", "America", "../etc/passwd", ""])
def test_unknown_timezone_is_refused_at_startup(tmp_path, name):
    with pytest.raises(ValueError, match="TIMEZONE"):
        _settings(tmp_path, timezone=name)


# ---- background job ----

@pytest.mark.anyio
async def test_loop_uses_the_family_timezone_and_survives_errors(mail_settings, monkeypatch):
    seen = []

    class Stop(BaseException):
        pass

    def fake_send(session_factory, settings, now):
        seen.append(now)
        if len(seen) == 1:
            raise OSError("Gmail unreachable")
        raise Stop

    monkeypatch.setattr(reminders, "send_due_reminders", fake_send)
    with pytest.raises(Stop):
        await reminders.reminder_loop(None, mail_settings, interval_seconds=0)
    assert len(seen) == 2
    assert all(now.tzinfo == NEW_YORK for now in seen)


@pytest.mark.parametrize("password, started", [("abcdefghijklmnop", True), (None, False)])
def test_app_runs_the_job_only_when_gmail_is_set_up(tmp_path, monkeypatch, password, started):
    from fastapi.testclient import TestClient

    from app import main

    runs = []

    async def fake_loop(session_factory, settings):
        runs.append(settings.gmail_address)

    monkeypatch.setattr(main, "reminder_loop", fake_loop)
    app = main.create_app(_settings(tmp_path, gmail_address="family@gmail.com", gmail_app_password=password))
    with TestClient(app) as c:
        assert c.get("/healthz").status_code == 200
    assert runs == (["family@gmail.com"] if started else [])


# ---- what the container log shows ----

def test_log_says_who_was_emailed_about_which_card(admin_client, make_card, run, caplog):
    card = make_card(admin_client, "Book dentist", deadline=TOMORROW)
    with caplog.at_level(logging.INFO, logger="app"):
        run()
    assert f"Reminder sent to admin@example.com for card {card['id']}, due 2026-12-19" in caplog.messages


def test_log_names_the_card_that_failed(admin_client, make_card, run, outbox, caplog):
    card = make_card(admin_client, "Book dentist", deadline=TOMORROW)
    outbox.refuse = {"admin@example.com"}
    run()
    assert f"Reminder for card {card['id']} failed; it will be retried" in caplog.messages
    assert "no such user" in caplog.text


@pytest.mark.anyio
async def test_log_says_reminders_are_on(mail_settings, monkeypatch, caplog):
    class Stop(BaseException):
        pass

    def stop(*args):
        raise Stop

    monkeypatch.setattr(reminders, "send_due_reminders", stop)
    with caplog.at_level(logging.INFO, logger="app"), pytest.raises(Stop):
        await reminders.reminder_loop(None, mail_settings)
    assert caplog.messages == [
        "Reminder emails are on: from family@gmail.com, at 8:00 America/New_York the day before a deadline"]


def test_info_messages_reach_the_container_log_once(tmp_path):
    """Python drops INFO messages unless logging is set up, and uvicorn only sets up its own."""
    code = f"""
import logging
from app.config import Settings
from app.main import create_app
for _ in range(2):
    create_app(Settings(_env_file=None, google_client_id="c", google_client_secret="s", session_secret="s" * 40,
                        base_url="https://testserver", database_path={str(tmp_path / "t.db")!r}))
logging.getLogger("app.reminders").info("hello from reminders")
"""
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert (out.stdout + out.stderr).count("hello from reminders") == 1
