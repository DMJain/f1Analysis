"""Pipeline API seam: review actions on a round (override, eye test, edit text, partial re-runs, compare versions).

Each test records a race (test_compute.Race), runs it as run 1 (council scores), acts on it through the API and reads back.
"""

from tests.fakes.ai_cli import COUNCIL, SIX, claude_result, council
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_runs_api import idle, ok, wait_until
from tests.test_staged_run import ai, by_driver, council_calls, finish  # noqa: F401 (ai is a fixture)


def rerun(c, run_id=1, **target):
    new = ok(c.post(f"/runs/{run_id}/rerun", json=target))["run_id"]
    wait_until(c, idle)
    run = ok(c.get(f"/runs/{new}"))
    assert run["status"] == "needs_review", run["error"]
    return run


def act(c, run_id=1, **body):
    return c.post(f"/runs/{run_id}/actions", json=body)


def weekend(c, driver, run_id=1):
    return by_driver(c, run_id)[driver]["sessions"]["weekend"]


VER = {"kind": "driver", "subject": "verstappen", "session": "weekend"}


def test_an_override_needs_a_reason_keeps_the_original_and_shows_both(env, ai):
    ai.reply(COUNCIL, claude_result(council(SIX, verstappen=8.5)))
    finish(ai)
    with ran(env, Race()) as (c, _):
        assert act(c, **VER, action="override", value=6).status_code == 422  # no reason
        assert act(c, **VER, action="override", value=11, reason="x").status_code == 422
        assert ok(act(c, **VER, action="override", value=6, reason="he was lucky the safety car came"))["run_id"] == 1
        v = weekend(c, "verstappen")
        actions = ok(c.get("/runs/1/actions"))["actions"]
    assert v["score"] == 6.0
    review = v["breakdown"]["review"]
    assert review["computed"] == {"status": "rated", "score": 8.5}
    assert review["override"] == {"score": 6, "reason": "he was lucky the safety car came", "check": None}
    assert v["breakdown"]["council"] == {m: 8.5 for m in ("analyst", "racer", "engineer", "fan", "bias_auditor")}  # the council's breakdown is still all there
    assert [(a["action"], a["old"], a["new"]) for a in actions] == [("override", 8.5, 6)]


def test_the_eye_test_moves_a_rated_score_by_at_most_one_with_a_reason_and_is_clamped(env, ai):
    ai.reply(COUNCIL, claude_result(council(SIX, nr={"sainz": {s: "did_not_start" for s in ("qualifying", "race", "weekend")}}, perez=7, verstappen=9.5)))
    finish(ai)
    perez = {"kind": "driver", "subject": "perez", "session": "weekend"}
    race = Race()  # sainz drove no session
    race.times["sainz"], race.quali["sainz"], race.result_status["sainz"] = [], {}, "Did not start"
    with ran(env, race) as (c, _):
        assert act(c, **perez, action="eye_test", value=1.5, reason="x").status_code == 422
        assert act(c, **perez, action="eye_test", value=0.3, reason="x").status_code == 422
        assert act(c, **perez, action="eye_test", value=1).status_code == 422  # no reason
        assert act(c, kind="driver", subject="sainz", session="weekend", action="eye_test", value=1, reason="x").status_code == 422  # NR
        ok(act(c, **perez, action="eye_test", value=1, reason="the onboard shows a fighting drive"))
        ok(act(c, **VER, action="eye_test", value=1, reason="even better than it looks"))
        d = by_driver(c)
    p = d["perez"]["sessions"]["weekend"]
    assert p["score"] == 8.0
    assert p["breakdown"]["review"]["eye_test"] == {"value": 1, "reason": "the onboard shows a fighting drive", "check": None}
    assert d["verstappen"]["sessions"]["weekend"]["score"] == 10.0  # clamped
    assert d["sainz"]["sessions"]["weekend"]["status"] == "NR"


def test_editing_text_changes_only_that_field_records_old_and_new_and_reruns_nothing(env, ai):
    finish(ai)
    with ran(env, Race()) as (c, _):
        before = by_driver(c)
        seen = len(ai.calls)
        assert act(c, **VER, action="edit", field="breakdown", value="x").status_code == 422
        ok(act(c, **VER, action="edit", field="one_liner", value="Max made it look easy."))
        after = by_driver(c)
        actions = ok(c.get("/runs/1/actions"))["actions"]
        queue = ok(c.get("/queue"))
        assert len(ai.calls) == seen and ok(c.get("/runs/1"))["status"] == "needs_review"
    old = before["verstappen"]["one_liner"]
    assert after["verstappen"]["sessions"]["weekend"]["one_liner"] == after["verstappen"]["one_liner"] == "Max made it look easy."
    for d in (after["verstappen"], after["verstappen"]["sessions"]["weekend"]):
        d["one_liner"] = old
    assert after == before
    assert [(a["field"], a["old"], a["new"]) for a in actions] == [("one_liner", old, "Max made it look easy.")]
    assert queue["queue"] == []


