"""Pipeline API seam: the Context and Events agents, neutralisation into scoring, and judges' research requests.

Each test records agent replies on the fake AI CLI, runs a recorded race (test_compute.Race) and reads the run's
events, drivers and research requests through the API.
"""

from f1pipeline import storage

from tests.fakes.ai_cli import CONTEXT, EVENTS, claude_result
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.fakes.ai_cli import judgment
from tests.test_driver_ratings import agent_input, ai, by_driver, finish, judge_calls, judge_for  # noqa: F401 (ai is a fixture)
from tests.test_runs_api import ok

# Default race: finish = grid = verstappen, perez, leclerc, sainz, albon, sargeant. Expected: red bull P1-2, ferrari P3-4, williams P5-6.


def event(type, driver, positions, session="race", **kw):
    return {"type": type, "session": session, "driver": driver, "lap": kw.pop("lap", 5), "positions": positions, "time_s": None,
            "basis": "data", "supported_by_data": True, "note": f"{type} for {driver}", "cites": ["position_changes"], **kw}


def events_reply(ai, *events, claims=()):
    ai.reply(EVENTS, claude_result({"events": list(events), "claims": list(claims)}))


def controlled(drivers, d, s="race"):
    return drivers[d]["sessions"][s]["breakdown"]["start"]["controlled_position"]


def test_one_safety_car_helps_some_and_hurts_others_and_each_timing_swing_is_neutralised(env, ai):
    events_reply(ai, event("safety_car", "leclerc", +2, call="timing"), event("safety_car", "sainz", -2, call="timing"),
                 event("red_flag", "albon", +1, call="timing", note="free tyre change under the red flag"))
    finish(ai)
    with ran(env, Race()) as (c, _):
        drivers = by_driver(c)
        log = ok(c.get("/runs/1/events"))
    # leclerc P3 gained 2 by timing -> controlled P5; sainz P4 lost 2 -> controlled P2; albon P5 + free tyre change -> P6
    assert (controlled(drivers, "leclerc"), controlled(drivers, "sainz"), controlled(drivers, "albon")) == (5, 2, 6)
    assert [n["adjust"] for n in drivers["sainz"]["sessions"]["race"]["breakdown"]["neutralisations"]] == [-2]
    assert drivers["sainz"]["sessions"]["race"]["breakdown"]["start"]["row"] == "beat_expected"
    assert [e["treatment"]["driver"] for e in log["events"]][:1] == ["neutralised: positions lost or gained purely by timing are removed"]


def test_safety_car_credit_goes_to_whoever_made_the_call_and_ignored_team_orders_are_rated_on_merit_and_flagged(env, ai):
    events_reply(ai, event("safety_car", "albon", +1, call="driver"), event("safety_car", "perez", +1, call="team"),
                 event("team_orders", "leclerc", 0, obeyed=False, lap=30), event("team_orders", "sainz", -1, obeyed=True))
    finish(ai)
    with ran(env, Race()) as (c, _):
        drivers = by_driver(c)
        log = {e["driver"]: e for e in ok(c.get("/runs/1/events"))["events"]}
    # albon's own call stays his (P5); perez's gain from the team's call is removed from his result (P2 -> P3)
    assert (controlled(drivers, "albon"), controlled(drivers, "perez")) == (5, 3)
    assert log["albon"]["treatment"]["driver"].startswith("credited to the driver")
    assert log["perez"]["treatment"]["team"] == "credited to team strategy" and log["perez"]["team"] == "red_bull"
    # leclerc ignored the order: rated on merit (P3), flagged in his notes and under the team's driver management
    assert controlled(drivers, "leclerc") == 3 and drivers["leclerc"]["sessions"]["race"]["notes"]["flags"] == ["ignored team orders (lap 30)"]
    assert "driver management" in log["leclerc"]["treatment"]["team"] and log["leclerc"]["team"] == "ferrari"
    assert controlled(drivers, "sainz") == 3  # obeyed: the position given up is neutralised


def test_every_uncontrollable_event_type_is_logged_with_its_effect_and_its_driver_and_team_treatment(env, ai):
    types = ["hit_by_car", "mechanical_failure", "team_error", "safety_car", "vsc", "red_flag", "debris", "blocked_in_qualifying", "weather_timing", "team_orders"]
    events_reply(ai, *(event(t, "sargeant", 0, session="qualifying" if t == "blocked_in_qualifying" else "race", time_s=1.5) for t in types))
    finish(ai)
    with ran(env, Race()) as (c, _):
        log = ok(c.get("/runs/1/events"))["events"]
    assert [e["type"] for e in log] == types
    for e in log:
        assert e["treatment"]["driver"] and e["treatment"]["team"] and (e["positions"], e["time_s"]) == (0, 1.5)
    assert {e["type"]: e["treatment"]["team"] for e in log}["team_error"] == "counted in full"


FIA = "https://www.fia.com/documents/car-presentation-2018"


def researched(ai, *statements):
    """The researcher returns Tier 1 facts F1, F2... from a page the gate fetched (pass pages=[FIA] to ran)."""
    src = {"url": FIA, "tier": 1, "outlet": "FIA", "outlet_country": None, "quote": ".", "date": None}
    ai.reply("You are the Researcher", claude_result({"findings": [
        {"question": 1, "kind": "fact", "statement": s, "subject": subj, "subject_country": None, "sources": [src]} for subj, s in statements]}), once=True)


