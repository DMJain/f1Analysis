"""Pipeline API seam: owner feedback re-runs and calibration notes.

Each test records a race (test_compute.Race), runs it as run 1, gives feedback through the API and reads the result back.
"""

import json

from f1pipeline import storage

from tests.fakes.ai_cli import COUNCIL, SIX, claude_result, council
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_runs_api import idle, ok, wait_until
from tests.test_staged_run import agent_input, ai, council_calls, finish  # noqa: F401 (ai is a fixture)

VER = {"kind": "driver", "subject": "verstappen", "session": "weekend"}
NOTE = "Max was told to hold position, so the pass doesn't count as racecraft."


def give(c, run_id=1, **body):
    new = ok(c.post(f"/runs/{run_id}/feedback", json=body))["run_id"]
    wait_until(c, idle)
    run = ok(c.get(f"/runs/{new}"))
    assert run["status"] == "needs_review", run["error"]
    return run


def test_feedback_on_a_rating_reruns_the_council_with_the_note_and_the_new_version_links_to_it_and_shows_the_diff(env, ai):
    for _ in range(5):  # the five members' first run
        ai.reply(COUNCIL, claude_result(council(SIX, verstappen=9)), once=True)
    ai.reply(COUNCIL, claude_result(council(SIX, verstappen=8)))
    finish(ai)
    with ran(env, Race()) as (c, _):
        assert c.post("/runs/1/feedback", json={**VER, "text": " "}).status_code == 422
        assert c.post("/runs/1/feedback", json={**VER, "subject": "nobody", "text": NOTE}).status_code == 422
        run = give(c, **VER, text=NOTE)
        history = ok(c.get(f"/runs/{run['id']}/feedback"))["feedback"]
        compare = ok(c.get(f"/runs/compare?a=1&b={run['id']}"))
    assert (run["version"], run["reason"], run["parent_run_id"]) == (2, "feedback", 1)
    calls = council_calls(ai)
    assert len(calls) == 10 and all("owner_feedback" not in agent_input(x) for x in calls[:5])
    assert all(agent_input(x)["owner_feedback"] == [NOTE] and "owner feedback" in x["stdin"].lower() for x in calls[5:])  # every member gets it
    assert {s["name"]: s["attempts"] for s in run["stages"]} == {"season_dossier": 1, "data_sheet": 0, "weekend_research": 0, "evidence": 0, "council": 1, "outlier_recheck": 1, "chair": 1, "writer": 1, "checks": 1, "save": 1}  # the data sheet is copied
    assert [(f["run_id"], f["on_run_id"], f["subject"], f["session"], f["text"]) for f in history] == [(run["id"], 1, "verstappen", "weekend", NOTE)]
    changed = {(r["subject"], r["session"]): r for r in compare["rows"] if r["changed"]}
    assert changed[("verstappen", "weekend")]["b"]["score"] < changed[("verstappen", "weekend")]["a"]["score"]


def test_feedback_on_a_reason_reruns_the_council_that_wrote_it_and_is_kept_out_of_the_ratings(env, ai):
    finish(ai)
    config = env[0]
    with ran(env, Race()) as (c, _):
        two = give(c, **VER, field="one_liner", text="Say the strategy call cost him the win.")
        three = give(c, two["id"], **VER, field="one_liner", text="And open with the start.")
        history = ok(c.get(f"/runs/{three['id']}/feedback"))["feedback"]
        with storage.connect(config.db_path) as conn:
            stored = json.dumps([dict(r) for r in conn.execute("SELECT * FROM ratings")])
    assert [agent_input(x).get("owner_feedback") for x in council_calls(ai)] == [None] * 5 + [["Say the strategy call cost him the win."]] * 5 + [
        ["Say the strategy call cost him the win.", "And open with the start."]] * 5
    assert [f["field"] for f in history] == ["one_liner", "one_liner"]
    assert "strategy call" not in stored and "open with the start" not in stored  # feedback lives in its own table


