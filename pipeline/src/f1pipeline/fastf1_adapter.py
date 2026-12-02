"""FastF1 behind a small adapter, so tests swap in tests.fakes.FakeFastF1 and never touch the network.

FastF1 keeps its own cache inside the project data folder. Network failures come out as
httpx.TransportError, like every other source, so a lost connection pauses the run.
"""

import shutil
from pathlib import Path

import httpx

LIVETIMING = "https://livetiming.formula1.com/static/"


def _s(td):
    """Timedelta (or NaT) -> seconds."""
    return None if td is None or td != td else td.total_seconds()


def _v(x):
    """NaN -> None, numpy scalars -> plain Python."""
    if x is None or x != x:
        return None
    return x.item() if hasattr(x, "item") else x


class FastF1:
    def __init__(self, cache_dir: Path):
        self.cache_dir = cache_dir
        self._lib = None

    def _fastf1(self):
        if self._lib is None:
            import fastf1  # heavy (pandas); only loaded when a 2018+ round or a fallback needs it

            self.cache_dir.mkdir(parents=True, exist_ok=True)
            fastf1.Cache.enable_cache(str(self.cache_dir))
            self._lib = fastf1
        return self._lib

    def session(self, season: int, rnd: int, name: str) -> dict | None:
        """One session ("R", "Q", "S", "SQ"/"SS", "FP1".."FP3") normalised: classification results, laps (with compounds, stints, sectors, speed traps), track status, weather, race control.

        None = FastF1 has no data for it.
        """
        fastf1 = self._fastf1()
        try:
            s = fastf1.get_session(season, rnd, name)
        except ValueError:
            return None  # no such session, e.g. FP3 on a sprint weekend
        try:
            s.load(laps=True, telemetry=False, weather=True, messages=True)
            laps = s.laps
        except Exception as exc:  # FastF1 logs load failures and leaves the data unloaded
            self._raise_if_offline(exc)
            return None
        if laps.empty:
            self._raise_if_offline(None)
            return None
        return {
            "laps": [{
                "driver_number": str(l.DriverNumber), "lap": int(l.LapNumber), "lap_time": _s(l.LapTime),
                "sector1": _s(l.Sector1Time), "sector2": _s(l.Sector2Time), "sector3": _s(l.Sector3Time),
                "speed_i1": _v(l.SpeedI1), "speed_i2": _v(l.SpeedI2), "speed_fl": _v(l.SpeedFL), "speed_st": _v(l.SpeedST),
                "compound": _v(l.Compound), "stint": _v(l.Stint), "tyre_life": _v(l.TyreLife),
                "pit_out_lap": _s(l.PitOutTime) is not None, "pit_in_time": _s(l.PitInTime), "pit_out_time": _s(l.PitOutTime),
                "position": None if _v(l.Position) is None else int(l.Position), "track_status": _v(l.TrackStatus),
            } for l in laps.itertuples()],
            "results": [{"driver_number": str(r.DriverNumber), "position": None if _v(r.Position) is None else int(r.Position),
                         "status": _v(r.Status), "q1": _s(r.Q1), "q2": _s(r.Q2), "q3": _s(r.Q3)} for r in s.results.itertuples()],
            "track_status": [{"time": _s(t.Time), "status": _v(t.Status), "message": _v(t.Message)} for t in s.track_status.itertuples()],
            "weather": [{"time": _s(w.Time), "air_temp": _v(w.AirTemp), "track_temp": _v(w.TrackTemp), "humidity": _v(w.Humidity),
                         "pressure": _v(w.Pressure), "rainfall": _v(w.Rainfall), "wind_speed": _v(w.WindSpeed),
                         "wind_direction": _v(w.WindDirection)} for w in s.weather_data.itertuples()],
            "race_control": [{"time": str(m.Time), "lap": _v(m.Lap), "category": _v(m.Category), "flag": _v(m.Flag),
                              "message": _v(m.Message), "driver_number": _v(m.RacingNumber)} for m in s.race_control_messages.itertuples()],
        }

    def ergast(self, table: str, season: int, rnd: int) -> list | None:
        """FastF1's Jolpica interface: raw rows in Jolpica's JSON shape (Races / StandingsLists / Status)."""
        import requests
        from fastf1.ergast import Ergast

        self._fastf1()
        e = Ergast(result_type="raw", auto_cast=False)
        get = {"results": e.get_race_results, "sprint": e.get_sprint_results, "qualifying": e.get_qualifying_results, "status": e.get_finishing_status,
               "driverstandings": e.get_driver_standings, "constructorstandings": e.get_constructor_standings}[table]
        try:
            # shortcut: one page of 100 rows, enough for every table we ask it for (laps never go through here)
            rows = list(get(season=season, round=rnd, limit=100))
        except requests.ConnectionError as exc:
            raise httpx.ConnectError(str(exc)) from exc
        return rows or None

    def clear(self, season: int, rnd: int, race_date: str) -> None:
        """Drop the round's FastF1 cache (folders are <season>/<race date>_<event name>)."""
        # shortcut: FastF1's HTTP request cache (fastf1_http_cache.sqlite) is left alone; clear it too if a refresh keeps serving stale data
        for folder in (self.cache_dir / str(season)).glob(f"{race_date}_*"):
            shutil.rmtree(folder, ignore_errors=True)

    def _raise_if_offline(self, exc):
        """FastF1 doesn't tell "no data" from "no network", so check the network before calling it no data."""
        try:
            httpx.head(LIVETIMING, timeout=5)
        except httpx.TransportError as offline:
            raise offline from exc
