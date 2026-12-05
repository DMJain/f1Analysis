"""Pipeline API seam: the export script (a Markdown video script per round), the season view (published runs only), and
older runs (made by the removed judges) still opening read-only, publishing and exporting."""

import json

from fastapi.testclient import TestClient

from f1pipeline import storage
from f1pipeline.app import create_app
from tests.fakes.ai_cli import CHAIR_DRIVERS, CHAIR_ROUND, COUNCIL, RESEARCH, RETRIEVER, SEASON, SIX, WRITER_STORY, chair_drivers, chair_round, claude_result, council, research, retriever, season, story
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran, record_circuit, rename
from tests.test_publish import publish, read
from tests.test_runs_api import idle, ok, record_season, run_rounds, wait_until
from tests.test_staged_run import ai, by_driver, finish  # noqa: F401 (ai is a fixture)

# Default race: finish = verstappen, perez, leclerc, sainz, albon, sargeant.


def script(c, run_id):
    res = ok(c.post(f"/runs/{run_id}/script"))
    return res, open(res["path"], encoding="utf-8").read()


def test_the_export_script_has_drivers_in_finishing_order_with_their_why_says_what_is_not_in_this_run_and_names_its_version(env, ai):
    ai.reply(WRITER_STORY, claude_result(story(drivers={d: f"{d.upper()}-LINE: used the car well" for d in SIX})))  # the Writer's lines
    finish(ai)
    config = env[0]
    with ran(env, Race()) as (c, _):
        res, md = script(c, 1)
        assert res["path"].endswith("2018-2.md") and res["path"].startswith(str(config.scripts_dir))
        assert "v1 (draft)" in md and md.startswith("# Verstappen in a class of his own")  # the headline
        heads = [line for line in md.splitlines() if line.startswith("## ")]
        assert heads == ["## Race story", "## What should have happened", "## Scores by storyline (on screen)", "## Everyone else", "## Teams (on screen)",
                         "## Stewarding verdicts (on screen)", "## Three things you missed", "## Short 1: Heartbreak"]
        lines = [md.index(f"{d.upper()}-LINE") for d in SIX]
        assert lines == sorted(lines)  # finishing order
        assert "Not in this run." not in md
        ok(publish(c, 1))
        res2, md2 = script(c, 1)
        assert res2["path"] == res["path"] and "v1 (published)" in md2  # one file per round, rewritten
        assert c.post("/runs/99/script").status_code == 404


def test_the_season_view_counts_published_runs_only_with_median_best_three_consistency_team_changes_and_nr(env, ai):
    config, transport, _ = env
    ai.reply(SEASON, claude_result(season()))  # its calendar input names round 4 too
    ai.reply(RESEARCH, claude_result(research()))  # before the round-4 match below: the research prompt holds the round too
    ai.reply(RETRIEVER, claude_result(retriever()))  # likewise
    ai.reply(CHAIR_DRIVERS, claude_result(chair_drivers()))  # likewise
    ai.reply(CHAIR_ROUND, claude_result(chair_round()))
    racing_point = {"verstappen": "racing_point", "perez": "racing_point"}
    dns = {s: "did_not_start" for s in ("qualifying", "race", "weekend")}
    ai.reply('"round": 4,', claude_result(council(SIX, nr={"sargeant": dns}, team=racing_point)))  # sargeant's round 4: NR
    ai.reply('"round": 3,', claude_result(council(SIX, team=racing_point)))
    ai.reply(COUNCIL, claude_result(council(SIX, team={"verstappen": "force_india", "perez": "force_india"})))
    finish(ai)
    record_season(transport, 2018, rounds=(1, 2, 3, 4))
    record_circuit(transport, 2017, 1)
    base = "https://api.jolpi.ca/ergast/f1/2018"
    for rnd in (1, 2, 3, 4):
        race = Race(rnd=rnd)
        if rnd == 4:  # sargeant drove no session
            race.times["sargeant"], race.quali["sargeant"], race.result_status["sargeant"] = [], {}, "Did not start"
        race.record(transport, config.fastf1)
        for kind in ("results", "qualifying"):  # perez's team became racing_point after round 2
            rename(transport, f"{base}/{rnd}/{kind}.json?limit=100&offset=0", "red_bull", "force_india" if rnd <= 2 else "racing_point")
    with TestClient(create_app(config)) as c:
        ok(c.get("/calendar/2018"))
        run_rounds(c, 1, 2, 3, 4, season=2018)
        wait_until(c, idle)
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
        ok(publish(c, 4))
        view = ok(c.get("/seasons/2018/view"))
    assert view["note"] is None and view["published"] == 4
    drivers = {d["driver"]: d for d in view["drivers"]}
    perez = drivers["perez"]
    assert perez["median"] == 6.5 and perez["consistency"] == 1.5  # interquartile range of 5, 6, 7, 8
    assert [(b["round"], b["score"]) for b in perez["best"]] == [(4, 8), (3, 7), (2, 6)]
    assert [(r["round"], r["team"]) for r in perez["rounds"]] == [(1, "force_india"), (2, "force_india"), (3, "racing_point"), (4, "racing_point")]
    assert perez["patterns"] == []  # mistake patterns come from the incident ledger (a later stage)
    sargeant = drivers["sargeant"]
    assert sargeant["nr"] == [4] and [r["round"] for r in sargeant["rounds"] if r["status"] == "rated"] == [1, 2, 3]
    assert sargeant["consistency"] is None  # 3 rated weekends: the NR one is not counted
    assert "combined" not in json.dumps(view)
    assert read(config, "seasons/2018.json")["view"] == view  # the site's Season page gets the same view


