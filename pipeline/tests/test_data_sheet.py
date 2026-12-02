"""Pipeline API seam: the data sheet (spec: Data sheet; framework §2.3, §6, §11, §12).

Each test records a round (test_compute.Race plus extra sessions), runs it and reads GET /runs/{id}/data-sheet.
The query helpers (what-if gaps, research facts) are the data sheet's public interface for later stages.
"""

import pytest

from f1pipeline import datasheet
from tests.test_calendar_api import BASE, calendar, env, season_url  # noqa: F401 (env is a fixture)
from tests.test_calendar_api import race as cal_race
from tests.test_compute import NUMBER, TEAMS, Race, ran
from tests.test_data_resilience import OPENF1
from tests.test_runs_api import idle, ok, page, races, run_rounds, wait_until


def sheet_of(c, run_id=1):
    return ok(c.get(f"/runs/{run_id}/data-sheet"))


def one(sheet, kind, subject=None, session=None):
    [f] = datasheet.find(sheet, kind, subject=subject, session=session)
    return f


def test_every_fact_has_a_unique_id_kind_value_and_source_and_ids_are_stable_when_built_again(env):
    with ran(env, Race()) as (c, _):
        first = sheet_of(c)
        run_rounds(c, 2, season=2018)  # version 2 of the same round, built from the same (cached) data
        wait_until(c, idle)
        second = sheet_of(c, 2)
    ids = [f["id"] for f in first["facts"]]
    assert len(ids) == len(set(ids)) and all(i.startswith("D") for i in ids)
    assert all({"id", "kind", "session", "subject", "value", "source"} <= set(f) for f in first["facts"])
    assert first["facts"] == second["facts"]
    race = one(first, "classification", "verstappen", "race")
    assert race["source"] == "timing" and race["value"]["position"] == 1 and race["value"]["label"] == "on_track"
    quali = one(first, "classification", "perez", "qualifying")
    assert quali["value"]["position"] == 2 and quali["value"]["label"] == "on_track"
    assert one(first, "grid", "perez", "race")["value"]["reason"] == "as classified in qualifying"
    car = one(first, "car_potential", "red_bull")["value"]
    assert car["one_lap"] == {"rank": 1, "positions": [1, 2]} and car["long_run"]["rank"] == 1 and car["setup_bias"] == "balanced"
    assert one(first, "car_potential", "williams")["value"]["one_lap"]["positions"] == [5, 6]
    gap = one(first, "teammate_gap", "perez")["value"]
    assert (gap["teammate"], gap["qualifying_s"], gap["qualifying_session"]) == ("verstappen", 0.1, "q3") and gap["race_pace_s"] > 0


def test_2010_bahrain_has_no_pit_or_tyre_data_so_those_facts_are_marked_missing_for_research_to_fill(env):
    race = Race(season=2010, rnd=1)
    race.timing = False  # no FastF1 before 2018, no Jolpica pit stops before 2011
    with ran(env, race) as (c, _):
        sheet = sheet_of(c)
    gaps = {f["kind"] for f in datasheet.missing(sheet)}
    assert {"pit_stops", "stints", "neutralisations", "green_flag_laps"} <= gaps
    assert not datasheet.find(sheet, "pit_stop") and one(sheet, "classification", "albon", "race")["value"]["label"] == "on_track"
    pits = one(sheet, "pit_stops")
    added = datasheet.add_research(sheet, "pit_stop", "albon", {"lap": 4, "stop": 1}, ["https://www.fia.com/report"], session="race", fills=pits["id"])
    assert added["source"] == "research" and added["urls"] == ["https://www.fia.com/report"] and added["fills"] == pits["id"]
    assert added["id"] not in {f["id"] for f in sheet["facts"][:-1]} and datasheet.fact(sheet, added["id"]) == added
    with pytest.raises(ValueError):
        datasheet.add_research(sheet, "pit_stop", "albon", {"lap": 9}, [])


