"""Pipeline API seam: the five-member council and its aggregation (spec: Council output, Aggregation; stories 35-45, 52-55;
framework §1, §9, §9.1, §11; ADR 0004), end to end through the run API with the fake AI CLI.

Five members score the whole round blind to each other; code checks what it can, takes the median per score, keeps the
spread, and sends a member's outliers back for one blind re-check.
"""

import json

from tests.fakes.ai_cli import COUNCIL, MEMBERS, RECHECK, SIX, claude_result, council, member, recheck, recheck_of, research
from tests.fakes.ai_cli import RESEARCH
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_data_sheet import sprint
from tests.test_runs_api import ok
from tests.test_staged_run import agent_input, ai, by_driver, finish, stages  # noqa: F401 (ai is a fixture)


def scores(ai, by_member: dict, **kw):
    """Record one reply per member: by_member = {member: {driver: score or {session: score}}}; kw go to every reply."""
    for m in MEMBERS:
        ai.reply(member(m), claude_result(council(SIX, **kw, **by_member.get(m, {}))))


def weekend(drivers, d):
    return drivers[d]["sessions"]["weekend"]


def test_the_median_of_five_members_is_the_score_and_min_max_and_each_members_score_are_kept(env, ai):
    scores(ai, {"analyst": {"verstappen": 7}, "racer": {"verstappen": 7.5}, "engineer": {"verstappen": 8}, "fan": {"verstappen": 8},
                "bias_auditor": {"verstappen": 8.5}})
    finish(ai)
    with ran(env, Race()) as (c, _):
        drivers = by_driver(c)
        run = ok(c.get("/runs/1"))
    assert [s["name"] for s in run["stages"]] == ["season_dossier", "data_sheet", "weekend_research", "evidence", "council", "outlier_recheck", "chair", "story_editor", "writer", "checks", "save"]
    w = weekend(drivers, "verstappen")
    assert w["score"] == 8 and w["status"] == "rated"
    b = w["breakdown"]
    assert (b["median"], b["min"], b["max"], b["spread"], b["split"]) == (8, 7, 8.5, 1.5, True)
    assert b["council"] == {"analyst": 7, "racer": 7.5, "engineer": 8, "fan": 8, "bias_auditor": 8.5}
    # a spread of 1.5 is debated by everyone off the median; the default reply keeps every score
    assert set(b["rechecks"]) == {"analyst", "racer", "bias_auditor"} and all(x["after"] == x["before"] for x in b["rechecks"].values())
    assert b["dropped"] == []
    p = weekend(drivers, "perez")["breakdown"]
    assert (p["median"], p["spread"], p["split"]) == (6.5, 0, False)
    assert set(drivers["verstappen"]["sessions"]) == {"qualifying", "race", "weekend"}  # sessions judged separately


def test_a_member_failing_twice_is_dropped_with_a_note_and_the_even_median_is_the_mean_of_the_middle_two(env, ai):
    for _ in range(2):
        ai.reply(member("racer"), "", exit_code=1, stderr="the CLI crashed", once=True)
    scores(ai, {"analyst": {"verstappen": 7}, "engineer": {"verstappen": 7.5}, "fan": {"verstappen": 8}, "bias_auditor": {"verstappen": 9}})
    finish(ai)
    with ran(env, Race()) as (c, _):
        drivers = by_driver(c)
        run = ok(c.get("/runs/1"))
    assert run["status"] == "needs_review"
    b = weekend(drivers, "verstappen")["breakdown"]
    assert weekend(drivers, "verstappen")["breakdown"]["median"] == 7.75  # the final score is then held to the clean-winner guard (8)
    assert (b["median"], b["min"], b["max"]) == (7.75, 7, 9)
    assert set(b["council"]) == {"analyst", "engineer", "fan", "bias_auditor"}
    assert [d["member"] for d in b["dropped"]] == ["racer"] and "the CLI crashed" in b["dropped"][0]["reason"]
    racer = [c for c in ai.calls if member("racer") in c["stdin"]]
    assert len(racer) == 2


