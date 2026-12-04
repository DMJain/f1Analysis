"""Pipeline API seam: the compute step (pace model, Expected, position changes, pit times, track difficulty, stakes, pre-race expectation).

Each test records a race (Jolpica tables plus FastF1 timing), runs the round and reads GET /runs/{id}/data.
"""

import json
from contextlib import contextmanager

import httpx
import yaml
from fastapi.testclient import TestClient

from f1pipeline import source_gate
from f1pipeline.app import create_app
from f1pipeline.bundle import ERA_STARTS
from tests.test_calendar_api import BASE, env  # noqa: F401 (env is a fixture)
from tests.test_data_resilience import record_circuit
from tests.test_runs_api import idle, ok, page, races, record_round, record_season, run_rounds, wait_until

# Three teams, two cars each. Base lap times: red bull fastest, then ferrari, then williams.
TEAMS = {"verstappen": "red_bull", "perez": "red_bull", "leclerc": "ferrari", "sainz": "ferrari", "albon": "williams", "sargeant": "williams"}
BASE_LAP = {"verstappen": 90.0, "perez": 90.6, "leclerc": 90.3, "sainz": 90.4, "albon": 91.5, "sargeant": 91.9}
NUMBER = {d: str(i + 1) for i, d in enumerate(TEAMS)}
NATIONALITY = {"verstappen": "Dutch", "perez": "Mexican", "leclerc": "Monegasque", "sainz": "Spanish", "albon": "Thai", "sargeant": "American"}


def fmt(s):
    return None if s is None else f"{int(s // 60)}:{s % 60:06.3f}"


