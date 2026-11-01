"""SQLite engine and schema initialization."""
import os
from pathlib import Path

from sqlalchemy import inspect
from sqlmodel import SQLModel, create_engine

_BACKEND_DIR = Path(__file__).resolve().parents[1]


def _database_url() -> str:
    """Anchor the default SQLite file to backend/, wherever the server is started."""
    url = os.getenv("DATABASE_URL", "sqlite:///./starship.db")
    prefix = "sqlite:///./"
    if url.startswith(prefix):
        return f"sqlite:///{_BACKEND_DIR / url[len(prefix):]}"
    return url


DATABASE_URL = _database_url()
connect_args = {"check_same_thread": False, "timeout": 30} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)


def _sql_default(column) -> str | None:
    default = column.default.arg if column.default is not None and not callable(column.default.arg) else None
    if default is None:
        return None
    if isinstance(default, bool):
        return "1" if default else "0"
    if isinstance(default, (int, float)):
        return str(default)
    return "'" + str(default).replace("'", "''") + "'"


def add_missing_columns() -> list[str]:
    """Add columns introduced after a local database was created.

    create_all() creates new tables but never alters existing ones. Every
    Starship schema change is additive, so a missing column is added with its
    model default (or as nullable) and existing rows keep their data.
    """
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    added = []
    with engine.begin() as connection:
        for table in SQLModel.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            present = {column["name"] for column in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in present:
                    continue
                column_type = column.type.compile(dialect=engine.dialect)
                default = _sql_default(column)
                clause = f" NOT NULL DEFAULT {default}" if default is not None and not column.nullable else (f" DEFAULT {default}" if default is not None else "")
                # exec_driver_sql: JSON defaults contain colons that text() would parse as binds.
                connection.exec_driver_sql(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {column_type}{clause}')
                added.append(f"{table.name}.{column.name}")
            for index in table.indexes:
                index.create(connection, checkfirst=True)
    return added


def init_db() -> None:
    from . import models  # noqa: F401  (register every table before create_all)
    SQLModel.metadata.create_all(engine)
    add_missing_columns()
