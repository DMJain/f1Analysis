"""The season dossier (spec: stories 11-13, 28-32, Research outputs; framework §10, §15; glossary: Season dossier).

Built once per season by the season researcher, before the season's first run: the pecking order going in, driver moves
and debuts, team storylines, regulation changes, the points system, and each team's and driver's season context, every
claim with its URLs and tier. Claims whose only sources break the §15 rules are dropped by code (claims.keep). After each
run reaches review, the round's headline, podium and key results go into the season's running list of rated rounds.

A run waits for the dossier as its first stage (`season_dossier`, own budget, not part of the round's 15 minutes) and
saves a copy as it stood, with the earlier rounds only, in its round folder (`season_dossier.json`).
"""

import json
import threading
from datetime import UTC, datetime

from f1pipeline import claims, llm, storage
from f1pipeline.framework import load_framework

RULES = ("§10", "§15")
TOPICS = ("pecking_order", "driver_moves", "team_storylines", "regulations", "points_system", "team", "driver")
INSTRUCTIONS = """You are the season researcher for a retrospective rating of one Formula 1 season. Build the season dossier: the
context the season started with, as it stood before its first race (first_race_date). Search the web and read the pages you
cite; split the work across parallel subagents where that is faster.

Return claims on: the pecking order going in (topic pecking_order); driver moves and debuts, one claim for every driver who
changed team or made their F1 debut, champions included (driver_moves); team storylines
(team_storylines); regulation changes (regulations); the points system (points_system); and each team's and each driver's
season context (topic team or driver, with the team or driver as subject). Nothing from the season's own races.

Each claim: the statement; kind "fact" (verifiable) or "claim" (someone's view); the tier of its best source (§10.2); every
URL it rests on; the subject (driver or team id, or null); the source's date (YYYY-MM-DD, or null). Follow the source rules
below: never use a blocklisted source, published ratings, power rankings, verdict pieces, or pundit or YouTube reviews.

Framework sections (from the doc):
"""
SCHEMA = {"type": "object", "required": ["claims"], "properties": {"claims": {"type": "array", "items": {
    **claims.CLAIM, "required": ["topic", *claims.CLAIM["required"]],
    "properties": {"topic": {"enum": list(TOPICS)}, **claims.CLAIM["properties"]}}}}}

_lock = threading.Lock()  # one build at a time: a run waiting for the dossier and a rebuild from the admin


class DossierFailed(Exception):
    """The season research failed twice: the run waits (failed, resumable) until it is resumed."""


def researcher(fw) -> llm.Agent:
    # shortcut: "Task" is the Claude Code subagent tool name as of this writing; check it in the pilot run.
    return llm.Agent(name="season_researcher", prompt=INSTRUCTIONS + llm.rubric(fw, RULES), schema=SCHEMA,
                     tools=("WebSearch", "WebFetch", "Task"), role="season_research")


def build(config, fw, season: int, call) -> None:
    """Research the season and store its dossier; call(agent, inputs) runs the agent. Retried once, then DossierFailed."""
    with storage.connect(config.db_path) as conn:
        races = [dict(r) for r in conn.execute("SELECT round, name, date FROM rounds WHERE season = ? ORDER BY round", (season,))]
    asked = {"season": season, "first_race_date": races[0]["date"] if races else None, "calendar": races}
    error = None
    for _ in range(2):
        try:
            out = call(researcher(fw), asked)
            break
        except (llm.CallFailed, llm.InvalidOutput) as exc:
            error = exc
    else:
        raise DossierFailed(f"the season dossier for {season} failed twice ({type(error).__name__}: {error}); resume the run to retry it")
    kept, dropped = claims.keep(fw.numbers, out["claims"])
    dossier = {"season": season, "built_at": datetime.fromtimestamp(config.clock(), UTC).isoformat(),
               "claims": [{"id": f"S{i:03d}", **c} for i, c in enumerate(kept, 1)], "dropped": dropped}
    with storage.connect(config.db_path) as conn:
        conn.execute("INSERT INTO season_dossiers (season, dossier, status) VALUES (?, ?, 'ready')"
                     " ON CONFLICT DO UPDATE SET dossier = excluded.dossier, status = 'ready', error = NULL", (season, json.dumps(dossier)))