def as_old_run(conn, run_id):
    """Turn a finished run into what the removed judges left: session ratings, a team, the race with its story, stewarding,
    Benchmark, incidents and event log outputs, and an open audit issue."""
    out = lambda step, value: conn.execute("INSERT INTO step_outputs (run_id, step, subject, input_hash, status, output, attempts, updated_at)"
                                           " VALUES (?, ?, 'round', 'old', 'succeeded', ?, 1, '2026-11-01')", (run_id, step, json.dumps(value)))
    rating = lambda kind, subject, session, score, notes, one_liner, paragraph=None: conn.execute(
        "INSERT INTO ratings (run_id, kind, subject, session, name, team, status, score, confidence, breakdown, notes, one_liner, paragraph)"
        " VALUES (?, ?, ?, ?, ?, ?, 'rated', ?, 'high', ?, ?, ?, ?)",
        (run_id, kind, subject, session, subject.title() if kind == "driver" else None, "red_bull" if kind == "driver" else None, score,
         json.dumps({"start": {"row": "win", "cap": 10}}), json.dumps(notes), one_liner, paragraph))
    conn.execute("DELETE FROM ratings WHERE run_id = ? AND NOT (kind = 'driver' AND session = 'weekend')", (run_id,))  # the council's own
    conn.execute("DELETE FROM step_outputs WHERE run_id = ? AND step IN ('chair', 'writer', 'checks')", (run_id,))  # stages old runs never had
    rating("driver", "verstappen", "race", 8.5, {"read": "tidy"}, "OLD-RACE-LINE")
    rating("team", "red_bull", "race", 7.5, {"categories": {"strategy": {"score": 7, "note": "fine"}}}, "OLD-TEAM-LINE", "OLD-TEAM-PARAGRAPH")
    rating("race", "race", "race", 6, {"categories": {"battles": {"score": 6, "note": "some"}},
                                       "writing": {"one_liners": {"battles": {"text": "OLD-BATTLES-LINE", "cites": ["score"]}}}}, "OLD-RACE-ONE-LINER", "OLD-STORY.")
    decision = {"id": "S1", "session": "race", "lap": 3, "drivers": ["leclerc"], "decision": "OLD-PENALTY", "verdict": "consistent"}
    out("stewarding", {"decisions": [decision]})
    conn.execute("INSERT INTO stewarding VALUES (?, 'S1', 2018, 2, 'consistent', ?)", (run_id, json.dumps(decision)))
    out("benchmark_output", {"drivers": [{"subject": "leclerc", "divergences": [{"lap": 5, "area": "tyres", "ideal": "OLD-IDEAL", "real": "did not"}]}],
                             "teams": [], "decision_points": []})
    out("incidents", {"incidents": [], "passes": []})
    out("event_log", {"events": [], "claims": [], "context": {}})
    conn.execute("INSERT INTO audit_issues VALUES (?, 1, 'writer', 'verstappen', 'race.one_liner', 'uncited_claim', 'x', '[]', 'open', 0)", (run_id,))


def test_an_older_run_opens_read_only_its_review_screens_publish_and_script_work_and_a_council_run_says_not_in_this_run(env, ai):
    finish(ai)
    config = env[0]
    with ran(env, Race()) as (c, _):
        for path in ("stewarding", "benchmark", "events", "incidents"):  # the council run doesn't have these
            res = c.get(f"/runs/1/{path}")
            assert res.status_code == 404 and "not in this run" in res.json()["detail"], path
        assert ok(c.get("/runs/1/race"))["story"].startswith("Verstappen controlled")  # the Writer tells its story
        assert len(ok(c.get("/runs/1/teams"))["teams"]) == 3 and ok(c.get("/runs/1/audit"))["open"] == 0
        run_rounds(c, 2, season=2018)  # run 2: made old below
        wait_until(c, idle)
        with storage.connect(config.db_path) as conn:
            as_old_run(conn, 2)
        race = ok(c.get("/runs/2/race"))
        assert (race["score"], race["story"], race["stewarding"][0]["decision"]) == (6, "OLD-STORY.", "OLD-PENALTY")
        assert race["categories"]["battles"]["one_liner"] == "OLD-BATTLES-LINE"
        assert ok(c.get("/runs/2/teams"))["teams"][0]["categories"]["strategy"]["score"] == 7
        assert ok(c.get("/runs/2/benchmark"))["drivers"][0]["subject"] == "leclerc"
        assert ok(c.get("/runs/2/stewarding"))["decisions"][0]["id"] == "S1" and ok(c.get("/runs/2/audit"))["open"] == 1
        ok(c.get("/runs/2/events")), ok(c.get("/runs/2/incidents"))
        assert set(by_driver(c, 2)["verstappen"]["sessions"]) == {"race", "weekend"}
        _, md = script(c, 2)
        assert all(x in md for x in ("OLD-STORY.", "OLD-IDEAL", "OLD-TEAM-LINE", "OLD-PENALTY"))
        ok(publish(c, 2, confirm=True))  # an older version with an open audit issue: confirmed
    detail = read(config, "rounds/2018-2.json")
    assert detail["race"]["story"] == "OLD-STORY." and detail["teams"][0]["team"] == "red_bull" and detail["stewarding"][0]["id"] == "S1"
    assert detail["benchmark"]["drivers"][0]["subject"] == "leclerc"
    # what the removed judges never made is absent, not an error
    assert detail["integrity_flag"] is None and detail["race"]["split"] is None and detail["teams"][0]["split"] is None
    assert by_session(detail, "verstappen", "race")["split"] is None and by_session(detail, "verstappen", "race")["why"] == "OLD-RACE-LINE"


def by_session(detail, driver, session):
    return next(d for d in detail["drivers"] if d["driver"] == driver)["sessions"][session]
