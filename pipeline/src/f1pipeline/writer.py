"""The Writer: the race story, the video script and the long-form article from the Chair's verdicts (spec: Writer; stories
64-68; ADR 0004), and the evidence file, built by code.

The Writer (role writer, Haiku) runs in the round folder with file tools only and reads chair.json, voice.md and the
evidence packs. It adds no facts: the checks stage after it tests every number it wrote against the data sheet. Two calls in
parallel: the story (the race story, "what should have happened", a line per driver, team and stewarding decision, and three
things a casual viewer missed) and the article. The video script is assembled by code from those parts and the Chair's
verdicts (`script`), drivers in finishing order, after the checks have corrected the texts.

The evidence file is every claim of the Chair and the council with its sources: each fact ID resolved to its data-sheet fact,
each ledger or dossier ID to its entry (with URLs). Code builds it from their references; the AI never writes it.

Stage output (writer.json in the round folder):
  {story, should_have_happened, drivers: [{driver, line}], teams: [{team, line}], stewarding: [{decision, line}],
   missed: [3 lines], article, order: [driver ids, finishing order],
   evidence_file: [{claim, by: "chair" | "council:<member>", path | subject, sources: [{id, ...the fact or entry} | {id, missing: true}]}],
   log: [{part, reason}]}
"""

import re
from concurrent.futures import ThreadPoolExecutor

from f1pipeline import council, llm, weekend

ID = re.compile(r"\b[DWSILCR]\d{3}\b")  # data-sheet facts, weekend and season dossier claims, ledger entries
STORY_WORDS, ARTICLE_WORDS = (300, 500), (2000, 3000)

INTRO = """You are the Writer, writing the {part} for one Formula 1 round, reviewed retrospectively.

The Chair's verdicts are final. chair.json in your working directory (the round folder) holds every score's final score
and why, the paragraphs, the team and race verdicts, the stewarding verdicts, the Benchmark divergences, three things a
casual viewer missed and the headline. Read it, voice.md (the owner's voice: write in it) and the evidence packs
(manifest.json, packs/) with your file tools (Read, Grep, Glob); you have no web access.

Write like a fan telling a friend about the race, not a report: start with what the weekend meant (a debut, a comeback, a
milestone, the title: `milestones` in your input are settled by code from the results history, so use them as written),
then how it was won and lost. Lead with the winner and
the story people remember; luck and failures are part of it, never the opening. Vary the sentences, use drivers' names
(never "they" for one driver), give opinions the verdicts back up, and skip lists of positions and numbers that say nothing.

Add no facts. Every claim, number, position, lap, gap and time must come from chair.json or the evidence as written there;
code checks every number against the data sheet and removes what doesn't match. Never change a verdict or a score. No loaded
words ("robbed", "gifted", "choked"): say what happened and who owned it.

"""

STORY = """Write:
- story: the race story, {lo} to {hi} words in the owner's spoken voice. It opens the video.
- should_have_happened: the Benchmark's moments (chair.json benchmark) told for the video: lap, who, the better call, the cost.
- drivers: one spoken line for every driver in `order` (finishing order), from their Chair verdict.
- teams: one line for every team in `teams`, from its Chair verdict.
- stewarding: one line for every decision in `stewarding` (by its R id), giving the Chair's verdict.
- missed: the three things a casual viewer missed (chair.json missed), one line each.
"""

ARTICLE = """Write article: a long-form review of about {lo} to {hi} words for Substack, in the owner's voice, in Markdown with
section headings: the story of the race, the drivers, the teams, the stewarding, what should have happened and what a casual
viewer missed.
"""


def _obj(props):
    return {"type": "object", "required": list(props), "additionalProperties": False, "properties": props}


TEXT = {"type": "string", "minLength": 1}


def story_agent() -> llm.Agent:
    line = lambda key: {"type": "array", "items": _obj({key: {"type": "string"}, "line": TEXT})}
    schema = _obj({"story": TEXT, "should_have_happened": TEXT, "drivers": line("driver"), "teams": line("team"), "stewarding": line("decision"),
                   "missed": {"type": "array", "items": TEXT}})
    return llm.Agent(name="writer", prompt=INTRO.format(part="race story and video script lines") + STORY.format(lo=STORY_WORDS[0], hi=STORY_WORDS[1]),
                     schema=schema, role="writer")


