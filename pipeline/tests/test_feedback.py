"""Pipeline API seam: owner feedback re-runs and calibration notes.

Each test records a race (test_compute.Race), runs it as run 1, gives feedback through the API and reads the result back.
"""

import json

from f1pipeline import storage

from tests.fakes.ai_cli import CHAIR, CHAIR_DRIVERS, CHAIR_ROUND, COUNCIL, RESEARCH, RETRIEVER, SIX, WRITER, WRITER_ARTICLE, chair_round, claude_result, council, only, subset
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_runs_api import idle, ok, wait_until
from tests.test_staged_run import agent_input, ai, by_driver, council_calls, finish  # noqa: F401 (ai is a fixture)

VER = {"kind": "driver", "subject": "verstappen", "session": "weekend"}
NOTE = "Max was told to hold position, so the pass doesn't count as racecraft."


def give(c, run_id=1, **body):
    new = ok(c.post(f"/runs/{run_id}/feedback", json=body))["run_id"]
    wait_until(c, idle)
    run = ok(c.get(f"/runs/{new}"))
    assert run["status"] == "needs_review", run["error"]
    return run


def test_feedback_on_one_driver_reruns_only_that_drivers_council_calls_and_chair_verdict_and_copies_the_others(env, ai):
    ai.reply(only("verstappen"), claude_result(subset(["verstappen"], verstappen=8)))  # the five members' re-run of verstappen
    ai.reply(COUNCIL, claude_result(council(SIX, verstappen=9, perez=7)))
    finish(ai)
    with ran(env, Race()) as (c, _):
        assert c.post("/runs/1/feedback", json={**VER, "text": " "}).status_code == 422
        assert c.post("/runs/1/feedback", json={**VER, "subject": "nobody", "text": NOTE}).status_code == 422
        first = len(ai.calls)
        run = give(c, **VER, text=NOTE)
        history = ok(c.get(f"/runs/{run['id']}/feedback"))["feedback"]
        compare = ok(c.get(f"/runs/compare?a=1&b={run['id']}"))
        verdicts = [ok(c.get(f"/runs/{i}/verdicts")) for i in (1, run["id"])]
    assert (run["version"], run["reason"], run["parent_run_id"]) == (2, "feedback", 1)
    again = ai.calls[first:]
    members = [x for x in again if COUNCIL in x["stdin"]]
    assert len(members) == 5 and len(council_calls(ai)) == 10  # all five members, once each
    assert all((agent_input(x)["drivers"], agent_input(x)["teams"], agent_input(x)["owner_feedback"]) == (["verstappen"], {}, [NOTE]) for x in members)
    assert all("owner feedback" in x["stdin"].lower() for x in members)
    chair = [x for x in again if CHAIR in x["stdin"]]
    assert [CHAIR_DRIVERS in x["stdin"] for x in chair] == [True]  # no round verdicts call: teams, race and headline are copied
    assert agent_input(chair[0])["drivers"] == ["verstappen"] and agent_input(chair[0])["owner_feedback"] == [NOTE]
    assert sorted(WRITER_ARTICLE in x["stdin"] for x in again if WRITER in x["stdin"]) == [False, False, True]  # the Writer tells it again
    assert not any(RETRIEVER in x["stdin"] or RESEARCH in x["stdin"] for x in again)
    assert {s["name"]: s["attempts"] for s in run["stages"]} == {"season_dossier": 1, "data_sheet": 0, "weekend_research": 0, "evidence": 0, "council": 1, "outlier_recheck": 1, "chair": 1, "story_editor": 1, "writer": 1, "checks": 1, "save": 1}  # the data sheet is copied
    assert [(f["run_id"], f["on_run_id"], f["subject"], f["session"], f["text"]) for f in history] == [(run["id"], 1, "verstappen", "weekend", NOTE)]
    changed = {(r["subject"], r["session"]) for r in compare["rows"] if r["changed"]}
    assert changed == {("verstappen", s) for s in ("qualifying", "race", "weekend")}  # every other driver, team and the race unchanged
    rows = {(r["subject"], r["session"]): r for r in compare["rows"]}
    assert (rows[("verstappen", "weekend")]["a"]["score"], rows[("verstappen", "weekend")]["b"]["score"]) == (9, 8)
    assert rows[("perez", "weekend")]["b"]["score"] == 7
    assert verdicts[0] == verdicts[1]  # the headline and stewarding are copied


def test_overrides_eye_tests_and_text_edits_are_carried_to_the_feedback_version_with_a_check_where_the_value_changed(env, ai):
    ai.reply(only("verstappen"), claude_result(subset(["verstappen"], verstappen=8)))
    ai.reply(COUNCIL, claude_result(council(SIX, verstappen=9, perez=7)))
    finish(ai)
    perez = {"kind": "driver", "subject": "perez", "session": "weekend"}
    with ran(env, Race()) as (c, _):
        ok(c.post("/runs/1/actions", json={**perez, "action": "override", "value": 5, "reason": "he binned it in practice too"}))
        ok(c.post("/runs/1/actions", json={**perez, "action": "edit", "field": "one_liner", "value": "Perez had no answer."}))
        ok(c.post("/runs/1/actions", json={**VER, "action": "eye_test", "value": -1, "reason": "the onboard says otherwise"}))
        run = give(c, **VER, text=NOTE)
        drivers = by_driver(c, run["id"])
        actions = ok(c.get(f"/runs/{run['id']}/actions"))["actions"]
    p, v = drivers["perez"]["sessions"]["weekend"], drivers["verstappen"]["sessions"]["weekend"]
    assert (p["score"], p["one_liner"], p["breakdown"]["review"]["override"]["check"]) == (5, "Perez had no answer.", None)
    assert (v["score"], v["breakdown"]["review"]["computed"]["score"]) == (7, 8)  # the eye test applies to the new score...
    assert [(a["subject"], a["action"], a["carried_from"] is not None, a["check_note"]) for a in actions] == [
        ("perez", "override", True, None), ("perez", "edit", True, None), ("verstappen", "eye_test", True, "check: underlying value changed")]  # ...flagged


