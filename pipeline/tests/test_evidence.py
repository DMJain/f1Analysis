"""Pipeline API seam: the evidence stage (spec: The round folder (the RAG store); stories 38, 38a, 38b; framework §2.4) with the
fake AI CLI.

Code indexes the round folder (manifest.json), the Retriever builds one evidence pack per driver, team and the race in a few
parallel batches, and code verifies every ID and quote before the packs are saved under packs/ for the council.
"""

import json
from pathlib import Path

from f1pipeline import source_gate
from f1pipeline.evidence import CHECKLIST
from tests.fakes.ai_cli import RETRIEVER, SIX, batch, claude_result, item, pack, retriever
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_data_sheet import sprint
from tests.test_runs_api import ok
from tests.test_staged_run import agent_input, ai, council_calls, finish, stages  # noqa: F401 (ai is a fixture)
from tests.test_weekend_research import AUTOSPORT, folder

TEAMS = ["team:red_bull", "team:ferrari", "team:williams"]
PAGE = source_gate.page_file(AUTOSPORT)


def retriever_calls(ai, first=None):
    return [c for c in ai.calls if RETRIEVER in c["stdin"] and (first is None or batch(first) in c["stdin"])]


def rejected(call) -> str:
    return call["stdin"].split('"rejected"', 1)[1]


def test_the_evidence_stage_indexes_the_round_folder_and_the_retriever_builds_one_pack_per_driver_team_and_the_race(env, ai):
    finish(ai)
    with ran(env, Race(), pages=[AUTOSPORT]) as (c, _):
        run = ok(c.get("/runs/1"))
        timing = ok(c.get("/runs/1/data-sheet"))
    root = env[0].data_dir / "runs" / "1"
    assert [s["name"] for s in run["stages"]] == ["season_dossier", "data_sheet", "weekend_research", "evidence", "council", "outlier_recheck", "chair", "story_editor", "writer", "checks", "save"]
    assert stages(run)["evidence"]["budget_s"] == 240  # framework.yaml: measured live 82-166 s
    manifest = folder(env, "manifest.json")
    assert {f["file"] for f in manifest["files"]} >= {"data_sheet.json", "incident_ledger.json", "luck_ledger.json", "call_owners.json",
                                                      "stewarding.json", "weekend_dossier.json", "season_dossier.json", "framework.md"}
    assert [(s["file"], s["url"], s["title"]) for s in manifest["sources"]] == [(PAGE, AUTOSPORT, "Report")]
    assert "2.4 Ledgers and checklist" in manifest["framework_sections"] and manifest["anchors"] == {"file": "framework.md", "section": "9.1 Anchors"}
    assert (root / "framework.md").read_text(encoding="utf-8").startswith("# F1 Retrospective Rating Framework")

    calls = retriever_calls(ai)
    assert 3 <= len(calls) <= 5  # parallel batches of at most two subjects (7 subjects: 4 calls)
    asked = [agent_input(x) for x in calls]
    assert sorted(s["subject"] for a in asked for s in a["subjects"]) == sorted([*SIX, *TEAMS, "race"])  # every subject once
    for call, a in zip(calls, asked):
        assert Path(call["cwd"]) == root and call["argv"][call["argv"].index("--tools") + 1] == "Read,Grep,Glob"
        assert a["manifest"]["file"] == "manifest.json"

    ver = folder(env, "packs/verstappen.json")
    assert (ver["subject"], ver["kind"], ver["team"], ver["did_not_start"]) == ("verstappen", "driver", "red_bull", False)
    assert [i["item"] for i in ver["items"]] == list(CHECKLIST["driver"])  # subject, then checklist item, then evidence
    assert all(i["gap"] for i in ver["items"])  # the default Retriever found nothing: every item a visible gap
    assert {f["id"] for f in ver["facts"]} == {f["id"] for f in timing["facts"] if f["subject"] == "verstappen"}  # never empty
    assert [i["item"] for i in folder(env, "packs/team-ferrari.json")["items"]] == list(CHECKLIST["team"])
    assert [i["item"] for i in folder(env, "packs/race.json")["items"]] == list(CHECKLIST["race"])

    council = agent_input(council_calls(ai)[0])  # the packs are in the council's input: a member reads no file
    assert council["evidence"]["verstappen"]["kind"] == "driver" and council["evidence"]["team:ferrari"]["kind"] == "team"
    assert [i["item"] for i in council["evidence"]["verstappen"]["items"]] == list(CHECKLIST["driver"])
    assert {f["id"] for f in council["evidence"]["verstappen"]["facts"]} == {f["id"] for f in ver["facts"]}

    asked = agent_input(calls[0])  # the Retriever's candidates are in its input too: the subject's facts, the claims, the pages
    assert all(s["facts"] for s in asked["subjects"] if s["kind"] == "driver") and asked["sources"][PAGE].startswith("URL: ")


