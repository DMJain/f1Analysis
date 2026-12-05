"""Pipeline API seam: the staged run (spec: Stages and time budget; ADR 0004) end to end with the fake AI CLI.

A queued round runs its stages in order: data sheet, council, save. Each stage saves its output in the run's round folder
and as a step record; a retry or resume skips every stage whose saved output matches its inputs.
"""

import json
import time
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from f1pipeline.app import create_app
from tests.fakes import FakeAICli
from tests.fakes.ai_cli import CHAIR_DRIVERS, COUNCIL, SIX, chair_drivers, claude_result, council, default_agents, member
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import TEAMS, Race, ran
from tests.test_runs_api import hook, idle, ok, record_season, run_rounds, statuses, wait_until


@pytest.fixture
def ai(env, tmp_path):
    """The env's fake AI CLI, emptied: record specific replies, then call finish(ai)."""
    return FakeAICli(tmp_path / "ai")


def finish(ai):
    default_agents(ai)
    ai.reply("", claude_result({"findings": []}))


def council_calls(ai):
    return [c for c in ai.calls if COUNCIL in c["stdin"]]


def agent_input(call) -> dict:
    return json.loads(call["stdin"].split("\nInput:\n", 1)[1].split("\n\nYour previous reply was rejected", 1)[0])


def by_driver(client, run_id=1):
    return {d["driver"]: d for d in ok(client.get(f"/runs/{run_id}/drivers"))["drivers"]}


def stages(run):
    return {s["name"]: s for s in run["stages"]}


def test_a_round_runs_data_sheet_council_and_save_and_the_review_lists_each_drivers_weekend_score_and_why(env, ai):
    ai.reply(COUNCIL, claude_result(council(SIX, verstappen=9)))
    ai.reply(CHAIR_DRIVERS, claude_result(chair_drivers(why={"verstappen": "Fastest car and he used all of it: pole and the win (D004)."})))
    finish(ai)
    with ran(env, Race()) as (c, _):
        drivers = by_driver(c)
        run = ok(c.get("/runs/1"))
    assert [s["name"] for s in run["stages"]] == ["season_dossier", "data_sheet", "weekend_research", "evidence", "council", "outlier_recheck", "chair", "story_editor", "writer", "checks", "save"]
    assert all(s["status"] == "succeeded" for s in run["stages"])
    assert set(drivers) == set(TEAMS)
    v = drivers["verstappen"]
    w = v["sessions"]["weekend"]
    assert (w["status"], w["score"]) == ("rated", 9)
    assert v["one_liner"] == w["one_liner"] == "Fastest car and he used all of it: pole and the win (D004)."
    assert v["team"] == "red_bull" and v["name"] == "Verstappen Verstappen"
    assert set(v["sessions"]) == {"qualifying", "race", "weekend"}  # sessions judged separately, the weekend whole


def budgets(config, tmp_path, **seconds):
    """Point the env at a copy of the numbers file with these stage budgets."""
    numbers = yaml.safe_load(config.numbers_path.read_text(encoding="utf-8"))
    numbers["stage_budgets"].update(seconds)
    config.numbers_path = tmp_path / "framework.yaml"
    config.numbers_path.write_text(yaml.safe_dump(numbers), encoding="utf-8")


