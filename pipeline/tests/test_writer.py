"""Pipeline API seam: the Writer and the checks (spec: Writer, Checks; stories 64-72; framework §12; ADR 0004), end to end
through the run API with the fake AI CLI.

The Writer turns the Chair's verdicts into the race story, the video script and the article; code builds the evidence file
and checks every number in everything the Chair and the Writer wrote against the data sheet. A wrong figure goes back once
to whoever wrote it; one still wrong is removed or marked unverified, and the round still reaches review. Cases follow
calibration/verdicts.md (tests/fixtures/verdict_facts.json): 2010 Bahrain's margin was about 5.5 s, not 8 s.
"""

from tests.fakes.ai_cli import CHAIR_DRIVERS, CHAIR_ROUND, FIX, SIX, WRITER, WRITER_ARTICLE, WRITER_STORY, chair_drivers, chair_round
from tests.fakes.ai_cli import RESEARCH, claude_result, fix, research, story
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_runs_api import ok
from tests.test_staged_run import agent_input, ai, budgets, by_driver, finish, stages  # noqa: F401 (ai is a fixture)


def margin(gap=5.5) -> Race:
    """The default race (finish: verstappen, perez, leclerc, sainz, albon, sargeant) with Verstappen winning by `gap` s."""
    race = Race()
    race.times["perez"] = [100.0 + gap] + [90.0] * (race.laps - 1)  # Verstappen: 100 + 11 x 90
    return race


def writing(c, run_id=1):
    return ok(c.get(f"/runs/{run_id}/writing"))


def fixes(ai):
    return [c for c in ai.calls if FIX in c["stdin"]]


def test_the_writer_writes_the_story_script_and_article_and_the_script_has_the_headline_and_drivers_in_finishing_order(env, ai):
    ai.reply(CHAIR_ROUND, claude_result(chair_round(headline="Verstappen in a class of his own")))
    ai.reply(WRITER_STORY, claude_result(story(text="Verstappen took it from the front.", drivers={d: f"{d.upper()}-LINE" for d in SIX})))
    finish(ai)
    with ran(env, Race()) as (c, _):
        run = ok(c.get("/runs/1"))
        w = writing(c)
        race = ok(c.get("/runs/1/race"))
        md = open(ok(c.post("/runs/1/script"))["path"], encoding="utf-8").read()
    assert [s["name"] for s in run["stages"]][-4:] == ["chair", "writer", "checks", "save"]
    assert w["story"] == race["story"] == "Verstappen took it from the front."
    assert w["article"].startswith("## The race")
    assert "Verstappen in a class of his own" in md and "Verstappen took it from the front." in md
    lines = [md.index(f"{d.upper()}-LINE") for d in SIX]
    assert lines == sorted(lines)  # finishing order
    assert "v1 (draft)" in md and w["script"] in md
    calls = [x for x in ai.calls if WRITER in x["stdin"]]
    assert sorted(WRITER_ARTICLE in x["stdin"] for x in calls) == [False, True]  # the story and the article: two calls
    assert all(x["cwd"] == str(env[0].data_dir / "runs" / "1") for x in calls)  # in the round folder, file tools only


def test_won_by_8_seconds_where_the_sheet_says_5_5_goes_back_to_the_writer_and_the_corrected_figure_is_kept(env, ai):
    ai.reply(WRITER_STORY, claude_result(story(text="Verstappen won by 8 seconds. Perez never got close.")))
    ai.reply(FIX, claude_result(fix(("story", "Verstappen won by 5.5 seconds. Perez never got close."))))
    finish(ai)
    with ran(env, margin(5.5)) as (c, _):
        w = writing(c)
        run = ok(c.get("/runs/1"))
    assert run["status"] == "needs_review"
    assert w["story"] == "Verstappen won by 5.5 seconds. Perez never got close." and "won by 5.5 seconds" in w["script"]
    asked = agent_input(fixes(ai)[0])["problems"]
    assert [(p["path"], [f["figure"] for f in p["figures"]]) for p in asked] == [("story", ["8 seconds"])]
    assert [(f["owner"], f["path"], f["figure"], f["outcome"]) for f in w["numbers"]["flagged"]] == [("writer", "story", "8 seconds", "corrected")]
    assert all(x["cwd"] == str(env[0].data_dir / "runs" / "1") for x in fixes(ai))


def test_a_wrong_lap_that_stays_wrong_after_the_retry_is_stripped_and_logged_and_the_round_still_reaches_review(env, ai):
    # the 2010 Bahrain lesson (verdict_facts 2010-1-01): "around lap 28" when the failure began on lap 33 or 34. Here the race has 12 laps.
    why = {"perez": {"weekend": "Perez lost his rear tyres on lap 40. The car still carried him home behind his teammate (D001)."},
           "sainz": {"weekend": "Sainz gave the place away on lap 31."}}
    ai.reply(CHAIR_DRIVERS, claude_result(chair_drivers(why=why)))
    finish(ai)  # the default correction changes nothing
    with ran(env, Race()) as (c, _):
        run = ok(c.get("/runs/1"))
        w = writing(c)
        drivers = by_driver(c)
        verdicts = ok(c.get("/runs/1/verdicts"))
    assert run["status"] == "needs_review"
    assert drivers["perez"]["one_liner"] == "The car still carried him home behind his teammate (D001)."  # the wrong sentence is gone
    assert drivers["sainz"]["one_liner"] == "Sainz gave the place away on lap 31 [unverified]."  # nothing would be left: marked instead
    problems = agent_input(fixes(ai)[0])["problems"]
    assert len(fixes(ai)) == 1 and {f["figure"] for p in problems for f in p["figures"]} == {"lap 40", "lap 31"}  # one call to the Chair
    assert sorted((f["owner"], f["figure"], f["outcome"]) for f in w["numbers"]["flagged"]) == [
        ("chair", "lap 31", "unverified"), ("chair", "lap 40", "removed")]
    assert all("laps run to 12" in f["reason"] for f in w["numbers"]["flagged"])
    assert verdicts["headline"] == "Verstappen in a class of his own"


