"""Workflow step 2, compute: every number the framework lets data decide (spec: Computed by code; framework §2.1, §2.3, §4.2, §6, §7).

Reads only the round bundle. Unknown input gives None (or a reason under "unknown"), never a guess.
Every constant comes from the numbers file `n`.
"""

from statistics import StatisticsError, linear_regression, mean, median

from f1pipeline import scoring
from f1pipeline.bundle import ERA_STARTS

SC, RED, VSC = "4", "5", ("6", "7")  # FastF1 lap track_status codes
QUALI = ("q1", "q2", "q3")
WET = ("INTERMEDIATE", "WET")


def compute(ctx, b: dict, n: dict) -> dict:
    """One step output (subject "data"), so resume skips it."""
    return ctx.step("compute", "data", {"bundle": b, "numbers": n}, lambda: data(n, b))


def secs(t) -> float | None:
    """"1:31.250", "22.5" or "1:02:03.1" -> seconds."""
    if t in (None, ""):
        return None
    total = 0.0
    for part in str(t).split(":"):
        total = total * 60 + float(part)
    return total


def _r(x, places=3):
    return None if x is None else round(x, places) + 0.0  # + 0.0 turns -0.0 into 0.0


def _ranks(values: dict) -> dict:
    """{key: value} -> {key: 1-based rank}, lower value first; None values are left out."""
    known = sorted((v, k) for k, v in values.items() if v is not None)
    return {k: i + 1 for i, (_, k) in enumerate(known)}


def data(n: dict, b: dict) -> dict:
    unknown: dict[str, str] = {}
    results = b["results"]
    if results is None:
        unknown["results"] = "results unknown: nothing can be computed until research fills them in"
        return {"context": None, "pace": None, "expected": None, "position_changes": None, "pit_stops": None,
                "track_difficulty": None, "pre_race_expectation": None, "unknown": unknown}
    drivers = {r["driver_id"]: r for r in results}
    team = {d: r["constructor_id"] for d, r in drivers.items()}
    race = _race(n, b, drivers, unknown)
    quali = _qualifying(b, team, unknown)
    practice = _practice(n, b, drivers, unknown)
    pace = _pace(n, b, drivers, team, race, quali, practice, unknown)
    grid = {g["driver_id"]: i + 1 for i, g in enumerate(b["grid"])}  # pit-lane starters are last
    changes = None if race is None else _changes(n, b["season"], race, grid)
    if changes is None:
        unknown["position_changes"] = "no lap-by-lap positions"
    return {
        "context": _context(n, b, drivers, race, unknown),
        "pace": pace,
        "expected": _expected(drivers, team, pace),
        "position_changes": changes,
        "pit_stops": _pit_stops(n, b, team, unknown),
        "track_difficulty": _track_difficulty(n, b),
        "pre_race_expectation": _pre_race(n, b, drivers, practice),
        "unknown": unknown,
    }


# ---- race laps -------------------------------------------------------------------------------

