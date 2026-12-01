"""Pipeline API seam: the Pass classifier and the Incident judge, and their deductions and pass credit in driver scoring.

Each test records agent replies on the fake AI CLI, runs a recorded race (test_compute.Race) and reads the run's
incidents and drivers through the API and the agents' prompts on the fake CLI.
"""

from tests.fakes.ai_cli import EVENTS, INCIDENTS, PASSES, claude_result, judgment
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import TEAMS, Race, ran, rename, results_url
from tests.test_driver_ratings import agent_input, ai, by_driver, finish, judge_for  # noqa: F401 (ai is a fixture)
from tests.test_events import FIA, controlled, event, events_reply, observe, researched
from tests.test_runs_api import ok

# Default race: finish = grid = verstappen, perez, leclerc, sainz, albon, sargeant (cars C1..C6 by grid slot).
# Expected: red bull P1-2, ferrari P3-4, williams P5-6.


def calls(ai, prefix):
    return [c for c in ai.calls if c["stdin"].startswith(prefix)]


def overtakes():
    """albon jumps sainz at the start; sainz passes albon and leclerc on lap 3; leclerc loses 1 s a lap on laps 4-6."""
    r = Race()
    r.times["albon"][0] -= 15
    r.times["sainz"][2] = 75.0
    for lap in (3, 4, 5):
        r.times["leclerc"][lap] += 1.0
    return r


def test_passes_are_classified_without_driver_names_and_the_credit_reaches_the_driver_judge(env, ai):
    ai.reply(PASSES, claude_result({
        "passes": [{"lap": 3, "driver": "C4", "passed": "C3", "class": "merit", "note": "same tyres, clean move", "cites": ["position_changes"]},
                   {"lap": 3, "driver": "C4", "passed": "C5", "class": "tyre_or_pace_offset", "note": "much faster car", "cites": ["cars.C4"]},
                   {"lap": 1, "driver": "C5", "passed": "C4", "class": "merit", "note": "great launch", "cites": ["position_changes"]}],
        "battles": [{"driver": "C3", "opponent": "C5", "from_lap": 4, "to_lap": 6, "note": "held off the Williams", "cites": ["position_changes"]}],
        "missed": [{"lap": 8, "driver": "C2", "target": "C1", "note": "within DRS for three laps", "cites": ["position_changes"]}]}))
    finish(ai)
    with ran(env, overtakes()) as (c, _):
        inc = ok(c.get("/runs/1/incidents"))
    [call] = calls(ai, PASSES)
    assert not [d for d in TEAMS if d in call["stdin"].lower()]  # name-swap test: no driver id or name anywhere in the prompt
    credit = {(p["lap"], p["driver"], p["passed"]): (p["class"], p["credit"]) for p in inc["passes"]}
    assert credit == {(1, "albon", "sainz"): ("lap1", "start & lap 1"),  # lap 1 goes to Start & lap 1 whatever the agent says
                      (3, "sainz", "leclerc"): ("merit", "full"), (3, "sainz", "albon"): ("tyre_or_pace_offset", "partial")}
    [battle] = inc["battles"]
    assert (battle["driver"], battle["opponent"], battle["time_lost_per_lap_s"]) == ("leclerc", "albon", 1.0)  # 91.3 vs 90.3 before and after
    assert inc["missed"] == []  # the Benchmark (no reply here) didn't confirm it: see test_benchmark for a confirmed one
    [judge] = [agent_input(x) for x in ai.calls if x["stdin"].startswith("You are the Driver judge") and agent_input(x)["rated"] == "sainz:race"]
    assert sorted((p["passed"], p["credit"]) for p in judge["passes"] if p["driver"] == "sainz") == [("albon", "partial"), ("leclerc", "full")]


