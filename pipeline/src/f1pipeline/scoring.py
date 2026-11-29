"""The framework maths (§1, §5, §6, §7, §9, §11) applied to judged inputs.

Pure: no AI, no I/O. Every number comes from the loaded numbers file
(`Framework.numbers`). Every result carries the breakdown that produced it.
Out-of-range input raises ScoringError; nothing is silently clipped.
"""

import math

RATED, NR, NA = "rated", "NR", "N/A"
EPS = 1e-9


class ScoringError(ValueError):
    pass


def _in(value, rng, what):
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not rng[0] - EPS <= value <= rng[1] + EPS:
        raise ScoringError(f"{what} {value!r} is outside {rng}")


def _clamp(n, x):
    return min(max(x, n["scale"]["min"]), n["scale"]["max"])


def _half(x):
    """Nearest half point; ties go up (x.25 -> x.5, x.75 -> x+1)."""
    return math.floor(round(x * 2, 9) + 0.5) / 2


def _finish(n, raw):
    return _half(_clamp(n, raw))


def _unrated(status, reason, **extra):
    return {"status": status, "score": None, "breakdown": {"reason": reason, **extra}}


# --- driver sessions (race, qualifying, sprint) -----------------------------


def _start(n, inp, position):
    sp = n["starting_points"]
    top, bottom = inp["expected"]
    if position == 1:
        row = "expected_win" if inp.get("expected_win") else "win"
    elif position < top:
        row = "beat_expected"
    elif position <= bottom:
        row = "matched_expected"
    else:
        gap = position - bottom
        band = next(b for b in sp["below_expected"]["by_gap"] if gap <= b["max_gap"])
        return {"row": "below_expected", "value": band["start"], "cap": sp["below_expected"]["cap"], "gap": gap}
    return {"row": row, "value": sp[row]["start"], "cap": sp[row]["cap"]}


def _ceiling(n, start, ceiling, position):
    """§9 against the Benchmark's Ceiling: 10 needs beating it, or hitting it in exceptionally hard conditions;
    flawless at it is 9.5; below it leaves a margin (at most 9)."""
    top, bottom = ceiling["range"]
    vs = "beat" if position < top else "below" if position > bottom else "at"
    cap = start["cap"] if vs == "beat" or (vs == "at" and ceiling.get("exceptional")) else min(start["cap"], n["ceiling_caps"][vs])
    return {**start, "cap": cap, "ceiling": {**ceiling, "vs": vs}}


def _additions(n, inp, position):
    add = n["additions"]
    out = []
    above = inp["expected"][0] - position
    if above > 0:
        value = min(above * add["beat_expected_per_position"], add["beat_expected_max"])
        rng = [0, add["beat_expected_max"]]
        out.append({"name": "beat_expected", "range": rng, "value": value, "ref": f"{above} positions above Expected"})
    for a in inp.get("additions", []):
        name = a["name"]
        if name not in add or name.startswith("beat_expected"):
            raise ScoringError(f"unknown addition {name!r}")
        _in(a["value"], add[name], f"addition {name}")
        out.append({"name": name, "range": add[name], "value": a["value"], "ref": a.get("ref")})
    if inp.get("inherited_win") and not inp.get("matched_leaders_pace"):
        if inp.get("additions"):
            raise ScoringError("inherited win earns additions only if it matched the leaders' pace")
        out = []
    return out


def _stakes(n, inp, d):
    stakes = d.get("stakes", n["stakes_multiplier"][0])
    _in(stakes, n["stakes_multiplier"], "stakes")
    reason = d.get("stakes_reason")
    if stakes > n["stakes_multiplier"][0] and reason is None:
        raise ScoringError("stakes above the normal multiplier need a stakes_reason")
    pts = n["points_system"]
    if reason == "double_points" and f"{inp.get('season')}-{inp.get('round')}" not in pts["double_points_rounds"]:
        raise ScoringError(f"round {inp.get('season')}-{inp.get('round')} is not a double-points race")
    if reason == "fastest_lap_point":
        lo, hi = pts["fastest_lap_point_seasons"]
        if not (isinstance(inp.get("season"), int) and lo <= inp["season"] <= hi):
            raise ScoringError(f"no fastest-lap point in season {inp.get('season')}")
    if reason not in (None, "title", "double_points", "fastest_lap_point"):
        raise ScoringError(f"unknown stakes_reason {reason!r}")
    return stakes, reason


