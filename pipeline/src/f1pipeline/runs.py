"""Runs, the persistent run queue, and the workflow runner.

A run is one versioned pass of the workflow over a round. Rows are never deleted or overwritten:
running a round again creates the next version. The queue is the queued/running runs in id order,
and one worker thread runs them one at a time.
"""

import hashlib
import json
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime

import httpx

from f1pipeline import bundle, calendar, chair, checks, compute, council, datasheet, evidence, feedback, llm, review, roles, season_dossier, stages, storage, story_editor, weekend, writer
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


SCORING = ("council", "outlier_recheck", "chair", "story_editor", "writer", "checks", "save")  # the stages that score subjects: re-running a driver or team redoes them


def affected(target: tuple[str, str] | None) -> tuple[str, list]:
    """SQL condition on step_outputs: what re-running target redoes ("driver"|"team"|"step", name); None redoes nothing.

    A driver or team: the stages that score them (shortcut: each member scores every subject in one call, so an admin re-run
    of one driver or team redoes the whole council; only a feedback re-run is narrowed to its subjects, through ctx.focus).
    A step: that step or stage and every step of that stage.
    What depends on them re-runs on its own: its input hash no longer matches the copied output."""
    if target is None:
        return "0", []
    kind, name = target
    if kind in ("driver", "team"):
        return f"(stage IN {SCORING} OR step IN {SCORING})", []
    return "(step = ? OR stage = ?)", [name, name]


def rerun(config, conn: sqlite3.Connection, run_id: int, target: tuple[str, str] | None, reason: str = "partial") -> dict:
    """Queue a new version of run_id's round that copies every output except the target's (spec: Workflow, partial re-runs).

    The worker replays the stages on it: copied outputs are reused, the rest re-run. Returns the new run."""
    parent = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if parent["status"] not in RERUNNABLE:
        raise Refused(409, f"run {run_id} is {parent['status']}; only a finished run ({', '.join(RERUNNABLE)}) re-runs")
    if conn.execute(f"SELECT 1 FROM runs WHERE season = ? AND round = ? AND status IN {ACTIVE}", (parent["season"], parent["round"])).fetchone():
        raise Refused(409, f"round {parent['season']}/{parent['round']} already has a run in the queue")
    where, args = affected(target)
    found = target and (conn.execute("SELECT 1 FROM ratings WHERE run_id = ? AND kind = ? AND subject = ?", (run_id, *target)).fetchone()
                        if target[0] in ("driver", "team") else conn.execute(f"SELECT 1 FROM step_outputs WHERE run_id = ? AND {where}", (run_id, *args)).fetchone())
    if target and not found:
        raise Refused(422, f"run {run_id} has no {target[0]} {target[1]!r}")
    fw = load_framework(config.doc_path, config.numbers_path)
    mixed = (fw.doc_sha256, fw.numbers_sha256) != (parent["doc_sha256"], parent["numbers_sha256"])
    warning = f"framework changed since v{parent['version']}: this run mixes two framework versions (copied outputs used the old one)" if mixed else None
    version = conn.execute("SELECT MAX(version) FROM runs WHERE season = ? AND round = ?", (parent["season"], parent["round"])).fetchone()[0]
    new = conn.execute(
        "INSERT INTO runs (season, round, version, parent_run_id, reason, status, doc_sha256, numbers_sha256, provider, model, roles, created_at, warning,"
        " data_confidence) VALUES (?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?, ?, ?, ?, ?)",
        (parent["season"], parent["round"], version + 1, run_id, reason, fw.doc_sha256, fw.numbers_sha256,
         *_roles_used(config), _now(config), warning, parent["data_confidence"]),  # a reused data sheet stage doesn't fetch again
    ).lastrowid
    conn.execute("INSERT INTO step_outputs (run_id, step, subject, input_hash, status, output, attempts, updated_at, copied_from, stage, started_at, elapsed_ms, budget_s)"
                 " SELECT ?, step, subject, input_hash, status, output, 0, updated_at, run_id, stage, started_at, elapsed_ms, budget_s FROM step_outputs"
                 f" WHERE run_id = ? AND status = 'succeeded' AND NOT {where}", (new, run_id, *args))
    conn.execute("INSERT INTO fetch_log (run_id, url, final_url, domain, status, reason, title, published, wire, fetched_at)"
                 " SELECT ?, url, final_url, domain, status, reason, title, published, wire, fetched_at FROM fetch_log WHERE run_id = ? ORDER BY id",
                 (new, run_id))
    return get_run(conn, new)


