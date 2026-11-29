"""Pipeline API seam: startup, storage, framework sync and health checks in Settings."""

import json
import sys
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from f1pipeline import server
from f1pipeline.app import Config, create_app
from f1pipeline.framework import FrameworkError
from tests.fakes import FakeAICli

REPO = Path(__file__).resolve().parents[2]
DOC = REPO / "F1 Retrospective Rating Framework (2010–).md"
NUMBERS = REPO / "framework.yaml"
VOICE = REPO / "voice.md"
CHANGED = "framework changed: check numbers file"


def ok_cmd(code=0):
    return [sys.executable, "-c", f"import sys; sys.exit({code})"]


@pytest.fixture
def setup(tmp_path):
    doc = tmp_path / DOC.name
    doc.write_bytes(DOC.read_bytes())
    claude = FakeAICli(tmp_path / "claude")
    claude.reply("auth status", json.dumps({"loggedIn": True}))
    opencode = FakeAICli(tmp_path / "opencode")
    opencode.reply("--version", "1.0.0")
    voice = tmp_path / "voice.md"
    voice.write_text(VOICE.read_text(encoding="utf-8").replace("<!-- The owner's", "So that was Vegas. <!-- The owner's"), encoding="utf-8")
    config = Config(
        doc_path=doc,
        numbers_path=NUMBERS,
        voice_path=voice,
        data_dir=tmp_path / "data",
        commands={"uv": ok_cmd(), "claude": claude.command, "opencode": opencode.command},
    )
    return config, claude


def client(config):
    return TestClient(create_app(config))


def test_first_start_creates_database_in_data_folder(setup):
    config, _ = setup
    client(config)
    assert (config.data_dir / "f1.sqlite3").exists()


def test_unconfirmed_doc_warns_until_confirmed_in_sync(setup):
    config, _ = setup
    api = client(config)
    status = api.get("/settings/framework").json()
    assert status["warning"] == CHANGED

    api.post("/settings/framework/confirm")
    status = api.get("/settings/framework").json()
    assert status["warning"] is None
    assert status["confirmed_doc_sha256"] == status["doc_sha256"]


def test_confirmation_survives_restart_and_doc_edit_warns_again(setup):
    config, _ = setup
    client(config).post("/settings/framework/confirm")

    restarted = client(config)
    assert restarted.get("/settings/framework").json()["warning"] is None

    config.doc_path.write_text(config.doc_path.read_text(encoding="utf-8") + "\nedit\n", encoding="utf-8")
    assert restarted.get("/settings/framework").json()["warning"] == CHANGED


def test_invalid_numbers_file_stops_startup_naming_key_and_section(setup, tmp_path):
    config, _ = setup
    data = yaml.safe_load(NUMBERS.read_text(encoding="utf-8"))
    del data["stakes_multiplier"]
    config.numbers_path = tmp_path / "bad.yaml"
    config.numbers_path.write_text(yaml.safe_dump(data), encoding="utf-8")

    with pytest.raises(FrameworkError, match=r"stakes_multiplier \(§5.2\)"):
        create_app(config)
    with pytest.raises(SystemExit, match=r"stakes_multiplier \(§5.2\)"):
        server.serve(config)


def test_server_binds_to_localhost_only(setup, monkeypatch):
    config, _ = setup
    seen = {}
    monkeypatch.setattr(server.uvicorn, "run", lambda app, **kw: seen.update(kw))
    server.serve(config)
    assert seen["host"] == "127.0.0.1"


def checks(config):
    return {c["name"]: c for c in client(config).get("/settings/health").json()["checks"]}


def test_health_checks_all_pass(setup):
    config, _ = setup
    result = checks(config)
    assert set(result) == {"uv", "python_dependencies", "claude", "opencode", "voice_sample"}
    assert {c["status"] for c in result.values()} == {"pass"}


def test_an_empty_voice_sample_slot_warns_that_the_writer_works_from_the_rules_alone(setup):
    config, _ = setup
    config.voice_path.write_text(VOICE.read_text(encoding="utf-8"), encoding="utf-8")  # the repo's voice.md: the slot is still empty
    result = checks(config)["voice_sample"]
    assert result["status"] == "warn" and "voice.md" in result["hint"]


def test_claude_not_logged_in_fails_with_login_hint(setup, tmp_path):
    config, _ = setup
    claude = FakeAICli(tmp_path / "claude2")
    claude.reply("auth status", json.dumps({"loggedIn": False}))
    config.commands["claude"] = claude.command
    result = checks(config)["claude"]
    assert result["status"] == "fail"
    assert "claude auth login" in result["hint"]


def test_missing_tools_fail_but_missing_opencode_only_warns(setup):
    config, _ = setup
    config.commands.update(uv=["no-such-uv-xyz"], claude=["no-such-claude-xyz"], opencode=["no-such-opencode-xyz"])
    result = checks(config)
    assert result["uv"]["status"] == "fail" and "uv" in result["uv"]["hint"]
    assert result["python_dependencies"]["status"] == "fail"
    assert result["claude"]["status"] == "fail"
    assert result["opencode"]["status"] == "warn"


def test_unsynced_dependencies_fail_with_sync_hint(setup):
    config, _ = setup
    # fake uv: --version works, `sync --check` reports out of sync
    config.commands["uv"] = [sys.executable, "-c", "import sys; sys.exit(1 if 'sync' in sys.argv else 0)"]
    result = checks(config)
    assert result["uv"]["status"] == "pass"
    assert result["python_dependencies"]["status"] == "fail"
    assert "uv sync" in result["python_dependencies"]["hint"]