def test_a_pack_citing_a_fact_id_that_does_not_exist_is_sent_back_and_corrected_on_the_retry(env, ai):
    ai.reply(batch("verstappen"), claude_result(retriever(pack("verstappen", item("car_potential", facts=["D999"])))), once=True)
    ai.reply(batch("verstappen"), claude_result(retriever(pack("verstappen", item("car_potential", facts=["D001"])))), once=True)
    finish(ai)
    with ran(env, Race()):
        pass
    first, again = retriever_calls(ai, "verstappen")
    assert "D999" in rejected(again) and "car_potential" in rejected(again)
    [potential] = [i for i in folder(env, "packs/verstappen.json")["items"] if i["item"] == "car_potential"]
    assert (potential["facts"], potential["gap"]) == (["D001"], None)
    assert folder(env, "evidence.json")["log"] == []


def test_a_quote_that_is_not_in_its_file_is_dropped_after_the_retry_and_logged(env, ai):
    invented = (PAGE, "Verstappen was untouchable all weekend.")
    real = (PAGE, f"Page\n  {AUTOSPORT}.")  # whitespace differs from the file: still the same passage
    ai.reply(batch("verstappen"), claude_result(retriever(pack("verstappen", item("car_potential", facts=["D001"], quotes=[invented, real])))))
    finish(ai)
    with ran(env, Race(), pages=[AUTOSPORT]):
        pass
    assert len(retriever_calls(ai, "verstappen")) == 2
    assert "untouchable" in rejected(retriever_calls(ai, "verstappen")[1])
    [potential] = [i for i in folder(env, "packs/verstappen.json")["items"] if i["item"] == "car_potential"]
    assert potential["quotes"] == [{"file": PAGE, "url": AUTOSPORT, "text": f"Page {AUTOSPORT}."}]
    log = folder(env, "evidence.json")["log"]
    assert any("untouchable" in e["reason"] and e["subject"] == "verstappen" for e in log)


def test_a_checklist_item_left_empty_is_sent_back_and_a_gap_says_what_is_missing(env, ai):
    ai.reply(batch("verstappen"), claude_result(retriever(pack("verstappen", item("passes")))), once=True)
    ai.reply(batch("verstappen"), claude_result(retriever(pack("verstappen", item("passes", gap="no source describes his passes")))), once=True)
    finish(ai)
    with ran(env, Race()):
        pass
    assert "passes" in rejected(retriever_calls(ai, "verstappen")[1])
    [passes] = [i for i in folder(env, "packs/verstappen.json")["items"] if i["item"] == "passes"]
    assert passes["gap"] == "no source describes his passes" and passes["facts"] == passes["quotes"] == []


def test_a_batch_failing_twice_gets_code_only_packs_logged_and_the_run_continues(env, ai):
    ai.reply(batch("verstappen"), "", exit_code=1, stderr="the CLI crashed")
    finish(ai)
    with ran(env, Race()) as (c, _):
        run = ok(c.get("/runs/1"))
    assert run["status"] == "needs_review" and stages(run)["council"]["status"] == "succeeded"
    assert len(retriever_calls(ai, "verstappen")) == 2
    out = folder(env, "evidence.json")
    lost = [s for s, p in out["packs"].items() if p["source"] == "code"]
    assert "verstappen" in lost and "race" not in lost
    ver = folder(env, "packs/verstappen.json")
    assert ver["facts"] and all("Retriever" in i["gap"] for i in ver["items"])
    assert any(e["subject"] == "verstappen" and "code-only" in e["reason"] for e in out["log"])


def test_packs_for_a_sprint_weekend_include_the_sprint_facts(env, ai):
    finish(ai)
    official = ["verstappen", "perez", "leclerc", "sainz", "albon", "sargeant"]
    with ran(env, Race(season=2023), sprint(2023, official, {d: i + 1 for i, d in enumerate(official)})):
        pass
    sessions = {f["session"] for f in folder(env, "packs/perez.json")["facts"]}
    assert {"sprint", "race", "qualifying"} <= sessions


def test_a_driver_who_did_not_start_gets_a_pack_saying_so(env, ai):
    race = Race()
    race.result_status, race.times["albon"] = {"albon": "Did not start"}, []
    finish(ai)
    with ran(env, race):
        pass
    albon = folder(env, "packs/albon.json")
    assert albon["did_not_start"] and "did not start" in albon["note"].lower()
    assert not folder(env, "packs/verstappen.json")["note"]