def test_a_robbed_in_a_verdict_is_flagged_for_the_owner_and_left_in(env, ai):
    text = "Leclerc was robbed of a podium by his own pit wall (D001)."
    ai.reply(CHAIR_DRIVERS, claude_result(chair_drivers(why={"leclerc": {"race": text}})))
    finish(ai)
    with ran(env, Race()) as (c, _):
        w = writing(c)
        leclerc = by_driver(c)["leclerc"]["sessions"]["race"]
    assert leclerc["one_liner"] == text
    assert [(f["owner"], f["word"], f["text"]) for f in w["wording"]] == [("chair", "robbed", text)]
    assert w["wording"][0]["path"].startswith("scores/")


def test_the_evidence_file_lists_each_claim_with_its_fact_or_its_source_url(env, ai):
    url = "https://www.formula1.com/en/latest/article/race-report.html"
    found = {"statement": "Red Bull brought a new floor.", "kind": "claim", "tier": 1, "urls": [url], "subject": "red_bull", "date": "2018-04-08"}
    ai.reply(RESEARCH, claude_result(research(claims=[found])))
    ai.reply(CHAIR_DRIVERS, claude_result(chair_drivers(why={"verstappen": {"weekend": "The new floor made the difference (W001)."}},
                                                        facts={"verstappen": ["D001"]})))
    finish(ai)
    with ran(env, Race(), pages=[url]) as (c, _):
        claims = writing(c)["evidence_file"]
    mine = next(x for x in claims if x["claim"] == "The new floor made the difference (W001).")
    assert mine["by"] == "chair" and [s["id"] for s in mine["sources"]] == ["D001", "W001"]
    assert mine["sources"][0]["kind"] == "classification" and mine["sources"][1]["urls"] == [url]
    assert any(x["by"].startswith("council:") for x in claims)  # the members' evidence points, with their IDs resolved


def test_about_6_seconds_where_the_sheet_says_5_5_is_within_the_stated_rounding_and_accepted(env, ai):
    ai.reply(WRITER_STORY, claude_result(story(text="Verstappen won by about 6 seconds, and 1:30.0 laps were his rhythm.")))
    finish(ai)
    with ran(env, margin(5.5)) as (c, _):
        w = writing(c)
    assert w["story"] == "Verstappen won by about 6 seconds, and 1:30.0 laps were his rhythm."
    assert w["numbers"]["flagged"] == [] and w["numbers"]["checked"] >= 2 and w["wording"] == [] and fixes(ai) == []  # (the Chair's Benchmark laps count too)


def test_a_correction_call_that_hangs_past_the_checks_budget_leaves_the_code_only_fix_and_the_round_still_reaches_review(env, ai, tmp_path):
    budgets(env[0], tmp_path, checks=3)
    ai.reply(WRITER_STORY, claude_result(story(text="Verstappen won by 8 seconds. Perez never got close.")))
    ai.reply(FIX, claude_result(fix(("story", "Verstappen won by 5.5 seconds. Perez never got close."))), delay=60)
    finish(ai)
    with ran(env, margin(5.5)) as (c, _):
        run = ok(c.get("/runs/1"))
        w = writing(c)
    assert run["status"] == "needs_review" and stages(run)["checks"]["attempts"] == 1
    assert w["story"] == "Perez never got close."  # the wrong sentence removed by code, the hung correction ignored
    assert [(f["figure"], f["outcome"]) for f in w["numbers"]["flagged"]] == [("8 seconds", "removed")]
    assert [x["owner"] for x in w["numbers"]["log"]] == ["writer"] and "budget" in w["numbers"]["log"][0]["reason"]


def test_a_drivers_car_potential_position_is_checked_against_their_teams_car_potential(env, ai):
    # live 2010 Bahrain: "One-lap P5-6, long-run P1-2" for Hamilton was left unverified, as the ranges belong to McLaren's fact
    reply = chair_drivers()
    for d in reply["drivers"]:
        if d["driver"] == "sargeant":
            d["car_potential"] = "A P5 car on one lap (D001)."  # Williams: one-lap positions 5-6 (tests.test_data_sheet)
    ai.reply(CHAIR_DRIVERS, claude_result(reply))
    finish(ai)
    with ran(env, Race()) as (c, _):
        w = writing(c)
    assert [f for f in w["numbers"]["flagged"] if f["path"] == "drivers/sargeant/car_potential"] == []
