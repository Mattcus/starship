"""Backups: the nightly snapshot, copies away from the Mac (iCloud Drive and a plugged-in drive), and the phone's copy."""
import gzip
import sqlite3

import pytest
from sqlalchemy import create_engine

from app import backups
from tests.test_wardrobe import client, db  # noqa: F401


@pytest.fixture
def ship(tmp_path, monkeypatch):
    """A real database file, a backup folder, a pretend iCloud Drive and a pretend drive."""
    live = tmp_path / "starship.db"
    with sqlite3.connect(live) as con:
        con.execute("create table note (text)")
        con.execute("insert into note values ('nothing is lost')")
    monkeypatch.setattr(backups, "engine", create_engine(f"sqlite:///{live}"))
    monkeypatch.setattr(backups, "BACKUP_DIR", tmp_path / "backups")
    icloud = tmp_path / "icloud"
    icloud.mkdir()
    monkeypatch.setattr(backups, "ICLOUD_DRIVE", icloud)
    drive = tmp_path / "Volumes" / "Flammington Library"
    monkeypatch.setenv("STARSHIP_BACKUP_COPIES", str(drive))
    monkeypatch.delenv("STARSHIP_PREVIEW", raising=False)
    return {"icloud": icloud, "drive": drive}


def read_copy(path):
    restored = path.parent / "check.db"
    restored.write_bytes(gzip.decompress(path.read_bytes()))
    with sqlite3.connect(restored) as con:
        return con.execute("select text from note").fetchone()[0]


def test_a_snapshot_is_copied_away_and_a_missing_drive_is_just_not_connected(ship):
    snapshot = backups.backup_database()
    assert snapshot.exists() and backups.healthy(snapshot)
    [copy] = (ship["icloud"] / "Starship Backups").glob("starship-*.db.gz")
    assert read_copy(copy) == "nothing is lost"
    status = {row["place"]: row for row in backups.status()["copies"]}
    assert status["iCloud Drive"]["ok"] and status["iCloud Drive"]["at"]
    assert not status["Flammington Library"]["ok"] and status["Flammington Library"]["problem"] == "Not connected"
    # Plug the drive in: the next night it gets a copy too, and iCloud still shows when it last worked.
    ship["drive"].mkdir(parents=True)
    backups.copy_offsite(snapshot)
    assert list((ship["drive"] / "Starship Backups").glob("*.db.gz"))
    assert all(row["ok"] for row in backups.status()["copies"])


def test_a_failing_place_keeps_its_last_good_time(ship, monkeypatch):
    snapshot = backups.backup_database()
    good = {row["place"]: row for row in backups.status()["copies"]}["iCloud Drive"]["at"]
    real_open = gzip.open
    monkeypatch.setattr(backups.gzip, "open", lambda *a, **k: (_ for _ in ()).throw(PermissionError("Operation not permitted")))
    backups.copy_offsite(snapshot)
    monkeypatch.setattr(backups.gzip, "open", real_open)
    row = {row["place"]: row for row in backups.status()["copies"]}["iCloud Drive"]
    assert not row["ok"] and row["at"] == good and "allow access" in row["problem"]


def test_away_copies_keep_two_weeks_and_a_year_of_months(ship):
    folder = ship["icloud"] / "Starship Backups"
    folder.mkdir()
    for month in range(1, 13):
        for day in (1, 28):
            (folder / f"starship-2025{month:02d}{day:02d}-030000.db.gz").write_bytes(b"x")
    for day in range(1, 21):
        (folder / f"starship-202601{day:02d}-030000.db.gz").write_bytes(b"x")
    backups._prune(folder)
    names = sorted(path.name[9:17] for path in folder.glob("*.gz"))
    assert len([n for n in names if n.startswith("202601")]) == 14  # the latest two weeks
    assert "20251228" in names and "20250228" in names and "20250101" not in names  # month ends, a year back
    assert len(names) == 14 + 11  # January 2026 is already covered by the nightly ones


def test_a_bad_snapshot_is_never_copied(ship, tmp_path):
    bad = tmp_path / "backups" / "flammington-20261208-030000.db"
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b"not a database")
    results = backups.copy_offsite(bad)
    assert not results[0]["ok"] and "failed its check" in results[0]["problem"]
    assert not (ship["icloud"] / "Starship Backups").exists()


def test_the_preview_copy_never_writes_away(ship, monkeypatch):
    monkeypatch.setenv("STARSHIP_PREVIEW", "true")
    backups.backup_database()
    assert not (ship["icloud"] / "Starship Backups").exists()


def test_the_phone_gets_the_newest_compressed(client, ship):
    assert client.get("/api/v2/backups/latest").status_code == 404  # none yet
    status = client.post("/api/v2/backups/now").json()
    assert status["latest"]["size"] > 0 and status["kept_here"] == 1
    assert not (ship["icloud"] / "Starship Backups").exists()  # "now" stays on the Mac; tonight copies it away
    answer = client.get("/api/v2/backups/latest")
    assert answer.status_code == 200 and answer.headers["content-type"] == "application/gzip"
    assert answer.content[:2] == b"\x1f\x8b"
    copy = ship["icloud"] / "phone.db.gz"
    copy.write_bytes(answer.content)
    assert read_copy(copy) == "nothing is lost"
    assert client.get("/api/v2/backups", headers={"Authorization": "Bearer nope"}).status_code == 401
