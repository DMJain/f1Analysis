"""Workflow step 4: the Context agent and the Events agent (spec: Agents, Workflow; framework §2.1, §2.2).

- `context`: fills the context-card fields data can't (upgrades, seat pressure, team status, team orders). Each field
  must cite verified finding ids; a field without them stays unknown (None). Not called when there are no findings.
- `events`: logs every uncontrollable event with its effect, and checks claimed problems (claim findings, owner
  observations) against the data. Code then applies the §2.2 treatment: the per-driver neutralisations that move the
  controlled result (scoring), the driver flags for the rating notes, and the team treatment for the team judges.
`run` returns `{context, events, claims}` (step `event_log`, served as GET /runs/{id}/events); `for_session` slices it per driver.
"""

import json

from f1pipeline import llm, research, stewards, storage

TYPES = ("hit_by_car", "mechanical_failure", "team_error", "safety_car", "vsc", "red_flag", "debris",
         "blocked_in_qualifying", "weather_timing", "team_orders")
TIMING = ("safety_car", "vsc", "red_flag")
# §2.2: (driver treatment, team treatment) by event type
TREATMENT = {
    "hit_by_car": ("neutralised in proportion: the other driver's fault share of the loss is removed", "not counted against the team"),
    "mechanical_failure": ("neutralised; laps completed are rated", "counted against the team if in its control"),
    "team_error": ("neutralised", "counted in full"),
    **{t: ("neutralised: positions lost or gained purely by timing are removed", "strategy reaction still judged") for t in TIMING},
    **{t: ("neutralised", "reaction still judged") for t in ("debris", "blocked_in_qualifying", "weather_timing")},
    "team_orders": ("neutralised; pace before the order noted", "judged under driver management"),
}
CONTEXT_FIELDS = {"drivers": ("seat_pressure", "team_status"), "teams": ("upgrades", "team_orders")}

CONTEXT_INSTRUCTIONS = """You are the Context agent for a retrospective rating of one Formula 1 round. Fill the context-card
fields the data can't: per team its upgrades and team orders, per driver their seat pressure and team status (No.1 / No.2).
Use only the verified findings in the input and cite their ids ("F12") for every field you fill. If no finding supports a
field, leave it out: it stays unknown. Never guess.

Framework rules:
"""

EVENTS_INSTRUCTIONS = """You are the Events agent for a retrospective rating of one Formula 1 round. Log every uncontrollable
event (types: hit_by_car, mechanical_failure, team_error, safety_car, vsc, red_flag, debris, blocked_in_qualifying,
weather_timing, team_orders), one entry per driver it affected, with its session, lap and effect: `positions` gained
(positive) or lost (negative) purely through the event, and the time if known. For a safety car, VSC or red flag say
whose call made the difference (`call`: driver, team or timing luck). For a hit by another car give the other driver's
fault share. For team orders say whether the driver obeyed. Set `retired` if the event ended the driver's session.

Check every claimed problem (claim findings, owner observations) against the lap data, pit stops and position changes:
list each in `claims` with whether the data supports it. An event based on a claim (`basis` "claim") that the data
doesn't support gets `supported_by_data` false. Cite input fields (dotted paths) or finding ids for everything.

Framework rules:
"""

CITES = {"type": "array", "items": {"type": "string"}, "minItems": 1}
FIELD = {"type": "object", "required": ["value", "cites"], "properties": {"value": {"type": "string"}, "cites": CITES}}
CONTEXT_SCHEMA = {"type": "object", "required": ["drivers", "teams"], "properties": {
    k: {"type": "object", "additionalProperties": {"type": "object", "properties": {f: FIELD for f in fields}}}
    for k, fields in CONTEXT_FIELDS.items()}}
EVENTS_SCHEMA = {"type": "object", "required": ["events", "claims"], "properties": {
    "events": {"type": "array", "items": {"type": "object", "required": ["type", "session", "driver", "positions", "basis", "supported_by_data", "note", "cites"],
                                          "properties": {
        "type": {"enum": list(TYPES)}, "session": {"enum": ["qualifying", "sprint", "race"]}, "driver": {"type": "string"},
        "lap": {"type": ["integer", "null"]}, "positions": {"type": "integer"}, "time_s": {"type": ["number", "null"]},
        "basis": {"enum": ["data", "claim"]}, "supported_by_data": {"type": "boolean"},
        "other_fault_share": {"type": ["number", "null"], "minimum": 0, "maximum": 1},
        "call": {"enum": ["driver", "team", "timing", None]}, "obeyed": {"type": ["boolean", "null"]}, "retired": {"type": "boolean"},
        "note": {"type": "string"}, "cites": CITES}}},
    "claims": {"type": "array", "items": {"type": "object", "required": ["claim", "supported", "note", "cites"], "properties": {
        "claim": {"type": "string"}, "supported": {"type": "boolean"}, "note": {"type": "string"}, "cites": CITES}}},
}}


