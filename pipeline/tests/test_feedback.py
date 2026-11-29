"""Pipeline API seam: owner feedback re-runs and calibration notes.

Each test records a race (test_compute.Race), runs it as run 1, gives feedback through the API and reads the result back.
"""

import json

from f1pipeline import storage

from tests.fakes.ai_cli import judgment
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_driver_ratings import agent_input, ai, by_driver, finish, judge_for  # noqa: F401 (ai is a fixture)
from tests.test_review_actions import rated
from tests.test_runs_api import idle, ok, wait_until

VER_RACE = {"kind": "driver", "subject": "verstappen", "session": "race"}
NOTE = "Max was told to hold position, so the pass doesn't count as racecraft."


def give(c, run_id=1, **body):
    new = ok(c.post(f"/runs/{run_id}/feedback", json=body))["run_id"]
    wait_until(c, idle)
    run = ok(c.get(f"/runs/{new}"))
    assert run["status"] == "needs_review", run["error"]
    return run


def test_feedback_on_a_rating_reruns_only_its_judge_with_the_note_and_the_new_version_links_to_it_and_shows_the_diff(env, ai):
    judge_for(ai, "verstappen:race", judgment(racecraft=1), once=True)
    judge_for(ai, "verstappen:race", judgment(racecraft=0))
    finish(ai)
    with ran(env, Race()) as (c, _):
        assert c.post("/runs/1/feedback", json={**VER_RACE, "text": " "}).status_code == 422
        assert c.post("/runs/1/feedback", json={**VER_RACE, "subject": "nobody", "text": NOTE}).status_code == 422
        seen = len(ai.calls)
        run = give(c, **VER_RACE, text=NOTE)
        new_calls = ai.calls[seen:]
        history = ok(c.get(f"/runs/{run['id']}/feedback"))["feedback"]
        compare = ok(c.get(f"/runs/compare?a=1&b={run['id']}"))
    assert (run["version"], run["reason"], run["parent_run_id"]) == (2, "feedback", 1)
    # only that judge, plus what reads its changed score: his writer, the race writer and the Auditor
    assert rated(new_calls) == ["audit:draft", "verstappen", "verstappen:race", "writer:race"]
    judge = next(c for c in new_calls if agent_input(c).get("rated") == "verstappen:race")
    assert agent_input(judge)["owner_feedback"] == [NOTE] and "owner feedback" in judge["stdin"].lower()
    assert [(f["run_id"], f["on_run_id"], f["subject"], f["session"], f["text"]) for f in history] == [(run["id"], 1, "verstappen", "race", NOTE)]
    changed = {(r["subject"], r["session"]): r for r in compare["rows"] if r["changed"]}
    assert changed[("verstappen", "race")]["b"]["score"] < changed[("verstappen", "race")]["a"]["score"]


def test_feedback_on_a_reason_or_the_race_story_reruns_only_that_writer_and_is_kept_out_of_the_ratings(env, ai):
    finish(ai)
    config = env[0]
    with ran(env, Race()) as (c, _):
        seen = len(ai.calls)
        two = give(c, kind="team", subject="ferrari", field="one_liner", text="Say the strategy call cost them the podium.")
        first = rated(ai.calls[seen:])
        seen = len(ai.calls)
        three = give(c, two["id"], kind="race", subject="race", field="paragraph", text="The story should open with the start.")
        second = ai.calls[seen:]
        history = ok(c.get(f"/runs/{three['id']}/feedback"))["feedback"]
        with storage.connect(config.db_path) as conn:
            stored = json.dumps([dict(r) for r in conn.execute("SELECT * FROM ratings")])
    assert first == ["writer:team:ferrari"]
    assert rated(second) == ["writer:race"]  # the earlier feedback still applies to this version: its writer output is reused
    assert [f["field"] for f in history] == ["one_liner", "paragraph"]
    assert "strategy call" not in stored and "open with the start" not in stored  # feedback lives in its own table


