"""Pipeline API seam: the first rated round (Driver judge, scoring, Writer, Drivers tab).

Each test records a race (test_compute.Race), records agent replies on the fake AI CLI, runs the round and reads
GET /runs/{id}/drivers.
"""

import json
import time

import pytest

from f1pipeline import roles
from f1pipeline.framework import load_framework
from tests.fakes import FakeAICli
from tests.fakes.ai_cli import JUDGE, WRITER, claude_result, default_agents, judgment, reasons
from tests.test_calendar_api import BASE, calendar, env, race, season_url  # noqa: F401 (env is a fixture)
from tests.test_compute import NUMBER, TEAMS, Race, ran
from tests.test_runs_api import idle, ok, page, races, run_rounds, wait_until


@pytest.fixture
def ai(env, tmp_path):
    """The env's fake AI CLI, emptied: record specific replies, then call finish(ai)."""
    return FakeAICli(tmp_path / "ai")


def finish(ai):
    default_agents(ai)
    ai.reply("", claude_result({"findings": []}))


def judge_for(ai, rated, reply, **kw):
    ai.reply(f'"rated": "{rated}"', claude_result(reply), **kw)


def judge_calls(ai):
    return [c for c in ai.calls if JUDGE in c["stdin"]]


def agent_input(call) -> dict:
    return json.loads(call["stdin"].split("\nInput:\n", 1)[1].split("\n\nYour previous reply was rejected", 1)[0])


def by_driver(client, run_id=1):
    return {d["driver"]: d for d in ok(client.get(f"/runs/{run_id}/drivers"))["drivers"]}


def test_each_driver_session_is_judged_and_scored_by_code_with_the_weekend_score_and_one_liners(env, ai):
    judge_for(ai, "verstappen:race", judgment(racecraft=0.5, tyre_energy=0.5))
    ai.reply('"rated": "verstappen"', claude_result(reasons(race="Kudos to Max, he controlled it from the front.", weekend="Max's weekend, start to finish.")))
    finish(ai)
    with ran(env, Race()) as (c, _):
        drivers = by_driver(c)
        run = ok(c.get("/runs/1"))
    assert run["status"] == "needs_review"
    v = drivers["verstappen"]
    s = v["sessions"]
    # race: an expected win (Expected P1-2, teammate P2) starts at 7.5, plus racecraft 0.5 and tyre & energy 0.5 -> 8.5;
    # qualifying: pole is the Win row -> 8
    assert (s["race"]["status"], s["race"]["score"]) == ("rated", 8.5)
    assert (s["qualifying"]["status"], s["qualifying"]["score"]) == ("rated", 8.0)
    assert "sprint" not in s
    assert s["weekend"]["score"] == 8.5  # 0.7 x 8.5 + 0.3 x 8 = 8.35 -> 8.5
    assert [(a["name"], a["value"]) for a in s["race"]["breakdown"]["additions"]] == [("racecraft", 0.5), ("tyre_energy", 0.5)]
    assert s["race"]["breakdown"]["start"]["row"] == "expected_win"
    notes = s["race"]["notes"]
    assert notes["categories"]["racecraft"]["note"] and notes["categories"]["damage_management"]["relevant"] is False
    assert notes["read"] == "a tidy, controlled session" and notes["cites"] == ["expected", "pace.drivers"]
    assert s["race"]["one_liner"] == "Kudos to Max, he controlled it from the front."
    assert v["one_liner"] == "Max's weekend, start to finish." and s["weekend"]["one_liner"] == v["one_liner"]
    assert v["team"] == "red_bull" and v["confidence"] == run["data_confidence"] == "partial"  # the fixture records no status table
    assert v["teammate_strength"] == {"estimate": "similar", "note": "close on one-lap and race pace", "provisional": True}
    assert set(drivers) == set(TEAMS)


