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
        """[{"argv": [...], "stdin": "...", "cwd": "..."}] in call order."""
        return [{"argv": c["argv"], "stdin": c["stdin"], "cwd": c["cwd"]} for c in self._log("calls.jsonl")]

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


# Recorded agent replies. They match on the start of each agent's prompt, or on an input fragment.
COUNCIL = "You are a council member"
TWO = ("alonso", "vettel")  # tests.test_runs_api.record_round's grid
SIX = ("verstappen", "perez", "leclerc", "sainz", "albon", "sargeant")  # tests.test_compute.Race's grid


TEAM = {"verstappen": "red_bull", "perez": "red_bull", "leclerc": "ferrari", "sainz": "ferrari", "albon": "williams", "sargeant": "williams",
        "alonso": "team_alonso", "vettel": "team_vettel"}
MEMBERS = {"analyst": "Analyst", "racer": "Racer", "engineer": "Engineer", "fan": "Fan", "bias_auditor": "Bias auditor"}


def member(name: str) -> str:
    """Matches one council member's own calls (its scoring call and its rule-fix call), never its re-check."""
    return f"{COUNCIL} (the {MEMBERS[name]})"


RECHECK = "You are re-checking scores you gave"


def recheck_of(name: str) -> str:
    """Matches one member's outlier re-check call."""
    return f'"member":"{name}"'


def recheck(*scores) -> dict:
    """A re-check reply: (kind, subject, session, score) tuples."""
    return {"scores": [{"kind": k, "subject": s, "session": x, "score": v, "reason": "Re-checked against the data sheet (D001)."} for k, s, x, v in scores]}


def council(drivers=SIX, nr=None, why=None, sprint=False, occasion=None, ranking=None, note=None, teams=None, race=6.5, evidence=None, team=None, **scores) -> dict:
    """A council member's reply. scores: {driver: n (every session) or {session: n}} (default 6.5); nr: {driver: {session:
    §11 reason}}; occasion: {driver: (value, reason)}; note: {driver: teammate note}; teams: {team: score}; evidence: {driver: [ids]}; team: {driver: team id} where it differs from TEAM."""
    nr, why, occasion, note, teams, evidence = nr or {}, why or {}, occasion or {}, note or {}, teams or {}, evidence or {}
    sessions = ("qualifying", "sprint", "race", "weekend") if sprint else ("qualifying", "race", "weekend")

    def cell(d, s):
        if s in nr.get(d, {}):
            return {"score": None, "nr_reason": nr[d][s]}
        v = scores.get(d, 6.5)
        return {"score": v.get(s, 6.5) if isinstance(v, dict) else v, "nr_reason": None}

    points = lambda ids: [{"point": f"Point from {i}.", "ids": [i]} for i in ids]
    return {"ranking": list(ranking or drivers),
            "drivers": [{"driver": d, "scores": {s: cell(d, s) for s in sessions}, "car_potential": "P3-P4 on pace (D001)",
                         "on_course_result": "P3", "luck_removed": "none", "mistakes": [],
                         "occasion": {"value": occasion[d][0], "reason": occasion[d][1]} if d in occasion else None,
                         "evidence": points(evidence.get(d, ("D001", "D002"))), "why": why.get(d, f"{d.title()} did what the car allowed (D001)."),
                         "note": note.get(d)} for d in drivers],
            "teams": [{"team": t, "score": teams.get(t, 6.5), "categories": {"strategy": "No pit-wall call cost them (D001)."},
                       "evidence": points(("D001", "D002")), "why": f"{t} ran a clean weekend (D001)."} for t in dict.fromkeys({**TEAM, **(team or {})}[d] for d in drivers)],
            "race": {"score": race, "categories": {"fight_for_win": "No fight for the lead (D001)."}, "integrity_flag": None,
                     "evidence": points(("D001", "D002")), "why": "A processional race (D001)."}}


def only(*drivers) -> str:
    """Matches the council calls of a feedback re-run that score just these drivers (none: a team or the race)."""
    return '"drivers":[' + ",".join(f'"{d}"' for d in drivers) + '],"teams":{'  # the Chair's input differs


def subset(drivers=(), of_teams=(), **kw) -> dict:
    """A council member's reply for a feedback re-run: only these drivers and teams (and the race, always asked); kw as council."""
    out = council(SIX, **kw)
    return {**out, "ranking": list(drivers), "drivers": [d for d in out["drivers"] if d["driver"] in drivers],
            "teams": [t for t in out["teams"] if t["team"] in of_teams]}


CHAIR = "You are the Chair of the council"
CHAIR_DRIVERS = f"{CHAIR}, writing the drivers' verdicts"
CHAIR_ROUND = f"{CHAIR}, writing the round's verdicts"
TEAMS = ("red_bull", "ferrari", "williams", "team_alonso", "team_vettel", "force_india", "racing_point")


