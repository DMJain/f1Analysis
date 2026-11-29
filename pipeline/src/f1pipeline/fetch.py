"""Shared fetch client: disk cache first, per-host rate limits, generic user agent.

Every outside HTTP request goes through FetchClient.get_json.
"""

import hashlib
import json
from collections import deque
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

import httpx

USER_AGENT = "f1-analysis/0.1"
# host -> [(max requests, window seconds)]
RATE_LIMITS = {"api.jolpi.ca": [(2, 1.0), (400, 3600.0)]}


class FetchClient:
    def __init__(self, cache_dir: Path, transport: httpx.BaseTransport | None, clock: Callable[[], float], sleep: Callable[[float], None]):
        self.cache_dir = cache_dir
        self.clock = clock
        self.sleep = sleep
        self.http = httpx.Client(transport=transport, headers={"User-Agent": USER_AGENT}, timeout=30)
        # shortcut: request history lives in memory, so a restart forgets the hourly count; persist it (fetch log) if restarts get frequent
        self.history: dict[str, deque[float]] = {}

    def get_json(self, url: str, max_age: float | None = None):
        """Cached JSON for url. max_age=None caches forever; otherwise re-fetch once the entry is older."""
        path = self.cache_dir / f"{hashlib.sha256(url.encode()).hexdigest()}.json"
        if path.exists():
            entry = json.loads(path.read_text(encoding="utf-8"))
            if max_age is None or self.clock() - entry["fetched_at"] < max_age:
                return json.loads(entry["body"])
        self._wait_turn(urlsplit(url).hostname or "")
        res = self.http.get(url)
        res.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"url": url, "fetched_at": self.clock(), "body": res.text}), encoding="utf-8")
        return json.loads(res.text)

    def _wait_turn(self, host: str) -> None:
        limits = RATE_LIMITS.get(host)
        if not limits:
            return
        seen = self.history.setdefault(host, deque())
        for count, window in limits:
            recent = [t for t in seen if self.clock() - t < window]
            if len(recent) >= count:
                self.sleep(recent[-count] + window - self.clock())
        seen.append(self.clock())
        while seen and self.clock() - seen[0] >= max(w for _, w in limits):
            seen.popleft()
