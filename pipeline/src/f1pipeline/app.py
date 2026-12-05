"""FastAPI app factory for the pipeline service."""

import asyncio
import json
import os
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from typing import Literal

from pydantic import BaseModel

from f1pipeline import backups, bundle, calendar, calibration, feedback, health, llm, publish, readers, research, review, roles, runs, script, season, season_dossier, source_gate, storage
from f1pipeline.fastf1_adapter import FastF1
from f1pipeline.fetch import FetchClient
from f1pipeline.framework import FrameworkError, load_framework

PIPELINE_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = PIPELINE_DIR.parent
CHANGED_WARNING = "framework changed: check numbers file"
CONFIRMED_KEY = "framework_doc_sha256_confirmed"
CONFIRMED_NUMBERS_KEY = "framework_numbers_sha256_confirmed"


@dataclass
class Config:
    doc_path: Path = REPO_ROOT / "F1 Retrospective Rating Framework (2010–).md"
    numbers_path: Path = REPO_ROOT / "framework.yaml"
    voice_path: Path = REPO_ROOT / "voice.md"  # the owner's voice reference, read by the Writer at run time
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("F1_DATA_DIR", REPO_ROOT / "data")))
    export_dir: Path = REPO_ROOT / "site" / "data"  # the published JSON the site builds from (committed)
    scripts_dir: Path = REPO_ROOT / "video-scripts"  # the owner's Markdown video scripts (git-ignored)
    commands: dict[str, list[str]] = field(default_factory=lambda: {"uv": ["uv"], "claude": ["claude"], "opencode": ["opencode"]})
    transport: httpx.BaseTransport | None = None  # None: real network; tests pass a FakeTransport
    clock: Callable[[], float] = time.time
    sleep: Callable[[float], None] = time.sleep
    fastf1: object | None = None  # None: the real FastF1 adapter (cache in <data_dir>/fastf1); tests pass a FakeFastF1
    roles_path: Path = roles.DEFAULT_PATH  # the AI roles file (ai-roles.yaml); each role's time budget kills a hung call
    retriever: str = "code"  # "code": evidence packs routed by code in milliseconds; "ai": the Retriever model (evidence.py)
    milestones: bool = True  # fetch the history for code-settled milestones (milestones.py); off in tests without recorded history

    @property
    def db_path(self) -> Path:
        return self.data_dir / "f1.sqlite3"


