"""Pipeline API seam: the Team judge, pit stops and reliability by code, the team Writer and the Teams tab.

Each test records a race (test_compute.Race), records agent replies on the fake AI CLI, runs the round and reads
GET /runs/{id}/teams.
"""

import json

from tests.fakes.ai_cli import JUDGE, TEAM_JUDGE, TEAM_WRITER, claude_result, judgment, sentence, team_judgment, team_writing
from tests.test_calendar_api import BASE, env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_driver_ratings import agent_input, ai, finish  # noqa: F401 (ai is a fixture)
from tests.test_events import event, events_reply
from tests.test_runs_api import ok


def team_for(ai, team, reply, **kw):
    ai.reply(f'"rated": "team:{team}"', claude_result(reply), **kw)


def by_team(client, run_id=1):
    return {t["team"]: t for t in ok(client.get(f"/runs/{run_id}/teams"))["teams"]}


def team_calls(ai):
    return [c for c in ai.calls if TEAM_JUDGE in c["stdin"]]


def test_team_score_is_the_weighted_mean_of_judged_categories_pit_stops_and_reliability_with_one_liner_and_paragraph(env, ai):
    team_for(ai, "red_bull", team_judgment(strategy=7, race_operations=8, car_fit_upgrades=6, driver_management=7))
    ai.reply('"rated": "writer:team:red_bull"', claude_result(team_writing("Red Bull ran it clean, bar a slow stop.", [
        sentence("Strong call on the stop.", "categories.strategy.note"), sentence("Perez lost time in the box.", "categories.pit_stops"),
        sentence("Nothing broke.", "categories.reliability.score")])))
    finish(ai)
    race = Race()
    race.pits = {"perez": [6], "verstappen": [6]}
    race.pit_durations = {("perez", 6): 25.0, ("verstappen", 6): 22.5}
    with ran(env, race) as (c, _):
        teams = by_team(c)
        run = ok(c.get("/runs/1"))
    rb = teams["red_bull"]
    cats = rb["categories"]
    assert {k: (v["status"], v["score"]) for k, v in cats.items()} == {
        "strategy": ("rated", 7), "pit_stops": ("rated", 4.0), "race_operations": ("rated", 8), "reliability": ("rated", 10.0),
        "car_fit_upgrades": ("rated", 6), "driver_management": ("rated", 7)}
    # (7 + 4 + 8 + 10 + 0.5 x 6 + 7) / 5.5 = 7.09 -> 7.0
    assert (rb["status"], rb["score"]) == ("rated", 7.0)
    assert [(x["name"], x["weight"]) for x in rb["breakdown"]["categories"]][4] == ("car_fit_upgrades", 0.5)
    assert cats["strategy"]["note"] and cats["strategy"]["cites"]
    # slow stops are logged with the time lost against the era median (round 1's stops: 22.5 s)
    assert rb["notes"]["slow_stops"] == [{"driver": "perez", "lap": 6, "duration_s": 25.0, "lost_s": 2.5}]
    assert cats["pit_stops"]["breakdown"]["era_median_s"] == 22.5
    assert rb["one_liner"] == "Red Bull ran it clean, bar a slow stop." and rb["paragraph"].startswith("Strong call")
    assert rb["confidence"] == run["data_confidence"]
    assert set(teams) == {"red_bull", "ferrari", "williams"}


def test_team_judges_run_beside_driver_judges_with_their_rubric_and_no_scores_in_the_input(env, ai):
    ai.reply(TEAM_JUDGE, claude_result(team_judgment()), delay=0.3)
    ai.reply(JUDGE, claude_result(judgment()), delay=0.3)
    finish(ai)
    with ran(env, Race()) as (c, _):
        ok(c.get("/runs/1/teams"))
    calls = team_calls(ai)
    assert sorted(agent_input(x)["rated"] for x in calls) == ["team:ferrari", "team:red_bull", "team:williams"]
    first_team = min(i for i, c in enumerate(ai.calls) if TEAM_JUDGE in c["stdin"])
    last_driver = max(i for i, c in enumerate(ai.calls) if JUDGE in c["stdin"])
    assert first_team < last_driver  # step 8: team judges don't wait for the driver judges
    assert "## 6. Team categories" in calls[0]["stdin"] and "process, not outcome" in calls[0]["stdin"]
    for x in calls:
        assert '"score"' not in json.dumps(agent_input(x))
    writes = [c for c in ai.calls if TEAM_WRITER in c["stdin"]]
    assert sorted(agent_input(x)["rated"] for x in writes) == ["writer:team:ferrari", "writer:team:red_bull", "writer:team:williams"]
    # the judges' cites point into the judges' input; a writer that copied them would fail its cite check
    assert all('"cites"' not in json.dumps(agent_input(x)) and '"ref"' not in json.dumps(agent_input(x)) for x in writes)


