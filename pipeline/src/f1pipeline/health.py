"""Settings health checks for the local prerequisites."""

import json
import shutil
import subprocess
from pathlib import Path

from f1pipeline import writing


def _run(cmd: list[str], *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess | None:
    """Run a configured command; None when the executable isn't found or hangs."""
    exe = shutil.which(cmd[0])
    if exe is None:
        return None
    try:
        return subprocess.run([exe, *cmd[1:], *args], capture_output=True, text=True, encoding="utf-8", timeout=30, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _check(name: str, status: str, hint: str = "") -> dict:
    return {"name": name, "status": status, "hint": "" if status == "pass" else hint}


def run_checks(commands: dict[str, list[str]], pipeline_dir: Path) -> list[dict]:
    uv = _run(commands["uv"], "--version")
    sync = _run(commands["uv"], "sync", "--check", cwd=pipeline_dir) if uv and uv.returncode == 0 else None

    claude = _run(commands["claude"], "auth", "status", "--json")
    try:
        logged_in = claude is not None and claude.returncode == 0 and json.loads(claude.stdout).get("loggedIn") is True
    except ValueError:
        logged_in = False

    opencode = _run(commands["opencode"], "--version")
    return [
        _check("uv", "pass" if uv and uv.returncode == 0 else "fail", "Install uv: winget install astral-sh.uv"),
        _check(
            "python_dependencies",
            "pass" if sync and sync.returncode == 0 else "fail",
            f"Run `uv sync` in {pipeline_dir}" if uv else "Install uv first, then run `uv sync` in pipeline/",
        ),
        _check(
            "claude",
            "pass" if logged_in else "fail",
            "Run `claude auth login`" if claude is not None else "Install the Claude Code CLI, then run `claude auth login`",
        ),
        _check("opencode", "pass" if opencode and opencode.returncode == 0 else "warn", "Optional: install opencode to use other models"),
    ]


def voice_sample(voice_path: Path) -> dict:
    """The owner's voice sample: without it the Writer works from the voice rules alone and the story uses a default length."""
    return _check("voice_sample", "pass" if writing.sample(voice_path) else "warn",
                  f"Paste your Las Vegas 2026 sample under '## Sample' in {voice_path.name} ({voice_path}); until then the writer"
                  f" uses the voice rules alone and a {writing.DEFAULT_STORY[0]}–{writing.DEFAULT_STORY[1]} sentence race story")
