"""Data sheet: the facts timing data settles for one round, each with an ID (spec: Data sheet; framework §2.3, §6, §11, §12).

Built by code from the round bundle and the compute output; no opinion, no estimate. A fact is
  {"id": "D012", "kind", "session": "qualifying"|"sprint_qualifying"|"sprint"|"race"|None, "subject": driver id | team id | "race",
   "value", "source": "timing"|"missing"|"research", "urls": [..] (research only), "note" (missing only)}
IDs are "D" + a counter in build order. The order only depends on the data, so the same data gives the same IDs. "D" can't
clash with the research findings' "F<id>". A fact timing data doesn't cover is a "missing" fact (value None) naming what
research has to fill; research adds its facts with add_research (source "research", with URLs).

§12 lap convention: every lap number is the leader's lap as the timing data counts it (the laps the leader had completed when
the driver completed that lap; the same as the driver's own lap unless they are lapped). Laps facts keep the driver's own lap too.
"""

import re
from statistics import median

from f1pipeline import compute, milestones

SESSIONS = ("qualifying", "sprint_qualifying", "sprint", "race")
ON_TRACK, AFTER_DSQ, AFTER_PENALTY = "on_track", "after_disqualification", "after_penalty"
DID_NOT_START = ("Did not start", "Withdrew", "Did not qualify", "Did not prequalify")
# Retirements a driver caused or that aren't a car failure; anything else may be a failure (whose fault is for research, §6).
NOT_FAILURES = ("Finished", "Accident", "Collision", "Collision damage", "Spun off", "Disqualified", "Excluded", *DID_NOT_START)
NEUTRAL = {compute.SC: "safety_car", compute.VSC[0]: "vsc", compute.VSC[1]: "vsc", compute.RED: "red_flag"}
LAP_CONVENTION = "leader's lap as the timing data counts it (laps the leader had completed when the car completed that lap)"


# ---- the public interface ------------------------------------------------------------------------

def find(sheet: dict, kind=None, subject=None, session=None, source=None) -> list[dict]:
    return [f for f in sheet["facts"] if (kind is None or f["kind"] == kind) and (subject is None or f["subject"] == subject)
            and (session is None or f.get("session") == session) and (source is None or f.get("source") == source)]


def fact(sheet: dict, fact_id: str) -> dict | None:
    return next((f for f in sheet["facts"] if f["id"] == fact_id), None)


def missing(sheet: dict) -> list[dict]:
    """What timing data doesn't cover and research has to fill."""
    return find(sheet, source="missing")


def add_research(sheet: dict, kind: str, subject: str, value, urls: list[str], session: str | None = None, fills: str | None = None) -> dict:
    """A fact research found, marked as research with its URLs; fills = the ID of the missing fact it answers. Changes the sheet in place."""
    if not urls or not all(isinstance(u, str) and u.startswith(("http://", "https://")) for u in urls):
        raise ValueError("a research fact needs at least one http(s) URL")
    if fills is not None and (f := fact(sheet, fills)) is None:
        raise ValueError(f"no fact {fills} to fill")
    new = {"id": f"D{_next(sheet):03d}", "kind": kind, "session": session, "subject": subject, "value": value, "source": "research", "urls": list(urls)}
    if fills:
        new["fills"] = fills
    sheet["facts"].append(new)
    return new


def gap(sheet: dict, a: str, b: str, lap: int) -> float | None:
    """Seconds b is behind a at the end of lap `lap` (both cars' own lap: the same distance), from summed lap times.

    Times are summed from the start of the race segment (a red-flag restart starts a new one), like the restart grid."""
    la, lb = _laps(sheet, a).get(lap), _laps(sheet, b).get(lap)
    if not la or not lb:
        return None
    start = max(s for s, _ in _segments(sheet) if s <= lap)
    ca, cb = _since(sheet, a, start, lap), _since(sheet, b, start, lap)
    return None if ca is None or cb is None else round(cb - ca, 3) + 0.0


