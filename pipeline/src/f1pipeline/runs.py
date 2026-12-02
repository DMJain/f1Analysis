"""Runs, the persistent run queue, and the workflow runner.

A run is one versioned pass of the workflow over a round. Rows are never deleted or overwritten:
running a round again creates the next version. The queue is the queued/running runs in id order,
and one worker thread runs them one at a time.
"""

import hashlib
import json
import sqlite3
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime

import httpx

from f1pipeline import audit, benchmark, bundle, calendar, compute, datasheet, drivers, events, feedback, incidents, llm, race, research, review, roles, stewards, storage, teams
from f1pipeline.framework import load_framework

ACTIVE = ("queued", "running", "paused_offline", "paused_limit")  # a round in one of these isn't queued again
RESUMABLE = ("paused_offline", "paused_limit", "failed", "cancelled")
RERUNNABLE = ("needs_review", "published", "superseded")  # a finished run a partial or feedback re-run starts from
QUEUE_PAUSED_KEY = "queue_paused"
LIMIT_KEY = "queue_paused_limit"  # set with the queue pause when a usage limit stopped it


class Stopped(Exception):
    """Raised between calls when the run was cancelled or the queue paused."""


def _now(config) -> str:
    return datetime.fromtimestamp(config.clock(), UTC).isoformat()


def queue_rounds(config, conn: sqlite3.Connection, rounds: list[tuple[int, int]]) -> list[int]:
    """Create a queued run per round, in calendar order. Rounds already active are skipped."""
    fw = load_framework(config.doc_path, config.numbers_path)
    now = datetime.fromtimestamp(config.clock(), UTC)
    created = []
    for season, rnd in sorted(set(rounds)):
        row = conn.execute("SELECT * FROM rounds WHERE season = ? AND round = ?", (season, rnd)).fetchone()
        if row is None or not calendar.finished(dict(row), now):
            raise ValueError(f"round {season}/{rnd} is not a finished round in the calendar")
        if conn.execute(f"SELECT 1 FROM runs WHERE season = ? AND round = ? AND status IN {ACTIVE}", (season, rnd)).fetchone():
            continue
        last = conn.execute("SELECT id, version FROM runs WHERE season = ? AND round = ? ORDER BY version DESC LIMIT 1", (season, rnd)).fetchone()
        cur = conn.execute(
            "INSERT INTO runs (season, round, version, parent_run_id, reason, status, doc_sha256, numbers_sha256, provider, model, roles, created_at)"
            " VALUES (?, ?, ?, ?, 'new', 'queued', ?, ?, ?, ?, ?, ?)",
            (season, rnd, last["version"] + 1 if last else 1, last["id"] if last else None, fw.doc_sha256, fw.numbers_sha256,
             *_roles_used(config), _now(config)),
        )
        created.append(cur.lastrowid)
    return created


