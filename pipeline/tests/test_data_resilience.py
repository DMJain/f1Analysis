"""Pipeline API seam: retries, fallback chains, offline pauses, unknown data, history and data confidence."""

from contextlib import contextmanager

import httpx
from fastapi.testclient import TestClient

from f1pipeline.app import create_app
from f1pipeline.fetch import FetchClient
from tests.test_calendar_api import BASE, calendar, env, get, race, season_url  # noqa: F401 (env is a fixture)
from tests.test_runs_api import client, hook, idle, ok, page, races, record_season, run_rounds, statuses, wait_until  # noqa: F401 (client is a fixture)

OPENF1 = "https://api.openf1.org/v1"


def test_network_errors_5xx_and_429_are_retried_with_growing_waits_honouring_retry_after(env):
    config, transport, clock = env
    transport.add(season_url(2011), calendar(2011, race(2011, 1, "Australian Grand Prix", "2011-03-27")))
    transport.fail(season_url(2011), "network", 503, (429, {"Retry-After": "11"}), 500, "network")
    assert get(config, "/calendar/2011")["rounds"][0]["round"] == 1
    assert len(transport.requests) == 6
    assert clock.slept == [2, 4, 11, 16, 32]


def test_offline_pauses_the_run_and_resume_continues_from_the_exact_item_fetching_nothing_cached(env, client):
    _, transport, _ = env
    pit = f"{BASE}/2011/1/pitstops.json?limit=100&offset=0"
    hook(transport, "/2011/1/pitstops.json", lambda: setattr(transport, "offline", True))
    transport.requests.clear()
    run_rounds(client, 1)
    run = wait_until(client, idle)["stopped"][0]
    assert run["status"] == "paused_offline" and statuses(run)["pit_stops"] == ("failed", 1)
    assert transport.requests.count(pit) == 6  # first try + 5 retries
    before = set(transport.requests) - {pit}
    transport.offline = False
    transport.requests.clear()
    ok(client.post("/runs/1/resume"))
    wait_until(client, idle)
    assert ok(client.get("/runs/1"))["status"] == "needs_review"
    assert transport.requests[0] == pit
    assert not set(transport.requests) & before


def test_no_such_data_is_marked_unknown_for_research_and_the_run_continues(env, client):
    _, transport, _ = env
    transport.add(f"{BASE}/2011/3/pitstops.json?limit=100&offset=0", page(races(2011, 3, "PitStops", []), 0))
    run_rounds(client, 3)
    wait_until(client, idle)
    run, b = ok(client.get("/runs/1")), ok(client.get("/runs/1/bundle"))
    assert run["status"] == "needs_review"
    assert b["pit_stops"] is None and "pit_stops" in b["unknown"] and not {"results", "qualifying", "status", "laps"} & set(b["unknown"])
    assert b["fetch_log"]["pit_stops"]["source"] == "research"
    assert b["fetch_log"]["results"]["source"] == "jolpica"
    assert b["data_confidence"] == run["data_confidence"] == "partial"


def test_2010_pit_stops_go_straight_to_research_and_the_round_is_thin(env, client):
    _, transport, _ = env
    transport.add(season_url(2009), calendar(2009))  # last-5 history reaches back here
    transport.requests.clear()
    ok(client.get("/calendar/2010"))
    run_rounds(client, 2, season=2010)
    wait_until(client, idle)
    run, b = ok(client.get("/runs/1")), ok(client.get("/runs/1/bundle"))
    assert run["status"] == "needs_review"
    assert not any("pitstops" in u for u in transport.requests if "/2010/2/" in u)
    assert b["pit_stops"] is None and "pit_stops" in b["unknown"]
    assert run["data_confidence"] == "thin"


def test_when_jolpica_keeps_failing_the_next_source_is_used_and_logged(env, client):
    config, transport, _ = env
    url = f"{BASE}/2011/2/results.json?limit=100&offset=0"
    transport.fail(url, *[503] * 6)
    rows = transport.routes[url]["MRData"]["RaceTable"]["Races"][0]["Results"]
    config.fastf1.tables[("results", 2011, 2)] = [{"season": "2011", "round": "2", "Results": rows}]
    run_rounds(client, 2)
    wait_until(client, idle)
    b = ok(client.get("/runs/1/bundle"))
    assert [r["driver_id"] for r in b["results"]] == ["alonso", "vettel"]
    log = b["fetch_log"]["results"]
    assert log["source"] == "fastf1"
    assert [t["source"] for t in log["tried"]] == ["jolpica", "fastf1"] and "503" in log["tried"][0]["outcome"]


