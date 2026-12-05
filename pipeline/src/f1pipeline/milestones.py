"""A round's milestones, settled by code from Jolpica's history instead of left to research: F1 debuts, returns, team
changes, new teams, a winner's career and team wins, a team's wins and one-twos and how long since the last, and a title
decided at this round.

`gather` fetches the little history they need (cached for good: nothing before the round changes; a few calls a round, a
season's first round with many moves about 40); `statements` turns it into plain statements the data sheet carries as
`milestone` facts, so every stage, and the number check, can cite them.
"""

from f1pipeline.calendar import JOLPICA


def ordinal(n: int) -> str:
    return f"{n}th" if 10 <= n % 100 <= 20 else f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def _pages(fetcher, path: str) -> list[dict]:
    from f1pipeline.bundle import _rows  # here: bundle imports this module
    return _rows(fetcher, f"{JOLPICA}/{path}", None)


def _row(race: dict) -> dict:
    r = race["Results"][0]
    return {"season": int(race["season"]), "round": int(race["round"]), "race": race["raceName"],
            "team": r["Constructor"]["constructorId"], "team_name": r["Constructor"]["name"]}


def _key(x: dict) -> tuple:
    return (x["season"], x["round"])


def last_before(fetcher, of: str, season: int, rnd: int) -> dict | None:
    """The last race before (season, rnd) for a filter like "drivers/alonso", "drivers/alonso/constructors/ferrari" or
    "constructors/mercedes": its seasons first (one page), then only the latest season's results."""
    seasons = sorted({int(s["season"]) for p in _pages(fetcher, f"{of}/seasons.json") for s in p["SeasonTable"]["Seasons"]})
    for y in reversed([y for y in seasons if y <= season]):
        rows = [_row(race) for p in _pages(fetcher, f"{y}/{of}/results.json") for race in p["RaceTable"]["Races"]]
        if rows := [r for r in rows if _key(r) < (season, rnd)]:
            return max(rows, key=_key)
    return None


def _wins(fetcher, of: str, position: int = 1) -> list[dict]:
    return [_row(race) for p in _pages(fetcher, f"{of}/results/{position}.json") for race in p["RaceTable"]["Races"]]


def _standings(fetcher, season: int, rnd: int, kind: str) -> list[dict]:
    key, sub = ("DriverStandings", "Driver") if kind == "driver" else ("ConstructorStandings", "Constructor")
    return [{"id": s[sub][f"{sub.lower()}Id"], "points": float(s["points"])} for p in _pages(fetcher, f"{season}/{rnd}/{kind}standings.json")
            for t in p["StandingsTable"]["StandingsLists"] for s in t[key]]


def _titles_before(fetcher, who: str, season: int) -> int:
    """A driver's titles before this season: the final standings of every earlier season they raced (Jolpica's standings
    need a season). Asked only when a title is decided, so rare."""
    seasons = [int(s["season"]) for p in _pages(fetcher, f"drivers/{who}/seasons.json") for s in p["SeasonTable"]["Seasons"]]
    won = 0
    for y in (y for y in seasons if y < season):
        top = [s for p in _pages(fetcher, f"{y}/driverstandings.json") for t in p["StandingsTable"]["StandingsLists"] for s in t["DriverStandings"]]
        won += bool(top) and top[0]["Driver"]["driverId"] == who
    return won


def gather(fetcher, season: int, rnd: int, results: list[dict], previous: dict | None, standings_before: dict | None,
           still_to_win: dict | None) -> dict:
    """previous: {season, round, results} of the race before this one (a round 1's: the previous season's last).
    standings_before: {drivers, constructors} [{id, points}] before this round ([] in round 1).
    still_to_win: {before: {driver, constructor}, after: {driver, constructor}}, the most points left in the season before
    and after this round (from the calendar); None skips the title check."""
    prev = (previous or {}).get("results") or []
    prev_team = {r["driver_id"]: r["constructor_id"] for r in prev}
    by_pos = {r["position"]: r for r in results}
    winner, second = by_pos.get(1), by_pos.get(2)
    out = {"season": season, "round": rnd, "previous": {"season": (previous or {}).get("season"), "round": (previous or {}).get("round"), "teams": prev_team},
           "careers": {}, "champions": {}, "spells": {}, "teams_back": {}, "winner_spell": None, "driver_wins": [], "team_wins": [], "team_seconds": [], "titles": []}
    if not prev:  # no earlier race known: nothing to compare with
        return out
    for r in results:
        d, team = r["driver_id"], r["constructor_id"]
        if d not in prev_team:  # a debut or a return: the driver's last race before, if any
            out["careers"][d] = last_before(fetcher, f"drivers/{d}", season, rnd)
            # a returning champion: only a past winner can be one, so most returns cost one call
            if out["careers"][d] and _wins(fetcher, f"drivers/{d}") and (titles := _titles_before(fetcher, d, season)):
                out["champions"][d] = titles
        elif prev_team[d] != team:  # a team change: a return to an old team?
            out["spells"][d] = last_before(fetcher, f"drivers/{d}/constructors/{team}", season, rnd)
    for team in dict.fromkeys(r["constructor_id"] for r in results):
        if team not in prev_team.values():
            out["teams_back"][team] = last_before(fetcher, f"constructors/{team}", season, rnd)
    if winner:
        d, team = winner["driver_id"], winner["constructor_id"]
        if d in out["spells"]:
            out["winner_spell"] = out["spells"][d]
        elif d in out["careers"]:
            out["winner_spell"] = last_before(fetcher, f"drivers/{d}/constructors/{team}", season, rnd)
        else:  # same team as the race before
            out["winner_spell"] = {"team": team}
        out["driver_wins"] = _wins(fetcher, f"drivers/{d}")
        out["team_wins"] = _wins(fetcher, f"constructors/{team}")
        if second and second["constructor_id"] == team:
            out["team_seconds"] = _wins(fetcher, f"constructors/{team}", 2)
    if still_to_win:
        for kind, key in (("driver", "drivers"), ("constructor", "constructors")):
            after = sorted(_standings(fetcher, season, rnd, kind), key=lambda s: -s["points"])
            before = sorted((standings_before or {}).get(key) or [], key=lambda s: -s["points"])
            margin = lambda t: t[0]["points"] - t[1]["points"]
            decided_now = len(after) > 1 and margin(after) > still_to_win["after"][kind]
            decided_before = len(before) > 1 and margin(before) > still_to_win["before"][kind]
            if decided_now and not decided_before:
                count = _titles_before(fetcher, after[0]["id"], season) + 1 if kind == "driver" else None  # shortcut: no count for a constructor (one call per season since 1958)
                out["titles"].append({"kind": kind, "id": after[0]["id"], "count": count})
    return out


