"""The story editor: one brief of at most five storylines that the story, article and shorts all write from.

Three things, after the Chair, so none of it can touch a score:
- stakes, by code (like milestones): standings after the round, and where each driver and team finished the season;
- audience, by research: what people expected going in, and how the race was received afterwards;
- the brief, one call: about five storylines (wanted, obstacle, outcome, why it mattered); every other driver gets one sentence.

With `lean_writing` on (numbers file; ADR 0006) the stage makes no AI call: stakes, then the brief built by code (writing_brief).

Stage output (story_editor.json in the round folder):
  {storylines: [{title, drivers, teams, wanted, obstacle, outcome, why_it_mattered}], others: [{driver, sentence}],
   stakes: [K facts], audience: [N claims {topic, statement, urls}], log: [{what, reason}]}
  lean: {candidates, results (writing_brief.build), stakes, audience: [], log}
"""

from dataclasses import replace

from f1pipeline import council, llm, source_gate, storage, weekend, writer, writing_brief
from f1pipeline.milestones import _pages

STORYLINES = 5

AUDIENCE = """You are the audience researcher for a retrospective review of one Formula 1 round. Search the web with WebSearch
and read pages with the source gate `fetch` tool. Find two things:
- topic expectation: what people expected going into this weekend (favourites, the question everyone was asking, who was
  under pressure), from pages written before the race;
- topic reception: how the race was received afterwards (what people argued about, praised or remembered it for), from
  pages written after it.
Four to six claims for each, one plain sentence each, with the URLs you read. Say whose view it is. Never invent: return
fewer when you find less. Do not rate anyone yourself.
"""

EDITOR = """You are the story editor for one Formula 1 round, reviewed retrospectively. You write no script: you choose what
the video and the article are about. Read chair.json (the final verdicts), weekend_research.json (`stories` is what each
driver and team carried into the weekend) and season_dossier.json in your working directory with your file tools. Your
input has the milestones, `stakes` (standings after this round and how the season ended) and `audience` (what people
expected, and how the race was received).

Pick about five storylines, never more. A storyline is a person or team who wanted something, what got in the way, how it
ended and why it mattered. Choose by what was at stake and what a viewer will care about, not by finishing order, and
join drivers who belong to the same fight. The first storyline is the spine of the video: the others should connect to
it. Every other driver goes in `others` with one sentence on their weekend. Every driver id in `order` appears exactly
once, in one storyline's `drivers` or in `others`. Add no facts: every one comes from the files or your input.
"""

TEXT = {"type": "string", "minLength": 1}


def _obj(props):
    return {"type": "object", "required": list(props), "additionalProperties": False, "properties": props}


def audience_schema() -> dict:
    return _obj({"claims": {"type": "array", "items": _obj({"topic": {"enum": ["expectation", "reception"]}, "statement": TEXT, "urls": weekend.URLS})}})


def editor_agent(ids, teams) -> llm.Agent:
    driver = {"enum": sorted(ids)}
    storyline = _obj({"title": TEXT, "drivers": {"type": "array", "items": driver}, "teams": {"type": "array", "items": {"enum": sorted(teams)}},
                      "wanted": TEXT, "obstacle": TEXT, "outcome": TEXT, "why_it_mattered": TEXT})
    schema = _obj({"storylines": {"type": "array", "minItems": 1, "maxItems": STORYLINES, "items": storyline},
                   "others": {"type": "array", "items": _obj({"driver": driver, "sentence": TEXT})}})
    return llm.Agent(name="story_editor", prompt=EDITOR, schema=schema, role="writer")


def _table(fetcher, path: str, kind: str) -> tuple[int, list[dict]]:
    """(round the standings are as of, rows in official order)."""
    key, sub = ("DriverStandings", "Driver") if kind == "driver" else ("ConstructorStandings", "Constructor")
    lists = [t for p in _pages(fetcher, f"{path}/{kind}standings.json") for t in p["StandingsTable"]["StandingsLists"]]
    rows = [{"id": s[sub][f"{sub.lower()}Id"], "points": float(s["points"])} for t in lists for s in t[key]]
    return (int(lists[0]["round"]) if lists else 0), rows


def _place(rows: list[dict], i: int, names: dict) -> tuple[str, float]:
    """Row i's place in words, and its margin: over the next one for the leader, else to the one ahead."""
    me, other = rows[i], rows[1] if i == 0 and len(rows) > 1 else rows[max(i - 1, 0)]
    margin = abs(me["points"] - other["points"])
    gap = f"{margin:g} points {'ahead of' if i == 0 else 'behind'} {names.get(other['id'], other['id'])}"
    return f"P{i + 1} on {me['points']:g} points, {gap}", margin


