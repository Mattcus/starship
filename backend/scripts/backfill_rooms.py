"""Place existing records in a room and track (docs/data-model.md §4).

Only fills records whose room is still empty; never changes one that is already placed.

    .venv/bin/python scripts/backfill_rooms.py --db path/to/starship.db --dry-run   # counts only
    .venv/bin/python scripts/backfill_rooms.py --db path/to/starship.db             # applies (back up first)

A dry run never touches the database it is given: it copies it to a temporary file, adds the
new columns and rooms to the copy, and counts there. Without --db it uses DATABASE_URL from
backend/.env, like the server.
"""
import argparse
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def _copy(source: Path) -> Path:
    target = Path(tempfile.mkdtemp(prefix="starship-dry-run-")) / source.name
    with sqlite3.connect(f"file:{source}?mode=ro", uri=True) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", help="SQLite file to use instead of DATABASE_URL")
    parser.add_argument("--dry-run", action="store_true", help="print the counts and write nothing")
    args = parser.parse_args()
    sys.path.insert(0, str(BACKEND))
    from dotenv import load_dotenv
    load_dotenv(BACKEND / ".env")
    if args.db:
        os.environ["DATABASE_URL"] = f"sqlite:///{Path(args.db).resolve()}"
    url = os.getenv("DATABASE_URL", "sqlite:///./starship.db")
    if not url.startswith("sqlite:///"):
        print("Only SQLite databases are supported.")
        return 1
    given = Path(url[len("sqlite:///"):])
    given = (BACKEND / given).resolve() if not given.is_absolute() else given
    if not given.exists():
        print(f"No database at {given}")
        return 1
    if args.dry_run:
        os.environ["DATABASE_URL"] = f"sqlite:///{_copy(given)}"
        print(f"Dry run on a temporary copy of {given}")
    else:
        print(f"Applying to {given}")

    from sqlmodel import Session
    from app import rooms
    from app.db import engine, init_db

    init_db()  # adds the new columns and tables (on the copy, for a dry run)
    with Session(engine) as session:
        seeded = rooms.seed(session)
        report = rooms.backfill(session, dry_run=args.dry_run)
    print(f"Rooms {'that would be ' if args.dry_run else ''}added: {', '.join(seeded['rooms_added']) or 'none'}; "
          f"crew {'that would be ' if args.dry_run else ''}seated: {seeded['crew_seated']}")
    print(rooms.format_report(report, args.dry_run))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
