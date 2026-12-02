"""OpenF1 (2023+): timing fallback for FastF1, plus team radio and intervals.

Sessions are normalised to the same shape the FastF1 adapter returns (see fastf1_adapter.session).
"""

from datetime import date

import httpx

from f1pipeline.fetch import FetchClient

BASE = "https://api.openf1.org/v1"
NAMES = {"R": ("Race",), "FP1": ("Practice 1",), "FP2": ("Practice 2",), "FP3": ("Practice 3",), "Q": ("Qualifying",),
         "S": ("Sprint",), "SQ": ("Sprint Shootout", "Sprint Qualifying")}


def _get(fetcher: FetchClient, url: str, tag):
    try:
        return fetcher.get_json(url, tag=tag)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:  # OpenF1 answers "No results found" with 404
            return []
        raise


def session_key(fetcher: FetchClient, season: int, race_date: str, name: str, tag) -> int | None:
    """The session of that name in the race weekend (the 4 days up to race day)."""
    race_day = date.fromisoformat(race_date)
    for s in _get(fetcher, f"{BASE}/sessions?year={season}", tag):  # tagged per round: "Refresh data" re-reads the weekend
        if s["session_name"] in NAMES[name] and 0 <= (race_day - date.fromisoformat(s["date_start"][:10])).days <= 4:
            return s["session_key"]
    return None


def session(fetcher: FetchClient, season: int, race_date: str, name: str, tag) -> dict | None:
    key = session_key(fetcher, season, race_date, name, tag)
    if key is None:
        return None
    q = lambda endpoint: _get(fetcher, f"{BASE}/{endpoint}?session_key={key}", tag)
    laps = q("laps")
    if not laps:
        return None
    stints = q("stints")

    def stint(n, lap):
        return next((s for s in stints if s["driver_number"] == n and s["lap_start"] <= lap <= (s.get("lap_end") or lap)), {})

    def lap_row(l):
        st = stint(l["driver_number"], l["lap_number"])
        life = st.get("tyre_age_at_start")
        return {
            "driver_number": str(l["driver_number"]), "lap": l["lap_number"], "lap_time": l.get("lap_duration"),
            "sector1": l.get("duration_sector_1"), "sector2": l.get("duration_sector_2"), "sector3": l.get("duration_sector_3"),
            "speed_i1": l.get("i1_speed"), "speed_i2": l.get("i2_speed"), "speed_fl": None, "speed_st": l.get("st_speed"),
            "compound": st.get("compound"), "stint": st.get("stint_number"),
            "tyre_life": None if life is None else life + l["lap_number"] - st["lap_start"],
            "pit_out_lap": bool(l.get("is_pit_out_lap")), "pit_in_time": None, "pit_out_time": None,
            "position": None, "track_status": None,
        }

    return {
        "laps": [lap_row(l) for l in laps],
        "results": [],  # shortcut: OpenF1's session_result isn't read; sprint qualifying order comes only from FastF1
        "track_status": [],  # OpenF1 has no track status feed; flags are in race_control
        "weather": [{"time": w["date"], "air_temp": w.get("air_temperature"), "track_temp": w.get("track_temperature"),
                     "humidity": w.get("humidity"), "pressure": w.get("pressure"), "rainfall": w.get("rainfall"),
                     "wind_speed": w.get("wind_speed"), "wind_direction": w.get("wind_direction")} for w in q("weather")],
        "race_control": [{"time": m["date"], "lap": m.get("lap_number"), "category": m.get("category"), "flag": m.get("flag"),
                          "message": m.get("message"), "driver_number": None if m.get("driver_number") is None else str(m["driver_number"])}
                         for m in q("race_control")],
    }


def race_table(fetcher: FetchClient, season: int, race_date: str, endpoint: str, tag) -> list | None:
    """Raw OpenF1 rows of the race session: team_radio {date, driver_number, recording_url}, intervals {date, driver_number, gap_to_leader, interval}."""
    key = session_key(fetcher, season, race_date, "R", tag)
    return None if key is None else _get(fetcher, f"{BASE}/{endpoint}?session_key={key}", tag)