def _race(n, b, drivers, unknown):
    """Lap-by-lap race model: positions and times (Jolpica laps), tyres and track status (race timing), pit laps, segments, gaps."""
    if not b["laps"]:
        unknown["race_pace"] = "no lap times"
        return None
    number = {r["number"]: d for d, r in drivers.items()}
    timing = (b.get("timing") or {}).get("R")
    tyre = {}
    for l in (timing or {}).get("laps", []):
        if l["driver_number"] in number:
            tyre[(number[l["driver_number"]], l["lap"])] = l
    laps = {}  # driver -> lap -> {time, pos}
    for lap in b["laps"]:
        for t in lap["timings"]:
            laps.setdefault(t["driver_id"], {})[lap["lap"]] = {"time": secs(t["time"]), "pos": t["position"]}
    total = max(l["lap"] for l in b["laps"])
    status = None
    if timing:
        status = {lap: "" for lap in range(1, total + 1)}
        for (_, lap), l in tyre.items():
            status[lap] = status.get(lap, "") + (l.get("track_status") or "")
    neutral = None if status is None else {
        "safety_car": [l for l, s in status.items() if SC in s],
        "vsc": [l for l, s in status.items() if any(c in s for c in VSC)],
        "red_flag": [l for l, s in status.items() if RED in s]}
    # A red-flag restart starts a new segment: gaps restart there and the restart lap is left out like lap 1.
    starts = [1]
    for l in (neutral or {}).get("red_flag", []):
        if l + 1 <= total and l + 1 not in neutral["red_flag"]:
            starts.append(l + 1)
    pit_laps = {}
    for s in b["pit_stops"] or []:
        pit_laps.setdefault(s["driver_id"], set()).update({s["lap"], s["lap"] + 1})
    for (d, lap), l in tyre.items():
        if l.get("pit_out_lap"):
            pit_laps.setdefault(d, set()).add(lap)
        if l.get("pit_in_time") is not None:
            pit_laps.setdefault(d, set()).add(lap)
    cum, seg_cum = {}, {}  # (driver, lap) -> race time so far; and since the segment start
    for d, by_lap in laps.items():
        c = sc = 0.0
        for lap in sorted(by_lap):
            t = by_lap[lap]["time"]
            if lap in starts:
                sc = 0.0
            c = None if c is None or t is None else c + t
            sc = None if sc is None or t is None else sc + t
            cum[(d, lap)], seg_cum[(d, lap)] = c, sc
    gap = {}  # (driver, lap) -> seconds behind the car ahead (None for the leader or unknown)
    for lap in range(1, total + 1):
        order = sorted((v["pos"], d) for d, by in laps.items() if (v := by.get(lap)))
        for (_, ahead), (_, d) in zip(order, order[1:]):
            a, x = seg_cum.get((ahead, lap)), seg_cum.get((d, lap))
            gap[(d, lap)] = None if a is None or x is None else x - a
    segments = [[s, (starts[i + 1] - 1) if i + 1 < len(starts) else total] for i, s in enumerate(starts)]
    return {"laps": laps, "tyre": tyre, "status": status, "neutral": neutral, "starts": starts, "segments": segments,
            "pit_laps": pit_laps, "cum": cum, "seg_cum": seg_cum, "gap": gap, "total": total, "has_tyres": bool(tyre) and any(l.get("compound") for l in tyre.values())}


def _neutralised(race, lap):
    s = race["status"]
    return None if s is None else any(c in s.get(lap, "") for c in (SC, RED, *VSC))


def _clean_laps(n, race, d):
    """Clean-air race laps of one driver: [(lap, time, compound, tyre_life)].

    Left out: lap 1 and red-flag restart laps, in- and out-laps, safety car / VSC / red-flag laps, and laps within the clean-air gap of the car ahead.
    """
    out = []
    for lap, v in sorted(race["laps"].get(d, {}).items()):
        g = race["gap"].get((d, lap))
        if (v["time"] is None or lap in race["starts"] or lap in race["pit_laps"].get(d, ()) or _neutralised(race, lap)
                or (g is not None and g <= n["pace"]["clean_air_gap_s"]) or ((d, lap) in race["gap"] and g is None and v["pos"] != 1)):
            continue
        t = race["tyre"].get((d, lap), {})
        out.append((lap, v["time"], t.get("compound"), t.get("tyre_life")))
    return out