class Race:
    """A recorded race. Lap times decide positions; tweak the fields before record()."""

    def __init__(self, season=2018, rnd=2, laps=12):
        self.season, self.rnd, self.laps = season, rnd, laps
        self.grid = {d: i + 1 for i, d in enumerate(TEAMS)}
        self.quali = {d: {"q1": 91.0 + i * 0.1, "q2": 90.5 + i * 0.1, "q3": 90.0 + i * 0.1} for i, d in enumerate(TEAMS)}
        # Spread the field 10 s apart on lap 1 so everyone stays in clean air and in grid order.
        self.times = {d: [BASE_LAP[d] + 10 * self.grid[d]] + [BASE_LAP[d]] * (laps - 1) for d in TEAMS}
        self.compounds = {d: [("MEDIUM", laps)] for d in TEAMS}  # stints: (compound, last lap)
        self.status = {}  # lap -> FastF1 track status ("4" SC, "6" VSC, "5" red)
        self.pits = {}  # driver -> [in-laps]
        self.speed = {d: 310.0 for d in TEAMS}
        self.timing = True
        self.practice = {}  # "FP2" -> {driver: [lap times]} (one long run each)
        self.pit_durations = {}  # (driver, lap) -> seconds
        self.race_control = []  # FastF1 race control messages
        self.classified = None  # results order when it differs from the finish on track (a post-race penalty)
        self.result_status = {}  # driver -> results status when it isn't Finished / Accident (e.g. "+1 Lap", "Did not start")
        self.quali_classified = None  # qualifying order when it differs from the times (a disqualification)

    def cum(self):
        return {d: [sum(t[: i + 1]) for i in range(len(t))] for d, t in self.times.items()}

    def order(self, lap):
        cum = self.cum()
        on = [d for d in TEAMS if len(self.times[d]) >= lap]
        return sorted(on, key=lambda d: cum[d][lap - 1])

    def finish(self):
        cum = self.cum()
        return sorted(TEAMS, key=lambda d: (-len(self.times[d]), cum[d][-1] if self.times[d] else 0))

    def tyre(self, d, lap):
        start = 1
        for stint, (compound, last) in enumerate(self.compounds[d], 1):
            if lap <= last:
                return compound, stint, lap - start + 1
            start = last + 1
        return None, None, None

    def record(self, transport, fastf1):
        s, r = self.season, self.rnd
        url = f"{BASE}/{s}/{r}"
        finish = self.classified or self.finish()
        results = [{"number": NUMBER[d], "position": str(i + 1), "positionText": str(i + 1), "points": "0",
                    "Driver": {"driverId": d, "code": d[:3].upper(), "givenName": d.title(), "familyName": d.title(), "nationality": NATIONALITY[d]},
                    "Constructor": {"constructorId": TEAMS[d], "name": TEAMS[d]}, "grid": str(self.grid[d]), "laps": str(len(self.times[d])),
                    "status": self.result_status.get(d, "Finished" if len(self.times[d]) == self.laps else "Accident")} for i, d in enumerate(finish)]
        quali = self.quali_classified or sorted(TEAMS, key=lambda d: min((v for v in self.quali[d].values() if v), default=999))  # no time: last
        qrows = [{"position": str(i + 1), "Driver": {"driverId": d}, "Constructor": {"constructorId": TEAMS[d]},
                  **{k.upper(): fmt(v) for k, v in self.quali[d].items() if v}} for i, d in enumerate(quali)]
        transport.add(f"{url}/results.json?limit=100&offset=0", page(races(s, r, "Results", results), len(results)))
        transport.add(f"{url}/qualifying.json?limit=100&offset=0", page(races(s, r, "QualifyingResults", qrows), len(qrows)))
        laps = [{"number": str(n), "Timings": [{"driverId": d, "position": str(p + 1), "time": fmt(self.times[d][n - 1])} for p, d in enumerate(self.order(n))]}
                for n in range(1, self.laps + 1)]
        transport.add(f"{url}/laps.json?limit=100&offset=0", page(races(s, r, "Laps", laps), sum(len(l["Timings"]) for l in laps)))
        stops = [{"driverId": d, "lap": str(l), "stop": str(i + 1), "time": "14:00:00", "duration": str(self.pit_durations.get((d, l), 22.0))}
                 for d, ls in self.pits.items() for i, l in enumerate(ls)]
        transport.add(f"{url}/pitstops.json?limit=100&offset=0", page(races(s, r, "PitStops", stops), len(stops)))
        if self.timing:
            rows = []
            for n in range(1, self.laps + 1):
                for p, d in enumerate(self.order(n)):
                    compound, stint, life = self.tyre(d, n)
                    rows.append({"driver_number": NUMBER[d], "lap": n, "lap_time": self.times[d][n - 1], "sector1": 30.0, "sector2": 30.0, "sector3": 30.0,
                                 "speed_i1": 290.0, "speed_i2": 280.0, "speed_fl": 300.0, "speed_st": self.speed[d], "compound": compound, "stint": stint,
                                 "tyre_life": life, "pit_out_lap": n - 1 in self.pits.get(d, []), "pit_in_time": None, "pit_out_time": None,
                                 "position": p + 1, "track_status": self.status.get(n, "1")})
            fastf1.sessions[(s, r, "R")] = {"laps": rows, "track_status": [], "race_control": self.race_control,
                                            "weather": [{"time": 0.0, "air_temp": 20.0, "track_temp": 30.0, "humidity": 50.0, "pressure": 1000.0,
                                                         "rainfall": False, "wind_speed": 1.0, "wind_direction": 0}]}
        for name, runs in self.practice.items():
            rows = [{"driver_number": NUMBER[d], "lap": i + 1, "lap_time": t, "sector1": None, "sector2": None, "sector3": None, "speed_i1": None,
                     "speed_i2": None, "speed_fl": None, "speed_st": None, "compound": "HARD", "stint": 1, "tyre_life": i + 1, "pit_out_lap": False,
                     "pit_in_time": None, "pit_out_time": None, "position": None, "track_status": "1"}
                    for d, ts in runs.items() for i, t in enumerate(ts)]
            fastf1.sessions[(s, r, name)] = {"laps": rows, "track_status": [], "weather": [], "race_control": []}


