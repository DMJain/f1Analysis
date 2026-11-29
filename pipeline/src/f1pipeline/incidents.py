"""Workflow step 5: the Pass classifier and the Incident judge (spec: Agents; framework §4.2, §5).

- `pass_classifier`: classifies every computed position change (§4.2), names the battles and the missed opportunities.
  It sees car codes ("C1" = first on the grid), never driver ids or names: the name-swap test by construction.
  Code then forces the classes the data decides (lap 1, pit cycle, an obeyed team order), sets the credit, measures each
  battle's time lost per lap. Missed opportunities stay pending until `confirm_missed` keeps only those the Benchmark
  (step 7) could clearly have made: an "attack" divergence for that driver near that lap.
- `incident_judge`: rates every incident (parties and fault shares, impact band and value, allowances with their
  evidence, stakes). Its input never holds the stewards' verdict or penalty. Code applies only verified allowances.
`run` returns `{passes, battles, missed, incidents}` (step `incidents`, GET /runs/{id}/incidents); `deductions` and
`for_driver` slice it for driver scoring and the driver judge.
"""

import json
import re
from statistics import mean

from f1pipeline import llm, research, storage
from f1pipeline.compute import secs

CLASSES = {"merit": "full", "tyre_or_pace_offset": "partial", "easy_drs": "partial",
           "pit_cycle": "none", "team_order": "none", "gifted": "none", "lap1": "start & lap 1"}
WINDOW = 3  # laps either side of a battle that set the driver's normal pace
# shortcut: verdicts are kept out by keyword on the finding's statement; upgrade when the researcher tags verdict findings
VERDICT = re.compile(r"steward|penalt|verdict|reprimand|investigat|summon|disqualif|licen[cs]e point|drive.through|stop.and.go", re.I)

PASS_INSTRUCTIONS = """You are the Pass classifier for a retrospective rating of one Formula 1 race. Cars are coded (C1 is
first on the grid); you never learn who drives them. Classify every position change in the input by its lap, the car
that gained (`driver`) and the car passed (`passed`): merit (similar tyres, no large car advantage), tyre_or_pace_offset
(a big tyre or pace advantage), easy_drs (DRS-assisted on an easy DRS straight), pit_cycle, team_order, gifted (by a
rival's mistake), lap1. Weigh the track's overtaking difficulty, straight-line speed (speed trap), DRS trains, dirty air
in that era, allied cars (same team) ahead, and the tyre and pace differences.

List the battles (a car fighting another over several laps, from_lap to to_lap) and the missed opportunities: only where a
perfect driver in that car could clearly have made the move under these factors. Cite input fields for everything.

Framework rules:
"""

INCIDENT_INSTRUCTIONS = """You are the Incident judge for a retrospective rating of one Formula 1 round. Find every
incident (contact, spin, off, lock-up or other driver mistake) in the lap data, position changes, events and findings,
and rate each one on its own merits: the parties and each one's fault share in 10% steps adding up to 100 (a solo error
is 100% on that driver; if one driver's error provoked another's, the first takes the larger share and the second keeps
a share), the impact band and a value inside it, any human allowance (for the driver it softens) with the evidence that verifies it (cite finding
ids "F12" or input fields; set verified false if nothing confirms it), and the stakes multiplier (above 1 only when the
mistake swung a title fight, with its reason). In a teammate collision give the cost to the team (team_cost).
Tag each incident with the at-fault driver's mistake type from the fixed list (null for a racing incident with no
mistake). Tag by what the driver did, not by its result, so the same mistake gets the same type in every round: the
season view counts repeats of a type (§5.2 pattern rule). When an at-fault party's own mistake cost them positions
(or the race), give `on_course_for`: the position they were on course for before it (§1 on-course result rule).

Framework rules:
"""

CITES = {"type": "array", "items": {"type": "string"}, "minItems": 1}
# §5.2 pattern rule: a fixed list so the same mistake is counted as one type across a season
MISTAKES = ("lock_up", "spin", "off_track", "crash", "contact", "track_limits", "start", "pit_lane", "procedural", "other")


