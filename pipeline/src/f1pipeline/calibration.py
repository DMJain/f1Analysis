"""Calibration comparison (spec: Calibration comparison, story 86).

Compares a run with the calibration reference for its round: the score tables at the end of the six chat models'
reviews in `calibration/` and the adjudicated `calibration/verdicts.md`. "Within one point" is |run − six-model
median| ≤ 1 (inclusive). Not to be confused with owner calibration *notes* (feedback.py).

Command line: `uv run --directory pipeline python -m f1pipeline.calibration <run_id>`.
"""

import re
import sqlite3
import statistics
import sys
import unicodedata
from pathlib import Path

DIR = Path(__file__).resolve().parents[3] / "calibration"
# file slugs as they are in the folder, typos included; (year, slug) -> round
SLUGS = {(2010, "bahrain"): 1, (2010, "bharain"): 1, (2010, "abu-dhabi"): 19, (2011, "canadian"): 7, (2012, "canadian"): 7,
         (2021, "emilia-romagna"): 2, (2021, "sao-paulo"): 19, (2021, "abu-dhabi"): 22, (2021, "abu-dhani"): 22}
ROUNDS = {(season, rnd) for (season, _), rnd in SLUGS.items()}
COLUMNS = ("kind", "name", "team", "qualifying", "sprint", "race", "weekend")
HEADER = re.compile(r"^\|?\s*Kind\s*[\t|]\s*Name", re.I)
FILE = re.compile(r"^(\d{4})-(.+?)_{1,2}(.+?)(?: copy)?\.md$")


def _cell(text: str):
    text = text.strip()
    return None if text == "" else "NR" if text.upper() == "NR" else float(text)


def table(text: str) -> list[dict]:
    """The score table at the end of one review: tab-separated or a Markdown pipe table, the last header wins."""
    lines = text.splitlines()
    start = max(i for i, line in enumerate(lines) if HEADER.match(line))
    rows = []
    for line in lines[start + 1:]:
        if not line.strip() or re.match(r"^\|\s*:?-", line):
            continue
        cells = line.split("\t") if "\t" in line else line.strip().strip("|").split("|")
        cells = [c.strip() for c in cells] + [""] * (7 - len(cells))
        rows.append({"kind": cells[0].lower(), "name": cells[1], "team": cells[2]} | {c: _cell(v) for c, v in zip(COLUMNS[3:], cells[3:7])})
    return rows


def tables(season: int, rnd: int, folder: Path = DIR) -> dict[str, list[dict]] | None:
    """{model: rows} for one round, or None when the round has no calibration files."""
    found = {}
    for path in folder.glob("*.md"):
        m = FILE.match(path.name)
        if m and SLUGS.get((int(m[1]), m[2])) == rnd and int(m[1]) == season:
            found[m[3]] = table(path.read_text(encoding="utf-8"))
    return found or None


def _plain(name: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c)).lower().strip()


def driver_key(name: str) -> str:
    """Surname without accents: unique within every calibration round ("Bruno di Grassi" and "Lucas di Grassi" match)."""
    return re.sub(r"\s+jr\.?$", "", _plain(name)).split()[-1]


def team_key(name: str) -> str:
    """"Red Bull-Renault", "Red Bull Racing", "red_bull" -> "red"; "BMW Sauber" -> "sauber"; "Team Lotus" -> "lotus"."""
    return re.sub(r"^(bmw|team) ", "", _plain(name).split("-")[0].replace("_", " ")).split()[0]


