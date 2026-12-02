"""Export script: a Markdown video script for one round (spec: Admin screens, Export script; user story 67).

Sections, in order: the race story, the Benchmark's "what should have happened", driver one-liners in finishing order,
team one-liners, the stewarding verdicts. One file per round (`<season>-<round>.md`), rewritten on each export; it says
which run and version it came from, draft or published.
"""

from f1pipeline import readers, runs

EXPORTABLE = {"needs_review": "draft", "published": "published", "superseded": "superseded"}
NOT_IN = "Not in this run."  # a part an older run has and a council run doesn't have yet (or the other way round)


def write(config, conn, run_id: int) -> dict:
    run = runs.get_run(conn, run_id)
    if run["status"] not in EXPORTABLE:
        raise runs.Refused(409, f"run {run_id} is {run['status']}; export the script of a reviewed run")
    s, rnd = run["season"], run["round"]
    info = conn.execute("SELECT name FROM rounds WHERE season = ? AND round = ?", (s, rnd)).fetchone()
    head = f"From run {run_id}, v{run['version']} ({EXPORTABLE[run['status']]})."
    if written := readers.writing(conn, run_id):  # a run with the Writer: its script, numbers checked
        return _save(config, run, [written["script"].rstrip(), "", f"_{s} round {rnd}: {info['name']}. {head}_"])
    # an older run (the removed judges, or a council run from before the Writer): built from what it saved
    rt = readers.race(conn, run_id) or {"status": "not in this run", "score": None, "one_liner": None, "story": None}
    order = {r["driver_id"]: i for i, r in enumerate((runs.bundle_of(conn, run_id) or {}).get("results") or [])}  # classified order
    score = lambda status, value: value if status == "rated" else status

    md = [f"# {s} round {rnd}: {info['name']}", "",
          f"From run {run_id}, v{run['version']} ({EXPORTABLE[run['status']]}). Race score: {score(rt['status'], rt['score'])}.", "",
          "## Race story", "", rt["one_liner"] or "", "", rt["story"] or NOT_IN, "",
          "## What should have happened (Benchmark)", ""]
    bench = readers.benchmark(conn, run_id)
    calls = [(row["subject"], x) for row in (bench or {}).get("drivers", []) + (bench or {}).get("teams", []) for x in row["divergences"]]
    for subject, x in sorted(calls, key=lambda c: (c[1]["lap"] is None, c[1]["lap"] or 0)):
        cost = ", ".join(c for c in (x.get("cost_positions") and f"{x['cost_positions']} positions", x.get("cost_s") and f"{x['cost_s']} s") if c)
        md.append(f"- Lap {x['lap']}, {subject} ({x['area']}): should have {x['ideal']}; {x['real']}." + (f" Cost: {cost}." if cost else ""))
    md += ([] if calls else ["Every call matched the Benchmark."] if bench else [NOT_IN]) + ["", "## Drivers", ""]
    for i, d in enumerate(sorted(readers.drivers(conn, run_id), key=lambda d: order.get(d["driver"], len(order))), 1):
        w = d["sessions"].get("weekend", {})
        md.append(f"{i}. **{d['name']}** ({d['team']}), {score(w.get('status'), w.get('score'))}: {d.get('one_liner') or ''}")
    md += ["", "## Teams", ""] + ([f"- **{t['team']}**, {score(t['status'], t['score'])}: {t['one_liner'] or ''}" for t in readers.teams(conn, run_id)]
                                  or [NOT_IN])
    md += ["", "## Stewarding verdicts", ""]
    review = readers.stewarding(conn, run_id)
    md += [f"- {x['id']}, {x['session']} lap {x['lap']} ({', '.join(x['drivers'])}): {x['decision']}. Verdict: {x['verdict']}."
           for x in (review or {}).get("decisions", [])] or (["No stewarding decisions."] if review else [NOT_IN])

    return _save(config, run, md)


def _save(config, run: dict, md: list[str]) -> dict:
    path = config.scripts_dir / f"{run['season']}-{run['round']}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(md) + "\n", encoding="utf-8")
    return {"path": str(path), "run_id": run["id"], "version": run["version"], "state": EXPORTABLE[run["status"]]}
