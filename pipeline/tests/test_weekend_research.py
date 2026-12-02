"""Pipeline API seam: the weekend research stage (spec: Research outputs; framework §2.4, §5, §8, §10, §15) with the fake AI CLI.

The research role gets the data sheet (with its missing facts), the season dossier when the round folder has one, the rules
and the owner's hints; code checks what comes back and writes the dossier, the ledgers, the stewarding decisions and the
source pages into the round folder. Recorded research answers follow calibration/verdicts.md, on the test grid
(tests.test_compute.Race: verstappen, perez / leclerc, sainz / albon, sargeant).
"""

import hashlib
import json

from f1pipeline import source_gate
from tests.fakes.ai_cli import RESEARCH, SIX, claude_result, research
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_feedback import VER, give
from tests.test_runs_api import ok
from tests.test_staged_run import agent_input, ai, council_calls, finish  # noqa: F401 (ai is a fixture)

FIA = "https://www.fia.com/news/decision-document"  # Tier 1
AUTOSPORT = "https://www.autosport.com/f1/news/race-report"
BLOCKED = "https://www.skysports.com/f1/news/rated"  # §15.5 blocklist


def old(season):
    """A round before 2018: no tyres or track status (and in 2010 no pit stops) in the timing data."""
    race = Race(season=season)
    race.timing = False
    return race


def research_calls(ai):
    return [c for c in ai.calls if RESEARCH in c["stdin"]]


def folder(env, name):
    return json.loads((env[0].data_dir / "runs" / "1" / name).read_text(encoding="utf-8"))


def claim(statement, *urls, subject="race", kind="claim", tier=2):
    return {"statement": statement, "kind": kind, "tier": tier, "urls": list(urls), "subject": subject, "date": None}


def gain(driver, positions, cause, lap, note=""):
    return {"driver": driver, "positions": positions, "cause": cause, "lap": lap, "note": note}


def test_the_research_stage_runs_after_the_data_sheet_with_the_sheet_its_missing_facts_the_season_dossier_the_rules_and_the_owners_observation(env, ai):
    finish(ai)

    def queued(c):
        ok(c.put("/calendar/2010/2/observations", json={"text": "Alonso passed Massa at the start."}))

    with ran(env, Race(season=2010), queued=queued) as (c, _):
        run = ok(c.get("/runs/1"))
    assert [s["name"] for s in run["stages"]] == ["season_dossier", "data_sheet", "weekend_research", "evidence", "council", "outlier_recheck", "chair", "writer", "checks", "save"]
    assert run["stages"][2]["budget_s"] == 360  # spec: 4 minutes; live, one research call took 90-160 s and three times passed 240 s
    [call] = research_calls(ai)
    asked = agent_input(call)
    assert (asked["season"], asked["round"], asked["race"]["date"]) == (2010, 2, "2010-04-10")
    assert {m["kind"] for m in asked["missing"]} >= {"pit_stops"} and all(m["source"] == "missing" for m in asked["missing"])
    assert set(asked["drivers"]) == set(SIX) and all(f["kind"] != "laps" for f in asked["facts"])  # lap-by-lap data stays home
    assert asked["season_dossier"]["claims"][0]["statement"] == "Red Bull start the season as the team to beat."  # fakes.ai_cli.claim
    assert asked["hints"] == ["Alonso passed Massa at the start."]
    for rule in ("2.4 Ledgers and checklist", "5. Fault split", "8. Stewarding", "10. Bias controls", "15. Sources"):
        assert rule in call["stdin"]
    argv = call["argv"]
    assert "WebSearch" in argv[argv.index("--tools") + 1] and "mcp__source_gate__fetch" in argv[argv.index("--allowedTools") + 1]
    gate = json.loads(argv[argv.index("--mcp-config") + 1])["mcpServers"]["source_gate"]["args"]
    assert gate[gate.index("--folder") + 1] == str(env[0].data_dir / "runs" / "1")  # the fetch tool saves pages in the round folder
    assert call["cwd"] != str(env[0].data_dir / "runs" / "1")  # web research runs outside the round folder


def test_fact_feedback_goes_to_the_research_as_a_hint_and_never_to_the_council(env, ai):
    finish(ai)
    with ran(env, Race()) as (c, _):
        give(c, **VER, text="Verstappen started from the pit lane.", fact=True)
    first, again = research_calls(ai)
    assert agent_input(first)["hints"] == [] and agent_input(again)["hints"] == ["Verstappen started from the pit lane."]
    assert all("owner_feedback" not in agent_input(x) for x in council_calls(ai))


