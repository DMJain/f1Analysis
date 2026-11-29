"""Race rating: the Race judge, the race score by code, and the race Writer (spec: Agents, Scoring, Voice; framework §7).

Workflow step 9 (race judge, after the driver and team judges), 10 (scoring) and 11 (writer) for the race:
- `race_judge`: one call per round. Scores the §7 categories 1–10 with notes and citations. Its input is the race's
  facts: results, leaders, passes (classified, merit first), neutralised laps, pit stops, the pre-race expectation
  (Unpredictability), the computed title picture (Stakes, Significance) and reduced points. Never the stewarding review
  or any rating score.
- `scoring`: the equal-weight mean, rounded to half points (scoring.race_score).
- `writer`: a one-liner per category and for the race, and the story of the race, in the owner's voice.
The row lands in `ratings` (kind 'race', subject 'race'; the story in `paragraph`); `tab` is the Race tab.
"""

import json

from f1pipeline import compute, llm, research, scoring, stewards, storage, writing

JUDGE_RUBRIC = ("§4.2", "§7", "§10.1", "§11")
WRITER_RUBRIC = ("§10.1",)

JUDGE_INSTRUCTIONS = """You are the Race judge for a retrospective rating of one Formula 1 race, rated on the quality of its
racing and what was at stake. Score each category 1–10 from the evidence with a short note, citing input fields (dotted
paths such as "leaders.lead_changes") or finding ids ("F12"):
- fight_for_win: was the lead contested (`leaders`: who led each lap, lead changes, final gap);
- battles: merit passes through the field (`passes`: class "merit" is full credit), normalised by era: compare with
  `track_difficulty` (this circuit's usual position changes in this era); DRS from 2011 (`era.drs`) inflates counts.
  Laps behind the safety car (`neutralised`) produce no racing: a race run mostly behind it scores low here, say why;
- unpredictability: the actual podium (`podium`) against `pre_race_expectation` (grid, practice and form; never race pace);
- strategic_intrigue: different strategies (`pit_stops`), undercut and overcut battles;
- stakes: championship impact, from the computed standings (`stakes`: contenders before and after this race, whether
  the title was decided here);
- significance: historic moments (first win, title decider, comeback drive).
Chaos (safety cars, red flags, crashes) counts only when it produced genuine racing. A shortened or red-flagged race:
rate what was run and note the reduced points (`reduced_points`). The stewarding review is shown beside the race score
and never changes it, so it is not in your input.

Framework rules:
"""

WRITER_INSTRUCTIONS = """You are the Race writer. In the owner's voice (the voice reference below) write a one-line reason
(one sentence) for each race category score and for the race score, and the story of the race: how it went, told as a
spoken video script{length}. Every sentence lists its citations: dotted paths into the input (such as
"categories.battles.note" or "podium.0") or the ids it carries ("F12", "E3"). Use only what is in the input; never add a
claim that is not there. If the race ran mostly behind the safety car, say that is why the battles score is low; if it
was shortened, mention the reduced points.

"""

CITES = {"type": "array", "items": {"type": "string"}, "minItems": 1}


def judge_schema(n: dict) -> dict:
    lo, hi = n["scale"]["min"], n["scale"]["max"]
    category = {"type": "object", "required": ["score", "note", "cites"], "properties": {
        "score": {"type": "number", "minimum": lo, "maximum": hi}, "note": {"type": "string"}, "cites": CITES}}
    return {"type": "object", "required": ["categories", "read", "cites"], "properties": {
        "categories": {"type": "object", "required": list(n["race_weights"]), "properties": {c: category for c in n["race_weights"]}},
        "read": {"type": "string"}, "cites": CITES}}


def writer_schema(n: dict, story: tuple[int, int]) -> dict:
    lines = [*n["race_weights"], "race"]
    return {"type": "object", "required": ["one_liners", "story"], "properties": {
        "one_liners": {"type": "object", "required": lines, "properties": {k: writing.SENTENCE for k in lines}},
        "story": writing.sentences(story)}}


