"""Team ratings: the Team judge, pit stops and reliability by code, and the team Writer (spec: Agents, Scoring; framework §6).

Workflow step 8 (team judges, beside the driver judges), 10 (scoring) and 11 (writer) for teams:
- `team_judge`: one call per team. Scores the judgment categories 1–10 (strategy, race operations, car fit & upgrades,
  driver management) with notes and citations, and assesses each mechanical failure of the team for team control.
- `scoring`: pit stops from compute (era median), reliability from the assessed failures, then the §6 weighted mean.
- `writer`: a one-liner and a paragraph per team, in the owner's voice.
Rows land in `ratings` (kind 'team', session 'race'); `tab` is the Teams tab.
"""

import json
from concurrent.futures import ThreadPoolExecutor

from f1pipeline import llm, research, scoring, storage, writing
from f1pipeline.drivers import DID_NOT_START, POOL

JUDGED = ("strategy", "race_operations", "car_fit_upgrades", "driver_management")
JUDGE_RUBRIC = ("§2.2", "§6", "§9", "§10.1")
WRITER_RUBRIC = ("§10.1",)

JUDGE_INSTRUCTIONS = """You are the Team judge for a retrospective rating of one Formula 1 race for one team, rated on
execution against the Benchmark Team. The input is the team's results, pace, pit stops, events (with their §2.2 team
treatment), context and verified research findings. Score each judgment category 1–10 with a short note, citing input
fields (dotted paths) or finding ids ("F12"):
- strategy: the quality of the calls on the information known at the time (process, not outcome), including reactions
  to safety cars, VSCs, weather and rivals;
- race_operations: comms, release safety, correct tyres, team-caused penalties. Team errors neutralised for the drivers
  ("counted in full") count in full here;
- car_fit_upgrades: setup suited to the track, did the upgrades deliver;
- driver_management: team orders clear and fair, equal machinery. Note any unequal parts between the teammates.
Pit stops and reliability are scored by code. For reliability, assess every event in `failures_to_assess` separately
(a double DNF from separate causes is two assessments): `control` is "team" (the team controls it), "customer_pu" (a
customer power unit failed: only partly the team's fault) or "none" (outside the team's control). If the team ran one
car (`one_car`), judge what it ran and say so. Judge as if the team's name were swapped: data first, no reputation.

Framework rules:
"""

WRITER_INSTRUCTIONS = """You are the Team writer. Write a one-line reason (one sentence) and a paragraph (3–6 sentences) on
how this team's race went and why its score landed there, in the owner's voice (the voice reference below). Every
sentence lists its citations: dotted paths into the input (such as "categories.strategy.note"). Use only the scores,
notes and numbers in the input; never add a claim that is not there.

"""

CITES = {"type": "array", "items": {"type": "string"}, "minItems": 1}


def judge_schema(n: dict) -> dict:
    lo, hi = n["scale"]["min"], n["scale"]["max"]
    category = {"type": "object", "required": ["score", "note", "cites"], "properties": {
        "score": {"type": "number", "minimum": lo, "maximum": hi}, "note": {"type": "string"}, "cites": CITES}}
    failure = {"type": "object", "required": ["event", "control", "note", "cites"], "properties": {
        "event": {"type": "string"}, "control": {"enum": ["team", "customer_pu", "none"]}, "note": {"type": "string"}, "cites": CITES}}
    return {"type": "object", "required": ["categories", "failures", "read", "cites"], "properties": {
        "categories": {"type": "object", "required": list(JUDGED), "properties": {c: category for c in JUDGED}},
        "failures": {"type": "array", "items": failure}, "read": {"type": "string"}, "cites": CITES}}


WRITER_SCHEMA = {"type": "object", "required": ["one_liner", "paragraph"],
                 "properties": {"one_liner": writing.SENTENCE, "paragraph": writing.sentences()}}