def test_a_team_order_swap_earns_no_credit_and_an_ignored_order_is_flagged(env, ai):
    r = Race()
    r.times["verstappen"][4] += 15  # perez passes verstappen on lap 5
    r.times["sainz"][7] = 75.0  # sainz passes leclerc on lap 8
    events_reply(ai, event("team_orders", "verstappen", -1, lap=5, obeyed=True),
                 event("team_orders", "leclerc", 0, lap=8, obeyed=False))
    ai.reply(PASSES, claude_result({"passes": [
        {"lap": 5, "driver": "C2", "passed": "C1", "class": "merit", "note": "looks like a pass", "cites": ["position_changes"]},
        {"lap": 8, "driver": "C4", "passed": "C3", "class": "merit", "note": "leclerc didn't yield", "cites": ["position_changes"]}],
        "battles": [], "missed": []}))
    finish(ai)
    with ran(env, r) as (c, _):
        inc = ok(c.get("/runs/1/incidents"))
        drivers = by_driver(c)
    credit = {(p["driver"], p["passed"]): (p["class"], p["credit"]) for p in inc["passes"]}
    assert credit == {("perez", "verstappen"): ("team_order", "none"), ("sainz", "leclerc"): ("merit", "full"),
                      ("verstappen", "perez"): (None, "none")}  # verstappen's repass later, left unclassified: no credit
    assert drivers["leclerc"]["sessions"]["race"]["notes"]["flags"] == ["ignored team orders (lap 8)"]


def party(driver, percent):
    return {"driver": driver, "fault_percent": percent}


def incident(lap, parties, band, impact, team_cost=None, allowances=(), stakes=1.0, session="race", mistake="contact"):
    return {"session": session, "lap": lap, "description": f"incident on lap {lap}", "parties": parties, "band": band, "impact": impact,
            "team_cost": team_cost, "allowances": list(allowances), "stakes": stakes, "stakes_reason": None, "mistake": mistake, "cites": ["position_changes"]}


def allowance(driver, kind, verified, *evidence, value=None):
    return {"driver": driver, "kind": kind, "value": value, "condition": f"{kind} claimed", "verified": verified, "evidence": list(evidence)}


VERDICT = "The stewards gave Leclerc a five-second time penalty for the collision with Sainz."


def test_incidents_are_judged_without_the_verdict_and_their_deductions_feed_driver_scoring(env, ai):
    researched(ai, ("leclerc", VERDICT), ("perez", "Perez's front wing was damaged on lap 2."))
    ai.reply(INCIDENTS, claude_result({"incidents": [
        incident(4, [party("sargeant", 100)], "moderate", 1.0, allowances=[allowance("sargeant", "changing_grip", False)]),  # solo spin, unverified grip
        incident(6, [party("albon", 50), party("leclerc", 30), party("verstappen", 20)], "minor", 0.5),  # three cars
        incident(7, [party("perez", 70), party("albon", 30)], "moderate", 1.0,  # perez's lock-up made albon swerve: a chain
                 allowances=[allowance("perez", "damage_or_car_problem", True, "F2", value=0.5), allowance("perez", "illness_or_heat", True, "F9", value=0.25)]),
        incident(9, [party("leclerc", 60), party("sainz", 40)], "moderate", 1.0, team_cost={"band": "major", "impact": 2.0}),  # teammates
    ]}))
    finish(ai)
    with ran(env, Race(), pages=[FIA]) as (c, _):
        drivers = by_driver(c)
        inc = ok(c.get("/runs/1/incidents"))
    [call] = calls(ai, INCIDENTS)
    inp = agent_input(call)
    assert VERDICT not in call["stdin"] and "penalt" not in str(inp).lower() and "steward" not in str(inp).lower()
    assert [f["statement"] for f in inp["findings"]] == ["Perez's front wing was damaged on lap 2."]
    take = lambda d: {x["id"]: round(x["value"], 3) for x in drivers[d]["sessions"]["race"]["breakdown"]["deductions"]}
    assert take("sargeant") == {"I1": 1.0}  # 100% on the driver; the grip allowance was claimed, not verified
    assert (take("albon"), take("verstappen")) == ({"I2": 0.25, "I3": 0.3}, {"I2": 0.1})
    assert take("perez") == {"I3": 0.35}  # 1.0 x 70% x (1 - 0.5): the F2 damage applies, the unresolved F9 claim doesn't
    assert (take("leclerc"), take("sainz")) == ({"I2": 0.15, "I4": 1.2}, {"I4": 0.8})  # teammates: the 2.0 cost to the team
    assert drivers["sargeant"]["sessions"]["race"]["score"] == 5.5  # matched Expected 6.5 - 1.0
    i3 = next(x for x in inc["incidents"] if x["id"] == "I3")
    assert [(a["kind"], a["applied"]) for a in i3["allowances"]] == [("damage_or_car_problem", True), ("illness_or_heat", False)]
    assert i3["fault"] == {"perez": 0.7, "albon": 0.3}


