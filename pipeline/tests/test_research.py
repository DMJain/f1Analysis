"""Pipeline API seam: initial research, owner observations and the Sources tab (spec: Source gate, Workflow step 3)."""

import json

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from f1pipeline import bundle, research, runs, source_gate, storage
from f1pipeline.app import create_app
from f1pipeline.framework import load_framework
from tests.fakes import FakeAICli
from tests.fakes.ai_cli import claude_result
from tests.test_calendar_api import env  # noqa: F401 (fixture)
from tests.test_runs_api import idle, ok, record_season, run_rounds, wait_until

A, B = "https://www.racer.com/2011/03/27/report/", "https://www.autosport.com/f1/news/2011-australia/"
UNFETCHED = "https://www.motorsport.com/f1/news/never-read/"


@pytest.fixture
def api(env, tmp_path, monkeypatch):
    config, transport, _ = env
    record_season(transport)
    ai = FakeAICli(tmp_path / "ai")  # same directory as the env default: replaces its replies
    # shortcut: research is no stage yet (the weekend research stage replaces it); run it after the fetch to keep it tested
    monkeypatch.setattr(runs, "workflow", lambda ctx: research.initial(ctx, bundle.fetch(ctx, ctx.fetcher, ctx.fastf1)))
    with TestClient(create_app(config)) as c:
        ok(c.get("/calendar/2011"))
        yield c, ai, config


def researcher_input(call) -> dict:
    return json.loads(call["stdin"].split("\nInput:\n", 1)[1])


def page(published="2011-03-28"):
    return httpx.Response(200, headers={"content-type": "text/html"},
                          content=f'<html><head><title>Report</title><meta property="article:published_time" content="{published}"></head><body>Vettel won.</body></html>'.encode())


def test_the_researcher_gets_web_search_and_the_gate_fetch_only_with_rubric_text_from_the_doc(api):
    c, ai, config = api
    ai.reply("", claude_result({"findings": []}))
    run_rounds(c, 1)
    wait_until(c, idle)
    assert ok(c.get("/runs/1"))["status"] == "needs_review"
    [call] = [x for x in ai.calls if "You are the Researcher" in x["stdin"]]
    argv = call["argv"]
    assert argv[argv.index("--tools") + 1] == "WebSearch"
    assert argv[argv.index("--allowedTools") + 1] == "WebSearch,mcp__source_gate__fetch"
    assert argv[argv.index("--disallowedTools") + 1] == "WebFetch"
    gate = json.loads(argv[argv.index("--mcp-config") + 1])["mcpServers"]["source_gate"]
    assert gate["args"][:2] == ["-m", "f1pipeline.source_gate"] and gate["args"][-2:] == ["--run", "1"]
    fw = load_framework(config.doc_path, config.numbers_path)
    assert fw.section("§15.4").rstrip() in call["stdin"] and fw.section("§14.3").rstrip() in call["stdin"]


def test_initial_questions_are_the_checklist_items_the_bundle_left_unknown_for_the_era(api):
    c, ai, _ = api
    ai.reply("", claude_result({"findings": []}))
    run_rounds(c, 1)
    wait_until(c, idle)
    questions = [q["question"] for q in researcher_input(ai.calls[0])["questions"]]
    asked = lambda item: any(q.startswith(item) for q in questions)
    # 2011: Jolpica covers results, qualifying, laps and pit stops; no FastF1 timing before 2018
    assert not asked("Grid, results") and not asked("Lap times") and not asked("Pit stops")
    assert asked("Tyre compounds and stints") and asked("Weather") and asked("Stewards' decisions") and asked("Practice long runs")
    assert not asked("Incident footage")


def test_owner_observations_are_stored_per_round_sent_as_hints_and_kept_as_unverified_tier_3_claims(api):
    c, ai, _ = api
    ai.reply("", claude_result({"findings": []}))
    ok(c.put("/calendar/2011/1/observations", json={"text": "Vettel's KERS failed early\n\n Webber had floor damage "}))
    rounds = ok(c.get("/calendar/2011"))["rounds"]
    assert [r["observations"] for r in rounds] == ["Vettel's KERS failed early\n\n Webber had floor damage ", "", ""]
    run_rounds(c, 1)
    wait_until(c, idle)
    questions = [q["question"] for q in researcher_input(ai.calls[0])["questions"]]
    assert any("Vettel's KERS failed early" in q for q in questions) and any("Webber had floor damage" in q for q in questions)
    owner = [f for f in ok(c.get("/runs/1/findings"))["findings"] if f["origin"] == "owner"]
    assert [(f["statement"], f["kind"], f["tier"], f["status"]) for f in owner] == [
        ("Vettel's KERS failed early", "claim", 3, "unverified"), ("Webber had floor damage", "claim", 3, "unverified")]


def test_findings_are_checked_against_the_runs_fetch_log_and_the_sources_tab_lists_them_with_their_judgments(api, env, monkeypatch):
    c, ai, config = api
    _, transport, _ = env
    real = runs.workflow

    def workflow(ctx):
        real(ctx)
        ctx.step("driver_judge", "vettel", {}, lambda: {"cites": ["F1"]})  # a judgment citing finding F1

    monkeypatch.setattr(runs, "workflow", workflow)
    source = lambda url, country: {"url": url, "tier": 2, "outlet": url.split("/")[2], "outlet_country": country, "quote": "Vettel won.", "date": "2011-03-27"}
    ai.reply("", claude_result({"findings": [
        {"question": 1, "kind": "fact", "statement": "Vettel won from pole.", "subject": "vettel", "subject_country": "Germany",
         "sources": [source(A, "USA"), source(B, "UK")]},
        {"question": 2, "kind": "fact", "statement": "It rained.", "subject": None, "subject_country": None,
         "sources": [source(A, "USA"), source(UNFETCHED, "UK")]},
    ]}))
    ok(c.post("/queue/pause"))
    run_rounds(c, 1)
    transport.add(A, page())
    transport.add(B, page())
    numbers = yaml.safe_load(config.numbers_path.read_text(encoding="utf-8"))
    gate = source_gate.Gate(numbers, config.db_path, 1, transport)  # what the researcher's MCP fetches would log
    gate.fetch(A), gate.fetch(B), gate.fetch("https://www.skysports.com/f1/x")
    ok(c.post("/queue/resume"))
    wait_until(c, idle)

    found = ok(c.get("/runs/1/findings"))["findings"]
    assert [(f["id"], f["kind"], f["tier"], f["status"]) for f in found] == [("F1", "fact", 2, "verified"), ("F2", "fact", 2, "unverified")]
    assert [s["url"] for s in found[0]["sources"]] == [A, B]
    assert any("not fetched" in r for r in found[1]["reasons"])
    assert found[0]["used_by"] == [{"step": "driver_judge", "subject": "vettel"}] and found[1]["used_by"] == []
    assert found[0]["question"].startswith(researcher_input(ai.calls[0])["questions"][0]["question"])
    with storage.connect(config.db_path) as conn:  # what scoring and publishing read: unverified findings never appear
        assert [f["id"] for f in research.verified(conn, 1)] == ["F1"]
    log = ok(c.get("/runs/1/fetch-log"))["fetches"]
    assert [(e["url"], e["status"]) for e in log] == [(A, "allowed"), (B, "allowed"), ("https://www.skysports.com/f1/x", "refused")]