def _name(team: str) -> str:
    return team.replace("_", " ").title().replace("Bmw", "BMW").replace("Hrt", "HRT").replace("Mclaren", "McLaren")


def _s(name: str) -> str:
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def statements(h: dict, results: list[dict]) -> list[dict]:
    """[{subject, statement}]: subject a driver id, a team id or "race". Only history before this round counts."""
    here = (h["season"], h["round"])
    at = lambda x: f"the {x['season']} {x['race']}"
    prev = h["previous"]
    if not prev["teams"]:
        return []
    names = {r["driver_id"]: r["name"] for r in results}
    team_name = {r["constructor_id"]: _name(r["constructor_id"]) for r in results}
    for x in h["team_wins"] + h["driver_wins"]:
        team_name[x["team"]] = x["team_name"]
    tn = lambda t: team_name.get(t, _name(t))
    out = []
    for r in results:
        d, team = r["driver_id"], r["constructor_id"]
        if d in h["careers"]:
            last = h["careers"][d]
            if last is None:
                text = f"{names[d]} made an F1 debut, for {tn(team)}."
            elif last["team"] != team:
                text = f"{_s(names[d])} first race since {at(last)}, now for {tn(team)}."
            else:
                text = f"{_s(names[d])} first race since {at(last)}, for {tn(team)} again."
            if titles := h.get("champions", {}).get(d):
                text += f" {names[d]} came back with {titles} world title{'s' if titles > 1 else ''}."
            out.append({"subject": d, "statement": text})
        elif d in h["spells"]:
            last, was = h["spells"][d], tn(prev["teams"][d])
            out.append({"subject": d, "statement": f"{_s(names[d])} first race for {tn(team)}, after {was}." if last is None else
                        f"{names[d]} was back at {tn(team)}, after {was}: a first race for them since {at(last)}."})
    for team, last in h["teams_back"].items():
        out.append({"subject": team, "statement": f"{_s(tn(team))} first F1 race." if last is None else f"{_s(tn(team))} first F1 race since {at(last)}."})
    for t in h["titles"]:
        who = names.get(t["id"], t["id"]) if t["kind"] == "driver" else tn(t["id"])
        which = "" if t["count"] is None else ", a first title" if t["count"] == 1 else f", a {ordinal(t['count'])} title"
        out.append({"subject": "race", "statement": f"{who} won the {h['season']} {'drivers' if t['kind'] == 'driver' else 'constructors'}' title here{which}."})
    winner = next((r for r in results if r["position"] == 1), None)
    if not winner:
        return out
    d, team = winner["driver_id"], winner["constructor_id"]
    wins = [x for x in h["driver_wins"] if _key(x) < here]
    n = len(wins) + 1
    line = f"{_s(names[d])} first F1 win" if n == 1 else f"{_s(names[d])} {ordinal(n)} F1 win"
    if h["winner_spell"] is None:
        line += f", in a first race for {tn(team)}"
    elif n > 1 and not any(x["team"] == team for x in wins):
        line += f", a first for {tn(team)}"
    out.append({"subject": d, "statement": line + "."})
    team_wins = [x for x in h["team_wins"] if _key(x) < here]
    if not team_wins:
        out.append({"subject": team, "statement": f"{_s(tn(team))} first F1 win."})
    else:
        last = max(team_wins, key=_key)
        out.append({"subject": team, "statement": f"{tn(team)} won again, after winning {at(last)}." if _key(last) == (prev["season"], prev["round"])
                    else f"{_s(tn(team))} first win since {at(last)}."})
    second = next((r for r in results if r["position"] == 2), None)
    if second and second["constructor_id"] == team:
        won = {_key(x): x for x in team_wins}
        doubles = [won[_key(x)] for x in h["team_seconds"] if _key(x) in won]
        out.append({"subject": team, "statement": f"{_s(tn(team))} first one-two." if not doubles else
                    f"{_s(tn(team))} first one-two since {at(max(doubles, key=_key))}."})
    return out
