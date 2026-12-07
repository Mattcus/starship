"""Backups: a nightly SQLite snapshot on the Mac mini (the latest 14), a copy of each somewhere that isn't the Mac mini
(iCloud Drive, plus any drive named in STARSHIP_BACKUP_COPIES), and a compressed copy the iPhone keeps for itself.

Off the Mac, the 14 latest nights are kept plus the last one of each month for a year. Photos are copied once and
never removed. A drive that isn't plugged in is skipped and shown as "not connected", never as a failure.
Restore with backend/scripts/restore.sh."""
from datetime import datetime, timezone
from pathlib import Path
import gzip
import json
import logging
import os
import shutil
import sqlite3

from .db import engine
from .runtime import preview_mode

log = logging.getLogger(__name__)
BACKUP_DIR = Path(__file__).resolve().parents[1] / "backups"
ICLOUD_DRIVE = Path.home() / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
FOLDER = "Starship Backups"
KEEP_HERE = 14
KEEP_NIGHTS_AWAY = 14
KEEP_MONTHS_AWAY = 12


def backup_database(*, offsite: bool = True) -> Path | None:
    """Write a consistent SQLite snapshot, keep the latest 14 here, then copy it off the Mac."""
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
    for old_backup in snapshots()[KEEP_HERE:]:
        old_backup.unlink()
    backup_media()
    if offsite and not preview_mode():
        copy_offsite(destination)
    return destination


def backup_media(target: Path | None = None) -> int:
    """Copy any photo not yet in the backup folder. Stored photos never change, so copying new ones is enough,
    and photos are never removed from the backup. Returns how many were copied."""
    from .wardrobe import media_dir  # late import: keeps this module free of the app's models at import time

    target = target or BACKUP_DIR / "media"
    source = media_dir()
    if not source.is_dir():
        return 0
    copied = 0
    for path in source.rglob("*"):
        if not path.is_file() or path.name.startswith("."):
            continue
        to = target / path.relative_to(source)
        if to.exists():
            continue
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, to)
        copied += 1
    return copied


def snapshots() -> list[Path]:
    """The snapshots on the Mac, newest first."""
    return sorted(BACKUP_DIR.glob("flammington-*.db"), reverse=True)


def healthy(path: Path) -> bool:
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
            return db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    except sqlite3.Error:
        return False


# ---------------------------------------------------------------- off the Mac

def places() -> list[tuple[str, Path]]:
    """Where copies go: iCloud Drive when it's on, and each folder or drive in STARSHIP_BACKUP_COPIES (":"-separated)."""
    found = []
    if ICLOUD_DRIVE.is_dir():
        found.append(("iCloud Drive", ICLOUD_DRIVE))
    for raw in os.getenv("STARSHIP_BACKUP_COPIES", "").split(":"):
        if raw.strip():
            root = Path(raw.strip()).expanduser()
            found.append((root.name or str(root), root))
    return found


def _prune(folder: Path) -> None:
    """Keep the latest nights and the last copy of each month for a year."""
    copies = sorted(folder.glob("starship-*.db.gz"), reverse=True)
    keep = set(copies[:KEEP_NIGHTS_AWAY])
    months: dict[str, Path] = {}
    for copy in copies:
        months.setdefault(copy.name[9:15], copy)  # "starship-YYYYMM…": the newest in each month
    keep.update(list(months.values())[:KEEP_MONTHS_AWAY])
    for copy in copies:
        if copy not in keep:
            copy.unlink()


def copy_offsite(snapshot: Path) -> list[dict]:
    """Copy a snapshot (compressed) and any new photos to each place. A problem in one place never stops the others."""
    results = []
    if not healthy(snapshot):
        results = [{"place": name, "ok": False, "at": None, "problem": "The newest snapshot failed its check, so it wasn't copied."}
                   for name, _root in places()]
        _save_status(results)
        return results
    for name, root in places():
        entry = {"place": name, "ok": False, "at": None, "problem": ""}
        if not root.is_dir():
            entry["problem"] = "Not connected"
            results.append(entry)
            continue
        try:
            folder = root / FOLDER
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / snapshot.name.replace("flammington-", "starship-").replace(".db", ".db.gz")
            partial = target.with_suffix(".partial")
            with snapshot.open("rb") as source, gzip.open(partial, "wb") as out:
                shutil.copyfileobj(source, out)
            partial.replace(target)  # never leaves a half-written copy under a real name
            _prune(folder)
            backup_media(folder / "media")
            entry.update(ok=True, at=_now())
        except OSError as error:
            log.warning("Backup copy to %s failed: %s", name, error)
            entry["problem"] = "Couldn't write there" + (" (the Mac may need to allow access)" if "Operation not permitted" in str(error) else "")
        results.append(entry)
    _save_status(results)
    return results


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _status_path() -> Path:
    return BACKUP_DIR / "status.json"


def _save_status(results: list[dict]) -> None:
    """Remember the last good copy in each place, so a later failure still shows when it last worked."""
    old = _load_status()
    for entry in results:
        before = old.get(entry["place"], {})
        old[entry["place"]] = {**entry, "at": entry["at"] or before.get("at"), "checked": _now()}
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    _status_path().write_text(json.dumps(old, indent=2))


def _load_status() -> dict:
    try:
        return json.loads(_status_path().read_text())
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------- for the iPhone

def phone_copy() -> Path | None:
    """The newest snapshot, compressed, for the phone to keep. Made again only when there's a newer snapshot."""
    newest = next(iter(snapshots()), None)
    if newest is None:
        return None
    target = BACKUP_DIR / "phone" / newest.name.replace("flammington-", "starship-").replace(".db", ".db.gz")
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        for old in target.parent.glob("starship-*.db.gz"):
            old.unlink()
        partial = target.with_suffix(".partial")
        with newest.open("rb") as source, gzip.open(partial, "wb") as out:
            shutil.copyfileobj(source, out)
        partial.replace(target)
    return target


def _taken_at(path: Path) -> str:
    """The snapshot's time from its name (local time on the Mac), as UTC."""
    stamp = path.name.split("-", 1)[1][:15]
    local = datetime.strptime(stamp, "%Y%m%d-%H%M%S").astimezone()
    return local.astimezone(timezone.utc).isoformat()


def status() -> dict:
    """What Settings on the phone shows: the newest snapshot here, and how each copy away from the Mac is doing."""
    newest = next(iter(snapshots()), None)
    saved = _load_status()
    copies = []
    for name, _root in places():
        entry = saved.get(name, {})
        copies.append({"place": name, "ok": bool(entry.get("ok")), "at": entry.get("at"), "problem": entry.get("problem", "")
                       if entry else "Waiting for tonight's backup"})
    return {
        "latest": {"name": newest.name, "at": _taken_at(newest), "size": newest.stat().st_size} if newest else None,
        "kept_here": len(snapshots()),
        "copies": copies,
        "preview": preview_mode(),
    }