@contextmanager
def ran(env, race: Race, before=None, pages=(), stopped=None, during=None, queued=None):
    """Record the season, override the race round with `race`, run it and yield (client, data).

    pages: URLs the researcher reads through the source gate (logged for run 1 and saved in its round folder), as if it read them.
    queued(client): called with the queue paused once run 1 is queued, before anything runs (e.g. to add an observation).
    stopped(client, run): called once the queue first goes idle (a paused run), to check it and resume it.
    during(client): called right after the round is queued, while it runs (e.g. to cancel it mid-call and resume it)."""
    config, transport, _ = env
    record_season(transport, race.season)
    record_circuit(transport, race.season - 1, 1)
    for s in range(max(y for y in ERA_STARTS if y <= race.season), race.season - 1):  # older seasons of the era: no race at this circuit
        transport.add(f"{BASE}/{s}/circuits/albert_park/results.json?limit=100&offset=0", page({"RaceTable": {"Races": []}}, 0))
    race.record(transport, config.fastf1)
    if before:
        before(transport, config.fastf1)
    with TestClient(create_app(config)) as c:
        ok(c.get(f"/calendar/{race.season}"))
        if pages or queued:
            ok(c.post("/queue/pause"))
        run_rounds(c, race.rnd, season=race.season)
        if pages:
            gate = source_gate.Gate(yaml.safe_load(config.numbers_path.read_text(encoding="utf-8")), config.db_path, 1, transport,
                                    folder=config.data_dir / "runs" / "1")
            for url in pages:
                transport.add(url, httpx.Response(200, headers={"content-type": "text/html"},
                                                  content=f"<html><head><title>Report</title></head><body>Page {url}.</body></html>".encode()))
                gate.fetch(url)
        if queued:
            queued(c)
        if pages or queued:
            ok(c.post("/queue/resume"))
        if during:
            during(c)
        wait_until(c, idle)
        if stopped:
            stopped(c, ok(c.get("/runs/1")))
            wait_until(c, idle)
        run = ok(c.get("/runs/1"))
        assert run["status"] == "needs_review", run["error"]
        yield c, ok(c.get("/runs/1/data"))


def test_qualifying_gaps_to_pole_and_teammate_per_session(env):
    with ran(env, Race()) as (_, data):
        q = data["pace"]["drivers"]["perez"]["qualifying"]
    # perez is second in every session: 0.1 s off pole (verstappen, his teammate)
    assert q["q3"] == {"time_s": 90.1, "gap_to_pole_s": 0.1, "gap_to_teammate_s": 0.1}
    assert q["q1"]["gap_to_pole_s"] == 0.1


def results_url(season, rnd):
    return f"{BASE}/{season}/{rnd}/results.json?limit=100&offset=0"


def rename(transport, url, old, new):
    """Swap a driver id inside a recorded response (another driver in that seat)."""
    transport.add(url, json.loads(json.dumps(transport.routes[url]).replace(f'"{old}"', f'"{new}"')))


def test_context_card_era_grid_penalty_pit_lane_start_rookie_substitute_weather_and_stakes(env):
    race = Race()
    race.grid.update(perez=6, sargeant=5, albon=4, sainz=0)  # perez qualified 2nd: a 4-place penalty; sainz starts from the pit lane
    first = Race(rnd=1)

    def before(transport, fastf1):
        first.record(transport, fastf1)
        rename(transport, results_url(2018, 1), "sargeant", "latifi")  # sargeant is in for latifi this weekend
        rename(transport, results_url(2017, 3), "alonso", "verstappen")  # verstappen raced last season

    with ran(env, race, before) as (_, data):
        ctx = data["context"]
    assert ctx["era"] == {"season": 2018, "era_start": 2017, "regulations": [
        "2010 refuelling ban", "2011 Pirelli, DRS, KERS", "2014 hybrid V6", "2015 VSC introduced", "2017 wider cars"]}
    perez, sainz = ctx["drivers"]["perez"], ctx["drivers"]["sainz"]
    assert (perez["qualifying_position"], perez["grid"], perez["grid_penalty"], perez["pit_lane_start"]) == (2, 6, 4, False)
    assert (sainz["pit_lane_start"], sainz["grid_penalty"]) == (True, None)
    assert ctx["drivers"]["sargeant"]["substitute"] is True and ctx["drivers"]["albon"]["substitute"] is False
    assert ctx["drivers"]["verstappen"]["rookie"] is False and ctx["drivers"]["albon"]["rookie"] is None  # unknown from data: left for the context agent
    assert ctx["weather"]["conditions"] == "dry" and ctx["weather"]["rainfall"] is False
    assert ctx["neutralisations"] == {"safety_car": [], "vsc": [], "red_flag": []}
    stakes = ctx["stakes"]
    assert stakes["points_system"] == {"race_points": [25, 18, 15, 12, 10, 8, 6, 4, 2, 1], "fastest_lap_point": False, "double_points": False, "max_points_this_race": 25}
    assert [(r["id"], r["points"], r["gap_to_leader"]) for r in stakes["drivers"]] == [("alonso", 25.0, 0.0), ("vettel", 18.0, 7.0)]


