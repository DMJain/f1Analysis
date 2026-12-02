"""Source gate (§10.2, §14.3, §15): the Researcher's only way to read the web, and the checks every finding must pass.

- `Gate.fetch` refuses blocklisted domains (and their subdomains), blocked paths and opinion-type pages (keyword in the
  URL or title; Tier 1 official documents are exempt) before the AI reads anything, reads HTML, text and PDFs, follows redirects one hop at a time so the final URL is the one checked,
  and logs every fetch to `fetch_log`.
- `serve` exposes `Gate.fetch` as the `fetch` tool of a stdio MCP server; `python -m f1pipeline.source_gate` runs it.
- `validate` decides whether a finding is verified, from the fetch log only (never from what the AI says it read).

The lists come from the numbers file: source_tiers, blocklist_domains, blocklist_paths, blocked_content_keywords, research.*.
"""

import argparse
import io
import hashlib
import json
import re
import sys
from datetime import UTC, date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx
import pypdf
import yaml

from f1pipeline import storage

USER_AGENT = "f1-analysis/0.1"
MAX_REDIRECTS = 5
MAX_TEXT = 40_000  # characters returned to the AI per page
OUTLET_PREFIXES = ("www.", "amp.", "m.", "mobile.")  # same outlet: www.x.com, amp.x.com and x.com count once
WIRE = re.compile(r"\((Reuters|AP|AFP)\)")
DATE_PATTERNS = [
    re.compile(r"""<meta[^>]+(?:property|name|itemprop)=["'](?:article:published_time|datePublished|date|pubdate|publish-date|dc\.date)["'][^>]+content=["']([^"']+)""", re.I),
    re.compile(r"""<meta[^>]+content=["']([^"']+)["'][^>]+(?:property|name|itemprop)=["'](?:article:published_time|datePublished|date|pubdate|publish-date|dc\.date)["']""", re.I),
    re.compile(r'"datePublished"\s*:\s*"([^"]+)"'),
    re.compile(r"""<time[^>]+datetime=["']([^"']+)""", re.I),
]


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def _under(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower())


def outlet(url: str) -> str:
    host = _host(url)
    for prefix in OUTLET_PREFIXES:
        host = host.removeprefix(prefix)
    return host


def blocked_source(numbers: dict, url: str) -> str | None:
    """Why a domain or path is on the §15.5 blocklist, or None. Applies to sources cited second-hand too."""
    host, path = _host(url), (urlsplit(url).path or "/").lower()
    for domain in numbers["blocklist_domains"]:
        if _under(host, domain.lower()):
            return f"{domain} is on the blocklist (§15.5)"
    for entry in numbers["blocklist_paths"]:
        domain, _, prefix = entry.lower().partition("/")
        if _under(host, domain) and path.startswith("/" + prefix):
            return f"{entry} is on the blocklist (§15.5)"
    return None


def tier_of(numbers: dict, url: str) -> dict:
    """{tier, country?} for a source by its domain (longest domain/path match), from the numbers file; never from the AI."""
    host, path = _host(url), (urlsplit(url).path or "/").lower()
    tiers = numbers["source_tiers"]
    hits = [(len(e), v) for e, v in tiers["domains"].items()
            if _under(host, (d := e.lower().partition("/"))[0]) and path.startswith("/" + d[2])]
    return max(hits, key=lambda h: h[0])[1] if hits else {"tier": tiers["unknown"], "unlisted": True}


def refusal(numbers: dict, url: str, title: str | None = None) -> str | None:
    """Why the gate refuses this page, or None if it may be read."""
    if urlsplit(url).scheme not in ("http", "https"):
        return "only http(s) pages can be fetched"
    if reason := blocked_source(numbers, url):
        return reason
    if tier_of(numbers, url)["tier"] == 1:
        return None  # §15.4 rule 2 filters media pages; official documents (e.g. FIA "lap analysis" PDFs, §13.1) are data
    parts = urlsplit(url)
    for where, text in (("URL", f"{parts.path}?{parts.query}"), ("title", title or "")):
        for keyword in numbers["blocked_content_keywords"]:
            if _slug(keyword) in _slug(text):
                return f"opinion-type page: '{keyword}' in the {where} (§15.4 rule 2)"
    return None


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template"}

    def __init__(self):
        super().__init__()
        self.parts, self.title, self._skip, self._in_title = [], "", 0, False

    def handle_starttag(self, tag, attrs):
        self._skip += tag in self.SKIP
        self._in_title = self._in_title or tag == "title"

    def handle_endtag(self, tag):
        self._skip -= tag in self.SKIP and self._skip > 0
        self._in_title = self._in_title and tag != "title"

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip and data.strip():
            self.parts.append(data.strip())


