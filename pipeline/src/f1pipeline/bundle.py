"""Workflow step 1, fetch: core Jolpica data normalised into the round bundle.

The round bundle is the only input later steps read.
"""

from f1pipeline.calendar import JOLPICA
from f1pipeline.fetch import FetchClient

PAGE = 100  # Jolpica's maximum page size


def fetch(ctx, fetcher: FetchClient) -> dict:
    """Each item is saved as its own step output (subject = item), so a resume restarts at the exact item."""
    season, rnd = ctx.season, ctx.round
    base = f"{JOLPICA}/{season}/{rnd}"
    prev = f"{JOLPICA}/{season}/{rnd - 1}"

    def item(name, url, normalise):
        return ctx.step("fetch", name, {"url": url}, lambda: normalise(_rows(fetcher, url)))

    results = item("results", f"{base}/results.json", lambda pages: [_result(r) for r in _race_rows(pages, "Results")])
    bundle = {
        "season": season,
        "round": rnd,
        "results": results,
        "grid": sorted(({"driver_id": r["driver_id"], "grid": r["grid"]} for r in results), key=lambda g: (g["grid"] == 0, g["grid"])),
        "qualifying": item("qualifying", f"{base}/qualifying.json", lambda pages: [_quali(r) for r in _race_rows(pages, "QualifyingResults")]),
        "status": item("status", f"{base}/status.json", lambda pages: [
            {"status_id": int(s["statusId"]), "status": s["status"], "count": int(s["count"])}
            for p in pages for s in p["StatusTable"]["Status"]]),
        "laps": item("laps", f"{base}/laps.json", _laps),
        "pit_stops": item("pit_stops", f"{base}/pitstops.json", lambda pages: [
            {"driver_id": s["driverId"], "lap": int(s["lap"]), "stop": int(s["stop"]), "time": s["time"], "duration": s.get("duration")}
            for s in _race_rows(pages, "PitStops")]),
        # Standings before the race = standings after the previous round; none before round 1.
        "standings_before": {
            "drivers": [] if rnd == 1 else item("driver_standings_before", f"{prev}/driverstandings.json", lambda pages: [
                _standing(s, s["Driver"]["driverId"]) for s in _standings(pages, "DriverStandings")]),
            "constructors": [] if rnd == 1 else item("constructor_standings_before", f"{prev}/constructorstandings.json", lambda pages: [
                _standing(s, s["Constructor"]["constructorId"]) for s in _standings(pages, "ConstructorStandings")]),
        },
    }
    return ctx.step("fetch", "bundle", {"season": season, "round": rnd}, lambda: bundle)


def _rows(fetcher: FetchClient, url: str) -> list[dict]:
    """Every page of a Jolpica table, as MRData dicts. Past round data is cached forever."""
    pages, offset = [], 0
    while True:
        data = fetcher.get_json(f"{url}?limit={PAGE}&offset={offset}")["MRData"]
        pages.append(data)
        offset += PAGE
        if offset >= int(data["total"]):
            return pages


def _race_rows(pages, key):
    return [row for p in pages for race in p["RaceTable"]["Races"] for row in race.get(key, [])]


def _standings(pages, key):
    return [row for p in pages for table in p["StandingsTable"]["StandingsLists"] for row in table[key]]


def _laps(pages) -> list[dict]:
    # Pages split mid-lap, so merge timings by lap number.
    laps: dict[int, list] = {}
    for lap in _race_rows(pages, "Laps"):
        laps.setdefault(int(lap["number"]), []).extend(
            {"driver_id": t["driverId"], "position": int(t["position"]), "time": t["time"]} for t in lap["Timings"])
    return [{"lap": n, "timings": t} for n, t in sorted(laps.items())]


def _result(r: dict) -> dict:
    fastest = r.get("FastestLap", {})
    return {
        "driver_id": r["Driver"]["driverId"],
        "code": r["Driver"].get("code"),
        "name": f"{r['Driver']['givenName']} {r['Driver']['familyName']}",
        "constructor_id": r["Constructor"]["constructorId"],
        "number": r.get("number"),
        "grid": int(r["grid"]),  # 0 = pit lane start
        "position": int(r["position"]),
        "position_text": r["positionText"],
        "points": float(r["points"]),
        "laps": int(r["laps"]),
        "status": r["status"],
        "time_millis": int(r["Time"]["millis"]) if "Time" in r else None,
        "fastest_lap_rank": int(fastest["rank"]) if "rank" in fastest else None,
        "fastest_lap": int(fastest["lap"]) if "lap" in fastest else None,
        "fastest_lap_time": fastest.get("Time", {}).get("time"),
    }


def _quali(r: dict) -> dict:
    return {"driver_id": r["Driver"]["driverId"], "position": int(r["position"]), "q1": r.get("Q1"), "q2": r.get("Q2"), "q3": r.get("Q3")}


def _standing(s: dict, subject_id: str) -> dict:
    position = s.get("position")  # absent for unclassified entries
    return {"id": subject_id, "position": int(position) if position else None, "points": float(s["points"]), "wins": int(s["wins"])}
