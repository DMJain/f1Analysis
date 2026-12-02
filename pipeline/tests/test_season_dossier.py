"""Pipeline API seam: the season dossier (spec: stories 11-13, 28-32, Research outputs; framework §10, §15).

Built once per season, before its first round runs (a run waits for it as its own stage, outside the round's budget);
each run copies it, with the story of the season's earlier rounds, into its round folder.
"""

import json

from tests.fakes.ai_cli import SEASON, TWO, claim, claude_result, season
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_runs_api import client, idle, ok, run_rounds, wait_until  # noqa: F401 (client is a fixture)
from tests.test_staged_run import ai, agent_input, finish, stages  # noqa: F401 (ai is a fixture)


def season_calls(ai):
    return [c for c in ai.calls if SEASON in c["stdin"]]


def folder_copy(env, run_id):
    return json.loads((env[0].data_dir / "runs" / str(run_id) / "season_dossier.json").read_text(encoding="utf-8"))


def test_the_first_round_of_a_season_builds_the_dossier_and_the_next_round_reuses_it_with_the_earlier_rounds_story(env, ai, client):
    finish(ai)
    run_rounds(client, 1, 2)
    wait_until(client, idle)
    one, two = ok(client.get("/runs/1")), ok(client.get("/runs/2"))
    assert one["status"] == two["status"] == "needs_review", (one["error"], two["error"])
    [call] = season_calls(ai)
    assert agent_input(call)["season"] == 2011
    argv = call["argv"]
    assert {"WebSearch", "WebFetch"} <= set(argv[argv.index("--tools") + 1].split(","))
    s = stages(one)["season_dossier"]
    assert one["stages"][0]["name"] == "season_dossier" and s["status"] == "succeeded" and s["budget_s"] == 300

    first, second = folder_copy(env, 1), folder_copy(env, 2)
    assert first["claims"] == second["claims"]
    [c] = first["claims"]
    assert (c["id"], c["topic"], c["urls"]) == ("S001", "pecking_order", ["https://www.formula1.com/en/latest/article/season-preview.html"])
    assert first["rounds"] == []  # round 1 knows no earlier round
    [r1] = second["rounds"]
    assert r1["round"] == 1 and r1["run_id"] == 1 and r1["headline"] == "Verstappen in a class of his own"  # the Chair's
    assert [p["driver"] for p in r1["podium"]] == list(TWO)  # record_round: alonso wins from vettel

    dossier = ok(client.get("/seasons/2011/dossier"))
    assert dossier["status"] == "ready" and [r["round"] for r in dossier["rounds"]] == [1, 2]


def test_a_claim_whose_only_sources_break_the_source_rules_is_dropped_and_logged_and_a_refused_url_is_removed(env, ai, client):
    ai.reply(SEASON, claude_result(season(
        claim("Sky's pundits rate Vettel the favourite.", urls=["https://www.skysports.com/f1/news/vettel-favourite"]),
        claim("Verdict: Ferrari will flop.", urls=["https://www.motorsport.com/f1/news/2011-preview-verdict-ferrari"]),
        claim("Power rankings put McLaren third.", urls=["https://www.autosport.com/f1/news/power-rankings-2011"]),
        claim("Pirelli replaces Bridgestone as tyre supplier.", topic="regulations", kind="fact", tier=1,
              urls=["https://www.planetf1.com/news/pirelli", "https://www.fia.com/news/pirelli-sole-supplier"]))))
    finish(ai)
    run_rounds(client, 1)
    wait_until(client, idle)
    dossier = ok(client.get("/seasons/2011/dossier"))
    [kept] = dossier["claims"]
    assert kept["statement"].startswith("Pirelli") and kept["urls"] == ["https://www.fia.com/news/pirelli-sole-supplier"]
    assert sorted(d["statement"][:3] for d in dossier["dropped"]) == ["Pow", "Sky", "Ver"]
    assert all(d["reasons"] and all(d["reasons"].values()) for d in dossier["dropped"])
    copied = json.dumps(folder_copy(env, 1))
    assert "skysports" not in copied and "verdict" not in copied and "planetf1" not in copied and "power-rankings" not in copied


def test_a_re_run_replaces_its_rounds_entry_in_the_running_list(env, ai, client):
    finish(ai)
    run_rounds(client, 1)
    wait_until(client, idle)
    ok(client.post("/runs/1/rerun", json={"driver": "alonso"}))
    wait_until(client, idle)
    assert ok(client.get("/runs/2"))["status"] == "needs_review"
    [entry] = ok(client.get("/seasons/2011/dossier"))["rounds"]
    assert (entry["round"], entry["run_id"]) == (1, 2)
    assert len(season_calls(ai)) == 1  # the re-run reuses the season's dossier


def test_the_owner_rebuilds_a_season_dossier_on_demand_and_finished_runs_keep_their_copy(env, ai, client):
    ai.reply(SEASON, claude_result(season(claim("Red Bull are favourites."))), once=True)
    ai.reply(SEASON, claude_result(season(claim("McLaren arrive with a new exhaust."), claim("Mercedes are a step behind."))))
    finish(ai)
    run_rounds(client, 1)
    wait_until(client, idle)
    assert ok(client.post("/seasons/2011/dossier/rebuild"))["status"] == "building"
    wait_until(client, lambda q: ok(client.get("/seasons/2011/dossier"))["status"] != "building")
    dossier = ok(client.get("/seasons/2011/dossier"))
    assert dossier["status"] == "ready" and [c["statement"] for c in dossier["claims"]] == ["McLaren arrive with a new exhaust.", "Mercedes are a step behind."]
    assert [r["round"] for r in dossier["rounds"]] == [1]  # the running list survives a rebuild
    assert [c["statement"] for c in folder_copy(env, 1)["claims"]] == ["Red Bull are favourites."]
    run_rounds(client, 2)
    wait_until(client, idle)
    assert len(folder_copy(env, 2)["claims"]) == 2 and len(season_calls(ai)) == 2


def test_the_season_research_failing_twice_fails_the_season_job_with_a_clear_message_and_the_run_waits_resumable(env, ai, client):
    for _ in range(2):
        ai.reply(SEASON, "", exit_code=1, stderr="the CLI crashed", once=True)
    finish(ai)
    run_rounds(client, 1)
    wait_until(client, idle)
    run = ok(client.get("/runs/1"))
    assert run["status"] == "failed" and "season dossier for 2011 failed twice" in run["error"] and "the CLI crashed" in run["error"]
    assert [(s["name"], s["status"]) for s in run["stages"]][:2] == [("season_dossier", "failed"), ("data_sheet", "pending")]
    assert len(season_calls(ai)) == 2
    ok(client.post("/runs/1/resume"))
    wait_until(client, idle)
    run = ok(client.get("/runs/1"))
    assert run["status"] == "needs_review" and stages(run)["season_dossier"]["status"] == "succeeded"
    assert len(season_calls(ai)) == 3 and folder_copy(env, 1)["claims"]
