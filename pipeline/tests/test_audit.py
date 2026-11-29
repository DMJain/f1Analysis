"""Pipeline API seam: the Auditor, the one fix pass and the Audit tab (spec: Agents, Auditor; Workflow steps 12-14).

Each test records a race (test_compute.Race), records agent replies on the fake AI CLI (the Auditor's first look matches
"audit:draft", its re-check after the fix pass "audit:recheck"), runs the round and reads GET /runs/{id}/audit.
"""

from tests.fakes.ai_cli import AUDITOR, JUDGE, WRITER, claude_result, judgment
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_driver_ratings import agent_input, ai, by_driver, finish, judge_for  # noqa: F401 (ai is a fixture)
from tests.test_runs_api import ok


def issue(agent, subject, field, control="name_swap", problem="the note leans on reputation, not the data"):
    return {"agent": agent, "subject": subject, "field": field, "control": control, "problem": problem, "cites": [f"items.0.{field}"]}


def audits(ai, look, *issues):
    ai.reply(f'"rated": "audit:{look}"', claude_result({"issues": list(issues)}))


def calls(ai, text):
    return [c for c in ai.calls if text in c["stdin"]]


def chip(c, race):
    [r] = [r for r in ok(c.get(f"/calendar/{race.season}"))["rounds"] if r["round"] == race.rnd]
    return r["run"]


def test_an_issue_re_runs_the_flagged_judge_once_with_the_issue_and_redoes_its_score_and_writing(env, ai):
    flagged = issue("driver_judge", "verstappen:race", "judgment.categories.racecraft.note")
    ai.reply('"audit_issues"', claude_result(judgment()))  # the fixed judgment: racecraft no longer counted
    judge_for(ai, "verstappen:race", judgment(racecraft=1))
    audits(ai, "draft", flagged)
    audits(ai, "recheck")
    finish(ai)
    race = Race()
    with ran(env, race) as (c, _):
        drivers = by_driver(c)
        audit = ok(c.get("/runs/1/audit"))
        run = chip(c, race)
    [first, recheck] = calls(ai, AUDITOR)
    draft = agent_input(first)
    assert {(i["agent"], i["subject"]) for i in draft["items"]} >= {
        ("driver_judge", "verstappen:race"), ("writer", "verstappen"), ("team_judge", "team:red_bull"), ("race_judge", "race"), ("writer", "race")}
    assert "Name-swap test" in first["stdin"]  # §10.1 pulled from the doc
    fixed = [x for x in calls(ai, JUDGE) if agent_input(x)["rated"] == "verstappen:race"]
    assert len(fixed) == 2 and agent_input(fixed[1])["audit_issues"] == [flagged]
    assert len([x for x in calls(ai, JUDGE) if agent_input(x)["rated"] == "perez:race"]) == 1  # not flagged, not re-run
    assert len([x for x in calls(ai, WRITER) if agent_input(x)["rated"] == "verstappen"]) == 2  # its writing is redone
    assert drivers["verstappen"]["sessions"]["race"]["score"] == 7.5  # expected win 7.5, the racecraft 1 is gone
    assert agent_input(recheck)["previous_issues"] == [flagged]
    assert [(i["subject"], i["status"]) for i in audit["issues"]] == [("verstappen:race", "resolved")]
    assert audit["open"] == 0 and run["status"] == "needs_review" and run["audit_open"] == 0


def test_issues_still_open_after_the_fix_pass_and_new_ones_are_shown_open_with_no_second_fix_pass(env, ai):
    stuck = issue("writer", "verstappen", "race.one_liner", "sentiment_as_evidence", "kudos is sentiment, not evidence")
    new = issue("team_judge", "team:red_bull", "judgment.categories.driver_management.note", "teammates_side_by_side", "equal machinery not confirmed")
    audits(ai, "draft", stuck)
    audits(ai, "recheck", stuck, new)
    finish(ai)
    race = Race()
    with ran(env, race) as (c, _):
        audit = ok(c.get("/runs/1/audit"))
        run = chip(c, race)
    assert len(calls(ai, AUDITOR)) == 2  # no loop after the re-check
    assert len([x for x in calls(ai, "You are the Team judge") if agent_input(x)["rated"] == "team:red_bull"]) == 1  # the new issue isn't fixed
    assert [(i["agent"], i["status"], i["new"]) for i in audit["issues"]] == [("writer", "open", False), ("team_judge", "open", True)]
    assert audit["open"] == 2 and run["audit_open"] == 2


def test_no_issues_skips_the_fix_pass_and_low_confidence_items_are_listed(env, ai):
    judge_for(ai, "perez:race", {**judgment(), "research_requests": ["was the floor damaged?"]})  # asks every time: stays low confidence
    finish(ai)
    with ran(env, Race()) as (c, _):
        audit = ok(c.get("/runs/1/audit"))
    assert len(calls(ai, AUDITOR)) == 1 and not calls(ai, '"audit_issues"')
    assert audit["issues"] == [] and audit["open"] == 0
    assert {(x["subject"], x["session"]) for x in audit["low_confidence"]} >= {("perez", "race"), ("perez", "weekend")}
