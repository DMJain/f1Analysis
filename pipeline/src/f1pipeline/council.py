"""The council stage and saving its scores (spec: The council, Council output; framework §1, §9, §11; ADR 0004).

Tracer (ticket 03): one council member scores every driver's weekend on the §9 scale (half points, or NR with the §11
reason) with a "why", reading the evidence packs and the data sheet in the round folder with file tools. Later tickets add the other members,
teams, the race, medians and spreads; their fields go into the rating's breakdown.
"""

import hashlib
import json

from f1pipeline import evidence, llm, storage, weekend

MEMBER = "analyst"  # the tracer's one member; its lens (spec: Council member) comes with the full council
RUBRIC = ("§1", "§9", "§11")

INSTRUCTIONS = """You are a council member (the Analyst) rating one Formula 1 round, retrospectively, on the framework below.

Your working directory is the round folder. Read each driver's evidence pack first (`evidence.packs` in the input: one
file per subject, the §2.4 checklist items with their evidence or a gap). Then read the data sheet, `data_sheet.json`: every
fact for this round, each with an ID (D001, ...), and search the folder (`manifest.json` lists it) with your file tools
(Read, Grep, Glob) for anything else. The folder is your only source. Never invent a number it doesn't hold.

For every driver in `drivers` give the weekend score: a judgment of the whole weekend on the §9 scale in half points
(status "rated"), or NR (status "NR", score null) only for a §11 reason, named in nr_reason. Judge each driver against
their car's potential, never against the grid. Then the "why": one or two plain sentences naming the car's level, the
decisive act and who owned it, and which way luck ran, citing the fact IDs it rests on.

Framework sections (from the doc):
"""


def schema(n: dict) -> dict:
    return {"type": "object", "required": ["drivers"], "additionalProperties": False, "properties": {"drivers": {"type": "array", "items": {
        "type": "object", "required": ["driver", "status", "score", "nr_reason", "why"], "additionalProperties": False, "properties": {
            "driver": {"type": "string"}, "status": {"enum": ["rated", "NR"]},
            "score": {"type": ["number", "null"], "minimum": n["scale"]["min"], "maximum": n["scale"]["max"], "multipleOf": n["scale"]["step"]},
            "nr_reason": {"type": ["string", "null"]}, "why": {"type": "string", "minLength": 1}}}}}}


def check(drivers: list[str]):
    """Every driver exactly once; a rated score has a number, an NR has its reason."""
    def errors(output) -> str | None:
        got = [d["driver"] for d in output["drivers"]]
        if sorted(got) != sorted(drivers):
            return f"score every driver in `drivers` exactly once: expected {sorted(drivers)}, got {sorted(got)}"
        for d in output["drivers"]:
            if (d["status"] == "rated") != (d["score"] is not None) or (d["status"] == "NR" and not (d["nr_reason"] or "").strip()):
                return f"{d['driver']}: a rated score needs a number; an NR needs score null and its §11 reason"
        return None
    return errors


def member(fw, drivers: list[str]) -> llm.Agent:
    return llm.Agent(name="council", prompt=INSTRUCTIONS + llm.rubric(fw, RUBRIC), schema=schema(fw.numbers), check=check(drivers),
                     role="council_member")


def run(ctx, inputs: dict) -> dict:
    """The council stage: the member's scores, keyed by member."""
    sheet = weekend.sheet(inputs["data_sheet"], inputs["weekend_research"])  # what data_sheet.json in the folder holds
    drivers = list(sheet["drivers"])
    asked = {"season": sheet["season"], "round": sheet["round"], "drivers": drivers,
             # the file the member reads; its hash keys the call, so a changed sheet is never answered from an old call
             "data_sheet": {"file": "data_sheet.json", "sha256": _sha(sheet)},
             "evidence": {"manifest": "manifest.json", "packs": {s: evidence.pack_file(s) for s in inputs["evidence"]["packs"]},
                          "sha256": _sha(inputs["evidence"])}}
    return {"members": {MEMBER: ctx.agent(member(ctx.framework, drivers), MEMBER, asked)}}


def _sha(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def ratings(ctx, inputs: dict) -> list[dict]:
    """The save stage: one weekend rating per driver from the council's scores."""
    sheet, out = inputs["data_sheet"], inputs["council"]["members"][MEMBER]
    return [{"subject": d["driver"], "name": sheet["drivers"][d["driver"]]["name"], "team": sheet["drivers"][d["driver"]]["team"],
             "status": d["status"], "score": d["score"], "why": d["why"],
             "breakdown": {"council": {MEMBER: d["score"]}, "nr_reason": d["nr_reason"]}} for d in out["drivers"]]


def store(ctx, rows: list[dict]) -> None:
    """Write the ratings (fresh or from a saved stage output: a re-run version has no rows until this runs)."""
    with storage.connect(ctx.config.db_path) as conn:
        conn.execute("DELETE FROM ratings WHERE run_id = ?", (ctx.run_id,))
        conn.executemany("INSERT INTO ratings (run_id, kind, subject, session, name, team, status, score, confidence, breakdown, notes, one_liner, paragraph)"
                         " VALUES (?, 'driver', ?, 'weekend', ?, ?, ?, ?, NULL, ?, '{}', ?, NULL)",
                         [(ctx.run_id, r["subject"], r["name"], r["team"], r["status"], r["score"], json.dumps(r["breakdown"]), r["why"]) for r in rows])