def get(conn, season: int) -> dict:
    """The season's dossier for the admin: status (none|building|ready|failed), error, claims, dropped claims, rated rounds."""
    row = conn.execute("SELECT * FROM season_dossiers WHERE season = ?", (season,)).fetchone()
    dossier = json.loads(row["dossier"]) if row and row["dossier"] else {}
    rounds = json.loads(row["rounds"]) if row else {}
    return {"season": season, "status": row["status"] if row and row["status"] else "none", "error": row and row["error"],
            "built_at": dossier.get("built_at"), "claims": dossier.get("claims", []), "dropped": dossier.get("dropped", []),
            "rounds": [rounds[k] for k in sorted(rounds, key=int)]}


def copy(config, season: int, rnd: int) -> dict | None:
    """The dossier as a run of round rnd sees it: the claims and the rated rounds before it (never later ones). None: not built."""
    with storage.connect(config.db_path) as conn:
        d = get(conn, season)
    if d["built_at"] is None:
        return None
    return {"season": season, "built_at": d["built_at"], "claims": d["claims"], "rounds": [r for r in d["rounds"] if r["round"] < rnd]}


def stage(ctx, inputs: dict) -> dict:
    """The season_dossier stage: the saved copy, building the dossier first when the season has none."""
    if inputs["dossier"] is not None:
        return inputs["dossier"]
    with _lock:
        if copy(ctx.config, ctx.season, ctx.round) is None:  # a rebuild may have finished it while this run waited
            build(ctx.config, ctx.framework, ctx.season, lambda agent, asked: ctx.agent(agent, "season", asked))
    return copy(ctx.config, ctx.season, ctx.round)


def rebuild(config, season: int) -> None:
    """Rebuild in the background (admin). The old dossier stays until the new one is stored; finished runs keep their copy."""
    with storage.connect(config.db_path) as conn:
        conn.execute("INSERT INTO season_dossiers (season, status) VALUES (?, 'building')"
                     " ON CONFLICT DO UPDATE SET status = 'building', error = NULL", (season,))

    def work():
        with _lock:
            try:
                build(config, load_framework(config.doc_path, config.numbers_path), season, lambda agent, asked: llm.call(config, agent, "season", asked))
            except Exception as exc:  # recorded for the admin; the thread has no one else to tell
                with storage.connect(config.db_path) as conn:
                    conn.execute("UPDATE season_dossiers SET status = 'failed', error = ? WHERE season = ?", (f"{type(exc).__name__}: {exc}", season))

    threading.Thread(target=work, daemon=True, name=f"season-dossier-{season}").start()


def record_round(config, run_id: int) -> None:
    """Put a reviewed run's round into its season's running list, replacing that round's earlier entry. Idempotent: ticket
    08 calls it again when the headline is set or edited. The headline is the run's `headline` field once it exists."""
    from f1pipeline import runs  # runs imports this module for its stage

    with storage.connect(config.db_path) as conn:
        run = dict(conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone())
        sheet = runs.sheet_of(conn, run_id) or {"drivers": {}, "facts": []}
        name = conn.execute("SELECT name FROM rounds WHERE season = ? AND round = ?", (run["season"], run["round"])).fetchone()
        classified = {(f["session"], f["subject"]): f["value"] for f in sheet["facts"] if f["kind"] == "classification" and f["value"]}

        def who(d):
            return {"driver": d, "name": sheet["drivers"].get(d, {}).get("name"), "team": sheet["drivers"].get(d, {}).get("team")}

        def order(session):
            return sorted((d for s, d in classified if s == session), key=lambda d: classified[(session, d)]["position"])

        race = order("race")
        entry = {"round": run["round"], "name": name and name["name"], "run_id": run_id, "headline": run.get("headline"),
                 "podium": [{"position": i, **who(d)} for i, d in enumerate(race[:3], 1)],
                 "key_results": {"pole": (q := order("qualifying")) and who(q[0]),
                                 "did_not_finish": [who(d) for d in race if not _finished(classified[("race", d)])]}}
        conn.execute("INSERT INTO season_dossiers (season) VALUES (?) ON CONFLICT DO NOTHING", (run["season"],))
        conn.execute("UPDATE season_dossiers SET rounds = json_set(rounds, ?, json(?)) WHERE season = ?",
                     (f'$."{run["round"]}"', json.dumps(entry), run["season"]))


def _finished(row: dict) -> bool:
    status = row.get("status") or ""
    return not row.get("did_not_start") and (status == "Finished" or status.startswith("+"))
