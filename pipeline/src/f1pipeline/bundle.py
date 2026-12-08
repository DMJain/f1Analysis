"""Workflow step 1, fetch: every item of a round through its fallback chain, normalised into the round bundle.

The round bundle is the only input later steps read. Chains (spec: Data layer):
  results, qualifying, status, standings: Jolpica -> FastF1's Jolpica interface -> research
  laps: Jolpica -> FastF1 (2018+);  pit stops: Jolpica (2011+) -> FastF1 (2018+) -> research
  timing per session (race, practice, qualifying, sprint and sprint qualifying: laps with tyres, sectors, speed traps; track status, weather, race control): FastF1 (2018+) -> OpenF1 (2023+) -> research
  team radio, intervals: OpenF1 (2023+) -> research
"""


import yaml

from f1pipeline import milestones, openf1, storage
from f1pipeline.calendar import JOLPICA
from f1pipeline.fetch import FetchClient
from f1pipeline.sources import first_source

PAGE = 100  # Jolpica's maximum page size
SESSIONS = ("R", "FP1", "FP2", "FP3", "Q")


def timing_sessions(season: int, sprint) -> dict:
    """Timing sessions to fetch: {bundle key: FastF1 identifier}. S = the sprint, SQ = sprint qualifying (the 2023 shootout).

    shortcut: FastF1 names the 2021 sprint "Sprint Qualifying" (identifier SQ); if FastF1 resolves it differently the sprint
    timing comes back None and the sprint keeps its Jolpica classification unchecked against the track."""
    out = {s: s for s in SESSIONS}
    if sprint:
        out["S"] = "SQ" if season == 2021 else "S"
        if season >= 2023:
            out["SQ"] = "SS" if season == 2023 else "SQ"
    return out
# Regulation changes that move overtaking (framework §1 era/regs: DRS 2011, hybrid 2014, wider cars 2017, ground effect 2022, 2026 rules)
ERA_STARTS = (2010, 2011, 2014, 2017, 2022, 2026)
CORE = ("results", "qualifying", "status", "laps", "pit_stops", "timing_R")  # a gap here lowers confidence
KEY = ("results", "qualifying", "laps")  # unknown here: thin


