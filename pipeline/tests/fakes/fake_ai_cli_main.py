"""Entry point run as a subprocess by FakeAICli. argv: <fake dir> <cli args...>."""

import json
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def locked(directory: Path):
    """Cross-process lock so parallel calls don't race on once-replies or the call log."""
    lock = directory / "lock"
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL)
            break
        except (FileExistsError, PermissionError):  # Windows: PermissionError while the lock file is being deleted
            time.sleep(0.005)
    try:
        yield
    finally:
        os.close(fd)
        os.remove(lock)


def main() -> int:
    directory = Path(sys.argv[1])
    argv = sys.argv[2:]
    stdin = sys.stdin.buffer.read().decode("utf-8") if not sys.stdin.isatty() else ""
    haystack = stdin + "\n" + " ".join(argv)
    with locked(directory):
        with (directory / "calls.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps({"argv": argv, "stdin": stdin, "cwd": os.getcwd(), "start": time.time(), "pid": os.getpid()}) + "\n")
        replies = json.loads((directory / "replies.json").read_text(encoding="utf-8"))
        used_file = directory / "used.json"
        used = set(json.loads(used_file.read_text())) if used_file.exists() else set()
        reply = next(((i, r) for i, r in enumerate(replies) if i not in used and r["match"] in haystack), None)
        if reply and reply[1]["once"]:
            used_file.write_text(json.dumps(sorted(used | {reply[0]})))
    if reply is None:
        sys.stderr.write(f"fake AI CLI: no recorded response for argv={argv}\n")
        return 97
    r = reply[1]
    time.sleep(r.get("delay", 0))
    with locked(directory), (directory / "ends.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps({"pid": os.getpid(), "end": time.time()}) + "\n")
    if "--output-last-message" in argv:  # like `codex exec`: the answer goes to that file, not stdout
        Path(argv[argv.index("--output-last-message") + 1]).write_text(r["stdout"], encoding="utf-8")
    else:
        sys.stdout.buffer.write(r["stdout"].encode("utf-8"))
    sys.stderr.buffer.write(r["stderr"].encode("utf-8"))
    return r["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
