"""Pipeline API seam: the Chair and the round's verdicts (spec: Chair; stories 46-63, 77; framework §3, §7, §8, §9; ADR
0004), end to end through the run API with the fake AI CLI.

The Chair reads the council's work (members anonymised), writes every score's final score and "why", the paragraphs, the
team and race verdicts, stewarding, the Benchmark, three things a casual viewer missed and the headline. Code holds its
scores inside the council's range.
"""

import json

from tests.fakes.ai_cli import CHAIR, CHAIR_DRIVERS, CHAIR_ROUND, MEMBERS, SIX, chair_drivers, chair_round, claude_result, council, member
from tests.fakes.ai_cli import RESEARCH, research
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_runs_api import ok
from tests.test_staged_run import agent_input, ai, by_driver, finish  # noqa: F401 (ai is a fixture)


def scores(ai, by_member: dict, **kw):
    """One reply per member: by_member = {member: {driver: score}}."""
    for m in MEMBERS:
        ai.reply(member(m), claude_result(council(SIX, **kw, **by_member.get(m, {}))))


def weekend(drivers, d):
    return drivers[d]["sessions"]["weekend"]


def chair_calls(ai):
    return [c for c in ai.calls if CHAIR in c["stdin"]]


def test_a_chair_score_a_point_above_the_councils_maximum_is_clamped_to_the_bound_and_flagged(env, ai):
    scores(ai, {"analyst": {"verstappen": 7}, "racer": {"verstappen": 7.5}, "engineer": {"verstappen": 7.5}, "fan": {"verstappen": 8},
                "bias_auditor": {"verstappen": 8}})
    ai.reply(CHAIR_DRIVERS, claude_result(chair_drivers(verstappen={"weekend": 9.5}, sainz={"weekend": 7.5},
                                                        facts={"verstappen": ["D001"]})))
    finish(ai)
    with ran(env, Race()) as (c, _):
        drivers = by_driver(c)
        run = ok(c.get("/runs/1"))
    assert [s["name"] for s in run["stages"]][-6:] == ["outlier_recheck", "chair", "story_editor", "writer", "checks", "save"]
    v = weekend(drivers, "verstappen")
    assert v["score"] == 9  # a fact ID lets it go a point beyond the council's 7-8, no further
    assert "clamped" in v["breakdown"]["bound"] and v["breakdown"]["chair_score"] == 9.5
    assert v["breakdown"]["median"] == 7.5 and v["breakdown"]["council"]["fan"] == 8  # the council's detail is kept
    s = weekend(drivers, "sainz")
    assert s["score"] == 6.5 and "fact ID" in s["breakdown"]["bound"]  # beyond the range with no fact ID: back to the range
    p = weekend(drivers, "perez")
    assert p["score"] == 6.5 and p["breakdown"]["bound"] is None  # the Chair gave no score: the median stands


def test_a_score_moved_within_the_councils_range_with_a_fact_id_is_accepted(env, ai):
    scores(ai, {"analyst": {"perez": 6}, "racer": {"perez": 6.5}, "engineer": {"perez": 7}, "fan": {"perez": 7}, "bias_auditor": {"perez": 7.5}})
    ai.reply(CHAIR_DRIVERS, claude_result(chair_drivers(perez={"weekend": 6}, facts={"perez": ["D002"]})))
    finish(ai)
    with ran(env, Race()) as (c, _):
        p = weekend(by_driver(c), "perez")
    assert (p["score"], p["breakdown"]["median"], p["breakdown"]["bound"], p["breakdown"]["fact_ids"]) == (6, 7, None, ["D002"])


def test_the_chair_reads_the_council_anonymised_and_writes_every_why_paragraph_and_the_team_and_race_verdicts(env, ai):
    scores(ai, {"analyst": {"teams": {"ferrari": 7}}})
    ai.reply(CHAIR_ROUND, claude_result(chair_round(teams={"ferrari": 7}, why={"ferrari": "Ferrari's pit wall got both cars out ahead of Williams (D001)."})))
    finish(ai)
    with ran(env, Race()) as (c, _):
        v = by_driver(c)["verstappen"]
        teams = {t["team"]: t for t in ok(c.get("/runs/1/teams"))["teams"]}
        race = ok(c.get("/runs/1/race"))
    assert v["one_liner"] == "Verstappen did what the car allowed (D001)." and v["paragraph"].startswith("Verstappen had a quiet weekend.")
    assert v["sessions"]["weekend"]["breakdown"]["why_from"] == "chair"
    f = teams["ferrari"]
    assert (f["score"], f["one_liner"]) == (7, "Ferrari's pit wall got both cars out ahead of Williams (D001).") and f["paragraph"]
    assert race["one_liner"] == "A processional race decided by car pace at the front (D001)."
    calls = chair_calls(ai)
    assert sorted("teams" in agent_input(x) for x in calls) == [False, True]  # the drivers and the round: two calls
    folder = env[0].data_dir / "runs" / "1"
    assert all(x["cwd"] == str(folder) for x in calls)
    for x in calls:
        assert not any(m in x["stdin"] for m in ("analyst", "bias_auditor", "Bias auditor", "Engineer"))
    review = json.loads((folder / "council_review.json").read_text(encoding="utf-8"))
    assert review["members"] == ["Member A", "Member B", "Member C", "Member D", "Member E"]
    assert "analyst" not in json.dumps(review) and review["scores"][0]["scores"] == {f"Member {x}": 6.5 for x in "ABCDE"}
    assert set(review["reasoning"]["verstappen"]) == set(review["members"])