class Refused(Exception):
    """A review action or re-run the run can't take; status: the HTTP status the API answers with."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def affected(target: tuple[str, str] | None) -> tuple[str, list]:
    """SQL condition on step_outputs: what re-running target redoes ("driver"|"team"|"step", name); None redoes nothing.

    A driver's or team's judge, scoring and writer calls and their research batches, or every call of one step. What
    depends on them re-runs on its own: its input hash no longer matches the copied output."""
    if target is None:
        return "0", []
    kind, name = target
    if kind == "driver":
        return "(subject = ? OR subject LIKE ? OR subject LIKE ?)", [name, f"{name}:%", f"%:{name}:%"]
    if kind == "team":
        return "(subject = ? OR subject LIKE ?)", [f"team:{name}", f"%:team:{name}:%"]
    return "(step = ? OR (step IN ('researcher', 'findings') AND subject LIKE ?))", [name, f"{name}:%"]


def rerun(config, conn: sqlite3.Connection, run_id: int, target: tuple[str, str] | None, reason: str = "partial") -> dict:
    """Queue a new version of run_id's round that copies every output except the target's (spec: Workflow, partial re-runs).

    The worker replays the workflow on it: copied outputs are reused, the rest re-run. Returns the new run."""
    parent = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if parent["status"] not in RERUNNABLE:
        raise Refused(409, f"run {run_id} is {parent['status']}; only a finished run ({', '.join(RERUNNABLE)}) re-runs")
    if conn.execute(f"SELECT 1 FROM runs WHERE season = ? AND round = ? AND status IN {ACTIVE}", (parent["season"], parent["round"])).fetchone():
        raise Refused(409, f"round {parent['season']}/{parent['round']} already has a run in the queue")
    where, args = affected(target)
    if target and not conn.execute(f"SELECT 1 FROM step_outputs WHERE run_id = ? AND {where}", (run_id, *args)).fetchone():
        raise Refused(422, f"run {run_id} has no {target[0]} {target[1]!r}")
    fw = load_framework(config.doc_path, config.numbers_path)
    mixed = (fw.doc_sha256, fw.numbers_sha256) != (parent["doc_sha256"], parent["numbers_sha256"])
    warning = f"framework changed since v{parent['version']}: this run mixes two framework versions (copied outputs used the old one)" if mixed else None
    version = conn.execute("SELECT MAX(version) FROM runs WHERE season = ? AND round = ?", (parent["season"], parent["round"])).fetchone()[0]
    new = conn.execute(
        "INSERT INTO runs (season, round, version, parent_run_id, reason, status, doc_sha256, numbers_sha256, provider, model, roles, created_at, warning)"
        " VALUES (?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?, ?, ?, ?)",
        (parent["season"], parent["round"], version + 1, run_id, reason, fw.doc_sha256, fw.numbers_sha256,
         *_roles_used(config), _now(config), warning),
    ).lastrowid
    conn.execute("INSERT INTO step_outputs (run_id, step, subject, input_hash, status, output, attempts, updated_at, copied_from)"
                 " SELECT ?, step, subject, input_hash, status, output, 0, updated_at, run_id FROM step_outputs"
                 f" WHERE run_id = ? AND status = 'succeeded' AND NOT {where}", (new, run_id, *args))
    conn.execute("INSERT INTO fetch_log (run_id, url, final_url, domain, status, reason, title, published, wire, fetched_at)"
                 " SELECT ?, url, final_url, domain, status, reason, title, published, wire, fetched_at FROM fetch_log WHERE run_id = ? ORDER BY id",
                 (new, run_id))
    return get_run(conn, new)


def _roles_used(config) -> tuple[str, str, str]:
    """(provider, model, roles JSON) a new run records: the command and model of every role (spec story 79); provider and
    model are the council member's, for the older columns."""
    used = {n: {k: roles.describe(r)[k] for k in ("preset", "model", "effort", "command")} for n, r in roles.load(config.roles_path).items()}
    return used["council_member"]["preset"], used["council_member"]["model"], json.dumps(used)


