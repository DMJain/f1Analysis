"""Pipeline API seam: AI roles from the repo-root config file (ai-roles.yaml), run through the role runner against the fake AI CLI."""

import json

import pytest
import yaml
from fastapi.testclient import TestClient

from f1pipeline import roles
from f1pipeline.app import create_app
from tests.fakes import FakeAICli
from tests.fakes.ai_cli import claude_result
from tests.test_calendar_api import env  # noqa: F401 (fixture)
from tests.test_runs_api import ok

ROLES = ("research", "research_facts", "season_research", "retriever", "council_member", "chair", "writer", "verifier", "judge")


def write_roles(config, tmp_path, presets=None, **changes):
    """Copy the repo's roles file to tmp with each role's fields changed (role=dict of fields; None deletes the role)."""
    data = yaml.safe_load(roles.DEFAULT_PATH.read_text(encoding="utf-8"))
    for name, fields in changes.items():
        if fields is None:
            del data["roles"][name]
        else:
            data["roles"][name] = {**data["roles"].get(name, {}), **fields}
    data["presets"].update(presets or {})
    config.roles_path = tmp_path / "ai-roles.yaml"
    config.roles_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def test_settings_list_every_role_from_the_file_with_search_on_haiku_judging_on_sonnet_and_the_chair_on_opus(env):
    config, _, _ = env
    with TestClient(create_app(config)) as api:
        listed = ok(api.get("/settings/roles"))
    assert listed["error"] is None
    by_name = {r["name"]: r for r in listed["roles"]}
    assert tuple(by_name) == ROLES
    assert {n: (r["preset"], r["model"]) for n, r in by_name.items()} == {n: ("claude", {"chair": "opus", "research_facts": "sonnet", "council_member": "sonnet", "verifier": "sonnet", "judge": "sonnet", "writer": "sonnet"}.get(n, "haiku")) for n in ROLES}
    assert by_name["chair"]["effort"] == "medium"
    chair = by_name["chair"]["command"]
    assert chair.startswith("claude -p --model opus --effort medium") and "--bare" not in chair


def test_no_role_may_take_longer_per_call_than_its_stage_may_take():
    budgets = yaml.safe_load((roles.DEFAULT_PATH.parent / "framework.yaml").read_text(encoding="utf-8"))["stage_budgets"]
    stage = {"research": "weekend_research", "research_facts": "weekend_research", "season_research": "season_dossier", "retriever": "evidence",
             "council_member": "council", "chair": "chair", "writer": "writer", "verifier": "weekend_research", "judge": "chair"}
    assert {n: r["time_budget"] <= budgets[stage[n]] for n, r in roles.load().items()} == {n: True for n in ROLES}


@pytest.mark.parametrize("changes, named", [
    ({"referee": {"preset": "claude", "model": "haiku", "effort": "low", "tools": [], "time_budget": 60, "concurrency": 1}}, r"roles\.referee is not a role"),
    ({"chair": {"model": None}}, r"roles\.chair\.model is missing"),
    ({"writer": None}, r"roles\.writer is missing"),
    ({"chair": {"preset": "deepseek"}}, r"roles\.chair\.preset 'deepseek' is not a preset"),
    ({"writer": {"schema": "maybe"}}, r"roles\.writer\.schema must be one of flag, prompt"),
    ({"writer": {"concurrency": 0}}, r"roles\.writer\.concurrency must be a whole number"),
    ({"writer": {"command": ["claude", "{modle}"]}}, r"roles\.writer\.command has an unknown placeholder \{modle\}"),
])
def test_an_invalid_roles_file_is_refused_at_startup_naming_the_field(env, tmp_path, changes, named):
    config, _, _ = env
    write_roles(config, tmp_path, **changes)
    with pytest.raises(roles.RolesError, match=named):
        create_app(config)


