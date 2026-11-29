"""Workflow step 7: the Benchmark (spec: Agents, Workflow; framework §3).

The Benchmark is the best humanly possible driver and team in that car, with only what was knowable at the time.
Code picks the race's decision points (the start, every pit stop lap, the first lap of each safety car / VSC / red flag,
every uncontrollable event's lap) and calls the agent once per point with the data up to that lap only: no results,
no later laps, no event effects, no whole-race pace or weather summary (framework §3 limit 1, no hindsight). Each call
returns Ceilings (set or revised from that point, e.g. for a damaged car) and ideal decisions with the real decision,
whether they diverged and the expected cost at the time (limit 7: expected value, not outcome).
`run` keeps the latest Ceiling per driver/team (step `benchmark_output`, GET /runs/{id}/benchmark); `for_driver`
slices it for the driver judge and scoring.
"""

import json
from concurrent.futures import ThreadPoolExecutor

from f1pipeline import events, llm

RUBRIC = ("§3", "§4.2")
AREAS = ("tyres", "stop", "attack", "yield", "save_tyres", "operations", "other")
# context-card fields known before the start; team orders are decisions made during the race (limit 1, no hindsight)
# shortcut: a pre-race field is trusted whatever date its findings carry; filter by source date if a post-race finding slips in
PRE_RACE = {"drivers": ("seat_pressure", "team_status"), "teams": ("upgrades",)}
POOL = 8 # threads waiting on agent calls; the real limit is llm's concurrency setting

INSTRUCTIONS = """You are the Benchmark for a retrospective rating of one Formula 1 race: the best humanly possible
driver and team in each exact car, with those tyres, that information and that grid slot (framework §3 below).
The input is the race as it stood at one decision point: the pre-race picture and every lap up to that point, nothing
after it. Respect every §3 limit, and judge every call on its expected value with what was known then (the radar and
race control messages for weather, the tyres the field was on), never on how it turned out.

Return:
- `ceilings`: the position range the Benchmark reaches from here, for each driver (`subject` = driver id) and team
  (`subject` = team id, the range for its lead car). At the start ("lap 0") give one for every driver and team; later,
  only revise those this point changes (a damaged car gets the Ceiling of the damaged car, not the healthy one).
- `decisions`: the ideal decisions from this point (tyre calls, stop laps, when to attack or yield, when to save tyres;
  for teams strategy and operations), each with the lap, the real decision if it is visible by now, whether the real
  one diverged, and the expected cost of the divergence in positions or time (null if it didn't diverge).
Cite input fields (dotted paths) for everything.

Framework rules:
"""

CITES = {"type": "array", "items": {"type": "string"}, "minItems": 1}
COST = {"type": ["number", "null"], "minimum": 0}
SCHEMA = {"type": "object", "required": ["ceilings", "decisions", "cites"], "properties": {
    "ceilings": {"type": "array", "items": {"type": "object", "required": ["subject", "range", "basis", "cites"], "properties": {
        "subject": {"type": "string"},
        "range": {"type": "array", "items": {"type": "integer", "minimum": 1}, "minItems": 2, "maxItems": 2},
        "basis": {"type": "string"}, "cites": CITES}}},
    "decisions": {"type": "array", "items": {"type": "object", "required": [
        "subject", "kind", "lap", "area", "ideal", "real", "diverged", "expected_value", "cost_positions", "cost_s", "cites"], "properties": {
        "subject": {"type": "string"}, "kind": {"enum": ["driver", "team"]}, "lap": {"type": ["integer", "null"], "minimum": 0},
        "area": {"enum": list(AREAS)}, "ideal": {"type": "string"}, "real": {"type": ["string", "null"]}, "diverged": {"type": "boolean"},
        "expected_value": {"type": "string"}, "cost_positions": COST, "cost_s": COST, "cites": CITES}}},
    "cites": CITES,
}}


def run(ctx, b: dict, data: dict, log: dict) -> dict:
    """Call the Benchmark at every decision point in parallel and keep the latest Ceiling per subject."""
    points = decision_points(b, data, log)
    agent = llm.Agent("benchmark", INSTRUCTIONS + llm.rubric(ctx.framework, RUBRIC), SCHEMA)
    with ThreadPoolExecutor(POOL) as pool:
        outs = list(pool.map(lambda p: ctx.agent(agent, f"lap {p['lap']}", slice_at(b, data, log, p)), points))
    return ctx.step("benchmark_output", "round", {"points": points, "outs": outs}, lambda: _merge(b, points, outs))


def decision_points(b, data, log) -> list[dict]:
    why: dict[int, list[str]] = {0: ["start"]}
    for s in b["pit_stops"] or []:
        why.setdefault(s["lap"], []).append(f"pit stop: {s['driver_id']}")
    for kind, laps in ((data.get("context") or {}).get("neutralisations") or {}).items():
        for lap in laps:
            if lap - 1 not in laps:
                why.setdefault(lap, []).append(kind)
    for e in log["events"]:
        if e["session"] == "race" and e.get("lap") is not None:
            why.setdefault(e["lap"], []).append(f"{e['type']}: {e['driver']}")
    return [{"lap": lap, "why": why[lap]} for lap in sorted(why)]


