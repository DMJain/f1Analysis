"""Source gate seam: the MCP fetch tool and finding post-validation, tested directly (§10.2, §14.3, §15)."""

import io
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import httpx
import pytest
import yaml

from f1pipeline import source_gate, storage
from tests.fakes import FakeTransport

REPO = Path(__file__).resolve().parents[2]
NUMBERS = yaml.safe_load((REPO / "framework.yaml").read_text(encoding="utf-8"))
RACE = date(2021, 12, 12)


def html(title="Race report", body="Hamilton led from pole.", published="2021-12-13"):
    meta = f'<meta property="article:published_time" content="{published}T10:00:00Z">' if published else ""
    return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"},
                          content=f"<html><head><title>{title}</title>{meta}<script>var x=1</script></head><body><p>{body}</p></body></html>".encode())


@pytest.fixture
def gate(tmp_path):
    db = tmp_path / "f1.sqlite3"
    storage.migrate(db)
    transport = FakeTransport()
    return source_gate.Gate(NUMBERS, db, run_id=None, transport=transport), transport, db


def log(db):
    with storage.connect(db) as conn:
        return source_gate.fetch_log(conn, None)


# --- the fetch tool ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "https://the-race.com/formula-1/abu-dhabi-gp-report/",
    "https://www.skysports.com/f1/news/123",
    "https://amp.planetf1.com/news/abu-dhabi",
    "https://mobile.twitter.com/f1/status/1",
    "https://m.reddit.com/r/formula1/",
    "https://aws.amazon.com/f1/insights/",
    "https://www.formula1.com/en/latest/article/power-rankings-2021-abu-dhabi.abc",
    "https://www.motorsport.com/f1/news/opinion-why-masi-got-it-wrong/",
    "https://www.racefans.net/2021/12/13/2021-abu-dhabi-gp-driver-ratings/",
    "https://www.autosport.com/f1/news/podcast-abu-dhabi/",
])
def test_blocked_domains_subdomains_paths_and_opinion_urls_are_refused_without_a_request(gate, url):
    g, transport, db = gate
    res = g.fetch(url)
    assert not res["ok"] and res["reason"]
    assert transport.requests == []
    assert [(e["url"], e["status"]) for e in log(db)] == [(url, "refused")]


def test_an_allowed_page_is_returned_as_text_with_its_title_and_date_and_logged(gate):
    g, transport, db = gate
    url = "https://www.racer.com/2021/12/12/abu-dhabi-race-report/"
    transport.add(url, html())
    res = g.fetch(url)
    assert res["ok"] and res["title"] == "Race report" and res["published"] == "2021-12-13"
    assert "Hamilton led from pole." in res["text"] and "var x" not in res["text"]
    [entry] = log(db)
    assert (entry["url"], entry["final_url"], entry["domain"], entry["status"], entry["published"]) == (url, url, "racer.com", "allowed", "2021-12-13")


def test_a_page_titled_as_opinion_is_refused_after_reading_its_title_only(gate):
    g, transport, db = gate
    url = "https://www.racer.com/2021/12/13/abu-dhabi/"
    transport.add(url, html(title="Abu Dhabi: Winners and losers"))
    res = g.fetch(url)
    assert not res["ok"] and "winners-and-losers" in res["reason"] and "text" not in res
    assert log(db)[0]["status"] == "refused"


def test_an_allowed_url_that_redirects_to_a_blocked_domain_is_refused_and_never_requested(gate):
    g, transport, db = gate
    url = "https://short.example/abc"
    transport.add(url, httpx.Response(301, headers={"location": "https://www.the-race.com/f1/story/"}))
    res = g.fetch(url)
    assert not res["ok"] and "the-race.com" in res["reason"]
    assert transport.requests == [url]
    assert (log(db)[0]["final_url"], log(db)[0]["status"]) == ("https://www.the-race.com/f1/story/", "refused")


def test_a_redirect_to_an_allowed_page_logs_the_final_url(gate):
    g, transport, db = gate
    transport.add("https://racer.com/x", httpx.Response(302, headers={"location": "/2021/x/"}))
    transport.add("https://racer.com/2021/x/", html())
    assert g.fetch("https://racer.com/x")["final_url"] == "https://racer.com/2021/x/"
    assert log(db)[0]["final_url"] == "https://racer.com/2021/x/"


def test_a_page_with_no_detectable_date_reports_an_unknown_date(gate):
    g, transport, _ = gate
    transport.add("https://racer.com/a", html(published=None))
    assert g.fetch("https://racer.com/a")["published"] is None


def test_wire_copy_is_detected_from_the_dateline(gate):
    g, transport, db = gate
    transport.add("https://racer.com/w", html(body="ABU DHABI (Reuters) - Max Verstappen won the title."))
    g.fetch("https://racer.com/w")
    assert log(db)[0]["wire"] == "reuters"