def stop_keeps_position(sheet: dict, driver: str, lap: int) -> dict:
    """Would a stop at the end of `lap` have kept the driver ahead of the car behind? Gap to it vs the measured pit loss."""
    laps = _laps(sheet, driver)
    pos = laps.get(lap, {}).get("position")
    behind = None if pos is None else next((d for d in _drivers(sheet) if _laps(sheet, d).get(lap, {}).get("position") == pos + 1), None)
    g = None if behind is None else gap(sheet, driver, behind, lap)
    loss = (find(sheet, "pit_loss") or [{"value": {}}])[0]["value"].get("seconds")
    keeps = True if pos is not None and behind is None else None if g is None or loss is None else g > loss
    return {"driver": driver, "lap": lap, "position": pos, "behind": behind, "gap_s": g, "pit_loss_s": loss, "keeps_position": keeps}


def _laps(sheet, d) -> dict:
    f = find(sheet, "laps", d)
    return {x["own_lap"]: x for x in f[0]["value"]} if f else {}


def _drivers(sheet) -> list[str]:
    return [f["subject"] for f in find(sheet, "laps")]


def _segments(sheet) -> list:
    f = find(sheet, "race_segments")
    return f[0]["value"] if f else [[1, 10 ** 6]]


def _since(sheet, d, start, lap) -> float | None:
    laps = _laps(sheet, d)
    times = [laps.get(x, {}).get("time_s") for x in range(start, lap + 1)]
    return None if any(t is None for t in times) else sum(times)


# ---- build ------------------------------------------------------------------------------------------