def chair_drivers(drivers=(*SIX, *TWO), why=None, facts=None, **scores) -> dict:
    """The Chair's drivers reply for every driver of either recorded grid, every session (the code ignores the rest). scores:
    {driver: n (every session) or {session: n}}, default null (the median stands); why: {driver: text or {session: text}};
    facts: {driver: [fact ids]}."""
    why, facts = why or {}, facts or {}

    def cell(d, s):
        v, w = scores.get(d), why.get(d, f"{d.title()} did what the car allowed (D001).")
        return {"score": v.get(s) if isinstance(v, dict) else v, "why": w.get(s, f"{d.title()} did what the car allowed (D001).") if isinstance(w, dict) else w,
                "fact_ids": list(facts.get(d, ()))}

    return {"drivers": [{"driver": d, "scores": {s: cell(d, s) for s in ("qualifying", "sprint", "race", "weekend")},
                         "paragraph": f"{d.title()} had a quiet weekend. The car was where it was. Nothing went wrong.",
                         "car_potential": "A top-four car on pace (D001)", "on_course_result": "as classified", "luck_removed": "none", "mistakes": [],
                         "occasion": None} for d in drivers]}


def chair_round(teams=None, race=None, race_facts=(), why=None, integrity_flag=None, stewarding=(), headline="Verstappen in a class of his own") -> dict:
    """The Chair's round reply: every team of either recorded grid (teams: {team: score}, default null), the race, stewarding
    verdicts, five Benchmark divergences, three things a casual viewer missed and the headline."""
    teams, why = teams or {}, why or {}
    return {"teams": [{"team": t, "score": teams.get(t), "fact_ids": [], "why": why.get(t, f"{t} ran a clean weekend with a car that matched its pace (D001)."),
                       "paragraph": f"{t} kept it tidy. No pit-wall call cost them. Both cars got home.", "categories": {"strategy": "No call cost them (D001)."}}
                      for t in TEAMS],
            "race": {"score": race, "fact_ids": list(race_facts), "why": why.get("race", "A processional race decided by car pace at the front (D001)."),
                     "categories": {"fight_for_win": "No fight for the lead (D001)."}, "integrity_flag": integrity_flag},
            "stewarding": list(stewarding),
            "benchmark": [{"lap": i + 1, "who": "verstappen", "what": f"Stayed out on lap {i + 1}.", "ideal": "Stay out: the gap held.", "cost": "none"} for i in range(5)],
            "missed": [{"point": f"Something only the timing shows ({i}).", "ids": [i]} for i in ("D001", "D002", "D003")],
            "headline": headline}


RESEARCH = "You are the weekend researcher"
RESEARCH_EVENTS, RESEARCH_FACTS = "This call's part: events", "This call's part: facts"  # one research part (weekend.PARTS)


def research(claims=(), incidents=(), luck=(), calls=(), facts=(), stewarding=()) -> dict:
    """A weekend research reply (f1pipeline.weekend.schema); every part empty unless given."""
    return {"claims": list(claims), "incidents": list(incidents), "luck": list(luck), "calls": list(calls), "facts": list(facts),
            "stewarding": list(stewarding)}


SEASON = "You are the season researcher"
STORY, VERIFIER, JUDGE = "You are the story researcher", "You are the fact verifier", "You are the Judge of"


def claim(statement="Red Bull start the season as the team to beat.", urls=("https://www.formula1.com/en/latest/article/season-preview.html",),
          topic="pecking_order", kind="claim", tier=2, subject=None, date="2011-03-01") -> dict:
    """One season dossier claim as the season researcher returns it."""
    return {"topic": topic, "statement": statement, "kind": kind, "tier": tier, "urls": list(urls), "subject": subject, "date": date}


def season(*claims) -> dict:
    """The season researcher's reply (default: one pecking-order claim)."""
    return {"claims": list(claims) or [claim()]}


RETRIEVER = "You are the Retriever"


def batch(first: str) -> str:
    """Matches the Retriever call for the batch whose first subject is `first` (driver id, "team:<id>" or "race")."""
    return f'"batch":"{first}'


def item(key, facts=(), ledger=(), claims=(), quotes=(), gap=None) -> dict:
    """One checklist item of a Retriever pack; quotes are (file, text) pairs."""
    return {"item": key, "facts": list(facts), "ledger": list(ledger), "claims": list(claims),
            "quotes": [{"file": f, "text": t} for f, t in quotes], "gap": gap}


def pack(subject, *items) -> dict:
    """A Retriever pack: the given items, every other checklist item of the subject's kind a gap."""
    from f1pipeline.evidence import CHECKLIST, kind_of
    given = {i["item"]: i for i in items}
    return {"subject": subject, "items": [given.get(k) or item(k, gap="nothing in the folder") for k in CHECKLIST[kind_of(subject)]]}


def retriever(*packs) -> dict:
    """The Retriever's reply: the given packs, and for every other subject of either recorded grid a pack of gaps (the code
    ignores packs for subjects outside the batch it asked about)."""
    given = {p["subject"]: p for p in packs}
    teams = ["team:red_bull", "team:ferrari", "team:williams"] + [f"team:team_{d}" for d in TWO]
    return {"packs": [given.pop(s, None) or pack(s) for s in (*SIX, *TWO, *teams, "race")] + list(given.values())}


