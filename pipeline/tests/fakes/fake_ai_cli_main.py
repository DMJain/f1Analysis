"""Entry point run as a subprocess by FakeAICli. argv: <fake dir> <cli args...>."""

import json
import sys
from pathlib import Path

# shortcut: no file locking, so parallel calls can race on once-replies; add a lock when a test runs calls concurrently.


def main() -> int:
    directory = Path(sys.argv[1])
    argv = sys.argv[2:]
    stdin = sys.stdin.buffer.read().decode("utf-8") if not sys.stdin.isatty() else ""
    with (directory / "calls.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps({"argv": argv, "stdin": stdin}) + "\n")

    replies = json.loads((directory / "replies.json").read_text(encoding="utf-8"))
    used_file = directory / "used.json"
    used = set(json.loads(used_file.read_text())) if used_file.exists() else set()
    haystack = stdin + "\n" + " ".join(argv)
    for i, r in enumerate(replies):
        if i in used or r["match"] not in haystack:
            continue
        if r["once"]:
            used_file.write_text(json.dumps(sorted(used | {i})))
        sys.stdout.buffer.write(r["stdout"].encode("utf-8"))
        sys.stderr.buffer.write(r["stderr"].encode("utf-8"))
        return r["exit_code"]
    sys.stderr.write(f"fake AI CLI: no recorded response for argv={argv}\n")
    return 97


if __name__ == "__main__":
    sys.exit(main())
