"""Each driver's weekend as one readable account, built by code from the data sheet and the ledgers, so the council, Chair
and Judge see the whole weekend in one place instead of rebuilding it from fact IDs. Fact and ledger IDs are kept in
brackets for citing. Nothing here is judged."""

from f1pipeline import datasheet


def _one(sheet, kind, subject, session=None):
    found = [f for f in datasheet.find(sheet, kind, subject=subject, session=session) if f["value"]]
    return found[0] if found else None


def _p(position) -> str:
    return f"P{position}" if position else "unclassified"


def driver(sheet: dict, research: dict, d: str) -> dict:
    """{name, team, going_in, form, weekend: [lines in the order they happened]}."""
    names = {k: v["name"] for k, v in sheet["drivers"].items()}
    team = sheet["drivers"][d]["team"]
    mates = [x for x, v in sheet["drivers"].items() if v["team"] == team and x != d]
    lines = []
    for session in ("qualifying", "sprint", "race"):
        if not (c := _one(sheet, "classification", d, session)):
            continue
        v, line = c["value"], f"{session}: "
        if g := _one(sheet, "grid", d, session):
            line += "started " + ("from the pit lane" if g["value"].get("pit_lane_start") else _p(g["value"].get("grid"))) + ", "
        line += f"finished {_p(v.get('position'))}"
        if v.get("disqualified"):
            line += f" (disqualified; {_p(v.get('on_track_position'))} on track)"
        if v.get("status") not in (None, "Finished"):
            line += f", {v['status']}"
        if g and g["value"].get("grid") and v.get("position"):
            line += f", {g['value']['grid'] - v['position']:+d} places"
        for m in mates:
            if (o := _one(sheet, "classification", m, session)) and o["value"].get("position"):
                line += f"; teammate {names[m]} {_p(o['value']['position'])}"
        lines.append(f"{line} [{c['id']}]")
        if session == "race" and (laps := _one(sheet, "laps", d, "race")):
            positions = [(x.get("lap"), x.get("position")) for x in laps["value"] if x.get("position")]
            if positions:
                shown = positions[:1] + [p for p in positions[1:-1] if p[0] % 10 == 0] + positions[-1:]
                lines.append("race positions by lap: " + ", ".join(f"L{lap} P{pos}" for lap, pos in shown) + f" [{laps['id']}]")
    if gap := _one(sheet, "teammate_gap", d):
        v = gap["value"]
        lines.append(f"vs teammate (negative: faster): qualifying {v.get('qualifying_s')} s, race pace {v.get('race_pace_s')} s a lap [{gap['id']}]")
    if car := _one(sheet, "car_potential", team):
        v = car["value"]
        lines.append(f"car: one-lap positions {(v.get('one_lap') or {}).get('positions')}, long-run {(v.get('long_run') or {}).get('positions')} "
                     f"(pace model from this weekend's laps; a lone quick car can read low) [{car['id']}]")
    for f in datasheet.find(sheet, "race_control", subject=d):
        lines.append(f"race control, lap {f['value']['lap']}: {f['value']['message']} [{f['id']}]")
    for i in research.get("incidents") or []:
        if d in i["drivers"] or d in [f["driver"] for f in i["fault"]]:
            mine = next((f["percent"] for f in i["fault"] if f["driver"] == d), 0)
            lap = f"lap {i['lap']}" if i["lap"] is not None else "off the race laps"
            blame = "no driver at fault" if not i["fault"] else f"this driver's fault {mine}%"
            lines.append(f"incident, {lap}: {i['what']} ({blame}) [{i['id']}]")
    for x in research.get("luck") or []:
        if x["driver"] == d:
            lines.append(f"luck: {x['positions']:+d} places, {x['cause']}: {x['note']} [{x['id']}]")
    for r in research.get("stewarding") or []:
        if d in r["drivers"]:
            lines.append(f"stewards: {r['decision']} [{r['id']}]")
    told = [s["story"] for s in research.get("stories") or [] if s["subject"] in (d, f"team:{team}")]
    form = _one(sheet, "form", d)
    return {"name": names[d], "team": team, "going_in": " ".join(told) or None,
            "form": ("last races, newest first: " + ", ".join(_p(r["position"]) for r in form["value"]) + f" [{form['id']}]") if form else None,
            "weekend": lines}


def field(sheet: dict, research: dict, drivers) -> dict:
    return {d: driver(sheet, research, d) for d in drivers if d in sheet["drivers"]}
