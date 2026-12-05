"""The Writer: the race story, the video script and the long-form article from the Chair's verdicts (spec: Writer; stories
64-68; ADR 0004), and the evidence file, built by code.

The Writer (role writer) runs in the round folder with file tools only and reads chair.json, voice.md and the evidence
packs, and writes from the story editor's brief (story_editor.py). It adds no facts: the checks stage tests every number it
wrote. Draft, critique, rewrite: the story, the article and the short-form scripts are drafted in parallel, one critique reads
all three, and each part with notes is rewritten. The video script is assembled by code from those parts and the Chair's
verdicts (`script`), scores grouped by storyline, after the checks have corrected the texts.

The evidence file is every claim of the Chair and the council with its sources: each fact ID resolved to its data-sheet fact,
each ledger or dossier ID to its entry (with URLs). Code builds it from their references; the AI never writes it.

With `lean_writing` on (numbers file; ADR 0006) it is one call instead (`lean_agent`): the voice guide, the verdicts and the
code-built brief are in its input, it chooses the storylines, and the checks stage adds the score tables to the article.

Stage output (writer.json in the round folder):
  {story, should_have_happened, others: [{driver, line}], storylines: [{title, drivers, teams}], missed: [3 lines], article, shorts: [{headline, line}], order: [driver ids, finishing order],
   evidence_file: [{claim, by: "chair" | "council:<member>", path | subject, sources: [{id, ...the fact or entry} | {id, missing: true}]}],
   log: [{part, reason}]}
"""

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from f1pipeline import council, llm, story_editor, weekend
from f1pipeline import milestones as milestones_module  # `milestones` below is the sheet's

ID = re.compile(r"\b[DWSILCRKN]\d{3}\b")  # data-sheet facts, dossier claims, ledger entries, stakes (K) and audience claims (N)
STORY_WORDS, ARTICLE_WORDS, SHORT_WORDS = (300, 500), (2000, 3000), (60, 100)

OPENING = """You are the Writer, writing {part} for one Formula 1 round, reviewed retrospectively.
"""

FILES = """
The Chair's verdicts are final. chair.json in your working directory (the round folder) holds every score's final score
and why, the paragraphs, the team and race verdicts, the stewarding verdicts, the Benchmark divergences, three things a
casual viewer missed and the headline. Read it, voice.md (the owner's voice: write in it) and the evidence packs
(manifest.json, packs/) with your file tools (Read, Grep, Glob); you have no web access.
"""

TONE = """
Write like a funny, well-informed fan telling a friend about the race, not a report. voice.md has an edited piece: that is
the standard to match. Its raw transcript shows how the owner talks and what they care about, not how to structure anything.
"""

BRIEFED = """
The brief: `brief` in your input is the story editor's choice for this round. Its storylines (wanted, obstacle, outcome,
why it mattered) are what you are telling, the first one the spine. Pick no other angles. `stakes` and `audience` say why
anyone cared: the standings, how the season ended, what people expected and how the race was received. Use them to make a
result matter, and use `milestones` (settled by code from the results history) as written. Never list them as a roll call.
"""

RULES = """
Hook: open on one concrete moment, contrast or stake that is true (a champion back, a leader's car failing), then explain.
No greeting, no "let's start with", no "there was a lot going on". The ending must deliver what the hook promised.

Connect: tell it as cause and effect ("so", "but", "which meant"), one thread running into the next. End a section on the
question the next one answers. Return to the opening image at the end. Never move on with "other than that", "the other
thing", "one more thing" or "in the midfield".

Humour: dry wit and playful comparisons from what actually happened, about one a section, aimed at cars, calls and luck.
Never invent a quote, thought, radio message or event for a joke, and never joke about injury.

Use drivers' names. Never "they", "their" or "them" for one driver: use the pronoun the evidence and voice.md use ("he" for a
male driver).

Sound human: vary sentence length; no "not X but Y", no forced groups of three, no tidy one-line morals, no "that said",
"to be fair" more than once, no dashes as punctuation. Never mention the Chair, the council, the Benchmark, scores being "split" or the
data sheet.

Add no facts. Every claim, number, position, lap, gap and time must come from chair.json, the evidence, the dossiers or your input as written there;
code checks every number against the data sheet and removes what doesn't match. Never change a verdict or a score. No loaded
words ("robbed", "gifted", "choked"): say what happened and who owned it.

"""