def create_app(config: Config) -> FastAPI:
    load_framework(config.doc_path, config.numbers_path)  # invalid numbers stop startup
    roles.load(config.roles_path)  # so does an invalid roles file
    storage.migrate(config.db_path)
    fetch = FetchClient(config.data_dir / "cache", config.transport, config.clock, config.sleep)
    fastf1 = config.fastf1 or FastF1(config.data_dir / "fastf1")
    worker = runs.Worker(config, fetch, fastf1)

    async def daily_backups():  # the first check ran at startup
        while True:
            await asyncio.sleep(3600)
            await asyncio.to_thread(backups.daily, config)

    @asynccontextmanager
    async def lifespan(app):
        worker.start()
        await asyncio.to_thread(backups.daily, config)
        task = asyncio.create_task(daily_backups())
        yield
        task.cancel()
        worker.stop()

    app = FastAPI(title="f1pipeline", lifespan=lifespan)

    @app.exception_handler(FrameworkError)
    def framework_error(request: Request, exc: FrameworkError):
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    @app.get("/settings/framework")
    def framework_status():
        fw = load_framework(config.doc_path, config.numbers_path)
        with storage.connect(config.db_path) as conn:
            confirmed = storage.get_setting(conn, CONFIRMED_KEY)
            numbers = storage.get_setting(conn, CONFIRMED_NUMBERS_KEY)
        return {
            "doc_sha256": fw.doc_sha256,
            "numbers_sha256": fw.numbers_sha256,
            "confirmed_doc_sha256": confirmed,
            "warning": None if (confirmed, numbers) == (fw.doc_sha256, fw.numbers_sha256) else CHANGED_WARNING,
        }

    @app.post("/settings/framework/confirm")
    def confirm_in_sync():
        fw = load_framework(config.doc_path, config.numbers_path)
        with storage.connect(config.db_path) as conn:
            storage.set_setting(conn, CONFIRMED_KEY, fw.doc_sha256)
            storage.set_setting(conn, CONFIRMED_NUMBERS_KEY, fw.numbers_sha256)
        return framework_status()

    @app.get("/settings/health")
    def health_checks():
        return {"checks": [*health.run_checks(config.commands, PIPELINE_DIR), health.voice_sample(config.voice_path)]}

    @app.get("/settings/roles")
    def role_settings():
        """The AI roles as the file defines them (read-only: editing happens in the file); a bad file is an error, not a crash."""
        try:
            found = [roles.describe(r) for r in roles.load(config.roles_path).values()]
            with storage.connect(config.db_path) as conn:
                return {"path": str(config.roles_path), "roles": [{**r, "health": llm.last_check(conn, r["name"])} for r in found], "error": None}
        except roles.RolesError as exc:
            return {"path": str(config.roles_path), "roles": [], "error": str(exc)}

    @app.post("/settings/roles/{name}/check")
    def check_role(name: str):
        """Health-check one role: a tiny schema call through its command, logged like any other."""
        if name not in roles.ROLES:
            raise HTTPException(404, f"no role {name!r}")
        return llm.health_check(config, name)

    @app.get("/settings/backup")
    def backup_settings():
        with storage.connect(config.db_path) as conn:
            return backups.status(conn)

    @app.put("/settings/backup")
    def save_backup_settings(body: BackupSettings):
        with storage.connect(config.db_path) as conn:
            storage.set_setting(conn, backups.FOLDER_KEY, body.folder.strip())
        return backup_settings()

    @app.get("/llm/calls")
    def llm_calls(run_id: int | None = None):
        with storage.connect(config.db_path) as conn:
            return {"calls": llm.calls_log(conn, run_id)}

    @app.get("/calendar/{season}")
    def season_calendar(season: int):
        now = datetime.fromtimestamp(config.clock(), UTC)
        if not calendar.FIRST_SEASON <= season <= now.year:
            raise HTTPException(404, f"season must be {calendar.FIRST_SEASON}-{now.year}")
        with storage.connect(config.db_path) as conn:
            rounds = calendar.load_season(fetch, conn, season, now)
            latest = runs.latest_by_round(conn, season)
            notes = {r["round"]: r["text"] for r in conn.execute("SELECT round, text FROM observations WHERE season = ?", (season,))}
        return {"season": season, "rounds": [{**r, "run": latest.get(r["round"]), "observations": notes.get(r["round"], "")} for r in rounds]}

    @app.put("/calendar/{season}/{rnd}/observations")
    def save_observations(season: int, rnd: int, body: Observations):
        """The owner's notes for a round: research hints, stored as Tier 3 claims until verified. Read when a run starts."""
        with storage.connect(config.db_path) as conn:
            if not conn.execute("SELECT 1 FROM rounds WHERE season = ? AND round = ?", (season, rnd)).fetchone():
                raise HTTPException(404, f"no round {season}/{rnd}")
            conn.execute("INSERT INTO observations (season, round, text, updated_at) VALUES (?, ?, ?, ?)"
                         " ON CONFLICT DO UPDATE SET text = excluded.text, updated_at = excluded.updated_at",
                         (season, rnd, body.text, datetime.fromtimestamp(config.clock(), UTC).isoformat()))
        return {"season": season, "round": rnd, "observations": body.text}

    @app.post("/rounds/{season}/{rnd}/refresh")
    def refresh_round(season: int, rnd: int):
        try:
            b = bundle.refresh(config, fetch, fastf1, season, rnd)
        except LookupError as exc:
            raise HTTPException(404, str(exc))
        except httpx.TransportError as exc:
            raise HTTPException(503, f"offline: {exc}")
        return {"season": season, "round": rnd, "data_confidence": b["data_confidence"], "unknown": b["unknown"], "fetch_log": b["fetch_log"]}

    @app.post("/runs")
    def queue_runs(body: QueueRequest):
        with storage.connect(config.db_path) as conn:
            try:
                created = runs.queue_rounds(config, conn, [(r.season, r.round) for r in body.rounds])
            except ValueError as exc:
                raise HTTPException(422, str(exc))
        worker.wake.set()
        return {"created": created}

    @app.get("/runs")
    def all_runs():
        with storage.connect(config.db_path) as conn:
            return {"runs": runs.list_runs(conn)}

    def snapshot():
        with storage.connect(config.db_path) as conn:
            return runs.snapshot(conn)

    @app.get("/queue")
    def queue():
        return snapshot()

    @app.post("/queue/pause")
    def pause_queue():
        with storage.connect(config.db_path) as conn:
            storage.set_setting(conn, runs.QUEUE_PAUSED_KEY, "1")
        return snapshot()

    @app.post("/queue/resume")
    def resume_queue():
        with storage.connect(config.db_path) as conn:
            runs.resume_queue(conn)
        worker.wake.set()
        return snapshot()

    def existing(conn, run_id):
        run = runs.get_run(conn, run_id)
        if run is None:
            raise HTTPException(404, f"no run {run_id}")
        return run

    @app.get("/runs/compare")
    def compare_runs(a: int, b: int):
        """Two versions of one round side by side, with the fields that differ."""
        with storage.connect(config.db_path) as conn:
            ra, rb = existing(conn, a), existing(conn, b)
            if (ra["season"], ra["round"]) != (rb["season"], rb["round"]):
                raise HTTPException(422, "compare two versions of the same round")
            return review.compare(conn, a, b)

    @app.get("/runs/{run_id}")
    def get_run(run_id: int):
        with storage.connect(config.db_path) as conn:
            return existing(conn, run_id)

    @app.get("/runs/{run_id}/findings")
    def get_findings(run_id: int):
        """The Sources tab: every finding with tier, kind, status, sources and the judgments that cite it."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            return {"findings": research.sources_tab(conn, run_id)}

    @app.get("/runs/{run_id}/fetch-log")
    def get_fetch_log(run_id: int):
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            return {"fetches": source_gate.fetch_log(conn, run_id)}

    @app.get("/runs/{run_id}/bundle")
    def get_bundle(run_id: int):
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            found = runs.bundle_of(conn, run_id)
        if found is None:
            raise HTTPException(404, f"run {run_id} has no round bundle yet")
        return found

    @app.get("/runs/{run_id}/data")
    def get_data(run_id: int):
        """The compute step's numbers (the round review's Data panel)."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            found = runs.data_of(conn, run_id)
        if found is None:
            raise HTTPException(404, f"run {run_id} has no computed data yet")
        return found

    @app.get("/runs/{run_id}/data-sheet")
    def get_data_sheet(run_id: int):
        """The data sheet: every fact with its ID (spec: Data sheet)."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            found = runs.sheet_of(conn, run_id)
        if found is None:
            raise HTTPException(404, f"run {run_id} has no data sheet yet")
        return found

    @app.get("/runs/{run_id}/calibration")
    def get_calibration(run_id: int):
        """The run against the calibration files of its round (spec: Calibration comparison); 404 for other rounds."""
        with storage.connect(config.db_path) as conn:
            run = existing(conn, run_id)
            found = calibration.for_run(conn, run_id)
        if found is None:
            raise HTTPException(404, f"no calibration files for {run['season']} round {run['round']}")
        return found

    @app.get("/runs/{run_id}/research-requests")
    def get_research_requests(run_id: int):
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            return {"requests": research.requests(conn, run_id)}

    @app.get("/runs/{run_id}/incidents")
    def get_incidents(run_id: int):
        """Classified passes, battles with their time cost, missed opportunities (confirmed by the Benchmark), rated incidents."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            found = readers.incidents(conn, run_id)
        if found is None:
            raise HTTPException(404, f"run {run_id} has no incidents: not in this run")
        return found

    @app.get("/runs/{run_id}/stewarding")
    def get_stewarding(run_id: int):
        """The Stewarding tab: each decision, its precedents, verdict and effect, and the bias log (counts only)."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            found = readers.stewarding(conn, run_id)
        if found is None:
            raise HTTPException(404, f"run {run_id} has no stewarding review: not in this run")
        return found

    @app.get("/runs/{run_id}/verdicts")
    def get_verdicts(run_id: int):
        """The Chair's round verdicts: headline, integrity flag, stewarding, Benchmark, three things a casual viewer missed."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            found = readers.verdicts(conn, run_id)
        if found is None:
            raise HTTPException(404, f"run {run_id} has no Chair verdicts: not in this run")
        return found

    @app.get("/runs/{run_id}/research")
    def get_research(run_id: int):
        """The season dossier, weekend dossier, ledgers and evidence packs the council read (read-only, for the review)."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            found = readers.research(conn, run_id)
        if found is None:
            raise HTTPException(404, f"run {run_id} has no weekend research: not in this run")
        return found

    @app.get("/runs/{run_id}/writing")
    def get_writing(run_id: int):
        """The Writer's output after the checks: story, video script, article, evidence file, number-check summary, wording flags."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            found = readers.writing(conn, run_id)
        if found is None:
            raise HTTPException(404, f"run {run_id} has no Writer output: not in this run")
        return found

    @app.get("/runs/{run_id}/events")
    def get_events(run_id: int):
        """The event log: context-card fields from research, every uncontrollable event with its treatment, checked claims."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            found = readers.event_log(conn, run_id)
        if found is None:
            raise HTTPException(404, f"run {run_id} has no event log: not in this run")
        return found

    @app.get("/runs/{run_id}/benchmark")
    def get_benchmark(run_id: int):
        """The Benchmark tab: decision points, and per driver and team the Ceiling, actual result, ideal decisions and divergences."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            found = readers.benchmark(conn, run_id)
        if found is None:
            raise HTTPException(404, f"run {run_id} has no Benchmark: not in this run")
        return found

    @app.get("/runs/{run_id}/drivers")
    def get_drivers(run_id: int):
        """The Drivers tab: session and weekend scores, data confidence, one-liners, breakdowns and category notes."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            return {"drivers": readers.drivers(conn, run_id)}

    @app.get("/runs/{run_id}/teams")
    def get_teams(run_id: int):
        """The Teams tab: category scores, team score, data confidence, one-liner, paragraph and breakdown."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            return {"teams": readers.teams(conn, run_id)}

    @app.get("/runs/{run_id}/race")
    def get_race(run_id: int):
        """The Race tab: category scores and one-liners, the race score, the story, and the stewarding review beside it."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            found = readers.race(conn, run_id)
        if found is None:
            raise HTTPException(404, f"run {run_id} has no race rating: not in this run")
        return found

    @app.get("/runs/{run_id}/audit")
    def get_audit(run_id: int):
        """The Audit tab: the Auditor's issues (open or resolved by the fix pass) and the low-confidence ratings."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            return readers.audit(conn, run_id)

    @app.post("/runs/{run_id}/cancel")
    def cancel_run(run_id: int):
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            runs.cancel(conn, run_id)
            return existing(conn, run_id)

    @app.post("/runs/{run_id}/resume")
    def resume_run(run_id: int):
        with storage.connect(config.db_path) as conn:
            run = existing(conn, run_id)
            if not runs.resume(conn, run_id):
                raise HTTPException(409, f"run {run_id} is {run['status']}; only {', '.join(runs.RESUMABLE)} runs resume")
        worker.wake.set()
        return get_run(run_id)

    @app.post("/runs/{run_id}/rerun")
    def rerun(run_id: int, body: Rerun):
        """Re-run one driver, one team or one step as a new version that copies every other output."""
        target = [(k, v) for k, v in body.model_dump().items() if v]
        if len(target) != 1:
            raise HTTPException(422, "name exactly one of driver, team or step")
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            try:
                run = runs.rerun(config, conn, run_id, target[0])
            except runs.Refused as exc:
                raise HTTPException(exc.status, str(exc))
        worker.wake.set()
        return {"run_id": run["id"], "warning": run["warning"]}

    @app.post("/runs/{run_id}/actions")
    def review_action(run_id: int, body: Action):
        """Override, eye test or edit one rating; on a published run it goes to a new version (returned run_id)."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            try:
                target = review.act(config, conn, run_id, body.model_dump())
            except runs.Refused as exc:
                raise HTTPException(exc.status, str(exc))
        worker.wake.set()
        return {"run_id": target}

    @app.post("/runs/{run_id}/publish")
    def publish_run(run_id: int, body: Publish):
        """Publish a reviewed run: the round's old published run is superseded, the site export rewritten, the database backed up."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            try:
                run = publish.publish(config, conn, run_id, body.confirm)
            except runs.Refused as exc:
                raise HTTPException(exc.status, str(exc))
        return {"run": run, "backup_warning": backups.backup(config), "build_command": publish.BUILD_COMMAND}

    @app.post("/runs/{run_id}/script")
    def export_script(run_id: int):
        """Write the round's Markdown video script from this run (draft or published); the file names its version."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            try:
                return script.write(config, conn, run_id)
            except runs.Refused as exc:
                raise HTTPException(exc.status, str(exc))

    @app.get("/seasons/{season_}/view")
    def season_view(season_: int):
        """Per driver, from published runs: median, best 3, consistency (IQR), pattern flags, NR weekends apart."""
        with storage.connect(config.db_path) as conn:
            return season.view(conn, load_framework(config.doc_path, config.numbers_path).numbers, season_)

    @app.get("/seasons/{season_}/dossier")
    def season_dossier_(season_: int):
        """The season dossier: status of its last build, claims with their URLs, claims dropped by the source rules, rated rounds."""
        with storage.connect(config.db_path) as conn:
            return season_dossier.get(conn, season_)

    @app.post("/seasons/{season_}/dossier/rebuild")
    def rebuild_season_dossier(season_: int):
        """Research the season again in the background; runs already finished keep the copy in their round folder."""
        season_dossier.rebuild(config, season_)
        return {"status": "building"}

    @app.get("/runs/{run_id}/actions")
    def review_actions(run_id: int):
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            return {"actions": review.actions(conn, run_id)}

    @app.post("/runs/{run_id}/feedback")
    def give_feedback(run_id: int, body: Feedback):
        """Plain-English feedback on a rating, reason or the race story: a new version re-runs only the agent behind it."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            try:
                out = feedback.give(config, conn, run_id, body.model_dump())
            except runs.Refused as exc:
                raise HTTPException(exc.status, str(exc))
        worker.wake.set()
        return out

    @app.get("/runs/{run_id}/feedback")
    def feedback_history(run_id: int):
        """The feedback that shaped this version (its own and its re-run ancestors'), for the breakdown history."""
        with storage.connect(config.db_path) as conn:
            existing(conn, run_id)
            return {"feedback": feedback.history(conn, run_id)}

    @app.get("/settings/calibration-notes")
    def calibration_notes():
        with storage.connect(config.db_path) as conn:
            return {"notes": feedback.notes(conn)}

    @app.patch("/settings/calibration-notes/{note_id}")
    def edit_calibration_note(note_id: int, body: NoteEdit):
        with storage.connect(config.db_path) as conn:
            try:
                feedback.update(config, conn, note_id, body.model_dump(exclude_unset=True))
            except runs.Refused as exc:
                raise HTTPException(exc.status, str(exc))
        return calibration_notes()

    @app.get("/events")
    async def events(request: Request):
        """Server-sent events: the full monitor snapshot on connect and on every change, so a reconnect shows the current state."""

        async def stream():
            yield "retry: 1000\n\n"
            last = None
            while not await request.is_disconnected():
                now = json.dumps(await asyncio.to_thread(snapshot))
                if now != last:
                    yield f"data: {now}\n\n"
                    last = now
                await asyncio.sleep(0.25)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    return app