def test_actions_carry_forward_into_a_rerun_and_an_override_whose_underlying_value_changed_is_marked_check(env, ai):
    for _ in range(5):  # the five members' first run
        ai.reply(COUNCIL, claude_result(council(SIX, verstappen=8)), once=True)
    ai.reply(COUNCIL, claude_result(council(SIX, verstappen=8.5)))
    finish(ai)
    perez = {"kind": "driver", "subject": "perez", "session": "weekend"}
    with ran(env, Race()) as (c, _):
        ok(act(c, **VER, action="override", value=6, reason="lucky safety car"))
        ok(act(c, **perez, action="eye_test", value=-0.5, reason="ragged"))
        ok(act(c, **perez, action="edit", field="one_liner", value="Checo hung on."))
        run = rerun(c, driver="verstappen")
        d = by_driver(c, run["id"])
        carried = ok(c.get(f"/runs/{run['id']}/actions"))["actions"]
    v, p = d["verstappen"]["sessions"]["weekend"], d["perez"]["sessions"]["weekend"]
    assert v["score"] == 6.0 and v["breakdown"]["review"]["computed"]["score"] == 8.5  # the council moved under it (was 8)
    assert v["breakdown"]["review"]["override"]["check"] == "check: underlying value changed"
    assert (p["score"], p["one_liner"], p["breakdown"]["review"]["eye_test"]["check"]) == (6.0, "Checo hung on.", None)
    assert [(a["action"], a["check_note"]) for a in carried] == [("override", "check: underlying value changed"), ("eye_test", None), ("edit", None)]


def test_an_action_on_a_published_run_goes_to_a_new_version_and_compare_shows_the_two_side_by_side(env, ai):
    finish(ai)
    with ran(env, Race()) as (c, _):
        ok(c.post("/runs/1/publish", json={}))
        seen = len(ai.calls)
        new = ok(act(c, **VER, action="override", value=6, reason="lucky safety car"))["run_id"]
        wait_until(c, idle)
        runs = [ok(c.get(f"/runs/{i}")) for i in (1, new)]
        scores = [weekend(c, "verstappen", i)["score"] for i in (1, new)]
        compare = ok(c.get(f"/runs/compare?a=1&b={new}"))
        assert len(ai.calls) == seen, [c["stdin"][:300] for c in ai.calls[seen:]]  # a copy: nothing re-runs
    assert [r["status"] for r in runs] == ["published", "needs_review"] and runs[1]["version"] == 2
    assert scores == [8.0, 6.0]  # the published one didn't change (8: the clean-winner guard)
    changed = [r for r in compare["rows"] if r["changed"]]
    assert [(r["subject"], r["session"], r["changed"]) for r in changed] == [("verstappen", "weekend", ["score", "review"])]
    assert changed[0]["a"]["score"] == 8.0 and changed[0]["b"]["review"]["override"]["reason"] == "lucky safety car"
    assert changed[0]["a"]["one_liner"] == changed[0]["b"]["one_liner"]
    assert len(compare["rows"]) > len(changed) and (compare["a"]["version"], compare["b"]["version"]) == (1, 2)


def test_rerunning_one_driver_makes_a_partial_version_that_copies_the_data_sheet_and_reruns_the_council(env, ai):
    for _ in range(5):  # the five members' first run
        ai.reply(COUNCIL, claude_result(council(SIX, verstappen=8)), once=True)
    ai.reply(COUNCIL, claude_result(council(SIX, verstappen=8.5)))  # the re-run scores him higher
    finish(ai)
    with ran(env, Race()) as (c, _):
        assert c.post("/runs/1/rerun", json={"driver": "nobody"}).status_code == 422
        assert c.post("/runs/1/rerun", json={}).status_code == 422
        before = by_driver(c)
        run = rerun(c, driver="verstappen")
        after = by_driver(c, run["id"])
        sheets = [ok(c.get(f"/runs/{i}/data-sheet")) for i in (1, run["id"])]
        data = ok(c.get(f"/runs/{run['id']}/data"))
    assert (run["version"], run["reason"], run["parent_run_id"]) == (2, "partial", 1)
    # shortcut: each member's one call scores every driver, so the whole council re-runs (ticket 10 narrows it); the data sheet is copied
    assert len(council_calls(ai)) == 10 and sheets[0] == sheets[1] and data
    assert {s["name"]: s["attempts"] for s in run["stages"]} == {"season_dossier": 1, "data_sheet": 0, "weekend_research": 0, "evidence": 0, "council": 1, "outlier_recheck": 1, "chair": 1, "story_editor": 1, "writer": 1, "checks": 1, "save": 1}
    assert after["verstappen"]["sessions"]["weekend"]["score"] == 8.5 and before["verstappen"]["sessions"]["weekend"]["score"] == 8
    assert {d: r for d, r in after.items() if d != "verstappen"} == {d: r for d, r in before.items() if d != "verstappen"}
    assert run["data_confidence"] == ok(c.get("/runs/1"))["data_confidence"]


def test_rerunning_after_the_framework_doc_changed_records_the_new_fingerprint_and_warns_the_run_mixes_two_versions(env, ai, tmp_path):
    finish(ai)
    config = env[0]
    with ran(env, Race()) as (c, _):
        doc = tmp_path / "framework.md"
        doc.write_text(config.doc_path.read_text(encoding="utf-8") + "\nA new note.\n", encoding="utf-8")
        config.doc_path = doc
        run = rerun(c, step="council")
        first = ok(c.get("/runs/1"))
    assert run["doc_sha256"] != first["doc_sha256"] and run["numbers_sha256"] == first["numbers_sha256"]
    assert "mixes two framework versions" in run["warning"] and first["warning"] is None
    assert len(council_calls(ai)) == 10
