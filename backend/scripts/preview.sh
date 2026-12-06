#!/bin/zsh
# Run a private preview of STARSHIP against a copy of the live database.
# No scheduler, push notifications, Claude calls, or iCloud writes.
# From a development clone, set STARSHIP_SOURCE_DB to a snapshot of the live database (read only), e.g.
#   sqlite3 "file:$HOME/Documents/FLAMMINGTON STARSHIP/backend/starship.db?mode=ro" ".backup backend/preview/live-snapshot.db"
set -eu
BACKEND_DIR="$(cd -- "$(dirname -- "$0")/.." && pwd)"
SOURCE_DB="${STARSHIP_SOURCE_DB:-$BACKEND_DIR/starship.db}"
mkdir -p "$BACKEND_DIR/preview"
sqlite3 "file:$SOURCE_DB?mode=ro" ".backup '$BACKEND_DIR/preview/starship-preview.db'"
cd "$BACKEND_DIR"
export STARSHIP_PREVIEW=true APP_PASSWORD="" COOKIE_HTTPS_ONLY=false
export DATABASE_URL="sqlite:///$BACKEND_DIR/preview/starship-preview.db"
export STARSHIP_MEDIA_DIR="$BACKEND_DIR/preview/media"
exec "$BACKEND_DIR/.venv/bin/python" -m uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8090}"
