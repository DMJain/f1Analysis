"""Publishing a run and the site export (spec: Publish contract, ADR 0002).

One published run per round: publishing supersedes the round's earlier published run. There is no unpublish;
a newer version replaces it. The export is rewritten from every published run on each publish. It holds only
what the site shows: never drafts, prompts, raw AI output, judges' working notes, unverified findings,
feedback or calibration notes.
"""

import json
import shutil
import sqlite3

from f1pipeline import readers, research, runs, season
from f1pipeline.framework import load_framework

SCHEMA_VERSION = 2  # 2: headline, integrity flag, each score's why and council split, the Chair's stewarding and Benchmark
BUILD_COMMAND = "pnpm build:site"
PUBLISHABLE = ("needs_review", "superseded")
PRIVATE_KEYS = {"notes", "prompt", "raw_output", "feedback", "calibration_notes", "audit_issues"}  # dropped wherever they appear

# Renamed teams are separate entries (keyed by Jolpica constructor id) linked here: (from, to, first season of `to`).
# shortcut: hand-kept list of the renames since 2010 as Jolpica ids them; add a link when a team is renamed.
LINEAGE = [
    ("virgin", "marussia", 2012), ("marussia", "manor", 2016),
    ("hispania", "hrt", 2011),
    ("lotus_racing", "caterham", 2012),
    ("renault", "lotus_f1", 2012), ("lotus_f1", "renault", 2016), ("renault", "alpine", 2021),
    ("force_india", "racing_point", 2018), ("racing_point", "aston_martin", 2021),  # 2018: renamed mid-season
    ("toro_rosso", "alphatauri", 2020), ("alphatauri", "rb", 2024),
    ("sauber", "alfa", 2019), ("alfa", "sauber", 2024),
]


def publish(config, conn: sqlite3.Connection, run_id: int, confirm: bool) -> dict:
    """Publish run_id. An older version than the latest, or open audit issues, need confirm. Returns the run."""
    run = runs.get_run(conn, run_id)
    if run["status"] not in PUBLISHABLE:
        raise runs.Refused(409, f"run {run_id} is {run['status']}; only a reviewed run ({', '.join(PUBLISHABLE)}) is published")
    latest = conn.execute("SELECT MAX(version) FROM runs WHERE season = ? AND round = ?", (run["season"], run["round"])).fetchone()[0]
    open_issues = conn.execute("SELECT COUNT(*) FROM audit_issues WHERE run_id = ? AND status = 'open'", (run_id,)).fetchone()[0]
    asks = ([f"v{run['version']} is not the latest version (v{latest}); the latest stays a draft"] if run["version"] != latest else []) + \
           ([f"{open_issues} audit issue(s) still open"] if open_issues else [])
    if asks and not confirm:
        raise runs.Refused(409, "confirm to publish: " + "; ".join(asks))
    conn.execute("UPDATE runs SET status = 'superseded' WHERE season = ? AND round = ? AND status = 'published'", (run["season"], run["round"]))
    conn.execute("UPDATE runs SET status = 'published' WHERE id = ?", (run_id,))
    export(config, conn)
    return runs.get_run(conn, run_id)


def _public(value):
    if isinstance(value, dict):
        return {k: _public(v) for k, v in value.items() if k not in PRIVATE_KEYS}
    if isinstance(value, list):
        return [_public(v) for v in value]
    return value


def _scored(rating: dict) -> dict:
    """A score with its "why" and the council's split: median, range, and whether it is a big split (framework.yaml
    council.big_split of the run's numbers). Older runs had no council: split None."""
    bd = rating.get("breakdown") or {}
    split = None if bd.get("median") is None else {"median": bd["median"], "min": bd["min"], "max": bd["max"], "big": bool(bd.get("split"))}
    return {**rating, "why": rating.get("one_liner"), "split": split}