def rate(ctx, b: dict, data: dict, log: dict, inc: dict | None = None, bench: dict | None = None) -> None:
    """Judge, score and write every team of the round, then store their ratings."""
    n, fw = ctx.framework.numbers, ctx.framework
    tables = {"qualifying": b["qualifying"], "race": b["results"], "sprint": b.get("sprint") or []}
    teams: dict[str, list[str]] = {}
    for t in tables.values():
        for r in t:
            if r.get("constructor_id"):
                teams.setdefault(r["constructor_id"], [])
                if r["driver_id"] not in teams[r["constructor_id"]]:
                    teams[r["constructor_id"]].append(r["driver_id"])
    with storage.connect(ctx.config.db_path) as conn:
        findings = [{k: f[k] for k in ("id", "kind", "statement", "subject")} for f in research.verified(conn, ctx.run_id)]

    plan = {t: _plan(b, data, log, t, ds, tables, inc, bench) for t, ds in teams.items()}
    agent = llm.Agent("team_judge", JUDGE_INSTRUCTIONS + llm.rubric(fw, JUDGE_RUBRIC), judge_schema(n))
    with ThreadPoolExecutor(POOL) as pool:
        judged = dict(zip(plan, pool.map(lambda t: research.judge(ctx, agent, f"team:{t}", {**plan[t]["inputs"], "findings": findings}), plan)))

    rows = {t: ctx.step("scoring", f"team:{t}", {"plan": plan[t], "judged": judged[t], "numbers": n},
                        lambda t=t: _score(n, data, plan[t], judged[t])) for t in teams}
    with storage.connect(ctx.config.db_path) as conn:
        conn.execute("DELETE FROM ratings WHERE run_id = ? AND kind = 'team'", (ctx.run_id,))  # a resumed run rewrites its rows
        for t, r in rows.items():
            conn.execute("INSERT INTO ratings (run_id, kind, subject, session, name, team, status, score, confidence, breakdown, notes)"
                         " VALUES (?, 'team', ?, 'race', ?, ?, ?, ?, ?, ?, ?)",
                         (ctx.run_id, t, t, t, r["status"], r["score"], "low" if judged[t]["low_confidence"] else b.get("data_confidence"),
                          json.dumps(r["breakdown"]), json.dumps(r["notes"])))

    voice = ctx.config.voice_path.read_text(encoding="utf-8")
    prompt = WRITER_INSTRUCTIONS + voice + "\n\nFramework rules:\n" + llm.rubric(fw, WRITER_RUBRIC)
    win = {t: {"rated": f"writer:team:{t}", "team": t, "score": rows[t]["score"], "categories": rows[t]["notes"]["categories"],
               "read": rows[t]["notes"]["read"]} for t in teams}
    with ThreadPoolExecutor(POOL) as pool:
        written = list(pool.map(lambda t: ctx.agent(llm.Agent("writer", prompt, WRITER_SCHEMA, check=writing.check(win[t])), f"team:{t}", win[t]), teams))
    with storage.connect(ctx.config.db_path) as conn:
        for t, out in zip(teams, written):
            conn.execute("UPDATE ratings SET one_liner = ?, paragraph = ?, notes = json_set(notes, '$.writing', json(?))"
                         " WHERE run_id = ? AND kind = 'team' AND subject = ?",
                         (writing.text(out["one_liner"]), writing.text(out["paragraph"]), json.dumps(out), ctx.run_id, t))


