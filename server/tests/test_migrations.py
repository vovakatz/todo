import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine

from app.db import run_migrations


def test_0002_colours_existing_columns_by_current_position(tmp_path):
    db = tmp_path / "m.db"
    run_migrations(db, "0001")
    engine = create_engine(f"sqlite:///{db}")
    try:
        with engine.begin() as c:
            c.execute(text("DELETE FROM board_columns WHERE name = 'In Progress'"))
            c.execute(text("UPDATE board_columns SET position = 0 WHERE name = 'Done'"))
            c.execute(text("UPDATE board_columns SET position = 1 WHERE name = 'Backlog'"))
            for pos, name in enumerate("ABCD", start=2):
                c.execute(text("INSERT INTO board_columns (name, position, counts_as_done) "
                               "VALUES (:n, :p, 0)"), {"n": name, "p": pos})
            c.execute(text("INSERT INTO members (email, display_name, is_admin, active, created_at) "
                           "VALUES ('a@example.com', 'A', 0, 1, '2026-12-01 00:00:00')"))
            backlog_id = c.execute(text("SELECT id FROM board_columns WHERE name = 'Backlog'")).scalar_one()
            c.execute(text("INSERT INTO cards (title, priority_id, column_id, position, version, "
                           "created_by_id, created_at, updated_at) "
                           "VALUES ('T', 3, :b, 0, 1, 1, '2026-12-01 00:00:00', '2026-12-01 00:00:00')"),
                      {"b": backlog_id})

        run_migrations(db)

        with engine.connect() as c:
            rows = [tuple(r) for r in c.execute(
                text("SELECT name, color FROM board_columns ORDER BY position"))]
            card_column = c.execute(text(
                "SELECT b.name FROM cards c JOIN board_columns b ON b.id = c.column_id")).scalar_one()
            fk_violations = c.execute(text("PRAGMA foreign_key_check")).all()
            color_notnull = c.execute(text(
                "SELECT \"notnull\" FROM pragma_table_info('board_columns') WHERE name = 'color'")).scalar_one()
        assert rows == [("Done", "#93d2ca"), ("Backlog", "#c9b8ef"), ("A", "#bcdba3"),
                        ("B", "#a9cff0"), ("C", "#f2b8d4"), ("D", "#93d2ca")]
        assert card_column == "Backlog"
        assert fk_violations == []
        assert color_notnull == 1
    finally:
        engine.dispose()


def test_failed_upgrade_rolls_back_and_can_be_retried(tmp_path):
    db = tmp_path / "m.db"
    run_migrations(db, "0001")

    def fail_drop(conn, cursor, statement, parameters, context, executemany):
        if statement.strip().upper().startswith("DROP TABLE") and "board_columns" in statement:
            raise RuntimeError("forced failure")

    event.listen(Engine, "before_cursor_execute", fail_drop)
    try:
        with pytest.raises(Exception):
            run_migrations(db)
    finally:
        event.remove(Engine, "before_cursor_execute", fail_drop)

    engine = create_engine(f"sqlite:///{db}")
    try:
        with engine.connect() as c:
            assert c.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0001"
            cols = [r[0] for r in c.execute(text("SELECT name FROM pragma_table_info('board_columns')"))]
            assert "color" not in cols

        run_migrations(db, "0002")

        with engine.connect() as c:
            assert c.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0002"
            colors = [r[0] for r in c.execute(text("SELECT color FROM board_columns ORDER BY position"))]
        assert colors == ["#93d2ca", "#c9b8ef", "#bcdba3"]
    finally:
        engine.dispose()


def test_0003_keeps_existing_cards_and_leaves_them_unreminded(tmp_path):
    db = tmp_path / "m.db"
    run_migrations(db, "0002")
    engine = create_engine(f"sqlite:///{db}")
    try:
        with engine.begin() as c:
            c.execute(text("INSERT INTO members (email, display_name, is_admin, active, created_at) "
                           "VALUES ('a@example.com', 'A', 0, 1, '2026-12-01 00:00:00')"))
            c.execute(text("INSERT INTO cards (title, deadline, priority_id, column_id, position, version, "
                           "created_by_id, created_at, updated_at) "
                           "VALUES ('T', '2026-12-19', 3, 1, 0, 7, 1, '2026-12-01 00:00:00', '2026-12-01 00:00:00')"))

        run_migrations(db)

        with engine.connect() as c:
            rows = [tuple(r) for r in c.execute(
                text("SELECT title, deadline, version, reminded_for FROM cards"))]
        assert rows == [("T", "2026-12-19", 7, None)]
    finally:
        engine.dispose()