def _race_pace(n, race, drivers, unknown):
    """Per driver: median clean-air lap per compound, fuel-corrected, corrected for tyre age (field degradation) and track evolution.

    Pace is compared compound by compound (inters and wets kept apart) as a delta to the field's median on that compound.
    """
    p = n["pace"]
    fuel = lambda lap, t: t - p["race_fuel_kg"] * (1 - (lap - 1) / race["total"]) * p["fuel_effect_s_per_kg"]
    clean = {d: [(lap, fuel(lap, t), c, life) for lap, t, c, life in _clean_laps(n, race, d)] for d in drivers}
    rows = [(d, *x) for d, xs in clean.items() for x in xs]
    if not race["has_tyres"]:
        unknown["tyres"] = "no compounds or tyre ages (before 2018 lap times only): stint signals wait for research"
    # Track evolution and tyre age, fitted together over the field within each driver (lap, tyre age and time taken
    # relative to the driver's own means). Within a stint the two move together; pit stops (new tyres) tell them apart.
    aged = race["has_tyres"] and all(r[4] is not None for r in rows)
    means = {d: [mean(x[i] for x in xs) for i in (0, 1, 3)] if aged else [mean(x[i] for x in xs) for i in (0, 1)] for d, xs in clean.items() if xs}
    dl = [lap - means[d][0] for d, lap, *_ in rows]
    dt = [t - means[d][1] for d, _, t, *_ in rows]
    da = [r[4] - means[r[0]][2] for r in rows] if aged else None
    evo, field_deg = None, {}
    if len(rows) >= p["min_clean_laps"]:
        joint = _fit2(dl, da, dt) if aged else None
        if joint:
            evo = joint[0]
        else:  # tyre age unknown, or moving in step with the lap number: the two can't be told apart, so tyre age stays unknown
            try:
                evo = linear_regression(dl, dt, proportional=True).slope
            except StatisticsError:
                pass
        for c in {r[3] for r in rows if r[3]} if joint else ():
            xs = [(a, t - evo * l) for r, l, a, t in zip(rows, dl, da, dt) if r[3] == c]
            try:
                field_deg[c] = linear_regression([x for x, _ in xs], [y for _, y in xs]).slope if len(xs) >= p["min_clean_laps"] else None
            except StatisticsError:
                field_deg[c] = None
    evo_fix = lambda lap, t: t - (evo or 0) * (lap - 1)
    with_lap = {d: [(lap, c, evo_fix(lap, t) - (field_deg.get(c) or 0) * ((life or 1) - 1)) for lap, t, c, life in xs] for d, xs in clean.items()}
    # Each lap against the field's median on that same lap: fuel load and track evolution are the same for everyone on a
    # lap, so they cancel instead of being modelled (a modelled slope favoured whoever had clean air late, on less fuel).
    def vs_field(laps_by_driver):
        on_lap = {}
        for xs in laps_by_driver.values():
            for lap, _, t in xs:
                on_lap.setdefault(lap, []).append(t)
        ref = {lap: median(ts) for lap, ts in on_lap.items() if len(ts) >= 3}
        return {d: [(lap, c, t - ref[lap]) for lap, c, t in xs if lap in ref] for d, xs in laps_by_driver.items()}
    resid = vs_field(with_lap)
    off_c = {c: median(r for xs in resid.values() for _, cc, r in xs if cc == c) for c in {c for xs in resid.values() for _, c, _ in xs}}
    # Not in a race run partly on wet tyres: a drying track moves gaps by seconds a lap with nothing broken.
    slow_from = {} if any(c in WET for c in off_c) else {
        d: k for d, xs in resid.items() if (k := _slowed_from([(lap, r - off_c[c]) for lap, c, r in xs], p))}
    with_lap = {d: [x for x in xs if d not in slow_from or x[0] < slow_from[d]] for d, xs in with_lap.items()}
    resid = vs_field(with_lap)  # again without the slowed laps, so a broken car doesn't move the field's reference
    corrected = {d: [(c, t) for _, c, t in xs] for d, xs in with_lap.items()}
    by_compound = {d: {} for d in drivers}
    for d, xs in corrected.items():
        for c in {c for c, _ in xs}:
            ts = [t for cc, t in xs if cc == c]
            if len(ts) >= p["min_clean_laps"]:
                by_compound[d][c or "unknown"] = {"median_s": _r(median(ts)), "laps": len(ts)}
    field = {}
    for c in {c for v in by_compound.values() for c in v}:
        ts = [t for xs in corrected.values() for cc, t in xs if (cc or "unknown") == c]
        field[c] = median(ts)
    field_r = {c: median(r for xs in resid.values() for _, cc, r in xs if (cc or "unknown") == c) for c in field}
    out = {}
    for d in drivers:
        comp = by_compound[d]
        deltas = [(median(r for _, cc, r in resid[d] if (cc or "unknown") == c) - field_r[c], v["laps"]) for c, v in comp.items()
                  if any((cc or "unknown") == c for _, cc, _ in resid[d])]
        degr = {}
        for c in comp:
            xs = [(life, evo_fix(lap, t)) for lap, t, cc, life in clean[d] if cc == c and life is not None]
            try:
                degr[c] = _r(linear_regression([x for x, _ in xs], [y for _, y in xs]).slope, 4) if len(xs) >= p["min_clean_laps"] else None
            except StatisticsError:
                degr[c] = None
        out[d] = {
            "clean_laps": len(clean[d]),
            "slow_from_lap": slow_from.get(d),  # laps from here left out: a sustained slowdown (a failure or damage) is not the car's pace
            "by_compound": comp if race["has_tyres"] else None,
            "delta_to_field_s": _r(sum(x * w for x, w in deltas) / sum(w for _, w in deltas)) if deltas else None,
            "degradation_s_per_lap": degr if race["has_tyres"] else None,
        }
    wet = [c for c in field if c in WET]
    return out, {"track_evolution_s_per_lap": _r(evo, 4), "field_degradation_s_per_lap": {c: _r(v, 4) for c, v in field_deg.items()} or None,
                 "field_median_s": {c: _r(v) for c, v in field.items()}, "wet_compounds": wet,
                 "fuel": {"start_kg": p["race_fuel_kg"], "s_per_kg": p["fuel_effect_s_per_kg"]},
                 "segments": race["segments"], "neutralised_laps_known": race["status"] is not None}


