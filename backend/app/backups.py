"""Automatic SQLite snapshots with a small rolling retention window."""
from datetime import datetime
from pathlib import Path
import logging
import shutil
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
    backup_media()
    return destination


def backup_media() -> int:
    """Copy any photo not yet in the backup folder. Stored photos never change, so copying new ones is enough,
    and photos are never removed from the backup. Returns how many were copied."""
    from .wardrobe import media_dir  # late import: keeps this module free of the app's models at import time

    source = media_dir()
    if not source.is_dir():
        return 0
    copied = 0
    for path in source.rglob("*"):
        if not path.is_file() or path.name.startswith("."):
            continue
        target = BACKUP_DIR / "media" / path.relative_to(source)
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        copied += 1
    return copied