class RoundRef(BaseModel):
    season: int
    round: int


class QueueRequest(BaseModel):
    rounds: list[RoundRef]


class Observations(BaseModel):
    text: str


class Action(BaseModel):
    kind: Literal["driver", "team", "race"]
    subject: str
    session: str = "race"
    action: Literal["override", "eye_test", "edit"]
    field: str | None = None  # edit: one_liner | paragraph; the race row's headline | script | article
    value: float | str
    reason: str | None = None


class Publish(BaseModel):
    confirm: bool = False  # needed for an older version or open audit issues


class BackupSettings(BaseModel):
    folder: str


class Scope(BaseModel):
    agent: str
    circuit: str | None = None
    team: str | None = None
    driver: str | None = None


class Feedback(BaseModel):
    kind: Literal["driver", "team", "race"]
    subject: str
    session: str = "race"
    field: Literal["score", "one_liner", "paragraph"] = "score"  # the race story is the race row's paragraph
    text: str
    fact: bool = False  # it would change a fact, not a judgment: research checks it
    remember: Scope | None = None  # also save it as a calibration note with this scope


class NoteEdit(BaseModel):
    text: str | None = None
    active: bool | None = None
    agent: str | None = None
    circuit: str | None = None
    team: str | None = None
    driver: str | None = None


class Rerun(BaseModel):
    driver: str | None = None
    team: str | None = None
    step: str | None = None