VERDICTS = DIR / "verdicts.md"
ROUND_HEADING = re.compile(r"^## (\d{4}) .*\(round (\d+)")
NAME = r"(?:(?:di|de|la|d')\s)*[A-ZÀ-Þ][\w'’-]*"
NAMES = rf"(?:The race|{NAME}(?: {NAME})?(?:(?:, | and ){NAME}(?: {NAME})?)*)"
NUM = r"(\d+(?:\.\d)?)"
ABOUT = re.compile(rf"(?<![\w'’])(?P<names>{NAMES})(?:'s weekend)?(?: is| are)?(?: rated)? about {NUM}(?: to {NUM})?")
SESSIONS = re.compile(rf"(?<![\w'’])(?P<name>{NAME}): (?P<list>(?:(?:qualifying|sprint|race|weekend) {NUM}(?:, )?)+)")
NR = re.compile(rf"(?<![\w'’])(?P<name>{NAME})\b[^.]*?: (?P<session>qualifying|sprint|race|weekend) NR")


def parse_verdicts(path: Path = VERDICTS) -> dict[tuple[int, int], dict[str, dict]]:
    """Score verdicts from the **Scores** bullets: {(season, round): {key: {session: (low, high) | "NR"}}}.

    "X is about 8.5" and "X is about 8.5 to 9" are weekend verdicts (team and race too); "X: sprint 8.5, race 6, weekend 7"
    gives each session; "...: race NR" an NR. Key is the surname (`driver_key`), a one-word team, or "race".
    shortcut: a team verdict is matched by its last word, so a two-word team ("Red Bull") would not match; none exist yet.
    """
    out: dict = {}
    current = None
    in_scores = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if m := ROUND_HEADING.match(line):
            current, in_scores = out.setdefault((int(m[1]), int(m[2])), {}), False
        elif line.startswith("**") or line.startswith("## "):
            in_scores = line.startswith("**Scores**")
        elif current is not None and in_scores and line.startswith("- "):
            for m in ABOUT.finditer(line):
                low = float(m[2])
                for name in re.split(r", | and ", m["names"]):
                    key = "race" if name == "The race" else driver_key(name)
                    current.setdefault(key, {})["weekend"] = (low, float(m[3]) if m[3] else low)
            for m in SESSIONS.finditer(line):
                for session, value in re.findall(rf"(qualifying|sprint|race|weekend) {NUM}", m["list"]):
                    current.setdefault(driver_key(m["name"]), {})[session] = (float(value), float(value))
            for m in NR.finditer(line):
                current.setdefault(driver_key(m["name"]), {})[m["session"]] = "NR"
    return out