def rate(ctx, b: dict, data: dict, log: dict, inc: dict | None = None) -> None:
    """Judge, score and write the race, then store its rating."""
    n, fw = ctx.framework.numbers, ctx.framework
    if b["results"] is None:
        return _store(ctx, {**scoring._unrated(scoring.NR, "results unknown: the race can't be rated"), "notes": {}}, b.get("data_confidence"))
    with storage.connect(ctx.config.db_path) as conn:
        findings = [{k: f[k] for k in ("id", "kind", "statement", "subject")} for f in research.verified(conn, ctx.run_id)]
        remaining = conn.execute("SELECT COUNT(*) FROM rounds WHERE season = ? AND round > ?", (b["season"], b["round"])).fetchone()[0]
    inputs = _plan(n, b, data, log, inc, remaining)
    agent = llm.Agent("race_judge", JUDGE_INSTRUCTIONS + llm.rubric(fw, JUDGE_RUBRIC), judge_schema(n))
    judged = research.judge(ctx, agent, "race", {**inputs, "findings": findings})
    row = ctx.step("scoring", "race", {"inputs": inputs, "judged": judged, "numbers": n}, lambda: _score(n, inputs, judged))
    _store(ctx, row, "low" if judged["low_confidence"] else b.get("data_confidence"))

    with storage.connect(ctx.config.db_path) as conn:
        rated = conn.execute("SELECT kind, subject, session, score, notes FROM ratings WHERE run_id = ? AND kind IN ('driver', 'team')"
                             " AND session IN ('race', 'weekend')", (ctx.run_id,)).fetchall()
    win = {"rated": "writer:race", "season": b["season"], "round": b["round"], "score": row["score"],
           "categories": {c: {k: v[k] for k in ("score", "note")} for c, v in row["notes"]["categories"].items()}, "read": row["notes"]["read"],
           **{k: inputs[k] for k in ("podium", "results", "leaders", "neutralised", "reduced_points", "stakes", "events")},
           "drivers": {r["subject"]: {"race_read": json.loads(r["notes"]).get("read")} for r in rated if r["kind"] == "driver" and r["session"] == "race"},
           "teams": {r["subject"]: {"team_score": r["score"], "read": json.loads(r["notes"]).get("read")} for r in rated if r["kind"] == "team"},
           "findings": findings}
    for r in rated:
        if r["kind"] == "driver" and r["session"] == "weekend" and r["subject"] in win["drivers"]:
            win["drivers"][r["subject"]]["weekend_score"] = r["score"]
    bounds = writing.story_bounds(ctx.config.voice_path)
    length = (f" about as long as the owner's sample ({bounds[0]}–{bounds[1]} sentences)" if writing.sample(ctx.config.voice_path)
              else f" of {bounds[0]}–{bounds[1]} sentences (no sample in the voice reference yet: work from the voice rules alone)")
    writer = llm.Agent("writer", WRITER_INSTRUCTIONS.format(length=length) + ctx.config.voice_path.read_text(encoding="utf-8")
                       + "\n\nFramework rules:\n" + llm.rubric(fw, WRITER_RUBRIC), writer_schema(n, bounds), check=writing.check(win))
    out = ctx.agent(writer, "race", win)
    with storage.connect(ctx.config.db_path) as conn:
        conn.execute("UPDATE ratings SET one_liner = ?, paragraph = ?, notes = ? WHERE run_id = ? AND kind = 'race'",
                     (writing.text(out["one_liners"]["race"]), writing.text(out["story"]), json.dumps({**row["notes"], "writing": out}), ctx.run_id))


def _plan(n, b, data, log, inc, remaining) -> dict:
    """The judge's input slice: the race's facts, no rating scores and no stewarding review."""
    card = data.get("context") or {}
    results = sorted(b["results"], key=lambda r: r["position"])
    total = max((l["lap"] for l in b["laps"] or []), default=None)
    neutral = card.get("neutralisations") or {}
    laps = sorted({l for v in neutral.values() for l in v})
    pre = data.get("pre_race_expectation")
    passes = [{k: p.get(k) for k in ("lap", "driver", "passed", "class", "credit")} for p in (inc or {}).get("passes", [])]
    return {
        "rated": "race", "season": b["season"], "round": b["round"],
        "results": [{k: r.get(k) for k in ("driver_id", "constructor_id", "grid", "position", "status", "laps", "points")} for r in results],
        "podium": [r["driver_id"] for r in results[:3]],
        "pre_race_expectation": None if pre is None else {k: pre[k] for k in ("order", "top3")},
        "leaders": _leaders(b),
        "neutralised": {"laps": laps, "of": total, "share": round(len(laps) / total, 2) if total else None, "by_kind": neutral},
        "passes": passes, "pass_counts": {c or "unclassified": sum(1 for p in passes if p["class"] == c) for c in dict.fromkeys(p["class"] for p in passes)},
        "battles": (inc or {}).get("battles", []),
        "track_difficulty": data.get("track_difficulty"), "era": {**(card.get("era") or {}), "drs": b["season"] >= 2011},
        "weather": card.get("weather"),
        "pit_stops": [{"driver": s["driver_id"], "lap": s["lap"]} for s in b["pit_stops"] or []],
        "events": [{k: e.get(k) for k in ("id", "type", "driver", "team", "lap", "positions", "note")} for e in log["events"]
                   if e["session"] == "race" and e["supported_by_data"]],
        "stakes": _stakes(n, b, card, remaining),
        "reduced_points": _reduced(n, b, card, total),
    }


