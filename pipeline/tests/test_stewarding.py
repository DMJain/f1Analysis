"""Pipeline API seam: the Steward reviewer, its neutralisations in driver scoring, the bias log and the Stewarding tab.

Each test records agent replies on the fake AI CLI, runs a recorded race (test_compute.Race) and reads the run's
stewarding review and drivers through the API and the agents' prompts on the fake CLI.
"""

from contextlib import contextmanager

from fastapi.testclient import TestClient

from f1pipeline import storage
from f1pipeline.app import create_app
from tests.fakes.ai_cli import INCIDENTS, STEWARDS, TEAM_JUDGE, claude_result
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_data_resilience import record_circuit
from tests.test_driver_ratings import agent_input, ai, by_driver, finish  # noqa: F401 (ai is a fixture)
from tests.test_events import FIA, controlled, researched
from tests.test_incidents import calls, incident, party
from tests.test_runs_api import idle, ok, record_season, run_rounds, wait_until

# Default race: finish = grid = verstappen, perez, leclerc, sainz, albon, sargeant (numbers 1..6).

PENALTY = {"time": "2018-04-08 08:30:00", "lap": 6, "category": "Other", "flag": None, "driver_number": "3",
           "message": "FIA STEWARDS: 10 SECOND TIME PENALTY FOR CAR 3 (LEC) - CAUSING A COLLISION"}


def precedent(ref, source="finding", season=2018, panel=None):
    return {"source": source, "ref": ref, "description": f"comparable case {ref}", "season": season, "panel": panel}


def decision(verdict, drivers, effects=(), precedents=(), incident="I1", applied="in_race", overturned=None, panel=None, source="race_control"):
    return {"session": "race", "lap": 6, "kind": "penalty", "source": source, "description": f"{verdict} decision", "drivers": list(drivers),
            "incident": incident, "applied": applied, "decision": "10 s time penalty", "overturned": overturned, "panel": panel,
            "precedents": list(precedents), "rules": "2018 Sporting Regulations art. 38", "procedure": {"consistent": True, "note": "applied as usual"},
            "verdict": verdict, "effects": [{"driver": d, "positions": p, "note": "positions moved"} for d, p in effects], "cites": ["race_control"]}


def stewards_reply(ai, *decisions, match=STEWARDS):
    ai.reply(match, claude_result({"decisions": list(decisions)}))


def collision(ai):
    ai.reply(INCIDENTS, claude_result({"incidents": [incident(6, [party("leclerc", 60), party("sainz", 40)], "moderate", 1.0)]}))


def test_a_penalty_is_reviewed_after_the_incident_is_rated_and_a_too_harsh_verdict_neutralises_the_lost_position(env, ai):
    researched(ai, ("hamilton", "Hamilton got 5 seconds for a similar collision in Bahrain 2018."),
               ("vettel", "Vettel got 5 seconds for a similar collision in China 2018."))
    collision(ai)
    stewards_reply(ai, decision("too_harsh", ["leclerc"], effects=[("leclerc", -1), ("sainz", 1)],
                                precedents=[precedent("F1", panel="Mayer, Warwick"), precedent("F2"), precedent("F9")]))
    finish(ai)
    r = Race()
    r.race_control = [PENALTY]
    with ran(env, r, pages=[FIA]) as (c, _):
        review = ok(c.get("/runs/1/stewarding"))
        drivers = by_driver(c)
    order = [p for x in ai.calls for p in (INCIDENTS, STEWARDS) if x["stdin"].startswith(p)]
    assert order == [INCIDENTS, STEWARDS]  # the incident is rated before the verdict is read
    inp = agent_input(calls(ai, STEWARDS)[0])
    assert [x["id"] for x in inp["incidents"]] == ["I1"] and inp["race_control"][0]["driver"] == "leclerc"
    assert "STEWARDS" in inp["race_control"][0]["message"] and {f["id"] for f in inp["findings"]} == {"F1", "F2"}
    [s1] = review["decisions"]
    assert (s1["id"], s1["verdict"], [p["ref"] for p in s1["precedents"]]) == ("S1", "too_harsh", ["F1", "F2"])  # F9 doesn't resolve
    assert s1["precedents"][0]["panel"] == "Mayer, Warwick"
    assert [(e["driver"], e["adjust"]) for e in s1["effects"]] == [("leclerc", -1), ("sainz", 0)]  # too harsh neutralises only the loss
    assert controlled(drivers, "leclerc") == 2 and controlled(drivers, "sainz") == 4
    assert {"event": "S1 too_harsh", "adjust": -1, "ref": "race_control"} in drivers["leclerc"]["sessions"]["race"]["breakdown"]["neutralisations"]
    bias = review["bias_log"]
    assert bias["rows"] == [{"driver": "leclerc", "team": "ferrari", "nationality": "Monegasque", "verdict": "too_harsh", "decision": "S1"}]
    assert bias["counts"]["nationality"] == [{"subject": "Monegasque", "total": 1, "verdicts": {"too_harsh": 1}}]
    assert set(bias) == {"rows", "counts", "note"} and bias["note"].startswith("Counts only")  # never a bias claim