def _slowed_from(laps, p):
    """First lap of a slowdown lasting to the end of the driver's laps: [(lap, pace vs field)] whose median after the lap is
    at least pace.car_problem_step_s slower than before it, with min_clean_laps each side; the biggest such step, else None."""
    laps, m = sorted(laps), p["min_clean_laps"]
    best = None
    for i in range(m, len(laps) - m + 1):
        after, before = [r for _, r in laps[i:]], [r for _, r in laps[:i]]
        step = mean(after) - mean(before)  # the mean finds the lap itself; the median keeps one odd lap from making a step
        if min(step, median(after) - median(before)) >= p["car_problem_step_s"] and (best is None or step > best[0]):
            best = (step, laps[i][0])
    return best and best[1]


def _fit2(xs, ys, zs):
    """Least squares z = a*x + b*y + c; (a, b), or None when x and y move together."""
    mx, my, mz = mean(xs), mean(ys), mean(zs)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxz = sum((x - mx) * (z - mz) for x, z in zip(xs, zs))
    syz = sum((y - my) * (z - mz) for y, z in zip(ys, zs))
    det = sxx * syy - sxy ** 2
    if det <= 1e-9 * max(sxx * syy, 1e-12):
        return None
    return (sxz * syy - syz * sxy) / det, (syz * sxx - sxz * sxy) / det


# ---- qualifying and practice --------------------------------------------------------------------

def _qualifying(b, team, unknown):
    """Per driver, per session: time, gap to pole, gap to teammate. Plus the deepest session reached and its time."""
    if b["qualifying"] is None:
        unknown["qualifying_pace"] = "qualifying unknown"
        return None
    times = {q["driver_id"]: {s: secs(q[s]) for s in QUALI} for q in b["qualifying"]}
    out = {}
    for d, ts in times.items():
        mate = next((m for m in times if m != d and team.get(m) == team.get(d)), None)
        sessions = {}
        for s in QUALI:
            if ts[s] is None:
                continue
            pole = min(v[s] for v in times.values() if v[s] is not None)
            m = times[mate][s] if mate else None
            sessions[s] = {"time_s": ts[s], "gap_to_pole_s": _r(ts[s] - pole), "gap_to_teammate_s": None if m is None else _r(ts[s] - m)}
        deepest = max((QUALI.index(s) for s in sessions), default=None)
        out[d] = {**sessions, "deepest": None if deepest is None else QUALI[deepest],
                  "position": next(q["position"] for q in b["qualifying"] if q["driver_id"] == d)}
    return out


def _practice(n, b, drivers, unknown):
    """Practice long runs: stints with at least min_clean_laps green laps (no in/out laps). {session: {driver: {median_s, laps, compound}}}."""
    number = {r["number"]: d for d, r in drivers.items()}
    out = {}
    for s in ("FP1", "FP2", "FP3"):
        timing = (b.get("timing") or {}).get(s)
        if not timing:
            continue
        stints = {}
        for l in timing["laps"]:
            d = number.get(l["driver_number"])
            bad = l["lap_time"] is None or l.get("pit_out_lap") or l.get("pit_in_time") is not None or any(c in (l.get("track_status") or "") for c in (SC, RED, *VSC, "2"))
            if d and not bad:
                stints.setdefault((d, l.get("stint"), l.get("compound")), []).append(l["lap_time"])
        best = {}
        for (d, _, c), ts in stints.items():
            if len(ts) >= n["pace"]["min_clean_laps"] and (d not in best or median(ts) < best[d]["median_s"]):
                best[d] = {"median_s": _r(median(ts)), "laps": len(ts), "compound": c}
        if best:
            ranks = _ranks({d: v["median_s"] for d, v in best.items()})
            out[s] = {d: {**v, "rank": ranks[d]} for d, v in best.items()}
    if not out:
        unknown["practice_long_runs"] = "no practice long runs in the data"
    return out


