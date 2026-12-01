"""Workflow step 6: the Steward reviewer (spec: Agents; framework §8).

Every penalty, non-penalty and race-control decision that changed a result is checked against 2–3 precedents: the
owner's own analysed decisions first (same season, then nearby seasons; the published version of each round), then
research findings. The incidents are already rated (step 5, passed in as `inc`) before the reviewer reads any verdict.
Code keeps only precedents that resolve, marks "insufficient precedent" with fewer than 2 (neutralising nothing), keeps
each effect in the verdict's direction (and inside a post-race penalty's real before/after swing), and writes one bias
log row per driver per verdict. `neutralisations` feeds driver scoring; the review never touches the race score.
Step `stewarding`/round; rows in `stewarding` and `bias_log`; `tab` is the Stewarding tab (GET /runs/{id}/stewarding).
"""

import json
from collections import Counter

from f1pipeline import llm, research, storage

VERDICTS = ("consistent", "too_harsh", "too_lenient", "missed", "procedurally_inconsistent")
INSUFFICIENT = "insufficient precedent"
# which effects a verdict neutralises: positions lost (< 0), gained (> 0) or both (§8 table)
DIRECTION = {"too_harsh": lambda p: p < 0, "too_lenient": lambda p: p > 0, "missed": lambda p: p > 0, "procedurally_inconsistent": lambda p: True}
FLAGGED = ("missed", "procedurally_inconsistent")
NOTE = "Counts only. A count is not evidence of bias: a claim needs a consistent pattern across enough comparable cases."

INSTRUCTIONS = """You are the Steward reviewer for a retrospective rating of one Formula 1 round. List every penalty,
non-penalty and race-control decision that changed a result, from the race control messages, FIA documents and research
findings in the input. Use the final official outcome; if a decision was overturned on appeal or review, give the
original in `overturned`. A decision the stewards missed (should have been penalised, wasn't) has no document: base it
on the incident judge's rating (its id "I3" in `incident`) plus findings.

For each decision: the incident judge has already rated the incident on its merits; do not re-rate it. Find 2-3
comparable incidents: from `own_precedents` first (cite its `ref`; same season first, then nearby seasons), then from
findings (cite the finding id "F12"). Note the steward panel of each where known. Check the regulations and driving
guidelines in force at the time and the procedure, then give the verdict and its effect: for each affected driver the
positions the decision moved them (+ gained, - lost; for too harsh only the excess penalty's share). Cite everything.

Framework rules:
"""

CITES = llm.CITES
TEXT = {"type": "string"}
NULLABLE = {"type": ["string", "null"]}


def schema() -> dict:
    return {"type": "object", "required": ["decisions"], "properties": {"decisions": {"type": "array", "items": {"type": "object",
        "required": ["session", "lap", "kind", "source", "description", "drivers", "incident", "applied", "decision", "overturned", "panel",
                     "precedents", "rules", "procedure", "verdict", "effects", "cites"],
        "properties": {
            "session": {"enum": ["qualifying", "sprint", "race"]}, "lap": {"type": ["integer", "null"]},
            "kind": {"enum": ["penalty", "no_penalty", "race_control"]}, "source": {"enum": ["race_control", "fia_document", "finding", "missed"]},
            "description": TEXT, "drivers": {"type": "array", "items": TEXT}, "incident": NULLABLE,
            "applied": {"enum": ["in_race", "post_race", "none"]}, "decision": TEXT,
            "overturned": {"anyOf": [{"type": "null"}, {"type": "object", "required": ["original", "by"], "properties": {"original": TEXT, "by": TEXT}}]},
            "panel": NULLABLE,
            "precedents": {"type": "array", "items": {"type": "object", "required": ["source", "ref", "description", "season", "panel"], "properties": {
                "source": {"enum": ["own", "finding"]}, "ref": TEXT, "description": TEXT, "season": {"type": ["integer", "null"]}, "panel": NULLABLE}}},
            "rules": TEXT, "procedure": {"type": "object", "required": ["consistent", "note"], "properties": {"consistent": {"type": "boolean"}, "note": TEXT}},
            "verdict": {"enum": list(VERDICTS)},
            "effects": {"type": "array", "items": {"type": "object", "required": ["driver", "positions", "note"], "properties": {
                "driver": TEXT, "positions": {"type": "integer"}, "note": TEXT}}},
            "cites": CITES}}}}}