def _roles_used(config) -> tuple[str, str, str]:
    """(provider, model, roles JSON) a new run records: the command and model of every role (spec story 79); provider and
    model are the council member's, for the older columns."""
    used = {n: {k: roles.describe(r)[k] for k in ("preset", "model", "effort", "command")} for n, r in roles.load(config.roles_path).items()}
    numbers = load_framework(config.doc_path, config.numbers_path).numbers
    council = numbers["council"]
    used["writer"] |= {"lean_writing": numbers["lean_writing"]}
    used["council_member"] |= {k: council[k] for k in ("members", "debate", "judge")}  # which design made the scores
    return used["council_member"]["preset"], used["council_member"]["model"], json.dumps(used)


def get_run(conn: sqlite3.Connection, run_id: int) -> dict | None:
    """The run, its steps (each call's status, attempts and duration) and its stages in order (elapsed against budget; a
    stage not started yet is pending). started_at lets the monitor tick a running stage's elapsed time live."""
    row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        return None
    steps = [dict(s) for s in conn.execute(
        "SELECT step, subject, status, attempts, error, updated_at, started_at, elapsed_ms, budget_s, stage FROM step_outputs WHERE run_id = ? ORDER BY rowid",
        (run_id,))]
    if row["status"] != "running":  # a step cut off by a cancel or a restart is still recorded as running
        steps = [{**s, "status": "stopped"} if s["status"] == "running" else s for s in steps]
    # this version's own AI spend: outputs copied from a parent run cost nothing here
    spent = dict(conn.execute("SELECT s.stage, SUM(c.cost_usd) FROM llm_calls c JOIN (SELECT DISTINCT step, subject, stage FROM step_outputs WHERE run_id = ?) s"
                              " ON s.step = c.agent AND s.subject = c.subject WHERE c.run_id = ? GROUP BY s.stage", (run_id, run_id)).fetchall())
    total = conn.execute("SELECT SUM(cost_usd) FROM llm_calls WHERE run_id = ?", (run_id,)).fetchone()[0]
    records = {s["step"]: s for s in steps if s["subject"] == stages.SUBJECT and s["budget_s"] is not None}  # the latest record per stage
    return {**dict(row), "cancel_requested": bool(row["cancel_requested"]), "calibration_notes": json.loads(row["calibration_notes"] or "[]"),
            "roles": json.loads(row["roles"] or "{}"), "steps": steps, "cost_usd": total,
            "stages": [{"name": s.name, **{k: (records.get(s.name) or {}).get(k) for k in ("attempts", "error", "started_at", "elapsed_ms", "budget_s")},
                        "status": (records.get(s.name) or {}).get("status", "pending"), "cost_usd": spent.get(s.name)} for s in STAGES]}


def snapshot(conn: sqlite3.Connection) -> dict:
    """What the run monitor shows: the queue in order, plus rounds whose newest version stopped and can be resumed."""
    if not conn.in_transaction:
        conn.execute("BEGIN")  # one consistent read: the worker may change a run between these queries
    ids = lambda where, extra="": [r["id"] for r in conn.execute(f"SELECT id FROM runs WHERE status IN {where}{extra} ORDER BY id")]
    return {
        "paused": storage.get_setting(conn, QUEUE_PAUSED_KEY) == "1",
        "queue": [get_run(conn, i) for i in ids(("queued", "running"))],
        # older attempts stay in the round's history, not in this list
        "stopped": [get_run(conn, i) for i in ids(RESUMABLE, " AND id IN (SELECT MAX(id) FROM runs GROUP BY season, round)")],
    }


