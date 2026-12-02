"""The season view (spec: Season view; framework §5.2 pattern rule, §11 season rating).

Per driver, from published runs only: median weekend score, best 3 weekends, consistency as the interquartile range,
and pattern flags (the same mistake type, as the Incident judge tags it, at least `pattern_rule_min_repeats` times).
No single combined number. NR and N/A weekends are listed apart and left out of the median and consistency.
"""

from statistics import median, quantiles

from f1pipeline import readers, scoring

MIN_CONSISTENCY = 4  # rated weekends before an interquartile range says anything


def view(conn, n: dict, season: int) -> dict:
    published = conn.execute("SELECT id, round FROM runs WHERE season = ? AND status = 'published' ORDER BY round", (season,)).fetchall()
    drivers: dict[str, dict] = {}
    made: dict[tuple[str, str], list[int]] = {}
    for run in published:
        for r in conn.execute("SELECT subject, name, team, status, score FROM ratings WHERE run_id = ? AND kind = 'driver' AND session = 'weekend'"
                              " ORDER BY rowid", (run["id"],)):
            drivers.setdefault(r["subject"], {"driver": r["subject"], "name": r["name"], "rounds": []})["rounds"].append(
                {"round": run["round"], "team": r["team"], "status": r["status"], "score": r["score"]})
        for x in (readers.incidents(conn, run["id"]) or {}).get("incidents", []):
            if x.get("mistake") in (None, "other"):  # "other" is no one type, so it never makes a pattern
                continue
            for d, share in x["fault"].items():
                if share > 0:
                    made.setdefault((d, x["mistake"]), []).append(run["round"])
    out = []
    for d in drivers.values():
        rated = [r for r in d["rounds"] if r["status"] == scoring.RATED]
        scores = [r["score"] for r in rated]
        q = quantiles(scores, n=4, method="inclusive") if len(scores) >= MIN_CONSISTENCY else None
        out.append({**d, "median": median(scores) if scores else None,
                    "best": [{"round": r["round"], "score": r["score"]} for r in sorted(rated, key=lambda r: (-r["score"], r["round"]))[:3]],
                    "consistency": round(q[2] - q[0], 2) if q else None,
                    "nr": [r["round"] for r in d["rounds"] if r["status"] != scoring.RATED],
                    "patterns": [{"mistake": m, "count": len(rs), "rounds": sorted(set(rs))} for (who, m), rs in sorted(made.items())
                                 if who == d["driver"] and len(rs) >= n["pattern_rule_min_repeats"]]})
    few = len(published) < MIN_CONSISTENCY
    return {"season": season, "published": len(published), "drivers": out,
            "note": f"few rounds: {len(published)} published, no consistency figure below {MIN_CONSISTENCY} rated weekends" if few else None}
