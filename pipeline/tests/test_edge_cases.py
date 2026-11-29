"""Pipeline API seam: every awkward kind of weekend (framework §11), run end to end from fetch to the published export.

Each test records a race (test_compute.Race) and agent replies, runs the round, publishes it through the API and checks
both the review API and the exported site data. `swept` also checks the export holds only published data.
"""

import json
from contextlib import contextmanager
from datetime import date, timedelta

from tests.fakes.ai_cli import CLAUDE_USAGE_LIMIT, INCIDENTS, RACE_JUDGE, claude_result, team_judgment
from tests.test_calendar_api import BASE, calendar, env, season_url  # noqa: F401 (env is a fixture)
from tests.test_calendar_api import race as cal_race
from tests.test_compute import NUMBER, TEAMS, Race, ran, rename
from tests.test_data_resilience import OPENF1
from tests.test_driver_ratings import agent_input, ai, finish, judge_calls  # noqa: F401 (ai is a fixture)
from tests.test_events import FIA, event, events_reply, researched
from tests.test_incidents import incident, party
from tests.test_runs_api import ok, page, races, record_round


@contextmanager
def swept(env, race, before=None, pages=(), stopped=None):
    """Run the round, publish it and yield (client, data, exported round detail); the export must hold only published data."""
    config = env[0]
    with ran(env, race, before, pages, stopped) as (c, data):
        ok(c.post("/runs/1/publish", json={"confirm": True}))
        files = {p.relative_to(config.export_dir).as_posix(): p.read_text(encoding="utf-8") for p in config.export_dir.rglob("*.json")}
        assert [f for f in files if f.startswith("rounds/")] == [f"rounds/{race.season}-{race.rnd}.json"]
        dump = "".join(files.values())
        for private in ('"notes"', '"prompt"', '"raw_output"', "You are the", "structured_output", "total_cost_usd"):
            assert private not in dump, private
        detail = json.loads(files[f"rounds/{race.season}-{race.rnd}.json"])
        assert detail["version"] == ok(c.get("/runs/1"))["version"] and ok(c.get("/runs/1"))["status"] == "published"
        yield c, data, detail


def exported(detail, d):
    return next(x for x in detail["drivers"] if x["driver"] == d)["sessions"]


def test_a_2010_thin_data_race_with_no_pit_data_or_fastf1_runs_to_the_end_with_research_filling_the_gaps(env, ai):
    researched(ai, ("alonso", "Alonso's two-stop strategy: stops on laps 4 and 9."))
    finish(ai)
    race = Race(season=2010)
    race.timing = False  # no FastF1 before 2018; Bridgestone tyres, no compound data
    with swept(env, race, pages=[FIA]) as (c, data, detail):
        run = ok(c.get("/runs/1"))
        asked = [agent_input(x) for x in ai.calls if x["stdin"].startswith("You are the Researcher")]
    assert run["data_confidence"] == detail["data_confidence"] == "thin"
    assert {"pit_stops", "tyres"} <= set(data["unknown"])
    assert any("pit" in json.dumps(a).lower() for a in asked)
    assert [s["statement"] for s in detail["sources"]] == ["Alonso's two-stop strategy: stops on laps 4 and 9."]
    assert {s for d in detail["drivers"] for s, x in d["sessions"].items() if x["status"] == "rated"} == {"qualifying", "race", "weekend"}
    assert all(x["confidence"] == "thin" for d in detail["drivers"] for x in d["sessions"].values())


