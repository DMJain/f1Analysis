"""Fake network transport: serves recorded responses and injects failures.

Pass it to any httpx client: httpx.Client(transport=FakeTransport({...})).
Works for sync and async clients.
"""

import json

import httpx
import pytest


class FakeTransport(httpx.MockTransport):
    def __init__(self, routes: dict | None = None):
        super().__init__(self._handle)
        self.routes: dict = dict(routes or {})  # full URL (with query) -> body or httpx.Response
        self.failures: dict[str, list] = {}
        self.requests: list[str] = []  # every URL requested, in order
        self.offline = False  # True: every request raises ConnectError

    def add(self, url: str, body) -> None:
        self.routes[url] = body

    def fail(self, url: str, *failures) -> None:
        """Queue failures for url, used before its recorded response.

        Each failure is "network" (ConnectError), a status code, or (status, headers).
        """
        self.failures.setdefault(url, []).extend(failures)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requests.append(url)
        if self.offline:
            raise httpx.ConnectError("fake transport: offline", request=request)
        queue = self.failures.get(url)
        if queue:
            failure = queue.pop(0)
            if failure == "network":
                raise httpx.ConnectError("fake transport: network error", request=request)
            status, headers = failure if isinstance(failure, tuple) else (failure, {})
            return httpx.Response(status, headers=headers)
        if url not in self.routes:
            pytest.fail(f"FakeTransport: no recorded response for {url}")
        body = self.routes[url]
        if isinstance(body, httpx.Response):
            return body
        if isinstance(body, (dict, list)):
            return httpx.Response(200, content=json.dumps(body).encode(), headers={"content-type": "application/json"})
        return httpx.Response(200, content=body.encode() if isinstance(body, str) else body)