def _allowance(n, d):
    ha = n["human_allowance"]
    parts = []
    for a in d.get("allowances", []):
        kind = a["kind"]
        if kind not in ha or kind == "combined_cap":
            raise ScoringError(f"unknown human allowance {kind!r}")
        rng = ha[kind] if isinstance(ha[kind], list) else [ha[kind], ha[kind]]
        value = a.get("value", rng[0] if rng[0] == rng[1] else None)
        _in(value, rng, f"allowance {kind}")
        parts.append({"kind": kind, "value": value})
    return parts, min(sum(p["value"] for p in parts), ha["combined_cap"])


def _deduction(n, inp, d):
    bands = n["impact_bands"]
    if d.get("band") not in bands:
        raise ScoringError(f"unknown impact band {d.get('band')!r}")
    _in(d["impact"], bands[d["band"]], f"impact for {d['band']}")
    impact = d["impact"]
    team = d.get("team_cost")
    if team is not None:  # §5.2 teammate incidents: the cost to the team counts too
        if team.get("band") not in bands:
            raise ScoringError(f"unknown impact band {team.get('band')!r}")
        _in(team["impact"], bands[team["band"]], f"team cost impact for {team['band']}")
        impact = max(impact, team["impact"])
    fault = d["fault"]
    step = n["fault_step"]
    for who, share in fault.items():
        _in(share, [0, 1], f"fault share for {who}")
        if abs(share / step - round(share / step)) > EPS:
            raise ScoringError(f"fault share {share} for {who} is not in {step:.0%} steps")
    if abs(sum(fault.values()) - 1) > EPS:
        raise ScoringError(f"fault shares add up to {sum(fault.values()):.0%}, not 100%")
    share = fault.get(inp["driver"], 0)
    stakes, stakes_reason = _stakes(n, inp, d)
    allowances, allowance = _allowance(n, d)
    value = impact * share * stakes * (1 - allowance)
    return {
        "id": d["id"], "band": d["band"], "band_range": bands[d["band"]], "impact": d["impact"],
        "team_cost": team, "applied_impact": impact, "fault": fault, "fault_share": share,
        "stakes": stakes, "stakes_reason": stakes_reason, "allowances": allowances,
        "allowance": allowance, "caused_loss": bool(d.get("caused_loss")), "value": value, "ref": d.get("ref"),
    }


def score_session(n, inp):
    """Score one driver session. See notes/05.md for the input shape."""
    if inp.get("status") in (NR, NA):
        return _unrated(inp["status"], inp.get("reason"))
    dnf = inp.get("mechanical_dnf")
    if dnf is not None and dnf["distance_run"] < n["mechanical_dnf_min_distance"]:
        return _unrated(NR, "mechanical DNF before enough distance to judge", distance_run=dnf["distance_run"])

    ids = [d["id"] for d in inp.get("deductions", [])]
    if len(ids) != len(set(ids)):
        raise ScoringError("a mistake is counted once: duplicate deduction id")
    deductions = [_deduction(n, inp, d) for d in inp.get("deductions", [])]
    loss = [d for d in deductions if d["caused_loss"]]
    if len(loss) > 1:
        raise ScoringError("a self-inflicted loss takes one deduction")
    if inp.get("lap1_retirement") and not (loss and loss[0]["fault_share"] > 0):
        return _unrated(NR, "out on lap 1, not at fault")

    # §2 neutralisation, then the on-course result rule
    neutral = inp.get("neutralisations", [])
    position = inp["finish"] + sum(x["adjust"] for x in neutral)
    if inp.get("on_course") is not None:
        if not loss:
            raise ScoringError("a self-inflicted loss needs the deduction that caused it (caused_loss)")
        position = inp["on_course"]
    elif loss:
        raise ScoringError("caused_loss deduction given without an on_course result")
    if position < 1:
        raise ScoringError(f"controlled position {position} is above P1")

    start = {**_start(n, inp, position), "controlled_position": position, "expected": inp["expected"]}
    if inp.get("ceiling") is not None:
        start = _ceiling(n, start, inp["ceiling"], position)
    additions = _additions(n, inp, position)
    capped = min(start["value"] + sum(a["value"] for a in additions), start["cap"])
    raw = capped - sum(d["value"] for d in deductions)
    rounded = _finish(n, raw)

    eye = inp.get("eye_test")
    score = rounded
    if eye is not None:
        mx = n["eye_test"]["max_abs"]
        _in(eye["value"], [-mx, mx], "eye test")
        if abs(eye["value"] * 2 - round(eye["value"] * 2)) > EPS:
            raise ScoringError("eye test moves in half points")
        if not eye.get("reason"):
            raise ScoringError("eye test needs a written reason")
        uncapped = rounded + eye["value"]
        if not n["eye_test"]["may_exceed_cap"]:
            uncapped = min(uncapped, start["cap"])
        score = _clamp(n, uncapped)

    override = inp.get("override")
    if override is not None:
        _in(override["score"], [n["scale"]["min"], n["scale"]["max"]], "override score")
        if not override.get("reason"):
            raise ScoringError("an override needs a written reason")
        score = _half(override["score"])

    return {
        "status": RATED,
        "score": score,
        "breakdown": {
            "session": inp["session"], "start": start, "neutralisations": neutral,
            "additions": additions, "after_cap": capped, "deductions": deductions,
            "before_rounding": raw, "rounded": rounded, "eye_test": eye, "override": override,
            "distance_run": dnf["distance_run"] if dnf else None,
        },
    }


