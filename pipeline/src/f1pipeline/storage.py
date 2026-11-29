"""Local SQLite storage with versioned migrations (tracked in PRAGMA user_version)."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# Append new migrations; never edit or reorder applied ones. Index + 1 is the schema version.
MIGRATIONS = [
    "CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);",
    """CREATE TABLE rounds (
        season INTEGER NOT NULL, round INTEGER NOT NULL, name TEXT NOT NULL, date TEXT NOT NULL, time TEXT,
        circuit_id TEXT NOT NULL, circuit_name TEXT NOT NULL, locality TEXT, country TEXT,
        sprint TEXT CHECK (sprint IN ('sprint_qualifying', 'sprint_shootout')),
        PRIMARY KEY (season, round)
    );""",
]


@contextmanager
def connect(path: Path) -> Iterator[sqlite3.Connection]:
    """Open, commit on success, always close (Windows keeps open files locked)."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def migrate(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        for number, sql in enumerate(MIGRATIONS[version:], start=version + 1):
            conn.executescript(f"BEGIN; {sql} PRAGMA user_version = {number}; COMMIT;")


def get_setting(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