INTRO = OPENING.replace("{part}", "the {part}") + FILES + TONE + BRIEFED + RULES

LEAN = """
Everything you need is in your input: answer from it without opening any file. `chair` is the Chair's final verdicts (it stands
for chair.json below) and `brief.results` has every driver's grid, finish, teammate gaps, score, why and paragraph; scores and
verdicts are final. `voice` is voice.md (the owner's voice: write in it). `brief.candidates` are storyline candidates ranked by
code, strongest first, each with its drivers' verdicts and fact IDs (never write an ID in a text).
"""

LEAN_BRIEF = """
First choose `storylines`: one to five, from the candidates, never more. A storyline is a person or team who wanted something,
what got in the way, how it ended and why it mattered. Choose by what was at stake and what a viewer will care about, and
join candidates that belong to the same fight. The first is the spine of the video. Every driver id in `order` appears
exactly once, in one storyline's `drivers` or in `others` with one spoken line on their weekend. Below, "the brief's
storylines" are the ones you chose and "brief.others" your `others`. Use `stakes` (the standings and how the season ended) and
`milestones` (settled by code from the results history, used as written) to make a result matter, never as a roll call.
"""

STORY = """Write:
- story: the race story, {lo} to {hi} words in the owner's spoken voice. It opens the long video: the first three sentences are
  the hook, the open question it raises and what is at stake, never announced ("here is what you'll learn"). Tell the brief's
  storylines, weaving them as cause and effect rather than one block after another, and say in passing why each driver in
  them did well or badly: their scores are on screen, so don't read them out. Ask the viewer for one thing at most, at the end.
- should_have_happened: a short spoken passage on the two or three Benchmark moments (chair.json benchmark) that changed the
  result or touch a storyline, never all of them: lap, who, the better call, the cost, told as one thread, not a list.
- others: one short spoken line for every driver in `brief.others`, from their Chair verdict.
- missed: the three things a casual viewer missed (chair.json missed), one line each.
"""

ARTICLE = """Write article: a long-form review of {lo} to {hi} words (a hard limit) for Substack, in the owner's voice, in Markdown.
Open with the hook, no heading above it. Headings are specific and playful, never "The drivers" or "The teams". Cover the
story of the race, the drivers, the teams, the stewarding (one line if there was none), what should have happened and what a
casual viewer missed. Build it on the brief's storylines, not one block per driver or team: a driver in a storyline is told
there, one in `brief.others` gets a sentence. Each section adds something new; never retell a moment already told. End on the season ahead, from the
dossier or the verdicts, with no predictions presented as fact.
"""

SHORTS = """Write shorts: three to five scripts for vertical videos (Shorts, Reels), each about {lo} to {hi} spoken words, in the
owner's voice. Each is one idea that makes sense alone to someone who missed the race: a first sentence that stops the
scroll, one turn, a clean payoff that loops back to the first line. No greeting, no "in this video", at most a five-word
call to action. Each comes from a different storyline of the brief (one may be the thing everyone missed).
For each give headline (the on-screen text, under eight words, worded differently from the first spoken sentence) and line
(the spoken script).
"""


CRITIC = """You are the script editor of a Formula 1 review. Read voice.md (the edited piece is the standard) and chair.json
in your working directory. Your input has the brief the Writer wrote from and its drafts of the story, article and shorts.

Be a demanding editor. For each part, give the few changes that would most improve it, most important first, each naming
the sentence and what to do instead: a weak or announced opening; a storyline whose want, obstacle, outcome or stake is
missing; a list or roll call where a story should be; events retold; flat or forced jokes; sentences that sound written by
a machine or a report; an ending that doesn't answer the hook; claims the brief or verdicts don't support. Never ask for a
new fact or a changed verdict. An empty list for a part that needs nothing.
"""

REWRITE = """
This is the rewrite. `draft` is your earlier answer and `notes` is your editor's. Fix what the notes name, keep what works,
and return the whole answer again in the same shape. The rules above still apply.
"""


def _obj(props):
    return {"type": "object", "required": list(props), "additionalProperties": False, "properties": props}


