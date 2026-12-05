"""Pipeline API seam: lean scoring (.scratch/lean-pipeline/spec.md, Phase 1) on the shipped numbers and roles files.

The shared `env` runs the older design (five members, debate and Judge on); `lean` points it back at the repo's own files.
"""

import pytest
import yaml
from fastapi.testclient import TestClient

from f1pipeline import chair, roles
from f1pipeline.app import create_app
from tests.fakes.ai_cli import CHAIR, CHAIR_DRIVERS, CHAIR_ROUND, COUNCIL, JUDGE, RECHECK, SIX, claude_result, council, member, only, subset
from tests.test_calendar_api import REPO, env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_council import sprint
from tests.test_feedback import NOTE, VER, give
from tests.test_review_actions import rerun
from tests.test_runs_api import ok
from tests.test_staged_run import agent_input, ai, by_driver, council_calls, finish, stages  # noqa: F401 (ai is a fixture)

TRIO = ["analyst", "bias_auditor", "fan"]


@pytest.fixture
def lean(env):
    env[0].numbers_path = REPO / "framework.yaml"
    return env


def settings(config, tmp_path, **council_settings):
    numbers = yaml.safe_load((REPO / "framework.yaml").read_text(encoding="utf-8"))
    numbers["council"].update(council_settings)
    config.numbers_path = tmp_path / "lean.yaml"
    config.numbers_path.write_text(yaml.safe_dump(numbers), encoding="utf-8")


def asked(calls, marker):
    return [c for c in calls if marker in c["stdin"]]


def test_three_members_and_a_sonnet_chair_score_the_round_with_no_recheck_or_judge(lean, ai, monkeypatch):
    monkeypatch.setattr(chair, "CHAIR_DRIVERS", 2)  # the six-driver grid in three Chair calls, one a team
    ai.reply(member("fan"), claude_result(council(SIX, verstappen=9.5)))  # a spread the debate would argue out
    finish(ai)
    with ran(lean, Race()) as (c, _):
        b = by_driver(c)["verstappen"]["sessions"]["weekend"]["breakdown"]
        run = ok(c.get("/runs/1"))
        calls = ok(c.get("/llm/calls?run_id=1"))["calls"]
    assert sorted(b["council"]) == TRIO and b["rechecks"] == {} and (b["median"], b["max"]) == (6.5, 9.5)
    assert len(council_calls(ai)) == 3 and not asked(ai.calls, RECHECK) and not asked(ai.calls, JUDGE)
    assert all(s["status"] == "succeeded" for s in run["stages"])
    made = asked(ai.calls, CHAIR)
    assert {x["argv"][x["argv"].index("--model") + 1] for x in made} == {"sonnet"}
    for x in asked(ai.calls, CHAIR_DRIVERS):
        q = agent_input(x)
        assert len(q["drivers"]) == 2 and set(q["council"]["reasoning"]) == set(q["drivers"])
        assert {(r["kind"], r["subject"]) for r in q["council"]["scores"]} == {("driver", d) for d in q["drivers"]}
        assert {g["kind"] for g in q["guards"]} <= {"driver"}
    [whole] = [agent_input(x) for x in asked(ai.calls, CHAIR_ROUND)]
    assert {r["kind"] for r in whole["council"]["scores"]} == {"team", "race"} and not set(whole["council"]["reasoning"]) & set(SIX)
    assert {g["kind"] for g in whole["guards"]} <= {"team", "race"}
    assert all('\n "' not in x["stdin"].split("\nInput:\n", 1)[1] for x in ai.calls if "\nInput:\n" in x["stdin"])  # compact
    # what made the score, recorded with the roles; what it cost, per stage and in total
    used = run["roles"]["council_member"]
    assert (used["members"], used["debate"], used["judge"]) == (TRIO, False, False)
    spent = {s["name"]: s["cost_usd"] for s in run["stages"]}
    assert spent["council"] == pytest.approx(3 * 0.0012) and spent["chair"] == pytest.approx(len(made) * 0.0012) and spent["save"] is None
    assert run["cost_usd"] == pytest.approx(sum(x["cost_usd"] or 0 for x in calls))