def _published(raw: str) -> str | None:
    for pattern in DATE_PATTERNS:
        if m := pattern.search(raw):
            try:
                return date.fromisoformat(m.group(1).strip()[:10]).isoformat()
            except ValueError:
                continue
    return None


class Gate:
    def __init__(self, numbers: dict, db_path: Path, run_id: int | None, transport: httpx.BaseTransport | None = None, folder: Path | None = None):
        """folder: the run's round folder; every page read is saved there as text (page_file), for the reviewers to read."""
        self.numbers, self.db_path, self.run_id, self.folder = numbers, db_path, run_id, folder
        self.http = httpx.Client(transport=transport, headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=False)

    def fetch(self, url: str) -> dict:
        """{ok, url, final_url, title, published, text} for an allowed page, else {ok: False, reason}. Always logged."""
        current, title = url, None
        try:
            for _ in range(MAX_REDIRECTS + 1):
                if reason := refusal(self.numbers, current):
                    return self._log(url, current, "refused", reason)
                res = self.http.get(current)
                if not res.is_redirect:
                    break
                current = urljoin(current, res.headers.get("location", ""))
            else:
                return self._log(url, current, "error", f"more than {MAX_REDIRECTS} redirects")
            if res.status_code >= 400:
                return self._log(url, current, "error", f"HTTP {res.status_code}")
            kind = res.headers.get("content-type", "").split(";")[0].strip().lower()
            if kind == "application/pdf":  # FIA documents and timing PDFs
                try:
                    doc = pypdf.PdfReader(io.BytesIO(res.content))
                    raw, title = "\n".join(p.extract_text() or "" for p in doc.pages), (doc.metadata or {}).get("/Title")
                except (pypdf.errors.PdfReadError, ValueError) as exc:
                    return self._log(url, current, "error", f"unreadable PDF: {exc}")
                kind, title = "text/plain", " ".join(str(title or "").split()) or None
            elif kind not in ("text/html", "text/plain", "application/xhtml+xml", ""):
                return self._log(url, current, "refused", f"{kind} pages can't be read as text")
            else:
                raw = res.text
                parser = _Text()
                parser.feed(raw)
                title = " ".join(parser.title.split()) or None
            if reason := refusal(self.numbers, current, title):
                return self._log(url, current, "refused", reason, title)
            text = "\n".join(parser.parts) if kind != "text/plain" else raw
            wire = WIRE.search(text)
            res = {**self._log(url, current, "allowed", None, title, _published(raw), wire and wire.group(1).lower()), "text": text[:MAX_TEXT]}
            if self.folder:
                for u in dict.fromkeys((url, current)):  # a claim may cite the URL asked for or the one it redirected to
                    path = self.folder / page_file(u)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(f"URL: {u}\nTitle: {title or 'unknown'}\nPublished: {res['published'] or 'unknown date'}\n\n{text}", encoding="utf-8")
            return res
        except httpx.HTTPError as exc:
            return self._log(url, current, "error", f"{type(exc).__name__}: {exc}")

    def _log(self, url, final_url, status, reason, title=None, published=None, wire=None) -> dict:
        with storage.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO fetch_log (run_id, url, final_url, domain, status, reason, title, published, wire, fetched_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (self.run_id, url, final_url, outlet(final_url), status, reason, title, published, wire, datetime.now(UTC).isoformat()),
            )
        return {"ok": status == "allowed", "url": url, "final_url": final_url, "title": title, "published": published, "reason": reason}


def page_file(url: str) -> str:
    """Where a page read for a run is saved, relative to its round folder: one file per URL, named by its hash."""
    return f"sources/{hashlib.sha256(url.encode()).hexdigest()[:16]}.txt"


def fetch_log(conn, run_id: int | None) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM fetch_log WHERE run_id IS ? ORDER BY id", (run_id,))]


# --- MCP server (stdio, newline-delimited JSON-RPC) -------------------------------------------------------------

FETCH_TOOL = {
    "name": "fetch",
    "description": "Fetch a web page as text. Blocklisted sites and opinion-type pages are refused (framework §15). "
                   "This is the only way to read a page; every fetch is logged and only fetched pages can be cited.",
    "inputSchema": {"type": "object", "properties": {"url": {"type": "string", "description": "http(s) URL"}}, "required": ["url"]},
}


def _handle(gate: Gate, msg: dict):
    method, params = msg.get("method"), msg.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                "serverInfo": {"name": "source_gate", "version": "0.1"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [FETCH_TOOL]}
    if method == "tools/call" and params.get("name") == "fetch":
        res = gate.fetch(str((params.get("arguments") or {}).get("url", "")))
        if not res["ok"]:
            return {"content": [{"type": "text", "text": f"Refused {res['final_url']}: {res['reason']}"}], "isError": True}
        head = f"URL: {res['final_url']}\nTitle: {res['title'] or 'unknown'}\nPublished: {res['published'] or 'unknown date'}\n\n"
        return {"content": [{"type": "text", "text": head + res["text"]}], "isError": False}
    raise LookupError(f"unknown method {method}")