# ---- pace model and Expected ---------------------------------------------------------------------

def _pace(n, b, drivers, team, race, quali, practice, unknown):
    race_pace, field = _race_pace(n, race, drivers, unknown) if race else ({}, None)
    if race and not any(v["delta_to_field_s"] is not None for v in race_pace.values()):
        unknown["race_pace"] = "too few clean laps for race pace"
    speed = _speed_trap(b, drivers)
    per_driver = {}
    for d in drivers:
        mate = next((m for m in drivers if m != d and team[m] == team[d]), None)
        rp = race_pace.get(d, {}).get("delta_to_field_s")
        mp = race_pace.get(mate, {}).get("delta_to_field_s") if mate else None
        q, mq = (quali or {}).get(d), (quali or {}).get(mate)
        common = [s for s in reversed(QUALI) if q and mq and s in q and s in mq]
        per_driver[d] = {
            "team": team[d], "teammate": mate,
            "qualifying": q,
            "race": race_pace.get(d),
            "practice": {s: v[d] for s, v in practice.items() if d in v} or None,
            "speed_trap": speed.get(d),
            "teammate_delta": {"qualifying_s": _r(q[common[0]]["time_s"] - mq[common[0]]["time_s"]) if common else None, "qualifying_session": common[0] if common else None,
                               "race_s": None if rp is None or mp is None else _r(rp - mp)},
        }
    return {"drivers": per_driver, "race_field": field, "cars": _cars(n, b, drivers, team, race_pace, quali, speed)}


def _speed_trap(b, drivers):
    """Top speed-trap speed and best sector sum per driver in the race, with ranks: setup direction (low drag vs high downforce)."""
    number = {r["number"]: d for d, r in drivers.items()}
    timing = (b.get("timing") or {}).get("R")
    if not timing:
        return {}
    top, sectors = {}, {}
    for l in timing["laps"]:
        d = number.get(l["driver_number"])
        if not d:
            continue
        if l.get("speed_st") is not None:
            top[d] = max(top.get(d, 0), l["speed_st"])
        for i in (1, 2, 3):
            v = l.get(f"sector{i}")
            if v is not None:
                sectors.setdefault(d, {})[i] = min(sectors.get(d, {}).get(i, v), v)
    best = {d: sum(s.values()) for d, s in sectors.items() if len(s) == 3}
    speed_rank = _ranks({d: -v for d, v in top.items()})
    sector_rank = _ranks(best)
    return {d: {"speed_st_kph": top.get(d), "best_sectors_s": _r(best.get(d)), "speed_rank": speed_rank.get(d), "sector_rank": sector_rank.get(d)}
            for d in drivers if d in top or d in best}


def _cars(n, b, drivers, team, race_pace, quali, speed):
    """Car pace from both drivers (the faster of the two per session) plus season form, never from one driver alone."""
    teams = sorted(set(team.values()))
    q_key, r_val, flags = {}, {}, {t: [] for t in teams}
    for t in teams:
        ds = [d for d in drivers if team[d] == t]
        if quali:
            keys = [(-QUALI.index(quali[d]["deepest"]), quali[d][quali[d]["deepest"]]["time_s"]) for d in ds if d in quali and quali[d]["deepest"]]
            q_key[t] = min(keys) if keys else None
        known = [race_pace[d]["delta_to_field_s"] for d in ds if race_pace.get(d, {}).get("delta_to_field_s") is not None]
        r_val[t] = min(known) if known else None
        if len(known) == 1 and len(ds) > 1:
            missing = [d for d in ds if race_pace.get(d, {}).get("delta_to_field_s") is None]
            flags[t].append(f"race pace from one driver only ({', '.join(missing)} has none): leaning on season form")
    form = _season_form(b, teams)
    q_rank = _ranks({t: q_key.get(t) for t in teams})
    r_rank = _ranks(r_val)
    f_rank = _ranks(form)
    out = {}
    for t in teams:
        bias = None
        if t in q_rank and t in r_rank:
            diff = r_rank[t] - q_rank[t]
            bias = "qualifying" if diff >= n["pace"]["setup_bias_min_ranks"] else "race" if -diff >= n["pace"]["setup_bias_min_ranks"] else "balanced"
        if t not in f_rank:
            flags[t].append("no season form yet (first round of the season)")
        ds = [d for d in drivers if team[d] == t]
        sp = [speed[d] for d in ds if d in speed]
        out[t] = {"qualifying_rank": q_rank.get(t), "race_pace_rank": r_rank.get(t), "race_delta_to_field_s": r_val.get(t),
                  "season_form_avg_best_finish": _r(form.get(t), 2), "season_form_rank": f_rank.get(t), "setup_bias": bias,
                  "speed_st_kph": max((s["speed_st_kph"] for s in sp if s["speed_st_kph"] is not None), default=None),
                  "flags": flags[t], "drivers": ds}
    return out


