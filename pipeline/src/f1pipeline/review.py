"""The owner's review actions on a round (spec: Admin screens, Round review; Storage, overrides; Scoring, order).

- override: a new score (1-10) with a reason. The computed value stays in the breakdown (`review.computed`).
- eye test: ±0.5 or ±1 with a reason on a rated score, after rounding, may pass the cap, clamped to 1-10.
- edit: new text for one field (one_liner, paragraph; the race row's headline, which lives on the run and goes into the
  season dossier's list of rounds; the video script and article, which the site doesn't show, so they change in place
  even on a published run); no re-run.
Every action is a row in `overrides` (old and new kept). Each score stands alone: the weekend is a judgment of its
own (§11), not recomputed from the sessions. On a published run an action goes to a new version (a copy of it) that needs publishing again.
Partial re-runs live in runs.rerun; `finish` ends every run's workflow and carries the parent's actions forward.
"""

import json
from datetime import UTC, datetime

from f1pipeline import readers, runs, scoring, season_dossier, storage, writer
from f1pipeline.framework import load_framework

EYE_TEST = (-1, -0.5, 0.5, 1)
WRITTEN = ("script", "article")  # the race row's edits of the Writer's texts, applied when read (readers.writing)
TEXT_FIELDS = ("one_liner", "paragraph", "headline", *WRITTEN)  # headline: the race row's edit, kept on the run (runs.headline)
CHANGED = "check: underlying value changed"


def act(config, conn, run_id: int, a: dict) -> int:
    """Record one action; returns the run it applies to (a new version when run_id is published)."""
    run = runs.get_run(conn, run_id)
    if run["status"] not in ("needs_review", "published"):
        raise runs.Refused(409, f"run {run_id} is {run['status']}; act on a run that needs review or is published")
    row = conn.execute("SELECT * FROM ratings WHERE run_id = ? AND kind = ? AND subject = ? AND session = ?",
                       (run_id, a["kind"], a["subject"], a["session"])).fetchone()
    if row is None:
        raise runs.Refused(422, f"run {run_id} has no {a['kind']} rating {a['subject']} {a['session']}")
    value, reason = a.get("value"), (a.get("reason") or "").strip()
    if a["action"] == "edit":
        if a.get("field") not in TEXT_FIELDS or not isinstance(value, str):
            raise runs.Refused(422, f"an edit sets a text field ({', '.join(TEXT_FIELDS)})")
        if a["field"] == "headline" and (a["kind"] != "race" or not value.strip()):
            raise runs.Refused(422, "the headline is the race's, and needs words")
        if a["field"] in WRITTEN:
            written = readers.writing(conn, run_id)
            if a["kind"] != "race" or written is None or not value.strip():
                raise runs.Refused(422, f"the {a['field']} is the race's, on a run the Writer wrote, and needs words")
            value = value.replace("\r\n", "\n")  # a browser's textarea
            field, old = a["field"], written[a["field"]]
        else:
            field, old = a["field"], run["headline"] if a["field"] == "headline" else row[a["field"]]
    else:
        if not reason:
            raise runs.Refused(422, f"an {a['action'].replace('_', ' ')} needs a written reason")
        if a["action"] == "override" and not (isinstance(value, (int, float)) and 1 <= value <= 10):
            raise runs.Refused(422, "an override is a score from 1 to 10")
        if a["action"] == "eye_test":
            if value not in EYE_TEST:
                raise runs.Refused(422, "the eye test moves a score by ±0.5 or ±1")
            if row["status"] != scoring.RATED:
                raise runs.Refused(422, f"no eye test on an {row['status']} score")
        field, old = "score", (json.loads(row["breakdown"]).get("review") or {}).get("computed", {}).get("score", row["score"])
    target = run_id if run["status"] == "needs_review" or field in WRITTEN else runs.rerun(config, conn, run_id, None)["id"]  # the published one never changes
    conn.execute("INSERT INTO overrides (run_id, kind, subject, session, action, field, old, new, reason, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (target, a["kind"], a["subject"], a["session"], a["action"], field, json.dumps(old), json.dumps(value), reason or None,
                  datetime.fromtimestamp(config.clock(), UTC).isoformat()))
    if target == run_id:
        refresh(conn, load_framework(config.doc_path, config.numbers_path).numbers, run_id)
        if field == "headline":
            conn.commit()  # record_round reads the run on its own connection
            season_dossier.record_round(config, run_id)
    return target