def test_points_system_follows_the_year(env):
    with ran(env, Race(season=2019)) as (_, data):
        assert data["context"]["stakes"]["points_system"]["max_points_this_race"] == 26  # fastest-lap point


def test_race_pace_is_the_median_clean_air_lap_fuel_corrected_leaving_out_lap_1_pit_and_safety_car_laps(env):
    race = Race()
    race.status[5] = "4"
    race.pits["perez"] = [8]
    race.times["perez"][7] += 20  # the stop
    race.compounds["perez"] = [("MEDIUM", 8), ("HARD", 12)]
    with ran(env, race) as (_, data):
        drivers, field = data["pace"]["drivers"], data["pace"]["race_field"]
    v = drivers["verstappen"]["race"]
    assert v["clean_laps"] == 10  # 12 laps less lap 1 and the safety-car lap 5
    assert drivers["perez"]["race"]["clean_laps"] == 8  # also less his in-lap 8 and out-lap 9
    # 90.0 s a lap flat: corrected to an empty tank (100 kg x 0.03 s/kg = 3 s at the start, burnt evenly) -> 87.0 s
    assert v["by_compound"] == {"MEDIUM": {"median_s": 87.0, "laps": 10}}
    assert field["fuel"] == {"start_kg": 100, "s_per_kg": 0.03} and data["context"]["neutralisations"]["safety_car"] == [5]
    assert drivers["perez"]["race"]["by_compound"] == {"MEDIUM": {"median_s": 87.6, "laps": 5}}  # 3 HARD laps: too few for a signal
    assert v["delta_to_field_s"] < drivers["leclerc"]["race"]["delta_to_field_s"] < drivers["albon"]["race"]["delta_to_field_s"]


def test_laps_after_a_failure_slows_a_car_to_the_end_are_left_out_of_its_pace(env):
    race = Race(laps=16)
    race.times["verstappen"][8:] = [93.0] * 8  # a 3 s a lap failure from lap 9, still running at the end
    with ran(env, race) as (_, data):
        v, cars = data["pace"]["drivers"]["verstappen"]["race"], data["pace"]["cars"]
    assert v["slow_from_lap"] == 9 and data["pace"]["drivers"]["leclerc"]["race"]["slow_from_lap"] is None
    assert cars["red_bull"]["race_pace_rank"] == 1  # the car's pace before the failure, still the fastest


def test_laps_within_two_seconds_of_the_car_ahead_are_not_clean_air(env):
    race = Race()
    race.times["leclerc"][0] = race.times["perez"][0] + 1.4  # 1.4 s behind perez after lap 1, then 0.3 s a lap quicker
    with ran(env, race) as (_, data):
        laps = data["pace"]["drivers"]["leclerc"]["race"]["clean_laps"]
    # behind perez by 1.1, 0.8, 0.5, 0.2 s on laps 2-5 (dirty air), then ahead of him from lap 6 and clear
    assert laps == 7


def test_tyre_degradation_teammate_deltas_and_speed_trap(env):
    race = Race()
    race.times["albon"] = [race.times["albon"][0]] + [91.5 + 0.1 * i for i in range(1, 12)]
    race.speed["albon"] = 330.0
    with ran(env, race) as (_, data):
        d = data["pace"]["drivers"]
    # degradation is relative to the same track evolution for everyone: albon loses 0.1 s a lap more
    assert round(d["albon"]["race"]["degradation_s_per_lap"]["MEDIUM"] - d["verstappen"]["race"]["degradation_s_per_lap"]["MEDIUM"], 3) == 0.1
    assert d["perez"]["teammate_delta"] == {"qualifying_s": 0.1, "qualifying_session": "q3", "race_s": 0.6}
    assert d["albon"]["speed_trap"]["speed_rank"] == 1 and d["albon"]["speed_trap"]["speed_st_kph"] == 330.0