def test_2011_canada_red_flag_tyre_change_gains_appear_in_the_luck_ledger_after_one_retry_when_the_first_ledger_lists_only_losses(env, ai):
    red_flag = {"fills": None, "kind": "neutralisation", "subject": "race", "session": "race",
                "value": {"type": "red_flag", "from_lap": 6, "to_lap": 6}, "urls": [FIA]}
    losses = [gain("verstappen", -2, "red_flag", 6, "had just pitted; everyone changed tyres free under the red flag")]
    ai.reply(RESEARCH, claude_result(research(facts=[red_flag], luck=losses)), once=True)
    gains = [gain("albon", 3, "red_flag", 6, "never pitted: the red flag gave a free tyre change"),
             gain("sargeant", 2, "red_flag", 6, "never pitted: the red flag gave a free tyre change")]
    ai.reply(RESEARCH, claude_result(research(facts=[red_flag], luck=losses + gains)))
    finish(ai)
    with ran(env, old(2011)):
        pass
    first, again = research_calls(ai)
    assert "luck ledger lists no gains" in again["stdin"]
    ledger = folder(env, "luck_ledger.json")
    assert [(e["id"], e["driver"], e["positions"], e["cause"]) for e in ledger] == [
        ("L001", "verstappen", -2, "red_flag"), ("L002", "albon", 3, "red_flag"), ("L003", "sargeant", 2, "red_flag")]
    assert folder(env, "weekend_research.json")["luck_flag"] is None


def test_a_luck_ledger_still_without_gains_after_the_retry_is_flagged_not_failed(env, ai):
    race = Race()
    race.times["leclerc"] = race.times["leclerc"][:4]  # retires running third, ahead of sainz, albon and sargeant
    ai.reply(RESEARCH, claude_result(research(luck=[gain("leclerc", -3, "failure", 5)])))
    finish(ai)
    with ran(env, race):
        pass
    assert len(research_calls(ai)) == 2
    out = folder(env, "weekend_research.json")
    assert "no gains" in out["luck_flag"] and any("no gains" in e["reason"] for e in out["log"])


def test_a_round_without_safety_car_red_flag_or_retirements_ahead_needs_no_gains(env, ai):
    ai.reply(RESEARCH, claude_result(research(luck=[gain("sainz", -1, "team_error", 7, "slow stop")])))
    finish(ai)
    with ran(env, Race()):
        pass
    assert len(research_calls(ai)) == 1 and folder(env, "weekend_research.json")["luck_flag"] is None


def test_2021_abu_dhabi_a_precedent_from_2022_is_rejected_and_bottas_left_out_under_the_sc_is_a_team_call(env, ai):
    ruling = {"decision": "Race director let only the lapped cars between Hamilton and Verstappen unlap themselves", "session": "race",
              "lap": 57, "drivers": ["verstappen", "perez"], "urls": [FIA],
              "precedents": [{"case": "Eifel 2020: lapped cars told to overtake", "date": "2020-10-11", "url": FIA + "-eifel"},
                             {"case": "Italy 2022: race finished under the safety car", "date": "2022-09-11", "url": FIA + "-monza"}]}
    team_call = {"driver": "perez", "lap": 53, "call": "stop", "owner": "team", "evidence": "the team left him out under the safety car", "urls": [AUTOSPORT]}
    ai.reply(RESEARCH, claude_result(research(stewarding=[ruling], calls=[team_call])))
    finish(ai)
    with ran(env, Race(season=2021)):  # race day 2021-04-10 in the test calendar
        pass
    [decision] = folder(env, "stewarding.json")
    assert decision["id"] == "R001" and [p["case"] for p in decision["precedents"]] == ["Eifel 2020: lapped cars told to overtake"]
    log = folder(env, "weekend_research.json")["log"]
    assert any("Italy 2022" in json.dumps(e["item"]) and "on or after the race" in e["reason"] for e in log)
    [owner] = folder(env, "call_owners.json")
    assert (owner["id"], owner["driver"], owner["call"], owner["owner"]) == ("C001", "perez", "stop", "team")