def run(ctx, b: dict, data: dict, log: dict, inc: dict) -> dict:
    """Review every decision; `inc` (the incident judge's rated incidents) is required, so the merits come first."""
    season, rnd = b["season"], b["round"]
    number = {r.get("number"): r["driver_id"] for r in b["results"] or []}
    race = (b.get("timing") or {}).get("R") or {}
    # shortcut: every race control message goes in (flags too); filter to decisions if prompts get too long
    messages = [{**{k: m.get(k) for k in ("lap", "category", "flag", "message")}, "driver": number.get(m.get("driver_number"))}
                for m in race.get("race_control") or []]
    with storage.connect(ctx.config.db_path) as conn:
        found = research.verified(conn, ctx.run_id)
        own = precedents(conn, season, rnd)
    inputs = {"rated": f"stewarding:{season}/{rnd}", "season": season, "round": rnd, "results": b["results"], "sprint": b.get("sprint"),
              "on_track_finish": on_track(b), "race_control": messages, "incidents": inc["incidents"],
              "events": [{k: e[k] for k in ("id", "type", "session", "driver", "lap", "positions")} for e in log["events"]],
              "own_precedents": [{k: p[k] for k in ("ref", "season", "round", "description", "decision", "verdict", "panel")} for p in own],
              "findings": [{k: f[k] for k in ("id", "kind", "statement", "subject")} for f in found]}
    agent = llm.Agent("steward_reviewer", INSTRUCTIONS + llm.rubric(ctx.framework, ("§8", "§10.1")), schema())
    judged = research.judge(ctx, agent, "round", inputs)
    with storage.connect(ctx.config.db_path) as conn:
        ids = {f["id"] for f in research.verified(conn, ctx.run_id)}  # incl. findings the research loop fetched on request
    who = {r["driver_id"]: r for r in (b["results"] or []) + (b.get("sprint") or [])}
    review = ctx.step("stewarding", "round", {"judged": judged, "own": own, "ids": sorted(ids)}, lambda: _review(b, judged, own, ids, inc, who))
    _store(ctx, b, review)
    return review


def on_track(b: dict) -> dict:
    """Each driver's position on the last lap they completed: the result before any post-race penalty."""
    out = {}
    for lap in b["laps"] or []:
        for t in lap["timings"]:
            out[t["driver_id"]] = t["position"]
    return out


def _review(b, judged, own, ids, inc, who) -> dict:
    refs = {p["ref"]: p for p in own}
    incidents = {x["id"] for x in inc["incidents"]}
    track, classified = on_track(b), {r["driver_id"]: r["position"] for r in b["results"] or []}
    out = []
    for x in judged["decisions"]:
        if x["verdict"] == "missed" and x["incident"] not in incidents:
            continue  # a missed decision has no document: without the incident judge's rating there is nothing to stand on
        kept = [{**p, **{k: refs[p["ref"]][k] for k in ("season", "round", "description", "decision", "verdict", "panel")}, "source": "own"}
                for p in x["precedents"] if p["source"] == "own" and p["ref"] in refs]
        kept.sort(key=lambda p: (p["season"] != b["season"], abs(p["season"] - b["season"])))
        kept += [p for p in x["precedents"] if p["source"] == "finding" and p["ref"] in ids]
        kept = kept[:3]
        verdict = x["verdict"] if len(kept) >= 2 else INSUFFICIENT
        effects, unmeasured = [], False
        for e in x["effects"]:
            n = e["positions"]
            if x["applied"] == "post_race":  # §8: limited to the swing from the on-track order; without that order, nothing
                if x["session"] == "race" and e["driver"] in track and e["driver"] in classified:
                    swing = int(track[e["driver"]]) - int(classified[e["driver"]])  # + gained / - lost by the post-race penalty
                    n = max(min(n, swing), 0) if swing >= 0 else min(max(n, swing), 0)
                else:
                    n, unmeasured = 0, True
            hit = verdict in DIRECTION and DIRECTION[verdict](n)
            effects.append({**e, "positions": n, "adjust": n if hit else 0})
        out.append({**x, "id": f"S{len(out) + 1}", "proposed": x["verdict"], "verdict": verdict, "precedents": kept,
                    "flagged": verdict in FLAGGED or unmeasured, "effects": effects,
                    "bias": [{"driver": d, "team": (who.get(d) or {}).get("constructor_id"), "nationality": (who.get(d) or {}).get("nationality")}
                             for d in x["drivers"]]})
    return {"decisions": out}


