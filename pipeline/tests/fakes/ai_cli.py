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

    def reply(self, match: str, stdout: str = "", *, exit_code: int = 0, stderr: str = "", once: bool = False, delay: float = 0) -> None:
        """Record a reply. match="" matches every call. once=True: used for one call only. delay: seconds before replying."""
        self._replies.append({"match": match, "stdout": stdout, "exit_code": exit_code, "stderr": stderr, "once": once, "delay": delay})
        self._save()

    @property
    def calls(self) -> list[dict]:
        """[{"argv": [...], "stdin": "..."}] in call order."""
        return [{"argv": c["argv"], "stdin": c["stdin"]} for c in self._log("calls.jsonl")]

    def max_overlap(self) -> int:
        """Most calls that were in flight at the same moment."""
        starts = [(c["start"], 1) for c in self._log("calls.jsonl")]
        events = sorted(starts + [(e["end"], -1) for e in self._log("ends.jsonl")])
        live = peak = 0
        for _, d in events:
            live += d
            peak = max(peak, live)
        return peak

    def _log(self, name: str) -> list[dict]:
        log = self.dir / name
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []

    def _save(self) -> None:
        (self.dir / "replies.json").write_text(json.dumps(self._replies), encoding="utf-8")


# Recorded `claude -p --output-format json` envelopes (shape from the SDK result message; see notes/claude-cli.md).
def claude_result(structured_output, cost: float = 0.0012, duration_ms: int = 900) -> str:
    """duration_ms: the time the CLI reports for the call itself (wall time minus this is startup)."""
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": json.dumps(structured_output),
                       "structured_output": structured_output, "total_cost_usd": cost, "duration_ms": duration_ms, "num_turns": 1})


def claude_error(text: str, api_error_status=None) -> str:
    return json.dumps({"type": "result", "subtype": "success", "is_error": True, "result": text,
                       "api_error_status": api_error_status, "total_cost_usd": 0, "num_turns": 1})


# shortcut: these error texts come from the docs (code.claude.com/docs/en/errors), not a captured real run; the pilot must capture
# a real usage-limit / logged-out / offline envelope and replace them (and adjust f1pipeline.llm.classify if they differ).
CLAUDE_USAGE_LIMIT = claude_error("You've hit your session limit · resets 3pm", 429)
CLAUDE_NOT_LOGGED_IN = claude_error("Not logged in · Please run /login")
CLAUDE_OFFLINE = claude_error("API Error: Connection error. (getaddrinfo ENOTFOUND api.anthropic.com)")


# Recorded agent replies. They match on the start of each agent's prompt.
JUDGE, WRITER = "You are the Driver judge", "You are the Writer"
CONTEXT, EVENTS = "You are the Context agent", "You are the Events agent"
BENCHMARK = "You are the Benchmark"
PASSES, INCIDENTS = "You are the Pass classifier", "You are the Incident judge"
TEAM_JUDGE, TEAM_WRITER = "You are the Team judge", "You are the Team writer"
STEWARDS = "You are the Steward reviewer"
RACE_JUDGE, RACE_WRITER = "You are the Race judge", "You are the Race writer"
AUDITOR = "You are the Auditor"
RACE_CATEGORIES = ("fight_for_win", "battles", "unpredictability", "strategic_intrigue", "stakes", "significance")
CATEGORIES = ("racecraft", "damage_management", "tyre_energy", "adaptability", "racing_iq")


def judgment(status="rated", reason=None, **values) -> dict:
    """A Driver judge reply: categories named in values are relevant with that value, the rest N/A."""
    return {
        "status": status, "status_reason": reason,
        "categories": {c: {"relevant": True, "value": values[c], "note": f"{c}: judged from the data", "cites": ["pace.drivers"]}
                       if c in values else {"relevant": False, "value": None, "note": "not relevant this session", "cites": ["position_changes"]} for c in CATEGORIES},
        "read": "a tidy, controlled session", "teammate_strength": {"estimate": "similar", "note": "close on one-lap and race pace"},
        "cites": ["expected", "pace.drivers"],
    }


def team_judgment(failures=(), notes=None, **scores) -> dict:
    """A Team judge reply: each judged category scored (default 6) with a note; failures assess events for team control."""
    notes = notes or {}
    return {"categories": {c: {"score": scores.get(c, 6), "note": notes.get(c, f"{c}: judged from the data"), "cites": ["pit_stops"]}
                           for c in ("strategy", "race_operations", "car_fit_upgrades", "driver_management")},
            "failures": list(failures), "read": "a tidy team weekend", "cites": ["results"]}


def sentence(text, *cites) -> dict:
    """One written sentence with its citations (paths into the writer's input, or ids like F1)."""
    return {"text": text, "cites": list(cites)}


def paragraph(cite, n=3, text="It went the way the numbers say.") -> list[dict]:
    return [sentence(text, cite)] * n


def reasons(paragraph_=None, **text) -> dict:
    """A Writer reply: one line per session plus the weekend, and the weekend paragraph (all cite `name`)."""
    return {"reasons": {s: sentence(text.get(s, f"Solid {s}, kudos to him."), "name") for s in ("qualifying", "sprint", "race", "weekend")},
            "paragraph": paragraph_ or paragraph("name")}


def team_writing(one_liner="Tidy job from the team.", paragraph_=None) -> dict:
    return {"one_liner": sentence(one_liner, "team"), "paragraph": paragraph_ or paragraph("team")}


def race_judgment(**scores) -> dict:
    """A Race judge reply: each category scored (default 6) with a note."""
    return {"categories": {c: {"score": scores.get(c, 6), "note": f"{c}: judged from the data", "cites": ["passes"]} for c in RACE_CATEGORIES},
            "read": "a steady race", "cites": ["results"]}


def race_writing(story=None, **lines) -> dict:
    """A Race writer reply: a one-liner per category and for the race, and the story (default 12 sentences, all cite `score`)."""
    return {"one_liners": {c: sentence(lines.get(c, f"{c} was what it was."), "score") for c in (*RACE_CATEGORIES, "race")},
            "story": story or paragraph("score", 12)}


def default_agents(ai: FakeAICli) -> None:
    """Every Context, Events, Pass classifier, Incident judge, Steward reviewer, Benchmark, Driver, Team and Race judge and Writer call gets a valid plain reply (record specific replies before calling this)."""
    ai.reply(CONTEXT, claude_result({"drivers": {}, "teams": {}}))
    ai.reply(EVENTS, claude_result({"events": [], "claims": []}))
    ai.reply(PASSES, claude_result({"passes": [], "battles": [], "missed": []}))
    ai.reply(INCIDENTS, claude_result({"incidents": []}))
    ai.reply(STEWARDS, claude_result({"decisions": []}))
    ai.reply(BENCHMARK, claude_result({"ceilings": [], "decisions": [], "cites": ["laps"]}))
    ai.reply(JUDGE, claude_result(judgment()))
    ai.reply(TEAM_JUDGE, claude_result(team_judgment()))
    ai.reply(TEAM_WRITER, claude_result(team_writing()))
    ai.reply(WRITER, claude_result(reasons()))
    ai.reply(RACE_JUDGE, claude_result(race_judgment()))
    ai.reply(RACE_WRITER, claude_result(race_writing()))
    ai.reply(AUDITOR, claude_result({"issues": []}))