def slice_at(b, data, log, point) -> dict:
    """What was knowable at the decision point: the pre-race picture and the race up to that lap."""
    lap = point["lap"]
    card, pace = data.get("context") or {}, data.get("pace") or {}
    timing = (b.get("timing") or {}).get("R") or {}
    number = {r["number"]: r["driver_id"] for r in b["results"] or []}  # only the car numbers, never the result
    tyres = {(number.get(l["driver_number"]), l["lap"]): l for l in timing.get("laps") or []}
    laps = [{"lap": l["lap"], "drivers": {t["driver_id"]: {"position": t["position"], "time": t["time"],
                                                          "compound": (tyres.get((t["driver_id"], l["lap"])) or {}).get("compound"),
                                                          "tyre_life": (tyres.get((t["driver_id"], l["lap"])) or {}).get("tyre_life")}
                                          for t in l["timings"]}}
            for l in b["laps"] or [] if l["lap"] <= lap]
    return {
        "decision_point": f"lap {lap}", "why": point["why"],
        "laps_total": events._laps(b),  # shortcut: the distance run, which leaks a red-flag-shortened finish; use the scheduled distance once the bundle has it
        "pre_race": {
            "grid": b["grid"], "qualifying": b["qualifying"], "era": card.get("era"), "points_system": (card.get("stakes") or {}).get("points_system"),
            "standings_before": {k: (card.get("stakes") or {}).get(k) for k in ("drivers", "constructors")},
            "context": {kind: {s: {f: v for f, v in fields.items() if f in PRE_RACE[kind]} for s, fields in subjects.items()}
                        for kind, subjects in log["context"].items()},
            "track_difficulty": data.get("track_difficulty"), "pre_race_expectation": data.get("pre_race_expectation"),
            "drivers": {d: {k: (p or {}).get(k) for k in ("team", "teammate", "qualifying", "practice")} for d, p in (pace.get("drivers") or {}).items()},
            "cars": {t: {k: c.get(k) for k in ("qualifying_rank", "season_form_avg_best_finish", "season_form_rank")} for t, c in (pace.get("cars") or {}).items()},
            "qualifying_expected": {d: e.get("qualifying") for d, e in (data.get("expected") or {}).items()},
        },
        "laps": laps,
        "pit_stops": [{k: s.get(k) for k in ("driver", "team", "lap", "stop", "duration_s")} for s in (data.get("pit_stops") or {}).get("stops") or [] if s["lap"] <= lap],
        "neutralisations": {k: [x for x in v if x <= lap] for k, v in (card.get("neutralisations") or {}).items()},
        "race_control": [{k: m.get(k) for k in ("lap", "category", "flag", "message", "driver_number")}
                         for m in timing.get("race_control") or [] if m.get("lap") is not None and m["lap"] <= lap],
        # what happened, not what it cost: the event's effect on positions is outcome
        "events": [{k: e.get(k) for k in ("id", "type", "driver", "team", "lap", "retired")}
                   for e in log["events"] if e["session"] == "race" and e.get("lap") is not None and e["lap"] <= lap],
    }


def _merge(b, points, outs) -> dict:
    ceilings: dict[str, dict] = {}
    decisions = []
    for p, out in zip(points, outs):
        for c in out["ceilings"]:  # later points revise earlier ones
            history = ceilings.get(c["subject"], {}).get("history", [])
            entry = {"lap": p["lap"], "range": sorted(c["range"]), "basis": c["basis"], "cites": c["cites"]}
            ceilings[c["subject"]] = {**entry, "history": [*history, entry]}
        decisions += [{**d, "decision_point": p["lap"]} for d in out["decisions"]]
    results = {r["driver_id"]: r for r in b["results"] or []}
    teams = {d: r.get("constructor_id") for d, r in results.items()}
    subjects = lambda kind, ids: [{"subject": s, "ceiling": ceilings.get(s),
                                   "actual": (results[s]["position"] if kind == "driver" else
                                              {d: results[d]["position"] for d, t in teams.items() if t == s}),
                                   "ideal": [d for d in decisions if d["subject"] == s],
                                   "divergences": [d for d in decisions if d["subject"] == s and d["diverged"]]} for s in ids]
    return {"decision_points": points, "drivers": subjects("driver", list(results)), "teams": subjects("team", list(dict.fromkeys(t for t in teams.values() if t)))}


def output_of(conn, run_id: int) -> dict | None:
    row = conn.execute("SELECT output FROM step_outputs WHERE run_id = ? AND step = 'benchmark_output' AND status = 'succeeded'", (run_id,)).fetchone()
    return json.loads(row["output"]) if row else None


def for_driver(bench: dict | None, driver: str) -> dict | None:
    return next((d for d in (bench or {}).get("drivers", []) if d["subject"] == driver), None)
