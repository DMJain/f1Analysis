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
    """CREATE TABLE runs (
        id INTEGER PRIMARY KEY, season INTEGER NOT NULL, round INTEGER NOT NULL,
        version INTEGER NOT NULL, parent_run_id INTEGER REFERENCES runs(id),
        reason TEXT NOT NULL CHECK (reason IN ('new', 'partial', 'feedback')),
        status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'paused_offline', 'paused_limit', 'failed',
            'needs_review', 'published', 'superseded', 'cancelled')),
        doc_sha256 TEXT NOT NULL, numbers_sha256 TEXT NOT NULL, provider TEXT NOT NULL, model TEXT,
        created_at TEXT NOT NULL, error TEXT, cancel_requested INTEGER NOT NULL DEFAULT 0,
        FOREIGN KEY (season, round) REFERENCES rounds(season, round),
        UNIQUE (season, round, version)
    );
    CREATE TABLE step_outputs (
        run_id INTEGER NOT NULL REFERENCES runs(id), step TEXT NOT NULL, subject TEXT NOT NULL, input_hash TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
        output TEXT, error TEXT, attempts INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL,
        PRIMARY KEY (run_id, step, subject, input_hash)
    );""",
    """CREATE TABLE llm_calls (
        id INTEGER PRIMARY KEY, run_id INTEGER REFERENCES runs(id), agent TEXT NOT NULL, subject TEXT NOT NULL,
        provider TEXT NOT NULL, model TEXT NOT NULL, prompt_sha256 TEXT NOT NULL, started_at TEXT NOT NULL,
        duration_ms INTEGER NOT NULL, cost_usd REAL, raw_output TEXT NOT NULL, error TEXT
    );""",
    "ALTER TABLE runs ADD COLUMN data_confidence TEXT CHECK (data_confidence IN ('full', 'partial', 'thin'));",
    # Source gate (ticket 09). No FK to rounds on observations: the calendar may drop a round that has notes.
    """CREATE TABLE observations (
        season INTEGER NOT NULL, round INTEGER NOT NULL, text TEXT NOT NULL, updated_at TEXT NOT NULL,
        PRIMARY KEY (season, round)
    );
    CREATE TABLE fetch_log (
        id INTEGER PRIMARY KEY, run_id INTEGER REFERENCES runs(id), url TEXT NOT NULL, final_url TEXT NOT NULL,
        domain TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN ('allowed', 'refused', 'error')), reason TEXT,
        title TEXT, published TEXT, wire TEXT, fetched_at TEXT NOT NULL
    );
    CREATE TABLE findings (
        id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id), batch TEXT NOT NULL,
        origin TEXT NOT NULL CHECK (origin IN ('research', 'owner')), question TEXT, kind TEXT NOT NULL CHECK (kind IN ('fact', 'claim')),
        statement TEXT NOT NULL, subject TEXT, subject_country TEXT, tier INTEGER,
        status TEXT NOT NULL CHECK (status IN ('verified', 'unverified')), reasons TEXT NOT NULL, sources TEXT NOT NULL
    );""",
    # Ratings (ticket 08): one row per rated thing per run. kind driver: session qualifying|sprint|race|weekend;
    # team and race ratings (later tickets) use session 'race'. breakdown = the scoring engine's, notes = the judge's.
    """CREATE TABLE ratings (
        run_id INTEGER NOT NULL REFERENCES runs(id), kind TEXT NOT NULL CHECK (kind IN ('driver', 'team', 'race')),
        subject TEXT NOT NULL, session TEXT NOT NULL, name TEXT, team TEXT,
        status TEXT NOT NULL CHECK (status IN ('rated', 'NR', 'N/A')), score REAL, confidence TEXT,
        breakdown TEXT NOT NULL, notes TEXT NOT NULL, one_liner TEXT, paragraph TEXT,
        PRIMARY KEY (run_id, kind, subject, session)
    );""",
    # Research requests (ticket 10): one row per extra round a judge asked for; its findings share the batch.
    """CREATE TABLE research_requests (
        run_id INTEGER NOT NULL REFERENCES runs(id), batch TEXT NOT NULL, agent TEXT NOT NULL, subject TEXT NOT NULL,
        round INTEGER NOT NULL, questions TEXT NOT NULL, PRIMARY KEY (run_id, batch)
    );""",
    # Stewarding (ticket 12): one row per reviewed decision (record = the full review) and one bias log row per driver per verdict.
    """CREATE TABLE stewarding (
        run_id INTEGER NOT NULL REFERENCES runs(id), decision TEXT NOT NULL, season INTEGER NOT NULL, round INTEGER NOT NULL,
        verdict TEXT NOT NULL, record TEXT NOT NULL, PRIMARY KEY (run_id, decision)
    );
    CREATE TABLE bias_log (
        run_id INTEGER NOT NULL REFERENCES runs(id), decision TEXT NOT NULL, driver TEXT NOT NULL, team TEXT, nationality TEXT,
        verdict TEXT NOT NULL, PRIMARY KEY (run_id, decision, driver)
    );""",
    # Audit issues (ticket 16): the Auditor's issues, resolved by the fix pass or still open for the owner (new = found on the re-check).
    """CREATE TABLE audit_issues (
        run_id INTEGER NOT NULL REFERENCES runs(id), id INTEGER NOT NULL, agent TEXT NOT NULL, subject TEXT NOT NULL,
        field TEXT NOT NULL, control TEXT NOT NULL, problem TEXT NOT NULL, cites TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('open', 'resolved')), new INTEGER NOT NULL, PRIMARY KEY (run_id, id)
    );""",
    # Review actions (ticket 17). A partial re-run copies its parent's step outputs (copied_from = the parent run until the
    # replay reuses one); findings copied with them keep their F-number in ref. overrides: every owner action (override,
    # eye test, text edit), never deleted; old/new are JSON. A rating an action changed keeps the computed value in breakdown.review.
    """ALTER TABLE runs ADD COLUMN warning TEXT;
    ALTER TABLE step_outputs ADD COLUMN copied_from INTEGER REFERENCES runs(id);
    ALTER TABLE findings ADD COLUMN ref INTEGER;
    CREATE TABLE overrides (
        id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id), kind TEXT NOT NULL, subject TEXT NOT NULL, session TEXT NOT NULL,
        action TEXT NOT NULL CHECK (action IN ('override', 'eye_test', 'edit')), field TEXT NOT NULL,
        old TEXT, new TEXT NOT NULL, reason TEXT, carried_from INTEGER REFERENCES overrides(id), check_note TEXT, created_at TEXT NOT NULL
    );""",
    # Feedback and calibration notes (ticket 18), admin-only: never exported. feedback.run_id = the feedback re-run it made,
    # on_run_id = the run it was given on. A calibration note applies to runs after from_run_id; runs.calibration_notes = ids used (JSON).
    """ALTER TABLE runs ADD COLUMN calibration_notes TEXT;
    CREATE TABLE calibration_notes (
        id INTEGER PRIMARY KEY, text TEXT NOT NULL, agent TEXT NOT NULL, circuit TEXT, team TEXT, driver TEXT,
        active INTEGER NOT NULL DEFAULT 1, from_run_id INTEGER NOT NULL REFERENCES runs(id), created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE TABLE feedback (
        id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id), on_run_id INTEGER NOT NULL REFERENCES runs(id),
        kind TEXT NOT NULL, subject TEXT NOT NULL, session TEXT NOT NULL, field TEXT NOT NULL, text TEXT NOT NULL, fact INTEGER NOT NULL,
        calibration_note_id INTEGER REFERENCES calibration_notes(id), created_at TEXT NOT NULL
    );""",
    # AI roles from ai-roles.yaml (council-review ticket 01): each call logs its role, the command it ran (JSON argv) and the
    # CLI's startup time; each run records every role's command and model (JSON {role: {preset, model, effort, command}}).
    """ALTER TABLE llm_calls ADD COLUMN role TEXT;
    ALTER TABLE llm_calls ADD COLUMN command TEXT;
    ALTER TABLE llm_calls ADD COLUMN startup_ms INTEGER;
    ALTER TABLE runs ADD COLUMN roles TEXT;""",
    # Staged run (council-review ticket 03): each step (a stage's record too) keeps when its last attempt started, how long it
    # took, the stage it ran in and, for a stage's own record, its budget in seconds.
    """ALTER TABLE step_outputs ADD COLUMN started_at TEXT;
    ALTER TABLE step_outputs ADD COLUMN elapsed_ms INTEGER;
    ALTER TABLE step_outputs ADD COLUMN budget_s REAL;
    ALTER TABLE step_outputs ADD COLUMN stage TEXT;""",
    # Season dossier (council-review ticket 04): one row per season. dossier = the researched context (JSON, null until
    # built); status building|ready|failed with error for the last build; rounds = {round: entry} of rated rounds (JSON).
    """CREATE TABLE season_dossiers (
        season INTEGER PRIMARY KEY, dossier TEXT, status TEXT, error TEXT, rounds TEXT NOT NULL DEFAULT '{}'
    );""",
    # Chair (council-review ticket 08): the round's headline and the race's integrity flag (null: none) go with the run.
    """ALTER TABLE runs ADD COLUMN headline TEXT;
    ALTER TABLE runs ADD COLUMN integrity_flag TEXT;""",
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