def test_a_precedent_with_an_impossible_date_is_rejected_and_logged_and_the_stage_still_finishes(env, ai):
    ruling = {"decision": "Five-second penalty for leaving the track and gaining an advantage", "session": "race", "lap": 7,
              "drivers": ["sainz"], "urls": [FIA],
              "precedents": [{"case": "Bahrain 2010: track limits", "date": "2010-02-30", "url": FIA + "-bahrain"},
                             {"case": "Eifel 2020: track limits", "date": "2020-10-11", "url": FIA + "-eifel"}]}
    ai.reply(RESEARCH, claude_result(research(stewarding=[ruling])))
    finish(ai)
    with ran(env, Race(season=2021)):
        pass
    [decision] = folder(env, "stewarding.json")
    assert [p["case"] for p in decision["precedents"]] == ["Eifel 2020: track limits"]
    log = folder(env, "weekend_research.json")["log"]
    assert any("Bahrain 2010" in json.dumps(e["item"]) and "not a real date" in e["reason"] for e in log)


def test_2010_bahrain_pit_laps_are_filled_as_research_facts_on_the_data_sheet_the_council_reads(env, ai):
    stops = {"hamilton": 15, "alonso": 16, "vettel": 17}  # verdicts.md; on the test grid: verstappen, perez, leclerc
    on_grid = dict(zip(("verstappen", "perez", "leclerc"), stops.values()))
    facts = [{"fills": "D029", "kind": "pit_stop", "subject": d, "session": "race", "value": {"lap": lap}, "urls": [AUTOSPORT]} for d, lap in on_grid.items()]
    ai.reply(RESEARCH, claude_result(research(facts=facts)))
    finish(ai)
    with ran(env, old(2010)) as (c, _):
        timing = ok(c.get("/runs/1/data-sheet"))
    pit_gap = next(f for f in timing["facts"] if f["kind"] == "pit_stops" and f["source"] == "missing")
    assert pit_gap["id"] == "D029", f"recorded answer fills a stale ID: the missing pit-stop fact is now {pit_gap['id']}"
    sheet = folder(env, "data_sheet.json")  # what the council reads
    added = [f for f in sheet["facts"] if f["source"] == "research"]
    assert [(f["subject"], f["value"]["lap"], f["fills"], f["urls"]) for f in added] == [(d, lap, "D029", [AUTOSPORT]) for d, lap in on_grid.items()]
    assert [f["id"] for f in added] == [f"D{len(timing['facts']) + i:03d}" for i in (1, 2, 3)]  # IDs continue the sheet's counter
    asked = agent_input(council_calls(ai)[0])["data_sheet"]
    assert asked["sha256"] == hashlib.sha256(json.dumps(sheet, sort_keys=True).encode()).hexdigest()  # keyed by the sheet with research facts


def test_a_claim_backed_only_by_blocklisted_sources_is_dropped_and_logged_and_a_mixed_one_keeps_its_good_url(env, ai):
    claims = [claim("Verstappen drove a 10/10 race.", BLOCKED, subject="verstappen"),
              claim("Ferrari brought a new floor.", BLOCKED, AUTOSPORT, subject="ferrari", kind="fact"),
              claim("The stewards gave Sainz a 5 s penalty.", FIA, subject="sainz", kind="fact", tier=1)]
    ai.reply(RESEARCH, claude_result(research(claims=claims)))
    finish(ai)
    with ran(env, Race()):
        pass
    dossier = folder(env, "weekend_dossier.json")
    assert [(c["id"], c["statement"], c["urls"]) for c in dossier] == [
        ("W001", "Ferrari brought a new floor.", [AUTOSPORT]), ("W002", "The stewards gave Sainz a 5 s penalty.", [FIA])]
    log = folder(env, "weekend_research.json")["log"]
    assert any(e["item"]["statement"] == "Verstappen drove a 10/10 race." and "blocklist" in e["reason"] for e in log)
    assert any(BLOCKED in json.dumps(e) and "Ferrari" in json.dumps(e) for e in log)  # the dropped URL is logged too


def test_a_research_fact_contradicting_timing_is_refused_and_the_conflict_logged(env, ai):
    wrong = {"fills": None, "kind": "grid", "subject": "verstappen", "session": "race", "value": {"grid": 4}, "urls": [AUTOSPORT]}
    ai.reply(RESEARCH, claude_result(research(facts=[wrong])))
    finish(ai)
    with ran(env, Race()) as (c, _):
        timing = ok(c.get("/runs/1/data-sheet"))
    assert folder(env, "data_sheet.json") == timing  # nothing added: the timing fact wins
    [entry] = [e for e in folder(env, "weekend_research.json")["log"] if e["item"] == wrong]
    grid = next(f for f in timing["facts"] if f["kind"] == "grid" and f["subject"] == "verstappen")
    assert "contradicts timing" in entry["reason"] and grid["id"] in entry["reason"]