def test_a_safety_car_drive_through_is_not_a_stop_and_what_if_gaps_come_from_summed_lap_times(env):
    race = Race()
    race.status = {5: "4"}  # safety car on lap 5
    race.pits = {"leclerc": [5, 8]}  # through the pit lane under the safety car, then a real stop
    race.compounds["leclerc"] = [("MEDIUM", 8), ("HARD", 12)]
    race.times["leclerc"][7] += 20.0  # the in-lap of the real stop: 20 s lost
    race.result_status = {"albon": "Hydraulics"}
    with ran(env, race) as (c, _):
        sheet = sheet_of(c)
    # §6 guides: 22.0 s against the 22.5 s median of the season's earlier round
    assert one(sheet, "pit_stop_guide", "ferrari")["value"] == {"stops": 1, "mean_s": 22.0, "era_median_s": 22.5, "median_basis": "earlier rounds", "guide_score": 7.5}
    assert [f["driver"] for f in one(sheet, "reliability_guide", "williams")["value"]["possible_failures"]] == ["albon"]
    assert one(sheet, "reliability_guide", "ferrari")["value"]["possible_failures"] == []
    [stop] = datasheet.find(sheet, "pit_stop", "leclerc")
    assert {k: stop["value"][k] for k in ("stop", "lap", "own_lap", "duration_s", "owner")} == {"stop": 1, "lap": 8, "own_lap": 8, "duration_s": 22.0, "owner": None}
    assert one(sheet, "pit_passage", "leclerc")["value"]["reason"] == "safety_car_drive_through"
    assert one(sheet, "neutralisation")["value"] == {"type": "safety_car", "from_lap": 5, "to_lap": 5}
    assert one(sheet, "pit_loss")["value"] == {"seconds": 20.0, "stops_measured": 1}
    # verstappen 100 + 90 + 90 vs perez 110.6 + 90.6 + 90.6 after three laps
    assert datasheet.gap(sheet, "verstappen", "perez", 3) == 11.8
    assert datasheet.stop_keeps_position(sheet, "verstappen", 3) == {"driver": "verstappen", "lap": 3, "position": 1, "behind": "perez",
                                                                       "gap_s": 11.8, "pit_loss_s": 20.0, "keeps_position": False}
    sc = one(sheet, "what_if", "verstappen")["value"]
    assert (sc["question"], sc["period"], sc["lap"], sc["behind"], sc["keeps_position"]) == ("stop_keeps_position", "safety_car", 5, "perez", False)
    assert one(sheet, "green_flag_laps", "verstappen")["value"] == {"laps": 11, "race_green_laps": 11, "share": 1.0}


def test_a_red_flag_is_recorded_as_a_period_and_gaps_restart_after_it_and_each_lead_change_has_its_gaps(env):
    race = Race()
    race.status = {6: "5"}
    race.times["verstappen"][8] += 20.0  # lap 9: verstappen loses 20 s and perez takes the lead
    with ran(env, race) as (c, _):
        sheet = sheet_of(c)
    assert one(sheet, "neutralisation")["value"] == {"type": "red_flag", "from_lap": 6, "to_lap": 6}
    assert one(sheet, "race_segments")["value"] == [[1, 6], [7, 12]]
    assert not datasheet.find(sheet, "what_if", "verstappen")  # no stop question for a red flag: everyone changes tyres
    # summed from the restart (lap 7): lap 8 perez 1.2 s behind; lap 9 verstappen 290 s vs perez 271.8 s
    assert one(sheet, "what_if", "race")["value"] == {"question": "lead_change", "lap": 9, "new_leader": "perez", "old_leader": "verstappen",
                                                      "gap_before_s": 1.2, "gap_after_s": 18.2}
    assert one(sheet, "green_flag_laps", "perez")["value"]["laps"] == 11


def test_a_lapped_cars_stop_is_counted_on_the_leaders_lap_and_a_non_starter_is_labelled(env):
    race = Race()
    race.times["sargeant"] = [160.0] + [100.0] * 10  # a lap down at the flag
    race.result_status = {"sargeant": "+1 Lap", "albon": "Did not start"}
    race.times["albon"] = []
    race.pits = {"sargeant": [10]}
    race.compounds["sargeant"] = [("MEDIUM", 10), ("HARD", 12)]
    with ran(env, race) as (c, _):
        sheet = sheet_of(c)
    stop = one(sheet, "pit_stop", "sargeant")["value"]
    assert (stop["lap"], stop["own_lap"]) == (11, 10)  # verstappen had done 11 laps (1000 s) when sargeant finished his 10th (1060 s)
    assert one(sheet, "classification", "sargeant", "race")["value"]["label"] == "on_track"
    dns = one(sheet, "classification", "albon", "race")["value"]
    assert dns["did_not_start"] and dns["position"] == 6 and dns["laps"] == 0
    assert one(sheet, "grid", "albon", "race")["value"]["reason"] == "did not start"
    assert one(sheet, "green_flag_laps", "albon")["value"]["laps"] == 0