def record_circuit(transport, season, rnd):
    """The past-season race at the circuit (history for track difficulty), served from the recorded results."""
    results = transport.routes[f"{BASE}/{season}/{rnd}/results.json?limit=100&offset=0"]["MRData"]["RaceTable"]["Races"][0]["Results"]
    transport.add(f"{BASE}/{season}/circuits/albert_park/results.json?limit=100&offset=0", page(races(season, rnd, "Results", results), len(results)))


@contextmanager
def started(env, season):
    config, transport, _ = env
    record_season(transport, season)
    record_circuit(transport, season - 1, 1)
    with TestClient(create_app(config)) as c:
        ok(c.get(f"/calendar/{season}"))
        yield c


def lap(number, lap_no, **extra):
    row = {"driver_number": number, "lap": lap_no, "lap_time": 91.5, "sector1": 30.0, "sector2": 30.5, "sector3": 31.0,
           "speed_i1": 290.0, "speed_i2": 280.0, "speed_fl": 300.0, "speed_st": 310.0, "compound": "SOFT", "stint": 1, "tyre_life": lap_no,
           "pit_out_lap": False, "pit_in_time": None, "pit_out_time": None, "position": int(number), "track_status": "1"}
    return {**row, **extra}


def ff1_race():
    """Driver 1 pits at the end of lap 1 (in at 100.0 s, out at 122.5 s)."""
    return {"laps": [lap("1", 1, pit_in_time=100.0), lap("2", 1), lap("1", 2, pit_out_time=122.5, pit_out_lap=True, compound="MEDIUM", stint=2), lap("2", 2)],
            "track_status": [{"time": 0.0, "status": "1", "message": "AllClear"}],
            "weather": [{"time": 0.0, "air_temp": 25.0, "track_temp": 40.0, "humidity": 50.0, "pressure": 1010.0, "rainfall": False, "wind_speed": 1.0, "wind_direction": 90}],
            "race_control": [{"time": "2018-03-10 05:00:00", "lap": 1, "category": "Flag", "flag": "GREEN", "message": "GREEN LIGHT", "driver_number": None}]}


def test_2018_with_fastf1_loaded_is_full_confidence_and_carries_timing(env):
    env[0].fastf1.sessions[(2018, 1, "R")] = ff1_race()
    with started(env, 2018) as c:
        run_rounds(c, 1, season=2018)
        wait_until(c, idle)
        run, b = ok(c.get("/runs/1")), ok(c.get("/runs/1/bundle"))
    assert run["status"] == "needs_review" and run["data_confidence"] == "full"
    race = b["timing"]["R"]
    assert b["fetch_log"]["timing_R"]["source"] == "fastf1"
    assert [(l["compound"], l["stint"]) for l in race["laps"] if l["driver_number"] == "1"] == [("SOFT", 1), ("MEDIUM", 2)]
    assert race["laps"][0]["sector2"] == 30.5 and race["laps"][0]["speed_st"] == 310.0
    assert race["track_status"] and race["weather"][0]["track_temp"] == 40.0 and race["race_control"][0]["flag"] == "GREEN"
    assert b["timing"]["FP1"] is None and "timing_FP1" in b["unknown"]  # practice FastF1 doesn't have: left for research


def test_without_fastf1_session_data_the_run_continues_with_partial_confidence(env):
    with started(env, 2018) as c:
        run_rounds(c, 1, season=2018)
        wait_until(c, idle)
        run, b = ok(c.get("/runs/1")), ok(c.get("/runs/1/bundle"))
    assert run["status"] == "needs_review" and run["data_confidence"] == "partial"
    assert b["timing"]["R"] is None and b["results"]