def test_each_stage_records_its_budget_and_elapsed_time_and_saves_its_output_in_the_round_folder_the_council_reads(env, ai):
    finish(ai)
    with ran(env, Race()) as (c, _):
        run = ok(c.get("/runs/1"))
        sheet = ok(c.get("/runs/1/data-sheet"))
    folder = env[0].data_dir / "runs" / "1"
    for s in run["stages"]:
        assert s["budget_s"] > 0 and isinstance(s["elapsed_ms"], int) and s["started_at"] and s["attempts"] == 1
    assert stages(run)["council"]["budget_s"] == 960 and stages(run)["data_sheet"]["budget_s"] == 240  # framework.yaml: measured live (2010 Bahrain, run 15), council 206 s
    text = (folder / "data_sheet.json").read_text(encoding="utf-8")
    assert json.loads(text) == sheet
    lines = text.splitlines()  # one fact per line: line-bounded for the Read tool, one Grep hit per fact
    assert [json.loads(line.strip().rstrip(",")) for line in lines if line.lstrip().startswith('{"id": "D')] == sheet["facts"]
    assert len(lines) < 3 * len(sheet["facts"]) and max(map(len, lines)) < 2000
    assert not (folder / "council.json").exists() and not (folder / "outlier_recheck.json").exists()  # members never read each other's scores
    assert len([r for r in json.loads((folder / "save.json").read_text(encoding="utf-8")) if r["kind"] == "driver"]) == 3 * len(SIX)
    assert (folder / "voice.md").exists() and json.loads((folder / "calibration_notes.json").read_text(encoding="utf-8")) == []
    assert all(isinstance(s["elapsed_ms"], int) for s in run["steps"])  # per-step (and per-call) durations too
    calls = council_calls(ai)
    assert len(calls) == 5  # five members, in parallel
    for call in calls:
        assert Path(call["cwd"]) == folder  # it reads the round folder, with file tools only
        argv = call["argv"]
        assert argv[argv.index("--tools") + 1] == "Read,Grep,Glob" and argv[argv.index("--allowedTools") + 1] == "Read(./**),Grep(./**),Glob(./**)"  # never ../<other run>
        asked = agent_input(call)
        assert asked["data_sheet"]["file"] == "data_sheet.json" and sorted(asked["drivers"]) == sorted(SIX)
        # what it needs is in its input (no tool turns): each subject's evidence with its facts, and the whole grid's results
        assert set(asked["evidence"]) >= set(SIX) and all(asked["evidence"][d]["facts"] for d in SIX) and set(asked["grid"]) == set(SIX)
        assert "laps" not in [f["kind"] for d in SIX for f in asked["evidence"][d]["facts"] if isinstance(f["value"], list)]  # summarised


def test_a_failed_council_stage_retried_reruns_only_that_stage_not_the_data_sheet(env, ai):
    for m in ("racer", "engineer", "fan"):  # three of five fail twice: too few members
        for _ in range(2):
            ai.reply(member(m), "", exit_code=1, stderr="the CLI crashed", once=True)
    finish(ai)

    def stopped(c, run):
        assert run["status"] == "failed" and "the CLI crashed" in run["error"]
        assert [(s["name"], s["status"]) for s in run["stages"]] == [("season_dossier", "succeeded"), ("data_sheet", "succeeded"), ("weekend_research", "succeeded"),
                                                                     ("evidence", "succeeded"), ("council", "failed"), ("outlier_recheck", "pending"), ("chair", "pending"), ("story_editor", "pending"), ("writer", "pending"), ("checks", "pending"), ("save", "pending")]
        ok(c.post("/runs/1/resume"))

    with ran(env, Race(), stopped=stopped) as (c, _):
        run = ok(c.get("/runs/1"))
        assert len(by_driver(c)) == len(SIX)
    assert {s["name"]: s["attempts"] for s in run["stages"]} == {"season_dossier": 1, "data_sheet": 1, "weekend_research": 1, "evidence": 1, "council": 2, "outlier_recheck": 1, "chair": 1, "story_editor": 1, "writer": 1, "checks": 1, "save": 1}
    assert all(s["attempts"] == 1 for s in run["steps"] if s["stage"] == "data_sheet")  # no fetch, compute or build again
    assert len([s for s in run["steps"] if s["step"] == "data_sheet"]) == 1  # one input hash: the same inputs both times
    assert len(council_calls(ai)) == 2 + 3 * 2 + 3  # the two that succeeded are reused on retry


def test_a_malformed_council_answer_is_retried_once_then_fails_the_run_at_that_stage_and_resume_retries_it(env, ai):
    for m in ("racer", "engineer", "fan"):
        for _ in range(2):
            ai.reply(member(m), claude_result(council(SIX[:5])), once=True)  # one driver missing
    finish(ai)

    def stopped(c, run):
        assert run["status"] == "failed" and "only 2 of 5 council members succeeded" in run["error"] and "InvalidOutput" in run["error"]
        racer = [c for c in council_calls(ai) if member("racer") in c["stdin"]]
        assert stages(run)["council"]["status"] == "failed" and len(racer) == 2
        assert "Your previous reply was rejected" in racer[1]["stdin"]
        ok(c.post("/runs/1/resume"))

    with ran(env, Race(), stopped=stopped) as (c, _):
        assert by_driver(c)["sargeant"]["sessions"]["weekend"]["status"] == "rated"
    assert len(council_calls(ai)) == 2 + 3 * 2 + 3