def pass_schema() -> dict:
    move = {"lap": {"type": "integer"}, "driver": {"type": "string"}}
    return {"type": "object", "required": ["passes", "battles", "missed"], "properties": {
        "passes": {"type": "array", "items": {"type": "object", "required": ["lap", "driver", "passed", "class", "note", "cites"], "properties": {
            **move, "passed": {"type": "string"}, "class": {"enum": list(CLASSES)}, "note": {"type": "string"}, "cites": CITES}}},
        "battles": {"type": "array", "items": {"type": "object", "required": ["driver", "opponent", "from_lap", "to_lap", "note", "cites"], "properties": {
            "driver": {"type": "string"}, "opponent": {"type": "string"}, "from_lap": {"type": "integer"}, "to_lap": {"type": "integer"},
            "note": {"type": "string"}, "cites": CITES}}},
        "missed": {"type": "array", "items": {"type": "object", "required": ["lap", "driver", "target", "note", "cites"], "properties": {
            **move, "target": {"type": "string"}, "note": {"type": "string"}, "cites": CITES}}},
    }}


def incident_schema(n: dict) -> dict:
    bands = n["impact_bands"]
    impact = {"anyOf": [{"properties": {"band": {"const": b}, "impact": {"minimum": lo, "maximum": hi}}} for b, (lo, hi) in bands.items()]}
    kinds = [k for k in n["human_allowance"] if k != "combined_cap"]
    return {"type": "object", "required": ["incidents"], "properties": {"incidents": {"type": "array", "items": {
        "type": "object", **impact,
        "required": ["session", "lap", "description", "parties", "band", "impact", "team_cost", "allowances", "stakes", "stakes_reason", "mistake", "cites"],
        "properties": {
            "session": {"enum": ["qualifying", "sprint", "race"]}, "lap": {"type": ["integer", "null"]}, "description": {"type": "string"},
            "parties": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["driver", "fault_percent"], "properties": {
                "driver": {"type": "string"}, "fault_percent": {"type": "integer", "minimum": 0, "maximum": 100, "multipleOf": 10},
                "on_course_for": {"type": ["integer", "null"], "minimum": 1}}}},
            "band": {"enum": list(bands)}, "impact": {"type": "number"},
            "team_cost": {"anyOf": [{"type": "null"}, {"type": "object", "required": ["band", "impact"], "properties": {
                "band": {"enum": list(bands)}, "impact": {"type": "number"}}}]},
            "allowances": {"type": "array", "items": {"type": "object", "required": ["driver", "kind", "value", "condition", "verified", "evidence"], "properties": {
                "driver": {"type": "string"}, "kind": {"enum": kinds}, "value": {"type": ["number", "null"]}, "condition": {"type": "string"},
                "verified": {"type": "boolean"}, "evidence": {"type": "array", "items": {"type": "string"}}}}},
            "stakes": {"type": "number", "minimum": n["stakes_multiplier"][0], "maximum": n["stakes_multiplier"][1]},
            "stakes_reason": {"enum": ["title", "double_points", "fastest_lap_point", None]},
            "mistake": {"enum": [*MISTAKES, None]},
            "cites": CITES}}}}}


def fault_check(output) -> str | None:
    """Fault shares must add up to 100% (the schema can't say it): otherwise the reply is sent back, like a schema error."""
    bad = [f"incident {i} ({total}%)" for i, x in enumerate(output["incidents"], 1) if (total := sum(p["fault_percent"] for p in x["parties"])) != 100]
    return bad and f"fault_percent must add up to 100 per incident: {', '.join(bad)}"