TEXT = {"type": "string", "minLength": 1}


def story_agent() -> llm.Agent:
    others = {"type": "array", "items": _obj({"driver": {"type": "string"}, "line": TEXT})}
    schema = _obj({"story": TEXT, "should_have_happened": TEXT, "others": others, "missed": {"type": "array", "items": TEXT}})
    return llm.Agent(name="writer", prompt=INTRO.format(part="race story and video script lines") + STORY.format(lo=STORY_WORDS[0], hi=STORY_WORDS[1]),
                     schema=schema, role="writer")


def article_agent() -> llm.Agent:
    return llm.Agent(name="writer", prompt=INTRO.format(part="long-form article") + ARTICLE.format(lo=ARTICLE_WORDS[0], hi=ARTICLE_WORDS[1]),
                     schema=_obj({"article": TEXT}), role="writer")


def shorts_agent() -> llm.Agent:
    return llm.Agent(name="writer", prompt=INTRO.format(part="short-form scripts") + SHORTS.format(lo=SHORT_WORDS[0], hi=SHORT_WORDS[1]),
                     schema=_obj({"shorts": {"type": "array", "items": _obj({"headline": TEXT, "line": TEXT})}}), role="writer")


def critic_agent() -> llm.Agent:
    notes = {"type": "array", "items": TEXT}
    return llm.Agent(name="writer", prompt=CRITIC, schema=_obj({"story": notes, "article": notes, "shorts": notes}), role="writer")


def lean_agent(ids, teams) -> llm.Agent:
    editor = story_editor.editor_agent(ids, teams).schema["properties"]  # the storyline shape both paths share
    others = _obj({"driver": editor["others"]["items"]["properties"]["driver"], "line": TEXT})
    short = {"type": "array", "items": _obj({"headline": TEXT, "line": TEXT})}
    schema = _obj({"storylines": editor["storylines"], "others": {"type": "array", "items": others}, "story": TEXT, "should_have_happened": TEXT,
                   "missed": {"type": "array", "items": TEXT}, "article": TEXT, "shorts": short})
    parts = (STORY.format(lo=STORY_WORDS[0], hi=STORY_WORDS[1]) + "\n" + ARTICLE.format(lo=ARTICLE_WORDS[0], hi=ARTICLE_WORDS[1]) +
             "Code adds the score tables under the article: write none.\n\n" + SHORTS.format(lo=SHORT_WORDS[0], hi=SHORT_WORDS[1]))
    prompt = OPENING.format(part="everything") + LEAN + TONE + LEAN_BRIEF + RULES + parts
    return llm.Agent(name="writer", prompt=prompt, schema=schema, role="writer")


def milestones(sheet: dict) -> list[dict]:
    return [{"id": f["id"], "subject": f["subject"], "statement": f["value"]["statement"]} for f in sheet["facts"] if f["kind"] == "milestone" and f["value"]]


def draft_and_rewrite(ctx, asked: dict, log: list[dict]) -> dict:
    """{part: the Writer's answer}: drafts in parallel, one critique of all three, then a rewrite of each part with notes.
    A failed critique or rewrite keeps the draft, logged: the loop only ever improves on a round that already has one."""
    agents = {"story": story_agent(), "article": article_agent(), "shorts": shorts_agent()}
    with ThreadPoolExecutor(max_workers=3) as pool:
        drafts = dict(zip(agents, pool.map(lambda p: ctx.agent(agents[p], p, asked), agents)))
    failed = lambda part, exc: log.append({"part": part, "reason": f"kept the draft: {type(exc).__name__}: {exc}"})
    try:
        notes = ctx.agent(critic_agent(), "critique", {"brief": asked["brief"], "voice": "voice.md", "drafts": drafts})
    except (llm.CallFailed, llm.InvalidOutput) as exc:
        failed("critique", exc)
        return drafts

    def rewrite(part):
        if not notes[part]:
            return drafts[part]
        agent = replace(agents[part], prompt=agents[part].prompt + REWRITE)
        try:
            return ctx.agent(agent, f"{part}:rewrite", {**asked, "draft": drafts[part], "notes": notes[part]})
        except (llm.CallFailed, llm.InvalidOutput) as exc:
            failed(part, exc)
            return drafts[part]

    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(zip(agents, pool.map(rewrite, agents)))


