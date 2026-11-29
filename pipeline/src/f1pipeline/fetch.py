"""Shared fetch client: disk cache first, per-host rate limits, retries, generic user agent.

Every outside HTTP request goes through FetchClient.get_json.
"""

import hashlib
import json
import os
import shutil
from collections import deque
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

import httpx

USER_AGENT = "f1-analysis/0.1"
# host -> [(max requests, window seconds)]
RATE_LIMITS = {"api.jolpi.ca": [(2, 1.0), (400, 3600.0)], "api.openf1.org": [(2, 1.0)]}
BACKOFF = (2, 4, 8, 16, 32)  # waits before each of the 5 retries


class FetchClient:
    def __init__(self, cache_dir: Path, transport: httpx.BaseTransport | None, clock: Callable[[], float], sleep: Callable[[float], None]):
        self.cache_dir = cache_dir
        self.clock = clock
        self.sleep = sleep
        self.http = httpx.Client(transport=transport, headers={"User-Agent": USER_AGENT}, timeout=30)
        # shortcut: request history lives in memory, so a restart forgets the hourly count; persist it (fetch log) if restarts get frequent
        self.history: dict[str, deque[float]] = {}
        self.blocked_until: dict[str, float] = {}  # host -> time a 429 told us to wait until

    def path(self, url: str, tag: str | None = None) -> Path:
        """Cache file for url. Tagged entries (tag = "season/round") live in their own folder so one round can be refreshed."""
        return (self.cache_dir / tag if tag else self.cache_dir) / f"{hashlib.sha256(url.encode()).hexdigest()}.json"

    def clear(self, tag: str) -> None:
        shutil.rmtree(self.cache_dir / tag, ignore_errors=True)

    def get_json(self, url: str, max_age: float | None = None, tag: str | None = None):
        """Cached JSON for url. max_age=None caches forever; otherwise re-fetch once the entry is older.

        Network errors, 5xx and 429 are retried with BACKOFF waits; the last failure is raised
        (httpx.TransportError for the network, httpx.HTTPStatusError otherwise, including 404).
        """
        path = self.path(url, tag)
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
            if max_age is None or self.clock() - entry["fetched_at"] < max_age:
                return json.loads(entry["body"])
        except (OSError, ValueError, KeyError):
            pass  # missing or unreadable entry: fetch again
        host = urlsplit(url).hostname or ""
        for wait in (*BACKOFF, None):
            self._wait_turn(host)
            try:
                res = self.http.get(url)
            except httpx.TransportError:
                if wait is None:
                    raise
                self.sleep(wait)
                continue
            if res.status_code != 429 and res.status_code < 500:
                break
            if wait is None:
                res.raise_for_status()
            wait = max(wait, _seconds(res.headers.get("Retry-After")))
            self.blocked_until[host] = self.clock() + wait  # every call to this host waits, not just this URL
            self.sleep(wait)
        res.raise_for_status()  # other 4xx (404 = no such data) are not retried
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"url": url, "fetched_at": self.clock(), "body": res.text}), encoding="utf-8")
        os.replace(tmp, path)  # a crash mid-write leaves only the .tmp, never a half-written entry
        return json.loads(res.text)

    def _wait_turn(self, host: str) -> None:
        if (blocked := self.blocked_until.get(host, 0) - self.clock()) > 0:
            self.sleep(blocked)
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


def _seconds(retry_after: str | None) -> float:
    # shortcut: only the delta-seconds form of Retry-After is read; an HTTP-date falls back to the backoff wait
    try:
        return float(retry_after) if retry_after else 0.0
    except ValueError:
        return 0.0
