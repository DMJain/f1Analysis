"""Driver ratings: the Driver judge, scoring by code, and the Writer's one-line reasons (spec: Agents, Scoring, Voice).

Workflow steps 8 (driver judges), 10 (scoring) and 11 (writer) for drivers:
- `driver_judge`: one call per driver per session, in parallel up to the concurrency limit. Its input is that driver's
  slice of the bundle and compute data, never another driver's scores. It picks a value inside each addition range of
  the numbers file (the ranges are in its output schema, so an out-of-range value fails validation and is retried),
  marks each category relevant or N/A with a note and citations, and gives its read of how the session went.
- `scoring`: code turns judgments into session and weekend scores (scoring.score_session / weekend_score).
- `writer`: one call per driver, a one-line reason per score and a weekend paragraph in the owner's voice (voice.md),
  every sentence citing its input (writing.py).
Rows land in `ratings` (kind 'driver'); `tab` is the Drivers tab.
"""

import json
from concurrent.futures import ThreadPoolExecutor

from f1pipeline import benchmark, events, incidents, llm, research, scoring, stewards, storage, writing

JUDGE_RUBRIC = ("§1", "§4", "§9", "§10.1", "§11")
WRITER_RUBRIC = ("§10.1",)
DID_NOT_START = ("Did not start", "Withdrew", "Did not qualify", "Did not prequalify")
POOL = 8  # threads waiting on agent calls; the real limit is llm's concurrency setting

JUDGE_INSTRUCTIONS = """You are the Driver judge for a retrospective rating of one Formula 1 session for one driver.
The input is that driver's session result, their Expected range, the pace model, position changes, pit stops, the
context card and verified research findings. Code computes the score from what you return; you never give a score.

For each category: say whether it was relevant this session (N/A is not zero), and if relevant pick a value inside its
range from how the session actually went. Write a short note, and cite the input fields (as dotted paths such as
"pace.race.delta_to_field_s") or finding ids ("F12") you used. Give your read of how the session went (a fighting drive
or a lucky one), and estimate the teammate's strength from this round only. Use status "rated" unless too little was
seen to judge (NR) or the session is not relevant (N/A); then give the cause in status_reason. Judge as if the
driver's name were swapped (name-swap test): data first, no reputation. In the race, `benchmark` is what the best
humanly possible driver would have reached (the Ceiling) and done: set `exceptional_conditions` true only if the driver
hit the Ceiling in exceptionally hard conditions (for a win: clean and contested).

Framework rules:
"""

WRITER_INSTRUCTIONS = """You are the Writer. Write a one-line reason for each of this driver's scores, in the owner's voice
(the voice reference below). One sentence each, saying how it went and why the score landed there. Then a paragraph
(3–6 sentences) telling how the weekend went for them. Every sentence lists its citations: dotted paths into the input
(such as "sessions.1.read") or ids it carries. Use only the judgments, notes and numbers in the input; never add a
claim that is not there. For NR or N/A, say why it wasn't rated.

"""


def judge_schema(n: dict, statuses: list[str]) -> dict:
    """The judge's output schema, with each addition range taken from the numbers file."""
    cites = {"type": "array", "items": {"type": "string"}, "minItems": 1}
    category = lambda rng: {
        "type": "object", "required": ["relevant", "value", "note", "cites"],
        "properties": {"relevant": {"type": "boolean"}, "value": {"type": ["number", "null"], "minimum": rng[0], "maximum": rng[1]},
                       "note": {"type": "string"}, "cites": cites}}
    adds = {k: v for k, v in n["additions"].items() if isinstance(v, list)}  # the beat_expected numbers are computed, not judged
    return {
        "type": "object", "required": ["status", "status_reason", "categories", "read", "teammate_strength", "cites"],
        "properties": {
            "status": {"enum": statuses}, "status_reason": {"type": ["string", "null"]},
            "categories": {"type": "object", "required": list(adds), "properties": {k: category(r) for k, r in adds.items()}},
            "read": {"type": "string"},
            "teammate_strength": {"type": "object", "required": ["estimate", "note"],
                                  "properties": {"estimate": {"enum": ["stronger", "similar", "weaker", "unknown"]}, "note": {"type": "string"}}},
            "exceptional_conditions": {"type": "boolean"},
            "cites": cites,
        },
    }


def writer_schema(sessions: list[str]) -> dict:
    keys = [*sessions, "weekend"]
    return {"type": "object", "required": ["reasons", "paragraph"], "properties": {"reasons": {
        "type": "object", "required": keys, "properties": {k: writing.SENTENCE for k in keys}}, "paragraph": writing.sentences()}}