def article_agent() -> llm.Agent:
    return llm.Agent(name="writer", prompt=INTRO.format(part="long-form article") + ARTICLE.format(lo=ARTICLE_WORDS[0], hi=ARTICLE_WORDS[1]),
                     schema=_obj({"article": TEXT}), role="writer")


def order(sheet: dict) -> list[str]:
    """Drivers in the race's classified order; anyone without a race classification after them."""
    pos = {f["subject"]: f["value"]["position"] for f in sheet["facts"] if f["kind"] == "classification" and f["session"] == "race" and f["value"]}
    return sorted(sheet["drivers"], key=lambda d: (d not in pos, pos.get(d, 0)))


def run(ctx, inputs: dict) -> dict:
    chair = inputs["chair"]
    sheet = weekend.sheet(inputs["data_sheet"], inputs["weekend_research"])
    finish = order(sheet)
    asked = {"chair": {"file": "chair.json", "sha256": council.sha(chair)}, "voice": "voice.md", "evidence": {"manifest": "manifest.json"},
             "headline": chair["headline"], "order": finish, "teams": sorted(chair["teams"]),
             "stewarding": [v["decision"] for v in chair["stewarding"]],
             "milestones": [{"id": f["id"], "subject": f["subject"], "statement": f["value"]["statement"]} for f in sheet["facts"] if f["kind"] == "milestone" and f["value"]]}
    calls = [(story_agent(), "story"), (article_agent(), "article")]
    with ThreadPoolExecutor(max_workers=2) as pool:
        told, art = pool.map(lambda c: ctx.agent(c[0], c[1], asked), calls)
    log = [{"part": part, "reason": f"{n} words, asked for {lo}-{hi}"} for part, text, (lo, hi) in
           (("story", told["story"], STORY_WORDS), ("article", art["article"], ARTICLE_WORDS)) if not lo <= (n := len(text.split())) <= hi]
    # only the subjects asked about, once each
    lines = lambda part, key, want: list({x[key]: x for x in told[part] if x[key] in want}.values())
    out = {"story": told["story"], "should_have_happened": told["should_have_happened"],
           "drivers": lines("drivers", "driver", finish), "teams": lines("teams", "team", chair["teams"]),
           "stewarding": lines("stewarding", "decision", asked["stewarding"]),
           "missed": told["missed"][:3], "article": art["article"], "order": finish,
           "evidence_file": evidence_file(chair, inputs["council"]["members"], sheet, inputs["weekend_research"], inputs["season_dossier"]),
           "log": log}
    return out


# --- the prose in a Chair or Writer output -----------------------------------------------------------------------------

# Keys whose string values are prose someone wrote (any string under "categories", and the Writer's missed lines, too).
PROSE = {"why", "paragraph", "car_potential", "on_course_result", "luck_removed", "reason", "merits", "reasoning", "normal_procedure",
         "learned_later", "note", "what", "ideal", "cost", "point", "headline", "integrity_flag", "story", "should_have_happened", "line", "article"}
SKIP = {"log", "precedents", "evidence_file", "order", "council", "first", "nr", "rechecks"}  # code's, research's or the members' text
CONTEXT = ("driver", "team", "subject")  # keys naming who a text is about


def texts(out, path: str = "", about: frozenset = frozenset()):
    """Yield (path, text, about) for every piece of prose in a Chair or Writer output. path: "/"-joined keys and list
    indexes ("scores/3/why", "drivers/alonso/paragraph"); about: the driver and team ids its path names. A stewarding
    verdict's `what` is research's decision text, not the Chair's, so it isn't included."""
    if isinstance(out, dict):
        about = about | {out[k] for k in CONTEXT if isinstance(out.get(k), str)}
        for k, v in out.items():
            p = f"{path}/{k}" if path else k
            if k in SKIP or (k == "what" and path.startswith("stewarding/")):
                continue
            if isinstance(v, str):
                if k in PROSE or path.endswith("categories"):
                    yield p, v, about
            else:
                yield from texts(v, p, about | {k})
    elif isinstance(out, list):
        for i, v in enumerate(out):
            if isinstance(v, str) and path.endswith("missed"):
                yield f"{path}/{i}", v, about
            elif not isinstance(v, str):
                yield from texts(v, f"{path}/{i}", about)