def test_a_stage_over_budget_is_stopped_and_retried_once_then_fails_with_a_clear_message_and_resumes(env, ai, tmp_path):
    budgets(env[0], tmp_path, council=8)  # room for a member call to start on a loaded machine
    for _ in range(2 * 5):
        ai.reply(COUNCIL, claude_result(council(SIX)), delay=600, once=True)
    finish(ai)

    def stopped(c, run):
        assert run["status"] == "failed"
        assert "council stage ran over its 8 s budget twice" in run["error"]
        assert stages(run)["council"]["attempts"] == 2  # members not started before the budget ran out make no call
        budgets(env[0], tmp_path, council=180)  # five fresh CLI processes may take over 1 s on a loaded machine
        (tmp_path / "ai" / "fake_ai_cli" / "used.json").unlink(missing_ok=True)
        finish(FakeAICli(tmp_path / "ai"))  # the slow replies a member never got to are dropped: the resume answers at once
        ok(c.post("/runs/1/resume"))

    started = time.monotonic()
    with ran(env, Race(), stopped=stopped) as (c, _):
        assert len(by_driver(c)) == len(SIX)
    assert time.monotonic() - started < 300  # killed at the budget, not after the 600 s the calls would take
    assert len(council_calls(ai)) >= 2 + 5


def test_cancelling_mid_stage_kills_the_running_call_at_once_and_resume_continues_from_that_stage(env, ai):
    ai.reply(COUNCIL, claude_result(council(SIX)), delay=60, once=True)
    finish(ai)

    def cancel_mid_call(c):
        deadline = time.monotonic() + 60
        while not council_calls(ai):
            assert time.monotonic() < deadline, "no council call started"
            time.sleep(0.05)
        asked = time.monotonic()
        ok(c.post("/runs/1/cancel"))
        run = wait_until(c, idle)["stopped"][0]
        assert run["status"] == "cancelled" and time.monotonic() - asked < 15
        assert stages(run)["council"]["status"] == "failed" and stages(run)["data_sheet"]["status"] == "succeeded"
        ok(c.post("/runs/1/resume"))

    with ran(env, Race(), during=cancel_mid_call) as (c, _):
        run = ok(c.get("/runs/1"))
    assert {s["name"]: s["attempts"] for s in run["stages"]} == {"season_dossier": 1, "data_sheet": 1, "weekend_research": 1, "evidence": 1, "council": 2, "outlier_recheck": 1, "chair": 1, "story_editor": 1, "writer": 1, "checks": 1, "save": 1}


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")  # the simulated crash
def test_after_a_restart_mid_stage_the_run_resumes_inside_that_stage_from_its_last_saved_step(env):
    config, transport, _ = env
    record_season(transport)

    def crash():
        raise SystemExit("pipeline closed")  # kills the worker like a closed process: the run stays 'running'

    hook(transport, "/2011/1/laps.json", crash)
    with TestClient(create_app(config)) as c:
        ok(c.get("/calendar/2011"))
        run_rounds(c, 1)
        wait_until(c, lambda q: "laps" in statuses(q["queue"][0]))
    transport.requests.clear()
    with TestClient(create_app(config)) as c:  # restart
        wait_until(c, idle)
        run = ok(c.get("/runs/1"))
    assert run["status"] == "needs_review"
    assert {s["name"]: s["attempts"] for s in run["stages"]} == {"season_dossier": 1, "data_sheet": 2, "weekend_research": 1, "evidence": 1, "council": 1, "outlier_recheck": 1, "chair": 1, "story_editor": 1, "writer": 1, "checks": 1, "save": 1}
    assert statuses(run)["results"] == ("succeeded", 1) and statuses(run)["laps"] == ("succeeded", 2)
    assert transport.requests[0].endswith("/2011/1/laps.json?limit=100&offset=0")  # picks up at the interrupted item
