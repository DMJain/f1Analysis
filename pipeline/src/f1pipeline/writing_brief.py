"""The lean writing brief, built by code from what is already structured (ADR 0006): no AI call.

build() -> {candidates: [{kind, drivers, teams, why_ranked, ids, verdicts: {driver: {score, why}}}], results: [one row per driver,
finishing order]}. Candidates are ranked by fixed rules: championship stakes, milestones, incidents with fault, large
grid-to-finish or score-to-result gaps, large luck swings.
"""

# starting values, to tune once the owner has read some rounds
TITLE_FIGHT = 3   # drivers (teams: one fewer) this high in the standings after the round are the stakes
PLACES = 5        # places between grid and finish, or between score rank and finish, that make a gap
LUCK = 3          # net positions won or lost to luck that make a swing
PER_KIND = 4      # shortcut: at most this many incidents, gaps and luck swings each; raise it if the Writer misses a story


def build(sheet: dict, chair: dict, research: dict, stakes: list[dict], order: list[str]) -> dict:
    names = sheet["drivers"]
    facts = lambda kind, session="race": {f["subject"]: f for f in sheet["facts"] if f["kind"] == kind and f["session"] == session and f["value"]}
    finish, grid, mates = facts("classification"), facts("grid"), facts("teammate_gap", None)
    rows = {r["subject"]: r for r in chair["scores"] if r["kind"] == "driver" and r["session"] == "weekend"}
    score = lambda d: (rows[d]["score"] if rows[d]["status"] == "rated" else "NR") if d in rows else None
    place = {d: f["value"]["position"] for d, f in finish.items() if f["value"].get("position")}
    start = {d: f["value"]["grid"] or len(names) for d, f in grid.items() if f["value"]["grid"] is not None}  # 0: the pit lane
    candidates = []

    def add(kind, why, drivers=(), teams=(), ids=()):
        drivers = [d for d in drivers if d in names]
        told = {d: {"score": score(d), "why": rows[d]["why"]} for d in drivers if d in rows}
        cited = [i for d in drivers if d in rows for i in rows[d]["fact_ids"]]
        candidates.append({"kind": kind, "drivers": drivers, "teams": list(teams) or list(dict.fromkeys(names[d]["team"] for d in drivers)),
                           "why_ranked": why, "ids": list(dict.fromkeys([*ids, *cited])), "verdicts": told})

    teams = {x["team"] for x in names.values()}
    top = sorted((k for k in stakes if k["value"].get("position") and (k["subject"] in names and k["value"]["position"] <= TITLE_FIGHT
                  or k["subject"] in teams and k["value"]["position"] < TITLE_FIGHT)), key=lambda k: k["value"]["position"])
    if top:
        add("stakes", " ".join(k["value"]["statement"] for k in top), [k["subject"] for k in top if k["subject"] in names],
            [k["subject"] for k in top if k["subject"] in teams], [k["id"] for k in top])
    for f in sheet["facts"]:
        if f["kind"] == "milestone" and f["value"]:
            add("milestone", f["value"]["statement"], [f["subject"]], [f["subject"]] if f["subject"] in teams else [], [f["id"]])

    best = lambda i: min((place.get(d, len(names) + 1) for d in i["drivers"]), default=len(names) + 1)
    faulted = [i for i in research.get("incidents") or [] if any(x["percent"] for x in i["fault"])]
    for i in sorted(faulted, key=best)[:PER_KIND]:
        fault = ", ".join(f"{x['driver']} {x['percent']}%" for x in i["fault"] if x["percent"])
        add("incident", f"Lap {i['lap']}: {i['what']} Fault: {fault}.", i["drivers"], ids=[i["id"]])

    ranked = sorted((d for d in rows if rows[d]["status"] == "rated" and d in place), key=lambda d: (-rows[d]["score"], place[d]))
    gaps = []
    for d, p in place.items():
        moved = abs(start[d] - p) if d in start else 0
        off = abs(ranked.index(d) + 1 - p) if d in ranked else 0
        if max(moved, off) >= PLACES:
            said = [f"started {start[d]}, finished {p}"] if moved >= PLACES else []
            said += [f"scored {score(d):g} for P{p}"] if off >= PLACES else []
            gaps.append((max(moved, off), d, "; ".join(said), [x[d]["id"] for x in (grid, finish) if d in x]))
    for _, d, why, ids in sorted(gaps, key=lambda g: -g[0])[:PER_KIND]:
        add("gap", why, [d], ids=ids)

    luck: dict = {}
    for x in research.get("luck") or []:
        luck.setdefault(x["driver"], []).append(x)
    swings = [(sum(x["positions"] for x in got), d, got) for d, got in luck.items()]
    for net, d, got in sorted((s for s in swings if abs(s[0]) >= LUCK), key=lambda s: -abs(s[0]))[:PER_KIND]:
        add("luck", f"{net:+d} places through luck: " + " ".join(x["note"] for x in got), [d], ids=[x["id"] for x in got])

    paragraphs = chair.get("drivers") or {}
    results = []
    for d in order:
        mate, row = (mates[d]["value"] if d in mates else {}), rows.get(d)
        results.append({"driver": d, "name": names[d].get("name", d), "team": names[d]["team"], "grid": grid[d]["value"]["grid"] if d in grid else None,
                        "finish": place.get(d), "status": finish[d]["value"].get("status") if d in finish else None, "score": score(d),
                        "why": row and row["why"], "paragraph": (paragraphs.get(d) or {}).get("paragraph"), "teammate": mate.get("teammate"),
                        "qualifying_gap_s": mate.get("qualifying_s"), "race_pace_gap_s": mate.get("race_pace_s")})
    return {"candidates": candidates, "results": results}