def test_each_role_is_health_checked_with_a_tiny_schema_call_and_a_broken_one_says_why_without_crashing(env, tmp_path):
    config, _, _ = env
    claude, gemini = FakeAICli(tmp_path / "claude"), FakeAICli(tmp_path / "gemini")
    claude.reply("", claude_result({"ok": True}))
    gemini.reply("", json.dumps({"error": {"type": "AuthError", "message": "Not logged in", "code": 401}}), exit_code=41)
    config.commands = {**config.commands, "claude": claude.command, "gemini": gemini.command, "codex": ["no-such-codex-xyz"]}
    write_roles(config, tmp_path, chair={"preset": "gemini", "model": "gemini-2.5-pro"}, retriever={"preset": "codex", "model": "gpt-5"})
    with TestClient(create_app(config)) as api:
        checks = {n: ok(api.post(f"/settings/roles/{n}/check")) for n in ROLES}
        assert {n for n, c in checks.items() if c == {"ok": True, "output": {"ok": True}}} == {"research", "research_facts", "season_research", "council_member", "writer", "verifier", "judge"}
        assert json.loads(claude.calls[0]["argv"][claude.calls[0]["argv"].index("--json-schema") + 1])["required"] == ["ok"]
        assert "NotLoggedIn" in checks["chair"]["error"] and "log in" in checks["chair"]["error"]
        assert "no-such-codex-xyz not found" in checks["retriever"]["error"] and "roles.retriever.command" in checks["retriever"]["error"]
        assert api.post("/settings/roles/referee/check").status_code == 404
        health = {r["name"]: r["health"] for r in ok(api.get("/settings/roles"))["roles"]}  # each role's last check, kept
        assert health["research"]["ok"] and health["research"]["at"] and health["research"]["error"] is None
        assert not health["chair"]["ok"] and "Not logged in" in health["chair"]["error"]

        config.roles_path.write_text("roles: [", encoding="utf-8")  # broken after startup: shown, never a crash
        listed = ok(api.get("/settings/roles"))
        assert listed["roles"] == [] and "ai-roles.yaml" in listed["error"]
        broken = ok(api.post("/settings/roles/chair/check"))
        assert not broken["ok"] and "RolesError" in broken["error"]


@pytest.mark.parametrize("preset", ["claude", "opencode", "gemini", "codex"])
def test_a_role_whose_cli_is_not_pointed_at_the_fake_fails_the_test_through_the_guard(env, tmp_path, preset):
    config, _, _ = env
    config.commands = {"uv": ["uv"]}  # no executable redirected to the fake AI CLI
    write_roles(config, tmp_path, chair={"preset": preset, "model": "m"})
    api = TestClient(create_app(config))  # no worker: the guard's BaseException would take the lifespan portal down with it
    with pytest.raises(pytest.fail.Exception, match="real AI CLI"):
        api.post("/settings/roles/chair/check")


@pytest.mark.parametrize("preset, model, stdout, argv", [
    ("gemini", "gemini-2.5-flash", json.dumps({"response": 'Here: {"ok": true}', "stats": {}}),
     ["--model", "gemini-2.5-flash", "--output-format", "json"]),  # no tools: the optional --allowed-tools group is left out
    ("codex", "gpt-5", '{"ok": true}', ["exec", "--model", "gpt-5", "-c", "model_reasoning_effort=medium", "--output-schema"]),
])
def test_a_role_switched_to_the_gemini_or_codex_preset_gets_its_command_and_its_answer_read(env, tmp_path, preset, model, stdout, argv):
    config, _, _ = env
    cli = FakeAICli(tmp_path / preset)
    cli.reply("", stdout)  # the codex fake writes this to --output-last-message, as codex does, and prints nothing
    config.commands = {**config.commands, preset: cli.command}
    write_roles(config, tmp_path, chair={"preset": preset, "model": model, "tools": []})
    with TestClient(create_app(config)) as api:
        assert ok(api.post("/settings/roles/chair/check")) == {"ok": True, "output": {"ok": True}}
    [call] = cli.calls
    assert "--allowed-tools" not in call["argv"] and call["argv"][:len(argv)] == argv and 'Reply with {"ok": true}.' in call["stdin"]