def test_a_fault_split_without_a_source_is_marked_low_confidence(env, ai):
    sourced = {"lap": 1, "drivers": ["albon", "sargeant"], "what": "Albon hit Sargeant at turn 1",
               "fault": [{"driver": "albon", "percent": 80}, {"driver": "sargeant", "percent": 20}], "source": FIA}
    unsourced = {"lap": 3, "drivers": ["leclerc", "sainz"], "what": "Teammates touched at turn 4",
                 "fault": [{"driver": "leclerc", "percent": 50}, {"driver": "sainz", "percent": 50}], "source": None}
    ai.reply(RESEARCH, claude_result(research(incidents=[sourced, unsourced])))
    finish(ai)
    with ran(env, Race()):
        pass
    ledger = folder(env, "incident_ledger.json")
    assert [(i["id"], i["confidence"]) for i in ledger] == [("I001", "sourced"), ("I002", "low")]
    assert any(e["item"]["what"] == "Teammates touched at turn 4" and "no source" in e["reason"] for e in folder(env, "weekend_research.json")["log"])


def test_a_bad_fault_split_or_an_unknown_driver_is_sent_back_once(env, ai):
    bad = {"lap": 1, "drivers": ["albon", "hamilton"], "what": "contact", "fault": [{"driver": "albon", "percent": 70}], "source": FIA}
    good = {**bad, "drivers": ["albon", "sargeant"], "fault": [{"driver": "albon", "percent": 70}, {"driver": "sargeant", "percent": 30}]}
    ai.reply(RESEARCH, claude_result(research(incidents=[bad])), once=True)
    ai.reply(RESEARCH, claude_result(research(incidents=[good])))
    finish(ai)
    with ran(env, Race()):
        pass
    first, again = research_calls(ai)
    assert "hamilton" in again["stdin"].split("Your previous reply was rejected", 1)[1]
    assert folder(env, "incident_ledger.json")[0]["drivers"] == ["albon", "sargeant"]


def test_the_schema_the_cli_enforces_allows_only_the_grids_driver_ids(env, ai):
    # live 2010 Bahrain: the research wrote "senna" and "rosa" for bruno_senna and de_la_rosa, twice; the CLI now refuses them
    finish(ai)
    with ran(env, Race()):
        pass
    argv = research_calls(ai)[0]["argv"]
    items = json.loads(argv[argv.index("--json-schema") + 1])["properties"]
    grid = sorted(SIX)
    assert items["incidents"]["items"]["properties"]["drivers"]["items"]["enum"] == grid
    assert items["incidents"]["items"]["properties"]["fault"]["items"]["properties"]["driver"]["enum"] == grid
    assert items["luck"]["items"]["properties"]["driver"]["enum"] == grid
    assert items["calls"]["items"]["properties"]["driver"]["enum"] == grid
    assert items["stewarding"]["items"]["properties"]["drivers"]["items"]["enum"] == grid


def test_every_source_page_the_research_read_is_saved_as_text_in_the_round_folder_named_by_its_url(env, ai):
    unread = "https://www.formula1.com/en/latest/article/never-fetched"
    ai.reply(RESEARCH, claude_result(research(claims=[claim("Ferrari brought a new floor.", AUTOSPORT, unread, subject="ferrari")])))
    finish(ai)
    with ran(env, Race(), pages=[AUTOSPORT]):
        pass
    root = env[0].data_dir / "runs" / "1"
    page = root / source_gate.page_file(AUTOSPORT)
    assert page.parent == root / "sources" and f"Page {AUTOSPORT}." in page.read_text(encoding="utf-8")
    assert page.read_text(encoding="utf-8").startswith(f"URL: {AUTOSPORT}\n")
    pages = folder(env, "weekend_research.json")["pages"]
    assert pages == {AUTOSPORT: source_gate.page_file(AUTOSPORT), unread: None}
    assert folder(env, "sources/index.json") == pages
    assert any(unread in json.dumps(e) and "no saved page" in e["reason"] for e in folder(env, "weekend_research.json")["log"])