def latest_by_round(conn: sqlite3.Connection, season: int) -> dict[int, dict]:
    rows = conn.execute(
        "SELECT id, round, version, status, (SELECT COUNT(*) FROM audit_issues a WHERE a.run_id = runs.id AND a.status = 'open') AS audit_open"
        " FROM runs WHERE season = ? AND id IN (SELECT COALESCE(MAX(CASE WHEN status != 'cancelled' THEN id END), MAX(id))"  # a cancel doesn't hide results
        " FROM runs GROUP BY season, round)", (season,)
    )
    return {r["round"]: {"id": r["id"], "version": r["version"], "status": r["status"], "audit_open": r["audit_open"]} for r in rows}


def list_runs(conn: sqlite3.Connection) -> list[dict]:
    """Every version of every round, newest first, without steps: the Inbox and a round's history."""
    return [dict(r) for r in conn.execute(
        "SELECT id, season, round, version, status, reason, error, created_at,"
        " (SELECT COUNT(*) FROM audit_issues a WHERE a.run_id = runs.id AND a.status = 'open') AS audit_open"
        " FROM runs ORDER BY season DESC, round, version DESC")]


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
    """Handed to stages. ctx.step saves every output keyed by (run, step, subject, input hash)."""

    def __init__(self, config, run: dict, fetcher=None, fastf1=None):
        self.config, self.fetcher, self.fastf1 = config, fetcher, fastf1
        self.run_id, self.season, self.round = run["id"], run["season"], run["round"]
        self.framework = load_framework(config.doc_path, config.numbers_path)  # one snapshot for the whole run
        with storage.connect(config.db_path) as conn:
            self.feedback = feedback.history(conn, self.run_id)  # the owner's feedback on this version and the re-runs before it
            circuit = conn.execute("SELECT circuit_id FROM rounds WHERE season = ? AND round = ?", (self.season, self.round)).fetchone()
            self.notes = feedback.applicable(conn, self.run_id, circuit and circuit[0])
        self.facts = [f["text"] for f in self.feedback if f["fact"]]  # feedback on a fact: research checks it, like an owner observation
        # the subjects this version's own feedback is on: only they are scored again (spec: Feedback); "team:<id>" as evidence packs
        self.focus = sorted({feedback.subject_key(f) for f in self.feedback if f["run_id"] == self.run_id and not f["fact"]})
        self.notes_used: set[int] = set()
        self.stage: str | None = None  # the stage running now (stages.run); its steps are recorded under it
        self.deadline: float | None = None  # monotonic time the running stage's budget ends
        self.overran = False  # the running stage's budget timer fired

    @property
    def folder(self):
        return stages.folder(self.config, self.run_id)

    def guidance(self) -> dict:
        """The owner's input a stage's AI calls may receive (feedback, calibration notes): part of what an AI stage reads."""
        return {"feedback": [f["id"] for f in self.feedback if not f["fact"]], "calibration_notes": [n["id"] for n in self.notes]}

    def focused(self, stage: str) -> dict:
        """A feedback re-run's subjects and the parent's output of `stage`, to merge the subset's verdicts into (part of what
        the stage reads). {} for any other run, or when the parent has no such output (it scores everything)."""
        if not self.focus:
            return {}
        with storage.connect(self.config.db_path) as conn:
            row = conn.execute("SELECT s.output FROM runs r JOIN step_outputs s ON s.run_id = r.parent_run_id WHERE r.id = ? AND s.step = ?"
                               " AND s.subject = ? AND s.status = 'succeeded' ORDER BY s.rowid DESC LIMIT 1", (self.run_id, stage, stages.SUBJECT)).fetchone()
        return {"focus": self.focus, "parent": json.loads(row["output"])} if row else {}

    def step(self, step: str, subject: str, inputs, call: Callable[[], object], on_copy: Callable | None = None, budget: float | None = None):
        """on_copy(conn, source_run_id) runs when this output was copied from a parent run and is first reused, so rows the
        step writes besides its output are copied at the same point of the workflow. budget: a stage's, recorded with it.

        The output comes back as saved (through JSON) on the first attempt too, so what later steps hash is the same on a
        retry: a dict with int keys or a tuple would otherwise hash differently once reloaded and redo everything after it."""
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
                    if budget is not None:  # a reused stage keeps the steps it ran in its parent run
                        conn.execute("UPDATE step_outputs SET copied_from = NULL WHERE run_id = ? AND stage = ?", (self.run_id, step))
                return json.loads(row["output"])
            run = conn.execute("SELECT cancel_requested FROM runs WHERE id = ?", (self.run_id,)).fetchone()
            if run["cancel_requested"] or storage.get_setting(conn, QUEUE_PAUSED_KEY) == "1":
                raise Stopped()
            if self.deadline is not None and time.monotonic() >= self.deadline:
                self.overran = True
                raise stages.Overrun(f"the {self.stage} stage is over its budget")
            stage = step if budget is not None else self.stage
            conn.execute(
                "INSERT INTO step_outputs (run_id, step, subject, input_hash, status, attempts, updated_at, started_at, elapsed_ms, budget_s, stage)"
                " VALUES (?, ?, ?, ?, 'running', 1, ?, ?, NULL, ?, ?)"
                " ON CONFLICT DO UPDATE SET status = 'running', error = NULL, attempts = attempts + 1, updated_at = excluded.updated_at,"
                " started_at = excluded.started_at, elapsed_ms = NULL, budget_s = excluded.budget_s, stage = excluded.stage",
                (*where, _now(self.config), _now(self.config), budget, stage),
            )
        t0 = time.monotonic()
        outer, self.stage = self.stage, stage
        try:
            output = json.loads(json.dumps(call()))
        except llm.Interrupted:
            if self.overran:
                self._save(where, "failed", None, f"stopped: the {stage} stage went over its budget", t0)
                raise stages.Overrun(f"the {stage} stage went over its budget")
            self._save(where, "failed", None, "interrupted: the run was cancelled", t0)  # a failed step is redone on resume
            raise Stopped()
        except Exception as exc:
            self._save(where, "failed", None, f"{type(exc).__name__}: {exc}", t0)
            raise
        finally:
            self.stage = outer
        self._save(where, "succeeded", json.dumps(output), None, t0)
        return output

    def agent(self, agent: "llm.Agent", subject: str, inputs):
        """One agent call as a step. A usage limit pauses the whole queue, so parallel calls stop too. Roles that read the
        round folder (FOLDER_ROLES) run in it."""
        if notes := [n for n in self.notes if feedback.matches(n, agent.name, subject, inputs)]:
            self.notes_used.update(n["id"] for n in notes)
            agent, inputs = replace(agent, prompt=agent.prompt + feedback.CALIBRATION_NOTE), {**inputs, "calibration_notes": [{"id": n["id"], "note": n["text"]} for n in notes]}
        if owner := [f["text"] for f in self.feedback if feedback.behind(f, agent.name, inputs)]:
            agent, inputs = replace(agent, prompt=agent.prompt + feedback.FEEDBACK_NOTE), {**inputs, "owner_feedback": owner}
        cwd = self.folder if agent.role in FOLDER_ROLES else None
        if cwd:
            cwd.mkdir(parents=True, exist_ok=True)

        def call():
            try:
                return llm.call(self.config, agent, subject, inputs, self.run_id, cwd=cwd)
            except llm.UsageLimit as exc:
                with storage.connect(self.config.db_path) as conn:
                    storage.set_setting(conn, QUEUE_PAUSED_KEY, "1")
                    storage.set_setting(conn, LIMIT_KEY, str(exc))
                raise

        return self.step(agent.name, subject, inputs, call)

    def _save(self, where, status, output, error, t0):
        with storage.connect(self.config.db_path) as conn:
            conn.execute(
                "UPDATE step_outputs SET status = ?, output = ?, error = ?, updated_at = ?, elapsed_ms = ?"
                " WHERE run_id = ? AND step = ? AND subject = ? AND input_hash = ?",
                (status, output, error, _now(self.config), round((time.monotonic() - t0) * 1000), *where),
            )