def build(b: dict, data: dict, n: dict) -> dict:
    facts = []

    def add(kind, session, subject, value, source="timing", note=None):
        facts.append({"kind": kind, "session": session, "subject": subject, "value": value, "source": source, **({"note": note} if note else {})})

    def gone(kind, session, subject, note):
        add(kind, session, subject, None, "missing", note)

    sheet = {"season": b["season"], "round": b["round"], "lap_convention": LAP_CONVENTION, "drivers": {}, "facts": facts}
    results = b["results"]
    if results is None:
        gone("classification", "race", "race", "results unknown: research gives the classification")
        return _numbered(sheet)
    drivers = {r["driver_id"]: r for r in results}
    sheet["drivers"] = {d: {"name": r["name"], "team": r["constructor_id"], "number": r["number"]} for d, r in drivers.items()}
    number = {r["number"]: d for d, r in drivers.items()}
    timing = b.get("timing") or {}
    race = compute._race(n, b, drivers, {})
    leader_lap = _leader_laps(race)
    status = _leader_status(race)

    # classifications (one per session, labelled) and grids with their reasons
    classified = {}
    quali = b["qualifying"]
    if quali is None:
        gone("classification", "qualifying", "race", "qualifying unknown")
    else:
        classified["qualifying"] = _quali_rows(quali, _dsq(timing.get("Q"), number))
    sprint_q = (timing.get("SQ") or {}).get("results") or []
    if sprint_q:
        rows = [{"driver_id": number.get(r["driver_number"], r["driver_number"]), "position": r["position"],
                 **{k: r.get(k) for k in compute.QUALI}} for r in sprint_q if r.get("position") is not None]
        classified["sprint_qualifying"] = _quali_rows(rows, _dsq(timing.get("SQ"), number), seconds=True)
    elif b["sprint"] and b["season"] >= 2023:
        gone("classification", "sprint_qualifying", "race", "sprint qualifying classification not in the timing data")
    if b["sprint"]:
        classified["sprint"] = _result_rows(b["sprint"], _session_finish(timing.get("S"), number))
    elif b["sprint"] is None:
        gone("classification", "sprint", "race", "sprint results unknown")
    classified["race"] = _result_rows(results, None if race is None else _race_finish(race))
    h = (b.get("history") or {}).get("milestones")
    if h and "error" not in h:  # settled by code from results history (milestones.py): the round's story, never researched
        for m in milestones.statements(h, results):
            add("milestone", "race", m["subject"], {"statement": m["statement"]}, "history")
    elif h:
        gone("milestone", "race", "race", f"milestones unknown: {h['error']}")
    for session in SESSIONS:
        for d, v in (classified.get(session) or {}).items():
            add("classification", session, d, v)

    old_sprint = b["sprint"] and b["season"] <= 2022  # 2021-22: Friday qualifying set the sprint grid, the sprint set the race grid
    grids = [("race", results, "sprint" if old_sprint else "qualifying")]
    if b["sprint"]:
        grids.insert(0, ("sprint", b["sprint"], "qualifying" if old_sprint else "sprint_qualifying"))
    for session, rows, setter in grids:
        for r in rows:
            src = (classified.get(setter) or {}).get(r["driver_id"])
            add("grid", session, r["driver_id"], {"grid": r["grid"], "pit_lane_start": r["grid"] == 0, "set_by": setter,
                                                  "set_by_position": src and src["position"], "reason": _grid_reason(r, src, setter)})

    # laps, positions and the periods the race was neutralised
    if race is None:
        gone("laps", "race", "race", "no lap-by-lap times")
    else:
        for d in drivers:
            if d in race["laps"]:
                add("laps", "race", d, [{"lap": leader_lap(d, lap), "own_lap": lap, "position": v["pos"], "time_s": v["time"]}
                                        for lap, v in sorted(race["laps"][d].items())])
        add("race_segments", "race", "race", race["segments"])
        grid_pos = {g["driver_id"]: i + 1 for i, g in enumerate(b["grid"] or [])}
        slowed = {d: (v.get("race") or {}).get("slow_from_lap") for d, v in ((data.get("pace") or {}).get("drivers") or {}).items()}
        retired = {r["driver_id"]: (max(1, r["laps"]), r["status"]) for r in results
                   if not re.match(r"^(Finished|\+\d+ Laps?)$", r["status"]) and r["status"] not in ("Did not start", "Withdrew", "Disqualified")}
        for loss in time_losses(race, grid_pos, slowed, retired):
            add("time_loss", "race", loss["driver"], {k: v for k, v in loss.items() if k != "driver"} | {"lap": leader_lap(loss["driver"], loss["lap"])})
    if status is None:
        gone("neutralisations", "race", "race", "no track status (before 2018): research gives SC / VSC / red-flag laps")
        gone("green_flag_laps", "race", "race", "no track status: green-flag laps per driver unknown")
    else:
        for kind, first, last in _periods(status):
            add("neutralisation", "race", "race", {"type": kind, "from_lap": first, "to_lap": last})
        green = [lap for lap, s in status.items() if not _neutral(s)]
        for d in drivers:
            done = [leader_lap(d, lap) for lap in race["laps"].get(d, {})]
            mine = sum(1 for lap in done if lap in green)
            add("green_flag_laps", "race", d, {"laps": mine, "race_green_laps": len(green), "share": round(mine / len(green), 3) if green else None})

    # stints and pit stops (§12: safety-car and penalty drive-throughs are not stops)
    if race is not None and race["has_tyres"]:
        for d in drivers:
            stints = _stints(race, d, leader_lap)
            if stints:
                add("stints", "race", d, stints)
    else:
        gone("stints", "race", "race", "no tyre compounds or stints (before 2018): research gives them (Pirelli reports)")
    stops = []
    if b["pit_stops"] is None:
        gone("pit_stops", "race", "race", "no pit stop data (2010): research gives each driver's stops")
    else:
        stops = _stops(b, race, number, leader_lap, status)
        for s in stops:
            add("pit_stop" if s["counted"] else "pit_passage", "race", s["driver"], {k: v for k, v in s.items() if k not in ("driver", "counted")})
        add("pit_loss", "race", "race", _pit_loss(race, [s for s in stops if s["counted"]], status, leader_lap))

    # car potential (§2.3), teammate gaps, §6 guides
    pace = data.get("pace") or {}
    field = len(drivers)
    # shortcut: a car rank r spans positions 2r-1..2r (two cars a team), as compute's Expected; upgrade with the council's car-potential rule
    rng = lambda r: None if r is None else [min(2 * r - 1, field), min(2 * r, field)]
    for t, car in sorted((pace.get("cars") or {}).items()):
        add("car_potential", None, t, {"one_lap": {"rank": car["qualifying_rank"], "positions": rng(car["qualifying_rank"])},
                                       "long_run": {"rank": car["race_pace_rank"], "positions": rng(car["race_pace_rank"])},
                                       "setup_bias": car["setup_bias"], "season_form_rank": car["season_form_rank"], "flags": car["flags"]})
    for d, p in (pace.get("drivers") or {}).items():
        if p["teammate"]:
            td = p["teammate_delta"]
            add("teammate_gap", None, d, {"teammate": p["teammate"], "qualifying_s": td["qualifying_s"], "qualifying_session": td["qualifying_session"], "race_pace_s": td["race_s"]})
    pits = data.get("pit_stops")
    for t in sorted({r["constructor_id"] for r in results}):
        if pits:
            add("pit_stop_guide", "race", t, _pit_guide(n, pits, [s for s in stops if s["counted"] and s["team"] == t]))
        add("reliability_guide", "race", t, {
            "possible_failures": [{"driver": r["driver_id"], "status": r["status"], "laps": r["laps"]} for r in results
                                  if r["constructor_id"] == t and r["status"] not in NOT_FAILURES and not re.match(r"\+\d+ Laps?$", r["status"])],
            "per_failure": n["reliability_scoring"]["per_failure"], "customer_pu_share": n["customer_pu_failure_share"],
            "note": "whether the team controls a failure is for research (§6)"})

    # form going in: each driver's last races, newest first (from results history; "what if" IDs come after)
    for d in drivers:
        runs = [{"season": r["season"], "round": r["round"], "position": x.get("position"), "status": x.get("status")}
                for r in (b.get("history") or {}).get("last_5") or [] for x in r["results"] or [] if x["driver_id"] == d]
        if runs:
            add("form", None, d, runs, "history")

    # what race control said about a car: official, so no search can lose an off, a spin, a penalty or an investigation
    for x in race_control_events(((b.get("timing") or {}).get("R") or {}).get("race_control") or [], number):
        add("race_control", "race", x["driver"], {"kind": "race_control", "lap": x["lap"], "message": x["message"]})

    # "what if" gaps from summed lap times, for every lead change and SC / VSC period
    built = _numbered(sheet)  # the helpers read the sheet; IDs are renumbered once the what-ifs are in
    if race is not None:
        leaders = _leaders(race)
        for lap in sorted(leaders):
            if lap > 1 and lap - 1 in leaders and leaders[lap] != leaders[lap - 1]:
                new, old = leaders[lap], leaders[lap - 1]
                add("what_if", "race", "race", {"question": "lead_change", "lap": lap, "new_leader": new, "old_leader": old,
                                                "gap_before_s": gap(built, old, new, lap - 1), "gap_after_s": gap(built, new, old, lap)})
        for kind, first, _ in _periods(status or {}):
            if kind == "red_flag":
                continue
            for d in drivers:
                if first in race["laps"].get(d, {}):
                    add("what_if", "race", d, {"question": "stop_keeps_position", "period": kind, **stop_keeps_position(built, d, first)})
    return _numbered(sheet)