def parse_facts(path: Path = VERDICTS, folder: Path = DIR) -> list[dict]:
    """The **Facts** bullets of verdicts.md, one fact each, for tests to use as recorded research answers and number checks.

    Each: {id "2010-1-01", season, round, text, uncertain (marked *(uncertain)* or *(likely)*), numbers (as written),
    subjects (drivers by surname, teams by name, as named in the round's calibration tables, in order of mention)}.
    """
    out, current, in_facts = [], None, False
    for line in path.read_text(encoding="utf-8").splitlines():
        if m := ROUND_HEADING.match(line):
            current, in_facts, n, names = (int(m[1]), int(m[2])), False, 0, {}
            for rows in tables(*current, folder).values():
                for r in rows:
                    if r["kind"] == "team":
                        names.setdefault(_plain(r["name"].split("-")[0]), _team_id(r["name"]))
                    elif r["kind"] == "driver":
                        names.setdefault(driver_key(r["name"]), driver_key(r["name"]))
        elif line.startswith("**") or line.startswith("## "):
            in_facts = line.startswith("**Facts**")
        elif current is not None and in_facts and line.startswith("- "):
            text = line[2:].strip()
            plain = _plain(text)
            found = sorted((m.start(), subject) for name, subject in names.items()
                           if (m := re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", plain)))
            subjects = list(dict.fromkeys(s for _, s in found))
            n += 1
            out.append({"id": f"{current[0]}-{current[1]}-{n:02d}",
                        "season": current[0], "round": current[1], "text": text,
                        "uncertain": bool(re.search(r"\*\((uncertain|likely)\)\*", text)),
                        "numbers": re.findall(r"\d+:\d{2}(?:\.\d+)?|\d+(?:\.\d+)?", text.replace("Gemini 3.1", "Gemini")),
                        "subjects": subjects})
    return out


def _team_id(name: str) -> str:
    """Display team name -> id like the run's ("Force India-Mercedes" -> "force_india"; "BMW Sauber" -> "sauber")."""
    return re.sub(r"^(bmw|team) ", "", _plain(name.split("-")[0])).removesuffix(" racing").replace(" ", "_")


def _within_verdict(run, verdict):
    if run is None or verdict is None:
        return None
    if run == "NR" or verdict == "NR":
        return run == verdict
    return verdict[0] - 0.5 <= run <= verdict[1] + 0.5  # "about X" is X give or take half a point


def _key(kind: str, name: str) -> str:
    return "race" if kind == "race" else team_key(name) if kind == "team" else driver_key(name)


def _within(run, median, verdict):
    if run == "NR" or median is None:  # NR against a number is a miss unless the verdict says NR
        return run == "NR" and (median is None or verdict == "NR")
    return abs(run - median) <= 1


def report(season: int, rnd: int, ratings: list[dict], folder: Path = DIR, verdicts: dict | None = None) -> dict | None:
    """Per driver (weekend), team and the race: the run's score, six-model median and range, the verdict, within one point.

    `ratings` are rows shaped like the `ratings` table (kind, subject, session, name, team, status, score).
    None when the round has no calibration files.
    """
    found = tables(season, rnd, folder)
    if found is None:
        return None
    said = (verdicts if verdicts is not None else parse_verdicts()).get((season, rnd), {})
    run = {(r["kind"], _key(r["kind"], r["name"] if r["kind"] == "driver" else r["subject"])): r for r in ratings
           if r["session"] == ("weekend" if r["kind"] == "driver" else "race")}
    scores: dict[tuple, dict] = {}
    for model_rows in found.values():
        for r in model_rows:
            k = (r["kind"], _key(r["kind"], r["name"]))
            scores.setdefault(k, {"name": r["name"], "cells": []})["cells"].append(r["weekend"])
    rows = []
    for (kind, key), ref in scores.items():
        numbers = [c for c in ref["cells"] if isinstance(c, float)]
        median = statistics.median(numbers) if numbers else None
        mine = run.get((kind, key))
        score = None if mine is None else "NR" if mine["status"] != "rated" else mine["score"]
        verdict = said.get(key, {}).get("weekend")
        rows.append({"kind": kind, "subject": mine["subject"] if mine else key, "name": mine["name"] if mine else ref["name"],
                     "run": score, "median": median, "low": min(numbers, default=None), "high": max(numbers, default=None),
                     "models": len(ref["cells"]), "nr": ref["cells"].count("NR"), "verdict": verdict,
                     "offset": score - median if isinstance(score, float) and median is not None else None,
                     "within": None if score is None else _within(score, median, verdict),
                     "within_verdict": _within_verdict(score, verdict)})
    drivers = [r for r in rows if r["kind"] == "driver" and r["run"] is not None]
    offsets = [r["offset"] for r in drivers if r["offset"] is not None]
    count = sum(r["within"] for r in drivers)
    misses = sorted((r for r in rows if r["within"] is False), key=lambda r: (-(abs(r["offset"]) if r["offset"] is not None else 10), r["subject"]))
    teams = [r for r in rows if r["kind"] == "team" and r["run"] is not None]
    return {"season": season, "round": rnd, "models": sorted(found), "rows": rows,
            "within": {"count": count, "of": len(drivers), "share": count / len(drivers) if drivers else None},
            "teams_within": {"count": sum(bool(r["within"]) for r in teams), "of": len(teams)},
            # verdicts.md is the acceptance reference: a miss against it is a failure whatever the median says
            "verdict_misses": [r for r in rows if r["within_verdict"] is False],
            "mean_offset": statistics.mean(offsets) if offsets else None, "misses": misses[:5]}


def for_run(conn: sqlite3.Connection, run_id: int, folder: Path = DIR) -> dict | None:
    """The report for one stored run; None when there is no such run or its round has no calibration files."""
    run = conn.execute("SELECT season, round FROM runs WHERE id = ?", (run_id,)).fetchone()
    if run is None:
        return None
    ratings = [dict(r) for r in conn.execute("SELECT kind, subject, session, name, team, status, score FROM ratings WHERE run_id = ?", (run_id,))]
    rep = report(run["season"], run["round"], ratings, folder)
    return rep and rep | {"run_id": run_id}


def _score(value) -> str:
    return "-" if value is None else value if isinstance(value, str) else f"{value:g}"


def text(rep: dict) -> str:
    """The report as plain text for the command line."""
    w = rep["within"]
    lines = [f"{rep['season']} round {rep['round']}, run {rep['run_id']}: {w['count']} of {w['of']} drivers within one point of the "
             f"six-model median ({w['share']:.0%}), mean offset {rep['mean_offset']:+.2f}", "",
             f"{'kind':<7}{'name':<26}{'run':>5}{'median':>8}{'range':>10}{'verdict':>10}  within"]
    for r in rep["rows"]:
        verdict = r["verdict"] if r["verdict"] in (None, "NR") else "-".join(_score(v) for v in dict.fromkeys(r["verdict"]))
        lines.append(f"{r['kind']:<7}{r['name']:<26}{_score(r['run']):>5}{_score(r['median']):>8}{_score(r['low']) + '-' + _score(r['high']):>10}"
                     f"{_score(verdict):>10}  {'-' if r['within'] is None else 'yes' if r['within'] else 'NO'}")
    t = rep["teams_within"]
    lines.insert(1, f"{t['count']} of {t['of']} teams within one point; verdicts missed: "
                    + (", ".join(f"{r['name']} {_score(r['run'])} (verdict {'-'.join(_score(v) for v in dict.fromkeys(r['verdict'])) if r['verdict'] != 'NR' else 'NR'})"
                                 for r in rep["verdict_misses"]) or "none"))
    misses = ", ".join(f"{m['name']} {m['offset']:+g}" if m["offset"] is not None else f"{m['name']} {_score(m['run'])}" for m in rep["misses"])
    return "\n".join(lines + ["", f"Biggest misses: {misses}"])


def main(argv: list[str] | None = None) -> int:
    """`python -m f1pipeline.calibration <run_id> [--data-dir DIR]`, or `--facts` to print the verdict-facts fixture."""
    import argparse
    import json

    from f1pipeline import storage
    from f1pipeline.app import Config  # here, not at the top: app imports this module

    parser = argparse.ArgumentParser(prog="python -m f1pipeline.calibration", description="Compare a run with the calibration files of its round.")
    parser.add_argument("run_id", type=int, nargs="?")
    parser.add_argument("--data-dir", type=Path, help="pipeline data folder (default: $F1_DATA_DIR or <repo>/data)")
    parser.add_argument("--facts", action="store_true", help="print the facts settled in verdicts.md as JSON")
    args = parser.parse_args(argv)
    if args.facts:
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps({"note": "Facts settled in calibration/verdicts.md, written by python -m f1pipeline.calibration --facts. "
                                  "Tests use them as recorded research answers and number-check cases.", "facts": parse_facts()},
                         ensure_ascii=False, indent=1))
        return 0
    if args.run_id is None:
        parser.error("give a run id")
    config = Config(data_dir=args.data_dir) if args.data_dir else Config()
    with storage.connect(config.db_path) as conn:
        run = conn.execute("SELECT season, round FROM runs WHERE id = ?", (args.run_id,)).fetchone()
        rep = for_run(conn, args.run_id)
    if rep is None:
        print(f"no run {args.run_id}" if run is None else f"no calibration files for {run['season']} round {run['round']}", file=sys.stderr)
        return 1
    print(text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