def fetch(ctx, fetcher: FetchClient, fastf1) -> dict:
    """Each item is saved as its own step output (subject = item), so a resume restarts at the exact item."""
    season, rnd = ctx.season, ctx.round
    with storage.connect(ctx.config.db_path) as conn:
        info = dict(conn.execute("SELECT * FROM rounds WHERE season = ? AND round = ?", (season, rnd)).fetchone())
    tag = f"{season}/{rnd}"
    log: dict[str, dict] = {}

    def item(name, chain):
        out = ctx.step("fetch", name, {"chain": [n for n, _ in chain]}, lambda: first_source(chain))
        log[name] = {"source": out["source"], "tried": out["tried"]}
        return out["rows"]

    def jolpica_or_fastf1(name, path, table, table_round, parse, wrap):
        return item(name, [
            ("jolpica", lambda: parse(_rows(fetcher, f"{JOLPICA}/{path}", tag))),
            ("fastf1", lambda: (rows := fastf1.ergast(table, season, table_round)) and parse([wrap(rows)])),
        ])

    races = lambda rows: {"RaceTable": {"Races": rows}}
    standings = lambda rows: {"StandingsTable": {"StandingsLists": rows}}
    results = jolpica_or_fastf1("results", f"{season}/{rnd}/results.json", "results", rnd, _results, races)
    bundle = {
        "season": season,
        "round": rnd,
        "results": results,
        "grid": None if results is None else sorted(
            ({"driver_id": r["driver_id"], "grid": r["grid"]} for r in results), key=lambda g: (g["grid"] == 0, g["grid"])),
        "qualifying": jolpica_or_fastf1("qualifying", f"{season}/{rnd}/qualifying.json", "qualifying", rnd,
                                        lambda pages: [_quali(r) for r in _race_rows(pages, "QualifyingResults")], races),
        "status": jolpica_or_fastf1("status", f"{season}/{rnd}/status.json", "status", rnd, lambda pages: [
            {"status_id": int(s["statusId"]), "status": s["status"], "count": int(s["count"])}
            for p in pages for s in p["StatusTable"]["Status"]], lambda rows: {"StatusTable": {"Status": rows}}),
        # [] = not a sprint weekend; None = a sprint weekend whose results are unknown
        "sprint": jolpica_or_fastf1("sprint", f"{season}/{rnd}/sprint.json", "sprint", rnd,
                                    lambda pages: [_result(r) for r in _race_rows(pages, "SprintResults")], races) if info["sprint"] else [],
    }
    # Standings before the race = standings after the previous round; none before round 1.
    bundle["standings_before"] = {"drivers": [], "constructors": []} if rnd == 1 else {
        "drivers": jolpica_or_fastf1("driver_standings_before", f"{season}/{rnd - 1}/driverstandings.json", "driverstandings", rnd - 1,
                                     lambda pages: [_standing(s, s["Driver"]["driverId"]) for s in _standings(pages, "DriverStandings")], standings),
        "constructors": jolpica_or_fastf1("constructor_standings_before", f"{season}/{rnd - 1}/constructorstandings.json", "constructorstandings", rnd - 1,
                                          lambda pages: [_standing(s, s["Constructor"]["constructorId"]) for s in _standings(pages, "ConstructorStandings")], standings),
    }

    timing = {}
    for s, name in timing_sessions(season, info["sprint"]).items():
        chain = []
        if season >= 2018:
            chain.append(("fastf1", lambda name=name: fastf1.session(season, rnd, name)))
        if season >= 2023:
            chain.append(("openf1", lambda s=s: openf1.session(fetcher, season, info["date"], s, tag)))
        timing[s] = item(f"timing_{s}", chain)
    bundle["timing"] = timing
    race_from_fastf1 = timing["R"] if log["timing_R"]["source"] == "fastf1" else None

    laps_chain = [("jolpica", lambda: _laps(_rows(fetcher, f"{JOLPICA}/{season}/{rnd}/laps.json", tag)))]
    pit_chain = [("jolpica", lambda: _pit_stops(_rows(fetcher, f"{JOLPICA}/{season}/{rnd}/pitstops.json", tag)))] if season >= 2011 else []
    if season >= 2018:
        laps_chain.append(("fastf1", lambda: _laps_from_timing(race_from_fastf1, results)))
        pit_chain.append(("fastf1", lambda: _pits_from_timing(race_from_fastf1, results)))
    bundle["laps"] = item("laps", laps_chain)
    bundle["pit_stops"] = item("pit_stops", pit_chain)
    for name in ("team_radio", "intervals"):
        bundle[name] = item(name, [("openf1", lambda name=name: openf1.race_table(fetcher, season, info["date"], name, tag))] if season >= 2023 else [])

    bundle["history"] = _history(ctx, fetcher, info)
    bundle["history"]["milestones"] = _milestones(ctx, fetcher, info, results, bundle["standings_before"], bundle["history"]["last_5"])
    bundle["unknown"] = [name for name, entry in log.items() if entry["source"] == "research"]
    bundle["fetch_log"] = log
    bundle["data_confidence"] = confidence(season, bundle["unknown"], log["timing_R"]["source"])
    out = ctx.step("fetch", "bundle", {"season": season, "round": rnd}, lambda: bundle)
    if ctx.run_id is not None:
        with storage.connect(ctx.config.db_path) as conn:
            conn.execute("UPDATE runs SET data_confidence = ? WHERE id = ?", (out["data_confidence"], ctx.run_id))
    return out


class _Direct:
    """A fetch outside any run: nothing saved as steps."""

    run_id = None

    def __init__(self, config, season, rnd):
        self.config, self.season, self.round = config, season, rnd

    def step(self, step, subject, inputs, call):
        return call()


def refresh(config, fetcher: FetchClient, fastf1, season: int, rnd: int) -> dict:
    """"Refresh data": drop only this round's cache entries (ours and FastF1's), then fetch them again."""
    with storage.connect(config.db_path) as conn:
        row = conn.execute("SELECT date FROM rounds WHERE season = ? AND round = ?", (season, rnd)).fetchone()
    if row is None:
        raise LookupError(f"no round {season}/{rnd} in the calendar")
    fetcher.clear(f"{season}/{rnd}")
    fastf1.clear(season, rnd, row["date"])
    return fetch(_Direct(config, season, rnd), fetcher, fastf1)