def _plan(b, data, log, team, drivers, tables, inc=None, bench=None) -> dict:
    """The judge's input slice: this team's rows, pace, stops and events (no scores), plus the facts scoring needs."""
    evs = [e for e in log["events"] if e.get("team") == team]
    failures = [e for e in evs if e["type"] == "mechanical_failure" and e["supported_by_data"]]
    # one car: a session the team ran (or started) with fewer than two cars (substitute, DNS)
    ran_ = {s: [r["driver_id"] for r in t if r["driver_id"] in drivers and (s == "qualifying" or r.get("status") not in DID_NOT_START)]
            for s, t in tables.items() if t}
    one_car = {s: ds for s, ds in ran_.items() if len(ds) < 2}
    pace, card = data.get("pace") or {}, data.get("context") or {}
    stops = [s for s in (data.get("pit_stops") or {}).get("stops") or [] if s["team"] == team]
    inputs = {
        "rated": f"team:{team}", "team": team, "drivers": drivers, "one_car": one_car,
        "results": [r for r in b["results"] if r["driver_id"] in drivers], "qualifying": [r for r in b["qualifying"] if r["driver_id"] in drivers],
        "expected": {d: (data.get("expected") or {}).get(d) for d in drivers},
        "car": (pace.get("cars") or {}).get(team), "pace": {d: (pace.get("drivers") or {}).get(d) for d in drivers},
        "pit_stops": stops, "pit_era_median_s": (data.get("pit_stops") or {}).get("era_median_s"),
        "position_changes": [p for p in data.get("position_changes") or [] if p["driver"] in drivers],
        "context": {"era": card.get("era"), "weather": card.get("weather"), "neutralisations": card.get("neutralisations"),
                    "team": log["context"]["teams"].get(team)},
        "events": evs, "failures_to_assess": failures, "unknown": data.get("unknown"),
        # teammate collisions with their cost to the team (§5), for driver management
        "teammate_incidents": [x for x in (inc or {}).get("incidents", []) if x["teammates"] and len(set(x["fault"]) & set(drivers)) >= 2],
        # §6 strategy: the Benchmark Team's ideal calls at each decision point, and where this team diverged
        "benchmark": next((x for x in (bench or {}).get("teams", []) if x["subject"] == team), None),
    }
    return {"inputs": inputs, "team": team, "failures": [e["id"] for e in failures], "one_car": one_car,
            "team_errors": [{k: e[k] for k in ("id", "driver", "positions", "note")} for e in evs if e["type"] == "team_error" and e["supported_by_data"]],
            "slow_stops": [{k: s[k] for k in ("driver", "lap", "duration_s", "lost_s")} for s in stops if (s["lost_s"] or 0) > 0]}


def _score(n, data, p, j) -> dict:
    pits = data.get("pit_stops")
    if pits is None:
        pit = scoring._unrated(scoring.NA, "no pit data for this round (2010: pit stops not recorded)")
    elif pits["team_scores"].get(p["team"]) is None:
        # shortcut: the era median comes from this season's earlier rounds only, so round 1 has none; add last season's stops to the bundle if round 1 must be rated
        pit = scoring._unrated(scoring.NA, "no era median yet (no earlier rounds this season)")
    else:
        pit = pits["team_scores"][p["team"]]
    assessed = {f["event"]: f for f in j["failures"]}
    kinds = [(e, (assessed.get(e) or {}).get("control", "team")) for e in p["failures"]]  # an unassessed failure counts as the team's
    rel = scoring.reliability_score(n, [{"kind": k, "ref": e} for e, k in kinds if k != "none"])
    categories = {c: {"status": scoring.RATED, **j["categories"][c]} for c in JUDGED}
    categories["pit_stops"] = {"status": pit["status"], "score": pit["score"], "breakdown": pit["breakdown"]}
    categories["reliability"] = {"status": rel["status"], "score": rel["score"], "breakdown": rel["breakdown"],
                                 "assessments": [assessed[e] for e in p["failures"] if e in assessed]}
    result = scoring.team_score(n, {c: categories[c]["score"] for c in n["team_weights"]})
    notes = {"categories": {c: categories[c] for c in n["team_weights"]}, "read": j["read"], "cites": j["cites"],
             **{k: p[k] for k in ("one_car", "team_errors", "slow_stops")}}
    return {**result, "notes": notes}


def tab(conn, run_id: int) -> list[dict]:
    """The Teams tab: category scores, the team score, data confidence, the one-liner and paragraph, and the breakdown."""
    out = []
    for r in conn.execute("SELECT * FROM ratings WHERE run_id = ? AND kind = 'team' ORDER BY rowid", (run_id,)):
        notes = json.loads(r["notes"])
        out.append({"team": r["subject"], "status": r["status"], "score": r["score"], "confidence": r["confidence"],
                    "one_liner": r["one_liner"], "paragraph": r["paragraph"], "categories": notes["categories"],
                    "breakdown": json.loads(r["breakdown"]), "notes": notes})
    return out