def rate(ctx, b: dict, data: dict, log: dict, inc: dict | None = None, bench: dict | None = None, rev: dict | None = None) -> None:
    """Judge, score and write every driver of the round, then store their ratings."""
    n, fw = ctx.framework.numbers, ctx.framework
    sessions = ["qualifying", "race"] + (["sprint"] if b.get("sprint", []) != [] else [])  # [] = no sprint this weekend
    tables = {"qualifying": b["qualifying"], "race": b["results"], "sprint": b.get("sprint")}
    tables = {s: None if t is None else {r["driver_id"]: r for r in t} for s, t in tables.items() if s in sessions}
    drivers = list(dict.fromkeys(d for s in ("race", "qualifying", "sprint") for d in (tables.get(s) or {})))
    info = {d: _info(d, tables) for d in drivers}
    with storage.connect(ctx.config.db_path) as conn:
        findings = [{k: f[k] for k in ("id", "kind", "statement", "subject")} for f in research.verified(conn, ctx.run_id)]

    plan = {(d, s): _plan(n, b, data, log, inc, bench, d, s, tables[s], info, rev) for d in drivers for s in sessions}
    _wins(plan, info, data)
    calls = [(key, p) for key, p in plan.items() if "inputs" in p]
    with ThreadPoolExecutor(POOL) as pool:
        judged = dict(zip([k for k, _ in calls], pool.map(lambda kp: research.judge(ctx,
            llm.Agent("driver_judge", JUDGE_INSTRUCTIONS + llm.rubric(fw, JUDGE_RUBRIC), judge_schema(n, kp[1]["statuses"])),
            f"{kp[0][0]}:{kp[0][1]}", {**kp[1]["inputs"], "findings": findings}), calls)))

    rows = {d: ctx.step("scoring", d, {"plan": [plan[(d, s)] for s in sessions], "judged": [judged.get((d, s)) for s in sessions], "numbers": n},
                        lambda d=d: _score(n, b, d, sessions, plan, judged)) for d in drivers}
    _store(ctx, info, rows, b.get("data_confidence"), {k for k, j in judged.items() if j["low_confidence"]})

    voice = ctx.config.voice_path.read_text(encoding="utf-8")
    prompt = WRITER_INSTRUCTIONS + voice + "\n\nFramework rules:\n" + llm.rubric(fw, WRITER_RUBRIC)
    win = {d: writing.uncited(_writer_input(d, info[d], rows[d])) for d in drivers}
    with ThreadPoolExecutor(POOL) as pool:
        written = list(pool.map(lambda d: ctx.agent(llm.Agent("writer", prompt, writer_schema(sessions), check=writing.check(win[d]), role="writer"), d, win[d]), drivers))
    with storage.connect(ctx.config.db_path) as conn:
        for d, out in zip(drivers, written):
            for session, line in out["reasons"].items():
                weekend = session == "weekend"  # the paragraph is the weekend's
                conn.execute("UPDATE ratings SET one_liner = ?, paragraph = ?, notes = json_set(notes, '$.writing', json(?))"
                             " WHERE run_id = ? AND kind = 'driver' AND subject = ? AND session = ?",
                             (writing.text(line), writing.text(out["paragraph"]) if weekend else None,
                              json.dumps({"one_liner": line, **({"paragraph": out["paragraph"]} if weekend else {})}), ctx.run_id, d, session))


def _info(d, tables) -> dict:
    rows = [t[d] for t in tables.values() if t and d in t]
    return {"name": next((r["name"] for r in rows if r.get("name")), d), "team": next((r["constructor_id"] for r in rows if r.get("constructor_id")), None)}


