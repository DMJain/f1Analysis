"""Fake AI CLI: a real executable that stands in for `claude` / `opencode`.

Point the pipeline's command setting at `FakeAICli(tmp_path).command`. Each call
reads the prompt from stdin, replies with the first recorded reply whose `match`
appears in the prompt or argv, and is logged to `calls`.
"""

import json
import sys
from pathlib import Path

SCRIPT = Path(__file__).with_name("fake_ai_cli_main.py")


class FakeAICli:
    def __init__(self, directory: Path):
        self.dir = Path(directory) / "fake_ai_cli"
        self.dir.mkdir(parents=True, exist_ok=True)
        self._replies: list[dict] = []
        self._save()

    @property
    def command(self) -> list[str]:
        return [sys.executable, str(SCRIPT), str(self.dir)]

    def reply(self, match: str, stdout: str = "", *, exit_code: int = 0, stderr: str = "", once: bool = False) -> None:
        """Record a reply. match="" matches every call. once=True: used for one call only."""
        self._replies.append({"match": match, "stdout": stdout, "exit_code": exit_code, "stderr": stderr, "once": once})
        self._save()

    @property
    def calls(self) -> list[dict]:
        log = self.dir / "calls.jsonl"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]

    def _save(self) -> None:
        (self.dir / "replies.json").write_text(json.dumps(self._replies), encoding="utf-8")