def stakes(fetcher, season: int, rnd: int, last_round: int, sheet: dict) -> list[dict]:
    """K facts, one per driver and team of the round: their place after it, and at the season's end once it is over."""
    names = {d: v["name"] for d, v in sheet["drivers"].items()}
    names |= {v["team"]: v["team"].replace("_", " ").title() for v in sheet["drivers"].values()}
    facts = []
    for kind, subjects, table in (("driver", list(sheet["drivers"]), "drivers'"),
                                  ("constructor", list(dict.fromkeys(v["team"] for v in sheet["drivers"].values())), "constructors'")):
        _, after = _table(fetcher, f"{season}/{rnd}", kind)
        ended, final = _table(fetcher, f"{season}", kind)
        if ended < last_round:  # the season isn't over: no end to look back from
            final = []
        for subject in subjects:
            value, said = {}, []
            for prefix, rows, when in (("", after, f"After round {rnd}"), ("final_", final, f"At the end of {season}")):
                i = next((i for i, r in enumerate(rows) if r["id"] == subject), None)
                if i is None:
                    continue
                words, margin = _place(rows, i, names)
                value |= {f"{prefix}position": i + 1, f"{prefix}points": rows[i]["points"], f"{prefix}margin_points": margin}
                said.append(f"{when}, {names[subject]} was {words} in the {table} standings.")
            if said:
                facts.append({"id": f"K{len(facts) + 1:03d}", "kind": "stakes", "session": None, "subject": subject,
                              "value": {**value, "statement": " ".join(said)}, "source": "history"})
    return facts


def brief(answer: dict, ids: list[str], said: str = "sentence") -> dict:
    """The editor's (or the lean Writer's, said="line") answer with each driver exactly once: a repeat is dropped, anyone left out joins `others`."""
    seen: set[str] = set()

    def first(d):
        new = d not in seen
        seen.add(d)
        return new

    lines = [{**s, "drivers": [d for d in s["drivers"] if first(d)]} for s in answer["storylines"][:STORYLINES]]
    others = [o for o in answer["others"] if first(o["driver"])]
    return {"storylines": lines, "others": others + [{"driver": d, said: ""} for d in ids if d not in seen]}


def _audience(ctx, inputs: dict, sheet: dict, log: list[dict]) -> list[dict]:
    agent = replace(weekend.researcher(ctx, sheet, "context"), name="audience", prompt=AUDIENCE, schema=audience_schema(), check=None)
    question = {"season": ctx.season, "round": ctx.round, "race": inputs["race"]}
    try:
        found = ctx.agent(agent, "round", question)["claims"]
    except (llm.CallFailed, llm.InvalidOutput) as exc:
        log.append({"what": "audience", "reason": f"audience research failed ({type(exc).__name__}: {exc})"})
        return []
    allowed = [{**c, "urls": [u for u in c["urls"] if not source_gate.blocked_source(ctx.framework.numbers, u)]} for c in found]
    return [{"id": f"N{i:03d}", **c} for i, c in enumerate((c for c in allowed if c["urls"]), 1)]


def run(ctx, inputs: dict) -> dict:
    chair = inputs["chair"]
    sheet = weekend.sheet(inputs["data_sheet"], inputs["weekend_research"])
    log: list[dict] = []
    facts = []
    if getattr(ctx.config, "milestones", True):  # off in tests without recorded history
        try:
            facts = ctx.step("story_stakes", "round", {"season": ctx.season, "round": ctx.round, "last_round": inputs["last_round"]},
                             lambda: stakes(ctx.fetcher, ctx.season, ctx.round, inputs["last_round"], sheet))
        except Exception as exc:  # noqa: BLE001 (any fetch or shape failure: the brief goes on without stakes)
            log.append({"what": "stakes", "reason": f"standings unavailable ({type(exc).__name__}: {exc})"})
    finish = writer.order(sheet)
    if inputs.get("lean"):
        return {**writing_brief.build(sheet, chair, inputs["weekend_research"], facts, finish), "stakes": facts, "audience": [], "log": log}
    audience = _audience(ctx, inputs, sheet, log)
    asked = {"chair": {"file": "chair.json", "sha256": council.sha(chair)}, "season_opener": ctx.round == 1, "headline": chair["headline"],
             "order": finish, "teams": sorted(chair["teams"]), "milestones": writer.milestones(sheet), "stakes": facts, "audience": audience}
    answer = ctx.agent(editor_agent(sheet["drivers"], {v["team"] for v in sheet["drivers"].values()}), "brief", asked)
    return {**brief(answer, finish), "stakes": facts, "audience": audience, "log": log}


def params(ctx) -> dict:
    with storage.connect(ctx.config.db_path) as conn:
        race = conn.execute("SELECT name FROM rounds WHERE season = ? AND round = ?", (ctx.season, ctx.round)).fetchone()
        last = conn.execute("SELECT MAX(round) AS r FROM rounds WHERE season = ?", (ctx.season,)).fetchone()
    lean = {"lean": True} if ctx.framework.numbers["lean_writing"] else {}  # absent when off: stored old-path outputs still match
    return {"race": race["name"], "last_round": last["r"], "guidance": ctx.guidance()} | lean