def _leaders(b) -> dict:
    by_lap = [{"lap": l["lap"], "leader": next((t["driver_id"] for t in l["timings"] if t["position"] == 1), None)} for l in b["laps"] or []]
    changes = sum(1 for a, c in zip(by_lap, by_lap[1:]) if a["leader"] != c["leader"])
    totals: dict[str, float] = {}
    for l in b["laps"] or []:
        for t in l["timings"]:
            totals[t["driver_id"]] = totals.get(t["driver_id"], 0) + (compute.secs(t["time"]) or 0)
    top = [r["driver_id"] for r in sorted(b["results"], key=lambda r: r["position"])[:2]]
    laps = {r["driver_id"]: r["laps"] for r in b["results"]}
    gap = round(totals[top[1]] - totals[top[0]], 3) if len(top) == 2 and all(d in totals for d in top) and laps[top[0]] == laps[top[1]] else None
    return {"by_lap": by_lap, "lead_changes": changes, "final_gap_s": gap}


def _stakes(n, b, card, remaining) -> dict:
    """The title picture from computed standings: before and after this race's points, contenders, decided here or not."""
    st = card.get("stakes") or {}
    # shortcut: a round's maximum is this race's (sprint points ignored; a team's is twice a driver's); add sprints when stakes need them
    per = (st.get("points_system") or {}).get("max_points_this_race") or n["points_system"]["race_points"][0]
    drivers = {r["driver_id"]: r["points"] for r in b["results"]}
    teams: dict[str, float] = {}
    for r in b["results"]:
        teams[r["constructor_id"]] = teams.get(r["constructor_id"], 0) + r["points"]
    return {"rounds_remaining": remaining, "final_round": remaining == 0,
            "drivers": _title(st.get("drivers"), drivers, per, remaining), "constructors": _title(st.get("constructors"), teams, 2 * per, remaining)}


def _title(rows, points, per, remaining) -> dict:
    before = {r["id"]: r["points"] for r in rows or []}
    after = {k: before.get(k, 0) + points.get(k, 0) for k in {*before, *points}}
    live = lambda t, rounds: sorted(k for k, p in t.items() if max(t.values()) - p <= per * rounds) if t else []
    was, now = live(before, remaining + 1), live(after, remaining)
    return {"before": sorted(before.items(), key=lambda kv: -kv[1])[:5], "after": sorted(after.items(), key=lambda kv: -kv[1])[:5],
            "contenders_before": was, "contenders_after": now, "decided_here": len(was) >= 2 and len(now) == 1,
            "champion": now[0] if len(now) == 1 and len(was) >= 2 else None}


def _reduced(n, b, card, total) -> dict | None:
    """A shortened race paid reduced points: the winner got less than a full win's points."""
    ps = (card.get("stakes") or {}).get("points_system") or {}
    full = n["points_system"]["race_points"][0] * (2 if ps.get("double_points") else 1)
    win = next((r["points"] for r in b["results"] if r["position"] == 1), 0)
    return {"winner_points": win, "full_points": full, "laps_run": total} if 0 < win < full else None


def _score(n, inputs, j) -> dict:
    result = scoring.race_score(n, {c: j["categories"][c]["score"] for c in n["race_weights"]})
    notes = {"categories": j["categories"], "read": j["read"], "cites": j["cites"],
             **{k: inputs[k] for k in ("reduced_points", "neutralised", "stakes")}}
    return {**result, "notes": notes}


def _store(ctx, row, confidence) -> None:
    with storage.connect(ctx.config.db_path) as conn:
        conn.execute("DELETE FROM ratings WHERE run_id = ? AND kind = 'race'", (ctx.run_id,))  # a resumed run rewrites its row
        conn.execute("INSERT INTO ratings (run_id, kind, subject, session, name, status, score, confidence, breakdown, notes)"
                     " VALUES (?, 'race', 'race', 'race', 'race', ?, ?, ?, ?, ?)",
                     (ctx.run_id, row["status"], row["score"], confidence, json.dumps(row["breakdown"]), json.dumps(row["notes"])))


def tab(conn, run_id: int) -> dict | None:
    """The Race tab: category scores with their one-liners, the race score, the story, and the stewarding review beside it."""
    r = conn.execute("SELECT * FROM ratings WHERE run_id = ? AND kind = 'race'", (run_id,)).fetchone()
    if r is None:
        return None
    notes = json.loads(r["notes"])
    lines = (notes.get("writing") or {}).get("one_liners") or {}
    review = stewards.tab(conn, run_id)
    return {"status": r["status"], "score": r["score"], "confidence": r["confidence"], "one_liner": r["one_liner"], "story": r["paragraph"],
            "categories": {c: {**v, "one_liner": writing.text(lines[c]) if c in lines else None} for c, v in (notes.get("categories") or {}).items()},
            "breakdown": json.loads(r["breakdown"]), "notes": notes,
            "stewarding": None if review is None else review["decisions"]}  # shown beside the race score, never part of it