def test_no_verdict_or_penalty_reaches_the_events_agent_or_the_incident_judge(env, ai):
    # a verdict in a finding, in an owner observation, in a classified status, in the post-race order and in an event note
    researched(ai, ("leclerc", VERDICT), ("sainz", "Sainz was handed a reprimand after the race."),
               ("perez", "Perez's front wing was damaged on lap 2."))
    events_reply(ai, event("hit_by_car", "sainz", -1, note="Sainz got a 5 s penalty for this"))
    finish(ai)
    r = Race()
    r.times["sargeant"] = r.times["sargeant"][:10]  # out on lap 10, then disqualified
    r.classified = ["verstappen", "perez", "leclerc", "albon", "sainz", "sargeant"]  # sainz P4 on track, P5 after a post-race penalty

    def before(transport, fastf1):
        rename(transport, results_url(2018, 2), "Accident", "Disqualified")
        observe(env, "Albon was investigated by the stewards for an unsafe release")()

    with ran(env, r, before, pages=[FIA]) as _:
        pass
    [ev], [judge] = calls(ai, EVENTS), calls(ai, INCIDENTS)
    for call in (ev, judge):
        inp = str(agent_input(call)).lower()
        assert not any(w in inp for w in ("penalt", "steward", "reprimand", "disqualif", "verdict", "investigat")), call["stdin"][:80]
        assert "points" not in agent_input(call)["results"][0]
    assert [f["statement"] for f in agent_input(judge)["findings"]] == ["Perez's front wing was damaged on lap 2."]
    assert {x["driver_id"]: x["position"] for x in agent_input(judge)["results"]}["sainz"] == 4  # the on-track order
    assert {x["driver_id"]: x["position"] for x in agent_input(ev)["results"]}["sainz"] == 4


def test_a_fault_split_not_adding_up_to_100_is_sent_back_and_retried_like_a_schema_error(env, ai):
    ai.reply(INCIDENTS, claude_result({"incidents": [incident(4, [party("perez", 60), party("albon", 30)], "moderate", 1.0)]}), once=True)
    ai.reply(INCIDENTS, claude_result({"incidents": [incident(4, [party("perez", 70), party("albon", 30)], "moderate", 1.0)]}))
    finish(ai)
    with ran(env, Race()) as (c, _):
        assert ok(c.get("/runs/1/incidents"))["incidents"][0]["fault"] == {"perez": 0.7, "albon": 0.3}
    first, second = calls(ai, INCIDENTS)
    assert "rejected" not in first["stdin"] and "add up to 100 per incident: incident 1 (90%)" in second["stdin"]


def test_an_inherited_win_earns_no_additions_and_a_neutralisation_past_p1_is_clamped(env, ai):
    r = Race()
    r.times["verstappen"] = r.times["verstappen"][:8]  # out on lap 8 from the lead
    events_reply(ai, event("mechanical_failure", "verstappen", -5, lap=8, retired=True),
                 event("safety_car", "sainz", -5, call="timing"))  # P3 -> P-2: clamped at P1
    judge_for(ai, "perez:race", judgment(racecraft=0.5))
    finish(ai)
    with ran(env, r) as (c, _):
        drivers = by_driver(c)
    perez = drivers["perez"]["sessions"]["race"]
    # perez won only because the faster verstappen broke down, and was slower than him: the win starts at 8, no additions
    assert (perez["score"], perez["breakdown"]["start"]["row"], perez["breakdown"]["additions"]) == (8.0, "win", [])
    assert controlled(drivers, "sainz") == 1 and drivers["sainz"]["sessions"]["race"]["status"] == "rated"
    assert drivers["sainz"]["sessions"]["race"]["breakdown"]["neutralisations"][-1]["adjust"] == 3


def test_a_driver_on_course_for_the_win_counts_as_the_winner_in_the_win_checks(env, ai):
    ai.reply(INCIDENTS, claude_result({"incidents": [
        incident(5, [{**party("verstappen", 100), "on_course_for": 1}], "moderate", 1.0, mistake="spin")]}))
    finish(ai)
    r = Race()
    r.classified = ["leclerc", "perez", "verstappen", "sainz", "albon", "sargeant"]  # verstappen spun from the lead to P3
    with ran(env, r) as (c, _):
        drivers = by_driver(c)
    v = drivers["verstappen"]["sessions"]["race"]["breakdown"]
    # §1: the win checks use the on-course result: Expected P1, teammate perez P2 -> an expected win
    assert (v["start"]["controlled_position"], v["start"]["row"]) == (1, "expected_win")