def pdf(text):
    """A one-page PDF with that text (built by hand, so the test needs no PDF writer)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return httpx.Response(200, headers={"content-type": "application/pdf"}, content=out)


def test_an_official_fia_pdf_is_read_as_text_even_when_titled_lap_analysis(gate):
    g, transport, db = gate
    url = "https://www.fia.com/sites/default/files/2014_usa_lap_analysis.pdf"  # §13.1: FIA timing PDFs (lap analysis, pit stop summary)
    transport.add(url, pdf("HAMILTON lap 12 1:42.311"))
    res = g.fetch(url)
    assert res["ok"] and "HAMILTON lap 12 1:42.311" in res["text"]
    assert log(db)[0]["status"] == "allowed"
    assert not g.fetch("https://www.racer.com/2014/11/lap-analysis/")["ok"]  # a media outlet's "analysis" is still opinion-type


def test_the_mcp_server_lists_the_fetch_tool_and_serves_calls_through_the_gate(gate):
    g, transport, _ = gate
    transport.add("https://racer.com/a", html())
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "fetch", "arguments": {"url": "https://racer.com/a"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "fetch", "arguments": {"url": "https://x.com/f1"}}},
    ]
    out = io.StringIO()
    source_gate.serve(g, io.StringIO("".join(json.dumps(r) + "\n" for r in requests)), out)
    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [r["id"] for r in replies] == [1, 2, 3, 4]  # the notification gets no reply
    assert replies[0]["result"]["protocolVersion"] == "2025-06-18" and "tools" in replies[0]["result"]["capabilities"]
    assert [t["name"] for t in replies[1]["result"]["tools"]] == ["fetch"]
    allowed, refused = replies[2]["result"], replies[3]["result"]
    assert not allowed["isError"] and "Hamilton led from pole." in allowed["content"][0]["text"]
    assert refused["isError"] and "x.com" in refused["content"][0]["text"]


def test_the_mcp_server_runs_as_the_module_the_researcher_is_configured_with(gate, tmp_path):
    _, _, db = gate
    lines = [{"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "fetch", "arguments": {"url": "https://reddit.com/r/f1"}}}]
    done = subprocess.run([sys.executable, "-m", "f1pipeline.source_gate", "--db", str(db), "--numbers", str(REPO / "framework.yaml")],
                          input="".join(json.dumps(m) + "\n" for m in lines), capture_output=True, text=True, timeout=30)
    replies = [json.loads(line) for line in done.stdout.splitlines()]
    assert replies[0]["result"]["tools"][0]["name"] == "fetch" and replies[1]["result"]["isError"]
    assert log(db)[0]["status"] == "refused"


# --- finding post-validation ------------------------------------------------------------------------------------

def fetched(*pages):
    """Fetch log rows as the gate writes them: (url, published, wire)."""
    return [{"url": u, "final_url": u, "status": "allowed", "published": p, "wire": w} for u, p, w in pages]


def src(url, tier=2, country="UK", **kw):
    return {"url": url, "tier": tier, "outlet": url.split("/")[2], "outlet_country": country, "quote": "q", "date": None, **kw}


def finding(*sources, kind="fact", subject_country=None):
    return {"kind": kind, "statement": "The safety car came out on lap 53.", "subject": "max_verstappen", "subject_country": subject_country, "sources": list(sources)}


def check(f, log_rows):
    return source_gate.validate(NUMBERS, f, log_rows, RACE)


A, B, C = "https://www.racer.com/a", "https://www.autosport.com/b", "https://www.motorsport-total.com/c"
RACE_WEEK = "2021-12-13"


def test_a_fact_from_two_independent_tier_2_outlets_is_verified():
    v = check(finding(src(A, country="USA"), src(B)), fetched((A, RACE_WEEK, None), (B, RACE_WEEK, None)))
    assert v["status"] == "verified" and v["tier"] == 2 and v["reasons"] == []


def test_a_fact_from_one_tier_1_source_is_verified():
    fia = "https://www.fia.com/decision.html"
    assert check(finding(src(fia, tier=1, country=None)), fetched((fia, RACE_WEEK, None)))["status"] == "verified"


def test_a_cited_source_missing_from_the_fetch_log_does_not_count():
    v = check(finding(src(A), src(B)), fetched((A, RACE_WEEK, None)))
    assert v["status"] == "unverified" and any("not fetched" in r for r in v["reasons"])


def test_a_fact_from_one_non_official_source_is_unverified():
    v = check(finding(src(A)), fetched((A, RACE_WEEK, None)))
    assert v["status"] == "unverified" and any("two independent" in r for r in v["reasons"])


def test_the_same_outlet_twice_counts_once_including_its_subdomains():
    a2 = "https://amp.racer.com/a2"
    assert check(finding(src(A), src(a2)), fetched((A, RACE_WEEK, None), (a2, RACE_WEEK, None)))["status"] == "unverified"


def test_wire_copy_syndicated_on_several_sites_counts_as_one_source():
    v = check(finding(src(A), src(B)), fetched((A, RACE_WEEK, "reuters"), (B, RACE_WEEK, "reuters")))
    assert v["status"] == "unverified"
    v = check(finding(src(A, wire="AP"), src(B, wire="ap")), fetched((A, RACE_WEEK, None), (B, RACE_WEEK, None)))
    assert v["status"] == "unverified"


def test_a_blocked_domain_is_rejected_even_when_cited_second_hand():
    sky = "https://www.skysports.com/f1/news/1"
    v = check(finding(src(A), src(sky)), fetched((A, RACE_WEEK, None), (sky, RACE_WEEK, None)))
    assert v["status"] == "unverified" and any("skysports.com" in r for r in v["reasons"])
    v = check(finding(src(A), src(B, cited_from="https://the-race.com/story")), fetched((A, RACE_WEEK, None), (B, RACE_WEEK, None)))
    assert v["status"] == "unverified" and any("the-race.com" in r for r in v["reasons"])


def test_a_fact_sourced_only_to_wikipedia_stays_unverified():
    wiki = "https://en.wikipedia.org/wiki/2021_Abu_Dhabi_Grand_Prix"
    v = check(finding(src(wiki), src(A)), fetched((wiki, RACE_WEEK, None), (A, RACE_WEEK, None)))
    assert v["status"] == "unverified" and any("Wikipedia" in r for r in v["reasons"])


def test_a_claim_from_the_subjects_own_country_press_needs_tier_1_or_another_countrys_outlet():
    nl1, nl2 = "https://www.nu.nl/a", "https://www.telegraaf.nl/b"
    log_rows = fetched((nl1, RACE_WEEK, None), (nl2, RACE_WEEK, None), (A, RACE_WEEK, None))
    v = check(finding(src(nl1, country="Netherlands"), kind="claim", subject_country="Netherlands"), log_rows)
    assert v["status"] == "unverified" and any("own country" in r for r in v["reasons"])
    both_dutch = finding(src(nl1, country="Netherlands"), src(nl2, country="Netherlands"), subject_country="Netherlands")
    assert check(both_dutch, log_rows)["status"] == "unverified"
    backed = finding(src(nl1, country="Netherlands"), src(A, country="USA"), kind="claim", subject_country="Netherlands")
    assert check(backed, log_rows)["status"] == "verified"


def test_a_page_dated_more_than_30_days_after_the_race_is_retrospective_and_does_not_count():
    late = "https://www.autosport.com/late"
    v = check(finding(src(A), src(late)), fetched((A, RACE_WEEK, None), (late, "2022-01-20", None)))
    assert v["status"] == "unverified"
    assert [s.get("flags") for s in v["sources"]] == [[], ["retrospective"]]
    on_the_limit = check(finding(src(A), src(late)), fetched((A, RACE_WEEK, None), (late, "2022-01-11", None)))
    assert on_the_limit["status"] == "verified"


def test_a_page_with_no_detectable_date_is_flagged_unknown_date_and_not_treated_as_race_week():
    v = check(finding(src(A), src(B)), fetched((A, RACE_WEEK, None), (B, None, None)))
    assert v["status"] == "unverified" and v["sources"][1]["flags"] == ["unknown_date"]


def test_a_claim_from_one_fetched_race_week_source_is_verified_as_a_claim():
    v = check(finding(src(A, tier=3), kind="claim"), fetched((A, RACE_WEEK, None)))
    assert (v["status"], v["tier"]) == ("verified", 2)  # the tier comes from the domain (racer.com, §14.1), not the AI


def test_an_ai_claiming_tier_1_for_a_non_official_domain_is_still_held_to_every_rule():
    # one source, no date, the subject's own country: each would be waived for a real Tier 1 source
    v = check(finding(src(A, tier=1, country="Netherlands"), subject_country="USA"), fetched((A, None, None)))
    assert v["status"] == "unverified" and v["tier"] == 2 and v["sources"][0]["outlet_country"] == "USA"  # racer.com: USA (§14.1)
    assert any("no detectable date" in r for r in v["reasons"]) and any("two independent" in r for r in v["reasons"])
    late = "https://www.racer.com/late"
    v = check(finding(src(late, tier=1), src(B, tier=1), subject_country="USA"), fetched((late, "2022-03-01", None), (B, RACE_WEEK, None)))
    assert v["status"] == "unverified" and any("retrospective" in r for r in v["reasons"])
    team = "https://www.mercedesamgf1.com/news/report"  # not listed: Tier 2 (§15.2); the AI's Tier 1 can't raise it
    v = check(finding(src(team, tier=1), kind="claim"), fetched((team, RACE_WEEK, None)))
    assert v["tier"] == 2
    v = check(finding(src(team, tier=3), kind="claim"), fetched((team, RACE_WEEK, None)))
    assert v["tier"] == 3  # team PR (§15.2): the AI may lower an unlisted domain's tier
    fia = "https://www.fia.com/sites/default/files/decision-document/x.pdf"
    assert check(finding(src(fia, tier=3)), fetched((fia, None, None)))["status"] == "verified"  # a real Tier 1 source
