"""Pipeline API seam: the Benchmark (framework §3), the Ceiling into scoring, and the Benchmark tab.

Each test records Benchmark replies per decision point on the fake AI CLI, runs a recorded race (test_compute.Race)
and reads the Benchmark calls' input slices, GET /runs/{id}/benchmark and the driver ratings.
"""

import pytest

from tests.fakes.ai_cli import BENCHMARK, CONTEXT, PASSES, claude_result, judgment
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_driver_ratings import agent_input, ai, by_driver, finish, judge_calls, judge_for  # noqa: F401 (ai is a fixture)
from tests.test_events import FIA, event, events_reply, researched
from tests.test_incidents import overtakes
from tests.test_runs_api import ok

# Default race: finish = grid = verstappen, perez, leclerc, sainz, albon, sargeant. Expected: red bull P1-2, ferrari P3-4, williams P5-6.


def at(ai, lap, ceilings=(), decisions=()):
    ai.reply(f'"decision_point": "lap {lap}"', claude_result({"ceilings": list(ceilings), "decisions": list(decisions), "cites": ["laps"]}))


def ceiling(subject, top, bottom, basis="car pace and grid slot"):
    return {"subject": subject, "range": [top, bottom], "basis": basis, "cites": ["pre_race.grid"]}


def decision(subject, lap, area, ideal, real, kind="driver", diverged=True, positions=None, time_s=None):
    return {"subject": subject, "kind": kind, "lap": lap, "area": area, "ideal": ideal, "real": real, "diverged": diverged,
            "expected_value": f"{ideal}: best expected outcome with what was known then", "cost_positions": positions, "cost_s": time_s,
            "cites": ["laps"]}


def bench_calls(ai):
    return {agent_input(c)["decision_point"]: c for c in ai.calls if BENCHMARK in c["stdin"]}


def wet_race():
    """Perez stops on lap 6 for hards, a safety car on lap 8, race control warns of rain on lap 7 and calls it on lap 10."""
    r = Race()
    r.pits = {"perez": [6]}
    r.compounds["perez"] = [("MEDIUM", 6), ("HARD", 12)]
    r.status = {8: "4"}

    def before(_, fastf1):
        fastf1.sessions[(r.season, r.rnd, "R")]["race_control"] = [
            {"time": "0", "lap": 7, "category": "Other", "flag": None, "message": "RISK OF RAIN FOR TURN 3 IS 40%", "driver_number": None},
            {"time": "0", "lap": 10, "category": "Other", "flag": None, "message": "RAIN IN TURN 3", "driver_number": None}]
    return r, before


def test_each_decision_point_sees_only_data_up_to_that_lap_and_the_prompt_holds_the_section_3_limits(env, ai):
    events_reply(ai, event("hit_by_car", "leclerc", -1, lap=4, other_fault_share=1, note="front wing damaged, finished P3"))
    finish(ai)
    r, before = wet_race()
    with ran(env, r, before) as (c, _):
        points = ok(c.get("/runs/1/benchmark"))["decision_points"]
    calls = bench_calls(ai)
    # the start, leclerc's damage, perez's stop and the safety car
    assert sorted(calls) == ["lap 0", "lap 4", "lap 6", "lap 8"] and [p["lap"] for p in points] == [0, 4, 6, 8]
    prompt = calls["lap 0"]["stdin"]
    for limit in ("**Information:**", "**Physical:**", "**Car:**", "**Tyres and energy:**", "**Rules:**", "**Racing:**", "**Probability:**"):
        assert limit in prompt
    assert "4.2 Racecraft in context" in prompt  # overtaking difficulty
    for name, call in calls.items():
        lap, inp = int(name.split()[1]), agent_input(call)
        assert inp["laps"] == [] if lap == 0 else [l["lap"] for l in inp["laps"]] == list(range(1, lap + 1))
        assert all(s["lap"] <= lap for s in inp["pit_stops"]) and all(m["lap"] <= lap for m in inp["race_control"])
        assert all(e["lap"] <= lap for e in inp["events"]) and all(x <= lap for v in inp["neutralisations"].values() for x in v)
        # no outcome: no results table, no finishing status, no event effects, no whole-race pace or weather summary
        assert not {"results", "position_changes", "expected", "weather"} & set(inp) and '"Finished"' not in call["stdin"]
        assert "finished P3" not in call["stdin"] and all("positions" not in e for e in inp["events"])
    eight = agent_input(calls["lap 8"])
    # the weather call is judged on what race control had said by that lap, and on the tyres the field was on
    assert [m["message"] for m in eight["race_control"]] == ["RISK OF RAIN FOR TURN 3 IS 40%"]
    assert eight["laps"][6]["drivers"]["perez"]["compound"] == "HARD" and eight["neutralisations"]["safety_car"] == [8]
    assert [s["driver"] for s in agent_input(calls["lap 6"])["pit_stops"]] == ["perez"] and agent_input(calls["lap 4"])["pit_stops"] == []
    assert [e["type"] for e in agent_input(calls["lap 4"])["events"]] == ["hit_by_car"]