def test_two_members_failing_still_leaves_three_but_three_failing_fails_the_run_at_the_council_and_resume_redoes_only_them(env, ai):
    for m in ("racer", "fan", "engineer"):
        for _ in range(2):
            ai.reply(member(m), "", exit_code=1, stderr="the CLI crashed", once=True)
    finish(ai)

    def stopped(c, run):
        assert run["status"] == "failed" and "2 of 5 council members succeeded" in run["error"]
        assert stages(run)["council"]["status"] == "failed" and stages(run)["save"]["status"] == "pending"
        ok(c.post("/runs/1/resume"))

    with ran(env, Race(), stopped=stopped) as (c, _):
        assert len(by_driver(c)) == len(SIX)
    assert len([c for c in ai.calls if member("analyst") in c["stdin"]]) == 1  # its saved answer was reused on resume
    assert len([c for c in ai.calls if member("racer") in c["stdin"]]) == 3


def test_two_failing_members_leave_three_and_the_run_finishes(env, ai):
    for m in ("racer", "fan"):
        for _ in range(2):
            ai.reply(member(m), "", exit_code=1, stderr="the CLI crashed", once=True)
    finish(ai)
    with ran(env, Race()) as (c, _):
        b = weekend(by_driver(c), "verstappen")["breakdown"]
    assert set(b["council"]) == {"analyst", "engineer", "bias_auditor"} and len(b["dropped"]) == 2


def test_a_disputed_score_is_debated_and_a_changed_score_moves_the_median(env, ai):
    ai.reply(recheck_of("bias_auditor"), claude_result(recheck(("driver", "verstappen", "weekend", 6.5))))
    scores(ai, {"analyst": {"verstappen": 6.5}, "racer": {"verstappen": 6.5}, "engineer": {"verstappen": 7}, "fan": {"verstappen": 7},
                "bias_auditor": {"verstappen": 9.5}})
    finish(ai)
    with ran(env, Race()) as (c, _):
        b = weekend(by_driver(c), "verstappen")["breakdown"]
    assert b["council"]["bias_auditor"] == 6.5 and b["median"] == 6.5 and (b["min"], b["max"]) == (6.5, 7)
    assert b["first"]["bias_auditor"] == 9.5
    assert b["rechecks"]["bias_auditor"]["before"] == 9.5 and b["rechecks"]["bias_auditor"]["after"] == 6.5
    [call] = [c for c in ai.calls if RECHECK in c["stdin"] and recheck_of("bias_auditor") in c["stdin"]]  # one call a member
    asked = agent_input(call)
    assert asked["member"] == "bias_auditor"
    assert [(s["subject"], s["session"], s["score"]) for s in asked["scores"]] == [("verstappen", x, 9.5) for x in ("qualifying", "race", "weekend")]
    assert all(s["your_reasoning"]["driver"] == "verstappen" for s in asked["scores"])  # its own reasoning, nobody else's
    assert "median" not in json.dumps(asked)


def test_members_score_blind_and_only_the_debate_shows_them_the_others_reasons_unnamed(env, ai):
    token = lambda m: f"WHY-OF-{m.upper()}"
    ai.reply(recheck_of("fan"), claude_result(recheck(("driver", "perez", "race", 6.5))))
    for m in MEMBERS:
        ai.reply(member(m), claude_result(council(SIX, why={d: f"{token(m)} (D001)." for d in SIX}, perez={"race": 9.5} if m == "fan" else 6.5)))
    finish(ai)
    with ran(env, Race()):
        pass
    calls = [c for c in ai.calls if COUNCIL in c["stdin"] or RECHECK in c["stdin"]]
    for c in (c for c in calls if RECHECK not in c["stdin"]):
        own = next(m for m in MEMBERS if member(m) in c["stdin"])
        assert not [m for m in MEMBERS if m != own and token(m) in c["stdin"]]
        assert "council.json" not in c["stdin"]
    [debate] = [c for c in calls if RECHECK in c["stdin"] and recheck_of("fan") in c["stdin"]]
    [disputed] = [s for s in agent_input(debate)["scores"] if (s["subject"], s["session"]) == ("perez", "race")]
    assert len(disputed["others"]) == 4 and all(set(o) == {"score", "why"} for o in disputed["others"])