def _numbered(sheet):
    return {**sheet, "facts": [{"id": f"D{i + 1:03d}", **f} for i, f in enumerate(sheet["facts"])]}


def _next(sheet):
    return max((int(f["id"][1:]) for f in sheet["facts"]), default=0) + 1


# ---- classifications -------------------------------------------------------------------------------

def _dsq(session, number) -> set:
    """Drivers the session's race control or results say were disqualified."""
    out = set()
    for m in (session or {}).get("race_control") or []:
        text = (m.get("message") or "").upper()
        if "DISQUALIFIED" in text or "EXCLUDED" in text:
            cars = {str(m["driver_number"])} if m.get("driver_number") else set(re.findall(r"CAR (\d+)", text))
            out |= {number[c] for c in cars if c in number}
    for r in (session or {}).get("results") or []:
        if (r.get("status") or "").lower() in ("disqualified", "excluded") and r["driver_number"] in number:
            out.add(number[r["driver_number"]])
    return out


def _labels(official: dict, on_track: dict | None, dsq: set) -> dict:
    """{driver: label}: on track, moved up by a disqualification ahead, or moved by a penalty."""
    out = {}
    for d, pos in official.items():
        t = None if on_track is None else on_track.get(d)
        if d in dsq:
            out[d] = AFTER_DSQ
        elif t is None or t == pos:
            out[d] = ON_TRACK
        elif pos == t - sum(1 for x in dsq if (on_track.get(x) or 999) < t):
            out[d] = AFTER_DSQ
        else:
            out[d] = AFTER_PENALTY
    return out


