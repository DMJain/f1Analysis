"""Fake FastF1 adapter: serves recorded sessions and Jolpica-interface tables, never touches the network.

Same interface as f1pipeline.fastf1_adapter.FastF1: session(), ergast(), clear().
"""

import httpx


class FakeFastF1:
    def __init__(self):
        self.sessions: dict[tuple, dict] = {}  # (season, round, "R"|"FP1"..) -> normalised session
        self.tables: dict[tuple, list] = {}  # (table, season, round) -> raw Jolpica rows
        self.calls: list[tuple] = []
        self.cleared: list[tuple] = []
        self.offline = False

    def _call(self, *key):
        self.calls.append(key)
        if self.offline:
            raise httpx.ConnectError("fake fastf1: offline")

    def session(self, season: int, rnd: int, name: str) -> dict | None:
        self._call("session", season, rnd, name)
        return self.sessions.get((season, rnd, name))

    def ergast(self, table: str, season: int, rnd: int) -> list | None:
        self._call("ergast", table, season, rnd)
        return self.tables.get((table, season, rnd))

    def clear(self, season: int, rnd: int, race_date: str) -> None:
        self.cleared.append((season, rnd))