def get_run(conn: sqlite3.Connection, run_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        return None
    steps = conn.execute(
        "SELECT step, subject, status, attempts, error, updated_at FROM step_outputs WHERE run_id = ? ORDER BY rowid", (run_id,)
    ).fetchall()
    return {**dict(row), "cancel_requested": bool(row["cancel_requested"]), "calibration_notes": json.loads(row["calibration_notes"] or "[]"),
            "roles": json.loads(row["roles"] or "{}"), "steps": [dict(s) for s in steps]}


def snapshot(conn: sqlite3.Connection) -> dict:
    """What the run monitor shows: the queue in order, plus stopped runs that can be resumed."""
    if not conn.in_transaction:
        conn.execute("BEGIN")  # one consistent read: the worker may change a run between these queries
    ids = lambda where: [r["id"] for r in conn.execute(f"SELECT id FROM runs WHERE status IN {where} ORDER BY id")]
    return {
        "paused": storage.get_setting(conn, QUEUE_PAUSED_KEY) == "1",
        "queue": [get_run(conn, i) for i in ids(("queued", "running"))],
        "stopped": [get_run(conn, i) for i in ids(RESUMABLE)],
    }


def latest_by_round(conn: sqlite3.Connection, season: int) -> dict[int, dict]:
    rows = conn.execute(
        "SELECT id, round, version, status, (SELECT COUNT(*) FROM audit_issues a WHERE a.run_id = runs.id AND a.status = 'open') AS audit_open"
        " FROM runs WHERE season = ? AND id IN (SELECT MAX(id) FROM runs GROUP BY season, round)", (season,)
    )
    return {r["round"]: {"id": r["id"], "version": r["version"], "status": r["status"], "audit_open": r["audit_open"]} for r in rows}


def cancel(conn: sqlite3.Connection, run_id: int) -> None:
    """A queued run leaves the queue now; a running one stops now: its in-flight agent calls are killed and redone on resume."""
    conn.execute("UPDATE runs SET status = 'cancelled' WHERE id = ? AND status = 'queued'", (run_id,))
    if conn.execute("UPDATE runs SET cancel_requested = 1 WHERE id = ? AND status = 'running'", (run_id,)).rowcount:
        conn.commit()  # the worker must see the request before its killed calls unwind
        llm.interrupt(run_id)


def resume_queue(conn: sqlite3.Connection) -> None:
    """Unpause; runs paused by a usage limit carry on from their last saved step."""
    storage.set_setting(conn, QUEUE_PAUSED_KEY, "0")
    if storage.get_setting(conn, LIMIT_KEY):
        storage.set_setting(conn, LIMIT_KEY, "")
        conn.execute("UPDATE runs SET status = 'queued', error = NULL WHERE status = 'paused_limit'")


def resume(conn: sqlite3.Connection, run_id: int) -> bool:
    """Back into the queue at its original place; succeeded steps are not redone, so this also retries a failed step."""
    cur = conn.execute(f"UPDATE runs SET status = 'queued', error = NULL, cancel_requested = 0 WHERE id = ? AND status IN {RESUMABLE}", (run_id,))
    return cur.rowcount == 1


def bundle_of(conn: sqlite3.Connection, run_id: int) -> dict | None:
    row = conn.execute("SELECT output FROM step_outputs WHERE run_id = ? AND step = 'fetch' AND subject = 'bundle' AND status = 'succeeded'", (run_id,)).fetchone()
    return json.loads(row["output"]) if row else None


def sheet_of(conn: sqlite3.Connection, run_id: int) -> dict | None:
    row = conn.execute("SELECT output FROM step_outputs WHERE run_id = ? AND step = 'data_sheet' AND subject = 'round' AND status = 'succeeded'", (run_id,)).fetchone()
    return json.loads(row["output"]) if row else None


def data_of(conn: sqlite3.Connection, run_id: int) -> dict | None:
    row = conn.execute("SELECT output FROM step_outputs WHERE run_id = ? AND step = 'compute' AND subject = 'data' AND status = 'succeeded'", (run_id,)).fetchone()
    return json.loads(row["output"]) if row else None


class RunContext:
    """Handed to workflow steps. ctx.step saves every output keyed by (run, step, subject, input hash)."""

    def __init__(self, config, run: dict):
        self.config = config
        self.run_id, self.season, self.round = run["id"], run["season"], run["round"]
        self.framework = load_framework(config.doc_path, config.numbers_path)  # one snapshot for the whole run
        self.fixes: dict[tuple[str, str], list[dict]] = {}  # (agent, subject) -> Auditor issues, set during the fix pass
        with storage.connect(config.db_path) as conn:
            self.feedback = feedback.history(conn, self.run_id)  # the owner's feedback on this version and the re-runs before it
            circuit = conn.execute("SELECT circuit_id FROM rounds WHERE season = ? AND round = ?", (self.season, self.round)).fetchone()
            self.notes = feedback.applicable(conn, self.run_id, circuit and circuit[0])
        self.facts = [f["text"] for f in self.feedback if f["fact"]]  # feedback on a fact: research checks it, like an owner observation
        self.notes_used: set[int] = set()

    def step(self, step: str, subject: str, inputs, call: Callable[[], object], on_copy: Callable | None = None):
        """on_copy(conn, source_run_id) runs when this output was copied from a parent run and is first reused, so rows the
        step writes besides its output (findings) are copied at the same point of the workflow."""
        key = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        where = (self.run_id, step, subject, key)
        with storage.connect(self.config.db_path) as conn:
            row = conn.execute("SELECT status, output, copied_from FROM step_outputs WHERE run_id = ? AND step = ? AND subject = ? AND input_hash = ?",
                               where).fetchone()
            if row and row["status"] == "succeeded":
                if row["copied_from"] is not None:
                    if on_copy:
                        on_copy(conn, row["copied_from"])
                    conn.execute("UPDATE step_outputs SET copied_from = NULL WHERE run_id = ? AND step = ? AND subject = ? AND input_hash = ?", where)
                return json.loads(row["output"])
            run = conn.execute("SELECT cancel_requested FROM runs WHERE id = ?", (self.run_id,)).fetchone()
            if run["cancel_requested"] or storage.get_setting(conn, QUEUE_PAUSED_KEY) == "1":
                raise Stopped()
            conn.execute(
                "INSERT INTO step_outputs (run_id, step, subject, input_hash, status, attempts, updated_at) VALUES (?, ?, ?, ?, 'running', 1, ?)"
                " ON CONFLICT DO UPDATE SET status = 'running', error = NULL, attempts = attempts + 1, updated_at = excluded.updated_at",
                (*where, _now(self.config)),
            )
        try:
            output = call()
        except llm.Interrupted:
            self._save(where, "failed", None, "interrupted: the run was cancelled")  # a failed step is redone on resume
            raise Stopped()
        except Exception as exc:
            self._save(where, "failed", None, f"{type(exc).__name__}: {exc}")
            raise
        self._save(where, "succeeded", json.dumps(output), None)
        return output

    def agent(self, agent: "llm.Agent", subject: str, inputs):
        """One agent call as a step. A usage limit pauses the whole queue, so parallel calls stop too.

        In the fix pass a call the Auditor flagged gets its issues in the input, so only it (and what depends on it) is redone."""
        if issues := self.fixes.get((agent.name, subject)):
            agent, inputs = replace(agent, prompt=agent.prompt + audit.FIX_NOTE), {**inputs, "audit_issues": issues}
        if notes := [n for n in self.notes if feedback.matches(n, agent.name, subject, inputs)]:
            self.notes_used.update(n["id"] for n in notes)
            agent, inputs = replace(agent, prompt=agent.prompt + feedback.CALIBRATION_NOTE), {**inputs, "calibration_notes": [{"id": n["id"], "note": n["text"]} for n in notes]}
        if owner := [f["text"] for f in self.feedback if feedback.behind(f, agent.name, subject)]:
            agent, inputs = replace(agent, prompt=agent.prompt + feedback.FEEDBACK_NOTE), {**inputs, "owner_feedback": owner}

        def call():
            try:
                return llm.call(self.config, agent, subject, inputs, self.run_id)
            except llm.UsageLimit as exc:
                with storage.connect(self.config.db_path) as conn:
                    storage.set_setting(conn, QUEUE_PAUSED_KEY, "1")
                    storage.set_setting(conn, LIMIT_KEY, str(exc))
                raise

        return self.step(agent.name, subject, inputs, call)

    def _save(self, where, status, output, error):
        with storage.connect(self.config.db_path) as conn:
            conn.execute(
                "UPDATE step_outputs SET status = ?, output = ?, error = ?, updated_at = ? WHERE run_id = ? AND step = ? AND subject = ? AND input_hash = ?",
                (status, output, error, _now(self.config), *where),
            )


def workflow(ctx: RunContext, fetcher, fastf1) -> None:
    """The fixed step order (spec: Workflow). Later steps read only the bundle; add them here as they are built."""
    b = bundle.fetch(ctx, fetcher, fastf1)
    data = compute.compute(ctx, b, ctx.framework.numbers)
    datasheet.stage(ctx, b, data, ctx.framework.numbers)
    research.initial(ctx, b)
    log = events.run(ctx, b, data)  # context card fields and neutralised events
    inc = incidents.run(ctx, b, data, log)  # classified passes, battles, rated incidents
    rev = stewards.run(ctx, b, data, log, inc)  # after the incidents are rated: the verdicts never anchor them
    bench = benchmark.run(ctx, b, data, log)  # Ceilings and ideal decisions, each decision point without hindsight
    inc = ctx.step("missed_opportunities", "round", {"incidents": inc, "benchmark": bench}, lambda: incidents.confirm_missed(inc, bench))

    def rate():  # steps 8-11, run again by the fix pass
        with ThreadPoolExecutor(2) as pool:  # step 8: driver and team judges in parallel (each then scores and writes its own)
            for f in [pool.submit(drivers.rate, ctx, b, data, log, inc, bench, rev=rev), pool.submit(teams.rate, ctx, b, data, log, inc, bench)]:
                f.result()
        race.rate(ctx, b, data, log, inc)  # step 9: the race judge, then its score and the story (it reads the driver and team ratings)

    rate()
    audit.run(ctx, rate)  # steps 12-13: the Auditor and one fix pass
    review.finish(ctx)  # keep last: drops copied outputs this version no longer uses, carries the owner's actions forward


class Worker:
    """One background thread draining the queue, one run at a time."""

    def __init__(self, config, fetcher, fastf1):
        self.config, self.fetcher, self.fastf1 = config, fetcher, fastf1
        self.wake = threading.Event()
        self.stopping = False
        self.thread = threading.Thread(target=self._loop, daemon=True, name="run-queue")

    def start(self) -> None:
        with storage.connect(self.config.db_path) as conn:
            # A run left 'running' was interrupted by a restart; it resumes from its last saved step.
            conn.execute("UPDATE runs SET status = 'queued' WHERE status = 'running'")
        self.thread.start()
        self.wake.set()

    def stop(self) -> None:
        self.stopping = True
        self.wake.set()
        self.thread.join(timeout=10)

    def _loop(self) -> None:
        while not self.stopping:
            self.wake.wait()
            self.wake.clear()
            while not self.stopping and (run := self._next()):
                self._process(run)

    def _next(self) -> dict | None:
        with storage.connect(self.config.db_path) as conn:
            if storage.get_setting(conn, QUEUE_PAUSED_KEY) == "1":
                return None
            row = conn.execute("SELECT * FROM runs WHERE status = 'queued' ORDER BY id LIMIT 1").fetchone()
            if row:
                conn.execute("UPDATE runs SET status = 'running' WHERE id = ?", (row["id"],))
            return dict(row) if row else None

    def _process(self, run: dict) -> None:
        error = None
        llm.clear_interrupt(run["id"])  # a resumed run may run agents again
        try:
            workflow(RunContext(self.config, run), self.fetcher, self.fastf1)
            status = "needs_review"
        except Stopped:
            status = None  # decided below: cancelled, or back to queued when the queue was paused
        except llm.UsageLimit as exc:
            status, error = "paused_limit", str(exc)
        except (httpx.TransportError, llm.Offline) as exc:
            status, error = "paused_offline", str(exc)
        except Exception as exc:
            status, error = "failed", f"{type(exc).__name__}: {exc}"
        with storage.connect(self.config.db_path) as conn:
            if status is None:
                cancelled = conn.execute("SELECT cancel_requested FROM runs WHERE id = ?", (run["id"],)).fetchone()[0]
                limit = storage.get_setting(conn, LIMIT_KEY)
                status, error = ("cancelled", None) if cancelled else ("paused_limit", limit) if limit else ("queued", None)
            conn.execute("UPDATE runs SET status = ?, error = ?, cancel_requested = 0 WHERE id = ?", (status, error, run["id"]))
