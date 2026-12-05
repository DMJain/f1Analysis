"""Pipeline API seam: the Writer and the checks (spec: Writer, Checks; stories 64-72; framework §12; ADR 0004), end to end
through the run API with the fake AI CLI.

The Writer turns the Chair's verdicts into the race story, the video script and the article; code builds the evidence file
and checks every number in everything the Chair and the Writer wrote against the data sheet. A wrong figure goes back once
to whoever wrote it; one still wrong is removed or marked unverified, and the round still reaches review. Cases follow
calibration/verdicts.md (tests/fixtures/verdict_facts.json): 2010 Bahrain's margin was about 5.5 s, not 8 s.
"""

from f1pipeline import checks
from tests.fakes.ai_cli import CHAIR_DRIVERS, CHAIR_ROUND, FIX, SIX, WRITER, WRITER_ARTICLE, WRITER_STORY, chair_drivers, chair_round
from tests.fakes.ai_cli import CRITIC, EDITOR, RESEARCH, brief, claude_result, critique, fix, research, story
from f1pipeline import story_editor, writer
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
    assert [s["name"] for s in run["stages"]][-5:] == ["chair", "story_editor", "writer", "checks", "save"]
    assert w["story"] == race["story"] == "Verstappen took it from the front."
    assert w["article"].startswith("## The race")
    assert "Verstappen in a class of his own" in md and "Verstappen took it from the front." in md
    lines = [md.index(f"{d.upper()}-LINE") for d in SIX]
    assert lines == sorted(lines)  # finishing order
    assert "v1 (draft)" in md and w["script"] in md
    calls = [x for x in ai.calls if WRITER in x["stdin"]]
    assert len(calls) == 3 and sum(WRITER_ARTICLE in x["stdin"] for x in calls) == 1  # story, article, shorts
    assert "## Short 1: Heartbreak" in md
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


def test_the_owner_edits_the_script_and_article_in_place_even_when_published_and_the_export_uses_the_edit(env, ai):
    finish(ai)
    edit = lambda c, field, value: ok(c.post("/runs/1/actions", json={"kind": "race", "subject": "race", "session": "race", "action": "edit",
                                                                      "field": field, "value": value}))
    with ran(env, Race()) as (c, _):
        ok(c.post("/runs/1/publish", json={"confirm": True}))
        assert edit(c, "article", "My own article.") == {"run_id": 1}  # no new version: the site doesn't show it
        edit(c, "script", "# My script\r\nline")
        w = writing(c)
        md = open(ok(c.post("/runs/1/script"))["path"], encoding="utf-8").read()
        assert (w["article"], w["script"]) == ("My own article.", "# My script\nline")
        assert md.startswith("# My script\nline")


def test_a_removed_last_sentence_leaves_the_paragraph_break_so_the_next_heading_stays_a_heading():
    class Wrong:
        def wrong(self, sentence, about):
            return [{"figure": "lap 99"}] if "lap 99" in sentence else []

    text, _ = checks._strip(Wrong(), "## One\n\nGood. Out on lap 99.\n\n## Two\n\nFine.", frozenset())
    assert text == "## One\n\nGood.\n\n## Two\n\nFine."


def test_a_pit_word_judges_only_its_own_clauses_laps_and_stop_medians_and_negative_gaps_are_known():
    stop = lambda d, lap, s: {"subject": d, "kind": "pit_stop", "value": {"lap": lap, "duration_s": s}}
    sheet = {"drivers": {"webber": {"name": "Mark Webber", "team": "red_bull"}, "alonso": {"name": "Fernando Alonso", "team": "ferrari"}},
             "facts": [stop("webber", 16, 25.0), stop("alonso", 17, 23.0),
                       {"subject": "webber", "kind": "teammate_gap", "value": {"race_pace_s": -0.045}},
                       {"subject": "race", "kind": "race_laps", "value": {"laps": 49}}]}
    known = checks.Known(sheet, 10)
    wrong = lambda text: [b["figure"] for b in known.wrong(text, frozenset())]
    assert wrong("Webber smoked on lap 1, and later his stop was slow.") == []
    assert wrong("Webber stopped on lap 28.") == ["lap 28"]
    assert wrong("Webber had a failure that stopped him on lap 28.") == []
    assert wrong("Red Bull's median stop of 25.0 s lost 1.0 s to the field median of 24.0 s.") == []
    assert wrong("Webber was 0.045 s a lap clear.") == []


def test_the_critiques_notes_get_that_part_rewritten_and_the_script_groups_scores_by_storyline(env, ai):
    ai.reply(EDITOR, claude_result(brief(drivers=["verstappen", "perez"], title="Red Bull alone", others=[("leclerc", "Quiet.")])))
    ai.reply(CRITIC, claude_result(critique(story=["Open on the pass."])))
    ai.reply('"Open on the pass."', claude_result(story(text="Rewritten around the pass.", drivers={"verstappen": "TOLD-ALREADY", "leclerc": "QUIET-LINE"})))
    finish(ai)
    with ran(env, Race()) as (c, _):
        w = writing(c)
    assert w["story"] == "Rewritten around the pass."
    assert len([x for x in ai.calls if WRITER in x["stdin"]]) == 4  # three drafts, one rewrite
    md = w["script"]
    assert md.index("### Red Bull alone") < md.index("## Everyone else") < md.index("QUIET-LINE")
    assert "TOLD-ALREADY" not in md and "- **" not in md.split("### Red Bull alone")[1].split("## Everyone else")[0]  # on screen, not spoken


def test_the_brief_has_each_driver_once_and_at_most_five_storylines():
    answer = {"storylines": [{"drivers": ["a", "b"]}, {"drivers": ["b"]}] + [{"drivers": []}] * 5, "others": [{"driver": "a", "sentence": "x"}]}
    got = story_editor.brief(answer, ["a", "b", "c"])
    assert [s["drivers"] for s in got["storylines"]] == [["a", "b"], [], [], [], []]
    assert got["others"] == [{"driver": "c", "sentence": ""}]


def test_stakes_say_where_a_driver_stood_and_finished_and_an_unfinished_season_has_no_end():
    class Jolpica:
        def get_json(self, url, tag=None):
            kind = "Driver" if "driverstandings" in url else "Constructor"
            ids = ("a", "b") if kind == "Driver" else ("t", "u")
            points = (25, 18) if "/2021/5/" in url else (400, 396)
            rows = [{kind: {f"{kind.lower()}Id": i}, "points": str(p)} for i, p in zip(ids, points)]
            return {"MRData": {"total": "2", "StandingsTable": {"StandingsLists": [{"round": "22", f"{kind}Standings": rows}]}}}

    sheet = {"drivers": {"a": {"name": "Ann", "team": "t"}, "b": {"name": "Bo", "team": "u"}}}
    over = story_editor.stakes(Jolpica(), 2021, 5, 22, sheet)
    assert over[0]["value"]["margin_points"] == 7 and over[0]["value"]["final_margin_points"] == 4
    assert "At the end of 2021, Ann was P1 on 400 points, 4 points ahead of Bo" in over[0]["value"]["statement"]
    running = story_editor.stakes(Jolpica(), 2021, 5, 23, sheet)
    assert "final_position" not in running[0]["value"] and writer.ID.fullmatch(running[0]["id"])
