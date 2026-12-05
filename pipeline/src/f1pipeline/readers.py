"""Read-only views of a run's saved ratings and outputs, for the review screens, publish and the script.

Driver and team ratings come from the `ratings` table, new runs and old alike. The rest (race rating, stewarding,
Benchmark, incidents, event log, audit) only old runs have: their judges were removed with ADR 0004, so these read what
those runs saved and return None (or empty) for a run without it, which the screens show as "not in this run".
"""

import json
from collections import Counter

from f1pipeline import council, writer

NOTE = "Counts only. A count is not evidence of bias: a claim needs a consistent pattern across enough comparable cases."


def _output(conn, run_id: int, *steps: str) -> dict | None:
    """The first of steps (in that order) the run saved an output for."""
    for step in steps:
        row = conn.execute("SELECT output FROM step_outputs WHERE run_id = ? AND step = ? AND status = 'succeeded'", (run_id, step)).fetchone()
        if row:
            return json.loads(row["output"])
    return None


def drivers(conn, run_id: int) -> list[dict]:
    """The Drivers tab: per driver the session and weekend ratings, data confidence and the weekend one-liner."""
    out: dict[str, dict] = {}
    for r in conn.execute("SELECT * FROM ratings WHERE run_id = ? AND kind = 'driver' ORDER BY rowid", (run_id,)):
        row = out.setdefault(r["subject"], {"driver": r["subject"], "name": r["name"], "team": r["team"], "confidence": r["confidence"], "sessions": {}})
        notes = json.loads(r["notes"])
        row["sessions"][r["session"]] = {"status": r["status"], "score": r["score"], "confidence": r["confidence"],
                                         "breakdown": json.loads(r["breakdown"]), "notes": notes, "one_liner": r["one_liner"]}
        if r["session"] == "weekend":
            row["one_liner"], row["paragraph"], row["teammate_strength"] = r["one_liner"], r["paragraph"], notes.get("teammate_strength")
    return list(out.values())


def teams(conn, run_id: int) -> list[dict]:
    """The Teams tab: category scores, the team score, data confidence, the one-liner and paragraph, and the breakdown."""
    out = []
    for r in conn.execute("SELECT * FROM ratings WHERE run_id = ? AND kind = 'team' ORDER BY rowid", (run_id,)):
        notes = json.loads(r["notes"])
        out.append({"team": r["subject"], "status": r["status"], "score": r["score"], "confidence": r["confidence"],
                    "one_liner": r["one_liner"], "paragraph": r["paragraph"], "categories": notes.get("categories", {}),
                    "breakdown": json.loads(r["breakdown"]), "notes": notes})
    return out


def _text(written) -> str:
    return " ".join(s["text"].strip() for s in written) if isinstance(written, list) else written["text"].strip()


def race(conn, run_id: int) -> dict | None:
    """The Race tab: category scores with their one-liners, the race score, the story, and the stewarding review beside it."""
    r = conn.execute("SELECT * FROM ratings WHERE run_id = ? AND kind = 'race'", (run_id,)).fetchone()
    if r is None:
        return None
    notes = json.loads(r["notes"])
    lines = (notes.get("writing") or {}).get("one_liners") or {}
    review = stewarding(conn, run_id)
    return {"status": r["status"], "score": r["score"], "confidence": r["confidence"], "one_liner": r["one_liner"], "story": r["paragraph"],
            "categories": {c: {**v, "one_liner": _text(lines[c]) if c in lines else None} for c, v in (notes.get("categories") or {}).items()},
            "breakdown": json.loads(r["breakdown"]), "notes": notes,
            "stewarding": None if review is None else review["decisions"]}  # shown beside the race score, never part of it


def _version_runs(conn, season=None, rnd=None) -> list[int]:
    """One run per other round: its published version, else its newest one awaiting review."""
    rows = conn.execute("SELECT id, season, round, status FROM runs WHERE status IN ('published', 'needs_review') ORDER BY version").fetchall()
    best = {}
    for r in rows:
        key = (r["season"], r["round"])
        if key != (season, rnd) and (best.get(key, (None, ""))[1] != "published" or r["status"] == "published"):
            best[key] = (r["id"], r["status"])
    return [i for i, _ in best.values()]


def stewarding(conn, run_id: int) -> dict | None:
    """The Stewarding tab: each decision with its precedents, verdict and effect, this run's bias rows and the log's counts."""
    if _output(conn, run_id, "stewarding") is None:
        return None
    run = conn.execute("SELECT season, round FROM runs WHERE id = ?", (run_id,)).fetchone()
    rows = conn.execute("SELECT record FROM stewarding WHERE run_id = ? ORDER BY rowid", (run_id,)).fetchall()
    mine = [dict(r) for r in conn.execute("SELECT driver, team, nationality, verdict, decision FROM bias_log WHERE run_id = ? ORDER BY rowid", (run_id,))]
    runs = [run_id, *_version_runs(conn, run["season"], run["round"])]
    log = conn.execute(f"SELECT driver, team, nationality, verdict FROM bias_log WHERE run_id IN ({','.join('?' * len(runs))})", runs).fetchall()
    counts = {by: [{"subject": s, "total": sum(v.values()), "verdicts": dict(v)}
                   for s, v in sorted(_count(log, by).items(), key=lambda kv: str(kv[0]))] for by in ("driver", "team", "nationality")}
    return {"decisions": [json.loads(r["record"]) for r in rows], "bias_log": {"rows": mine, "counts": counts, "note": NOTE}}