def serve(gate: Gate, stdin, stdout) -> None:
    for line in stdin:
        if not line.strip():
            continue
        msg = json.loads(line)
        if "id" not in msg:
            continue  # notifications need no reply
        try:
            reply = {"jsonrpc": "2.0", "id": msg["id"], "result": _handle(gate, msg)}
        except LookupError as exc:
            reply = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": str(exc)}}
        stdout.write(json.dumps(reply) + "\n")
        stdout.flush()


def main() -> None:
    p = argparse.ArgumentParser(description="source gate MCP server")
    p.add_argument("--db", required=True, type=Path)
    p.add_argument("--numbers", required=True, type=Path)
    p.add_argument("--run", type=int)
    p.add_argument("--folder", type=Path, help="the run's round folder: every page read is saved there")
    a = p.parse_args()
    numbers = yaml.safe_load(a.numbers.read_text(encoding="utf-8"))
    serve(Gate(numbers, a.db, a.run, folder=a.folder), sys.stdin, sys.stdout)


# --- finding post-validation ------------------------------------------------------------------------------------

def validate(numbers: dict, finding: dict, fetched: list[dict], race_date: date) -> dict:
    """The finding with status verified/unverified, its tier, the reasons it failed, and per-source flags.

    A source counts only if it was fetched through the gate, is not blocked (directly or as the outlet it cites),
    is not Wikipedia (a pointer), and is race-week reporting (Tier 1 is exempt from the time window).
    Facts need a Tier 1 source or two independent Tier 1–2 sources (§15.4 rule 3); one outlet, or one wire story
    syndicated on several sites, counts once. A source in the subject's own country needs Tier 1 or another
    country's outlet alongside it (§14.3).
    """
    by_url = {}
    for row in fetched:
        if row["status"] == "allowed":
            by_url[row["url"]] = by_url[row["final_url"]] = row
    limit = race_date + timedelta(days=numbers["research"]["retrospective_after_days"])
    reasons, sources, counted = [], [], []
    for s in finding.get("sources", []):
        known = tier_of(numbers, s["url"])  # the AI's outlet country only stands where §14.1 names none
        # listed domain: the AI's tier is ignored; unlisted: the AI may only lower it (e.g. team PR is Tier 3, §15.2), never raise it
        tier = max(known["tier"], int(s.get("tier") or 0)) if known.get("unlisted") else known["tier"]
        s, flags, why = {**s, "domain": outlet(s["url"]), "tier": tier,"outlet_country": known.get("country", s.get("outlet_country"))}, [], None
        row = by_url.get(s["url"])
        if row is None:
            why = f"{s['url']} was not fetched through the source gate"
        elif blocked := blocked_source(numbers, s["url"]) or (s.get("cited_from") and blocked_source(numbers, s["cited_from"])):
            why = f"{s['url']}: {blocked}"
        elif _under(s["domain"], "wikipedia.org"):
            why = f"{s['url']}: Wikipedia is only a pointer; cite the source it points to"
        else:
            published = row["published"]
            if published is None:
                flags.append("unknown_date")
            elif date.fromisoformat(published) > limit:
                flags.append("retrospective")
            if flags and s["tier"] != 1:
                why = f"{s['url']}: {'no detectable date' if published is None else 'retrospective (dated ' + published + ')'}, not race-week reporting (§15.4 rule 5)"
            s["published"] = published
            s["independence"] = f"wire:{(row.get('wire') or s.get('wire')).lower()}" if (row.get("wire") or s.get("wire")) else s["domain"]
        if why:
            reasons.append(why)
        else:
            counted.append(s)
        sources.append({**s, "flags": flags, "counted": why is None, "rejected": why})

    fails = []
    tier1 = [s for s in counted if s["tier"] == 1]
    if finding["kind"] == "fact" and not tier1 and len({s["independence"] for s in counted if s["tier"] <= 2}) < 2:
        fails.append("a fact not in Tier 1 needs two independent Tier 1–2 sources (§15.4 rule 3)")
    if finding["kind"] == "claim" and not counted:
        fails.append("a claim needs at least one usable source")
    home = (finding.get("subject_country") or "").strip().lower()
    countries = {(s.get("outlet_country") or "").strip().lower() for s in counted}
    if home and home in countries and not tier1 and not countries - {home, ""}:
        fails.append(f"only outlets from the subject's own country ({finding['subject_country']}); needs Tier 1 or another country's outlet (§14.3)")
    tiers = [s["tier"] for s in counted] or [s["tier"] for s in sources]
    return {**finding, "sources": sources, "tier": min(tiers) if tiers else None,
            "status": "unverified" if fails else "verified", "reasons": reasons + fails if fails else []}


if __name__ == "__main__":
    main()