def test_the_chair_runs_on_sonnet_by_default(env, ai):
    finish(ai)
    with ran(env, Race()):
        pass
    assert {x["argv"][x["argv"].index("--model") + 1] for x in chair_calls(ai)} == {"sonnet"}


def test_switching_the_chair_role_to_haiku_needs_nothing_else(env, ai, tmp_path):
    from tests.test_ai_roles import write_roles
    finish(ai)
    write_roles(env[0], tmp_path, chair={"model": "haiku"})
    with ran(env, Race()) as (c, _):
        run = ok(c.get("/runs/1"))
        v = weekend(by_driver(c), "verstappen")
    assert run["status"] == "needs_review" and run["roles"]["chair"]["model"] == "haiku"
    assert {x["argv"][x["argv"].index("--model") + 1] for x in chair_calls(ai)} == {"haiku"}
    assert v["score"] == 8 and v["one_liner"] == "Verstappen did what the car allowed (D001)."  # 6.5 held up by the clean-winner guard


def test_a_why_that_restates_the_result_is_sent_back_once_and_one_still_restating_is_flagged(env, ai):
    ai.reply(CHAIR_DRIVERS, claude_result(chair_drivers(why={"verstappen": {"weekend": "Started 1st, finished 1st (D004)."},
                                                             "sainz": {"race": "Sainz went from P4 to P4."}})), once=True)
    ai.reply(CHAIR_DRIVERS, claude_result(chair_drivers(why={"sainz": {"race": "Sainz went from P4 to P4."}})), once=True)
    finish(ai)
    with ran(env, Race()) as (c, _):
        drivers = by_driver(c)
        verdicts = ok(c.get("/runs/1/verdicts"))
    calls = [x for x in ai.calls if CHAIR_DRIVERS in x["stdin"]]
    assert len(calls) == 2
    rejected = " ".join(agent_input(calls[1])["rejected"])
    assert "verstappen weekend" in rejected and "sainz race" in rejected
    assert drivers["verstappen"]["one_liner"] == "Verstappen did what the car allowed (D001)."
    assert drivers["verstappen"]["sessions"]["weekend"]["breakdown"]["why_flag"] is None
    assert drivers["sainz"]["sessions"]["race"]["breakdown"]["why_flag"] == "restates the result"
    assert any("sainz race" in e["reason"] for e in verdicts["log"])


def test_the_headline_is_saved_with_the_run_and_in_the_season_dossier(env, ai):
    ai.reply(CHAIR_ROUND, claude_result(chair_round(headline="Verstappen's lights-to-flag clinic")))
    finish(ai)
    with ran(env, Race()) as (c, _):
        run = ok(c.get("/runs/1"))
        dossier = ok(c.get("/seasons/2018/dossier"))
        verdicts = ok(c.get("/runs/1/verdicts"))
    assert run["headline"] == verdicts["headline"] == "Verstappen's lights-to-flag clinic"
    assert [r["headline"] for r in dossier["rounds"]] == ["Verstappen's lights-to-flag clinic"]
    assert len(verdicts["benchmark"]) == 5 and len(verdicts["missed"]) == 3


FIA = "https://www.fia.com/documents/decision-2021-abu-dhabi"


