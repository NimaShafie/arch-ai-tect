# server/db.py
from __future__ import annotations

import os, pathlib, sqlite3
from typing import Optional

from sqlmodel import SQLModel, create_engine, Session

# ---------------------------------------------------------------------------
# Database engine selection.
#
# Priority:
#   1. DATABASE_URL  — any SQLAlchemy URL (postgresql://, mysql://, sqlite://).
#                      Use this for Postgres/MySQL or a non-default SQLite path.
#   2. AW_DB_PATH    — legacy SQLite file path (backward compatible default).
#
# This keeps existing single-file SQLite deployments working untouched while
# allowing a managed database to be used by setting one environment variable.
# ---------------------------------------------------------------------------
DEFAULT_DB = os.path.join("data", "aw.sqlite")
DB_PATH = os.environ.get("AW_DB_PATH", DEFAULT_DB)

_env_database_url = os.environ.get("DATABASE_URL", "").strip()
if _env_database_url:
    DATABASE_URL = _env_database_url
else:
    DATABASE_URL = f"sqlite:///{DB_PATH}"

_IS_SQLITE = DATABASE_URL.startswith("sqlite")

# SQLite needs check_same_thread=False for FastAPI's threadpool; other drivers
# manage their own connection pools and reject that argument.
_connect_args = {"check_same_thread": False} if _IS_SQLITE else {}

if _IS_SQLITE:
    # Ensure the parent directory for the SQLite file exists.
    pathlib.Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    connect_args=_connect_args,
    # Recycle stale connections — important for long-lived server DBs.
    pool_pre_ping=not _IS_SQLITE,
)


def get_session() -> Session:
    return Session(engine)


def _sqlite_has_column(conn: sqlite3.Connection, table: str, col: str) -> bool:
    cur = conn.execute(f'PRAGMA table_info("{table}")')
    for _cid, name, _type, _notnull, _dflt, _pk in cur.fetchall():
        if name == col:
            return True
    return False


def _migrate_v1_add_user_id():
    """
    Add nullable 'user_id' column to 'project' if missing (backward compatibility).

    This migration is SQLite-specific (uses the sqlite3 driver directly). On
    other databases the column is created correctly by create_all() on fresh
    installs; established non-SQLite deployments should manage schema changes
    with a proper migration tool (e.g. Alembic).
    """
    raw = sqlite3.connect(DB_PATH)
    try:
        if not _sqlite_has_column(raw, "project", "user_id"):
            raw.execute('ALTER TABLE "project" ADD COLUMN "user_id" INTEGER NULL;')
            raw.commit()
    finally:
        raw.close()


def init_db():
    # Import models to register tables
    from .models import Project, Artifact, Setting, User  # noqa
    SQLModel.metadata.create_all(engine)

    # Lightweight, idempotent migrations — only meaningful for the SQLite file.
    if _IS_SQLITE:
        _migrate_v1_add_user_id()