def test_practice_long_runs(env):
    race = Race()
    race.practice["FP2"] = {d: [BASE_LAP[d] - 1] * 6 for d in TEAMS} | {"leclerc": [88.0] * 6, "perez": [91.0] * 6, "sargeant": [85.0] * 3}
    with ran(env, race) as (_, data):
        d = data["pace"]["drivers"]
    assert d["leclerc"]["practice"] == {"FP2": {"median_s": 88.0, "laps": 6, "compound": "HARD", "rank": 1}}
    assert d["sargeant"]["practice"] is None  # 3 laps is not a long run


def test_car_pace_takes_the_faster_driver_and_flags_setup_bias(env):
    race = Race()
    race.quali["albon"] = {"q1": 90.5, "q2": 89.8, "q3": 89.5}  # williams on pole, slowest in the race
    with ran(env, race) as (_, data):
        cars = data["pace"]["cars"]
    assert (cars["williams"]["qualifying_rank"], cars["williams"]["race_pace_rank"], cars["williams"]["setup_bias"]) == (1, 3, "qualifying")
    assert (cars["red_bull"]["qualifying_rank"], cars["red_bull"]["race_pace_rank"], cars["red_bull"]["setup_bias"]) == (2, 1, "balanced")
    # red bull's race pace is verstappen's, the faster of its two drivers
    assert cars["red_bull"]["race_delta_to_field_s"] == data["pace"]["drivers"]["verstappen"]["race"]["delta_to_field_s"]


def test_expected_ranges_lean_on_race_pace_for_the_race_and_one_lap_pace_for_qualifying(env):
    race = Race()
    race.quali["albon"] = {"q1": 90.5, "q2": 89.8, "q3": 89.5}
    with ran(env, race) as (_, data):
        e = data["expected"]
    assert e["albon"]["race"] == [5, 6] and e["albon"]["qualifying"] == [1, 2] and e["albon"]["race_basis"] == "pace only"
    assert "no season form yet" in data["pace"]["cars"]["williams"]["flags"][0]


def test_season_form_widens_expected(env):
    first = Race(rnd=1)
    first.grid = {d: 7 - g for d, g in first.grid.items()}  # williams won round 1 from the front
    first.times = {d: [BASE_LAP[d] + 10 * first.grid[d]] + [BASE_LAP[d]] * 11 for d in TEAMS}
    with ran(env, Race(), lambda t, f: first.record(t, f)) as (_, data):
        car = data["pace"]["cars"]["williams"]
    assert (car["race_pace_rank"], car["season_form_rank"], car["season_form_avg_best_finish"]) == (3, 1, 1)
    assert data["expected"]["albon"]["race"] == [1, 6] and data["expected"]["albon"]["race_basis"] == "pace and season form"


def test_one_driver_out_on_lap_1_car_pace_uses_the_other_driver_and_is_flagged(env):
    race = Race()
    race.times["perez"] = []
    with ran(env, race) as (_, data):
        car = data["pace"]["cars"]["red_bull"]
    assert car["race_pace_rank"] == 1 and "one driver only (perez has none)" in car["flags"][0]
    assert data["expected"]["perez"]["race"] == [1, 2]


def test_wet_mixed_race_keeps_intermediates_apart_and_too_few_laps_is_unknown(env):
    race = Race()
    for d in TEAMS:
        race.compounds[d] = [("INTERMEDIATE", 6), ("MEDIUM", 12)]
        race.pits[d] = [6]
    with ran(env, race) as (_, data):
        v = data["pace"]["drivers"]["verstappen"]["race"]
    assert data["context"]["weather"]["conditions"] == "mixed"
    assert v["by_compound"] == {"MEDIUM": {"median_s": 87.0, "laps": 5}}  # 4 clean laps on inters: too few, so unknown