def test_a_2021_abu_dhabi_shaped_round_flags_integrity_neutralises_both_drivers_and_keeps_later_findings_apart(env, ai):
    ruling = {"decision": "Race director let only the lapped cars between Verstappen and Leclerc unlap themselves", "session": "race",
              "lap": 11, "drivers": ["verstappen", "leclerc"], "urls": [FIA],
              "precedents": [{"case": "Eifel 2020: all lapped cars told to overtake", "date": "2020-10-11", "url": FIA + "-eifel"},
                             {"case": "Germany 2019: all lapped cars told to overtake", "date": "2019-07-28", "url": FIA + "-germany"}]}
    ai.reply(RESEARCH, claude_result(research(stewarding=[ruling])))
    flag = "A disputed race-control call decided the win: only some lapped cars were let through before the last-lap restart."
    verdict = {"decision": "R001", "verdict": "procedurally_inconsistent", "merits": "Both drivers raced cleanly on the restart.",
               "reasoning": "Allowed by the rules at the time, applied unlike past practice: every earlier case let all lapped cars through.",
               "deciding_call": True, "normal_procedure": "All lapped cars through and the race finishing under the safety car: Leclerc wins.",
               "neutralised": [{"driver": "verstappen", "positions": 1, "note": "the win the call gave him is not credited to his drive"},
                               {"driver": "leclerc", "positions": -1, "note": "the win the call took is not held against his drive"}],
               "learned_later": "An FIA review found the procedure misapplied; the rule was rewritten for the next season."}
    half = {**verdict, "neutralised": verdict["neutralised"][:1]}
    ai.reply(CHAIR_ROUND, claude_result(chair_round(stewarding=[half])), once=True)  # one driver left out and no integrity flag
    ai.reply(CHAIR_ROUND, claude_result(chair_round(race=8, integrity_flag=flag, stewarding=[verdict])), once=True)
    scores(ai, {"analyst": {"race": 8}})
    finish(ai)
    with ran(env, Race(season=2021)) as (c, _):  # race day 2021-04-10 in the test calendar
        run = ok(c.get("/runs/1"))
        verdicts = ok(c.get("/runs/1/verdicts"))
        race = ok(c.get("/runs/1/race"))
    rejected = " ".join(agent_input([x for x in ai.calls if CHAIR_ROUND in x["stdin"]][1])["rejected"])
    assert "leclerc" in rejected and "integrity_flag" in rejected
    assert run["integrity_flag"] == verdicts["integrity_flag"] == flag
    assert race["breakdown"]["integrity_flag"] == flag and race["score"] == 8  # the racing keeps its own score beside the flag
    [s] = verdicts["stewarding"]
    assert (s["decision"], s["verdict"], s["deciding_call"]) == ("R001", "procedurally_inconsistent", True)
    assert {n["driver"]: n["positions"] for n in s["neutralised"]} == {"verstappen": 1, "leclerc": -1}
    assert s["learned_later"].startswith("An FIA review") and "FIA review" not in s["reasoning"]
    assert [p["date"] for p in s["precedents"]] == ["2020-10-11", "2019-07-28"] and s["normal_procedure"]


def test_guards_hold_a_clean_win_and_one_two_up_and_the_slowest_failing_team_down():
    from f1pipeline.chair import _guarded, guards
    race = lambda pos, status="Finished": {"race": {"position": pos, "status": status}}
    grid = {"alonso": {"team": "ferrari", "name": "Fernando Alonso", **race(1)}, "massa": {"team": "ferrari", "name": "Felipe Massa", **race(2)},
            "vettel": {"team": "red_bull", "name": "Sebastian Vettel", **race(4)}, "webber": {"team": "red_bull", "name": "Mark Webber", **race(8)},
            "senna": {"team": "hrt", "name": "Bruno Senna", **race(None, "Overheating")}, "chandhok": {"team": "hrt", "name": "Karun Chandhok", **race(None, "Accident")}}
    cars = {"ferrari": {"long_run": {"positions": [3, 4]}}, "red_bull": {"long_run": {"positions": [1, 2]}}, "hrt": {"long_run": {"positions": [23, 24]}}}
    stops = {"by_team": {"ferrari": {"vs_field_s": -0.4}, "red_bull": {"vs_field_s": 0.1}, "hrt": {"vs_field_s": 9.2}}}
    research = {"incidents": [], "stewarding": []}
    found = guards({"grid": grid, "car_potential": cars, "pit_stops": stops}, research)
    assert _guarded(("team", "ferrari", "race"), 7.0, found)[0] == 8.5  # the case live 2010 Bahrain scored 7
    assert _guarded(("team", "hrt", "race"), 5.0, found)[0] == 4.5
    assert _guarded(("driver", "alonso", "weekend"), 7.5, found)[0] == 8
    # a fault in an incident lifts the winner's floor
    at_fault = guards({"grid": grid, "car_potential": cars, "pit_stops": stops},
                      {"incidents": [{"fault": [{"driver": "alonso", "percent": 60}]}], "stewarding": []})
    assert ("driver", "alonso", "weekend") not in at_fault and ("team", "ferrari", "race") not in at_fault