def run(ctx, b: dict, data: dict, log: dict) -> dict:
    fw, n = ctx.framework, ctx.framework.numbers
    order = [g["driver_id"] for g in b["grid"] or []]
    code = {d: f"C{i}" for i, d in enumerate(order, 1)}
    driver = {c: d for d, c in code.items()}
    team = {r["driver_id"]: r.get("constructor_id") for r in b["results"] or []}
    changes = data.get("position_changes") or []
    card = data.get("context") or {}
    out = {"passes": [], "battles": [], "missed": []}
    if changes:
        pace = (data.get("pace") or {}).get("drivers") or {}
        cars = {code[d]: {"team": team.get(d), "grid": i, "race_pace": (pace.get(d) or {}).get("race"), "speed_trap": (pace.get(d) or {}).get("speed_trap")}
                for i, d in enumerate(order, 1)}
        inputs = {"rated": "passes", "season": b["season"], "era": card.get("era"), "track_difficulty": data.get("track_difficulty"),
                  "neutralisations": card.get("neutralisations"), "cars": cars,
                  "position_changes": [{**p, "driver": code[p["driver"]], "passed": code[p["passed"]]} for p in changes]}
        agent = llm.Agent("pass_classifier", PASS_INSTRUCTIONS + llm.rubric(fw, ("§4.2",)), pass_schema())
        out = ctx.agent(agent, "round", inputs)

    with storage.connect(ctx.config.db_path) as conn:
        found = research.verified(conn, ctx.run_id)
    facts = [{k: f[k] for k in ("id", "kind", "statement", "subject")} for f in found if not VERDICT.search(f["statement"] or "")]
    keep = ("driver_id", "name", "constructor_id", "grid", "position", "laps")  # not status or points: they can carry a penalty
    strip = lambda rows: None if rows is None else [{k: r.get(k) for k in keep} for r in rows]
    inputs = {"rated": "incidents", "season": b["season"], "round": b["round"], "results": strip(b["results"]), "sprint": strip(b.get("sprint")),
              "qualifying": [{k: q.get(k) for k in ("driver_id", "constructor_id", "position", "q1", "q2", "q3")} for q in b["qualifying"] or []],
              "context": {k: card.get(k) for k in ("era", "weather", "neutralisations", "stakes")},
              "position_changes": changes, "pace": {d: (p or {}).get("race") for d, p in ((data.get("pace") or {}).get("drivers") or {}).items()},
              "events": [{k: e[k] for k in ("id", "type", "session", "driver", "lap", "positions", "supported_by_data", "note")} for e in log["events"]],
              "findings": facts}
    # not research.judge: findings it fetches on request would bypass the verdict filter
    agent = llm.Agent("incident_judge", INCIDENT_INSTRUCTIONS + llm.rubric(fw, ("§1", "§5")), incident_schema(n), check=fault_check)
    judged = ctx.agent(agent, "round", inputs)
    ids = {f["id"] for f in found} | {e["id"] for e in log["events"] if e["supported_by_data"]}
    return ctx.step("incidents", "round", {"passes": out, "judged": judged, "ids": sorted(ids)}, lambda: {
        "passes": [_classify(p, out["passes"], driver, code, log) for p in changes],
        "battles": [{**x, "driver": driver.get(x["driver"]), "opponent": driver.get(x["opponent"]), **_battle(b, driver.get(x["driver"]), x)}
                    for x in out["battles"]],
        "missed": [{**x, "driver": driver.get(x["driver"]), "target": driver.get(x["target"]), "status": "pending: needs the Benchmark"}
                   for x in out["missed"]],
        "incidents": [_incident(i, x, ids, team) for i, x in enumerate(judged["incidents"], 1)]})


def _classify(p, classed, driver, code, log) -> dict:
    """The agent's class, except where the data decides it: lap 1, a pit cycle, or a team order obeyed on that lap."""
    got = next((x for x in classed if (x["lap"], x["driver"], x["passed"]) == (p["lap"], code[p["driver"]], code[p["passed"]])), None)
    ordered = any(e["type"] == "team_orders" and e.get("obeyed") and e["lap"] == p["lap"] and e["driver"] in (p["driver"], p["passed"])
                  for e in log["events"] if e["session"] == "race")
    cls = "lap1" if p["lap1"] else "pit_cycle" if p["pit_cycle"] else "team_order" if ordered else got and got["class"]
    return {**p, "class": cls, "credit": CLASSES.get(cls, "none"), "note": got and got["note"], "cites": got and got["cites"]}