def sprint(season, order, grid, sessions=None):
    """Round 2 of `season` is a sprint weekend: the sprint finishes in `order` from `grid`; `sessions` are extra FastF1 sessions."""
    def before(transport, fastf1):
        transport.add(season_url(season), calendar(season, *(cal_race(season, n, f"GP {n}", f"{season}-0{n + 2}-10",
                                                                       **({"Sprint": {"date": f"{season}-04-09"}} if n == 2 else {})) for n in (1, 2, 3))))
        rows = [{"number": NUMBER[d], "position": str(i + 1), "positionText": str(i + 1), "points": "0",
                 "Driver": {"driverId": d, "code": d[:3].upper(), "givenName": d.title(), "familyName": d.title()},
                 "Constructor": {"constructorId": TEAMS[d]}, "grid": str(grid[d]), "laps": "17", "status": "Finished"}
                for i, d in enumerate(order)]
        transport.add(f"{BASE}/{season}/2/sprint.json?limit=100&offset=0", page(races(season, 2, "SprintResults", rows), len(rows)))
        if season >= 2023:
            transport.add(f"{OPENF1}/sessions?year={season}", [])
        for name, session in (sessions or {}).items():
            fastf1.sessions[(season, 2, name)] = session
    return before


def test_a_disqualification_from_qualifying_labels_the_positions_and_gives_the_grid_reasons_2021_sao_paulo_shape(env):
    race = Race(season=2021)
    race.quali_classified = ["perez", "leclerc", "sainz", "albon", "sargeant", "verstappen"]  # fastest, then disqualified
    race.grid = {"perez": 1, "leclerc": 2, "sainz": 3, "albon": 4, "sargeant": 5, "verstappen": 6}  # sprint P4, then a grid penalty
    q = {"laps": [], "track_status": [], "weather": [], "results": [],
         "race_control": [{"time": "0", "lap": None, "category": "Other", "flag": None, "message": "CAR 1 (VER) DISQUALIFIED FROM QUALIFYING", "driver_number": None}]}
    before = sprint(2021, ["perez", "leclerc", "sainz", "verstappen", "albon", "sargeant"],
                    {"perez": 1, "leclerc": 2, "sainz": 3, "albon": 4, "sargeant": 5, "verstappen": 6}, {"Q": q})
    with ran(env, race, before) as (c, _):
        sheet = sheet_of(c)
    label = lambda d, s: one(sheet, "classification", d, s)["value"]["label"]
    v = one(sheet, "classification", "verstappen", "qualifying")["value"]
    assert (v["position"], v["on_track_position"], v["label"]) == (6, 1, "after_disqualification")
    assert label("perez", "qualifying") == label("albon", "qualifying") == "after_disqualification"  # moved up one by it
    assert one(sheet, "grid", "verstappen", "sprint")["value"]["reason"] == "disqualified from qualifying: classified 6, starts 6"
    race_grid = one(sheet, "grid", "verstappen", "race")["value"]
    assert (race_grid["set_by"], race_grid["set_by_position"]) == ("sprint", 4) and race_grid["reason"].startswith("2 places behind his sprint position")
    assert label("verstappen", "sprint") == "on_track" and not one(sheet, "classification", "verstappen", "sprint")["value"]["on_track_checked"]
    assert one(sheet, "grid", "perez", "race")["value"]["reason"] == "as classified in sprint"


def test_a_sprint_weekend_has_all_four_sessions_classified_and_a_sprint_penalty_is_labelled(env):
    official = ["verstappen", "perez", "leclerc", "sainz", "albon", "sargeant"]
    shootout = {"laps": [], "track_status": [], "weather": [], "race_control": [],
                "results": [{"driver_number": NUMBER[d], "position": i + 1, "status": None, "q1": 92.0 + i / 10, "q2": 91.0 + i / 10, "q3": 90.0 + i / 10}
                            for i, d in enumerate(official)]}
    on_track = ["verstappen", "sainz", "perez", "leclerc", "albon", "sargeant"]  # sainz second on the road, then a 5 s penalty
    sprint_laps = {"laps": [{"driver_number": NUMBER[d], "lap": 17, "position": i + 1} for i, d in enumerate(on_track)],
                   "track_status": [], "weather": [], "race_control": [], "results": []}
    before = sprint(2023, official, {d: i + 1 for i, d in enumerate(official)}, {"SS": shootout, "S": sprint_laps})
    with ran(env, Race(season=2023), before) as (c, _):
        sheet = sheet_of(c)
    assert {f["session"] for f in datasheet.find(sheet, "classification")} == {"qualifying", "sprint_qualifying", "sprint", "race"}
    sq = one(sheet, "classification", "perez", "sprint_qualifying")["value"]
    assert (sq["position"], sq["label"], sq["q3"]) == (2, "on_track", 90.1)
    s = one(sheet, "classification", "sainz", "sprint")["value"]
    assert (s["position"], s["on_track_position"], s["label"], s["on_track_checked"]) == (4, 2, "after_penalty", True)
    assert one(sheet, "classification", "verstappen", "sprint")["value"]["label"] == "on_track"
    assert one(sheet, "grid", "perez", "sprint")["value"]["reason"] == "as classified in sprint qualifying"
    assert one(sheet, "grid", "perez", "race")["value"]["set_by"] == "qualifying"