def test_missing_jolpica_laps_and_pit_stops_fall_back_to_fastf1_timing(env):
    config, transport, _ = env
    config.fastf1.sessions[(2018, 2, "R")] = ff1_race()
    with started(env, 2018) as c:
        for table, key in (("laps", "Laps"), ("pitstops", "PitStops")):
            transport.add(f"{BASE}/2018/2/{table}.json?limit=100&offset=0", page(races(2018, 2, key, []), 0))
        run_rounds(c, 2, season=2018)
        wait_until(c, idle)
        b = ok(c.get("/runs/1/bundle"))
    assert b["fetch_log"]["laps"]["source"] == b["fetch_log"]["pit_stops"]["source"] == "fastf1"
    assert b["laps"][1] == {"lap": 2, "timings": [{"driver_id": "alonso", "position": 1, "time": "1:31.500"}, {"driver_id": "vettel", "position": 2, "time": "1:31.500"}]}
    assert b["pit_stops"] == [{"driver_id": "alonso", "lap": 1, "stop": 1, "time": None, "duration": "22.500"}]


def test_2023_takes_team_radio_and_intervals_from_openf1_and_falls_back_to_it_for_timing(env):
    config, transport, _ = env
    config.fastf1.sessions[(2023, 1, "R")] = ff1_race()
    transport.add(f"{OPENF1}/sessions?year=2023", [
        {"session_key": 7, "session_name": "Practice 1", "date_start": "2023-03-08T11:30:00+00:00"},
        {"session_key": 9, "session_name": "Race", "date_start": "2023-03-10T15:00:00+00:00"},
        {"session_key": 99, "session_name": "Race", "date_start": "2023-05-10T15:00:00+00:00"}])
    transport.add(f"{OPENF1}/laps?session_key=7", [{"driver_number": 1, "lap_number": 3, "lap_duration": 95.1, "duration_sector_1": 31.0,
                                                    "duration_sector_2": 32.0, "duration_sector_3": 32.1, "i1_speed": 280, "i2_speed": 270, "st_speed": 305, "is_pit_out_lap": False}])
    transport.add(f"{OPENF1}/stints?session_key=7", [{"driver_number": 1, "stint_number": 1, "lap_start": 1, "lap_end": 10, "compound": "HARD", "tyre_age_at_start": 2}])
    transport.add(f"{OPENF1}/weather?session_key=7", [{"date": "2023-03-08T11:31:00+00:00", "air_temperature": 22.0, "track_temperature": 35.0}])
    transport.add(f"{OPENF1}/race_control?session_key=7", [])
    transport.add(f"{OPENF1}/team_radio?session_key=9", [{"date": "2023-03-10T15:20:00+00:00", "driver_number": 1, "recording_url": "https://example.test/r.mp3"}])
    transport.add(f"{OPENF1}/intervals?session_key=9", [{"date": "2023-03-10T15:20:04+00:00", "driver_number": 1, "gap_to_leader": 0, "interval": None}])
    with started(env, 2023) as c:
        run_rounds(c, 1, season=2023)
        wait_until(c, idle)
        run, b = ok(c.get("/runs/1")), ok(c.get("/runs/1/bundle"))
    assert run["data_confidence"] == "full"
    assert b["fetch_log"]["timing_FP1"]["source"] == "openf1" and b["fetch_log"]["timing_R"]["source"] == "fastf1"
    fp1 = b["timing"]["FP1"]["laps"][0]
    assert (fp1["driver_number"], fp1["lap_time"], fp1["compound"], fp1["tyre_life"], fp1["speed_st"]) == ("1", 95.1, "HARD", 4, 305)
    assert b["timing"]["FP1"]["weather"][0]["track_temp"] == 35.0
    assert b["team_radio"][0]["recording_url"].endswith("r.mp3") and b["intervals"][0]["gap_to_leader"] == 0
    assert b["fetch_log"]["team_radio"]["source"] == "openf1"


def test_history_is_fetched_on_demand_and_cached(env):
    _, transport, _ = env
    with started(env, 2018) as c:
        run_rounds(c, 3, season=2018)
        wait_until(c, idle)
        h = ok(c.get("/runs/1/bundle"))["history"]
        # past races at this circuit in this era (2017 rules), the season's earlier rounds, the last 5 races
        assert [(r["season"], r["round"], len(r["results"]), len(r["laps"])) for r in h["circuit"]] == [(2017, 1, 2, 2)]
        assert [(p["round"], len(p["pit_stops"])) for p in h["season_pit_stops"]] == [(1, 2), (2, 2)]
        assert [(r["season"], r["round"]) for r in h["last_5"]] == [(2018, 2), (2018, 1), (2017, 3), (2017, 2), (2017, 1)]
        transport.requests.clear()
        run_rounds(c, 2, season=2018)
        wait_until(c, idle)
    assert not [u for u in transport.requests if "/2018/2/" not in u and "/2018/1/" not in u]  # all its history was cached