def test_an_nr_for_a_research_gap_is_sent_back_once_then_that_members_score_for_the_driver_is_dropped(env, ai):
    gap = council(SIX, nr={"leclerc": {"race": "few_green_flag_laps", "weekend": "few_green_flag_laps"}})  # he ran every lap
    ai.reply(member("racer"), claude_result(gap), once=True)
    ai.reply(member("racer"), claude_result(gap), once=True)
    scores(ai, {})
    finish(ai)
    with ran(env, Race()) as (c, _):
        drivers = by_driver(c)
    racer = [c for c in ai.calls if member("racer") in c["stdin"]]
    assert len(racer) == 2 and any("leclerc" in r for r in agent_input(racer[1])["rejected"])
    w = weekend(drivers, "leclerc")
    assert w["status"] == "rated" and "racer" not in w["breakdown"]["council"] and len(w["breakdown"]["council"]) == 4
    assert "racer" in weekend(drivers, "perez")["breakdown"]["council"]  # only that driver is dropped for the member


def test_an_occasion_of_one_point_is_rejected_and_a_corrected_answer_is_kept(env, ai):
    ai.reply(member("fan"), claude_result(council(SIX, verstappen=9, occasion={"verstappen": (1, "first win")})), once=True)
    ai.reply(member("fan"), claude_result(council(SIX, verstappen=8.5, occasion={"verstappen": (0.5, "first win on merit")})), once=True)
    scores(ai, {})
    finish(ai)
    with ran(env, Race()) as (c, _):
        b = weekend(by_driver(c), "verstappen")["breakdown"]
    fan = [c for c in ai.calls if member("fan") in c["stdin"]]
    assert len(fan) == 2 and any("occasion" in r for r in agent_input(fan[1])["rejected"])
    assert b["council"]["fan"] == 8.5


def test_evidence_ids_must_exist_and_a_teammate_ranked_ahead_is_not_scored_below_without_a_note(env, ai):
    bad = council(SIX, evidence={"albon": ("D999", "D001")}, ranking=["perez", "verstappen", "leclerc", "sainz", "albon", "sargeant"],
                  perez=6, verstappen=8)
    ai.reply(member("engineer"), claude_result(bad), once=True)
    ai.reply(member("engineer"), claude_result(bad), once=True)
    scores(ai, {})
    finish(ai)
    with ran(env, Race()) as (c, _):
        drivers = by_driver(c)
    engineer = [c for c in ai.calls if member("engineer") in c["stdin"]]
    rejected = " ".join(agent_input(engineer[1])["rejected"])
    assert "D999" in rejected and "perez" in rejected
    assert "engineer" not in weekend(drivers, "albon")["breakdown"]["council"]
    assert "engineer" not in weekend(drivers, "perez")["breakdown"]["council"]
    assert "engineer" in weekend(drivers, "leclerc")["breakdown"]["council"]


def test_a_sprint_weekend_is_scored_per_session(env, ai):
    for m in MEMBERS:
        ai.reply(member(m), claude_result(council(SIX, sprint=True, verstappen={"qualifying": 9, "sprint": 7, "race": 8, "weekend": 8})))
    finish(ai)
    before = sprint(2021, list(SIX), {d: i + 1 for i, d in enumerate(SIX)})
    with ran(env, Race(season=2021), before) as (c, _):
        v = by_driver(c)["verstappen"]["sessions"]
    assert {s: v[s]["score"] for s in v} == {"qualifying": 9, "sprint": 7, "race": 8, "weekend": 8}
    calls = [agent_input(c) for c in ai.calls if member("analyst") in c["stdin"]]
    assert all(a["sessions"] == ["qualifying", "sprint", "race", "weekend"] for a in calls)
    # four sessions a driver: calls of at most four drivers, whole teams (live 2021 São Paulo: six a call took 150-180 s)
    assert sorted(d for a in calls for d in a["drivers"]) == sorted(SIX)
    assert all(len(a["drivers"]) <= 4 for a in calls) and sum(a["score_race"] for a in calls) == 1