def actions(conn, run_id: int) -> list[dict]:
    rows = conn.execute("SELECT * FROM overrides WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()
    return [{**dict(r), "old": json.loads(r["old"]), "new": json.loads(r["new"])} for r in rows]


COMPARED = ("status", "score", "one_liner", "paragraph", "review")


def compare(conn, a: int, b: int) -> dict:
    """Two versions of a round side by side: per rating its score and reasons in each, and which of them differ."""
    def rows(run_id):
        out = {}
        for r in conn.execute("SELECT * FROM ratings WHERE run_id = ? ORDER BY rowid", (run_id,)):
            out[(r["kind"], r["subject"], r["session"])] = {"name": r["name"], "status": r["status"], "score": r["score"], "one_liner": r["one_liner"],
                                                            "paragraph": r["paragraph"], "review": json.loads(r["breakdown"]).get("review")}
        return out
    ra, rb = rows(a), rows(b)
    keys = list(dict.fromkeys([*ra, *rb]))
    return {"a": runs.get_run(conn, a), "b": runs.get_run(conn, b), "rows": [
        {"kind": k, "subject": s, "session": x, "name": (ra.get((k, s, x)) or rb[(k, s, x)])["name"], "a": ra.get((k, s, x)), "b": rb.get((k, s, x)),
         "changed": [f for f in COMPARED if (ra.get((k, s, x)) or {}).get(f) != (rb.get((k, s, x)) or {}).get(f)]} for k, s, x in keys]}


def refresh(conn, n: dict, run_id: int) -> None:
    """Re-derive the run's ratings from their computed values and every action (carried ones first, then the owner's in order)."""
    latest, edits = {}, []
    for a in conn.execute("SELECT * FROM overrides WHERE run_id = ? ORDER BY carried_from IS NULL, id", (run_id,)):
        if a["action"] == "edit":
            edits.append(a)
        else:
            latest[(a["kind"], a["subject"], a["session"], a["action"])] = a
    rows = conn.execute("SELECT kind, subject, session, status, score, breakdown FROM ratings WHERE run_id = ?", (run_id,)).fetchall()
    for r in rows:  # each score stands alone: the weekend is judged whole (§11), never recomputed from the sessions
        key = (r["kind"], r["subject"], r["session"])
        bd = json.loads(r["breakdown"])
        computed = bd.pop("review", {}).get("computed") or {"status": r["status"], "score": r["score"]}
        status, score, bd = _apply(n, computed, bd, latest.get((*key, "override")), latest.get((*key, "eye_test")))
        conn.execute("UPDATE ratings SET status = ?, score = ?, breakdown = ? WHERE run_id = ? AND kind = ? AND subject = ? AND session = ?",
                     (status, score, json.dumps(bd), run_id, *key))
    for a in edits:
        if a["field"] in WRITTEN:
            continue
        if a["field"] == "headline":  # the run's, not a rating's
            conn.execute("UPDATE runs SET headline = ? WHERE id = ?", (json.loads(a["new"]), run_id))
            continue
        conn.execute(f"UPDATE ratings SET {a['field']} = ? WHERE run_id = ? AND kind = ? AND subject = ? AND session = ?",
                     (json.loads(a["new"]), run_id, a["kind"], a["subject"], a["session"]))


def _apply(n, computed, bd, override, eye):
    """§ Scoring order: the eye test after rounding (may pass the cap), clamp again; an override replaces the score."""
    if not (override or eye):
        return computed["status"], computed["score"], bd
    status, score = computed["status"], computed["score"]
    if eye and status == scoring.RATED:
        score = score + json.loads(eye["new"])
        cap = (bd.get("start") or {}).get("cap")
        if cap is not None and not n["eye_test"]["may_exceed_cap"]:
            score = min(score, cap)
        score = scoring.clamp(n, score)
    if override:
        status, score = scoring.RATED, scoring.half(json.loads(override["new"]))
    note = lambda a, key: a and {key: json.loads(a["new"]), "reason": a["reason"], "check": a["check_note"]}
    return status, score, {**bd, "review": {"computed": computed, "override": note(override, "score"), "eye_test": note(eye, "value")}}


def finish(ctx) -> None:
    """The last workflow step. A copied output the replay never reused is stale (its inputs changed), so it goes; a
    re-run carries its parent's actions forward, marked when the value they acted on changed underneath."""
    with storage.connect(ctx.config.db_path) as conn:
        conn.execute("DELETE FROM step_outputs WHERE run_id = ? AND copied_from IS NOT NULL", (ctx.run_id,))
        conn.execute("UPDATE runs SET calibration_notes = ? WHERE id = ?", (json.dumps(sorted(ctx.notes_used)), ctx.run_id))
        run = runs.get_run(conn, ctx.run_id)
        if run["reason"] == "new" or run["parent_run_id"] is None:
            return
        conn.execute("DELETE FROM overrides WHERE run_id = ? AND carried_from IS NOT NULL", (ctx.run_id,))  # a resumed run carries them again
        first = {}
        for a in conn.execute("SELECT * FROM overrides WHERE run_id = ? ORDER BY carried_from IS NULL, id", (run["parent_run_id"],)).fetchall():
            key = (a["kind"], a["subject"], a["session"])
            first.setdefault((*key, a["field"]), a["old"])  # the value the first action on it saw
            if a["field"] in WRITTEN:
                now = [(readers.writing(conn, ctx.run_id) or {}).get(a["field"])]
            else:
                now = (conn.execute("SELECT headline FROM runs WHERE id = ?", (ctx.run_id,)) if a["field"] == "headline" else
                       conn.execute(f"SELECT {a['field']} FROM ratings WHERE run_id = ? AND kind = ? AND subject = ? AND session = ?", (ctx.run_id, *key))).fetchone()
            old = json.loads(first[(*key, a["field"])])
            if a["field"] == "article" and now and now[0]:  # its score tables follow the ratings: only the prose is compared
                now, old = [writer.SCORES.sub("", now[0])], writer.SCORES.sub("", old)
            changed = now is None or json.dumps(now[0]) != json.dumps(old)
            conn.execute("INSERT INTO overrides (run_id, kind, subject, session, action, field, old, new, reason, carried_from, check_note, created_at)"
                         " SELECT ?, kind, subject, session, action, field, old, new, reason, id, ?, created_at FROM overrides WHERE id = ?",
                         (ctx.run_id, CHANGED if changed else None, a["id"]))
        refresh(conn, ctx.framework.numbers, ctx.run_id)