def order(sheet: dict) -> list[str]:
    """Drivers in the race's classified order; anyone without a race classification after them."""
    pos = {f["subject"]: f["value"]["position"] for f in sheet["facts"] if f["kind"] == "classification" and f["session"] == "race" and f["value"]}
    return sorted(sheet["drivers"], key=lambda d: (d not in pos, pos.get(d, 0)))


def one_pass(ctx, chair: dict, edit: dict, sheet: dict, finish: list[str]) -> tuple[dict, dict]:
    """The lean Writer's one call: (its answer, the brief it chose, each driver exactly once)."""
    voice = ctx.config.voice_path.read_text(encoding="utf-8") if ctx.config.voice_path.exists() else None
    rows = {(r["kind"], r["subject"]): r for r in chair["scores"] if r["session"] == "race"}
    verdict = lambda key: {k: rows[key][k] for k in ("status", "score", "why")} if key in rows else {}
    asked = {"season_opener": ctx.round == 1, "headline": chair["headline"], "order": finish, "voice": voice,
             "brief": {"candidates": edit["candidates"], "results": edit["results"]}, "stakes": edit["stakes"], "milestones": milestones(sheet),
             "chair": {"teams": [{"team": t, **verdict(("team", t)), **v} for t, v in chair["teams"].items()],
                       "race": {**verdict(("race", "race")), **(chair["race"] or {})},
                       "stewarding": [{k: v for k, v in x.items() if k != "precedents"} for x in chair["stewarding"]],
                       **{k: chair[k] for k in ("benchmark", "missed")}}}
    got = ctx.agent(lean_agent(sheet["drivers"], {v["team"] for v in sheet["drivers"].values()}), "all", asked)
    return got, story_editor.brief(got, finish, "line")


def run(ctx, inputs: dict) -> dict:
    chair, edit = inputs["chair"], inputs["story_editor"]
    sheet = weekend.sheet(inputs["data_sheet"], inputs["weekend_research"])
    finish = order(sheet)
    log: list[dict] = []
    if "candidates" in edit:  # lean: the story editor stage built the brief by code
        got, chosen = one_pass(ctx, chair, edit, sheet, finish)
        return _written(inputs, edit, sheet, finish, log, chosen, got, got, got, chosen["others"])
    brief = {"storylines": edit["storylines"], "others": edit["others"]}
    asked = {"chair": {"file": "chair.json", "sha256": council.sha(chair)}, "voice": "voice.md", "evidence": {"manifest": "manifest.json"},
             "season_opener": ctx.round == 1, "headline": chair["headline"], "order": finish, "brief": brief,
             "stakes": edit["stakes"], "audience": edit["audience"], "milestones": milestones(sheet)}
    got = draft_and_rewrite(ctx, asked, log)
    return _written(inputs, edit, sheet, finish, log, edit, got["story"], got["article"], got["shorts"], got["story"]["others"])


def _written(inputs, edit, sheet, finish, log, chosen, told, art, short, said) -> dict:
    """The stage output, the same for both paths. chosen: the brief written from; said: the lines for drivers outside it."""
    chair = inputs["chair"]
    log += [{"part": part, "reason": f"{n} words, asked for {lo}-{hi}"} for part, text, (lo, hi) in
            (("story", told["story"], STORY_WORDS), ("article", art["article"], ARTICLE_WORDS)) if not lo <= (n := len(text.split())) <= hi]
    rest = {x["driver"] for x in chosen["others"]}
    return {"story": told["story"], "should_have_happened": told["should_have_happened"],
            "others": list({x["driver"]: x for x in said if x["driver"] in rest}.values()),  # only those asked about, once each
            "storylines": [{k: s[k] for k in ("title", "drivers", "teams")} for s in chosen["storylines"]],
            "missed": told["missed"][:3], "article": art["article"], "shorts": short["shorts"][:5], "order": finish,
            "evidence_file": evidence_file(chair, inputs["council"]["members"], sheet, inputs["weekend_research"], inputs["season_dossier"],
                                           edit["stakes"] + edit["audience"]),
            "log": log}


# --- the prose in a Chair or Writer output -----------------------------------------------------------------------------

