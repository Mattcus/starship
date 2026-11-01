#!/bin/zsh
# Run a private preview of STARSHIP against a copy of the live database.
# No scheduler, push notifications, Claude calls, or iCloud writes.
set -eu
BACKEND_DIR="$(cd -- "$(dirname -- "$0")/.." && pwd)"
mkdir -p "$BACKEND_DIR/preview"
sqlite3 "$BACKEND_DIR/starship.db" ".backup '$BACKEND_DIR/preview/starship-preview.db'"
cd "$BACKEND_DIR"
export STARSHIP_PREVIEW=true APP_PASSWORD="" COOKIE_HTTPS_ONLY=false
export DATABASE_URL="sqlite:///$BACKEND_DIR/preview/starship-preview.db"
exec "$BACKEND_DIR/.venv/bin/python" -m uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8090}"