def test_a_post_decision_outcome_in_the_context_card_never_reaches_a_benchmark_call(env, ai):
    researched(ai, ("ferrari", "Ferrari brought a new floor."), ("ferrari", "Leclerc let Sainz past on lap 30 on team orders."))
    field = lambda value, *cites: {"value": value, "cites": list(cites)}
    ai.reply(CONTEXT, claude_result({"teams": {"ferrari": {"upgrades": field("new floor", "F1"), "team_orders": field("Leclerc let Sainz past on lap 30", "F2")}},
                                     "drivers": {}}))
    finish(ai)
    with ran(env, Race(), pages=[FIA]):
        pass
    calls = bench_calls(ai)
    assert calls and all("let Sainz past" not in c["stdin"] for c in calls.values())
    assert agent_input(calls["lap 0"])["pre_race"]["context"]["teams"]["ferrari"]["upgrades"]["value"] == "new floor"  # pre-race facts still go in


def test_the_tab_shows_each_ceiling_against_the_result_with_ideal_decisions_and_divergences_and_a_damaged_car_is_revised(env, ai):
    events_reply(ai, event("hit_by_car", "leclerc", -1, lap=4, other_fault_share=1))
    at(ai, 0, [ceiling("verstappen", 1, 1), ceiling("leclerc", 2, 3), ceiling("ferrari", 2, 3)],
       [decision("perez", 1, "tyres", "start on mediums", "started on mediums", diverged=False)])
    at(ai, 4, [ceiling("leclerc", 4, 3, basis="front wing damage costs 0.6 s a lap")])
    at(ai, 6, decisions=[decision("perez", 6, "stop", "stay out to lap 9", "pitted on lap 6", positions=1),
                         decision("red_bull", 6, "stop", "stop perez under the lap 8 safety car window", "stopped lap 6", kind="team", time_s=8.5)])
    finish(ai)
    r, before = wet_race()
    with ran(env, r, before) as (c, _):
        bench = ok(c.get("/runs/1/benchmark"))
    drivers, teams = ({x["subject"]: x for x in bench[k]} for k in ("drivers", "teams"))
    assert (drivers["verstappen"]["ceiling"]["range"], drivers["verstappen"]["actual"]) == ([1, 1], 1)
    # the damaged car's Ceiling, set at the lap it was hit
    leclerc = drivers["leclerc"]["ceiling"]
    assert (leclerc["range"], leclerc["lap"], [h["range"] for h in leclerc["history"]]) == ([3, 4], 4, [[2, 3], [3, 4]])
    perez = drivers["perez"]
    assert [(d["lap"], d["area"], d["diverged"]) for d in perez["ideal"]] == [(1, "tyres", False), (6, "stop", True)]
    assert [(d["real"], d["cost_positions"], d["decision_point"]) for d in perez["divergences"]] == [("pitted on lap 6", 1, 6)]
    assert drivers["sargeant"]["ceiling"] is None
    assert teams["ferrari"]["ceiling"]["range"] == [2, 3] and teams["ferrari"]["actual"] == {"leclerc": 3, "sainz": 4}
    assert [d["cost_s"] for d in teams["red_bull"]["divergences"]] == [8.5]