FOLDER_ROLES = ("retriever", "council_member", "chair", "writer", "judge")  # run with the round folder as cwd, file tools only (spec)


def _data_sheet(ctx, inputs: dict) -> dict:
    b = bundle.fetch(ctx, ctx.fetcher, ctx.fastf1)
    data = compute.compute(ctx, b, inputs["numbers"])
    return datasheet.build(b, data, inputs["numbers"])


# The fixed stage order (spec: Stages and time budget). A later ticket adds its stage here: its name, what it reads, its run
# function and, if its output goes beyond the round folder and its step record, where (store). Budgets: framework.yaml.
STAGES = [
    # waits for the season's dossier (built once per season, own budget): not part of the round's 15 minutes (spec)
    stages.Stage("season_dossier", season_dossier.stage,
                 params=lambda ctx: {"season": ctx.season, "round": ctx.round, "dossier": season_dossier.copy(ctx.config, ctx.season, ctx.round)}),
    stages.Stage("data_sheet", _data_sheet, params=lambda ctx: {"season": ctx.season, "round": ctx.round,  # without the writing switch: flipping it must not redo the data
                                                        "numbers": {k: v for k, v in ctx.framework.numbers.items() if k != "lean_writing"}}),
    stages.Stage("weekend_research", weekend.run, reads=("data_sheet", "season_dossier"), params=weekend.params, store=weekend.store),
    stages.Stage("evidence", evidence.run, reads=("data_sheet", "weekend_research", "season_dossier"), params=evidence.params, store=evidence.store),
    # members never see each other's scores, so neither stage's output goes into the folder they read
    stages.Stage("council", council.run, reads=("data_sheet", "weekend_research", "evidence", "season_dossier"), params=council.params, folder=False),
    stages.Stage("outlier_recheck", council.recheck, reads=("council", "data_sheet", "weekend_research", "evidence", "season_dossier"), params=council.recheck_params, folder=False),
    # the Chair writes its own anonymised copy of the council's work into the folder (council_review.json)
    stages.Stage("chair", chair.run, reads=("data_sheet", "weekend_research", "evidence", "season_dossier", "council", "outlier_recheck"), params=chair.params, store=chair.store),
    # one brief of storylines (with the stakes and what the audience made of it) that every written piece works from
    stages.Stage("story_editor", story_editor.run, reads=("data_sheet", "weekend_research", "season_dossier", "chair"), params=story_editor.params),
    # the Writer reads chair.json in the folder; the checks test every number the Chair and the Writer wrote (never fail the round)
    stages.Stage("writer", writer.run, reads=("data_sheet", "weekend_research", "season_dossier", "council", "chair", "story_editor"), params=writer.params),
    stages.Stage("checks", checks.run, reads=("data_sheet", "weekend_research", "chair", "story_editor", "writer"), params=checks.params, store=checks.store),
    stages.Stage("save", checks.ratings, reads=("data_sheet", "council", "outlier_recheck", "chair", "checks"), store=council.store),
]


def workflow(ctx: RunContext) -> None:
    stages.run(ctx, STAGES)
    review.finish(ctx)  # drops copied outputs this version no longer uses, carries the owner's actions forward
    season_dossier.record_round(ctx.config, ctx.run_id)  # the round joins the season's story (a re-run replaces its entry)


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
            workflow(RunContext(self.config, run, self.fetcher, self.fastf1))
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