def run(ctx, b: dict, data: dict) -> dict:
    fw = ctx.framework
    with storage.connect(ctx.config.db_path) as conn:
        found = research.verified(conn, ctx.run_id)
        claims = [f for f in research.all_findings(conn, ctx.run_id) if f["kind"] == "claim"]
    facts = [{k: f[k] for k in ("id", "kind", "statement", "subject")} for f in found]
    teams = {r["driver_id"]: r.get("constructor_id") for t in (b["qualifying"], b["results"], b.get("sprint") or []) for r in t}
    context = {"drivers": {d: dict.fromkeys(CONTEXT_FIELDS["drivers"]) for d in teams},
               "teams": {t: dict.fromkeys(CONTEXT_FIELDS["teams"]) for t in dict.fromkeys(teams.values()) if t}}
    if facts:
        agent = llm.Agent("context", CONTEXT_INSTRUCTIONS + llm.rubric(fw, ("§2.1",)), CONTEXT_SCHEMA)
        out = ctx.agent(agent, "round", {"card": data.get("context"), "drivers": teams, "findings": facts})
        ids = {f["id"] for f in facts}
        for kind, subjects in context.items():
            for s, fields in subjects.items():
                for f in fields:
                    got = ((out.get(kind) or {}).get(s) or {}).get(f)
                    if got and set(got["cites"]) <= ids:  # a field cited to anything but a verified finding stays unknown
                        fields[f] = got

    agent = llm.Agent("events", EVENTS_INSTRUCTIONS + llm.rubric(fw, ("§2.1", "§2.2", "§10.2")), EVENTS_SCHEMA)
    facts = [{k: f[k] for k in ("id", "kind", "statement", "subject")} for f in research.without_verdicts(found)]  # spec: kept from verdicts
    claims = research.without_verdicts(claims)
    inputs = {"results": without_penalties(b, b["results"]), "qualifying": b["qualifying"], "sprint": without_penalties(b, b.get("sprint")), "laps_total": _laps(b),
              "neutralisations": (data.get("context") or {}).get("neutralisations"), "weather": (data.get("context") or {}).get("weather"),
              "position_changes": data.get("position_changes"), "pit_stops": (data.get("pit_stops") or {}).get("stops"),
              "pace": {d: (p or {}).get("race") for d, p in ((data.get("pace") or {}).get("drivers") or {}).items()},
              "findings": facts, "claims": [{k: f[k] for k in ("id", "origin", "statement", "subject", "status")} for f in claims]}
    out = ctx.agent(agent, "round", inputs)
    return ctx.step("event_log", "round", {"context": context, "events": out, "teams": teams},
                    lambda: {"context": context, "events": [_treat(i, e, teams) for i, e in enumerate(out["events"], 1)], "claims": out["claims"]})


def log_of(conn, run_id: int) -> dict | None:
    row = conn.execute("SELECT output FROM step_outputs WHERE run_id = ? AND step = 'event_log' AND status = 'succeeded'", (run_id,)).fetchone()
    return json.loads(row["output"]) if row else None


def without_penalties(b: dict, rows: list[dict] | None) -> list[dict] | None:
    """Result rows with no verdict in them: no points, no penalty status, the race position as on track (before post-race penalties)."""
    if rows is None:
        return None
    track = stewards.on_track(b) if rows is b["results"] else {}
    # shortcut: the sprint has no lap positions, so its classified position (maybe post-penalty) is dropped; upgrade if sprint laps arrive
    return [{"driver_id": r["driver_id"], "name": r.get("name"), "constructor_id": r.get("constructor_id"), "grid": r.get("grid"),
             "laps": r.get("laps"), "position": track.get(r["driver_id"]),
             "status": None if research.is_verdict(r.get("status")) else r.get("status")} for r in rows]


def _laps(b) -> int | None:
    return max((int(r["laps"]) for r in b["results"] if r.get("laps") not in (None, "")), default=None)


def _treat(i, e, teams) -> dict:
    """§2.2 by code: the treatment for the driver and the team, and the positions removed from the controlled result."""
    driver, team = TREATMENT[e["type"]]
    adjust, flag = e["positions"], None
    if not e["supported_by_data"]:
        driver, team, adjust = "nothing neutralised: the data doesn't support the claim", "nothing counted", 0
    elif e["type"] == "hit_by_car":
        share = 1 if e.get("other_fault_share") is None else e["other_fault_share"]
        adjust = round(e["positions"] * share)  # shortcut: whole positions, half rounds to even; fine until incident judge (11) gives time
    elif e["type"] in TIMING and e.get("call") == "driver":
        driver, adjust = "credited to the driver: the gain came from their own call", 0
    elif e["type"] in TIMING and e.get("call") == "team":
        driver, team = "neutralised: the gain came from the team's call", "credited to team strategy"
    elif e["type"] == "team_orders" and e.get("obeyed") is False:
        driver, team, adjust = "rated on merit; ignored team orders flagged", "flagged under driver management: team orders ignored", 0
        flag = f"ignored team orders (lap {e.get('lap')})"
    return {**e, "id": f"E{i}", "team": teams.get(e["driver"]), "adjust": adjust, "flag": flag, "treatment": {"driver": driver, "team": team}}


def for_session(log: dict, driver: str, session: str) -> list[dict]:
    return [e for e in log["events"] if e["driver"] == driver and e["session"] == session]