def test_a_double_dnf_assesses_each_failure_for_team_control_and_a_customer_pu_failure_counts_half(env, ai):
    events_reply(ai, event("mechanical_failure", "albon", 0, retired=True, lap=8), event("mechanical_failure", "sargeant", 0, retired=True, lap=9))
    team_for(ai, "williams", team_judgment(failures=[
        {"event": "E1", "control": "customer_pu", "note": "Mercedes customer PU let go", "cites": ["F1"]},
        {"event": "E2", "control": "team", "note": "gearbox the team built", "cites": ["E2"]}]))
    finish(ai)
    race = Race()
    race.times["albon"] = race.times["albon"][:8]
    race.times["sargeant"] = race.times["sargeant"][:9]
    with ran(env, race) as (c, _):
        w = by_team(c)["williams"]
        [call] = [x for x in team_calls(ai) if agent_input(x)["rated"] == "team:williams"]
    assert [e["id"] for e in agent_input(call)["failures_to_assess"]] == ["E1", "E2"]
    rel = w["categories"]["reliability"]
    assert [(f["kind"], f["weight"]) for f in rel["breakdown"]["failures"]] == [("customer_pu", 0.5), ("team", 1)]
    assert rel["score"] == 4.0  # 10 - 1.5 failures x 4


def test_team_errors_neutralised_for_drivers_are_counted_in_full_against_the_team(env, ai):
    events_reply(ai, event("team_error", "leclerc", -2, note="wheel gun failure at the stop"))
    finish(ai)
    with ran(env, Race()) as (c, _):
        f = by_team(c)["ferrari"]
        [call] = [x for x in team_calls(ai) if agent_input(x)["rated"] == "team:ferrari"]
    [e] = agent_input(call)["events"]
    assert (e["type"], e["treatment"]["team"]) == ("team_error", "counted in full")
    assert [(x["id"], x["positions"]) for x in f["notes"]["team_errors"]] == [("E1", -2)]


def test_2010_has_no_pit_data_so_pit_stops_are_NA_and_the_mean_is_reweighted(env, ai):
    team_for(ai, "red_bull", team_judgment(strategy=8, race_operations=8, car_fit_upgrades=8, driver_management=8))
    finish(ai)
    with ran(env, Race(season=2010)) as (c, _):
        rb = by_team(c)["red_bull"]
    assert rb["categories"]["pit_stops"]["status"] == "N/A" and rb["categories"]["pit_stops"]["score"] is None
    assert "pit_stops" not in [x["name"] for x in rb["breakdown"]["categories"]]
    assert rb["score"] == 8.5  # (8 + 8 + 10 + 4 + 8) / 4.5 = 8.44 -> 8.5


def test_a_team_running_one_car_is_still_rated_with_the_one_car_context_noted_and_unequal_parts_go_under_driver_management(env, ai):
    team_for(ai, "williams", team_judgment(driver_management=5, notes={"driver_management": "only albon got the new floor"}))
    finish(ai)

    def before(transport, _):  # sargeant didn't start the race
        url = f"{BASE}/2018/2/results.json?limit=100&offset=0"
        transport.add(url, json.loads(json.dumps(transport.routes[url]).replace('"status": "Accident"', '"status": "Did not start"')))

    race = Race()
    race.times["sargeant"] = []
    with ran(env, race, before) as (c, _):
        w = by_team(c)["williams"]
        [call] = [x for x in team_calls(ai) if agent_input(x)["rated"] == "team:williams"]
    assert w["status"] == "rated" and w["notes"]["one_car"] == {"race": ["albon"]}
    assert agent_input(call)["one_car"] == {"race": ["albon"]}
    assert w["categories"]["driver_management"]["note"] == "only albon got the new floor"
