from datetime import timezone

from sqlalchemy import select, text

from app.db import make_engine, make_session_factory, run_migrations
from app.models import BoardColumn, Member, Priority
from app.seed import seed_initial_admin


def test_seeded_columns_and_priorities(client, dbs):
    with dbs.begin() as s:
        cols = s.scalars(select(BoardColumn).order_by(BoardColumn.position)).all()
        assert [(c.name, c.position, c.counts_as_done) for c in cols] == [
            ("Backlog", 0, False), ("In Progress", 1, False), ("Done", 2, True)]
        assert [(c.name, c.color) for c in cols] == [
            ("Backlog", "#93d2ca"), ("In Progress", "#c9b8ef"), ("Done", "#bcdba3")]
        prios = s.scalars(select(Priority).order_by(Priority.rank)).all()
        assert [(p.name, p.rank, p.color, p.is_default) for p in prios] == [
            ("Urgent", 1, "#d93025", False), ("High", 2, "#f29900", False),
            ("Normal", 3, None, True), ("Low", 4, "#9aa0a6", False)]


def test_initial_admin_seeded_once(client, dbs):
    with dbs.begin() as s:
        assert [(m.email, m.is_admin, m.active, m.display_name)
                for m in s.scalars(select(Member))] == [("admin@example.com", True, True, "admin")]
        assert seed_initial_admin(s, "other@example.com") is None


def test_seed_normalizes_email(tmp_path):
    run_migrations(tmp_path / "x.db")
    factory = make_session_factory(make_engine(tmp_path / "x.db"))
    with factory.begin() as s:
        assert seed_initial_admin(s, "  Mom@Gmail.COM ").email == "mom@gmail.com"


def test_sqlite_pragmas(client, dbs):
    with dbs.begin() as s:
        assert s.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert s.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_datetimes_come_back_utc_aware(client, dbs):
    with dbs.begin() as s:
        assert s.scalars(select(Member)).one().created_at.tzinfo == timezone.utc


def test_healthz_and_config(client):
    assert client.get("/healthz").json() == {"ok": True}
    assert client.get("/api/config").json() == {"app_name": "Family ToDo"}