def test_cancelling_a_run_kills_its_running_ai_call_at_once_and_resume_redoes_that_call(env, ai):
    ai.reply(JUDGE, claude_result(judgment()), delay=60, once=True)  # the first judge call hangs
    finish(ai)

    def cancel_mid_call(c):
        deadline = time.monotonic() + 60
        while not judge_calls(ai):  # wait until the hanging call is in flight
            assert time.monotonic() < deadline, "no judge call started"
            time.sleep(0.05)
        asked = time.monotonic()
        ok(c.post("/runs/1/cancel"))
        run = wait_until(c, idle)["stopped"][0]
        assert run["status"] == "cancelled"
        assert time.monotonic() - asked < 15  # not the 60 s the call would have taken
        ok(c.post("/runs/1/resume"))

    with ran(env, Race(), during=cancel_mid_call) as (c, _):
        drivers = by_driver(c)
    assert all(s["status"] == "rated" for d in drivers.values() for s in d["sessions"].values())


def test_one_judge_call_per_driver_per_session_in_parallel_with_rubric_from_the_doc_and_no_other_scores(env, ai):
    ai.reply(JUDGE, claude_result(judgment()), delay=0.3)
    finish(ai)
    with ran(env, Race()) as (c, _):
        ok(c.get("/runs/1/drivers"))
    calls = judge_calls(ai)
    assert sorted(agent_input(x)["rated"] for x in calls) == sorted(f"{d}:{s}" for d in TEAMS for s in ("qualifying", "race"))
    assert 1 < ai.max_overlap() <= roles.load()["council_member"]["concurrency"]  # parallel, within the limit (the exact limit: test_llm_runner)
    fw = load_framework(env[0].doc_path, env[0].numbers_path)
    first = calls[0]
    for ref in ("§1", "§4", "§11"):
        assert fw.section(ref).rstrip() in first["stdin"]
    argv = first["argv"]
    assert argv[argv.index("--tools") + 1] == "" and "--allowedTools" not in argv  # no tools for judges
    assert argv[argv.index("--effort") + 1] == "low"
    for x in calls:
        inp = agent_input(x)
        assert '"score"' not in json.dumps(inp)  # no driver's scores in any judge's input
        driver = inp["rated"].split(":")[0]
        assert {p["driver"] for p in inp.get("position_changes") or []} <= {driver}


def test_a_value_outside_its_range_in_the_numbers_file_is_rejected_and_retried(env, ai):
    judge_for(ai, "perez:race", judgment(racecraft=1.5), once=True)  # racecraft is 0 to 1
    judge_for(ai, "perez:race", judgment(racecraft=1.0))
    finish(ai)
    with ran(env, Race()) as (c, _):
        perez = by_driver(c)["perez"]["sessions"]["race"]
    first, second = [x for x in judge_calls(ai) if agent_input(x)["rated"] == "perez:race"]
    assert "rejected" not in first["stdin"] and "Your previous reply was rejected" in second["stdin"]
    assert [(a["name"], a["value"]) for a in perez["breakdown"]["additions"] if a["name"] == "racecraft"] == [("racecraft", 1.0)]


def test_the_writer_gets_the_voice_reference_and_the_framework_rules(env, ai):
    finish(ai)
    with ran(env, Race()) as (c, _):
        ok(c.get("/runs/1/drivers"))
    writes = [x for x in ai.calls if WRITER in x["stdin"]]
    assert len(writes) == len(TEAMS)
    voice = env[0].voice_path.read_text(encoding="utf-8")
    assert "# Voice reference" in voice and voice.rstrip() in writes[0]["stdin"]
    inp = agent_input(writes[0])
    assert {s["session"] for s in inp["sessions"]} == {"qualifying", "race", "weekend"}
    assert all('"cites"' not in json.dumps(agent_input(x)) and '"ref"' not in json.dumps(agent_input(x)) for x in writes)


def rename(transport, url, old, new):
    transport.add(url, json.loads(json.dumps(transport.routes[url]).replace(f'"{old}"', f'"{new}"')))