@pytest.mark.parametrize("after", [88.0, 93.0], ids=["gamble worked", "gamble failed"])
def test_a_gamble_is_judged_on_its_expected_value_at_the_time_whichever_way_it_went(env, ai, after):
    at(ai, 6, decisions=[decision("perez", 6, "stop", "stay out: the undercut is worth 0.4 s at best", "early stop for hards", positions=0.5)])
    finish(ai)
    r, before = wet_race()
    r.times["perez"][6:] = [after] * 6  # laps 7-12: the early stop pays off, or doesn't
    with ran(env, r, before) as (c, _):
        perez = {x["subject"]: x for x in ok(c.get("/runs/1/benchmark"))["drivers"]}["perez"]
    stop = agent_input(bench_calls(ai)["lap 6"])
    assert {l["drivers"]["perez"]["time"] for l in stop["laps"][1:]} == {"1:30.600"}  # nothing after the call
    assert [(d["cost_positions"], d["expected_value"]) for d in perez["divergences"]] == [
        (0.5, "stay out: the undercut is worth 0.4 s at best: best expected outcome with what was known then")]


def test_the_ceiling_caps_the_score_by_the_scale_and_feeds_the_driver_judge(env, ai):
    # albon (P5) and sainz (P4) lost 3 places to safety-car timing: controlled P2 and P1
    events_reply(ai, event("safety_car", "albon", -3, call="timing"), event("safety_car", "sainz", -3, call="timing"))
    at(ai, 0, [ceiling("verstappen", 1, 1), ceiling("albon", 1, 1), ceiling("sainz", 1, 1)],
       [decision("albon", 3, "attack", "attack leclerc into turn 1 on lap 3", "stayed behind", positions=1)])
    best = judgment(racecraft=1, tyre_energy=0.5, adaptability=0.5, racing_iq=0.5)  # +2.5: every row reaches its cap
    for d in ("verstappen", "albon", "leclerc"):
        judge_for(ai, f"{d}:race", best)
    judge_for(ai, "sainz:race", {**best, "exceptional_conditions": True})
    finish(ai)
    with ran(env, Race()) as (c, _):
        drivers = by_driver(c)
    start = lambda d: drivers[d]["sessions"]["race"]["breakdown"]["start"]
    score = lambda d: drivers[d]["sessions"]["race"]["score"]
    # §9: flawless at the Ceiling 9.5; below it at most 9; at it in exceptionally hard conditions 10; no Ceiling: the §1 cap only
    assert (score("verstappen"), start("verstappen")["ceiling"]["vs"], start("verstappen")["cap"]) == (9.5, "at", 9.5)
    assert (score("albon"), start("albon")["row"], start("albon")["ceiling"]["vs"]) == (9, "beat_expected", "below")
    assert (score("sainz"), start("sainz")["row"], start("sainz")["ceiling"]["exceptional"]) == (10, "win", True)
    assert start("leclerc").get("ceiling") is None and score("leclerc") == 8
    # the judge sees the Benchmark: the Ceiling and the attack it could clearly have made (a missed opportunity)
    seen = {agent_input(x)["rated"]: agent_input(x).get("benchmark") for x in judge_calls(ai)}
    assert seen["albon:race"]["ceiling"]["range"] == [1, 1]
    assert [d["ideal"] for d in seen["albon:race"]["divergences"]] == ["attack leclerc into turn 1 on lap 3"]
    assert seen["albon:qualifying"] is None


def test_a_missed_opportunity_is_recorded_only_where_the_benchmark_could_clearly_have_made_the_move(env, ai):
    missed = lambda lap, car, target: {"lap": lap, "driver": car, "target": target, "note": "sat in DRS range", "cites": ["position_changes"]}
    ai.reply(PASSES, claude_result({"passes": [], "battles": [],
                                    "missed": [missed(8, "C2", "C1"), missed(5, "C4", "C3")]}))  # perez on verstappen, sainz on leclerc
    at(ai, 0, decisions=[decision("perez", 7, "attack", "attack verstappen into turn 1 with DRS", "stayed behind", positions=1),
                         decision("sainz", 5, "yield", "hold station behind leclerc", "held station", diverged=False)])
    finish(ai)
    with ran(env, overtakes()) as (c, _):  # the classifier runs only when positions changed
        inc = ok(c.get("/runs/1/incidents"))
    [m] = inc["missed"]
    assert (m["driver"], m["target"], m["status"], m["benchmark"]["cost_positions"]) == ("perez", "verstappen", "confirmed by the Benchmark", 1)
    seen = {agent_input(x)["rated"]: agent_input(x) for x in judge_calls(ai)}
    assert [x["target"] for x in seen["perez:race"]["missed"]] == ["verstappen"] and seen["sainz:race"]["missed"] == []