def _season_form(b, teams):
    """Average best finish of the team's cars in this season's earlier rounds (from the last 5 races)."""
    form = {}
    for race in b["history"]["last_5"]:
        if race["season"] != b["season"] or not race["results"]:
            continue
        for t in teams:
            pos = [r["position"] for r in race["results"] if r["constructor_id"] == t]
            if pos:
                form.setdefault(t, []).append(min(pos))
    return {t: mean(v) for t, v in form.items()}


def _expected(drivers, team, pace):
    """Expected position ranges. Race leans on race pace, qualifying on one-lap pace; both span the car's pace rank and season-form rank.

    shortcut: a rank r maps to positions 2r-1..2r (two cars a team), clipped to the field; upgrade when weights for pace vs form are agreed.
    """
    field = len(drivers)
    out = {}
    for d in drivers:
        car = pace["cars"][team[d]]
        row = {}
        for kind, rank in (("race", car["race_pace_rank"]), ("qualifying", car["qualifying_rank"])):
            ranks = [r for r in (rank, car["season_form_rank"]) if r is not None]
            row[kind] = [min(2 * min(ranks) - 1, field), min(2 * max(ranks), field)] if ranks else None
            row[f"{kind}_basis"] = ("pace and season form" if rank and car["season_form_rank"] else "pace only" if rank else "season form only" if ranks else "unknown")
        row["pit_lane_start"] = drivers[d]["grid"] == 0
        if row["pit_lane_start"]:  # §11: the range is pace-based already; say why it ignores the grid slot
            row["race_basis"] += "; pit-lane start (e.g. a parc fermé change): from pace, not the grid slot"
        out[d] = row
    return out


# ---- position changes ---------------------------------------------------------------------------

def _lapped(race, a, b, lap):
    """True when one of the two is a lap or more down on the other: their order then isn't an on-track pass."""
    ca, cb = race["cum"].get((a, lap)), race["cum"].get((b, lap))
    na, nb = race["cum"].get((a, lap + 1)), race["cum"].get((b, lap + 1))
    return (ca is not None and nb is not None and ca > nb) or (cb is not None and na is not None and cb > na)


def _changes(n, season, race, grid=None):
    """Every position change between consecutive laps (lap 0 = grid order), with its context.

    Both cars must be running on both laps (a retirement isn't a pass) and on the same lap (unlapping isn't a pass).
    """
    laps = race["laps"]
    pos = {0: grid or {}}
    for lap in range(1, race["total"] + 1):
        pos[lap] = {d: by[lap]["pos"] for d, by in laps.items() if lap in by}
    out = []
    for lap in range(1, race["total"] + 1):
        before, now = pos[lap - 1], pos[lap]
        for a in now:
            for b in now:
                if not (a in before and b in before and before[a] > before[b] and now[a] < now[b]) or _lapped(race, a, b, lap):
                    continue
                ta, tb = race["tyre"].get((a, lap), {}), race["tyre"].get((b, lap), {})
                pa, pb = laps[a].get(lap - 1, {}).get("time"), laps[b].get(lap - 1, {}).get("time")
                ga, gb = race["seg_cum"].get((a, lap - 1)), race["seg_cum"].get((b, lap - 1))
                gap = None if ga is None or gb is None else ga - gb
                seg_start = max(s for s in race["starts"] if s <= lap)
                if season < n["pace"]["drs_from_season"] or lap - seg_start < 2:
                    drs = False  # DRS opens two laps after the start or a restart
                else:
                    drs = None if gap is None else gap <= n["pace"]["drs_gap_s"] and not _neutralised(race, lap - 1)
                out.append({
                    "lap": lap, "driver": a, "passed": b, "from": before[a], "to": now[a],
                    "lap1": lap == 1, "restart": lap in race["starts"] and lap > 1,
                    "pit_cycle": lap in race["pit_laps"].get(a, ()) or lap in race["pit_laps"].get(b, ()),
                    "neutralised": _neutralised(race, lap),
                    "compounds": [ta.get("compound"), tb.get("compound")] if ta or tb else None,
                    "compound_differs": None if not (ta.get("compound") and tb.get("compound")) else ta["compound"] != tb["compound"],
                    "tyre_age_diff": None if ta.get("tyre_life") is None or tb.get("tyre_life") is None else ta["tyre_life"] - tb["tyre_life"],
                    "pace_diff_s": None if pa is None or pb is None else _r(pa - pb),
                    "gap_before_s": _r(gap),
                    "drs_eligible": drs,
                })
    return out