def test_a_substitute_is_rated_only_for_the_session_they_drove_and_the_regular_is_NR_for_the_one_missed(env, ai):
    finish(ai)

    def before(transport, _):  # kubica qualified the williams; albon drove it in the race
        rename(transport, f"{BASE}/2018/2/qualifying.json?limit=100&offset=0", "albon", "kubica")

    with ran(env, Race(), before) as (c, _):
        drivers = by_driver(c)
    kubica, albon = drivers["kubica"]["sessions"], drivers["albon"]["sessions"]
    assert kubica["qualifying"]["status"] == "rated" and kubica["race"]["status"] == "NR"
    assert albon["qualifying"]["status"] == "NR" and albon["race"]["status"] == "rated"
    assert "did not drive" in albon["qualifying"]["breakdown"]["reason"]
    assert drivers["kubica"]["team"] == "williams"
    # the weekend drops the NR session and scales the rest back up
    assert [p["scaled_weight"] for p in albon["weekend"]["breakdown"]["sessions"]] == [1.0, 0.0]
    assert not [x for x in judge_calls(ai) if agent_input(x)["rated"] in ("kubica:race", "albon:qualifying")]


def test_sprint_weekend_rates_the_sprint_separately_and_2021_friday_qualifying_is_the_qualifying(env, ai):
    finish(ai)
    r = Race(season=2021)
    r.grid.update(perez=5, sainz=2)  # race grid comes from the sprint; perez qualified 2nd on Friday
    sprint_order = ["verstappen", "sainz", "leclerc", "albon", "perez", "sargeant"]

    def before(transport, _):
        transport.add(season_url(2021), calendar(2021, *(race(2021, n, f"GP {n}", f"2021-0{n + 2}-10", **({"Sprint": {"date": "2021-04-09"}} if n == 2 else {}))
                                                         for n in (1, 2, 3))))
        rows = [{"number": NUMBER[d], "position": str(i + 1), "positionText": str(i + 1), "points": "0",
                 "Driver": {"driverId": d, "code": d[:3].upper(), "givenName": d.title(), "familyName": d.title()},
                 "Constructor": {"constructorId": TEAMS[d]}, "grid": str(i + 1), "laps": "17", "status": "Finished"}
                for i, d in enumerate(sprint_order)]
        transport.add(f"{BASE}/2021/2/sprint.json?limit=100&offset=0", page(races(2021, 2, "SprintResults", rows), len(rows)))

    with ran(env, r, before) as (c, _):
        perez = by_driver(c)["perez"]["sessions"]
    assert perez["qualifying"]["breakdown"]["start"]["controlled_position"] == 2
    assert perez["sprint"]["status"] == "rated" and perez["sprint"]["breakdown"]["start"]["controlled_position"] == 5
    assert [(p["session"], p["weight"]) for p in perez["weekend"]["breakdown"]["sessions"]] == [("race", 0.6), ("qualifying", 0.25), ("sprint", 0.15)]
    assert any(agent_input(x)["rated"] == "perez:sprint" for x in judge_calls(ai))


def test_no_qualifying_time_can_only_be_NR_or_NA_with_the_cause(env, ai):
    judge_for(ai, "perez:qualifying", judgment(status="N/A", reason="hydraulics failed on his out-lap: nothing to judge"))
    finish(ai)
    r = Race()
    r.quali["perez"] = {"q1": None, "q2": None, "q3": None}
    with ran(env, r) as (c, _):
        q = by_driver(c)["perez"]["sessions"]["qualifying"]
    assert (q["status"], q["score"]) == ("N/A", None) and "hydraulics" in q["breakdown"]["reason"]
    [call] = [x for x in judge_calls(ai) if agent_input(x)["rated"] == "perez:qualifying"]
    schema = json.loads(call["argv"][call["argv"].index("--json-schema") + 1])
    assert schema["properties"]["status"]["enum"] == ["NR", "N/A"]


def test_recorded_agent_responses_give_stable_scores(env, ai):
    judge_for(ai, "leclerc:race", judgment(racecraft=0.5, adaptability=0.5))
    finish(ai)
    with ran(env, Race()) as (c, _):
        run_rounds(c, 2, season=2018)
        wait_until(c, idle)
        assert ok(c.get("/runs/2"))["status"] == "needs_review"
        scores = lambda run_id: {d: {s: (x["status"], x["score"]) for s, x in v["sessions"].items()} for d, v in by_driver(c, run_id).items()}
        first, second = scores(1), scores(2)
    assert first == second and first["leclerc"]["race"][1] is not None