def _plan(n, b, data, log, inc, bench, d, s, table, info, rev=None) -> dict:
    """What a session needs: an unrated status decided by data, or the judge's input slice plus the scoring facts."""
    if table is None:
        return {"status": scoring.NR, "reason": f"{s} results unknown"}
    row = table.get(d)
    if row is None:
        return {"status": scoring.NR, "reason": f"did not drive the {s}"}
    if s != "qualifying" and row["status"] in DID_NOT_START:
        return {"status": scoring.NR, "reason": f"did not start the {s} ({row['status']})"}
    team = info[d]["team"]
    expected_by_team = {info.get(x, {}).get("team"): e for x, e in (data.get("expected") or {}).items()}
    exp = (data.get("expected") or {}).get(d) or expected_by_team.get(team)  # Expected is per car, so a substitute takes the car's
    kind = "qualifying" if s == "qualifying" else "race"  # the sprint uses the race rows and race-pace Expected
    if not exp or exp[kind] is None:
        return {"status": scoring.NR, "reason": f"{kind} Expected unknown"}
    evs = events.for_session(log, d, s)
    no_time = s == "qualifying" and not any(row.get(q) for q in ("q1", "q2", "q3"))
    ctx_card = data.get("context") or {}
    pace = data.get("pace") or {}
    standing = next((x for x in (ctx_card.get("stakes") or {}).get("drivers") or [] if x["id"] == d), None)
    inputs = {
        "rated": f"{d}:{s}", "session": s, "driver": d, "name": info[d]["name"], "team": team,
        "teammate": next((x for x, i in info.items() if x != d and i["team"] == team), None),
        "result": row, "no_time_set": no_time, "expected": exp[kind], "expected_basis": exp[f"{kind}_basis"],
        "context": {"era": ctx_card.get("era"), "weather": ctx_card.get("weather"), "neutralisations": ctx_card.get("neutralisations"),
                    "driver": {**((ctx_card.get("drivers") or {}).get(d) or {}), **log["context"]["drivers"].get(d, {})},
                    "team": log["context"]["teams"].get(team), "points_system": (ctx_card.get("stakes") or {}).get("points_system"),
                    "standing_before": standing},
        "pace": (pace.get("drivers") or {}).get(d), "car": (pace.get("cars") or {}).get(team),
        "unknown": data.get("unknown"), "events": evs, **incidents.for_driver(inc, d, s),
    }
    if s == "race":
        inputs["pit_stops"] = [p for p in (data.get("pit_stops") or {}).get("stops") or [] if p["driver"] == d]
        inputs["benchmark"] = benchmark.for_driver(bench, d)
    if s != "qualifying":
        inputs["track_difficulty"] = data.get("track_difficulty")
    ceiling = (inputs.get("benchmark") or {}).get("ceiling")  # §9: Ceiling caps are race-only; qualifying and sprint have none
    deds = incidents.deductions(inc, d, s)
    on_course = next((x["on_course"] for x in deds if x.get("caused_loss")), None)
    return {"ceiling": ceiling and ceiling["range"], "inputs": inputs, "statuses": [scoring.NR, scoring.NA] if no_time else [scoring.RATED, scoring.NR, scoring.NA],
            "finish": row["position"], "expected": exp[kind], "deductions": deds, **({"on_course": on_course} if on_course else {}),
            **_neutralised(evs, row, b, stewards.neutralisations(rev, d, s))}


def _neutralised(evs, row, b, steward) -> dict:
    """What the event log and the stewarding verdicts (§8) feed scoring: neutralisations (§2.2), the mechanical-DNF distance and lap-1 NR (§11)."""
    out = {"neutralisations": [{"event": f"{e['id']} {e['type']}", "adjust": e["adjust"], "ref": "; ".join(e["cites"])}
                               for e in evs if e["adjust"]] + steward["neutralisations"],
           "flags": [e["flag"] for e in evs if e["flag"]] + steward["flags"], "events": [{k: e[k] for k in ("id", "type", "positions", "adjust", "treatment")} for e in evs]}
    past = int(row["position"]) + sum(x["adjust"] for x in out["neutralisations"])
    if past < 1:  # the agents over-claimed: a result can't be better than P1
        out["neutralisations"].append({"event": "clamped at P1", "adjust": 1 - past, "ref": "a controlled result can't be above P1"})
    gone = [e for e in evs if e.get("retired") and e["supported_by_data"]]
    laps = events._laps(b)
    if any(e["type"] == "mechanical_failure" for e in gone) and laps:
        out["mechanical_dnf"] = {"distance_run": int(row.get("laps") or 0) / laps}
    if any(e["type"] == "hit_by_car" and e.get("lap") == 1 and e.get("other_fault_share") in (None, 1) for e in gone):
        out["lap1_retirement"] = True  # partly at fault stays rated: the incident judge (11) adds the deduction
    return out


def _wins(plan, info, data) -> None:
    """Section 1 win rows, race-wide: an inherited win (a faster car's trouble handed it over) and an expected win."""
    pace = {d: ((p or {}).get("race") or {}).get("delta_to_field_s") for d, p in ((data.get("pace") or {}).get("drivers") or {}).items()}
    for s in ("race", "sprint"):
        rated = {d: p for (d, x), p in plan.items() if x == s and "inputs" in p}
        # §1: the controlled result, on-course rule included (a driver on course for the win counts as the winner)
        ctl = {d: p.get("on_course") or int(p["finish"]) + sum(x["adjust"] for x in p["neutralisations"]) for d, p in rated.items()}
        for d, p in rated.items():
            if ctl[d] != 1:
                continue
            robbed = [x for x in rated if x != d and ctl[x] == 1 and int(rated[x]["finish"]) > 1]
            if robbed:
                p["inherited_win"] = True
                # §1: matched the leaders' pace = race pace no slower than theirs; unknown pace counts as not matched
                p["matched_leaders_pace"] = pace.get(d) is not None and all(pace.get(x) is not None and pace[d] <= pace[x] for x in robbed)
            mate = next((x for x in rated if x != d and info[x]["team"] == info[d]["team"]), None)
            # §1: teammate close behind = teammate finished P2
            p["expected_win"] = p["expected"][0] == 1 and mate is not None and int(rated[mate]["finish"]) == 2