# --- weighted means ----------------------------------------------------------


def _mean(n, weights, scores, what):
    if set(scores) != set(weights):
        raise ScoringError(f"{what} categories must be exactly {sorted(weights)}")
    for k, v in scores.items():
        _in(v, [n["scale"]["min"], n["scale"]["max"]], f"{what} {k}")
    mean = sum(scores[k] * w for k, w in weights.items()) / sum(weights.values())
    cats = [{"name": k, "score": scores[k], "weight": w} for k, w in weights.items()]
    return {"status": RATED, "score": _finish(n, mean), "breakdown": {"categories": cats, "mean": mean}}


def team_score(n, categories):
    """§6: categories is {name: 1–10 | None}; pit_stops and reliability come from the functions below.

    None is N/A (e.g. no pit data in 2010): it drops out and the rest are reweighted."""
    if set(categories) != set(n["team_weights"]):
        raise ScoringError(f"team categories must be exactly {sorted(n['team_weights'])}")
    rated = {k: v for k, v in categories.items() if v is not None}
    return _mean(n, {k: w for k, w in n["team_weights"].items() if k in rated}, rated, "team")


def race_score(n, categories):
    """§7: equal-weight mean of the race judge's category scores."""
    return _mean(n, n["race_weights"], categories, "race")


def pit_stop_score(n, stop_times_s, era_median_s):
    """§6: mean stationary time vs that era's median."""
    if not stop_times_s:
        return _unrated(NA, "no pit stops")
    p = n["pit_stop_scoring"]
    mean = sum(stop_times_s) / len(stop_times_s)
    raw = p["at_median"] + (era_median_s - mean) * p["per_second"]
    return {"status": RATED, "score": _finish(n, raw),
            "breakdown": {"stops": list(stop_times_s), "mean_s": mean, "era_median_s": era_median_s, "raw": raw}}


def reliability_score(n, failures):
    """§6: failures the team controls; failures is [{"kind": "team" | "customer_pu", "ref"}]."""
    r = n["reliability_scoring"]
    weight = {"team": 1, "customer_pu": n["customer_pu_failure_share"]}
    for f in failures:
        if f["kind"] not in weight:
            raise ScoringError(f"unknown failure kind {f['kind']!r}")
    counted = sum(weight[f["kind"]] for f in failures)
    raw = r["no_failures"] - counted * r["per_failure"]
    return {"status": RATED, "score": _finish(n, raw),
            "breakdown": {"failures": [{**f, "weight": weight[f["kind"]]} for f in failures], "counted": counted, "raw": raw}}


def weekend_score(n, sessions):
    """§11: sessions is {"race"|"qualifying"|"sprint": a session result}; a sprint key makes it a sprint weekend."""
    weights = n["weekend_weights"]["sprint" if "sprint" in sessions else "normal"]
    if set(sessions) != set(weights):
        raise ScoringError(f"weekend sessions must be exactly {sorted(weights)}")
    used = {k: w for k, w in weights.items() if sessions[k]["status"] == RATED}
    if not used:
        return _unrated(NR, "no rated session", sessions={k: s["status"] for k, s in sessions.items()})
    total = sum(used.values())
    mean = sum(sessions[k]["score"] * w for k, w in used.items()) / total
    parts = [{"session": k, "status": sessions[k]["status"], "score": sessions[k]["score"],
              "weight": weights[k], "scaled_weight": used.get(k, 0) / total} for k in weights]
    return {"status": RATED, "score": _finish(n, mean), "breakdown": {"sessions": parts, "mean": mean}}