def sprint_weekend(season, order):
    """Round 2 of `season` is a sprint weekend; the sprint finishes in `order`."""
    def before(transport, _):
        transport.add(season_url(season), calendar(season, *(cal_race(season, n, f"GP {n}", f"{season}-0{n + 2}-10",
                                                                       **({"Sprint": {"date": f"{season}-04-09"}} if n == 2 else {})) for n in (1, 2, 3))))
        rows = [{"number": NUMBER[d], "position": str(i + 1), "positionText": str(i + 1), "points": "0",
                 "Driver": {"driverId": d, "code": d[:3].upper(), "givenName": d.title(), "familyName": d.title()},
                 "Constructor": {"constructorId": TEAMS[d]}, "grid": str(i + 1), "laps": "17", "status": "Finished"}
                for i, d in enumerate(order)]
        transport.add(f"{BASE}/{season}/2/sprint.json?limit=100&offset=0", page(races(season, 2, "SprintResults", rows), len(rows)))
        if season >= 2023:
            transport.add(f"{OPENF1}/sessions?year={season}", [])  # no OpenF1 session data: team radio and intervals unknown
    return before


def test_a_2021_sprint_weekend_rates_friday_qualifying_and_the_sprint_and_race_expected_comes_from_pace_not_the_sprint_grid(env, ai):
    finish(ai)
    race = Race(season=2021)
    race.grid.update(perez=5, sainz=2)  # the sprint set the grand prix grid; perez qualified 2nd on Friday
    with swept(env, race, sprint_weekend(2021, ["verstappen", "sainz", "leclerc", "albon", "perez", "sargeant"])) as (c, data, detail):
        perez = exported(detail, "perez")
    assert perez["qualifying"]["breakdown"]["start"]["controlled_position"] == 2  # Friday qualifying, not the sprint-set grid
    assert perez["sprint"]["status"] == "rated" and perez["sprint"]["breakdown"]["start"]["controlled_position"] == 5
    assert data["context"]["drivers"]["perez"]["grid"] == 5
    assert data["expected"]["perez"]["race"] == perez["race"]["breakdown"]["start"]["expected"] == [1, 2]  # red bull's race pace
    assert [(p["session"], p["weight"]) for p in perez["weekend"]["breakdown"]["sessions"]] == [("race", 0.6), ("qualifying", 0.25), ("sprint", 0.15)]


def test_a_2023_sprint_weekend_folds_the_shootout_into_the_sprint_with_weights_60_25_15(env, ai):
    finish(ai)
    with swept(env, Race(season=2023), sprint_weekend(2023, ["verstappen", "perez", "leclerc", "sainz", "albon", "sargeant"])) as (c, _, detail):
        rnd = next(r for r in ok(c.get("/calendar/2023"))["rounds"] if r["round"] == 2)
    assert rnd["sprint"] == "sprint_shootout"
    for d in detail["drivers"]:
        assert set(d["sessions"]) == {"qualifying", "sprint", "race", "weekend"}  # no separate shootout rating
        assert [(p["session"], p["weight"]) for p in d["sessions"]["weekend"]["breakdown"]["sessions"]] == [("race", 0.6), ("qualifying", 0.25), ("sprint", 0.15)]


def test_a_red_flagged_shortened_race_rates_what_was_run_and_notes_the_reduced_points(env, ai):
    finish(ai)
    race = Race(laps=9)  # stopped under the red flag on lap 9, enough clean laps before it to judge
    race.status = {9: "5"}

    def half_points(transport, _):
        url = f"{BASE}/2018/2/results.json?limit=100&offset=0"
        transport.add(url, json.loads(json.dumps(transport.routes[url]).replace('"points": "0"', '"points": "12.5"', 1)))

    with swept(env, race, half_points) as (c, _, detail):
        rated = ok(c.get("/runs/1/race"))
    assert rated["status"] == detail["race"]["status"] == "rated"
    assert rated["notes"]["reduced_points"] == {"winner_points": 12.5, "full_points": 25, "laps_run": 9}
    assert all(d["sessions"]["race"]["status"] == "rated" for d in detail["drivers"])


