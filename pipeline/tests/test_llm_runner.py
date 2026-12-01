"""Pipeline API seam: agent calls through the LLM runner (claude and opencode drivers) against the fake AI CLI."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from f1pipeline import bundle, llm, runs
from f1pipeline.app import create_app
from tests.fakes import FakeAICli
from tests.fakes.ai_cli import CLAUDE_NOT_LOGGED_IN, CLAUDE_OFFLINE, CLAUDE_USAGE_LIMIT, claude_result
from tests.test_calendar_api import env  # noqa: F401 (fixture)
from tests.test_runs_api import ok, record_season, run_rounds, wait_until

SCHEMA = {"type": "object", "properties": {"verdict": {"type": "string"}}, "required": ["verdict"], "additionalProperties": False}
JUDGE = llm.Agent(name="judge", prompt="Judge the incident.", schema=SCHEMA)
RESEARCHER = llm.Agent(name="researcher", prompt="Research it.", schema=SCHEMA, tools=("WebSearch", "mcp__source_gate__fetch"),
                       mcp_servers={"source_gate": {"command": "python", "args": ["-m", "gate"]}})


@pytest.fixture
def ai(env, tmp_path):
    config, transport, _ = env
    record_season(transport)
    config.commands = {**config.commands, "claude": FakeAICli(tmp_path / "claude").command, "opencode": FakeAICli(tmp_path / "opencode").command}
    return config, FakeAICli(tmp_path / "claude"), FakeAICli(tmp_path / "opencode")


def with_workflow(monkeypatch, steps):
    """Run the real fetch step (without research), then the given agent steps: steps(ctx). Stands in for the agents ticket 07 adds."""


    def workflow(ctx, fetcher, fastf1):
        bundle.fetch(ctx, fetcher, fastf1)
        steps(ctx)

    monkeypatch.setattr(runs, "workflow", workflow)


@pytest.fixture
def api(ai):
    with TestClient(create_app(ai[0])) as c:
        ok(c.get("/calendar/2011"))
        yield c


def finished(q):
    return not q["queue"]


def agent_steps(run):
    return [s for s in run["steps"] if s["step"] not in ("fetch", "compute")]


def test_claude_driver_runs_print_mode_haiku_json_schema_strict_mcp_no_tools_prompt_on_stdin(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", claude_result({"verdict": "racing incident"}))
    with_workflow(monkeypatch, lambda ctx: ctx.agent(JUDGE, "lap 12", {"lap": 12}))
    run_rounds(api, 1)
    wait_until(api, finished)

    run = ok(api.get("/runs/1"))
    assert run["status"] == "needs_review"
    assert agent_steps(run)[0]["status"] == "succeeded"
    [call] = claude.calls
    argv = call["argv"]
    assert "-p" in argv and argv[argv.index("--model") + 1] == "haiku"
    assert argv[argv.index("--output-format") + 1] == "json"
    assert json.loads(argv[argv.index("--json-schema") + 1]) == SCHEMA
    assert "--strict-mcp-config" in argv and json.loads(argv[argv.index("--mcp-config") + 1]) == {"mcpServers": {}}
    assert argv[argv.index("--tools") + 1] == "" and "--allowedTools" not in argv
    assert argv[argv.index("--disallowedTools") + 1] == "WebFetch"
    assert "Judge the incident." in call["stdin"] and '"lap": 12' in call["stdin"]
    assert "Judge the incident." not in " ".join(argv)


def test_a_granted_agent_gets_only_its_tools_and_mcp_servers_and_never_web_fetch(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", claude_result({"verdict": "found"}))
    with_workflow(monkeypatch, lambda ctx: ctx.agent(RESEARCHER, "q1", {"q": "why"}))
    run_rounds(api, 1)
    wait_until(api, finished)
    argv = claude.calls[0]["argv"]
    assert argv[argv.index("--tools") + 1] == "WebSearch"
    assert argv[argv.index("--allowedTools") + 1] == "WebSearch,mcp__source_gate__fetch"
    assert json.loads(argv[argv.index("--mcp-config") + 1]) == {"mcpServers": {"source_gate": {"command": "python", "args": ["-m", "gate"]}}}
    assert argv[argv.index("--disallowedTools") + 1] == "WebFetch"


def test_opencode_driver_same_interface_prompt_on_stdin_schema_checked_by_our_validator(ai, api, monkeypatch):
    _, claude, opencode = ai
    ok(api.put("/settings/llm", json={"provider": "opencode", "model": "anthropic/claude-haiku-4-5"}))
    opencode.reply("", 'Sure, here it is:\n```json\n{"verdict": "no fault"}\n```\n')
    with_workflow(monkeypatch, lambda ctx: ctx.agent(RESEARCHER, "q1", {"q": "why"}))
    run_rounds(api, 1)
    wait_until(api, finished)
    assert ok(api.get("/runs/1"))["status"] == "needs_review"
    assert claude.calls == []
    [call] = opencode.calls
    assert call["argv"][:3] == ["run", "--model", "anthropic/claude-haiku-4-5"]
    assert "Research it." in call["stdin"] and json.dumps(SCHEMA) in call["stdin"]
    [logged] = ok(api.get("/llm/calls", params={"run_id": 1}))["calls"]
    assert (logged["provider"], logged["model"]) == ("opencode", "anthropic/claude-haiku-4-5")


def test_opencode_reply_failing_the_schema_is_rejected_by_our_validator(ai, api, monkeypatch):
    _, _, opencode = ai
    ok(api.put("/settings/llm", json={"provider": "opencode", "model": "m"}))
    opencode.reply("", '{"verdict": 3}')
    with_workflow(monkeypatch, lambda ctx: ctx.agent(JUDGE, "lap 12", {"lap": 12}))
    run_rounds(api, 1)
    wait_until(api, finished)
    run = ok(api.get("/runs/1"))
    assert run["status"] == "failed" and "InvalidOutput" in run["error"] and len(opencode.calls) == 2


def test_settings_mark_opencode_unverified_and_hold_provider_model_override_concurrency(api):
    s = ok(api.get("/settings/llm"))
    assert (s["provider"], s["model"], s["agent_models"], s["concurrency"]) == ("claude", "haiku", {}, 8)
    assert s["providers"]["opencode"]["note"] == "unverified until installed"
    s = ok(api.put("/settings/llm", json={"provider": "claude", "model": "sonnet", "agent_models": {"writer": "opus"}, "concurrency": 5}))
    assert (s["model"], s["agent_models"], s["concurrency"]) == ("sonnet", {"writer": "opus"}, 5)
    assert api.put("/settings/llm", json={"provider": "gpt", "model": "x"}).status_code == 422
    assert api.put("/settings/llm", json={"provider": "claude", "model": "x", "concurrency": 0}).status_code == 422


def test_per_agent_model_override_is_used_for_that_agent_only(ai, api, monkeypatch):
    _, claude, _ = ai
    ok(api.put("/settings/llm", json={"provider": "claude", "model": "haiku", "agent_models": {"researcher": "sonnet"}}))
    claude.reply("", claude_result({"verdict": "x"}))
    with_workflow(monkeypatch, lambda ctx: (ctx.agent(JUDGE, "a", {}), ctx.agent(RESEARCHER, "b", {})))
    run_rounds(api, 1)
    wait_until(api, finished)
    models = [c["argv"][c["argv"].index("--model") + 1] for c in claude.calls]
    assert models == ["haiku", "sonnet"]


def test_invalid_output_is_retried_once_with_the_validation_error_then_succeeds(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", claude_result({"verdict": 7}), once=True)
    claude.reply("", claude_result({"verdict": "fixed"}))
    with_workflow(monkeypatch, lambda ctx: ctx.agent(JUDGE, "lap 12", {"lap": 12}))
    run_rounds(api, 1)
    wait_until(api, finished)
    assert ok(api.get("/runs/1"))["status"] == "needs_review"
    first, second = claude.calls
    assert "rejected" not in first["stdin"]
    assert "Your previous reply was rejected: 7 is not of type 'string' at verdict" in second["stdin"]


def test_invalid_output_twice_fails_the_step_with_the_error_and_resume_retries_it(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", claude_result({"wrong": True}), once=True)
    claude.reply("", claude_result({"wrong": True}), once=True)
    claude.reply("", claude_result({"verdict": "ok"}))
    with_workflow(monkeypatch, lambda ctx: ctx.agent(JUDGE, "lap 12", {"lap": 12}))
    run_rounds(api, 1)
    wait_until(api, finished)
    run = ok(api.get("/runs/1"))
    [step] = agent_steps(run)
    assert run["status"] == "failed" and step["status"] == "failed"
    assert "'verdict' is a required property" in step["error"]
    ok(api.post("/runs/1/resume"))
    wait_until(api, finished)
    assert ok(api.get("/runs/1"))["status"] == "needs_review" and len(claude.calls) == 3


def test_usage_limit_pauses_the_run_and_queue_and_resume_carries_on(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", claude_result({"verdict": "a"}), once=True)
    claude.reply("", CLAUDE_USAGE_LIMIT, exit_code=1, once=True)
    claude.reply("", claude_result({"verdict": "b"}))
    with_workflow(monkeypatch, lambda ctx: [ctx.agent(JUDGE, f"lap {n}", {"lap": n}) for n in (1, 2, 3)])
    run_rounds(api, 1, 2)
    q = wait_until(api, lambda q: q["stopped"])
    assert q["paused"] and [(r["id"], r["status"]) for r in q["stopped"]] == [(1, "paused_limit")]
    assert "session limit" in q["stopped"][0]["error"]
    assert [r["status"] for r in q["queue"]] == ["queued"]  # round 2 waits
    ok(api.post("/queue/resume"))
    wait_until(api, lambda q: not q["queue"] and not q["stopped"])
    assert [ok(api.get(f"/runs/{i}"))["status"] for i in (1, 2)] == ["needs_review"] * 2
    assert len(claude.calls) == 2 + 2 + 3  # lap 1 was not redone


def test_a_network_failure_from_the_cli_pauses_the_run_offline(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", CLAUDE_OFFLINE, exit_code=1)
    with_workflow(monkeypatch, lambda ctx: ctx.agent(JUDGE, "lap 12", {"lap": 12}))
    run_rounds(api, 1)
    q = wait_until(api, lambda q: q["stopped"])
    assert q["stopped"][0]["status"] == "paused_offline" and len(claude.calls) == 1


def test_not_logged_in_fails_fast_with_a_log_in_message(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", CLAUDE_NOT_LOGGED_IN, exit_code=1)
    with_workflow(monkeypatch, lambda ctx: ctx.agent(JUDGE, "lap 12", {"lap": 12}))
    run_rounds(api, 1)
    q = wait_until(api, lambda q: q["stopped"])
    run = q["stopped"][0]
    assert run["status"] == "failed" and "claude auth login" in run["error"] and len(claude.calls) == 1


def test_concurrency_limit_holds_across_parallel_calls(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", claude_result({"verdict": "x"}), delay=0.4)
    ok(api.put("/settings/llm", json={"provider": "claude", "model": "haiku", "concurrency": 3}))

    def parallel(ctx):
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda n: ctx.agent(JUDGE, f"driver {n}", {"n": n}), range(8)))

    with_workflow(monkeypatch, parallel)
    run_rounds(api, 1)
    wait_until(api, finished, timeout=30)
    assert ok(api.get("/runs/1"))["status"] == "needs_review"
    assert len(claude.calls) == 8 and claude.max_overlap() == 3


def test_every_call_is_logged(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", claude_result({"verdict": "x"}, cost=0.0042))
    with_workflow(monkeypatch, lambda ctx: ctx.agent(JUDGE, "lap 12", {"lap": 12}))
    run_rounds(api, 1)
    wait_until(api, finished)
    [c] = ok(api.get("/llm/calls", params={"run_id": 1}))["calls"]
    assert (c["agent"], c["subject"], c["provider"], c["model"], c["cost_usd"]) == ("judge", "lap 12", "claude", "haiku", 0.0042)
    assert len(c["prompt_sha256"]) == 64 and c["duration_ms"] >= 0 and json.loads(c["raw_output"])["structured_output"] == {"verdict": "x"}


def test_a_prompt_over_32k_characters_goes_through_stdin(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", claude_result({"verdict": "x"}))
    laps = "x" * 40_000
    with_workflow(monkeypatch, lambda ctx: ctx.agent(JUDGE, "big", {"laps": laps}))
    run_rounds(api, 1)
    wait_until(api, finished)
    assert ok(api.get("/runs/1"))["status"] == "needs_review" and laps in claude.calls[0]["stdin"]


def test_json_wrapped_in_text_is_extracted_and_non_json_fails_cleanly(ai, api, monkeypatch):
    _, claude, _ = ai
    envelope = json.loads(claude_result({}))
    del envelope["structured_output"]
    claude.reply("lap-one", json.dumps({**envelope, "result": 'Here you go: {"verdict": "wrapped"} hope that helps'}))
    claude.reply("lap-two", "Error: something odd happened, no json here")
    with_workflow(monkeypatch, lambda ctx: [ctx.agent(JUDGE, lap, {"lap": lap}) for lap in ("lap-one", "lap-two")])
    run_rounds(api, 1)
    wait_until(api, finished)
    run = ok(api.get("/runs/1"))
    assert [s["status"] for s in agent_steps(run)] == ["succeeded", "failed"]
    assert "no JSON" in run["error"]


def test_a_hung_cli_is_killed_by_the_per_call_timeout_and_the_step_can_be_retried(ai, monkeypatch):
    config, claude, _ = ai
    config.llm_timeout = 1.0
    claude.reply("", claude_result({"verdict": "late"}), delay=30, once=True)
    claude.reply("", claude_result({"verdict": "ok"}))
    with_workflow(monkeypatch, lambda ctx: ctx.agent(JUDGE, "lap 12", {"lap": 12}))
    with TestClient(create_app(config)) as api:
        ok(api.get("/calendar/2011"))
        run_rounds(api, 1)
        wait_until(api, finished)
        run = ok(api.get("/runs/1"))
        assert run["status"] == "failed" and "timed out" in run["error"]
        ok(api.post("/runs/1/resume"))
        wait_until(api, finished)
        assert ok(api.get("/runs/1"))["status"] == "needs_review"


def test_settings_test_prompt_checks_the_chosen_provider(ai, api):
    _, claude, _ = ai
    claude.reply("", claude_result({"ok": True}), once=True)
    claude.reply("", CLAUDE_NOT_LOGGED_IN, exit_code=1)
    assert ok(api.post("/settings/llm/test")) == {"ok": True, "output": {"ok": True}}
    res = ok(api.post("/settings/llm/test"))
    assert not res["ok"] and "claude auth login" in res["error"]
    assert [c["agent"] for c in ok(api.get("/llm/calls"))["calls"]] == ["test_prompt", "test_prompt"]
