"""Pipeline API seam: review actions on a round (override, eye test, edit text, partial re-runs, compare versions).

Each test records a race (test_compute.Race), runs it as run 1, acts on it through the API and reads the tabs back.
"""

from f1pipeline import storage

from tests.fakes.ai_cli import RACE_JUDGE, claude_result, judgment, race_judgment, reasons, team_judgment
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_events import FIA, researched
from tests.test_driver_ratings import agent_input, ai, by_driver, finish, judge_for  # noqa: F401 (ai is a fixture)
from tests.test_runs_api import idle, ok, wait_until


def rated(calls):
    return sorted(agent_input(c).get("rated", "") for c in calls)


def rerun(c, run_id=1, **target):
    new = ok(c.post(f"/runs/{run_id}/rerun", json=target))["run_id"]
    wait_until(c, idle)
    run = ok(c.get(f"/runs/{new}"))
    assert run["status"] == "needs_review", run["error"]
    return run


def tabs(c, run_id):
    return {t: ok(c.get(f"/runs/{run_id}/{t}")) for t in ("drivers", "teams", "race", "events", "incidents", "benchmark", "stewarding", "findings")}


def act(c, run_id=1, **body):
    return c.post(f"/runs/{run_id}/actions", json=body)


VER_RACE = {"kind": "driver", "subject": "verstappen", "session": "race"}


def test_an_override_needs_a_reason_keeps_the_original_shows_both_and_recomputes_the_weekend(env, ai):
    judge_for(ai, "verstappen:race", judgment(racecraft=0.5, tyre_energy=0.5))  # race 8.5, qualifying 8 (pole), weekend 8.5
    finish(ai)
    with ran(env, Race()) as (c, _):
        assert act(c, **VER_RACE, action="override", value=6).status_code == 422  # no reason
        assert act(c, **VER_RACE, action="override", value=11, reason="x").status_code == 422
        assert ok(act(c, **VER_RACE, action="override", value=6, reason="he was lucky the safety car came"))["run_id"] == 1
        v = by_driver(c)["verstappen"]["sessions"]
        actions = ok(c.get("/runs/1/actions"))["actions"]
    assert v["race"]["score"] == 6.0 and v["qualifying"]["score"] == 8.0
    review = v["race"]["breakdown"]["review"]
    assert review["computed"] == {"status": "rated", "score": 8.5}
    assert review["override"] == {"score": 6, "reason": "he was lucky the safety car came", "check": None}
    assert v["race"]["breakdown"]["rounded"] == 8.5  # the computed breakdown is still all there
    assert v["weekend"]["score"] == 6.5  # 0.7 x 6 + 0.3 x 8 = 6.6 -> 6.5
    assert [(a["action"], a["old"], a["new"]) for a in actions] == [("override", 8.5, 6)]


def test_the_eye_test_moves_a_rated_score_by_at_most_one_with_a_reason_may_pass_the_cap_and_is_clamped(env, ai):
    judge_for(ai, "perez:race", judgment(racecraft=1, damage_management=0.5))  # matched Expected: 6.5 + 1.5, at the cap of 8
    judge_for(ai, "verstappen:race", judgment(racecraft=1, damage_management=1, tyre_energy=0.5))  # 7.5 + 2.5 = 10
    judge_for(ai, "sainz:race", judgment(status="NR", reason="hit on lap 1"))
    finish(ai)
    perez = {"kind": "driver", "subject": "perez", "session": "race"}
    with ran(env, Race()) as (c, _):
        assert act(c, **perez, action="eye_test", value=1.5, reason="x").status_code == 422
        assert act(c, **perez, action="eye_test", value=0.3, reason="x").status_code == 422
        assert act(c, **perez, action="eye_test", value=1).status_code == 422  # no reason
        assert act(c, kind="driver", subject="sainz", session="race", action="eye_test", value=1, reason="x").status_code == 422  # NR
        ok(act(c, **perez, action="eye_test", value=1, reason="the onboard shows a fighting drive"))
        ok(act(c, **VER_RACE, action="eye_test", value=1, reason="even better than it looks"))
        d = by_driver(c)
    p = d["perez"]["sessions"]
    assert p["race"]["breakdown"]["start"]["cap"] == 8 and p["race"]["score"] == 9.0  # past the cap
    assert p["race"]["breakdown"]["review"]["eye_test"] == {"value": 1, "reason": "the onboard shows a fighting drive", "check": None}
    assert p["weekend"]["score"] == 8.5  # 0.7 x 9 + 0.3 x 6.5 = 8.25 -> 8.5
    assert d["verstappen"]["sessions"]["race"]["score"] == 10.0  # clamped
    assert d["sainz"]["sessions"]["race"]["status"] == "NR"