def test_remembered_feedback_becomes_a_calibration_note_in_matching_later_runs_and_each_run_records_the_notes_it_used(env, ai):
    finish(ai)
    with ran(env, Race()) as (c, _):
        assert c.post("/runs/1/feedback", json={**VER_RACE, "text": NOTE, "remember": {"agent": " "}}).status_code == 422
        out = ok(c.post("/runs/1/feedback", json={**VER_RACE, "text": NOTE, "remember": {"agent": "driver_judge", "driver": "verstappen"}}))
        assert c.post("/runs/1/feedback", json={**VER_RACE, "text": "x"}).status_code == 409  # the round has a run queued
        wait_until(c, idle)
        elsewhere = ok(c.post(f"/runs/{out['run_id']}/feedback", json={  # a circuit with no analysed races yet
            "kind": "team", "subject": "ferrari", "field": "one_liner", "text": "Name the floor.", "remember": {"agent": "writer", "circuit": "monza"}}))
        wait_until(c, idle)
        seen = len(ai.calls)
        later = ok(c.post(f"/runs/{elsewhere['run_id']}/rerun", json={"driver": "verstappen"}))["run_id"]
        wait_until(c, idle)
        calls = ai.calls[seen:]
        runs = [ok(c.get(f"/runs/{i}")) for i in (out["run_id"], later)]
        notes = ok(c.get("/settings/calibration-notes"))["notes"]
    noted = {agent_input(x)["rated"]: agent_input(x).get("calibration_notes") for x in calls}
    assert noted["verstappen:race"] == [{"id": out["calibration_note_id"], "note": NOTE}]
    assert "verstappen" in noted and noted["verstappen"] is None  # his writer: the monza writer note waits for monza
    assert [r["calibration_notes"] for r in runs] == [[], [out["calibration_note_id"]]]  # made by that run: applies after it
    assert [(n["agent"], n["driver"], n["circuit"], n["active"]) for n in notes] == [("driver_judge", "verstappen", None, True), ("writer", None, "monza", True)]


def test_settings_edits_and_switches_off_notes_and_warns_when_two_active_notes_share_a_scope(env, ai):
    finish(ai)
    scope = {"agent": "driver_judge", "driver": "verstappen"}
    with ran(env, Race()) as (c, _):
        two = ok(c.post("/runs/1/feedback", json={**VER_RACE, "text": "Count the pass.", "remember": scope}))
        wait_until(c, idle)
        three = ok(c.post(f"/runs/{two['run_id']}/feedback", json={**VER_RACE, "text": "Don't count the pass.", "remember": scope}))
        wait_until(c, idle)
        notes = ok(c.get("/settings/calibration-notes"))["notes"]
        assert c.patch("/settings/calibration-notes/99", json={"active": False}).status_code == 404
        assert c.patch(f"/settings/calibration-notes/{notes[0]['id']}", json={"text": " "}).status_code == 422
        seen = len(ai.calls)
        ok(c.post(f"/runs/{three['run_id']}/rerun", json={"driver": "verstappen"}))
        wait_until(c, idle)
        both = next(x for x in ai.calls[seen:] if agent_input(x).get("rated") == "verstappen:race")
        edited = ok(c.patch(f"/settings/calibration-notes/{notes[0]['id']}", json={"text": "Count the pass, he was faster.", "active": False}))["notes"]
    assert [n["conflicts"] for n in notes] == [[notes[1]["id"]], [notes[0]["id"]]]
    assert "newest one wins" in notes[0]["warning"]
    assert [n["note"] for n in agent_input(both)["calibration_notes"]] == ["Don't count the pass.", "Count the pass."]  # newest first
    assert "the newer one wins" in both["stdin"]
    assert [(n["text"], n["active"], n["warning"]) for n in edited] == [("Count the pass, he was faster.", False, None), ("Don't count the pass.", True, None)]


def test_feedback_on_a_fact_goes_to_research_as_an_owner_observation_and_not_into_the_judges_input(env, ai):
    finish(ai)
    fact = "Verstappen started from the pit lane."
    with ran(env, Race()) as (c, _):
        seen = len(ai.calls)
        run = give(c, **VER_RACE, text=fact, fact=True)
        calls = ai.calls[seen:]
        findings = ok(c.get(f"/runs/{run['id']}/findings"))["findings"]
    research = [agent_input(x) for x in calls if "You are the Researcher" in x["stdin"]]
    assert any(fact in q["question"] for i in research for q in i["questions"])
    assert [(f["origin"], f["kind"], f["status"]) for f in findings if f["statement"] == fact] == [("owner", "claim", "unverified")]
    assert all("owner_feedback" not in agent_input(x) for x in calls)
