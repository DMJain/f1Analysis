"""Web research: the Researcher agent, its questions, and the findings it leaves (spec: Source gate, Workflow step 3).

The Researcher is the only agent with web access: WebSearch plus the source gate's fetch tool (built-in WebFetch is
disallowed by the LLM runner). Every finding it returns is checked by `source_gate.validate` against this run's fetch
log and stored in `findings`; only verified ones are handed back to callers, scoring and publishing.

Judges run through `judge(ctx, agent, subject, inputs)`: it lets them return research requests, which the Researcher
answers (`ask`) before the judge re-runs, up to `research.max_extra_rounds`. Finding ids are cited as "F<id>".
"""

import json
import re
import sys
from dataclasses import replace
from datetime import date

from f1pipeline import llm, source_gate, storage

# §12 rows the round bundle can answer, by the bundle items that feed them (bundle["unknown"] lists missing items).
# A row is still unknown when none of its items were found. Rows not listed here always go to research.
ANSWERED_BY = {
    "Grid, results": ("results",),
    "Qualifying times": ("qualifying",),
    "Lap times": ("laps",),
    "Lap-by-lap positions": ("laps",),
    "Pit stops": ("pit_stops",),
    "Tyre compounds": ("timing_R",),
    "Sector times": ("timing_R",),
    "Practice long runs": ("timing_FP1", "timing_FP2", "timing_FP3"),
    "SC / VSC": ("timing_R",),
    "Weather": ("timing_R",),
    "Race-control messages": ("timing_R",),
    "Championship standings": ("driver_standings_before",),
    "Team radio": ("team_radio",),
}
NOT_RESEARCHABLE = ("Incident footage",)  # video: the eye test is the owner's
RULES = ("§10.2", "§10.3", "§14.3", "§15")  # pulled from the framework doc at run time

INSTRUCTIONS = """You are the Researcher for a retrospective rating of one Formula 1 round. You are the only agent that uses the web.
Answer each question with findings. Use WebSearch to find pages and the source gate `fetch` tool to read them: a page you
did not read with `fetch` can't be cited, and pages the tool refuses can't be used at all. Follow the framework rules below.

For each finding give: the question id it answers; kind "fact" (verifiable) or "claim" (someone's view); the statement;
the driver or team it is about (Jolpica id) and that subject's country (nationality); and every source, each with its URL
(exactly as fetched), tier (§10.2: 1 official, 2 technical/news, 3 interested statements, 4 opinion), outlet name, outlet
country, a direct quote from the page, the page date if shown, `cited_from` (the URL or domain the page credits for the
information, if any) and `wire` (Reuters, AP or AFP if it is wire copy). Wikipedia is only a pointer: follow its citation.
Owner observations are hints to check, not facts. If you find nothing usable for a question, leave it out.

Framework rules:
"""

SOURCE = {
    "type": "object",
    "properties": {
        "url": {"type": "string"}, "tier": {"type": "integer", "minimum": 1, "maximum": 4}, "outlet": {"type": "string"},
        "outlet_country": {"type": ["string", "null"]}, "quote": {"type": "string"}, "date": {"type": ["string", "null"]},
        "cited_from": {"type": ["string", "null"]}, "wire": {"type": ["string", "null"]},
    },
    "required": ["url", "tier", "outlet", "quote"],
}
SCHEMA = {
    "type": "object",
    "properties": {"findings": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "question": {"type": "integer"}, "kind": {"enum": ["fact", "claim"]}, "statement": {"type": "string"},
            "subject": {"type": ["string", "null"]}, "subject_country": {"type": ["string", "null"]},
            "sources": {"type": "array", "items": SOURCE},
        },
        "required": ["question", "kind", "statement", "sources"],
    }}},
    "required": ["findings"],
}


def checklist_questions(fw, bundle: dict) -> list[str]:
    """The §12 checklist items this round's bundle could not answer, so the era decides what is asked."""
    unknown = set(bundle.get("unknown") or [])
    questions = []
    for line in fw.section("§12").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) != 3 or cells[0] in ("Data item", "") or set(cells[0]) <= set("- "):
            continue
        item, feeds, source = cells
        if item.startswith(NOT_RESEARCHABLE):
            continue
        items = next((v for k, v in ANSWERED_BY.items() if item.startswith(k)), None)
        if items and not all(i in unknown for i in items):
            continue
        questions.append(f"{item} (feeds: {feeds}; usual source: {source})")
    return questions