def test_every_claude_role_asks_for_the_five_minute_cache():
    assert all(r["env"].get("FORCE_PROMPT_CACHING_5M") == "1" for r in roles.load().values() if r["command"][0] == "claude")


@pytest.mark.parametrize("failing, status", [(["fan"], "needs_review"), (["fan", "analyst"], "failed")])
def test_a_run_survives_one_failed_member_but_not_two(lean, ai, failing, status):
    for m in failing * 2:  # a crashed call is tried twice before its member is dropped
        ai.reply(member(m), "", exit_code=1, stderr="the CLI crashed", once=True)
    finish(ai)

    seen = []

    def stopped(c, run):
        assert run["status"] == "failed" and "only 1 of 3 council members" in run["error"]
        seen.append(run)
        ok(c.post("/runs/1/resume"))

    with ran(lean, Race(), stopped=stopped if status == "failed" else None) as (c, _):
        assert ok(c.get("/runs/1"))["status"] == "needs_review"
    assert bool(seen) == (status == "failed")


def test_group_sizes_are_settings_and_a_sprint_weekend_has_its_own(lean, ai, tmp_path):
    settings(lean[0], tmp_path, group_max=2, sprint_group_max=4)
    ai.reply(COUNCIL, claude_result(council(SIX, sprint=True)))
    finish(ai)
    with ran(lean, Race(season=2021), sprint(2021, list(SIX), {d: i + 1 for i, d in enumerate(SIX)})):
        pass
    assert sorted(len(agent_input(x)["drivers"]) for x in asked(council_calls(ai), member("analyst"))) == [2, 4]


def test_the_shipped_groups_are_eight_drivers_and_six_on_a_sprint_weekend():
    c = yaml.safe_load((REPO / "framework.yaml").read_text(encoding="utf-8"))["council"]
    assert (c["members"], c["group_max"], c["sprint_group_max"], c["min_members"], c["debate"], c["judge"]) == (TRIO, 8, 6, 2, False, False)


def test_a_run_made_by_the_old_design_reruns_a_stage_and_one_driver_without_debate_or_judge(env, ai):
    ai.reply(only("verstappen"), claude_result(subset(["verstappen"], verstappen=8)))
    ai.reply(COUNCIL, claude_result(council(SIX, verstappen=9, perez=7)))
    finish(ai)
    with ran(env, Race()) as (c, _):  # the old design: five members, debate and Judge
        env[0].numbers_path = REPO / "framework.yaml"
        first = len(ai.calls)
        part = rerun(c, step="chair")
        again = ai.calls[first:]
        assert not council_calls(ai)[5:] and not asked(again, RECHECK) and not asked(again, JUDGE)
        assert stages(part)["chair"]["attempts"] == 1
        first = len(ai.calls)
        run = give(c, part["id"], **VER, text=NOTE)
        compare = ok(c.get(f"/runs/compare?a={part['id']}&b={run['id']}"))
        again = ai.calls[first:]
    assert len(asked(again, COUNCIL)) == 3 and not asked(again, RECHECK) and not asked(again, JUDGE)
    assert [agent_input(x)["drivers"] for x in asked(again, CHAIR)] == [["verstappen"]]
    assert {r["subject"] for r in compare["rows"] if r["changed"]} == {"verstappen"}


def test_settings_warn_again_when_the_numbers_file_changes_after_it_was_confirmed(lean, tmp_path):
    with TestClient(create_app(lean[0])) as c:
        assert ok(c.post("/settings/framework/confirm"))["warning"] is None
        settings(lean[0], tmp_path, group_max=7)
        assert "framework changed" in ok(c.get("/settings/framework"))["warning"]
        assert ok(c.post("/settings/framework/confirm"))["warning"] is None
