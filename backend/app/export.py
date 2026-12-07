"""Export everything as JSON for the iPhone app (catch-up slice C).

Every table in the database, row by row, so Marcus has his data in a plain file he can keep anywhere.
No secrets: device tokens, push subscriptions, key material and anything that looks like a password,
token or key are left out, and query strings are cut from web addresses (they can carry keys).
"""
import base64
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import inspect, text
from sqlmodel import Session

VERSION = 1
SKIP_TABLES = {"pushsubscription", "alembic_version"}
SKIP_COLUMNS = {
    "device": {"token_hash"},
    "notificationsettings": {"capture_token_hash", "widget_token_hash", "vapid_private_key", "vapid_public_key"},
    # A published calendar address is itself the key to that calendar.
    "calendarevent": {"calendar_url"},
}
SECRET = re.compile(r"(token(?!s$)|secret|password|passwd|private|api_?key|credential|_hash$|^hash$|cookie|session_id)", re.I)
# Counted tokens (input_tokens, output_tokens) and content hashes are fine; these keep them in.
NOT_SECRET = re.compile(r"^(input_tokens|output_tokens|max_\w*_tokens|content_hash|source_content_hash|last_content_hash)$")


def _secret(table: str, column: str) -> bool:
    if column in SKIP_COLUMNS.get(table, set()):
        return True
    return bool(SECRET.search(column)) and not NOT_SECRET.match(column)


def _value(column: str, value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"base64": base64.b64encode(bytes(value)).decode()}
    if isinstance(value, str) and column.endswith("url") and "?" in value:
        parts = urlsplit(value)
        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    return value


def everything(session: Session) -> dict:
    connection = session.connection()
    names = sorted(name for name in inspect(connection).get_table_names()
                   if name not in SKIP_TABLES and not name.startswith("sqlite_"))
    tables, left_out = {}, {}
    for name in names:
        columns = [c["name"] for c in inspect(connection).get_columns(name)]
        kept = [c for c in columns if not _secret(name, c)]
        dropped = [c for c in columns if c not in kept]
        if dropped:
            left_out[name] = dropped
        if not kept:
            continue
        quoted = ", ".join(f'"{c}"' for c in kept)
        rows = connection.execute(text(f'SELECT {quoted} FROM "{name}"')).all()
        tables[name] = [{c: _value(c, v) for c, v in zip(kept, row)} for row in rows]
    return {
        "starship_export": VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "Everything in the ship, one list per table. Tokens, keys and push subscriptions are left out.",
        "left_out": {"tables": sorted(SKIP_TABLES), "columns": left_out},
        "counts": {name: len(rows) for name, rows in tables.items()},
        "tables": tables,
    }