def put(out, path: str, text: str) -> None:
    """Replace the text at path (as texts gives it) in place."""
    *head, last = path.split("/")
    for k in head:
        out = out[int(k)] if isinstance(out, list) else out[k]
    out[int(last) if isinstance(out, list) else last] = text


# --- the evidence file -------------------------------------------------------------------------------------------------

def evidence_file(chair: dict, members: dict, sheet: dict, research: dict, season: dict) -> list[dict]:
    """Every claim of the Chair and the council that cites something, with each cited ID resolved to its fact or entry."""
    known = {f["id"]: f for f in sheet["facts"]}
    for part in ("dossier", "incidents", "luck", "calls", "stewarding"):
        known |= {x["id"]: x for x in research.get(part) or []}
    known |= {x["id"]: x for x in (season or {}).get("claims") or []}
    claims = []

    def add(text, ids, by, **where):
        ids = list(dict.fromkeys([*ids, *ID.findall(text)]))
        if ids:
            claims.append({"claim": text, "by": by, **where, "sources": [{"id": i, **known[i]} if i in known else {"id": i, "missing": True} for i in ids]})

    extra = {f"scores/{i}/why": s["fact_ids"] for i, s in enumerate(chair["scores"])}
    extra |= {f"missed/{i}/point": m["ids"] for i, m in enumerate(chair["missed"])}
    extra |= {f"stewarding/{i}/reasoning": [v["decision"]] for i, v in enumerate(chair["stewarding"])}
    for path, text, _ in texts(chair):
        add(text, extra.get(path, ()), "chair", path=path)
    for m, a in members.items():
        for kind, rows in (("driver", a.get("drivers") or []), ("team", a.get("teams") or []), ("race", [a["race"]] if a.get("race") else [])):
            for r in rows:
                for e in r.get("evidence") or []:
                    add(e["point"], e["ids"], f"council:{m}", subject=r.get("driver") or (f"team:{r['team']}" if kind == "team" else "race"))
    return claims


# --- the video script --------------------------------------------------------------------------------------------------

def script(chair: dict, written: dict, sheet: dict) -> str:
    """The video script in Markdown: headline, race story, what should have happened, driver lines in finishing order, team
    lines, stewarding verdicts, three things a casual viewer missed. A subject the Writer gave no line keeps the Chair's why."""
    final = {(r["kind"], r["subject"]): r for r in chair["scores"] if r["session"] in ("weekend", "race")}
    score = lambda key: (lambda r: "NR" if r is None or r["status"] != "rated" else f"{r['score']:g}")(final.get(key))
    why = lambda key: (final.get(key) or {}).get("why") or ""
    said = {k: {x[key]: x["line"] for x in written[k]} for k, key in (("drivers", "driver"), ("teams", "team"), ("stewarding", "decision"))}
    names = sheet["drivers"]
    md = [f"# {chair['headline'] or 'No headline'}", "", "## Race story", "", written["story"], "",
          "## What should have happened", "", written["should_have_happened"], ""]
    md += [f"- Lap {b['lap']}, {b['who']}: {b['what']} Better: {b['ideal']} Cost: {b['cost']}" for b in chair["benchmark"]]
    md += ["", "## Drivers (finishing order)", ""]
    md += [f"{i}. **{names.get(d, {}).get('name', d)}** ({names.get(d, {}).get('team', '')}), {score(('driver', d))}: "
           f"{said['drivers'].get(d) or why(('driver', d))}" for i, d in enumerate(written["order"], 1) if ("driver", d) in final]
    md += ["", "## Teams", ""] + [f"- **{t}**, {score(('team', t))}: {said['teams'].get(t) or why(('team', t))}" for t in sorted(chair["teams"])]
    md += ["", "## Stewarding verdicts", ""] + ([f"- {v['decision']}, {v['session']} lap {v['lap']} ({', '.join(v['drivers'])}): {v['what']}. "
                                                f"Verdict: {v['verdict']}. {said['stewarding'].get(v['decision']) or v['reasoning']}"
                                                for v in chair["stewarding"]] or ["No stewarding decisions."])
    md += ["", "## Three things you missed", ""] + [f"- {x}" for x in written["missed"]]
    return "\n".join(md) + "\n"


def params(ctx) -> dict:
    return {"guidance": ctx.guidance()}