def test_remembered_feedback_becomes_a_calibration_note_in_matching_later_runs_and_each_run_records_the_notes_it_used(env, ai):
    finish(ai)
    with ran(env, Race()) as (c, _):
        assert c.post("/runs/1/feedback", json={**VER, "text": NOTE, "remember": {"agent": " "}}).status_code == 422
        out = ok(c.post("/runs/1/feedback", json={**VER, "text": NOTE, "remember": {"agent": "council", "driver": "verstappen"}}))
        assert c.post("/runs/1/feedback", json={**VER, "text": "x"}).status_code == 409  # the round has a run queued
        wait_until(c, idle)
        elsewhere = ok(c.post(f"/runs/{out['run_id']}/feedback", json={  # a circuit with no analysed races yet
            **VER, "field": "one_liner", "text": "Name the floor.", "remember": {"agent": "council", "circuit": "monza"}}))
        wait_until(c, idle)
        later = ok(c.post(f"/runs/{elsewhere['run_id']}/rerun", json={"driver": "verstappen"}))["run_id"]
        wait_until(c, idle)
        runs = [ok(c.get(f"/runs/{i}")) for i in (out["run_id"], later)]
        notes = ok(c.get("/settings/calibration-notes"))["notes"]
    last = agent_input(council_calls(ai)[-1])
    assert last["calibration_notes"] == [{"id": out["calibration_note_id"], "note": NOTE}]  # the monza note waits for monza
    assert [r["calibration_notes"] for r in runs] == [[], [out["calibration_note_id"]]]  # made by that run: applies after it
    assert [(n["agent"], n["driver"], n["circuit"], n["active"]) for n in notes] == [("council", "verstappen", None, True), ("council", None, "monza", True)]


def test_settings_edits_and_switches_off_notes_and_warns_when_two_active_notes_share_a_scope(env, ai):
    finish(ai)
    scope = {"agent": "council", "driver": "verstappen"}
    with ran(env, Race()) as (c, _):
        two = ok(c.post("/runs/1/feedback", json={**VER, "text": "Count the pass.", "remember": scope}))
        wait_until(c, idle)
        three = ok(c.post(f"/runs/{two['run_id']}/feedback", json={**VER, "text": "Don't count the pass.", "remember": scope}))
        wait_until(c, idle)
        notes = ok(c.get("/settings/calibration-notes"))["notes"]
        assert c.patch("/settings/calibration-notes/99", json={"active": False}).status_code == 404
        assert c.patch(f"/settings/calibration-notes/{notes[0]['id']}", json={"text": " "}).status_code == 422
        ok(c.post(f"/runs/{three['run_id']}/rerun", json={"driver": "verstappen"}))
        wait_until(c, idle)
        both = council_calls(ai)[-1]
        edited = ok(c.patch(f"/settings/calibration-notes/{notes[0]['id']}", json={"text": "Count the pass, he was faster.", "active": False}))["notes"]
    assert [n["conflicts"] for n in notes] == [[notes[1]["id"]], [notes[0]["id"]]]
    assert "newest one wins" in notes[0]["warning"]
    assert [n["note"] for n in agent_input(both)["calibration_notes"]] == ["Don't count the pass.", "Count the pass."]  # newest first
    assert "the newer one wins" in both["stdin"]
    assert [(n["text"], n["active"], n["warning"]) for n in edited] == [("Count the pass, he was faster.", False, None), ("Don't count the pass.", True, None)]


def test_feedback_on_a_fact_is_kept_for_research_and_never_reaches_the_council(env, ai):
    finish(ai)
    fact = "Verstappen started from the pit lane."
    with ran(env, Race()) as (c, _):
        run = give(c, **VER, text=fact, fact=True)
        history = ok(c.get(f"/runs/{run['id']}/feedback"))["feedback"]
    assert [(f["text"], f["fact"]) for f in history] == [(fact, True)]
    assert all("owner_feedback" not in agent_input(x) for x in council_calls(ai))
    assert len(council_calls(ai)) == 5  # nothing the council reads changed: its saved output is reused
