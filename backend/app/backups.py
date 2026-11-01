"""Automatic SQLite snapshots with a small rolling retention window."""
from datetime import datetime
from pathlib import Path
import logging
import sqlite3

from .db import engine

log = logging.getLogger(__name__)
BACKUP_DIR = Path(__file__).resolve().parents[1] / "backups"


def backup_database() -> Path | None:
    """Write a consistent SQLite snapshot and retain the latest 14 backups."""
    if engine.dialect.name != "sqlite" or engine.url.database in (None, "", ":memory:"):
        return None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    destination = BACKUP_DIR / f"flammington-{datetime.now().astimezone():%Y%m%d-%H%M%S}.db"
    source_connection = engine.raw_connection()
    target_connection = sqlite3.connect(destination)
    try:
        source = getattr(source_connection, "driver_connection", source_connection)
        source.backup(target_connection)
    finally:
        target_connection.close()
        source_connection.close()
    for old_backup in sorted(BACKUP_DIR.glob("flammington-*.db"), reverse=True)[14:]:
        old_backup.unlink()
    return destination