def confidence(season: int, unknown: list[str], race_timing_source: str) -> str:
    """Spec: full = 2018+ with FastF1 loaded; partial = 2011-2017 or gaps; thin = 2010 or key items unknown."""
    if season <= 2010 or set(unknown) & set(KEY):
        return "thin"
    if season >= 2018 and race_timing_source == "fastf1" and not set(unknown) & set(CORE):
        return "full"
    return "partial"


def _history(ctx, fetcher: FetchClient, info: dict) -> dict:
    """Only the history this round needs, each piece cached (and saved as a step, so resume skips it)."""
    season, rnd = ctx.season, ctx.round
    get = lambda path, s, r: _rows(fetcher, f"{JOLPICA}/{s}/{r}/{path}", f"{s}/{r}")

    def piece(subject, call):
        return ctx.step("fetch", f"history_{subject}", {"subject": subject}, call)

    era = max(y for y in ERA_STARTS if y <= season)
    circuit = []
    for s in range(era, season):  # past races at this circuit in this era (track difficulty)
        circuit += piece(f"circuit_{info['circuit_id']}_{s}", lambda s=s: [
            {"season": s, "round": int(race["round"]), "results": [_result(r) for r in race["Results"]],
             "laps": _laps(get("laps.json", s, int(race["round"])))}
            for p in _rows(fetcher, f"{JOLPICA}/{s}/circuits/{info['circuit_id']}/results.json", None)
            for race in p["RaceTable"]["Races"]])
    # This season's earlier rounds (pit median). None = no pit data for that round (2010).
    pits = [{"round": r, "pit_stops": piece(f"pit_stops_{season}_{r}", lambda r=r: _pit_stops(get("pitstops.json", season, r)) if season >= 2011 else []) or None}
            for r in range(1, rnd)]
    # The last 5 races (pre-race form), reaching into the previous season when needed.
    before = [(season, r) for r in range(rnd - 1, 0, -1)][:5]
    if len(before) < 5:
        previous = fetcher.get_json(f"{JOLPICA}/{season - 1}.json?limit=100")["MRData"]["RaceTable"]["Races"]
        before += [(season - 1, int(r["round"])) for r in reversed(previous)][: 5 - len(before)]
    last_5 = [{"season": s, "round": r, "results": piece(f"results_{s}_{r}", lambda s=s, r=r: _results(get("results.json", s, r))) or None}
              for s, r in before]
    return {"circuit": circuit, "season_pit_stops": pits, "last_5": last_5}


# Sprint points for P1 and P2 by season (not in framework.yaml: §11 lists only the race points system)
SPRINT_TOP2 = {2021: (3, 2)}
SPRINT_TOP2_FROM_2022 = (8, 7)


def still_to_win(conn, numbers: dict, season: int, rnd: int) -> dict:
    """The most points a driver and a constructor could still score in the season, before and after this round."""
    ps = numbers["points_system"]
    fl_from, fl_to = ps["fastest_lap_point_seasons"]
    first, second = ps["race_points"][:2]
    doubled = set(ps["double_points_rounds"])

    def most(r, sprint):
        k = 2 if f"{season}-{r}" in doubled else 1
        fl = 1 if fl_from <= season <= fl_to else 0
        sp = (SPRINT_TOP2.get(season) or (SPRINT_TOP2_FROM_2022 if season >= 2022 else (0, 0))) if sprint else (0, 0)
        return {"driver": k * (first + fl) + sp[0], "constructor": k * (first + second + fl) + sp[0] + sp[1]}

    rounds = [(r["round"], r["sprint"]) for r in conn.execute("SELECT round, sprint FROM rounds WHERE season = ?", (season,))]
    left = lambda after: {k: sum(most(r, sp)[k] for r, sp in rounds if r > after) for k in ("driver", "constructor")}
    return {"before": left(rnd - 1), "after": left(rnd)}


def _milestones(ctx, fetcher: FetchClient, info: dict, results, standings_before, last_5) -> dict:
    """The round's milestone history (milestones.gather), as a step. Jolpica down: no milestones and a note, never a failed run."""
    def call():
        if not results:
            return {"error": "no results"}
        if not getattr(ctx.config, "milestones", True):
            return None  # switched off: no milestone facts and no note
        try:
            with storage.connect(ctx.config.db_path) as conn:
                numbers = yaml.safe_load(ctx.config.numbers_path.read_text(encoding="utf-8"))
                left = still_to_win(conn, numbers, ctx.season, ctx.round)
            previous = next((x for x in last_5 if x["results"]), None)
            return milestones.gather(fetcher, ctx.season, ctx.round, results, previous, standings_before, left)
        except Exception as exc:  # noqa: BLE001 (any fetch or shape failure: the round goes on without milestones)
            return {"error": f"{type(exc).__name__}: {exc}"}
    return ctx.step("fetch", "history_milestones", {"subject": "milestones"}, call)