def test_out_on_lap_1_not_at_fault_is_NR_with_qualifying_rated_and_partly_at_fault_is_rated_from_the_on_course_result_with_the_deduction(env, ai):
    events_reply(ai, event("hit_by_car", "leclerc", -3, lap=1, retired=True, other_fault_share=1),
                 event("hit_by_car", "albon", -1, lap=1, retired=True, other_fault_share=0.5))
    ai.reply(INCIDENTS, claude_result({"incidents": [
        incident(1, [party("perez", 100), party("leclerc", 0)], "moderate", 1.0),
        incident(1, [{**party("albon", 50), "on_course_for": 5}, party("sargeant", 50)], "moderate", 1.0)]}))
    finish(ai)
    race = Race()
    race.times["leclerc"], race.times["albon"] = race.times["leclerc"][:1], race.times["albon"][:1]
    with swept(env, race) as (c, _, detail):
        leclerc, albon = exported(detail, "leclerc"), exported(detail, "albon")
    assert (leclerc["race"]["status"], leclerc["race"]["breakdown"]["reason"]) == ("NR", "out on lap 1, not at fault")
    assert leclerc["qualifying"]["status"] == "rated"
    race_ = albon["race"]
    assert race_["status"] == "rated" and race_["breakdown"]["start"]["controlled_position"] == 5  # on course for P5, not his last place
    assert [(x["id"], x["caused_loss"], x["value"]) for x in race_["breakdown"]["deductions"]] == [("I2", True, 0.5)]  # 1.0 x 50%, once
    assert race_["score"] == 6.0  # matched Expected (P5-6) 6.5 - 0.5


def test_a_mechanical_dnf_before_25_percent_is_NR_and_counts_against_team_reliability(env, ai):
    events_reply(ai, event("mechanical_failure", "sargeant", -1, lap=2, retired=True))
    ai.reply('"rated": "team:williams"', claude_result(team_judgment(failures=[{"event": "E1", "control": "team", "note": "gearbox", "cites": ["E1"]}])))
    finish(ai)
    race = Race()
    race.times["sargeant"] = race.times["sargeant"][:2]
    with swept(env, race) as (c, _, detail):
        williams = next(t for t in detail["teams"] if t["team"] == "williams")
    sargeant = exported(detail, "sargeant")
    assert sargeant["race"]["status"] == "NR" and sargeant["race"]["breakdown"]["distance_run"] == 2 / 12
    assert sargeant["qualifying"]["status"] == "rated"
    rel = williams["categories"]["reliability"]
    assert [f["kind"] for f in rel["breakdown"]["failures"]] == ["team"] and rel["score"] < 10


def test_a_substitute_is_rated_only_for_the_session_driven_on_the_same_scale_with_the_context_shown(env, ai):
    finish(ai)
    first = Race(rnd=1)

    def before(transport, fastf1):
        first.record(transport, fastf1)
        rename(transport, f"{BASE}/2018/2/qualifying.json?limit=100&offset=0", "albon", "kubica")  # kubica qualified albon's williams

    with swept(env, Race(), before) as (c, _, detail):
        kubica, albon = exported(detail, "kubica"), exported(detail, "albon")
    assert (kubica["qualifying"]["status"], kubica["race"]["status"], albon["qualifying"]["status"]) == ("rated", "NR", "NR")
    [call] = [agent_input(x) for x in judge_calls(ai) if agent_input(x)["rated"] == "kubica:qualifying"]
    assert call["context"]["driver"]["substitute"] is True
    # no curve: the car's Expected and the same table as his teammate
    assert call["expected"] == kubica["qualifying"]["breakdown"]["start"]["expected"] == exported(detail, "sargeant")["qualifying"]["breakdown"]["start"]["expected"]


def test_a_grid_penalty_and_a_pit_lane_start_take_expected_from_pace_with_the_reason_noted(env, ai):
    finish(ai)
    race = Race()
    race.grid.update(perez=6, sargeant=5, albon=4, sainz=0)  # perez qualified 2nd: a 4-place penalty; sainz from the pit lane (parc fermé change)
    with swept(env, race) as (_, data, detail):
        pass
    assert data["context"]["drivers"]["perez"]["grid_penalty"] == 4
    assert exported(detail, "perez")["race"]["breakdown"]["start"]["expected"] == [1, 2]  # red bull's pace, not P6
    sainz = data["expected"]["sainz"]
    assert sainz["race"] == exported(detail, "sainz")["race"]["breakdown"]["start"]["expected"] == [3, 4]
    assert "pit-lane start" in sainz["race_basis"]
    [call] = [agent_input(x) for x in judge_calls(ai) if agent_input(x)["rated"] == "sainz:race"]
    assert "pit-lane start" in call["expected_basis"]


