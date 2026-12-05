"""SQLite database initialization and connection management."""

from __future__ import annotations

import os
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path
from typing import Iterator


def default_data_dir() -> Path:
    """Return the platform-specific NOTCH data directory."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "NOTCH"
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "NOTCH"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "notch"


def default_db_path() -> Path:
    return default_data_dir() / "notch.db"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class Database:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else default_db_path()
        if str(self.path) == ":memory:":
            raise ValueError("NOTCH requires a file-backed database; use a temporary database file for tests.")

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.path), timeout=5.0, factory=_ClosingConnection)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        try:
            conn.execute("BEGIN")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        """Apply missing migrations atomically without replacing existing data."""
        conn = self.connect()
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
            applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
            if any(version > 2 for version in applied):
                raise RuntimeError("This database was created by a newer NOTCH version. Update NOTCH before using it.")
            for version in (1, 2):
                if version in applied:
                    continue
                migration = files("notch.db.migrations").joinpath(f"{version:03d}_" + ("initial.sql" if version == 1 else "hierarchy.sql")).read_text(encoding="utf-8")
                try:
                    conn.executescript("BEGIN IMMEDIATE;\n" + migration + f"\nINSERT INTO schema_migrations(version, applied_at) VALUES ({version}, '{utc_now()}');\nCOMMIT;")
                except sqlite3.Error as exc:
                    conn.rollback()
                    if "fts5" in str(exc).lower():
                        raise RuntimeError("This Python SQLite build does not include FTS5; install Python with SQLite FTS5 support.") from exc
                    raise
            conn.execute("PRAGMA journal_mode = WAL")
        finally:
            conn.close()


def get_database(path: str | Path | None = None) -> Database:
    db = Database(path)
    db.initialize()
    return db


class _ClosingConnection(sqlite3.Connection):
    """Connection context managers should release the file handle on exit."""

    def __exit__(self, exc_type, exc, traceback):
        try:
            return super().__exit__(exc_type, exc, traceback)
        finally:
            self.close()