def _round(conn, run: sqlite3.Row, info: dict) -> dict:
    rid = run["id"]
    rt = readers.race(conn, rid) or {}
    chair = readers.verdicts(conn, rid)  # None for older runs: their stewarding and Benchmark judges' outputs instead
    drivers = [{**d, "sessions": {k: _scored(v) for k, v in d["sessions"].items()}} for d in readers.drivers(conn, rid)]
    sources = [{k: f[k] for k in ("id", "kind", "statement", "subject", "tier", "sources")}
               for f in research.verified(conn, rid) if f["origin"] == "research"]  # owner observations and fact feedback stay private
    weekend = (readers.research(conn, rid) or {}).get("weekend") or {}  # council runs: the weekend dossier's claims (W001..)
    sources += [{k: c[k] for k in ("id", "kind", "statement", "subject", "tier")} | {"sources": [{"url": u} for u in c["urls"]]}
                for c in weekend.get("dossier", [])]
    return _public({
        "schema_version": SCHEMA_VERSION, **info, "version": run["version"], "data_confidence": run["data_confidence"],
        "headline": run["headline"],  # the owner's edit when there is one (review.refresh); None for older runs
        "integrity_flag": run["integrity_flag"],
        "framework": {"doc_sha256": run["doc_sha256"], "numbers_sha256": run["numbers_sha256"]},
        "race": _scored({k: rt.get(k) for k in ("status", "score", "confidence", "one_liner", "story", "categories", "breakdown")}),
        "drivers": drivers, "teams": [_scored(t) for t in readers.teams(conn, rid)],
        "stewarding": chair["stewarding"] if chair else (readers.stewarding(conn, rid) or {}).get("decisions", []),
        "benchmark": chair["benchmark"] if chair else readers.benchmark(conn, rid), "sources": sources,
    })


def export(config, conn: sqlite3.Connection) -> None:
    """Rewrite the whole export folder from the published runs."""
    out = config.export_dir
    shutil.rmtree(out, ignore_errors=True)  # the folder is the export's alone: a round no longer published must not linger
    files: dict[str, object] = {}
    published = conn.execute("SELECT * FROM runs WHERE status = 'published' ORDER BY season, round").fetchall()
    cal = {(r["season"], r["round"]): dict(r) for r in conn.execute("SELECT * FROM rounds ORDER BY season, round")}
    history: dict[tuple[str, str], dict] = {}
    by_round = {}
    for run in published:
        r = cal[(run["season"], run["round"])]
        info = {"season": run["season"], "round": run["round"], "name": r["name"], "date": r["date"],
                "circuit": r["circuit_name"], "locality": r["locality"], "country": r["country"]}
        detail = _round(conn, run, info)
        files[f"rounds/{run['season']}-{run['round']}.json"] = detail
        by_round[(run["season"], run["round"])] = {"version": run["version"], "race_score": detail["race"]["score"],
                                                   "data_confidence": run["data_confidence"], "race_status": detail["race"]["status"],
                                                   "headline": detail["headline"]}
        where = {"season": run["season"], "round": run["round"], "race": r["name"]}
        for d in detail["drivers"]:
            weekend = d["sessions"].get("weekend", {})
            history.setdefault(("drivers", d["driver"]), {"driver": d["driver"], "name": d["name"], "entries": []})["entries"].append(
                {**where, "team": d["team"], "status": weekend.get("status"), "score": weekend.get("score"), "one_liner": d.get("one_liner")})
        for t in detail["teams"]:
            history.setdefault(("teams", t["team"]), {"team": t["team"], "entries": []})["entries"].append(
                {**where, "status": t["status"], "score": t["score"], "one_liner": t["one_liner"]})
    fw = load_framework(config.doc_path, config.numbers_path)
    seasons = sorted({s for s, _ in by_round})
    files["index.json"] = {"schema_version": SCHEMA_VERSION,
                           "seasons": [{"season": s, "published": sum(1 for k in by_round if k[0] == s)} for s in seasons]}
    for s in seasons:
        files[f"seasons/{s}.json"] = {"schema_version": SCHEMA_VERSION, "season": s, "rounds": [
            {"round": r["round"], "name": r["name"], "date": r["date"], "circuit": r["circuit_name"], "country": r["country"],
             "published": by_round.get((s, r["round"]))} for (y, _), r in cal.items() if y == s],
            "view": season.view(conn, fw.numbers, s)}
    links = [{"from": a, "to": b, "season": s} for a, b, s in LINEAGE]
    files["lineage.json"] = {"schema_version": SCHEMA_VERSION, "links": links}
    for (folder, key), h in history.items():
        if folder == "teams":
            h["previous"] = [l for l in links if l["to"] == key]
            h["next"] = [l for l in links if l["from"] == key]
        files[f"{folder}/{key}.json"] = {"schema_version": SCHEMA_VERSION, **h}
    files["framework.json"] = {"schema_version": SCHEMA_VERSION, "doc_sha256": fw.doc_sha256, "numbers_sha256": fw.numbers_sha256,
                               "doc": fw.doc_text, "numbers": fw.numbers}
    for path, body in files.items():
        target = out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(body, indent=1, ensure_ascii=False), encoding="utf-8")
