"""Pipeline API seam: agent calls through the role runner (roles from ai-roles.yaml) against the fake AI CLI."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from f1pipeline import bundle, llm, runs
from f1pipeline.app import Config, create_app
from tests.fakes import FakeAICli
from tests.fakes.ai_cli import CLAUDE_NOT_LOGGED_IN, CLAUDE_OFFLINE, CLAUDE_USAGE_LIMIT, claude_result
from tests.test_ai_roles import write_roles
from tests.test_calendar_api import env  # noqa: F401 (fixture)
from tests.test_runs_api import ok, record_season, run_rounds, wait_until

SCHEMA = {"type": "object", "properties": {"verdict": {"type": "string"}}, "required": ["verdict"], "additionalProperties": False}
JUDGE = llm.Agent(name="judge", prompt="Judge the incident.", schema=SCHEMA)
WRITER = llm.Agent(name="writer", prompt="Write it up.", schema=SCHEMA, role="writer")
RESEARCHER = llm.Agent(name="researcher", prompt="Research it.", schema=SCHEMA, tools=("mcp__source_gate__fetch",), role="research",
                       mcp_servers={"source_gate": {"command": "python", "args": ["-m", "gate"]}})


@pytest.fixture
def ai(env, tmp_path):
    config, transport, _ = env
    record_season(transport)
    config.commands = {**config.commands, "claude": FakeAICli(tmp_path / "claude").command, "opencode": FakeAICli(tmp_path / "opencode").command}
    return config, FakeAICli(tmp_path / "claude"), FakeAICli(tmp_path / "opencode")


def with_workflow(monkeypatch, steps):
    """Run the real fetch step (without research), then the given agent steps: steps(ctx). Stands in for the agents ticket 07 adds."""


    def workflow(ctx):
        bundle.fetch(ctx, ctx.fetcher, ctx.fastf1)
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


def test_a_flag_role_on_the_claude_preset_runs_print_mode_sonnet_json_schema_strict_mcp_file_tools_prompt_on_stdin(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", claude_result({"verdict": "racing incident"}))
    with_workflow(monkeypatch, lambda ctx: ctx.agent(WRITER, "lap 12", {"lap": 12}))
    run_rounds(api, 1)
    wait_until(api, finished)

    run = ok(api.get("/runs/1"))
    assert run["status"] == "needs_review"
    assert agent_steps(run)[0]["status"] == "succeeded"
    [call] = claude.calls
    argv = call["argv"]
    assert "-p" in argv and argv[argv.index("--model") + 1] == "sonnet" and argv[argv.index("--effort") + 1] == "high"
    assert argv[argv.index("--setting-sources") + 1] == "project" and "--bare" not in argv  # fast start, subscription login kept
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk" and "--no-session-persistence" in argv
    assert argv[argv.index("--output-format") + 1] == "json"
    assert json.loads(argv[argv.index("--json-schema") + 1]) == SCHEMA
    assert "--strict-mcp-config" in argv and json.loads(argv[argv.index("--mcp-config") + 1]) == {"mcpServers": {}}
    assert argv[argv.index("--tools") + 1] == "Read,Grep,Glob" and argv[argv.index("--allowedTools") + 1] == "Read(./**),Grep(./**),Glob(./**)"  # file tools, inside the cwd only
    assert argv[argv.index("--disallowedTools") + 1] == "WebFetch"
    assert "Write it up." in call["stdin"] and '"lap":12' in call["stdin"]
    assert "Write it up." not in " ".join(argv)


def test_a_role_gets_its_tools_plus_the_agents_mcp_servers_and_never_web_fetch(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", claude_result({"verdict": "found"}))
    with_workflow(monkeypatch, lambda ctx: (ctx.agent(RESEARCHER, "q1", {"q": "why"}), ctx.agent(JUDGE, "lap 1", {})))
    run_rounds(api, 1)
    wait_until(api, finished)
    member = claude.calls[1]["argv"]
    assert member[member.index("--tools") + 1] == "Read,Grep,Glob"  # the role grants file tools only
    argv = claude.calls[0]["argv"]
    assert argv[argv.index("--tools") + 1] == "WebSearch"
    assert argv[argv.index("--allowedTools") + 1] == "WebSearch,mcp__source_gate__fetch"
    assert json.loads(argv[argv.index("--mcp-config") + 1]) == {"mcpServers": {"source_gate": {"command": "python", "args": ["-m", "gate"]}}}
    assert argv[argv.index("--disallowedTools") + 1] == "WebFetch"


def test_a_role_switched_to_the_opencode_preset_gets_its_command_and_its_last_text_event_is_read(ai, api, monkeypatch, tmp_path):
    config, claude, opencode = ai
    write_roles(config, tmp_path, research={"preset": "opencode", "model": "anthropic/claude-haiku-4-5"})
    events = [{"type": "step_start"}, {"type": "text", "part": {"text": '{"verdict": "draft"}'}},
              {"type": "text", "part": {"text": 'Sure, here it is:\n```json\n{"verdict": "no fault"}\n```\n'}}, {"type": "step_finish"}]
    opencode.reply("", "\n".join(json.dumps(e) for e in events))
    seen = []
    with_workflow(monkeypatch, lambda ctx: seen.append(ctx.agent(RESEARCHER, "q1", {"q": "why"})))
    run_rounds(api, 1)
    wait_until(api, finished)
    assert ok(api.get("/runs/1"))["status"] == "needs_review"
    assert seen == [{"verdict": "no fault"}] and claude.calls == []
    [call] = opencode.calls
    assert call["argv"] == ["run", "--model", "anthropic/claude-haiku-4-5", "--format", "json"]
    assert "Research it." in call["stdin"] and json.dumps(SCHEMA) in call["stdin"]
    [logged] = ok(api.get("/llm/calls", params={"run_id": 1}))["calls"]
    assert (logged["role"], logged["provider"], logged["model"]) == ("research", "opencode", "anthropic/claude-haiku-4-5")
    [step] = agent_steps(ok(api.get("/runs/1")))
    assert step["status"] == "succeeded"


def test_a_prompt_role_with_bad_json_is_retried_once_then_fails_with_invalid_output(ai, api, monkeypatch, tmp_path):
    config, _, opencode = ai
    write_roles(config, tmp_path, council_member={"preset": "opencode", "model": "m"})
    opencode.reply("", '{"verdict": 3}')
    with_workflow(monkeypatch, lambda ctx: ctx.agent(JUDGE, "lap 12", {"lap": 12}))
    run_rounds(api, 1)
    wait_until(api, finished)
    run = ok(api.get("/runs/1"))
    assert run["status"] == "failed" and "InvalidOutput" in run["error"] and len(opencode.calls) == 2
    assert json.dumps(SCHEMA) in opencode.calls[0]["stdin"]
    assert "Your previous reply was rejected: 3 is not of type 'string'" in opencode.calls[1]["stdin"]


def test_each_role_runs_on_its_own_model(ai, api, monkeypatch, tmp_path):
    config, claude, _ = ai
    write_roles(config, tmp_path, research={"model": "opus"})
    claude.reply("", claude_result({"verdict": "x"}))
    with_workflow(monkeypatch, lambda ctx: (ctx.agent(JUDGE, "a", {}), ctx.agent(RESEARCHER, "b", {})))
    run_rounds(api, 1)
    wait_until(api, finished)
    models = [c["argv"][c["argv"].index("--model") + 1] for c in claude.calls]
    assert models == ["sonnet", "opus"]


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


def test_a_roles_concurrency_limit_holds_across_parallel_calls(ai, api, monkeypatch, tmp_path):
    config, claude, _ = ai
    # each call outlasts a slow process start on a loaded machine, so three really are in flight together
    claude.reply("", claude_result({"verdict": "x"}), delay=3)
    write_roles(config, tmp_path, council_member={"concurrency": 3})

    def parallel(ctx):
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda n: ctx.agent(JUDGE, f"driver {n}", {"n": n}), range(8)))

    with_workflow(monkeypatch, parallel)
    run_rounds(api, 1)
    wait_until(api, finished, timeout=180)
    assert ok(api.get("/runs/1"))["status"] == "needs_review"
    assert len(claude.calls) == 8 and claude.max_overlap() == 3


def test_every_call_is_logged_with_role_resolved_command_model_duration_and_startup_and_the_run_records_its_roles(ai, api, monkeypatch):
    _, claude, _ = ai
    claude.reply("", claude_result({"verdict": "x"}, cost=0.0042, duration_ms=0))
    with_workflow(monkeypatch, lambda ctx: ctx.agent(JUDGE, "lap 12", {"lap": 12}))
    run_rounds(api, 1)
    wait_until(api, finished)
    [c] = ok(api.get("/llm/calls", params={"run_id": 1}))["calls"]
    assert (c["agent"], c["subject"], c["provider"], c["model"], c["cost_usd"]) == ("judge", "lap 12", "claude", "sonnet", 0.0042)
    assert len(c["prompt_sha256"]) == 64 and c["duration_ms"] >= 0 and json.loads(c["raw_output"])["structured_output"] == {"verdict": "x"}
    assert c["role"] == "council_member" and json.loads(c["command"]) == [*claude.command, *claude.calls[0]["argv"]]
    assert c["startup_ms"] == c["duration_ms"]  # the CLI reported no time of its own, so all of it was startup
    run = ok(api.get("/runs/1"))
    assert run["roles"]["chair"]["model"] == "sonnet" and run["roles"]["writer"]["command"].startswith("claude -p --model sonnet")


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


def test_a_hung_cli_is_killed_at_its_roles_time_budget_and_the_step_can_be_retried(ai, monkeypatch, tmp_path):
    config, claude, _ = ai
    write_roles(config, tmp_path, council_member={"time_budget": 10})  # room for a slow process start on a loaded machine
    claude.reply("", claude_result({"verdict": "late"}), delay=600, once=True)
    claude.reply("", claude_result({"verdict": "ok"}))
    with_workflow(monkeypatch, lambda ctx: ctx.agent(JUDGE, "lap 12", {"lap": 12}))
    with TestClient(create_app(config)) as api:
        ok(api.get("/calendar/2011"))
        run_rounds(api, 1)
        wait_until(api, finished, timeout=180)  # well short of the hung call's 600 s: it was killed
        run = ok(api.get("/runs/1"))
        assert run["status"] == "failed" and "over its 10s time budget and was killed" in run["error"]
        ok(api.post("/runs/1/resume"))
        wait_until(api, finished, timeout=180)
        assert ok(api.get("/runs/1"))["status"] == "needs_review"


@pytest.mark.parametrize("answers, retry_timeout, expected", [
    ([{"n": 1}, {"n": -1}], False, {"n": 1}),  # an invalid retry: the incomplete first answer is kept
    ([{"n": -1}, {"n": -1}], False, llm.InvalidOutput),
    ([llm.TimedOut("slow"), {"n": 2}], True, {"n": 2}),
    ([llm.TimedOut("slow"), llm.TimedOut("slow")], True, llm.TimedOut),
    ([llm.TimedOut("slow"), {"n": 2}], False, llm.TimedOut),
])
def test_incomplete_fallback_and_timeout_retry(monkeypatch, tmp_path, answers, retry_timeout, expected):
    replies = iter(answers)

    def attempt(*args):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(llm, "_attempt", attempt)
    agent = llm.Agent(name="a", prompt="", schema={}, retry_timeout=retry_timeout,
                      check=lambda out: "bad" if out["n"] < 0 else llm.Incomplete("more") if out["n"] == 1 else None)
    config = Config(data_dir=tmp_path)
    if isinstance(expected, type):
        with pytest.raises(expected):
            llm.call(config, agent, "s", {})
    else:
        assert llm.call(config, agent, "s", {}) == expected