def test_editing_text_changes_only_that_field_records_old_and_new_and_reruns_nothing(env, ai):
    finish(ai)
    with ran(env, Race()) as (c, _):
        before = by_driver(c)
        seen = len(ai.calls)
        assert act(c, **VER_RACE, action="edit", field="breakdown", value="x").status_code == 422
        ok(act(c, **VER_RACE, action="edit", field="one_liner", value="Max made it look easy."))
        after = by_driver(c)
        actions = ok(c.get("/runs/1/actions"))["actions"]
        queue = ok(c.get("/queue"))
        assert len(ai.calls) == seen and ok(c.get("/runs/1"))["status"] == "needs_review"
    assert after["verstappen"]["sessions"]["race"]["one_liner"] == "Max made it look easy."
    after["verstappen"]["sessions"]["race"]["one_liner"] = before["verstappen"]["sessions"]["race"]["one_liner"]
    assert after == before
    assert [(a["field"], a["old"], a["new"]) for a in actions] == [("one_liner", before["verstappen"]["sessions"]["race"]["one_liner"], "Max made it look easy.")]
    assert queue["queue"] == []


def test_actions_carry_forward_into_a_rerun_and_an_override_whose_underlying_value_changed_is_marked_check(env, ai):
    judge_for(ai, "verstappen:race", judgment(racecraft=0.5), once=True)
    judge_for(ai, "verstappen:race", judgment(racecraft=1))
    finish(ai)
    perez = {"kind": "driver", "subject": "perez", "session": "race"}
    with ran(env, Race()) as (c, _):
        ok(act(c, **VER_RACE, action="override", value=6, reason="lucky safety car"))
        ok(act(c, **perez, action="eye_test", value=-0.5, reason="ragged"))
        ok(act(c, **perez, action="edit", field="one_liner", value="Checo hung on."))
        run = rerun(c, driver="verstappen")
        d = by_driver(c, run["id"])
        carried = ok(c.get(f"/runs/{run['id']}/actions"))["actions"]
    v, p = d["verstappen"]["sessions"]["race"], d["perez"]["sessions"]["race"]
    assert v["score"] == 6.0 and v["breakdown"]["review"]["computed"]["score"] == 8.5  # 7.5 + 1 under it now (was 8)
    assert v["breakdown"]["review"]["override"]["check"] == "check: underlying value changed"
    assert (p["score"], p["one_liner"], p["breakdown"]["review"]["eye_test"]["check"]) == (6.0, "Checo hung on.", None)
    assert [(a["action"], a["check_note"]) for a in carried] == [("override", "check: underlying value changed"), ("eye_test", None), ("edit", None)]


def test_an_action_on_a_published_run_goes_to_a_new_version_and_compare_shows_the_two_side_by_side(env, ai):
    finish(ai)
    config = env[0]
    with ran(env, Race()) as (c, _):
        with storage.connect(config.db_path) as conn:
            conn.execute("UPDATE runs SET status = 'published' WHERE id = 1")  # publishing is ticket 19
        seen = len(ai.calls)
        new = ok(act(c, **VER_RACE, action="override", value=6, reason="lucky safety car"))["run_id"]
        wait_until(c, idle)
        runs = [ok(c.get(f"/runs/{i}")) for i in (1, new)]
        scores = [by_driver(c, i)["verstappen"]["sessions"]["race"]["score"] for i in (1, new)]
        compare = ok(c.get(f"/runs/compare?a=1&b={new}"))
        assert len(ai.calls) == seen, [c["stdin"][:300] for c in ai.calls[seen:]]  # a copy: nothing re-runs
    assert [r["status"] for r in runs] == ["published", "needs_review"] and runs[1]["version"] == 2
    assert scores == [7.5, 6.0]  # the published one didn't change
    changed = [r for r in compare["rows"] if r["changed"]]
    assert [(r["subject"], r["session"], r["changed"]) for r in changed] == [
        ("verstappen", "race", ["score", "review"]), ("verstappen", "weekend", ["score"])]
    assert changed[0]["a"]["score"] == 7.5 and changed[0]["b"]["review"]["override"]["reason"] == "lucky safety car"
    assert changed[0]["a"]["one_liner"] == changed[0]["b"]["one_liner"]
    assert len(compare["rows"]) > len(changed) and (compare["a"]["version"], compare["b"]["version"]) == (1, 2)