# ---- pit stops, track difficulty, stakes, pre-race --------------------------------------------------

def _pit_stops(n, b, team, unknown):
    """Each stop's pit-lane time against the era median (this season's earlier rounds; round 1: this race's field), with the time lost; plus a §6 score per team."""
    if b["pit_stops"] is None:
        unknown["pit_stops"] = "pit stops unknown"
        return None
    earlier = [secs(s["duration"]) for r in b["history"]["season_pit_stops"] for s in (r["pit_stops"] or []) if s.get("duration")]
    basis = "earlier rounds" if earlier else "race field"
    if not earlier:  # §6: no earlier rounds this season, so this race's own field median
        earlier = [secs(s["duration"]) for s in b["pit_stops"] if s.get("duration")]
    era = median(earlier) if earlier else None
    if era is None:
        unknown["pit_era_median"] = "no pit stop times: time lost is unknown"
    stops = [{"driver": s["driver_id"], "team": team.get(s["driver_id"]), "lap": s["lap"], "stop": s["stop"], "duration_s": secs(s["duration"]),
              "lost_s": None if era is None or s.get("duration") is None else _r(secs(s["duration"]) - era)} for s in b["pit_stops"]]
    teams = {}
    for t in sorted(set(team.values())):
        times = [s["duration_s"] for s in stops if s["team"] == t and s["duration_s"] is not None]
        teams[t] = None if era is None else scoring.pit_stop_score(n, times, era)
        if teams[t] and teams[t]["status"] == scoring.RATED:
            teams[t]["breakdown"]["median_basis"] = basis
    return {"era_median_s": _r(era), "median_basis": basis, "era_sample": len(earlier), "stops": stops, "team_scores": teams}


def _track_difficulty(n, b):
    """Position changes per race (after lap 1) at this circuit in this era. Provisional below track_difficulty_min_races."""
    counts = []
    for past in b["history"]["circuit"]:
        if not past["laps"] or not past["results"]:
            continue
        drivers = {r["driver_id"]: r for r in past["results"]}
        model = _race(n, {"laps": past["laps"], "pit_stops": None, "timing": None}, drivers, {})
        grid = {g["driver_id"]: i + 1 for i, g in enumerate(sorted(past["results"], key=lambda r: (r["grid"] == 0, r["grid"])))}
        counts.append(sum(1 for c in _changes(n, past["season"], model, grid) if not c["lap1"]))
    era = max(y for y in ERA_STARTS if y <= b["season"])
    provisional = len(counts) < n["track_difficulty_min_races"]
    return {"changes_per_race": _r(mean(counts), 2) if counts else None, "races": len(counts), "era_start": era, "provisional": provisional,
            "fallback": None if counts else f"new circuit in this era (since {era}): no past races, use the era's typical difficulty"}