def _battle(b, d, x) -> dict:
    """§4.2 battle management: time lost per lap during the battle vs the driver's pace on the laps before and after."""
    # shortcut: raw lap times, lap 1 left out; pit and neutralised laps in the window still count, upgrade if they skew it
    times = {lap["lap"]: secs(t["time"]) for lap in b["laps"] or [] for t in lap["timings"] if t["driver_id"] == d and t.get("time")}
    during = [t for lap, t in times.items() if x["from_lap"] <= lap <= x["to_lap"]]
    around = [t for lap, t in times.items() if lap > 1 and (x["from_lap"] - WINDOW <= lap < x["from_lap"] or x["to_lap"] < lap <= x["to_lap"] + WINDOW)]
    lost = round(mean(during) - mean(around), 3) if during and around else None
    return {"time_lost_per_lap_s": lost}


def _incident(i, x, ids, team) -> dict:
    """Ids, fault as shares, and each allowance marked applied only if verified with evidence that resolves."""
    allowances = [{**a, "applied": a["verified"] and bool(a["evidence"]) and all(c in ids for c in a["evidence"] if re.fullmatch(r"[FE]\d+", c))}
                  for a in x["allowances"]]
    parties = [p["driver"] for p in x["parties"]]
    mates = len({team.get(p) for p in parties}) < len(parties)  # two cars of one team: the cost to the team counts too
    return {**x, "id": f"I{i}", "fault": {p["driver"]: p["fault_percent"] / 100 for p in x["parties"]},
            "teammates": mates, "allowances": allowances}


def deductions(inc: dict | None, d: str, session: str) -> list[dict]:
    """The scoring engine's deductions for one driver session (§5): impact × fault × stakes × (1 − allowance)."""
    out = []
    for x in (inc or {}).get("incidents", []):
        if x["session"] != session or not x["fault"].get(d):
            continue
        # §1 on-course rule: the first self-inflicted loss sets the starting result and takes its deduction once
        on = None if any(o.get("caused_loss") for o in out) else next((p.get("on_course_for") for p in x["parties"] if p["driver"] == d), None)
        out.append({"id": x["id"], "band": x["band"], "impact": x["impact"], "fault": x["fault"], "stakes": x["stakes"],
                    **({"caused_loss": True, "on_course": on} if on else {}),
                    "stakes_reason": x["stakes_reason"], "team_cost": x["team_cost"] if x["teammates"] else None,
                    "allowances": [{k: a[k] for k in ("kind", "value") if a[k] is not None} for a in x["allowances"] if a["applied"] and a["driver"] == d],
                    "ref": "; ".join(x["cites"])})
    return out


def for_driver(inc: dict | None, d: str, session: str) -> dict:
    """The driver judge's view: their classified passes (made or suffered), battles and incidents."""
    inc = inc or {}
    out = {"incidents": [x for x in inc.get("incidents", []) if x["session"] == session and d in x["fault"]]}
    if session == "race":
        out["passes"] = [p for p in inc.get("passes", []) if d in (p["driver"], p["passed"])]
        out["battles"] = [x for x in inc.get("battles", []) if d in (x["driver"], x["opponent"])]
        out["missed"] = [x for x in inc.get("missed", []) if x["driver"] == d]
    return out


MISSED_WINDOW = 2  # shortcut: laps between the classifier's missed lap and the Benchmark's attack lap; Benchmark decisions name no target


def confirm_missed(inc: dict, bench: dict) -> dict:
    """§4.2 missed opportunities: recorded only where the Benchmark could clearly have made the move."""
    attacks = {}
    for row in bench["drivers"]:
        attacks[row["subject"]] = [d for d in row["divergences"] if d["area"] == "attack"]
    missed = []
    for x in inc["missed"]:
        by = next((d for d in attacks.get(x["driver"], []) if d["lap"] is not None and abs(d["lap"] - x["lap"]) <= MISSED_WINDOW), None)
        if by:
            missed.append({**x, "status": "confirmed by the Benchmark", "benchmark": {k: by[k] for k in ("lap", "ideal", "cost_positions", "cost_s")}})
    return {**inc, "missed": missed}


def of(conn, run_id: int) -> dict | None:
    row = conn.execute("SELECT output FROM step_outputs WHERE run_id = ? AND step IN ('missed_opportunities', 'incidents') AND status = 'succeeded'"
                       " ORDER BY step = 'incidents'", (run_id,)).fetchone()  # the Benchmark-confirmed version once it exists
    return json.loads(row["output"]) if row else None