def test_too_few_precedents_neutralise_nothing_and_a_missed_call_needs_the_incident_judges_rating(env, ai):
    researched(ai, ("albon", "Albon was not investigated for the lap 6 move."), ("sainz", "Ocon got a penalty for the same move in 2018."))
    collision(ai)
    stewards_reply(ai, decision("too_lenient", ["leclerc"], effects=[("leclerc", 1)], precedents=[precedent("F2")]),
                   decision("missed", ["albon"], effects=[("albon", 1)], precedents=[precedent("F1"), precedent("F2")], source="missed"),
                   decision("missed", ["sargeant"], effects=[("sargeant", 1)], precedents=[precedent("F1"), precedent("F2")], incident=None, source="missed"))
    finish(ai)
    with ran(env, Race(), pages=[FIA]) as (c, _):
        review = ok(c.get("/runs/1/stewarding"))
        drivers = by_driver(c)
    s1, s2 = review["decisions"]  # the missed call on sargeant has no incident rating behind it: dropped
    assert (s1["verdict"], s1["proposed"], s1["effects"][0]["adjust"]) == ("insufficient precedent", "too_lenient", 0)
    assert controlled(drivers, "leclerc") == 3
    assert (s2["verdict"], s2["flagged"], controlled(drivers, "albon")) == ("missed", True, 6)  # the gain is neutralised: P5 -> P6
    assert drivers["albon"]["sessions"]["race"]["notes"]["flags"] == ["stewarding S2: missed (flagged)"]
    assert [r["verdict"] for r in review["bias_log"]["rows"]] == ["insufficient precedent", "missed"]


def test_a_post_race_penalty_neutralises_within_the_before_and_after_results_and_an_overturned_decision_notes_the_original(env, ai):
    researched(ai, ("x", "Case one."), ("y", "Case two."))
    collision(ai)
    stewards_reply(ai, decision("too_harsh", ["sainz"], effects=[("sainz", -3)], precedents=[precedent("F1"), precedent("F2")], applied="post_race",
                                overturned={"original": "drive-through penalty", "by": "review"}))
    finish(ai)
    r = Race()
    r.classified = ["verstappen", "perez", "leclerc", "albon", "sainz", "sargeant"]  # sainz P4 on track, P5 after a post-race 5 s
    with ran(env, r, pages=[FIA]) as (c, _):
        review = ok(c.get("/runs/1/stewarding"))
        drivers = by_driver(c)
    [s1] = review["decisions"]
    assert s1["effects"][0]["adjust"] == -1  # only the one place the post-race penalty actually cost
    assert controlled(drivers, "sainz") == 4
    assert (s1["decision"], s1["overturned"]["original"]) == ("10 s time penalty", "drive-through penalty")