WRITER = "You are the Writer"
WRITER_STORY = f"{WRITER}, writing the race story"
WRITER_ARTICLE = f"{WRITER}, writing the long-form article"
WRITER_SHORTS = f"{WRITER}, writing the short-form scripts"
WRITER_LEAN = f"{WRITER}, writing everything"  # lean writing: the one pass
FIX = "code checked their numbers"  # the number check's correction call (to the Chair or the Writer)


def story(text="Verstappen controlled the race from the front and the car did the rest.", drivers=None,
          should="Every pit-wall call held up on the day.", missed=("The timing told a quieter story.",) * 3) -> dict:
    """The Writer's story reply: the race story, "what should have happened", a line per driver of either recorded grid
    (drivers: {driver: line}; the code keeps those outside the brief's storylines) and three missed lines."""
    drivers = drivers or {}
    return {"story": text, "should_have_happened": should,
            "others": [{"driver": d, "line": drivers.get(d, f"{d.title()} got what the car had.")} for d in (*SIX, *TWO)], "missed": list(missed)}


EDITOR, AUDIENCE, CRITIC = "You are the story editor", "You are the audience researcher", "You are the script editor"


def brief(drivers=(), title="The champion and the field", others=()) -> dict:
    """The story editor's reply: one storyline of these drivers (default none: the code puts everyone in `others`)."""
    return {"storylines": [{"title": title, "drivers": list(drivers), "teams": [], "wanted": "A win.", "obstacle": "The field.",
                            "outcome": "Done.", "why_it_mattered": "Points."}], "others": [{"driver": d, "sentence": s} for d, s in others]}


def critique(story=(), article=(), shorts=()) -> dict:
    return {"story": list(story), "article": list(article), "shorts": list(shorts)}


def article(text="## The race\n\nVerstappen led every lap and the car did the rest.") -> dict:
    return {"article": text}


def shorts(line="Vettel led, then the car had other plans.") -> dict:
    return {"shorts": [{"headline": "Heartbreak", "line": line}]}


def lean_written(story="Verstappen controlled the race from the front and the car did the rest.", storylines=(("The champion and the field", (), ()),),
                 others=None) -> dict:
    """The lean Writer's reply: storylines are (title, drivers, teams); others {driver: line} (default none: code adds everyone)."""
    return {"storylines": [{"title": t, "drivers": list(d), "teams": list(m), "wanted": "A win.", "obstacle": "The field.", "outcome": "Done.",
                            "why_it_mattered": "Points."} for t, d, m in storylines],
            "others": [{"driver": d, "line": x} for d, x in (others or {}).items()], "story": story,
            "should_have_happened": "Every pit-wall call held up on the day.", "missed": ["The timing told a quieter story."] * 3,
            "article": article()["article"], "shorts": shorts()["shorts"]}


def fix(*texts) -> dict:
    """A correction reply: (path, text) pairs, the texts rewritten."""
    return {"texts": [{"path": p, "text": t} for p, t in texts]}


def default_agents(ai: FakeAICli) -> None:
    """A valid season dossier, plain research and council reply for either recorded grid (record specific replies before calling this)."""
    ai.reply(STORY, claude_result({"stories": []}))  # first: these three name the grid too
    ai.reply(VERIFIER, claude_result({"fixes": []}))
    ai.reply(JUDGE, claude_result({"objections": []}))
    ai.reply(AUDIENCE, claude_result({"claims": []}))
    ai.reply(EDITOR, claude_result(brief()))
    ai.reply(CRITIC, claude_result(critique()))  # no notes: no rewrites
    ai.reply(WRITER_STORY, claude_result(story()))  # first: the Writer's input names the grid and the round too
    ai.reply(WRITER_ARTICLE, claude_result(article()))
    ai.reply(WRITER_SHORTS, claude_result(shorts()))
    ai.reply(WRITER_LEAN, claude_result(lean_written()))
    ai.reply(FIX, claude_result(fix()))  # no correction: what still fails is removed
    ai.reply(SEASON, claude_result(season()))
    ai.reply(CHAIR_DRIVERS, claude_result(chair_drivers()))  # before the council defaults: the Chair's input names the grid too
    ai.reply(CHAIR_ROUND, claude_result(chair_round()))
    ai.reply(RESEARCH, claude_result(research()))  # before the council default: its prompt holds the grid too
    ai.reply(RETRIEVER, claude_result(retriever()))  # likewise
    ai.reply(RECHECK, claude_result(recheck()))  # likewise: no answer keeps every flagged score
    ai.reply('"sprint":true', claude_result(council(SIX, sprint=True)))  # the recorded sprint weekends use the six-driver grid
    ai.reply(only("verstappen"), claude_result(subset(["verstappen"])))  # a feedback re-run of verstappen
    ai.reply('"verstappen"', claude_result(council(SIX)))
    ai.reply(COUNCIL, claude_result(council(TWO)))
