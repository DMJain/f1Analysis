"""The Auditor, the one fix pass and the Audit tab (spec: Agents, Auditor; Workflow steps 12-13; framework §10.1).

- `auditor` (subject `draft`): reads the full draft (every judgment and every piece of writing, each labelled with the
  agent and subject that produced it) and returns issues against the §10.1 bias controls, each tied to an agent, a
  subject and a field.
- Fix pass: the rating steps (8-11) run again with each issue attached to its agent's call (RunContext.fixes). Every
  call is saved by input hash, so only the flagged calls and what depends on them (score, writing) are redone.
- Re-check (subject `recheck`): the Auditor looks once more at the fixed draft. What it still finds is stored open
  (an issue the fix pass created too); nothing loops again. No issues on the first look: no fix pass, no re-check.
"""

import json

from f1pipeline import llm, storage

AGENTS = ("driver_judge", "team_judge", "race_judge", "writer")  # shortcut: only steps 8-11 are re-run; earlier agents' issues need a re-run by the owner
CONTROLS = ("name_swap", "uncited_claim", "sentiment_as_evidence", "hindsight", "teammates_side_by_side", "double_counted_mistake",
            "result_bias", "champion_halo", "fandom_nationality", "recency", "narrative")
RUBRIC = ("§1", "§5", "§10.1")

INSTRUCTIONS = """You are the Auditor. Check this draft of a retrospective Formula 1 round rating against the bias controls
below before the owner reviews it. Each item is one judgment or one piece of writing, labelled with the agent and subject
that produced it. Report an issue only where the item breaks a control:
- name_swap: would the score or text change with another driver's or team's name (reputation, not data)?
- uncited_claim: a claim with no citation, or a citation that doesn't back it;
- sentiment_as_evidence: fan, press or team sentiment used as evidence;
- hindsight: a decision judged on its outcome rather than on what was known at the time;
- teammates_side_by_side: teammates not rated side by side, or equal machinery not confirmed;
- double_counted_mistake: one mistake deducted (or blamed) more than once;
- result_bias, champion_halo, fandom_nationality, recency, narrative ("his title year").
For each issue give the item's agent and subject exactly as labelled, the field (a dotted path inside the item), the
control, what is wrong, and cites (dotted paths into the input). An empty list is the right answer for a clean draft.
On a re-check, `previous_issues` were sent back for one fix: report every issue the fixed draft still has, old or new.

Framework rules:
"""

FIX_NOTE = """

The Auditor flagged your previous output: `audit_issues` in the input lists each issue (field, control, problem). Fix
them in this answer; change nothing else."""

CITES = {"type": "array", "items": {"type": "string"}, "minItems": 1}
SCHEMA = {"type": "object", "required": ["issues"], "properties": {"issues": {"type": "array", "items": {
    "type": "object", "required": ["agent", "subject", "field", "control", "problem", "cites"], "properties": {
        "agent": {"enum": list(AGENTS)}, "subject": {"type": "string"}, "field": {"type": "string"},
        "control": {"enum": list(CONTROLS)}, "problem": {"type": "string"}, "cites": CITES}}}}}


def run(ctx, rate) -> None:
    """Steps 12-13: audit the draft, one fix pass (rate() again with the issues attached), re-check, store."""
    agent = llm.Agent("auditor", INSTRUCTIONS + llm.rubric(ctx.framework, RUBRIC), SCHEMA)
    first = _look(ctx, agent, "draft", {})
    recheck = []
    if first:
        ctx.fixes = {}
        for i in first:
            ctx.fixes.setdefault((i["agent"], i["subject"]), []).append(i)
        rate()
        ctx.fixes = {}
        recheck = _look(ctx, agent, "recheck", {"previous_issues": first})
    key = lambda i: (i["agent"], i["subject"], i["field"])
    still = {key(i) for i in recheck}
    rows = [(i, "open" if key(i) in still else "resolved", False) for i in first]
    rows += [(i, "open", True) for i in recheck if key(i) not in {key(x) for x in first}]
    with storage.connect(ctx.config.db_path) as conn:
        conn.execute("DELETE FROM audit_issues WHERE run_id = ?", (ctx.run_id,))  # a resumed run rewrites its rows
        for n, (i, status, new) in enumerate(rows, start=1):
            conn.execute("INSERT INTO audit_issues (run_id, id, agent, subject, field, control, problem, cites, status, new) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (ctx.run_id, n, i["agent"], i["subject"], i["field"], i["control"], i["problem"], json.dumps(i["cites"]), status, new))


def _look(ctx, agent, look, extra) -> list[dict]:
    with storage.connect(ctx.config.db_path) as conn:
        items = draft(conn, ctx.run_id)
    labels = {(x["agent"], x["subject"]) for x in items}
    check = lambda out: (bad := [i for i in out["issues"] if (i["agent"], i["subject"]) not in labels]) and \
        f"these issues name an agent and subject that aren't in the draft: {[(i['agent'], i['subject']) for i in bad]}"
    agent = llm.Agent(agent.name, agent.prompt, agent.schema, check=check)
    return ctx.agent(agent, look, {"rated": f"audit:{look}", "items": items, **extra})["issues"]


def draft(conn, run_id: int) -> list[dict]:
    """Every judgment and every piece of writing of the run, each labelled with the agent call (agent, subject) that made it."""
    items = []
    for r in conn.execute("SELECT * FROM ratings WHERE run_id = ? ORDER BY kind, rowid", (run_id,)):  # by kind: drivers and teams are stored in parallel
        notes = json.loads(r["notes"])
        writing = notes.pop("writing", None)
        kind, subject, session = r["kind"], r["subject"], r["session"]
        judge, writer = {"driver": (f"{subject}:{session}", subject), "team": (f"team:{subject}",) * 2, "race": ("race", "race")}[kind]
        who = {"kind": kind, "name": r["name"], "team": r["team"], "session": session}
        if not (kind == "driver" and session == "weekend"):  # the weekend is code over the sessions
            items.append({"agent": f"{kind}_judge", "subject": judge, **who, "status": r["status"], "score": r["score"],
                          "confidence": r["confidence"], "judgment": notes, "breakdown": json.loads(r["breakdown"])})
        if writing:
            items.append({"agent": "writer", "subject": writer, **who, "writing": writing})
    return items


def tab(conn, run_id: int) -> dict:
    """The Audit tab: every issue (open or resolved by the fix pass) and every low-confidence rating. Nothing is hidden."""
    issues = [{**dict(r), "cites": json.loads(r["cites"]), "new": bool(r["new"])}
              for r in conn.execute("SELECT * FROM audit_issues WHERE run_id = ? ORDER BY id", (run_id,))]
    low = [dict(r) for r in conn.execute("SELECT kind, subject, session, name, status, score FROM ratings WHERE run_id = ? AND confidence = 'low' ORDER BY rowid", (run_id,))]
    return {"open": sum(i["status"] == "open" for i in issues), "issues": issues, "low_confidence": low}
