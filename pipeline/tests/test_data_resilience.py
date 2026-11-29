"""Pipeline API seam: retries, fallback chains, offline pauses, unknown data, history and data confidence."""

from tests.test_calendar_api import BASE, calendar, env, get, race, season_url  # noqa: F401 (env is a fixture)
from tests.test_runs_api import client, hook, idle, ok, page, races, run_rounds, statuses, wait_until  # noqa: F401 (client is a fixture)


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
