"""Owner feedback re-runs and calibration notes (spec: Workflow, feedback re-runs; Storage, feedback, calibration notes).

Feedback is a plain-English note on one rating (field score), its reason (one_liner, paragraph) or the race story (the
race row's paragraph). It makes a feedback re-run: a copy of the run in which only the item's subject (a driver, a team
or the race) is judged again: every council member scores that subject alone with the note as owner input, the outlier
re-check and the Chair redo it, and every other subject's scores and verdicts are copied from the parent (council.merge,
chair.merge); what reads their outputs (save, the Writer) re-runs on its own. A note marked fact goes to research as an
owner observation instead of to an agent.
"Remember" also saves it as a calibration note: scoped to an agent and optionally a circuit, team or driver, added to the
input of matching calls in runs made after it. Both live in their own tables and are never exported.
"""

import json
from datetime import UTC, datetime

from f1pipeline import runs

FIELDS = ("score", "one_liner", "paragraph")
COUNCIL = "council"  # the agent behind every score: every council member (council.member)
CHAIR = "chair"  # the agent behind every final score, why and paragraph (chair.drivers_agent, chair.round_agent)
SCOPE = ("agent", "circuit", "team", "driver")

FEEDBACK_NOTE = """

Owner feedback: `owner_feedback` holds the owner's notes on your last output for this item. Take them as owner input:
re-judge with them in mind, still citing the evidence, and say in your reasoning where they changed it."""

CALIBRATION_NOTE = """

Calibration notes: `calibration_notes` are the owner's standing rules for this kind of judgment. Apply them. They are
listed newest first; if two conflict, the newer one wins."""


def _now(config) -> str:
    return datetime.fromtimestamp(config.clock(), UTC).isoformat()


def give(config, conn, run_id: int, f: dict) -> dict:
    """Record feedback on an item of run_id and queue the feedback re-run. Returns {run_id, feedback_id, calibration_note_id}."""
    text = (f.get("text") or "").strip()
    if not text:
        raise runs.Refused(422, "feedback needs a written note")
    if f["field"] not in FIELDS:
        raise runs.Refused(422, f"feedback is on a rating's {', '.join(FIELDS)}")
    if not conn.execute("SELECT 1 FROM ratings WHERE run_id = ? AND kind = ? AND subject = ? AND session = ?",
                        (run_id, f["kind"], f["subject"], f["session"])).fetchone():
        raise runs.Refused(422, f"run {run_id} has no {f['kind']} rating {f['subject']} {f['session']}")
    remember = f.get("remember")
    if remember is not None and not (remember.get("agent") or "").strip():
        raise runs.Refused(422, "a calibration note is scoped to an agent")
    new = runs.rerun(config, conn, run_id, None, reason="feedback")["id"]
    note = None
    if remember is not None:
        note = conn.execute("INSERT INTO calibration_notes (text, agent, circuit, team, driver, from_run_id, created_at, updated_at)"
                            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (text, *[(remember.get(k) or "").strip() or None for k in SCOPE], new, _now(config), _now(config))).lastrowid
    fid = conn.execute("INSERT INTO feedback (run_id, on_run_id, kind, subject, session, field, text, fact, calibration_note_id, created_at)"
                       " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (new, run_id, f["kind"], f["subject"], f["session"], f["field"], text, int(bool(f.get("fact"))), note, _now(config))).lastrowid
    return {"run_id": new, "feedback_id": fid, "calibration_note_id": note}


def chain(conn, run_id: int) -> list[int]:
    """run_id and its re-run ancestors up to (not including) a fresh run: the versions whose feedback still applies."""
    ids, row = [], conn.execute("SELECT id, reason, parent_run_id FROM runs WHERE id = ?", (run_id,)).fetchone()
    while row and row["reason"] != "new":
        ids.append(row["id"])
        row = conn.execute("SELECT id, reason, parent_run_id FROM runs WHERE id = ?", (row["parent_run_id"],)).fetchone()
    return ids


def history(conn, run_id: int) -> list[dict]:
    """Every feedback that shaped this version, oldest first (the breakdown's feedback history)."""
    ids = chain(conn, run_id)
    rows = conn.execute(f"SELECT * FROM feedback WHERE run_id IN ({','.join('?' * len(ids))}) ORDER BY id", ids).fetchall()
    return [{**dict(r), "fact": bool(r["fact"])} for r in rows]


def subject_key(f: dict) -> str:
    """The feedback's subject as evidence packs and the council name it: a driver id, "team:<id>" or "race"."""
    return {"driver": f["subject"], "team": f"team:{f['subject']}"}.get(f["kind"], "race")


def behind(f: dict, agent: str, inputs: dict) -> bool:
    """Is this call behind feedback f's item: a council member's or the Chair's call that judges f's subject? Council calls
    and the Chair's round call name `teams` (and judge the race); the Chair's drivers call names only `drivers`."""
    if f["fact"] or agent not in (COUNCIL, CHAIR):  # a fact: research checks it instead
        return False
    if f["kind"] == "driver":
        return f["subject"] in (inputs.get("drivers") or [])
    return f["subject"] in (inputs.get("teams") or []) if f["kind"] == "team" else "teams" in inputs


def applicable(conn, run_id: int, circuit: str) -> list[dict]:
    """Active calibration notes made before this run, for this run's circuit or any; newest first."""
    rows = conn.execute("SELECT * FROM calibration_notes WHERE active = 1 AND from_run_id < ? AND (circuit IS NULL OR circuit = ?)"
                        " ORDER BY id DESC", (run_id, circuit)).fetchall()
    return [dict(r) for r in rows]


def matches(n: dict, agent: str, subject: str, inputs: dict) -> bool:
    if n["agent"] != agent:
        return False
    if n["team"] and not (inputs.get("team") == n["team"] or n["team"] in (inputs.get("teams") or []) or subject == f"team:{n['team']}"):
        return False
    return (not n["driver"] or inputs.get("driver") == n["driver"] or n["driver"] in (inputs.get("drivers") or [])  # a council call scores all
            or subject == n["driver"] or subject.startswith(f"{n['driver']}:"))


def notes(conn) -> list[dict]:
    """Settings: every calibration note, with the active ones it shares a scope with (a possible conflict)."""
    rows = [dict(r) for r in conn.execute("SELECT * FROM calibration_notes ORDER BY id")]
    scope = lambda n: tuple(n[k] for k in SCOPE)
    for n in rows:
        n["active"] = bool(n["active"])
        n["conflicts"] = [m["id"] for m in rows if m["id"] != n["id"] and m["active"] and n["active"] and scope(m) == scope(n)]
        n["warning"] = (f"same scope as note {', '.join(map(str, n['conflicts']))}: if they contradict, the newest one wins in prompts"
                        if n["conflicts"] else None)
    return rows


def update(config, conn, note_id: int, changes: dict) -> None:
    if not conn.execute("SELECT 1 FROM calibration_notes WHERE id = ?", (note_id,)).fetchone():
        raise runs.Refused(404, f"no calibration note {note_id}")
    if "text" in changes and not (changes["text"] or "").strip():
        raise runs.Refused(422, "a calibration note needs text")
    if "agent" in changes and not (changes["agent"] or "").strip():
        raise runs.Refused(422, "a calibration note is scoped to an agent")
    for k, v in changes.items():
        v = int(v) if k == "active" else (v or "").strip() or None
        conn.execute(f"UPDATE calibration_notes SET {k} = ?, updated_at = ? WHERE id = ?", (v, _now(config), note_id))