def _quali_rows(rows, dsq, seconds=False) -> dict:
    """Qualifying-style session: official order, the order the times give (deepest session reached, then time), labels."""
    secs = (lambda x: x) if seconds else compute.secs
    times = {r["driver_id"]: {s: secs(r.get(s)) for s in compute.QUALI} for r in rows}
    official = {r["driver_id"]: r["position"] for r in rows}

    def key(d):
        reached = [i for i, s in enumerate(compute.QUALI) if times[d][s] is not None]
        return (0, -reached[-1], times[d][compute.QUALI[reached[-1]]], official[d]) if reached else (1, 0, 0, official[d])
    on_track = {d: i + 1 for i, d in enumerate(sorted(official, key=key))}
    labels = _labels(official, on_track, dsq)
    return {d: {"position": official[d], "on_track_position": on_track[d], "label": labels[d], "disqualified": d in dsq, **{s: times[d][s] for s in compute.QUALI}}
            for d in sorted(official, key=official.get)}


def _result_rows(rows, finish) -> dict:
    """Race-style session: classified position with its label; finish = on-track order (None: not in the timing data)."""
    official = {r["driver_id"]: r["position"] for r in rows}
    dsq = {r["driver_id"] for r in rows if r["position_text"] in ("D", "E") or r["status"] in ("Disqualified", "Excluded")}
    labels = _labels(official, finish, dsq)
    return {r["driver_id"]: {"position": r["position"], "position_text": r["position_text"], "on_track_position": None if finish is None else finish.get(r["driver_id"]),
                             "label": labels[r["driver_id"]], "disqualified": r["driver_id"] in dsq, "on_track_checked": finish is not None, "status": r["status"], "laps": r["laps"],
                             "did_not_start": r["status"] in DID_NOT_START, "points": r["points"]}
            for r in sorted(rows, key=lambda r: r["position"])}


def _race_finish(race) -> dict:
    """On-track order: laps completed, then summed time."""
    key = lambda d: (-max(race["laps"][d]), race["cum"].get((d, max(race["laps"][d]))) or float("inf"))
    return {d: i + 1 for i, d in enumerate(sorted((d for d in race["laps"] if race["laps"][d]), key=key))}


def _session_finish(session, number) -> dict | None:
    """Last-lap timing positions of a sprint (None: no timing)."""
    if not session:
        return None
    last = {}
    for l in session["laps"]:
        if l.get("position") is not None and l["driver_number"] in number and l["lap"] >= last.get(number[l["driver_number"]], (0, 0))[0]:
            last[number[l["driver_number"]]] = (l["lap"], l["position"])
    return {d: p for d, (_, p) in last.items()} or None


def _grid_reason(r, src, setter) -> str:
    name = setter.replace("_", " ")
    if r["status"] in DID_NOT_START:
        return "did not start"
    if r["grid"] == 0:
        return "pit-lane start"
    if src is None:
        return f"no {name} position"
    if src["disqualified"]:
        return f"disqualified from {name}: classified {src['position']}, starts {r['grid']}"
    if r["grid"] == src["position"]:
        return f"as classified in {name}"
    if r["grid"] > src["position"]:
        return f"{r['grid'] - src['position']} places behind his {name} position: a grid penalty or a stewards' change (research names it)"
    return f"{src['position'] - r['grid']} places ahead of his {name} position: penalties or non-starters ahead"


# ---- race laps -------------------------------------------------------------------------------------

def _leaders(race) -> dict:
    return {lap: d for d, by in race["laps"].items() for lap, v in by.items() if v["pos"] == 1}


LAP1_PLACES = 5  # places lost on lap 1 that need an explanation (a spin, a hit, a slow start)
CAR = re.compile(r"\b(\d{1,2}) \([A-Z]{3}\)")


def race_control_events(messages: list[dict], number: dict) -> list[dict]:
    """[{driver, lap, message}] for each car a car event (spun, off track, stopped), penalty or incident message names."""
    out = []
    for m in messages:
        text = m.get("message") or ""
        if m.get("category") == "CarEvent" or "PENALTY" in text or "INCIDENT" in text:
            out += [{"driver": number[c], "lap": m["lap"], "message": text} for c in CAR.findall(text) if c in number and m.get("lap")]
    return out