def test_refresh_data_clears_and_refetches_only_that_rounds_entries(env, client):
    config, transport, _ = env
    run_rounds(client, 1, 2)
    wait_until(client, idle)
    transport.requests.clear()
    res = ok(client.post("/rounds/2011/2/refresh"))
    assert res["data_confidence"] == "partial"
    assert sorted(transport.requests) == sorted(f"{BASE}/2011/{r}/{t}.json?limit=100&offset=0" for r, t in [
        (2, "results"), (2, "qualifying"), (2, "status"), (1, "driverstandings"), (1, "constructorstandings"), (2, "laps"), (2, "pitstops")])
    assert config.fastf1.cleared == [(2011, 2)]
    transport.requests.clear()
    ok(client.post("/runs", json={"rounds": [{"season": 2011, "round": 1}]}))
    wait_until(client, idle)
    assert transport.requests == []  # round 1's entries were left alone
    assert client.post("/rounds/2011/9/refresh").status_code == 404


def test_a_run_of_429s_slows_every_call_to_the_host_and_stays_within_limits(env, client):
    _, transport, clock = env
    for t in ("results", "qualifying", "status", "laps", "pitstops"):
        transport.fail(f"{BASE}/2011/1/{t}.json?limit=100&offset=0", (429, {"Retry-After": "5"}), (429, {"Retry-After": "5"}))
    seen, handle = [], transport.handler

    def handler(request):
        res = handle(request)
        seen.append((clock.t, res.status_code))
        return res

    transport.handler = handler
    run_rounds(client, 1)
    wait_until(client, idle)
    assert ok(client.get("/runs/1"))["status"] == "needs_review"
    times = [t for t, _ in seen]
    assert sum(s == 429 for _, s in seen) == 10
    assert all(b[0] - a[0] >= 5 for a, b in zip(seen, seen[1:]) if a[1] == 429)  # each 429 holds the host for its Retry-After
    assert all(times[i + 2] - times[i] >= 1 for i in range(len(times) - 2))  # never more than 2 a second


def test_a_partly_written_cache_file_is_never_read_as_valid(env, client):
    config, transport, _ = env
    run_rounds(client, 1)
    wait_until(client, idle)
    url = f"{BASE}/2011/1/results.json?limit=100&offset=0"
    path = FetchClient(config.data_dir / "cache", None, config.clock, config.sleep).path(url, "2011/1")
    path.write_text(path.read_text(encoding="utf-8")[:40], encoding="utf-8")  # crash mid-write
    transport.requests.clear()
    run_rounds(client, 1)
    wait_until(client, idle)
    assert transport.requests == [url]
    assert ok(client.get("/runs/2/bundle"))["results"] == ok(client.get("/runs/1/bundle"))["results"]


def test_a_re_run_of_a_recent_round_makes_zero_calls_even_for_data_that_does_not_exist_until_refresh(env):
    config, transport, clock = env  # now: 2026-11-29
    record_season(transport, 2026, rounds=(1,))
    transport.add(season_url(2026), calendar(2026, race(2026, 1, "Qatar Grand Prix", "2026-11-22")))
    transport.add(season_url(2025), calendar(2025))
    transport.add(f"{OPENF1}/sessions?year=2026", httpx.Response(404))  # OpenF1's "No results found"
    pits = f"{BASE}/2026/1/pitstops.json?limit=100&offset=0"
    transport.add(pits, httpx.Response(404))
    with TestClient(create_app(config)) as c:
        ok(c.get("/calendar/2026"))
        run_rounds(c, 1, season=2026)
        wait_until(c, idle)
        assert ok(c.get("/runs/1"))["status"] == "needs_review" and "pit_stops" in ok(c.get("/runs/1/bundle"))["unknown"]
        clock.t += 2 * 86400  # a young round is not re-read by age: only "Refresh data" re-fetches it
        transport.requests.clear()
        run_rounds(c, 1, season=2026)
        wait_until(c, idle)
        assert transport.requests == []
        ok(c.post("/rounds/2026/1/refresh"))
    assert pits in transport.requests and f"{OPENF1}/sessions?year=2026" in transport.requests