def _count(rows, by) -> dict:
    out: dict = {}
    for r in rows:
        out.setdefault(r[by], Counter())[r["verdict"]] += 1
    return out


def verdicts(conn, run_id: int) -> dict | None:
    """The Chair's round verdicts (council-review runs): the headline and integrity flag kept with the run, stewarding verdicts,
    the Benchmark divergences, three things a casual viewer missed and the Chair's log. None for a run without a Chair."""
    row = _stage(conn, run_id, "chair")
    if row is None:
        return None
    checked = _stage(conn, run_id, "checks")  # its texts after the number check, when the run has one
    out = checked["chair"] if checked else row
    run = conn.execute("SELECT headline, integrity_flag FROM runs WHERE id = ?", (run_id,)).fetchone()
    return {"headline": run["headline"], "integrity_flag": run["integrity_flag"], **{k: out[k] for k in ("stewarding", "benchmark", "missed", "log")}}


def _stage(conn, run_id: int, name: str) -> dict | None:
    """A stage's saved output: its step record (subject "round"), not its calls (e.g. agent "chair", subject "drivers")."""
    row = conn.execute("SELECT output FROM step_outputs WHERE run_id = ? AND step = ? AND subject = 'round' AND status = 'succeeded'",
                       (run_id, name)).fetchone()
    return None if row is None else json.loads(row["output"])


def research(conn, run_id: int) -> dict | None:
    """What the round's review reads beside the scores (spec: Weekend research, Evidence packs): the season dossier copy, the
    weekend research (dossier, ledgers, stewarding ledger, research facts, pages), the evidence packs and the council members
    {name: {title, lens}}. None for older runs."""
    out = {"season_dossier": _stage(conn, run_id, "season_dossier"), "weekend": _stage(conn, run_id, "weekend_research"),
           "evidence": _stage(conn, run_id, "evidence")}
    if not any(out.values()):
        return None
    return out | {"members": {m: {"title": t, "lens": lens} for m, (t, lens) in council.MEMBERS.items()}}  # the council table's lenses


def writing(conn, run_id: int) -> dict | None:
    """What the Writer wrote, after the checks (spec: Writer, Checks): headline, race story, video script, article, evidence
    file, the numbers-check summary and the wording flags. None for a run without a checks stage."""
    out = _stage(conn, run_id, "checks")
    if out is None:
        return None
    w = out["writer"]
    texts = {"script": out["script"], "article": w["article"]}
    for a in conn.execute("SELECT field, new FROM overrides WHERE run_id = ? AND action = 'edit' AND field IN ('script', 'article')"
                          " ORDER BY carried_from IS NULL, id", (run_id,)):  # the owner's edits, the latest last
        texts[a["field"]] = json.loads(a["new"])
    # the article's score tables always show the ratings as they stand (overrides, eye test), whatever text was saved
    rows = [dict(r) for r in conn.execute("SELECT kind, subject, session, status, score, name FROM ratings WHERE run_id = ?", (run_id,))]
    if rows:  # none before the save stage
        names = {"drivers": {r["subject"]: {"name": r["name"]} for r in rows if r["kind"] == "driver"}}
        tables = writer.score_tables(out["chair"] | {"scores": rows}, w, names)
        texts["article"] = writer.SCORES.sub(lambda _: tables, texts["article"])
    return {"headline": out["chair"]["headline"], "story": w["story"], **texts,
            "evidence_file": w["evidence_file"], "numbers": out["numbers"], "wording": out["wording"], "log": w["log"]}


def benchmark(conn, run_id: int) -> dict | None:
    return _output(conn, run_id, "benchmark_output")


def incidents(conn, run_id: int) -> dict | None:
    return _output(conn, run_id, "missed_opportunities", "incidents")  # the Benchmark-confirmed version once it exists


def event_log(conn, run_id: int) -> dict | None:
    return _output(conn, run_id, "event_log")


def audit(conn, run_id: int) -> dict:
    """The Audit tab: every issue (open or resolved by the fix pass) and every low-confidence rating. Nothing is hidden."""
    issues = [{**dict(r), "cites": json.loads(r["cites"]), "new": bool(r["new"])}
              for r in conn.execute("SELECT * FROM audit_issues WHERE run_id = ? ORDER BY id", (run_id,))]
    low = [dict(r) for r in conn.execute("SELECT kind, subject, session, name, status, score FROM ratings WHERE run_id = ? AND confidence = 'low' ORDER BY rowid", (run_id,))]
    return {"open": sum(i["status"] == "open" for i in issues), "issues": issues, "low_confidence": low}