def test_a_post_session_penalty_without_an_on_track_order_neutralises_nothing_and_is_flagged(env, ai):
    researched(ai, ("x", "Case one."), ("y", "Case two."))
    stewards_reply(ai, {**decision("too_harsh", ["sainz"], effects=[("sainz", -3)], precedents=[precedent("F1"), precedent("F2")], applied="post_race"),
                        "session": "qualifying"})
    finish(ai)
    with ran(env, Race(), pages=[FIA]) as (c, _):
        review = ok(c.get("/runs/1/stewarding"))
        drivers = by_driver(c)
    [s1] = review["decisions"]
    assert (s1["verdict"], s1["effects"][0]["adjust"], s1["flagged"]) == ("too_harsh", 0, True)  # §8: no on-track order in qualifying
    assert "stewarding S1: too_harsh (flagged)" in drivers["sainz"]["sessions"]["qualifying"]["notes"]["flags"]


@contextmanager
def season(env, race):
    """Run round 1 twice (v1, then a re-rate v2), then the recorded race as round 2: runs 1, 2 and 3."""
    config, transport, _ = env
    record_season(transport, race.season)
    record_circuit(transport, race.season - 1, 1)
    race.record(transport, config.fastf1)
    with TestClient(create_app(config)) as c:
        ok(c.get(f"/calendar/{race.season}"))
        for _ in range(2):
            run_rounds(c, 1, season=race.season)
            wait_until(c, idle)
        yield c


def test_own_analysed_decisions_come_first_as_precedents_in_their_published_version(env, ai):
    stewards_reply(ai, decision("too_harsh", ["alonso"], panel="Panel A"), match='"rated": "stewarding:2018/1"')
    stewards_reply(ai, decision("too_harsh", ["leclerc"], effects=[("leclerc", -1)],
                                precedents=[precedent("F1"), precedent("2018/1 S1", "own"), precedent("2017/3 S1", "own")]),
                   match='"rated": "stewarding:2018/2"')
    collision(ai)
    finish(ai)
    with season(env, Race()) as c:
        ok(c.post("/runs/1/publish", json={"confirm": True}))  # v1 published (an older version); the re-rated v2 awaits review
        with storage.connect(env[0].db_path) as conn:
            conn.execute("UPDATE stewarding SET record = replace(record, 'Panel A', 'Panel B') WHERE run_id = 2")
        run_rounds(c, 2, season=2018)
        wait_until(c, idle)
        review = ok(c.get("/runs/3/stewarding"))
    inp = agent_input(next(x for x in calls(ai, STEWARDS) if '"rated": "stewarding:2018/2"' in x["stdin"]))
    assert [(p["ref"], p["panel"]) for p in inp["own_precedents"]] == [("2018/1 S1", "Panel A")]  # the published version only
    [s1] = review["decisions"]
    refs = [(p["ref"], p["source"], p.get("panel")) for p in s1["precedents"]]
    assert refs == [("2018/1 S1", "own", "Panel A")]  # resolved from the published version; the unknown 2017 ref and F1 are dropped
    assert s1["verdict"] == "insufficient precedent"
    alonso = next(x for x in review["bias_log"]["counts"]["driver"] if x["subject"] == "alonso")
    assert alonso["total"] == 1  # the log counts each round once: its published version


def test_the_team_judge_sees_a_teammate_collision_with_its_cost_to_the_team(env, ai):
    ai.reply(INCIDENTS, claude_result({"incidents": [
        incident(9, [party("leclerc", 60), party("sainz", 40)], "moderate", 1.0, team_cost={"band": "major", "impact": 2.0}),
        incident(4, [party("sargeant", 100)], "moderate", 1.0)]}))
    finish(ai)
    with ran(env, Race()):
        pass
    team = {agent_input(x)["rated"]: agent_input(x) for x in calls(ai, TEAM_JUDGE)}
    [mates] = team["team:ferrari"]["teammate_incidents"]
    assert (mates["id"], mates["team_cost"]) == ("I1", {"band": "major", "impact": 2.0})
    assert team["team:williams"]["teammate_incidents"] == []