LAP_LOSS_S = 8.0  # seconds lost on a green lap against the field's median that need one (a spin, an off, damage)


def time_losses(race, grid_pos: dict, slowed: dict, retired: dict | None = None) -> list[dict]:
    """The moments research must explain (weekend.check): a driver losing LAP1_PLACES or more on lap 1, a green lap
    LAP_LOSS_S or more slower than the field's median that lap (not a pit lap, not neutralised), and a lasting slowdown to
    the end (compute's slow_from_lap: a failure or damage). Own laps; one entry per driver and moment."""
    out = []
    laps = race["laps"]
    for d, by in laps.items():
        if (first := by.get(1)) and grid_pos.get(d) and first["pos"] - grid_pos[d] >= LAP1_PLACES:
            out.append({"driver": d, "lap": 1, "kind": "lap1", "places_lost": first["pos"] - grid_pos[d]})
    # Without pit-stop laps (2010) every stop would look like a lost lap: then only lap 1, slowdowns and retirements.
    mids = {}  # lap -> the field's median, to tell a slow-field lap when there is no track status
    for lap in range(2, race["total"] + 1):
        if times := [by[lap]["time"] for by in laps.values() if lap in by and by[lap]["time"] is not None]:
            mids[lap] = median(times)
    usual = median(mids.values()) if mids else 0
    for lap in range(2, race["total"] + 1) if any(race["pit_laps"].values()) else ():
        # shortcut: with no track status a field 15% off its usual pace counts as neutralised (also hides losses in heavy rain)
        if race["status"] is None and mids.get(lap, 0) > usual * 1.15:
            continue
        on = {d: by[lap]["time"] for d, by in laps.items() if lap in by and by[lap]["time"] is not None and lap not in race["pit_laps"].get(d, ())
              and lap not in race["starts"]}
        if len(on) < 3 or (race["status"] is not None and compute._neutralised(race, lap)):
            continue
        mid = median(on.values())
        for d, t in on.items():
            if t - mid >= LAP_LOSS_S and not any(x["driver"] == d and lap - x["lap"] <= 2 for x in out):
                out.append({"driver": d, "lap": lap, "kind": "lap", "lost_s": round(t - mid, 3)})
    out += [{"driver": d, "lap": k, "kind": "slowed"} for d, k in slowed.items() if k]
    out += [{"driver": d, "lap": lap, "kind": "retired", "status": st} for d, (lap, st) in (retired or {}).items()]
    return out


def _leader_laps(race):
    """(driver, own lap) -> the leader's lap (§12 convention)."""
    if race is None:
        return lambda d, lap: lap
    leaders = _leaders(race)
    done = sorted(c for lap, d in leaders.items() if (c := race["cum"].get((d, lap))) is not None)

    def leader_lap(d, lap):
        c = race["cum"].get((d, lap))
        return lap if c is None else max(lap, sum(1 for x in done if x <= c + 1e-9))
    return leader_lap


def _leader_status(race) -> dict | None:
    """Track status per leader's lap, read from the leader's own timing row."""
    if race is None or race["status"] is None:
        return None
    leaders = _leaders(race)
    return {lap: (race["tyre"].get((leaders.get(lap), lap)) or {}).get("track_status") or race["status"].get(lap, "") for lap in range(1, race["total"] + 1)}


def _neutral(s) -> bool:
    return any(c in (s or "") for c in NEUTRAL)


def _periods(status: dict) -> list[tuple]:
    """Consecutive laps under the same neutralisation: [(type, first lap, last lap)]; red flag first when codes overlap."""
    out = []
    for lap in sorted(status):
        kinds = {NEUTRAL[c] for c in NEUTRAL if c in (status[lap] or "")}
        for kind in sorted(kinds, key=("red_flag", "safety_car", "vsc").index):
            if out and out[-1][0] == kind and out[-1][2] == lap - 1:
                out[-1] = (kind, out[-1][1], lap)
            elif not any(o[0] == kind and o[2] == lap for o in out):
                out.append((kind, lap, lap))
    return sorted(out, key=lambda o: (o[1], o[0]))


