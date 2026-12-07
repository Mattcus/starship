#!/bin/zsh
# Put STARSHIP back to an earlier backup. Nothing is deleted: the database as it is now is kept first.
#   restore.sh              list the backups (on the Mac, in iCloud Drive, on any backup drive), newest first
#   restore.sh 3            restore number 3 from that list
#   restore.sh <file>       restore a file, e.g. one AirDropped from the iPhone (.db or .db.gz)
# It stops the server, checks the backup, swaps it in, and starts the server again.
set -u

BACKEND_DIR="$(cd -- "$(dirname -- "$0")/.." && pwd)"
PYTHON="$BACKEND_DIR/.venv/bin/python"
SERVICE="$BACKEND_DIR/scripts/service.sh"
STAMP="$(date '+%Y%m%d-%H%M%S')"

# The live database, worked out the same way the server does (backend/.env's DATABASE_URL, else backend/starship.db).
LIVE="$(cd "$BACKEND_DIR" && "$PYTHON" -c '
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(".env"))
from app.db import engine
print(engine.url.database or "")')"
[[ -n "$LIVE" && "$LIVE" != ":memory:" ]] || { print "Couldn't find the live database."; exit 1; }

list_backups() {
  (cd "$BACKEND_DIR" && "$PYTHON" -c '
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(".env"))
from app import backups
found = [*backups.snapshots()]
for _name, root in backups.places():
    found += sorted((root / backups.FOLDER).glob("starship-*.db.gz"))
found.sort(key=lambda p: p.name.split("-", 1)[1], reverse=True)
print("\n".join(str(p) for p in found))')
}

backups=("${(@f)$(list_backups)}")

if [[ $# -eq 0 ]]; then
  [[ -n "${backups[1]:-}" ]] || { print "No backups found yet."; exit 0; }
  print "Backups, newest first (restore one with: $0 <number>):"
  for i in {1..${#backups}}; do
    print "  $i. ${backups[$i]#$HOME/}"
  done
  exit 0
fi

if [[ "$1" == <-> ]]; then
  CHOSEN="${backups[$1]:-}"
  [[ -n "$CHOSEN" ]] || { print "There's no number $1 in the list."; exit 1; }
else
  CHOSEN="$1"
fi
[[ -f "$CHOSEN" ]] || { print "Can't find $CHOSEN"; exit 1; }

# Unpack and check it before touching anything.
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
if [[ "$CHOSEN" == *.gz ]]; then gunzip -c "$CHOSEN" > "$WORK/restore.db"; else cp "$CHOSEN" "$WORK/restore.db"; fi
CHECK="$(sqlite3 "$WORK/restore.db" 'PRAGMA integrity_check;' 2>&1)"
[[ "$CHECK" == "ok" ]] || { print "That file isn't a working Starship backup, so nothing was changed."; exit 1; }

print "Restore from: $CHOSEN"
print "This replaces the live database. The current one is kept as backups/before-restore-$STAMP.db."
read "answer?Type yes to go ahead: "
[[ "$answer" == "yes" ]] || { print "Nothing changed."; exit 0; }

"$SERVICE" stop
mkdir -p "$BACKEND_DIR/backups"
for suffix in "" "-wal" "-shm"; do
  [[ -f "$LIVE$suffix" ]] && mv "$LIVE$suffix" "$BACKEND_DIR/backups/before-restore-$STAMP.db$suffix"
done
cp "$WORK/restore.db" "$LIVE"
print "Restored. Starting STARSHIP again (it adds any newer columns by itself)."
"$SERVICE" start