# Keys whose string values are prose someone wrote (any string under "categories", and the Writer's missed lines, too).
PROSE = {"why", "paragraph", "car_potential", "on_course_result", "luck_removed", "reason", "merits", "reasoning", "normal_procedure",
         "learned_later", "note", "what", "ideal", "cost", "point", "headline", "integrity_flag", "story", "should_have_happened", "line", "article"}
SKIP = {"log", "precedents", "evidence_file", "order", "storylines", "council", "first", "nr", "rechecks"}  # code's, research's or the members' text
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

def evidence_file(chair: dict, members: dict, sheet: dict, research: dict, season: dict, brief: list[dict] = ()) -> list[dict]:
    """Every claim of the Chair and the council that cites something, with each cited ID resolved to its fact or entry."""
    known = {f["id"]: f for f in [*sheet["facts"], *brief]}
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
    """The video script in Markdown: headline, race story, what should have happened, then the scores on screen grouped by
    storyline (the story already told them), one spoken line for everyone else (the Chair's why if the Writer gave none),
    team scores and stewarding verdicts on screen, three things a casual viewer missed."""
    final = {(r["kind"], r["subject"]): r for r in chair["scores"] if r["session"] in ("weekend", "race")}
    score = lambda key: (lambda r: "NR" if r is None or r["status"] != "rated" else f"{r['score']:g}")(final.get(key))
    why = lambda key: (final.get(key) or {}).get("why") or ""
    said = {x["driver"]: x["line"] for x in written["others"]}
    names = sheet["drivers"]
    name = lambda d: names.get(d, {}).get("name", d)
    team = milestones_module._name
    card = lambda kind, ids, label: " · ".join(f"{label(x)} {score((kind, x))}" for x in ids if (kind, x) in final)
    md = [f"# {chair['headline'] or 'No headline'}", "", "## Race story", "", written["story"], "",
          "## What should have happened", "", written["should_have_happened"], ""]
    md += ["## Scores by storyline (on screen)"]
    told = set()
    for s in written["storylines"]:
        told |= set(s["drivers"])
        cards = [c for c in (card("driver", s["drivers"], name), card("team", s["teams"], team)) if c]
        md += ["", f"### {s['title']}", "", " · ".join(cards)]
    rest = [d for d in written["order"] if d not in told and ("driver", d) in final]
    if rest:
        md += ["", "## Everyone else", ""] + [f"- **{name(d)}** {score(('driver', d))}: {said.get(d) or why(('driver', d))}" for d in rest]
    md += ["", "## Teams (on screen)", "", card("team", sorted(chair["teams"]), team)]
    md += ["", "## Stewarding verdicts (on screen)", ""] + ([f"- {v['session']} lap {v['lap']} ({', '.join(v['drivers'])}): {v['what']}. Verdict: {v['verdict']}."
                                                          for v in chair["stewarding"]] or ["No stewarding decisions."])
    md += ["", "## Three things you missed", ""] + [f"- {x}" for x in written["missed"]]
    for i, x in enumerate(written.get("shorts") or [], 1):
        md += ["", f"## Short {i}: {x['headline']}", "", x["line"]]
    return "\n".join(md) + "\n"


# score_tables as it sits in an article, so a read can put the current ratings in its place (readers.writing)
SCORES = re.compile(r"## The scores\n\n\| Driver \| Score \|(?:\n+\|.*)+")


def score_tables(chair: dict, written: dict, sheet: dict) -> str:
    """The article's score tables in Markdown (lean writing): drivers in finishing order, then teams."""
    final = {(r["kind"], r["subject"]): r for r in chair["scores"] if r["session"] in ("weekend", "race")}
    table = lambda head, rows: [f"| {head} | Score |", "|---|---|"] + [
        f"| {label} | {f'{r['score']:g}' if r['status'] == 'rated' else 'NR'} |" for label, r in rows]
    drivers = [(sheet["drivers"][d].get("name", d), final["driver", d]) for d in written["order"] if ("driver", d) in final]
    teams = [(milestones_module._name(t), final["team", t]) for t in sorted(chair["teams"]) if ("team", t) in final]
    return "\n".join(["## The scores", "", *table("Driver", drivers), "", *table("Team", teams)])


def params(ctx) -> dict:
    return {"guidance": ctx.guidance()}