def test_a_short_wet_race_with_too_few_clean_laps_has_unknown_race_pace(env):
    race = Race(laps=5)
    race.compounds = {d: [("WET", 5)] for d in TEAMS}
    with ran(env, race) as (_, data):
        assert data["pace"]["drivers"]["verstappen"]["race"]["delta_to_field_s"] is None
        assert "race_pace" in data["unknown"] and data["expected"]["verstappen"]["race"] is None  # no season form either (round 2)


def test_before_2018_stint_signals_stay_unknown(env):
    race = Race(season=2016)
    race.timing = False
    with ran(env, race) as (_, data):
        r = data["pace"]["drivers"]["verstappen"]["race"]
        assert r["by_compound"] is None and r["degradation_s_per_lap"] is None and "tyres" in data["unknown"]
        assert data["context"]["weather"] is None and data["context"]["neutralisations"] is None
        assert r["delta_to_field_s"] is not None and data["pace"]["race_field"]["neutralised_laps_known"] is False


def test_red_flag_splits_the_race_into_segments(env):
    race = Race()
    race.status[6] = "5"
    with ran(env, race) as (_, data):
        assert data["pace"]["race_field"]["segments"] == [[1, 6], [7, 12]]
        assert data["context"]["red_flag_segments"] == [[1, 6], [7, 12]]
        # verstappen leads: laps 2-5 and 8-12 (lap 6 red, lap 7 the restart)
        assert data["pace"]["drivers"]["verstappen"]["race"]["clean_laps"] == 9


def test_every_position_change_is_listed_with_its_context(env):
    race = Race()
    race.times["leclerc"] = [race.times["perez"][0] + 0.8, 90.6, 90.6, 89.0] + [90.3] * 8  # passes perez on lap 4 from 0.8 s behind
    race.pits["albon"] = [7]
    race.times["albon"][6] += 30  # sargeant gets by in the pit cycle
    with ran(env, race) as (_, data):
        changes = data["position_changes"]
    [p] = [c for c in changes if c["driver"] == "leclerc"]
    assert p == {"lap": 4, "driver": "leclerc", "passed": "perez", "from": 3, "to": 2, "lap1": False, "restart": False, "pit_cycle": False,
                 "neutralised": False, "compounds": ["MEDIUM", "MEDIUM"], "compound_differs": False, "tyre_age_diff": 0, "pace_diff_s": 0.0,
                 "gap_before_s": 0.8, "drs_eligible": True}
    [s] = [c for c in changes if c["driver"] == "sargeant"]
    assert (s["lap"], s["passed"], s["pit_cycle"]) == (7, "albon", True)


def test_retirements_unlapping_and_pit_lane_starts(env):
    race = Race()
    race.grid.update(sainz=0, albon=4, sargeant=5)
    race.times["sainz"] = [125.0] + [90.4] * 11  # from the pit lane past albon (131.5 s) and sargeant (141.9 s) on lap 1
    race.times["perez"] = race.times["perez"][:4]  # retires after lap 4: leclerc moves up, but that's no pass
    race.times["sargeant"] = [race.times["sargeant"][0]] + [140.0] * 11  # gets lapped

    def unlap(transport, fastf1):
        # live timing briefly shows the lapped sargeant ahead of albon on lap 9 as he unlaps himself
        url = f"{BASE}/2018/2/laps.json?limit=100&offset=0"
        for lap in transport.routes[url]["MRData"]["RaceTable"]["Races"][0]["Laps"]:
            if lap["number"] == "9":
                for t in lap["Timings"]:
                    t["position"] = {"albon": "4", "sargeant": "3"}.get(t["driverId"], t["position"])

    with ran(env, race, unlap) as (_, data):
        changes = data["position_changes"]
        assert data["expected"]["sainz"]["pit_lane_start"] and data["expected"]["sainz"]["race"] == data["expected"]["leclerc"]["race"]
    assert {(c["driver"], c["passed"], c["lap1"]) for c in changes if c["driver"] == "sainz"} == {("sainz", "albon", True), ("sainz", "sargeant", True)}
    assert not [c for c in changes if "perez" in (c["driver"], c["passed"]) and c["lap"] == 5]
    assert not [c for c in changes if c["driver"] == "sargeant"]