def test_the_context_agent_fills_only_fields_it_can_cite_to_verified_findings_and_the_rest_stay_unknown(env, ai):
    researched(ai, ("ferrari", "Ferrari brought a new floor."), ("leclerc", "Leclerc's seat for next year is not confirmed."))
    field = lambda value, *cites: {"value": value, "cites": list(cites)}
    ai.reply(CONTEXT, claude_result({
        "teams": {"ferrari": {"upgrades": field("new floor", "F1"), "team_orders": field("Leclerc first", "F9")}},  # F9 does not exist
        "drivers": {"leclerc": {"seat_pressure": field("contract unconfirmed", "F2")}}}))
    finish(ai)
    with ran(env, Race(), pages=[FIA]) as (c, _):
        context = ok(c.get("/runs/1/events"))["context"]
    assert context["teams"]["ferrari"] == {"upgrades": field("new floor", "F1"), "team_orders": None}
    assert context["teams"]["red_bull"] == {"upgrades": None, "team_orders": None}
    assert context["drivers"]["leclerc"] == {"seat_pressure": field("contract unconfirmed", "F2"), "team_status": None}
    [judge] = [x for x in judge_calls(ai) if agent_input(x)["rated"] == "leclerc:race"]
    card = agent_input(judge)["context"]
    assert card["team"]["upgrades"]["value"] == "new floor" and card["driver"]["seat_pressure"]["value"] == "contract unconfirmed"


def test_a_judge_asks_for_research_and_reruns_with_the_findings_and_one_that_never_gets_answers_stops_at_the_cap(env, ai):
    floor, radio = "Did Verstappen race with a damaged floor?", "What did Perez's engineer tell him on lap 4?"
    judge_for(ai, "verstappen:race", {**judgment(), "research_requests": [floor]}, once=True)
    judge_for(ai, "perez:race", {**judgment(), "research_requests": [radio]})  # asks every time: nothing is ever found
    src = {"url": FIA, "tier": 1, "outlet": "FIA", "outlet_country": None, "quote": ".", "date": None}
    ai.reply(f'"question": "{floor}"', claude_result({"findings": [
        {"question": 1, "kind": "fact", "statement": "Verstappen's floor was damaged on lap 1.", "subject": "verstappen", "subject_country": None, "sources": [src]}]}))
    finish(ai)
    with ran(env, Race(), pages=[FIA]) as (c, _):
        drivers = by_driver(c)
        asked = ok(c.get("/runs/1/research-requests"))["requests"]
    rated = lambda who: [agent_input(x) for x in judge_calls(ai) if agent_input(x)["rated"] == who]
    first, rerun = rated("verstappen:race")
    assert first["research"]["rounds_left"] == 2 and [f["statement"] for f in rerun["research"]["findings"]] == ["Verstappen's floor was damaged on lap 1."]
    assert drivers["verstappen"]["sessions"]["race"]["confidence"] == "partial"  # answered: the run's data confidence
    # perez: the first call plus 2 extra rounds (the numbers file), then the judgment stands with low confidence
    assert [x["research"]["rounds_left"] for x in rated("perez:race")] == [2, 1, 0]
    perez = drivers["perez"]["sessions"]["race"]
    assert (perez["status"], perez["confidence"]) == ("rated", "low") and drivers["perez"]["sessions"]["qualifying"]["confidence"] == "partial"
    assert sorted((r["subject"], r["round"], r["questions"], [f["statement"] for f in r["findings"]]) for r in asked) == [
        ("perez:race", 1, [radio], []), ("perez:race", 2, [radio], []),
        ("verstappen:race", 1, [floor], ["Verstappen's floor was damaged on lap 1."])]
    assert {r["agent"] for r in asked} == {"driver_judge"}


def test_a_mechanical_retirement_too_early_to_judge_and_a_lap_one_retirement_caused_by_another_car_are_NR(env, ai):
    events_reply(ai, event("mechanical_failure", "sargeant", -1, lap=2, retired=True),
                 event("hit_by_car", "leclerc", -1, lap=1, retired=True, other_fault_share=1))
    finish(ai)
    r = Race()
    r.times["sargeant"], r.times["leclerc"] = r.times["sargeant"][:2], r.times["leclerc"][:1]
    with ran(env, r) as (c, _):
        drivers = by_driver(c)
    sargeant, leclerc = drivers["sargeant"]["sessions"], drivers["leclerc"]["sessions"]
    assert sargeant["race"]["status"] == "NR" and sargeant["race"]["breakdown"]["distance_run"] == 2 / 12
    assert (leclerc["race"]["status"], leclerc["race"]["breakdown"]["reason"]) == ("NR", "out on lap 1, not at fault")
    assert leclerc["qualifying"]["status"] == "rated"


def observe(env, text):
    def before(*_):  # the owner's notes box for the round, saved before the run
        storage.migrate(env[0].db_path)
        with storage.connect(env[0].db_path) as conn:
            conn.execute("INSERT INTO observations (season, round, text, updated_at) VALUES (2018, 2, ?, '')", (text,))
    return before


def test_a_claimed_problem_the_lap_data_does_not_support_neutralises_nothing(env, ai):
    events_reply(ai, event("mechanical_failure", "perez", -1, basis="claim", supported_by_data=False),
                 claims=[{"claim": "F1", "supported": False, "note": "his laps match his teammate's pace to lap 12", "cites": ["pace"]}])
    finish(ai)
    with ran(env, Race(), observe(env, "Perez had a gearbox problem")) as (c, _):
        drivers = by_driver(c)
        log = ok(c.get("/runs/1/events"))
    assert controlled(drivers, "perez") == 2 and drivers["perez"]["sessions"]["race"]["breakdown"]["neutralisations"] == []
    assert log["events"][0]["treatment"]["driver"].startswith("nothing neutralised") and log["claims"][0]["supported"] is False
    [call] = [x for x in ai.calls if x["stdin"].startswith(EVENTS)]
    assert agent_input(call)["claims"] == [{"id": "F1", "origin": "owner", "statement": "Perez had a gearbox problem", "subject": None, "status": "unverified"}]