def test_an_innocent_lap_1_dnf_is_nr_for_the_race_and_the_weekend_is_judged_on_qualifying(env, ai):
    race = Race()
    race.times["sargeant"] = race.times["sargeant"][:1]
    hit = {"lap": 1, "drivers": ["albon", "sargeant"], "what": "Albon hit Sargeant at turn 1",
           "fault": [{"driver": "albon", "percent": 100}, {"driver": "sargeant", "percent": 0}], "source": "https://www.fia.com/decision.pdf"}
    ai.reply(RESEARCH, claude_result(research(incidents=[hit])))
    for m in MEMBERS:
        ai.reply(member(m), claude_result(council(SIX, nr={"sargeant": {"race": "few_green_flag_laps"}}, sargeant={"qualifying": 7, "weekend": 6.5})))
    finish(ai)
    with ran(env, race) as (c, _):
        s = by_driver(c)["sargeant"]["sessions"]
    assert (s["race"]["status"], s["race"]["score"]) == ("NR", None)
    assert s["race"]["breakdown"]["nr_reason"] == "few_green_flag_laps"
    assert (s["qualifying"]["score"], s["weekend"]["status"], s["weekend"]["score"]) == (7, "rated", 6.5)
    assert not [c for c in ai.calls if '"rejected"' in c["stdin"] and COUNCIL in c["stdin"]]  # §11 allows it: nothing sent back


def test_an_nr_for_a_lap_1_exit_the_driver_caused_is_rejected_they_are_rated(env, ai):
    race = Race()
    race.times["sargeant"] = race.times["sargeant"][:1]
    hit = {"lap": 1, "drivers": ["albon", "sargeant"], "what": "Sargeant hit Albon at turn 1",
           "fault": [{"driver": "sargeant", "percent": 70}, {"driver": "albon", "percent": 30}], "source": "https://www.fia.com/decision.pdf"}
    ai.reply(RESEARCH, claude_result(research(incidents=[hit])))
    nr = council(SIX, nr={"sargeant": {"race": "few_green_flag_laps"}})
    ai.reply(member("analyst"), claude_result(nr), once=True)
    ai.reply(member("analyst"), claude_result(council(SIX, sargeant={"race": 3})), once=True)
    scores(ai, {}, sargeant={"race": 3})
    finish(ai)
    with ran(env, race) as (c, _):
        s = by_driver(c)["sargeant"]["sessions"]["race"]
    analyst = [c for c in ai.calls if member("analyst") in c["stdin"]]
    assert any("at fault in I001" in r for r in agent_input(analyst[1])["rejected"])
    assert (s["status"], s["score"]) == ("rated", 3) and s["breakdown"]["council"]["analyst"] == 3


def test_teams_and_the_race_get_council_scores_too(env, ai):
    scores(ai, {"analyst": {"teams": {"ferrari": 8}}, "racer": {"teams": {"ferrari": 9}}, "engineer": {"race": 7}})
    finish(ai)
    with ran(env, Race()) as (c, _):
        teams = {t["team"]: t for t in ok(c.get("/runs/1/teams"))["teams"]}
        race = ok(c.get("/runs/1/race"))
    assert set(teams) == {"red_bull", "ferrari", "williams"}
    assert teams["ferrari"]["score"] == 6.5 and teams["ferrari"]["breakdown"]["max"] == 9
    assert race["score"] == 6.5 and race["breakdown"]["council"]["engineer"] == 7