def _score(n, b, d, sessions, plan, judged) -> dict:
    out = {}
    for s in sessions:
        p, j = plan[(d, s)], judged.get((d, s))
        if j is None:
            result = scoring.score_session(n, {"status": p["status"], "reason": p["reason"]})
        elif j["status"] != scoring.RATED:
            result = scoring.score_session(n, {"status": j["status"], "reason": j["status_reason"]})
        else:
            # shortcut: a category marked relevant with a null value counts as 0
            adds = [{"name": k, "value": c["value"] or 0, "ref": "; ".join(c["cites"])} for k, c in j["categories"].items() if c["relevant"]]
            if p.get("inherited_win") and not p.get("matched_leaders_pace"):
                adds = []  # an inherited win earns additions only if it matched the leaders' pace
            keys = ("neutralisations", "on_course", "mechanical_dnf", "lap1_retirement", "deductions", "expected_win", "inherited_win", "matched_leaders_pace")
            result = scoring.score_session(n, {"session": s, "driver": d, "finish": p["finish"], "expected": p["expected"],
                                               "season": b["season"], "round": b["round"], "additions": adds, **{k: p[k] for k in keys if k in p},
                                               "ceiling": p["ceiling"] and {"range": p["ceiling"], "exceptional": bool(j.get("exceptional_conditions"))}})
        notes = {} if j is None else {k: j[k] for k in ("categories", "read", "cites")}
        out[s] = {**result, "notes": {**notes, **{k: p[k] for k in ("flags", "events") if p.get(k)}}}
    weekend = scoring.weekend_score(n, {s: out[s] for s in sessions})
    tm = next((judged[(d, s)]["teammate_strength"] for s in ("race", "sprint", "qualifying") if judged.get((d, s))), None)
    out["weekend"] = {**weekend, "notes": {"teammate_strength": None if tm is None else {**tm, "provisional": True}}}
    return out


def _store(ctx, info, rows, data_confidence, low) -> None:
    """low: (driver, session) judgments still short of evidence after the research cap; their weekend is low too."""
    with storage.connect(ctx.config.db_path) as conn:
        conn.execute("DELETE FROM ratings WHERE run_id = ? AND kind = 'driver'", (ctx.run_id,))  # a resumed run rewrites its rows
        for d, sessions in rows.items():
            for s, r in sessions.items():
                confidence = "low" if (d, s) in low or (s == "weekend" and any(x == d for x, _ in low)) else data_confidence
                conn.execute("INSERT INTO ratings (run_id, kind, subject, session, name, team, status, score, confidence, breakdown, notes)"
                             " VALUES (?, 'driver', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                             (ctx.run_id, d, s, info[d]["name"], info[d]["team"], r["status"], r["score"], confidence,
                              json.dumps(r["breakdown"]), json.dumps(r["notes"])))


def _writer_input(d, info, sessions) -> dict:
    def brief(s, r):
        bd = r["breakdown"]
        return {"session": s, "status": r["status"], "score": r["score"], "reason": bd.get("reason"),
                "start": bd.get("start"), "additions": bd.get("additions"), "weekend_parts": bd.get("sessions"),
                "read": r["notes"].get("read"), "notes": {k: c["note"] for k, c in (r["notes"].get("categories") or {}).items() if c["relevant"]}}
    return {"rated": d, "name": info["name"], "team": info["team"], "sessions": [brief(s, r) for s, r in sessions.items()]}


def tab(conn, run_id: int) -> list[dict]:
    """The Drivers tab: per driver the session and weekend ratings, data confidence and the weekend one-liner."""
    out: dict[str, dict] = {}
    for r in conn.execute("SELECT * FROM ratings WHERE run_id = ? AND kind = 'driver' ORDER BY rowid", (run_id,)):
        row = out.setdefault(r["subject"], {"driver": r["subject"], "name": r["name"], "team": r["team"], "confidence": r["confidence"], "sessions": {}})
        notes = json.loads(r["notes"])
        row["sessions"][r["session"]] = {"status": r["status"], "score": r["score"], "confidence": r["confidence"],
                                         "breakdown": json.loads(r["breakdown"]), "notes": notes, "one_liner": r["one_liner"]}
        if r["session"] == "weekend":
            row["one_liner"], row["paragraph"], row["teammate_strength"] = r["one_liner"], r["paragraph"], notes.get("teammate_strength")
    return list(out.values())