def _stints(race, d, leader_lap) -> list[dict]:
    rows = sorted((lap, t) for (dd, lap), t in race["tyre"].items() if dd == d)
    out = []
    for lap, t in rows:
        if out and out[-1]["stint"] == t.get("stint"):
            out[-1]["to_lap"], out[-1]["laps"] = leader_lap(d, lap), out[-1]["laps"] + 1
        else:
            out.append({"stint": t.get("stint"), "compound": t.get("compound"), "from_lap": leader_lap(d, lap), "to_lap": leader_lap(d, lap),
                        "laps": 1, "tyre_age_at_start": t.get("tyre_life")})
    return out


def _penalties(b, number) -> set:
    """(driver, lap) of drive-through and stop-go penalties race control announced as served."""
    out = set()
    for m in ((b.get("timing") or {}).get("R") or {}).get("race_control") or []:
        text = (m.get("message") or "").upper()
        if ("DRIVE THROUGH" in text or "STOP AND GO" in text or "STOP/GO" in text) and "SERVED" in text:
            cars = {str(m["driver_number"])} if m.get("driver_number") else set(re.findall(r"CAR (\d+)", text))
            out |= {(number[c], m.get("lap")) for c in cars if c in number}
    return out


def _stops(b, race, number, leader_lap, status) -> list[dict]:
    """Pit-lane visits. Checked against the tyres where known: a visit with no tyre change is a safety-car or penalty drive-through."""
    team = {r["driver_id"]: r["constructor_id"] for r in b["results"]}
    tyres = race is not None and race["has_tyres"]
    served = _penalties(b, number)
    out, count = [], {}
    for s in sorted(b["pit_stops"], key=lambda s: (s["driver_id"], s["lap"])):
        d, own = s["driver_id"], s["lap"]
        lap = leader_lap(d, own)
        row = {"driver": d, "team": team.get(d), "lap": lap, "own_lap": own, "time": s.get("time"), "duration_s": compute.secs(s.get("duration"))}
        before, after = (race["tyre"].get((d, own)) if tyres else None), (race["tyre"].get((d, own + 1)) if tyres else None)
        changed = None if not (before and after) else before.get("stint") != after.get("stint") or before.get("compound") != after.get("compound")
        if changed is False:
            penalty = any(x == d and (l is None or l in (own, own + 1, lap, lap + 1)) for x, l in served)
            out.append({**row, "counted": False, "reason": "penalty" if penalty else "safety_car_drive_through" if _neutral((status or {}).get(lap)) else "no_tyre_change"})
            continue
        count[d] = count.get(d, 0) + 1
        out.append({**row, "counted": True, "stop": count[d], "checked_against_tyres": changed is True, "owner": None})
    return out


def _pit_loss(race, stops, status, leader_lap) -> dict:
    """Time a green-flag stop costs, from summed lap times: in-lap + out-lap minus two of the driver's median green laps; median over stops.

    shortcut: one green-flag loss, also used for stops under SC / VSC (where it costs less); measure a neutralised loss when a review needs it."""
    losses = []
    for s in stops if race is not None else []:
        by = race["laps"].get(s["driver"], {})
        green = [v["time"] for lap, v in by.items() if v["time"] is not None and lap not in race["pit_laps"].get(s["driver"], ()) and lap not in race["starts"]
                 and not _neutral((status or {}).get(leader_lap(s["driver"], lap)))]
        inl, outl = by.get(s["own_lap"], {}).get("time"), by.get(s["own_lap"] + 1, {}).get("time")
        if green and inl is not None and outl is not None and not _neutral((status or {}).get(s["lap"])):
            losses.append(inl + outl - 2 * median(green))
    return {"seconds": round(median(losses), 3) if losses else None, "stops_measured": len(losses)}


def _pit_guide(n, pits, stops) -> dict:
    """§6 pit-stop guide: about at_median at the era median, per_second for each second the team's mean stop is faster or slower."""
    p, era = n["pit_stop_scoring"], pits["era_median_s"]
    times = [s["duration_s"] for s in stops if s["duration_s"] is not None]
    mean = sum(times) / len(times) if times else None
    return {"stops": len(stops), "mean_s": None if mean is None else round(mean, 3), "era_median_s": era, "median_basis": pits["median_basis"],
            "guide_score": None if mean is None or era is None else round(p["at_median"] + (era - mean) * p["per_second"], 2)}