def test_a_headline_edit_is_kept_next_to_the_original_carried_to_new_versions_recorded_in_the_season_and_published(env, ai):
    finish(ai)
    config = env[0]
    race = {"kind": "race", "subject": "race", "session": "race"}
    edit = {**race, "action": "edit", "field": "headline", "value": "Max, untouchable"}
    with ran(env, Race()) as (c, _):
        assert c.post("/runs/1/actions", json={**edit, "value": " "}).status_code == 422
        assert c.post("/runs/1/actions", json={**VER, "action": "edit", "field": "headline", "value": "x"}).status_code == 422  # the race's only
        ok(c.post("/runs/1/actions", json=edit))
        one = ok(c.get("/runs/1"))
        dossier = ok(c.get("/seasons/2018/dossier"))
        actions = ok(c.get("/runs/1/actions"))["actions"]
        run = give(c, **VER, text=NOTE)
        ok(c.post(f"/runs/{run['id']}/publish", json={}))
        two = ok(c.get(f"/runs/{run['id']}/verdicts"))
    exported = json.loads((config.export_dir / "rounds/2018-2.json").read_text(encoding="utf-8"))
    assert one["headline"] == "Max, untouchable"
    assert [(a["field"], a["old"], a["new"]) for a in actions] == [("headline", "Verstappen in a class of his own", "Max, untouchable")]
    assert dossier["rounds"][0]["headline"] == "Max, untouchable"
    assert two["headline"] == exported["headline"] == "Max, untouchable"


def test_feedback_on_a_team_reruns_that_teams_council_scores_and_chair_verdict_and_keeps_the_race_and_headline(env, ai):
    ai.reply(only(), claude_result(subset((), ["ferrari"], teams={"ferrari": 4})))
    ai.reply('"teams": [\n  "ferrari"\n ]', claude_result(chair_round(headline="Ferrari fumble it")))  # the Chair's round call for ferrari
    ai.reply(COUNCIL, claude_result(council(SIX, teams={"ferrari": 7})))
    finish(ai)
    with ran(env, Race()) as (c, _):
        first = len(ai.calls)
        run = give(c, kind="team", subject="ferrari", session="race", text="The double-stack cost Sainz a place.")
        compare = ok(c.get(f"/runs/compare?a=1&b={run['id']}"))
        headline = ok(c.get(f"/runs/{run['id']}/verdicts"))["headline"]
    again = ai.calls[first:]
    members = [x for x in again if COUNCIL in x["stdin"]]
    assert len(members) == 5 and all((agent_input(x)["drivers"], list(agent_input(x)["teams"])) == ([], ["ferrari"]) for x in members)
    chair = [x for x in again if CHAIR in x["stdin"]]
    assert [CHAIR_ROUND in x["stdin"] for x in chair] == [True] and agent_input(chair[0])["teams"] == ["ferrari"]
    assert agent_input(chair[0])["owner_feedback"] == ["The double-stack cost Sainz a place."]
    assert {(r["kind"], r["subject"]) for r in compare["rows"] if r["changed"]} == {("team", "ferrari")}
    assert headline == "Verstappen in a class of his own"  # the race's verdicts are the parent's


def test_calibration_notes_reach_the_chair_and_team_scoped_council_calls_where_they_match_and_the_run_records_them(env, ai):
    ai.reply(only(), claude_result(subset((), ["ferrari"])))
    finish(ai)
    with ran(env, Race()) as (c, _):
        chair = ok(c.post("/runs/1/feedback", json={**VER, "text": "Name the car's level first.", "remember": {"agent": "chair", "driver": "verstappen"}}))
        wait_until(c, idle)
        team = ok(c.post(f"/runs/{chair['run_id']}/feedback", json={
            "kind": "team", "subject": "ferrari", "text": "Strategy is the team's.", "remember": {"agent": "council", "team": "ferrari"}}))
        wait_until(c, idle)
        first = len(ai.calls)
        later = ok(c.post(f"/runs/{team['run_id']}/rerun", json={"driver": "verstappen"}))["run_id"]
        wait_until(c, idle)
        used = ok(c.get(f"/runs/{later}"))["calibration_notes"]
    again = ai.calls[first:]
    notes = lambda match: [[n["id"] for n in agent_input(x).get("calibration_notes", [])] for x in again if match in x["stdin"]]
    assert notes(CHAIR_DRIVERS) == [[chair["calibration_note_id"]]] and notes(CHAIR_ROUND) == [[]]
    assert notes(COUNCIL) == [[team["calibration_note_id"]]] * 5
    assert sorted(used) == sorted([chair["calibration_note_id"], team["calibration_note_id"]])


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
