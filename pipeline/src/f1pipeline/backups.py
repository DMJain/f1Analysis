"""Database backups: SQLite's online backup into the folder set in Settings, on every publish and once a day. Keeps 30.

A failed backup (folder missing, OneDrive offline) never fails the publish: it is recorded as a warning and retried by
the next publish or the daily check, which runs hourly while the admin is up.
"""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from f1pipeline import storage

FOLDER_KEY, LAST_KEY, ERROR_KEY = "backup_folder", "backup_last", "backup_error"
KEEP = 30
DAY = 24 * 3600


def status(conn) -> dict:
    return {"folder": storage.get_setting(conn, FOLDER_KEY) or "", "last": storage.get_setting(conn, LAST_KEY),
            "error": storage.get_setting(conn, ERROR_KEY) or None}


def backup(config) -> str | None:
    """Back the database up now. Returns a warning when it could not, else None. No folder set: nothing to do."""
    with storage.connect(config.db_path) as conn:
        folder = storage.get_setting(conn, FOLDER_KEY)
    if not folder:
        return None
    now = datetime.fromtimestamp(config.clock(), UTC)
    try:
        folder = Path(folder)
        if not folder.is_dir():  # don't create it: a missing folder is usually an offline drive, not a typo to paper over
            raise OSError(f"backup folder {folder} is missing")
        target = folder / f"f1-{now:%Y%m%dT%H%M%S%f}.sqlite3"
        with storage.connect(config.db_path) as src, storage.connect(target) as dst:
            src.backup(dst)
        for old in sorted(folder.glob("f1-*.sqlite3"))[:-KEEP]:
            old.unlink()
        warning = None
    except (OSError, sqlite3.Error) as exc:
        warning = f"backup failed, retried next time: {exc}"
    with storage.connect(config.db_path) as conn:
        if warning is None:
            storage.set_setting(conn, LAST_KEY, now.isoformat())
        storage.set_setting(conn, ERROR_KEY, warning or "")
    return warning


def daily(config) -> str | None:
    """Back up if the last good backup is a day old (or there is none)."""
    with storage.connect(config.db_path) as conn:
        last = storage.get_setting(conn, LAST_KEY)
    if last and config.clock() - datetime.fromisoformat(last).timestamp() < DAY:
        return None
    return backup(config)