def researcher(ctx) -> llm.Agent:
    fw = ctx.framework
    gate = {"command": sys.executable, "args": ["-m", "f1pipeline.source_gate", "--db", str(ctx.config.db_path),
                                                 "--numbers", str(ctx.config.numbers_path), "--run", str(ctx.run_id)]}
    return llm.Agent(name="researcher", prompt=INSTRUCTIONS + llm.rubric(fw, RULES), schema=SCHEMA,
                     tools=("WebSearch", "mcp__source_gate__fetch"), mcp_servers={"source_gate": gate}, role="research")


def observations(conn, season: int, rnd: int) -> list[str]:
    row = conn.execute("SELECT text FROM observations WHERE season = ? AND round = ?", (season, rnd)).fetchone()
    return [line.strip() for line in (row["text"] if row else "").splitlines() if line.strip()]


def initial(ctx, bundle: dict) -> list[dict]:
    """Workflow step 3: research the unknown checklist items, with the owner's observations as hints."""
    with storage.connect(ctx.config.db_path) as conn:
        notes = observations(conn, ctx.season, ctx.round) + ctx.facts
    questions = checklist_questions(ctx.framework, bundle) + [f"Owner observation (a hint to verify against sources): {n}" for n in notes]
    return ask(ctx, "initial", questions, notes)


def ask(ctx, batch: str, questions: list[str], notes: list[str] = ()) -> list[dict]:
    """Researcher answers questions; findings are validated and stored under batch. Returns the verified ones only."""
    with storage.connect(ctx.config.db_path) as conn:
        race = dict(conn.execute("SELECT name, date FROM rounds WHERE season = ? AND round = ?", (ctx.season, ctx.round)).fetchone())
    inputs = {"season": ctx.season, "round": ctx.round, "race": race["name"], "race_date": race["date"],
              "questions": [{"id": i, "question": q} for i, q in enumerate(questions, 1)]}
    out = ctx.agent(researcher(ctx), batch, inputs)
    return ctx.step("findings", batch, {"researcher": out, "notes": list(notes)},
                    lambda: _store(ctx, batch, questions, out["findings"], notes, date.fromisoformat(race["date"])),
                    on_copy=lambda conn, src: _copy(conn, src, ctx.run_id, batch))


def _copy(conn, src: int, run_id: int, batch: str) -> None:
    """A partial re-run reuses a findings step: copy that batch's rows, keeping their F-numbers (judgments cite them)."""
    cols = "batch, origin, question, kind, statement, subject, subject_country, tier, status, reasons, sources"
    conn.execute(f"INSERT INTO findings (run_id, {cols}, ref) SELECT ?, {cols}, COALESCE(ref, id) FROM findings WHERE run_id = ? AND batch = ? ORDER BY id",
                 (run_id, src, batch))


REQUESTS_NOTE = """

Research requests: if a judgment needs evidence the input lacks, return `research_requests` (questions for the
Researcher) and you will be re-run with what was found (`research.findings`). `research.rounds_left` says how many
re-runs are left; at 0, decide on what you have, or mark the category or session N/A with the cause."""


def judge(ctx, agent: llm.Agent, subject: str, inputs: dict) -> dict:
    """Run a judge, answering its research requests and re-running it, up to research.max_extra_rounds extra rounds.

    Returns its last output plus `low_confidence`: true when it still asked for research after the last round."""
    cap = ctx.framework.numbers["research"]["max_extra_rounds"]
    schema = {**agent.schema, "properties": {**agent.schema["properties"], "research_requests": {"type": "array", "items": {"type": "string"}}}}
    agent = replace(agent, prompt=agent.prompt + REQUESTS_NOTE, schema=schema)
    found, rnd = [], 0
    while True:
        out = ctx.agent(agent, subject, {**inputs, "research": {"rounds_left": cap - rnd, "findings": found}})
        asked = out.get("research_requests") or []
        if not asked or rnd == cap:
            return {**out, "low_confidence": bool(asked)}
        rnd += 1
        batch = f"{agent.name}:{subject}:{rnd}"
        with storage.connect(ctx.config.db_path) as conn:
            conn.execute("INSERT OR REPLACE INTO research_requests (run_id, batch, agent, subject, round, questions) VALUES (?, ?, ?, ?, ?, ?)",
                         (ctx.run_id, batch, agent.name, subject, rnd, json.dumps(asked)))
        found = found + [{k: f[k] for k in ("id", "kind", "statement", "subject")} for f in ask(ctx, batch, asked)]


