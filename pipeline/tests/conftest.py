"""Guard: any test that reaches the real network or a real AI CLI fails.

pytest.fail raises a BaseException, so code under test catching Exception can't hide it.
"""

import ipaddress
import socket
import subprocess
from pathlib import Path

import pytest

REAL_AI_CLIS = {"claude", "opencode", "gemini", "codex"}  # every executable a preset in ai-roles.yaml can run
_real_getaddrinfo = socket.getaddrinfo
_real_connect = socket.socket.connect
_real_popen_init = subprocess.Popen.__init__


def _is_local(host) -> bool:
    if host in ("localhost", None, ""):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _guarded_getaddrinfo(host, *args, **kwargs):
    if not _is_local(host.decode() if isinstance(host, bytes) else host):
        pytest.fail(f"test tried to reach the real network: {host}")
    return _real_getaddrinfo(host, *args, **kwargs)


def _guarded_connect(self, address):
    if isinstance(address, tuple) and not _is_local(address[0]):
        pytest.fail(f"test tried to reach the real network: {address}")
    return _real_connect(self, address)


def _guarded_popen_init(self, args, *rest, **kwargs):
    first = args if isinstance(args, (str, bytes)) else args[0]
    name = Path(str(first).split()[0] if isinstance(args, str) else str(first)).stem.lower()
    if name in REAL_AI_CLIS:
        pytest.fail(f"test tried to run the real AI CLI: {first}")
    return _real_popen_init(self, args, *rest, **kwargs)


@pytest.fixture(autouse=True)
def no_real_network_or_ai_cli(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _guarded_getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", _guarded_connect)
    monkeypatch.setattr(subprocess.Popen, "__init__", _guarded_popen_init)


@pytest.fixture(autouse=True)
def _one_council_call_per_member_for_the_recorded_grids(monkeypatch):
    """Production splits a member's drivers into calls of four and the Chair's into calls of eight (speed); the recorded grids
    have six or eight drivers and the tests count and fail calls per member, so they keep one call each. The production
    split itself is checked by test_a_full_grid_is_split_into_calls_of_whole_teams_at_most_four_drivers, and a sprint
    weekend's (three a call, unpatched) by test_a_sprint_weekend_is_scored_per_session."""
    from f1pipeline import chair, council
    monkeypatch.setattr(council, "GROUP_MAX", 8)
    monkeypatch.setattr(chair, "CHAIR_DRIVERS", 8)