def neutralisations(review: dict | None, d: str, session: str) -> dict:
    """Driver scoring's view: the positions a verdict neutralises for that driver, and the flags (missed, procedural)."""
    mine = [(x, e) for x in (review or {}).get("decisions", []) if x["session"] == session for e in x["effects"] if e["driver"] == d]
    return {"neutralisations": [{"event": f"{x['id']} {x['verdict']}", "adjust": e["adjust"], "ref": "; ".join(x["cites"])} for x, e in mine if e["adjust"]],
            "flags": [f"stewarding {x['id']}: {x['verdict']} (flagged)" for x, _ in mine if x["flagged"]]}


def _store(ctx, b, review) -> None:
    with storage.connect(ctx.config.db_path) as conn:
        conn.execute("DELETE FROM stewarding WHERE run_id = ?", (ctx.run_id,))  # a resumed run rewrites its rows
        conn.execute("DELETE FROM bias_log WHERE run_id = ?", (ctx.run_id,))
        for x in review["decisions"]:
            conn.execute("INSERT INTO stewarding (run_id, decision, season, round, verdict, record) VALUES (?, ?, ?, ?, ?, ?)",
                         (ctx.run_id, x["id"], b["season"], b["round"], x["verdict"], json.dumps(x)))
            for r in x["bias"]:
                conn.execute("INSERT OR REPLACE INTO bias_log (run_id, decision, driver, team, nationality, verdict) VALUES (?, ?, ?, ?, ?, ?)",
                             (ctx.run_id, x["id"], r["driver"], r["team"], r["nationality"], x["verdict"]))


def _version_runs(conn, season=None, rnd=None) -> list[int]:
    """One run per other round: its published version, else its newest one awaiting review (until publishing exists)."""
    rows = conn.execute("SELECT id, season, round, status FROM runs WHERE status IN ('published', 'needs_review') ORDER BY version").fetchall()
    best = {}
    for r in rows:
        key = (r["season"], r["round"])
        if key != (season, rnd) and (best.get(key, (None, ""))[1] != "published" or r["status"] == "published"):
            best[key] = (r["id"], r["status"])
    return [i for i, _ in best.values()]


def precedents(conn, season: int, rnd: int) -> list[dict]:
    """The owner's own analysed decisions of other rounds, same season first, then nearest seasons."""
    runs = _version_runs(conn, season, rnd)
    rows = conn.execute(f"SELECT * FROM stewarding WHERE run_id IN ({','.join('?' * len(runs))})", runs).fetchall() if runs else []
    out = [{**json.loads(r["record"]), "ref": f"{r['season']}/{r['round']} {r['decision']}", "season": r["season"], "round": r["round"]} for r in rows]
    return sorted(out, key=lambda p: (p["season"] != season, abs(p["season"] - season), p["round"]))


def tab(conn, run_id: int) -> dict | None:
    """The Stewarding tab: each decision with its precedents, verdict and effect, this run's bias rows and the log's counts."""
    run = conn.execute("SELECT season, round FROM runs WHERE id = ?", (run_id,)).fetchone()
    rows = conn.execute("SELECT record FROM stewarding WHERE run_id = ? ORDER BY rowid", (run_id,)).fetchall()
    step = conn.execute("SELECT 1 FROM step_outputs WHERE run_id = ? AND step = 'stewarding' AND status = 'succeeded'", (run_id,)).fetchone()
    if step is None:
        return None
    mine = [dict(r) for r in conn.execute("SELECT driver, team, nationality, verdict, decision FROM bias_log WHERE run_id = ? ORDER BY rowid", (run_id,))]
    runs = [run_id, *_version_runs(conn, run["season"], run["round"])]
    log = conn.execute(f"SELECT driver, team, nationality, verdict FROM bias_log WHERE run_id IN ({','.join('?' * len(runs))})", runs).fetchall()
    counts = {by: [{"subject": s, "total": sum(v.values()), "verdicts": dict(v)}
                   for s, v in sorted(_count(log, by).items(), key=lambda kv: str(kv[0]))] for by in ("driver", "team", "nationality")}
    return {"decisions": [json.loads(r["record"]) for r in rows], "bias_log": {"rows": mine, "counts": counts, "note": NOTE}}


def _count(rows, by) -> dict:
    out: dict = {}
    for r in rows:
        out.setdefault(r[by], Counter())[r["verdict"]] += 1
    return out
