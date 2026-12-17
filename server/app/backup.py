"""Daily consistent snapshots of the SQLite file, so Hyper Backup always has a
clean copy even while the live database is in use."""
import asyncio
import logging
import sqlite3
from datetime import date
from pathlib import Path

from app.config import Settings

log = logging.getLogger(__name__)


def backup_once(db_path: Path, backup_dir: Path, keep: int, today: date) -> Path | None:
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / f"todo-{today:%Y-%m-%d}.db"
    if target.exists():
        return None
    con = sqlite3.connect(db_path)
    try:
        con.execute("VACUUM INTO ?", (str(target),))
    finally:
        con.close()
    for old in sorted(backup_dir.glob("todo-*.db"))[:-keep]:
        old.unlink()
    return target


async def backup_loop(settings: Settings, interval_seconds: float = 3600) -> None:
    while True:
        try:
            made = await asyncio.to_thread(
                backup_once, settings.database_path, settings.backup_dir,
                settings.backup_keep, date.today(),
            )
            if made:
                log.info("Database backup written to %s", made)
        except Exception:
            log.exception("Database backup failed")
        await asyncio.sleep(interval_seconds)
