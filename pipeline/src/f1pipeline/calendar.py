"""Season calendars from Jolpica, stored as rounds keyed by (season, round)."""

import sqlite3
from datetime import UTC, datetime, timedelta

from f1pipeline.fetch import FetchClient

JOLPICA = "https://api.jolpi.ca/ergast/f1"
FIRST_SEASON = 2010
DAY = 86400.0
# shortcut: a race counts as finished 4 h after its start (covers red flags); use the results feed once ticket 04 fetches it
RACE_DURATION = timedelta(hours=4)


def load_season(fetch: FetchClient, conn: sqlite3.Connection, season: int, now: datetime) -> list[dict]:
    current = season == now.year
    data = fetch.get_json(f"{JOLPICA}/{season}.json?limit=100", max_age=DAY if current else None)
    rows = [_round(race) for race in data["MRData"]["RaceTable"]["Races"]]
    # Upsert so runs keep valid references to their round.
    conn.executemany(
        "INSERT INTO rounds (season, round, name, date, time, circuit_id, circuit_name, locality, country, sprint)"
        " VALUES (:season, :round, :name, :date, :time, :circuit_id, :circuit_name, :locality, :country, :sprint)"
        " ON CONFLICT (season, round) DO UPDATE SET name = excluded.name, date = excluded.date, time = excluded.time,"
        " circuit_id = excluded.circuit_id, circuit_name = excluded.circuit_name, locality = excluded.locality,"
        " country = excluded.country, sprint = excluded.sprint",
        rows,
    )
    # The calendar is stored as Jolpica reports it, so dropped rounds go (2020 rebuild, cancellations), unless a run references them.
    kept = ",".join(str(r["round"]) for r in rows) or "NULL"
    conn.execute(
        f"DELETE FROM rounds WHERE season = ? AND round NOT IN ({kept})"
        " AND NOT EXISTS (SELECT 1 FROM runs WHERE runs.season = rounds.season AND runs.round = rounds.round)",
        (season,),
    )
    return [{**r, "selectable": finished(r, now)} for r in rows]


def _round(race: dict) -> dict:
    season = int(race["season"])
    circuit = race["Circuit"]
    sprint = None
    if "Sprint" in race:
        sprint = "sprint_qualifying" if season <= 2022 else "sprint_shootout"
    return {
        "season": season,
        "round": int(race["round"]),
        "name": race["raceName"],
        "date": race["date"],
        "time": race.get("time"),
        "circuit_id": circuit["circuitId"],
        "circuit_name": circuit["circuitName"],
        "locality": circuit["Location"]["locality"],
        "country": circuit["Location"]["country"],
        "sprint": sprint,
    }


def finished(r: dict, now: datetime) -> bool:
    start = datetime.fromisoformat(f"{r['date']}T{(r['time'] or '23:59:59Z').replace('Z', '+00:00')}")
    if start.tzinfo is None:
        start = start.replace(tzinfo=UTC)
    return now >= start + RACE_DURATION