def requests(conn, run_id: int) -> list[dict]:
    """Every research request of the run, with all the findings it produced (verified or not)."""
    found = all_findings(conn, run_id)
    return [{**dict(r), "questions": json.loads(r["questions"]), "findings": [f for f in found if f["batch"] == r["batch"]]}
            for r in conn.execute("SELECT * FROM research_requests WHERE run_id = ? ORDER BY rowid", (run_id,))]


def _store(ctx, batch, questions, found, notes, race_date) -> list[dict]:
    numbers = ctx.framework.numbers
    with storage.connect(ctx.config.db_path) as conn:
        conn.execute("DELETE FROM findings WHERE run_id = ? AND batch = ?", (ctx.run_id, batch))  # a retried step replaces its rows
        fetched = source_gate.fetch_log(conn, ctx.run_id)
        rows = [("research", source_gate.validate(numbers, f, fetched, race_date)) for f in found]
        rows += [("owner", {"kind": "claim", "statement": n, "tier": 3, "status": "unverified", "sources": [],
                            "reasons": ["owner observation: a Tier 3 claim until verified"]}) for n in notes]
        for origin, f in rows:
            q = f.get("question")
            conn.execute(
                "INSERT INTO findings (run_id, batch, origin, question, kind, statement, subject, subject_country, tier, status, reasons, sources)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (ctx.run_id, batch, origin, questions[q - 1] if isinstance(q, int) and 0 < q <= len(questions) else None, f["kind"],
                 f["statement"], f.get("subject"), f.get("subject_country"), f["tier"], f["status"], json.dumps(f["reasons"]), json.dumps(f["sources"])),
            )
        return verified(conn, ctx.run_id, batch)


def _row(r) -> dict:
    row = dict(r)
    ref = row.pop("ref")  # a finding copied into a partial re-run keeps its F-number
    return {**row, "id": f"F{ref or row['id']}", "reasons": json.loads(r["reasons"]), "sources": json.loads(r["sources"])}


def verified(conn, run_id: int, batch: str | None = None) -> list[dict]:
    """The only findings scoring, judges and publishing may use."""
    rows = conn.execute("SELECT * FROM findings WHERE run_id = ? AND status = 'verified' AND (? IS NULL OR batch = ?) ORDER BY id",
                        (run_id, batch, batch))
    return [_row(r) for r in rows]


# shortcut: verdicts are spotted by keyword (statement, the question it answers, its sources' URLs); upgrade when the researcher tags them
VERDICT = re.compile(r"steward|penalt|verdict|reprimand|investigat|summon|disqualif|licen[cs]e point|drive.through|stop.and.go|excluded", re.I)
VERDICT_SOURCE = re.compile(r"decision|infringement|offence|summons|steward", re.I)  # e.g. FIA "decision-document" PDFs


def is_verdict(text) -> bool:
    return bool(VERDICT.search(text or ""))


def without_verdicts(findings: list[dict]) -> list[dict]:
    """The findings an agent kept from the stewards' verdict may see (Events, Incident judge)."""
    return [f for f in findings if not is_verdict(f"{f.get('statement')} {f.get('question')}")
            and not any(VERDICT_SOURCE.search(s.get("url") or "") for s in f.get("sources") or [])]


def all_findings(conn, run_id: int) -> list[dict]:
    """Verified and unverified (incl. owner observations): for agents that check claims, never for scoring."""
    return [_row(r) for r in conn.execute("SELECT * FROM findings WHERE run_id = ? ORDER BY id", (run_id,))]


def sources_tab(conn, run_id: int) -> list[dict]:
    """Every finding of the run, with the judgments (step outputs) that cite its id."""
    outputs = conn.execute("SELECT step, subject, output FROM step_outputs WHERE run_id = ? AND status = 'succeeded'"
                           " AND step NOT IN ('researcher', 'findings')", (run_id,)).fetchall()
    return [{**f, "used_by": [{"step": o["step"], "subject": o["subject"]} for o in outputs if f'"{f["id"]}"' in (o["output"] or "")]}
            for f in all_findings(conn, run_id)]
