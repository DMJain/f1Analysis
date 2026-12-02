"""Smoke tests for the shared test harness: fake transport, fake AI CLI, and the real-call guard."""

import json
import os
import subprocess

import httpx
import pytest

from tests.fakes import FakeAICli, FakeTransport


def test_fake_transport_serves_recorded_responses_and_logs_requests():
    transport = FakeTransport({"https://api.example/f1/2024.json": {"season": "2024"}})
    with httpx.Client(transport=transport) as client:
        assert client.get("https://api.example/f1/2024.json").json() == {"season": "2024"}
    assert transport.requests == ["https://api.example/f1/2024.json"]


def test_fake_transport_injects_failures_in_order_then_serves():
    url = "https://api.example/f1/2024.json"
    transport = FakeTransport({url: "ok"})
    transport.fail(url, "network", 503, (429, {"Retry-After": "3"}))
    with httpx.Client(transport=transport) as client:
        with pytest.raises(httpx.ConnectError):
            client.get(url)
        assert client.get(url).status_code == 503
        limited = client.get(url)
        assert (limited.status_code, limited.headers["Retry-After"]) == (429, "3")
        assert client.get(url).text == "ok"


def test_fake_transport_offline_fails_every_request():
    transport = FakeTransport({"https://api.example/a": "a"})
    transport.offline = True
    with httpx.Client(transport=transport) as client, pytest.raises(httpx.ConnectError):
        client.get("https://api.example/a")


def test_fake_transport_unrecorded_url_fails_the_test():
    with httpx.Client(transport=FakeTransport()) as client, pytest.raises(pytest.fail.Exception):
        client.get("https://api.example/missing")


def test_fake_ai_cli_replays_by_prompt_match_and_records_calls(tmp_path):
    cli = FakeAICli(tmp_path)
    cli.reply("researcher", stdout=json.dumps({"findings": []}))
    cli.reply("judge", stdout="first", once=True)
    cli.reply("judge", stdout="second")

    def run(prompt):
        return subprocess.run([*cli.command, "-p", "--output-format", "json"], input=prompt, capture_output=True, text=True, encoding="utf-8")

    assert json.loads(run("you are the researcher").stdout) == {"findings": []}
    assert run("you are the judge").stdout == "first"
    assert run("you are the judge").stdout == "second"
    unknown = run("nobody recorded this")
    assert unknown.returncode != 0 and "no recorded response" in unknown.stderr
    assert cli.calls[0] == {"argv": ["-p", "--output-format", "json"], "stdin": "you are the researcher", "cwd": os.getcwd()}
    assert len(cli.calls) == 4


def test_real_network_is_blocked():
    with pytest.raises(pytest.fail.Exception, match="real network"):
        httpx.get("https://api.jolpi.ca/ergast/f1/2024.json")


@pytest.mark.parametrize("cmd", [["claude", "--version"], ["opencode", "--version"], ["gemini", "--version"], ["codex", "--version"]])
def test_real_ai_cli_is_blocked(cmd):
    """Also through the role runner: a preset's executable not pointed at the fake would reach this guard."""
    with pytest.raises(pytest.fail.Exception, match="real AI CLI"):
        subprocess.run(cmd)