def test_pit_stops_against_the_era_median_with_time_lost(env):
    race = Race()
    race.pits = {"perez": [6], "verstappen": [6]}
    race.pit_durations = {("perez", 6): 25.0, ("verstappen", 6): 22.5}
    with ran(env, race) as (_, data):
        pits = data["pit_stops"]
    assert pits["era_median_s"] == 22.5  # round 1's stops
    assert {(s["driver"], s["lost_s"]) for s in pits["stops"]} == {("perez", 2.5), ("verstappen", 0.0)}
    assert pits["team_scores"]["red_bull"]["score"] == 4.0  # 6.5 + (22.5 - 23.75) x 2


def test_round_1_uses_the_race_field_median(env):
    race = Race(rnd=1)
    race.pits = {"perez": [6], "verstappen": [6], "leclerc": [6]}
    race.pit_durations = {("perez", 6): 25.0, ("verstappen", 6): 22.5, ("leclerc", 6): 23.0}
    with ran(env, race) as (_, data):
        pits = data["pit_stops"]
    assert (pits["era_median_s"], pits["median_basis"]) == (23.0, "race field")  # §6: no earlier rounds
    assert "pit_era_median" not in data["unknown"]
    assert pits["team_scores"]["red_bull"]["score"] == 5.0  # 6.5 + (23 - 23.75) x 2
    assert pits["team_scores"]["red_bull"]["breakdown"]["median_basis"] == "race field"


def test_track_difficulty_is_provisional_with_fewer_than_5_past_races(env):
    with ran(env, Race()) as (_, data):
        assert data["track_difficulty"] == {"changes_per_race": 0, "races": 1, "era_start": 2017, "provisional": True, "fallback": None}


def test_a_new_circuit_is_provisional_and_states_the_era_fallback(env):
    def new_circuit(transport, fastf1):
        transport.add(f"{BASE}/2017/circuits/albert_park/results.json?limit=100&offset=0", page({"RaceTable": {"Races": []}}, 0))

    with ran(env, Race(), new_circuit) as (_, data):
        t = data["track_difficulty"]
    assert (t["races"], t["changes_per_race"], t["provisional"]) == (0, None, True) and "since 2017" in t["fallback"]


def test_track_difficulty_from_5_past_races_is_not_provisional(env):
    def history(transport, fastf1):
        for s in (2017, 2018, 2019):
            record_round(transport, s, 1)
        for s, rounds in ((2017, [1]), (2018, [1]), (2019, [1]), (2020, [1, 2])):
            rows = [{"season": str(s), "round": str(r), "Results": transport.routes[results_url(s, r)]["MRData"]["RaceTable"]["Races"][0]["Results"]} for r in rounds]
            transport.add(f"{BASE}/{s}/circuits/albert_park/results.json?limit=100&offset=0", page({"RaceTable": {"Races": rows}}, len(rows)))

    with ran(env, Race(season=2021), history) as (_, data):
        t = data["track_difficulty"]
    assert (t["races"], t["provisional"], t["changes_per_race"]) == (5, False, 0)


def test_pre_race_expectation_weights_grid_practice_and_last_5_and_reweights_missing_parts(env):
    race = Race()
    race.practice["FP2"] = {d: [BASE_LAP[d] - 1] * 6 for d in TEAMS if d != "sargeant"} | {"leclerc": [88.0] * 6, "perez": [91.0] * 6}
    first = Race(rnd=1)  # finishes in grid order
    with ran(env, race, lambda t, f: first.record(t, f)) as (_, data):
        pre = data["pre_race_expectation"]
    # leclerc: grid 3 x 0.5 + FP2 rank 1 x 0.25 + last-5 average 3 x 0.25 = 2.5; perez: 2 x 0.5 + 5 x 0.25 + 2 x 0.25 = 2.75
    assert pre["drivers"]["leclerc"]["score"] == 2.5 and pre["drivers"]["perez"]["score"] == 2.75
    assert pre["top3"] == ["verstappen", "leclerc", "perez"]
    assert pre["drivers"]["sargeant"]["weights"] == {"grid": 0.6667, "last5_avg_finish": 0.3333}