def test_the_review_reads_a_runs_dossiers_ledgers_and_evidence_packs(env, ai):
    finish(ai)
    with ran(env, Race()) as (c, _):
        got = ok(c.get("/runs/1/research"))
        assert c.get("/runs/99/research").status_code == 404
    assert set(got) == {"season_dossier", "weekend", "evidence", "members"}
    assert list(got["members"]) == ["analyst", "racer", "engineer", "fan", "bias_auditor"]  # the council's lenses, in table order
    assert got["members"]["bias_auditor"]["title"] == "Bias auditor" and got["members"]["fan"]["lens"].startswith("the season's context")
    assert {"dossier", "incidents", "luck", "calls", "stewarding", "facts"} <= set(got["weekend"])
    assert set(got["evidence"]["packs"]) >= set(SIX) | {"race"}
    assert got["evidence"]["packs"]["verstappen"]["items"][0]["item"] == next(iter(CHECKLIST["driver"]))
    assert "claims" in got["season_dossier"]


def test_a_full_grid_is_split_into_batches_of_at_most_two_subjects_all_run_at_once():
    # the candidates are in the input (no tool turns), so a call's time is its answer: 37 subjects make 19 parallel calls
    from f1pipeline.evidence import batches
    keys = [f"d{i}" for i in range(24)] + [f"team:t{i}" for i in range(12)] + ["race"]
    got = batches(keys)
    assert [s for b in got for s in b] == keys and max(len(b) for b in got) <= 2 and len(got) == 19
    assert len(batches(keys[:6])) == 3


def test_a_laps_fact_is_summarised_for_prompts_and_keeps_its_id():
    from f1pipeline.evidence import compact
    laps = {"id": "D073", "kind": "laps", "session": "race", "subject": "alonso", "source": "timing",
            "value": [{"lap": 1, "position": 2, "time_s": 125.4}, {"lap": 2, "position": 1, "time_s": 122.7}, {"lap": 3, "position": 1, "time_s": 123.0}]}
    got = compact(laps)
    assert got["id"] == "D073" and got["value"] == {"laps": 3, "positions_by_lap": "2 1 1", "best_s": 122.7, "middle_lap_s": 123.0}
    other = {"id": "D001", "kind": "grid", "value": {"grid": 3}}
    assert compact(other) is other


def test_the_code_retriever_routes_facts_ledger_claims_and_whole_sentences_by_subject():
    from f1pipeline.evidence import code_items
    sheet = {"facts": [
        {"id": "D1", "kind": "car_potential", "session": None, "subject": "ferrari", "value": {}},
        {"id": "D2", "kind": "teammate_gap", "session": None, "subject": "alonso", "value": {}},
        {"id": "D3", "kind": "pit_stops", "session": "race", "subject": "race", "value": [{"driver": "alonso", "lap": 16, "stationary_or_total_s": 23.2}]},
        {"id": "D4", "kind": "milestone", "session": "race", "subject": "alonso", "value": {"statement": "Alonso's 22nd F1 win."}}]}
    research = {"incidents": [{"id": "I1", "drivers": ["alonso"], "what": "Hydraulics failure in practice"}], "luck": [], "calls": [], "stewarding": []}
    claims = {"W1": {"id": "W1", "statement": "Alonso won on his Ferrari debut.", "subject": None}}
    page = "URL: x\n\nAlonso passed Massa at the start of the race in turn one.\nAlonso in the\nwill go."
    got = code_items({"subject": "alonso", "kind": "driver", "name": "Fernando Alonso", "team": "ferrari"}, sheet, research, claims, {"sources/a.txt": page})
    assert got["car_potential"]["facts"] == ["D1"] and got["teammate"]["facts"] == ["D2"] and got["stops"]["facts"] == ["D3"]
    assert got["role"]["facts"] == ["D4"] and got["role"]["claims"] == ["W1"]  # a debut claim: the driver's role and occasion
    assert got["problems"]["ledger"] == ["I1"]  # a failure, not a contact
    assert [q["text"] for q in got["start"]["quotes"]] == ["Alonso passed Massa at the start of the race in turn one."]  # whole sentences only
    assert got["incidents"]["gap"] and not got["stops"]["gap"]


def test_in_code_mode_a_whole_round_gets_its_packs_without_a_retriever_call(env, ai):
    env[0].retriever = "code"
    finish(ai)
    with ran(env, Race(), pages=[AUTOSPORT]) as (c, _):
        assert ok(c.get("/runs/1"))["status"] == "needs_review"
    assert retriever_calls(ai) == []
    packs = folder(env, "evidence.json")["packs"]
    assert set(packs) >= set(SIX) | set(TEAMS) | {"race"} and {p["source"] for p in packs.values()} == {"code-retriever"}
    assert all(len(p["items"]) == len(CHECKLIST[p["kind"]]) for p in packs.values())
