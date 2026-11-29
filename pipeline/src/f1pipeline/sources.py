"""Fallback chains: try each source of an item in order and keep the first that has data.

A source returns rows, or None/[] for "no such data". It raises httpx.TransportError when the network
is down (after FetchClient's retries) and httpx.HTTPStatusError when the source itself keeps failing.
"""

from collections.abc import Callable

import httpx


def first_source(chain: list[tuple[str, Callable[[], object]]]) -> dict:
    """{"source", "rows", "tried"}. When every source answers "no such data" the item is unknown: source
    "research" (the placeholder research fills later) and rows None. Nothing is guessed, so if any source
    failed instead of answering, the failure is raised: network first, so a lost connection pauses the run.
    """
    tried, errors = [], []
    for name, call in chain:
        try:
            rows = call()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 404:  # 404 = no such data
                tried.append({"source": name, "outcome": f"HTTP {exc.response.status_code}"})
                errors.append(exc)
                continue
            rows = None
        except httpx.TransportError as exc:
            tried.append({"source": name, "outcome": f"network: {exc}"})
            errors.append(exc)
            continue
        if rows:
            tried.append({"source": name, "outcome": "used"})
            return {"source": name, "rows": rows, "tried": tried}
        tried.append({"source": name, "outcome": "no data"})
    if errors:
        raise next((e for e in errors if isinstance(e, httpx.TransportError)), errors[-1])
    tried.append({"source": "research", "outcome": "unknown: left for research"})
    return {"source": "research", "rows": None, "tried": tried}
