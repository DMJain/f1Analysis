"""Pipeline API seam: the export script (a Markdown video script per round) and the season view (published runs only)."""

import json

from fastapi.testclient import TestClient

from f1pipeline.app import create_app
from tests.fakes.ai_cli import INCIDENTS, claude_result, judgment, race_writing, reasons, sentence, team_writing
from tests.test_benchmark import at, decision as bench_decision
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran, record_circuit, rename
from tests.test_driver_ratings import ai, finish, judge_for  # noqa: F401 (ai is a fixture)
from tests.test_incidents import incident, party
from tests.test_publish import publish, read
from tests.test_runs_api import idle, ok, record_season, run_rounds, wait_until
from tests.test_stewarding import decision as steward_decision, stewards_reply

# Default race: finish = verstappen, perez, leclerc, sainz, albon, sargeant.


def script(c, run_id):
    res = ok(c.post(f"/runs/{run_id}/script"))
    return res, open(res["path"], encoding="utf-8").read()


def test_the_export_script_has_the_story_benchmark_drivers_in_finishing_order_teams_and_verdicts_and_names_its_version(env, ai):
    for d in ("verstappen", "perez", "leclerc", "sainz", "albon", "sargeant"):
        ai.reply(f'"rated": "{d}"', claude_result(reasons(weekend=f"{d.upper()}-LINE")))
    ai.reply('"rated": "writer:team:ferrari"', claude_result(team_writing("FERRARI-LINE")))
    ai.reply('"rated": "writer:race"', claude_result(race_writing(story=[sentence("STORY-SENTENCE.", "score")] * 12)))
    at(ai, 0, decisions=[bench_decision("leclerc", 0, "tyres", "start on softs", "started on mediums", positions=1)])
    stewards_reply(ai, steward_decision("too_harsh", ["leclerc"]))
    ai.reply(INCIDENTS, claude_result({"incidents": [incident(6, [party("leclerc", 60), party("sainz", 40)], "moderate", 1.0)]}))
    finish(ai)
    config = env[0]
    with ran(env, Race()) as (c, _):
        res, md = script(c, 1)
        assert res["path"].endswith("2018-2.md") and res["path"].startswith(str(config.scripts_dir))
        assert "v1 (draft)" in md
        heads = [line for line in md.splitlines() if line.startswith("## ")]
        assert heads == ["## Race story", "## What should have happened (Benchmark)", "## Drivers", "## Teams", "## Stewarding verdicts"]
        assert "STORY-SENTENCE." in md
        assert "start on softs" in md and "started on mediums" in md
        lines = [md.index(f"{d.upper()}-LINE") for d in ("verstappen", "perez", "leclerc", "sainz", "albon", "sargeant")]
        assert lines == sorted(lines)  # finishing order
        assert "FERRARI-LINE" in md
        assert "10 s time penalty" in md and "insufficient precedent" in md  # the verdict as reviewed (no precedents given)
        assert md.index("STORY-SENTENCE.") < md.index("start on softs") < md.index("VERSTAPPEN-LINE") < md.index("FERRARI-LINE") < md.index("10 s time penalty")
        ok(publish(c, 1))
        res2, md2 = script(c, 1)
        assert res2["path"] == res["path"] and "v1 (published)" in md2  # one file per round, rewritten
        assert c.post("/runs/99/script").status_code == 404


def dns(transport, url, driver):
    body = json.loads(json.dumps(transport.routes[url]))
    for r in body["MRData"]["RaceTable"]["Races"][0]["Results"]:
        if r["Driver"]["driverId"] == driver:
            r["status"] = "Did not start"
    transport.add(url, body)


def mistakes(rnd, *parties_mistakes):
    return {"incidents": [{**incident(3, [party(d, 100)], "minor", 0.3), "mistake": m} for d, m in parties_mistakes]}


def test_the_season_view_counts_published_runs_only_with_median_best_three_consistency_patterns_team_changes_and_nr(env, ai):
    config, transport, _ = env
    for rnd, made in ((1, [("perez", "lock_up"), ("sainz", "spin")]), (2, [("perez", "lock_up"), ("sainz", "spin")]),
                      (3, [("perez", "lock_up")]), (4, [("perez", "lock_up")])):
        ai.reply(f'"rated": "incidents",\n "season": 2018,\n "round": {rnd},',claude_result(mistakes(rnd, *made)))
    judge_for(ai, "sargeant:qualifying", judgment(status="NR", reason="no lap worth judging"))
    finish(ai)
    record_season(transport, 2018, rounds=(1, 2, 3, 4))
    record_circuit(transport, 2017, 1)
    base = "https://api.jolpi.ca/ergast/f1/2018"
    for rnd in (1, 2, 3, 4):
        Race(rnd=rnd).record(transport, config.fastf1)
        for kind in ("results", "qualifying"):  # perez's team became racing_point after round 2
            rename(transport, f"{base}/{rnd}/{kind}.json?limit=100&offset=0", "red_bull", "force_india" if rnd <= 2 else "racing_point")
    dns(transport, f"{base}/4/results.json?limit=100&offset=0", "sargeant")  # sargeant's round 4: no rated session
    with TestClient(create_app(config)) as c:
        ok(c.get("/calendar/2018"))
        run_rounds(c, 1, 2, 3, 4, season=2018)
        wait_until(c, idle, timeout=60)
        for run_id, score in zip((1, 2, 3, 4), (5, 6, 7, 8)):
            assert ok(c.get(f"/runs/{run_id}"))["status"] == "needs_review", ok(c.get(f"/runs/{run_id}"))["error"]
            ok(c.post(f"/runs/{run_id}/actions", json={"kind": "driver", "subject": "perez", "session": "weekend", "action": "override",
                                                         "value": score, "reason": "owner's read"}))
        empty = ok(c.get("/seasons/2018/view"))
        assert empty["drivers"] == [] and "few rounds" in empty["note"]
        for run_id in (1, 2, 3):
            ok(publish(c, run_id))
        three = {d["driver"]: d for d in ok(c.get("/seasons/2018/view"))["drivers"]}
        assert "few rounds" in ok(c.get("/seasons/2018/view"))["note"]
        assert three["perez"]["consistency"] is None  # below 4 rounds
        assert three["perez"]["patterns"] == [{"mistake": "lock_up", "count": 3, "rounds": [1, 2, 3]}]  # round 4 is still a draft
        ok(publish(c, 4))
        view = ok(c.get("/seasons/2018/view"))
    assert view["note"] is None and view["published"] == 4
    drivers = {d["driver"]: d for d in view["drivers"]}
    perez = drivers["perez"]
    assert perez["median"] == 6.5 and perez["consistency"] == 1.5  # interquartile range of 5, 6, 7, 8
    assert [(b["round"], b["score"]) for b in perez["best"]] == [(4, 8), (3, 7), (2, 6)]
    assert [(r["round"], r["team"]) for r in perez["rounds"]] == [(1, "force_india"), (2, "force_india"), (3, "racing_point"), (4, "racing_point")]
    assert perez["patterns"] == [{"mistake": "lock_up", "count": 4, "rounds": [1, 2, 3, 4]}]
    assert drivers["sainz"]["patterns"] == []  # two spins: below the 3-repeat rule
    sargeant = drivers["sargeant"]
    assert sargeant["nr"] == [4] and [r["round"] for r in sargeant["rounds"] if r["status"] == "rated"] == [1, 2, 3]
    assert sargeant["consistency"] is None  # 3 rated weekends: the NR one is not counted
    assert "combined" not in json.dumps(view)
    assert read(config, "seasons/2018.json")["view"] == view  # the site's Season page gets the same view
