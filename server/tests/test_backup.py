import sqlite3
from datetime import date, timedelta

from app.backup import backup_once
from app.db import run_migrations


def test_backup_is_a_consistent_copy(tmp_path):
    db = tmp_path / "todo.db"
    run_migrations(db)
    out = backup_once(db, tmp_path / "backups", keep=14, today=date(2026, 12, 17))
    assert out.name == "todo-2026-12-17.db"
    con = sqlite3.connect(out)
    assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert con.execute("SELECT count(*) FROM board_columns").fetchone()[0] == 3
    con.close()


def test_backup_skips_existing_day(tmp_path):
    db = tmp_path / "todo.db"
    run_migrations(db)
    backup_once(db, tmp_path / "b", 14, date(2026, 12, 17))
    assert backup_once(db, tmp_path / "b", 14, date(2026, 12, 17)) is None


def test_backup_keeps_last_14(tmp_path):
    db = tmp_path / "todo.db"
    run_migrations(db)
    for i in range(16):
        backup_once(db, tmp_path / "b", 14, date(2026, 12, 1) + timedelta(days=i))
    names = sorted(p.name for p in (tmp_path / "b").glob("todo-*.db"))
    assert len(names) == 14 and names[0] == "todo-2026-12-03.db"