def test_double_points_at_abu_dhabi_2014_raise_the_stakes_and_a_mistakes_impact(env, ai):
    ai.reply(INCIDENTS, claude_result({"incidents": [{**incident(5, [party("perez", 100)], "moderate", 1.0, mistake="spin"),
                                                      "stakes": 1.25, "stakes_reason": "double_points"}]}))
    finish(ai)
    race = Race(season=2014, rnd=19)
    race.timing = False

    def season(transport, fastf1):
        transport.add(season_url(2014), calendar(2014, *(cal_race(2014, n, f"GP {n}", (date(2014, 3, 16) + timedelta(weeks=n)).isoformat()) for n in range(1, 20))))
        for n in range(1, 20):  # the earlier rounds (pit median, form) and round 19's status and standings before it
            record_round(transport, 2014, n)
        race.record(transport, fastf1)

    with swept(env, race, season) as (_, data, detail):
        [rj] = [agent_input(x) for x in ai.calls if x["stdin"].startswith(RACE_JUDGE)]
    ps = data["context"]["stakes"]["points_system"]
    assert (ps["double_points"], ps["max_points_this_race"]) == (True, 50)
    assert rj["stakes"] and rj["reduced_points"] is None
    [d] = exported(detail, "perez")["race"]["breakdown"]["deductions"]
    assert (d["stakes"], d["stakes_reason"], d["value"]) == (1.25, "double_points", 1.25)


def test_the_fastest_lap_point_era_puts_the_extra_point_in_the_stakes(env, ai):
    ai.reply(INCIDENTS, claude_result({"incidents": [{**incident(5, [party("perez", 100)], "minor", 0.5, mistake="lock_up"),
                                                      "stakes": 1.1, "stakes_reason": "fastest_lap_point"}]}))
    finish(ai)
    with swept(env, Race(season=2019)) as (_, data, detail):
        [judge] = [agent_input(x) for x in judge_calls(ai) if agent_input(x)["rated"] == "perez:race"]
    assert data["context"]["stakes"]["points_system"]["fastest_lap_point"] is True
    assert judge["context"]["points_system"]["max_points_this_race"] == 26
    [d] = exported(detail, "perez")["race"]["breakdown"]["deductions"]
    assert (d["stakes_reason"], round(d["value"], 3)) == ("fastest_lap_point", 0.55)


def test_offline_mid_fetch_pauses_the_run_and_resume_finishes_it_with_no_repeated_fetches(env, ai):
    finish(ai)
    transport = env[1]
    url = f"{BASE}/2018/2/qualifying.json?limit=100&offset=0"
    seen = {}

    def drop(t, _):
        t.fail(url, *["network"] * 6)  # the first try and every retry fail

    def resume(c, run):
        assert run["status"] == "paused_offline"
        seen["before"] = set(transport.requests) - {url}
        transport.requests.clear()
        ok(c.post("/runs/1/resume"))

    with swept(env, Race(), drop, stopped=resume) as (_, _, detail):
        pass
    assert transport.requests[0] == url and not set(transport.requests) & seen["before"]
    assert detail["race"]["status"] == "rated"


def test_a_usage_limit_mid_run_pauses_the_queue_and_resume_finishes_it(env, ai):
    ai.reply(RACE_JUDGE, CLAUDE_USAGE_LIMIT, once=True)
    finish(ai)

    def resume(c, run):
        assert run["status"] == "paused_limit" and ok(c.get("/queue"))["paused"]
        ok(c.post("/queue/resume"))

    with swept(env, Race(), stopped=resume) as (_, _, detail):
        pass
    assert len(judge_calls(ai)) == 12  # driver judges ran once: resume picked up at the race judge
    assert detail["race"]["status"] == "rated"