def test_rerunning_one_driver_makes_a_partial_version_that_copies_every_other_output_and_reruns_only_that_driver(env, ai):
    judge_for(ai, "verstappen:race", judgment(racecraft=0.5), once=True)
    judge_for(ai, "verstappen:race", judgment(racecraft=1))  # the re-run judges it higher
    researched(ai, ("ferrari", "Ferrari brought a new floor."))  # the initial research: F1
    judge_for(ai, "leclerc:race", {**judgment(), "research_requests": ["Did Leclerc's floor break?"]}, once=True)
    researched(ai, ("leclerc", "Leclerc's floor broke on lap 3."))  # F2, found after the driver judges started
    finish(ai)
    with ran(env, Race(), pages=[FIA]) as (c, _):
        before = tabs(c, 1)
        seen = len(ai.calls)
        run = rerun(c, driver="verstappen")
        after = tabs(c, run["id"])
        new_calls = ai.calls[seen:]
    assert (run["version"], run["reason"], run["parent_run_id"]) == (2, "partial", 1)
    # only that driver's judges and writer, plus what reads his changed score: the race writer and the Auditor (step 12)
    assert rated(new_calls) == ["audit:draft", "verstappen", "verstappen:qualifying", "verstappen:race", "writer:race"]
    old, new = ({d["driver"]: d for d in t["drivers"]["drivers"]} for t in (before, after))
    assert new["verstappen"]["sessions"]["race"]["score"] == old["verstappen"]["sessions"]["race"]["score"] + 0.5
    assert {d: r for d, r in new.items() if d != "verstappen"} == {d: r for d, r in old.items() if d != "verstappen"}
    for t in ("teams", "events", "incidents", "benchmark", "stewarding"):
        assert after[t] == before[t], t
    # the same rows, ids and citing judgments (in any order: the re-run ones were saved last)
    same = lambda t: [{**{k: v for k, v in f.items() if k != "run_id"}, "used_by": sorted(map(str, f["used_by"]))} for f in t["findings"]["findings"]]
    assert [f["id"] for f in same(after)] == ["F1", "F2"] and same(after) == same(before)
    assert "leclerc:race" not in rated(new_calls)  # its judgment saw only F1 then, and still does


def test_rerunning_a_team_after_the_framework_doc_changed_records_the_new_fingerprint_and_warns_the_run_mixes_two_versions(env, ai, tmp_path):
    ai.reply('"rated": "team:ferrari"', claude_result(team_judgment()), once=True)
    ai.reply('"rated": "team:ferrari"', claude_result(team_judgment(strategy=10)))
    finish(ai)
    config = env[0]
    with ran(env, Race()) as (c, _):
        doc = tmp_path / "framework.md"
        doc.write_text(config.doc_path.read_text(encoding="utf-8") + "\nA new note.\n", encoding="utf-8")
        config.doc_path = doc
        seen = len(ai.calls)
        run = rerun(c, team="ferrari")
        teams = [{t["team"]: t for t in ok(c.get(f"/runs/{i}/teams"))["teams"]} for i in (1, run["id"])]
        new_calls = ai.calls[seen:]
        first = ok(c.get("/runs/1"))
    assert rated(new_calls) == ["audit:draft", "team:ferrari", "writer:race", "writer:team:ferrari"]
    assert teams[1]["ferrari"]["score"] > teams[0]["ferrari"]["score"]
    assert {t: r for t, r in teams[1].items() if t != "ferrari"} == {t: r for t, r in teams[0].items() if t != "ferrari"}
    assert run["doc_sha256"] != first["doc_sha256"] and run["numbers_sha256"] == first["numbers_sha256"]
    assert "mixes two framework versions" in run["warning"] and first["warning"] is None


def test_rerunning_one_step_reruns_every_call_of_it_and_only_what_depends_on_it(env, ai):
    ai.reply(RACE_JUDGE, claude_result(race_judgment()), once=True)
    ai.reply(RACE_JUDGE, claude_result(race_judgment(battles=9)))
    finish(ai)
    with ran(env, Race()) as (c, _):
        assert c.post("/runs/1/rerun", json={"driver": "nobody"}).status_code == 422
        assert c.post("/runs/1/rerun", json={}).status_code == 422
        seen = len(ai.calls)
        run = rerun(c, step="race_judge")
        race = [ok(c.get(f"/runs/{i}/race")) for i in (1, run["id"])]
        drivers = [by_driver(c, i) for i in (1, run["id"])]
        new_calls = ai.calls[seen:]
    assert rated(new_calls) == ["audit:draft", "race", "writer:race"]
    assert race[1]["categories"]["battles"]["score"] == 9 and race[0]["categories"]["battles"]["score"] == 6
    assert drivers[1] == drivers[0] and run["warning"] is None
