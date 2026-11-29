"""Pipeline API seam: queueing rounds and running them through the workflow (fetch step so far)."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from f1pipeline.app import create_app
from tests.test_calendar_api import BASE, calendar, env, race, season_url  # noqa: F401 (env is a fixture)

DRIVERS = ["alonso", "vettel"]


def page(table: dict, total: int, offset: int = 0):
    return {"MRData": {"limit": "100", "offset": str(offset), "total": str(total), **table}}


def races(season, rnd, key, rows):
    return {"RaceTable": {"season": str(season), "round": str(rnd), "Races": [{"season": str(season), "round": str(rnd), key: rows}]}}


def record_round(transport, season, rnd, laps=2):
    """Record every Jolpica response the fetch step needs for one round."""
    r = f"{BASE}/{season}/{rnd}"
    results = [
        {"number": str(i + 1), "position": str(i + 1), "positionText": str(i + 1), "points": str(25 - 7 * i),
         "Driver": {"driverId": d, "code": d[:3].upper(), "givenName": d.title(), "familyName": d.title()},
         "Constructor": {"constructorId": f"team_{d}", "name": f"Team {d}"},
         "grid": str(2 - i), "laps": str(laps), "status": "Finished", "Time": {"millis": str(5_000_000 + i)},
         "FastestLap": {"rank": str(i + 1), "lap": "2", "Time": {"time": "1:30.000"}}}
        for i, d in enumerate(DRIVERS)
    ]
    quali = [{"position": str(i + 1), "Driver": {"driverId": d}, "Q1": "1:31.0", "Q2": "1:30.5", "Q3": "1:30.0"} for i, d in enumerate(reversed(DRIVERS))]
    transport.add(f"{r}/results.json?limit=100&offset=0", page(races(season, rnd, "Results", results), len(results)))
    transport.add(f"{r}/qualifying.json?limit=100&offset=0", page(races(season, rnd, "QualifyingResults", quali), len(quali)))
    transport.add(f"{r}/status.json?limit=100&offset=0", page({"StatusTable": {"Status": [{"statusId": "1", "count": "2", "status": "Finished"}]}}, 1))
    timings = [{"number": str(n), "Timings": [{"driverId": d, "position": str(p + 1), "time": "1:31.000"} for p, d in enumerate(DRIVERS)]} for n in range(1, laps + 1)]
    transport.add(f"{r}/laps.json?limit=100&offset=0", page(races(season, rnd, "Laps", timings), laps * len(DRIVERS)))
    stops = [{"driverId": d, "lap": "1", "stop": "1", "time": "14:05:00", "duration": "22.500"} for d in DRIVERS]
    transport.add(f"{r}/pitstops.json?limit=100&offset=0", page(races(season, rnd, "PitStops", stops), len(stops)))
    if rnd > 1:
        prev = f"{BASE}/{season}/{rnd - 1}"
        ds = [{"position": str(i + 1), "points": str(25 - 7 * i), "wins": str(1 - i), "Driver": {"driverId": d}} for i, d in enumerate(DRIVERS)]
        cs = [{"position": str(i + 1), "points": str(25 - 7 * i), "wins": str(1 - i), "Constructor": {"constructorId": f"team_{d}"}} for i, d in enumerate(DRIVERS)]
        transport.add(f"{prev}/driverstandings.json?limit=100&offset=0", page({"StandingsTable": {"StandingsLists": [{"DriverStandings": ds}]}}, len(ds)))
        transport.add(f"{prev}/constructorstandings.json?limit=100&offset=0", page({"StandingsTable": {"StandingsLists": [{"ConstructorStandings": cs}]}}, len(cs)))


def record_season(transport, season=2011, rounds=(1, 2, 3)):
    names = {1: "Australian Grand Prix", 2: "Malaysian Grand Prix", 3: "Chinese Grand Prix", 4: "Turkish Grand Prix"}
    transport.add(season_url(season), calendar(season, *(race(season, n, names[n], f"{season}-0{n + 2}-10") for n in rounds)))
    for n in rounds:
        record_round(transport, season, n)


def ok(res):
    assert res.status_code == 200, res.text
    return res.json()


def wait_until(client, done, timeout=10.0):
    """Poll the queue until done(queue) is true."""
    end = time.monotonic() + timeout
    while True:
        q = ok(client.get("/queue"))
        if done(q):
            return q
        if time.monotonic() > end:
            pytest.fail(f"timed out; queue: {json.dumps(q)}")
        time.sleep(0.02)


def idle(q):
    return not q["queue"]


def run_rounds(client, *rounds, season=2011):
    return ok(client.post("/runs", json={"rounds": [{"season": season, "round": r} for r in rounds]}))


@pytest.fixture
def client(env):
    config, transport, _ = env
    record_season(transport)
    with TestClient(create_app(config)) as c:
        ok(c.get("/calendar/2011"))
        yield c


def test_two_queued_rounds_both_reach_the_end_of_the_pipeline_in_order(env, client):
    _, transport, _ = env
    transport.requests.clear()
    run_rounds(client, 1, 2)
    wait_until(client, idle)
    runs = [ok(client.get(f"/runs/{rid}")) for rid in (1, 2)]
    assert [(r["round"], r["status"]) for r in runs] == [(1, "needs_review"), (2, "needs_review")]
    first_round_2 = next(i for i, u in enumerate(transport.requests) if "/2011/2/" in u)
    assert all("/2011/1/" in u for u in transport.requests[:first_round_2])


def test_fetch_writes_the_round_bundle_later_steps_read(client):
    run_rounds(client, 2)
    wait_until(client, idle)
    b = ok(client.get("/runs/1/bundle"))
    assert (b["season"], b["round"]) == (2011, 2)
    assert [(r["driver_id"], r["position"], r["grid"], r["status"]) for r in b["results"]] == [("alonso", 1, 2, "Finished"), ("vettel", 2, 1, "Finished")]
    assert b["grid"] == [{"driver_id": "vettel", "grid": 1}, {"driver_id": "alonso", "grid": 2}]
    assert [(q["driver_id"], q["position"], q["q3"]) for q in b["qualifying"]] == [("vettel", 1, "1:30.0"), ("alonso", 2, "1:30.0")]
    assert b["status"] == [{"status_id": 1, "status": "Finished", "count": 2}]
    assert b["laps"][0] == {"lap": 1, "timings": [{"driver_id": "alonso", "position": 1, "time": "1:31.000"}, {"driver_id": "vettel", "position": 2, "time": "1:31.000"}]}
    assert [(s["driver_id"], s["lap"], s["duration"]) for s in b["pit_stops"]] == [("alonso", 1, "22.500"), ("vettel", 1, "22.500")]
    assert b["standings_before"]["drivers"][0] == {"id": "alonso", "position": 1, "points": 25.0, "wins": 1}
    assert b["standings_before"]["constructors"][1]["id"] == "team_vettel"


def test_round_one_has_no_standings_before_the_race(client):
    run_rounds(client, 1)
    wait_until(client, idle)
    assert ok(client.get("/runs/1/bundle"))["standings_before"] == {"drivers": [], "constructors": []}


def test_lap_pages_split_mid_lap_are_merged_by_lap_number(env, client):
    _, transport, _ = env
    url = f"{BASE}/2011/3/laps.json?limit=100&offset="
    timing = lambda d, p: {"driverId": d, "position": str(p), "time": "1:31.000"}
    transport.add(url + "0", page(races(2011, 3, "Laps", [{"number": "1", "Timings": [timing("alonso", 1)] * 99 + [timing("vettel", 2)]}]), 101))
    transport.add(url + "100", page(races(2011, 3, "Laps", [{"number": "1", "Timings": [timing("webber", 3)]}]), 101, offset=100))
    run_rounds(client, 3)
    wait_until(client, idle)
    laps = ok(client.get("/runs/1/bundle"))["laps"]
    assert len(laps) == 1 and len(laps[0]["timings"]) == 101 and laps[0]["timings"][-1]["driver_id"] == "webber"


def test_each_run_records_version_parent_reason_fingerprints_provider_model_and_created_time(client):
    run_rounds(client, 1)
    wait_until(client, idle)
    run = ok(client.get("/runs/1"))
    fw = ok(client.get("/settings/framework"))
    assert (run["version"], run["parent_run_id"], run["reason"]) == (1, None, "new")
    assert (run["doc_sha256"], run["numbers_sha256"]) == (fw["doc_sha256"], fw["numbers_sha256"])
    assert run["provider"] == "claude" and "model" in run
    assert run["created_at"].startswith("2026-11-29T12:00")


def test_running_a_round_again_creates_the_next_version_and_keeps_the_first(client):
    run_rounds(client, 1)
    wait_until(client, idle)
    first = ok(client.get("/runs/1"))
    run_rounds(client, 1)
    wait_until(client, idle)
    second = ok(client.get("/runs/2"))
    assert (second["version"], second["parent_run_id"], second["status"]) == (2, 1, "needs_review")
    assert ok(client.get("/runs/1")) == first
    assert ok(client.get("/runs/1/bundle")) == ok(client.get("/runs/2/bundle"))


def test_ticked_rounds_queue_in_calendar_order_and_are_not_queued_twice(client):
    ok(client.post("/queue/pause"))
    assert run_rounds(client, 3, 1)["created"] == [1, 2]
    assert run_rounds(client, 1, 2)["created"] == [3]
    q = ok(client.get("/queue"))
    assert q["paused"] and [(r["round"], r["status"]) for r in q["queue"]] == [(1, "queued"), (3, "queued"), (2, "queued")]
    ok(client.post("/queue/resume"))
    wait_until(client, idle)
    assert [ok(client.get(f"/runs/{i}"))["status"] for i in (1, 2, 3)] == ["needs_review"] * 3


def test_a_round_that_has_not_finished_cannot_be_queued(env, client):
    _, transport, clock = env
    transport.add(season_url(2026), calendar(2026, race(2026, 23, "Abu Dhabi Grand Prix", "2026-12-06")))
    ok(client.get("/calendar/2026"))
    assert client.post("/runs", json={"rounds": [{"season": 2026, "round": 23}]}).status_code == 422
    assert client.post("/runs", json={"rounds": [{"season": 2011, "round": 9}]}).status_code == 422


def test_cancelling_a_queued_round_removes_it_from_the_queue(client):
    ok(client.post("/queue/pause"))
    run_rounds(client, 1, 2)
    assert ok(client.post("/runs/1/cancel"))["status"] == "cancelled"
    q = ok(client.post("/queue/resume"))
    assert [r["id"] for r in q["stopped"]] == [1]
    wait_until(client, idle)
    assert ok(client.get("/runs/1"))["steps"] == []
    assert ok(client.get("/runs/2"))["status"] == "needs_review"


def hook(transport, fragment, action):
    """Run action() the first time a URL containing fragment is requested."""
    handle, fired = transport._handle, []

    def handler(request):
        if fragment in str(request.url) and not fired:
            fired.append(1)
            action()
        return handle(request)

    transport.handler = handler


def statuses(run):
    return {s["subject"]: (s["status"], s["attempts"]) for s in run["steps"]}


def test_cancelling_a_running_round_stops_after_the_current_call_and_leaves_it_resumable(env, client):
    _, transport, _ = env
    hook(transport, "/laps.json", lambda: client.post("/runs/1/cancel"))
    run_rounds(client, 1)
    q = wait_until(client, idle)
    run = q["stopped"][0]
    assert run["status"] == "cancelled"
    assert statuses(run) == {"results": ("succeeded", 1), "qualifying": ("succeeded", 1), "status": ("succeeded", 1), "laps": ("succeeded", 1)}
    ok(client.post("/runs/1/resume"))
    wait_until(client, idle)
    run = ok(client.get("/runs/1"))
    assert run["status"] == "needs_review"
    assert statuses(run)["laps"] == ("succeeded", 1) and statuses(run)["bundle"] == ("succeeded", 1)


def test_pausing_the_queue_stops_the_running_round_after_the_current_call_and_keeps_its_place(env, client):
    _, transport, _ = env
    hook(transport, "/2011/1/laps.json", lambda: client.post("/queue/pause"))
    run_rounds(client, 1, 2)
    q = wait_until(client, lambda q: q["queue"][0]["status"] == "queued" and "laps" in statuses(q["queue"][0]))
    assert [(r["id"], r["status"]) for r in q["queue"]] == [(1, "queued"), (2, "queued")]
    ok(client.post("/queue/resume"))
    wait_until(client, idle)
    assert [ok(client.get(f"/runs/{i}"))["status"] for i in (1, 2)] == ["needs_review"] * 2


def test_offline_pauses_the_run_and_resume_continues_from_the_failed_item(env, client):
    _, transport, _ = env
    transport.fail(f"{BASE}/2011/1/pitstops.json?limit=100&offset=0", "network")
    run_rounds(client, 1)
    run = wait_until(client, idle)["stopped"][0]
    assert run["status"] == "paused_offline" and statuses(run)["pit_stops"] == ("failed", 1)
    ok(client.post("/runs/1/resume"))
    wait_until(client, idle)
    run = ok(client.get("/runs/1"))
    assert run["status"] == "needs_review"
    assert statuses(run)["results"] == ("succeeded", 1) and statuses(run)["pit_stops"] == ("succeeded", 2)


def test_a_failed_step_is_shown_and_retry_reruns_only_that_step(env, client):
    _, transport, _ = env
    url = f"{BASE}/2011/1/status.json?limit=100&offset=0"
    good = transport.routes[url]
    transport.add(url, {"MRData": {"total": "1"}})  # malformed: no StatusTable
    run_rounds(client, 1)
    run = wait_until(client, idle)["stopped"][0]
    assert run["status"] == "failed" and "StatusTable" in run["error"]
    transport.add(url, good)
    # the malformed body is cached on disk; clearing it stands in for "Refresh data"
    for f in (env[0].data_dir / "cache").glob("*.json"):
        if url in f.read_text(encoding="utf-8"):
            f.unlink()
    ok(client.post("/runs/1/resume"))
    wait_until(client, idle)
    run = ok(client.get("/runs/1"))
    assert run["status"] == "needs_review"
    assert statuses(run)["qualifying"] == ("succeeded", 1) and statuses(run)["status"] == ("succeeded", 2)


def test_resuming_a_run_that_is_not_stopped_is_refused(client):
    run_rounds(client, 1)
    wait_until(client, idle)
    assert client.post("/runs/1/resume").status_code == 409
    assert client.get("/runs/99").status_code == 404


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")  # the simulated crash
def test_after_a_restart_mid_run_it_resumes_from_its_last_saved_step_with_queue_order_intact(env):
    config, transport, _ = env
    record_season(transport)

    def crash():
        raise SystemExit("pipeline closed")  # kills the worker like a closed process: the run stays 'running'

    hook(transport, "/2011/1/laps.json", crash)
    with TestClient(create_app(config)) as c:
        ok(c.get("/calendar/2011"))
        run_rounds(c, 1, 2)
        wait_until(c, lambda q: "laps" in statuses(q["queue"][0]))
    transport.requests.clear()
    with TestClient(create_app(config)) as c:  # restart
        wait_until(c, idle)
        one, two = ok(c.get("/runs/1")), ok(c.get("/runs/2"))
    assert (one["status"], two["status"]) == ("needs_review", "needs_review")
    assert statuses(one)["results"] == ("succeeded", 1) and statuses(one)["laps"] == ("succeeded", 2)
    first_round_2 = next(i for i, u in enumerate(transport.requests) if "/2011/2/" in u)
    assert transport.requests[0].endswith("/2011/1/laps.json?limit=100&offset=0")  # picks up at the interrupted item
    assert all("/2011/1/" in u for u in transport.requests[:first_round_2])


def test_calendar_chips_show_each_rounds_latest_run_and_survive_a_calendar_reload(env, client):
    config, transport, clock = env
    run_rounds(client, 2)
    wait_until(client, idle)
    rounds = ok(client.get("/calendar/2011"))["rounds"]
    assert [r["run"] for r in rounds] == [None, {"id": 1, "version": 1, "status": "needs_review"}, None]
    # a re-fetched calendar that drops round 2 keeps it (a run references it) and still shows the chip
    for f in (config.data_dir / "cache").glob("*.json"):
        if season_url(2011) in f.read_text(encoding="utf-8"):
            f.unlink()
    transport.add(season_url(2011), calendar(2011, race(2011, 1, "Australian Grand Prix", "2011-03-10")))
    assert ok(client.get("/calendar/2011"))["rounds"][0]["run"] is None
    assert ok(client.get("/runs/1"))["round"] == 2


def read_event(c):
    with c.stream("GET", "/events") as res:
        assert res.headers["content-type"].startswith("text/event-stream")
        for line in res.iter_lines():
            if line.startswith("data: "):
                return json.loads(line[len("data: "):])


def test_events_stream_the_monitor_state_and_a_reconnect_shows_the_current_state(client):
    ok(client.post("/queue/pause"))
    run_rounds(client, 1)
    first = read_event(client)
    assert first["paused"] and [r["status"] for r in first["queue"]] == ["queued"]
    ok(client.post("/queue/resume"))
    wait_until(client, idle)
    again = read_event(client)  # a new connection gets the state as it is now
    assert again == ok(client.get("/queue")) and again["queue"] == [] and not again["paused"]