def _rows(fetcher: FetchClient, url: str, tag) -> list[dict]:
    """Every page of a Jolpica table, as MRData dicts, joined in order."""
    pages, offset = [], 0
    while True:
        data = fetcher.get_json(f"{url}?limit={PAGE}&offset={offset}", tag=tag)["MRData"]
        pages.append(data)
        offset += PAGE
        if offset >= int(data["total"]):
            return pages


def _race_rows(pages, key):
    return [row for p in pages for race in p["RaceTable"]["Races"] for row in race.get(key, [])]


def _standings(pages, key):
    return [row for p in pages for table in p["StandingsTable"]["StandingsLists"] for row in table[key]]


def _results(pages):
    return [_result(r) for r in _race_rows(pages, "Results")]


def _pit_stops(pages):
    return [{"driver_id": s["driverId"], "lap": int(s["lap"]), "stop": int(s["stop"]), "time": s["time"], "duration": s.get("duration")}
            for s in _race_rows(pages, "PitStops")]


def _laps(pages) -> list[dict]:
    # Pages split mid-lap, so merge timings by lap number.
    laps: dict[int, list] = {}
    for lap in _race_rows(pages, "Laps"):
        laps.setdefault(int(lap["number"]), []).extend(
            {"driver_id": t["driverId"], "position": int(t["position"]), "time": t["time"]}
            for t in lap["Timings"] if "position" in t)  # Jolpica sometimes omits it (2010 Monaco lap 58); same as the FastF1 path
    return [{"lap": n, "timings": t} for n, t in sorted(laps.items())]


def _driver_ids(results) -> dict:
    return {r["number"]: r["driver_id"] for r in results or []}


def _laps_from_timing(session, results) -> list[dict] | None:
    """FastF1 race laps in the Jolpica laps shape (time as m:ss.sss)."""
    if not session:
        return None
    ids, laps = _driver_ids(results), {}
    for l in session["laps"]:
        if l["position"] is not None:
            t = l["lap_time"]
            laps.setdefault(l["lap"], []).append({"driver_id": ids.get(l["driver_number"], l["driver_number"]), "position": l["position"],
                                                  "time": None if t is None else f"{int(t // 60)}:{t % 60:06.3f}"})
    return [{"lap": n, "timings": sorted(t, key=lambda x: x["position"])} for n, t in sorted(laps.items())]


def _pits_from_timing(session, results) -> list[dict] | None:
    """Pit-lane time from FastF1: pit-in on lap n to pit-out on lap n+1 (same meaning as Jolpica's duration)."""
    if not session:
        return None
    ids, stops = _driver_ids(results), []
    by_lap = {(l["driver_number"], l["lap"]): l for l in session["laps"]}
    for (n, lap), l in sorted(by_lap.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        out = by_lap.get((n, lap + 1), {}).get("pit_out_time")
        if l["pit_in_time"] is not None and out is not None:
            count = sum(1 for s in stops if s["driver_number"] == n) + 1
            stops.append({"driver_number": n, "driver_id": ids.get(n, n), "lap": lap, "stop": count, "time": None,
                          "duration": f"{out - l['pit_in_time']:.3f}"})
    for s in stops:
        del s["driver_number"]
    return stops


def _result(r: dict) -> dict:
    fastest = r.get("FastestLap", {})
    return {
        "driver_id": r["Driver"]["driverId"],
        "code": r["Driver"].get("code"),
        "name": f"{r['Driver']['givenName']} {r['Driver']['familyName']}",
        "nationality": r["Driver"].get("nationality"),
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
    return {"driver_id": r["Driver"]["driverId"], "constructor_id": r.get("Constructor", {}).get("constructorId"), "position": int(r["position"]), "q1": r.get("Q1"), "q2": r.get("Q2"), "q3": r.get("Q3")}


def _standing(s: dict, subject_id: str) -> dict:
    position = s.get("position")  # absent for unclassified entries
    return {"id": subject_id, "position": int(position) if position else None, "points": float(s["points"]), "wins": int(s["wins"])}