def test_a_full_grid_is_split_into_calls_of_whole_teams_at_most_four_drivers():
    # live 2010 Bahrain: one call per member for 24 drivers, 12 teams and the race took 6-9 minutes; 6 a call 189-206 s, 4 a call 140 s
    from f1pipeline.council import groups
    teams = [f"t{i}" for i in range(12)]
    sheet = {"drivers": {f"d{i}": {"team": teams[i // 2]} for i in range(24)}}
    got = groups(sheet, list(sheet["drivers"]), {t: [f"d{2 * i}", f"d{2 * i + 1}"] for i, t in enumerate(teams)}, 4)
    assert len(got) == 6 and all(len(ds) == 4 and len(ts) == 2 for ds, ts in got)
    assert [d for ds, _ in got for d in ds] == list(sheet["drivers"])
    assert all(sheet["drivers"][d]["team"] in ts for ds, ts in got for d in ds)  # teammates are scored in the same call
    one = groups(sheet, ["d5"], {}, 4)  # a feedback re-run of one driver: one call
    assert one == [(["d5"], {})]
    assert groups(sheet, [], {"t3": ["d6", "d7"]}, 4) == [([], {"t3": ["d6", "d7"]})]  # a team alone


def test_pit_stops_are_judged_against_this_races_field_median_by_team():
    # live 2011 Canada: against the earlier rounds' median (other circuits, shorter pit lanes) every team looked ~2 s slow
    from f1pipeline.council import pit_stops
    stop = lambda i, team, s: {"id": i, "kind": "pit_stop", "session": "race", "subject": "x", "value": {"team": team, "duration_s": s}, "source": "timing"}
    sheet = {"facts": [stop("D1", "a", 24.0), stop("D2", "a", 25.0), stop("D3", "b", 26.0), stop("D4", "b", 30.0), stop("D5", "c", 23.0)]}
    got = pit_stops(sheet)
    assert got["field_median_s"] == 25.0
    assert got["by_team"]["a"] == {"stops": 2, "median_s": 24.5, "vs_field_s": -0.5, "facts": ["D1", "D2"]}
    assert got["by_team"]["b"]["vs_field_s"] == 3.0 and got["by_team"]["c"]["vs_field_s"] == -2.0
    assert pit_stops({"facts": [{"id": "D9", "kind": "pit_stop", "subject": "x", "session": "race", "value": {"lap": 3}, "source": "research"}]}) is None


def test_pit_stops_under_a_safety_car_or_vsc_are_left_out_of_the_comparison():
    # live 2021 São Paulo: SC stops (~18 s) mixed with green ones (~22.7 s) made Red Bull look 3.2 s slow
    from f1pipeline.council import pit_stops
    stop = lambda i, team, lap, s: {"id": i, "kind": "pit_stop", "session": "race", "subject": "x", "value": {"team": team, "lap": lap, "duration_s": s}, "source": "timing"}
    sc = {"id": "D9", "kind": "neutralisation", "session": "race", "subject": "race", "value": {"type": "safety_car", "from_lap": 6, "to_lap": 9}, "source": "timing"}
    sheet = {"facts": [sc, stop("D1", "a", 7, 18.0), stop("D2", "a", 10, 18.2), stop("D3", "a", 30, 22.6), stop("D4", "b", 31, 22.8), stop("D5", "c", 32, 22.7)]}
    got = pit_stops(sheet)
    assert got["field_median_s"] == 22.7 and got["by_team"]["a"] == {"stops": 1, "median_s": 22.6, "vs_field_s": -0.1, "facts": ["D3"]}



def test_pit_stops_read_research_stop_times_whatever_the_field_is_named():
    from f1pipeline.council import pit_stops
    sheet = {"drivers": {"alonso": {"team": "ferrari"}, "senna": {"team": "hrt"}, "kubica": {"team": "renault"}},
             "facts": [{"id": "D1", "kind": "pit_stop", "subject": "alonso", "session": "race", "value": {"lap": 16, "pit_time_s": 23.1}, "source": "research"},
                       {"id": "D2", "kind": "pit_stop", "subject": "senna", "session": "race", "value": {"lap": 11, "stationary_s": 32.8}, "source": "research"},
                       {"id": "D3", "kind": "pit_stop", "subject": "kubica", "session": "race", "value": {"lap": 12, "secs_s": 23.5, "gap_s": 1.2}, "source": "research"}]}
    got = pit_stops(sheet)
    assert got["field_median_s"] == 23.5 and got["by_team"]["hrt"]["vs_field_s"] == 9.3 and got["by_team"]["ferrari"]["vs_field_s"] == -0.4