def _context(n, b, drivers, race, unknown):
    season, rnd = b["season"], b["round"]
    ps = n["points_system"]
    double = f"{season}-{rnd}" in ps["double_points_rounds"]
    fastest = ps["fastest_lap_point_seasons"][0] <= season <= ps["fastest_lap_point_seasons"][1]
    quali_pos = {q["driver_id"]: q["position"] for q in b["qualifying"] or []}
    prev_season = {r["driver_id"] for x in b["history"]["last_5"] if x["season"] < season for r in x["results"] or []}
    prev_season |= {r["driver_id"] for x in b["history"]["circuit"] for r in x["results"] or []}
    this_season = [x["results"] for x in b["history"]["last_5"] if x["season"] == season and x["results"]]
    per = {}
    quali_only = {q["driver_id"]: {"constructor_id": q.get("constructor_id"), "grid": None} for q in b["qualifying"] or []}
    for d, r in {**quali_only, **drivers}.items():  # a substitute who only qualified still gets his context card
        q = quali_pos.get(d)
        team_raced = [res for res in this_season if any(x["constructor_id"] == r["constructor_id"] for x in res)]
        per[d] = {
            "team": r["constructor_id"],
            # shortcut: rookie is only ruled out by an earlier-season race in the bundle's history; otherwise unknown for the context agent
            "rookie": False if d in prev_season else None,
            "substitute": None if not team_raced else not any(x["driver_id"] == d for res in team_raced for x in res),
            "grid": r["grid"], "qualifying_position": q, "pit_lane_start": r["grid"] == 0,
            "grid_penalty": None if q is None or not r["grid"] else max(r["grid"] - q, 0),
        }
    timing = (b.get("timing") or {}).get("R")
    weather = None
    if timing:
        rain = any(w.get("rainfall") for w in timing.get("weather") or [])
        compounds = {l.get("compound") for l in timing["laps"] if l.get("compound")}
        wet, slick = compounds & set(WET), compounds - set(WET)
        weather = {"rainfall": rain, "conditions": "mixed" if wet and slick else "wet" if wet or (rain and not slick) else "dry",
                   "track_temp_c": _r(median([w["track_temp"] for w in timing.get("weather") or [] if w.get("track_temp") is not None]), 1) if timing.get("weather") else None}
    else:
        unknown["weather"] = "no race timing: weather and safety-car flags unknown"
    sb = b["standings_before"]
    stakes = {
        "points_system": {"race_points": ps["race_points"], "fastest_lap_point": fastest, "double_points": double,
                          "max_points_this_race": (ps["race_points"][0] + (1 if fastest else 0)) * (2 if double else 1)},
        "drivers": _standings(sb["drivers"]), "constructors": _standings(sb["constructors"]),
    }
    era = max(y for y in ERA_STARTS if y <= season)
    return {
        "era": {"season": season, "era_start": era, "regulations": [r for r in n["regulations"] if int(r.split()[0]) <= season]},
        "drivers": per, "weather": weather,
        "neutralisations": None if race is None else race["neutral"],
        "red_flag_segments": None if race is None or race["status"] is None else race["segments"],
        "stakes": stakes,
    }


def _standings(rows):
    if rows is None:
        return None
    leader = max((r["points"] for r in rows), default=0)
    return [{**r, "gap_to_leader": leader - r["points"]} for r in rows]


def _pre_race(n, b, drivers, practice):
    """§7: grid 50%, practice long-run rank 25% (when available), last-5 average finish 25%; missing parts reweighted. Never race pace."""
    w = n["pre_race_expectation"]
    field = len(drivers)
    finishes = {}
    for race in b["history"]["last_5"]:
        for r in race["results"] or []:
            finishes.setdefault(r["driver_id"], []).append(r["position"])
    rows = {}
    for d, r in drivers.items():
        fp = [v[d]["rank"] for v in practice.values() if d in v]
        parts = {"grid": field if r["grid"] == 0 else r["grid"], "practice_long_run": mean(fp) if fp else None,
                 "last5_avg_finish": mean(finishes[d]) if d in finishes else None}
        used = {k: w[k] for k, v in parts.items() if v is not None and w[k] > 0}
        score = sum(parts[k] * wt for k, wt in used.items()) / sum(used.values()) if used else None
        rows[d] = {"parts": {k: _r(v, 2) for k, v in parts.items()}, "weights": {k: _r(v / sum(used.values()), 4) for k, v in used.items()}, "score": _r(score, 3)}
    order = sorted((v["score"], d) for d, v in rows.items() if v["score"] is not None)
    return {"order": [d for _, d in order], "top3": [d for _, d in order[:3]], "drivers": rows}
