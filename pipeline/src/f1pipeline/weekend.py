"""The weekend research stage (spec: Research outputs, The round folder; stories 21-34; framework §2.4, §5, §8, §10, §15).

One research call (the `research` role: web search, the source gate's fetch tool, parallel subagents) gets the data sheet
with its missing facts, the season dossier when the round folder has one, the rules and the owner's hints (observation, fact
feedback). It returns dossier claims, the incident and luck ledgers, the owner of each strategy call, facts that fill the
sheet's gaps and the stewarding decisions with precedents. Code then:
- drops claims whose only sources the §15 rules refuse (claims.keep: blocklist, opinion pages), and blocklisted URLs elsewhere;
- rejects precedents dated on or after the race, and marks a fault split without a source as low confidence;
- refuses a research fact that contradicts a timing fact (the timing fact wins), and adds the rest to the data sheet;
- asks once more, with a note, when the luck ledger has no gains in a round that had a safety car, a red flag or a
  retirement ahead of finishers, and flags the ledger if the second answer has none either.
Everything dropped or changed is logged in the output's `log`.

Round folder (written by `store`, read by the Retriever, council, Chair and Writer):
  data_sheet.json         the data sheet with the research facts added (IDs continue its D counter; source "research", urls, fills)
  weekend_dossier.json    claims W001.. {id, statement, kind, tier, urls, subject, date}
  incident_ledger.json    I001.. {id, lap, drivers, what, fault: [{driver, percent}], source, confidence: sourced|low}
  luck_ledger.json        L001.. {id, driver, positions (+ gained, - lost), cause, lap, note}
  call_owners.json        C001.. {id, driver, lap, call: stop|tyre, owner: team|driver|unknown, evidence, urls}
  stewarding.json         R001.. {id, decision, session, lap, drivers, urls, precedents: [{case, date, url}]}
  sources/<hash>.txt      every page the research read, as text (source_gate.page_file(url)); sources/index.json maps each
                          cited URL to its file, or null when the research never read it
  stories (in weekend_research.json)  [{subject, story, urls}] what each driver and team carried into the weekend
  weekend_research.json   all of the above plus `log` and `luck_flag` (the stage output)
"""

import copy
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date

from f1pipeline import claims, datasheet, llm, research, source_gate, stages, storage

RULES = ("§2.4", "§5", "§8", "§10", "§15")
CAUSES = ["safety_car", "vsc", "red_flag", "attrition", "rival_error", "team_error", "failure", "weather", "other"]
NO_GAINS = ("The luck ledger lists no gains, but this round had {why}. Luck runs both ways: list every position a driver GAINED "
            "from things they didn't control (a free stop or tyre change under a safety car or red flag, rivals retiring ahead, "
            "rivals' mistakes) as carefully as the losses.")

INSTRUCTIONS = """You are the weekend researcher for a retrospective rating of one Formula 1 round. You are the only role that
uses the web: search with WebSearch and read pages with the source gate `fetch` tool (pages it refuses can't be used). Split
the work across parallel subagents (e.g. one per team, one for incidents and stewarding, one for the missing facts) so it
finishes fast. Follow the framework rules below, cover the §2.4 checklists for every driver and team, and give every claim the
URLs of the pages you read for it. Owner hints are claims to check against sources, never facts.

Input: the data sheet (`facts`, with IDs; lap-by-lap times left out), the facts timing data doesn't cover (`missing`: fill what
you can, citing the missing fact's ID in `fills`, using the kind and value shape of the timing facts, e.g. pit_stop {"lap", "duration_s"} (the pit-lane time in seconds), neutralisation {"type": safety_car|vsc|red_flag, "from_lap", "to_lap"}), the season dossier if there is one, and `hints`.
This call's part: {part}. Research and return only those keys (also listed in `part`); other calls research the rest at
the same time, so return every other key as an empty list. Driver ids are the keys of `drivers`. Laps are the leader's lap (the data sheet's lap convention). `facts` of kind time_loss
are moments timing shows a driver losing big (places on lap 1, a lost lap, a lasting slowdown, a retirement): explain each in
an incident.

Return:
- claims: the weekend dossier, context the data sheet doesn't hold (statement, kind fact or claim, tier §10.2, urls, subject).
  Always include the result's milestones: a driver's first race or first win for the team, a team's first win, pole or
  one-two since when, records, and what the result did to the championship.
- incidents: every contact, penalty and failure: lap, drivers, what happened, the fault split in 10% steps adding to 100
  (§5). Fault is the DRIVER's own driving or conduct only: a car that failed scrutineering (wing, plank, weight, fuel), a
  part or engine change and its grid penalty, a mechanical failure or a pit-wall error is not the driver's fault: give
  fault [] and say in `what` that it was the team's or the car's. And the source URL of the split (null if no source gives one). An incident naming two or more drivers always has a
  split: judge it from how the sources describe the moment (who hit whom, who moved), 50/50 for a racing incident. A split lists only ids from `drivers`: when a car involved is
  unidentified, split the fault among the listed drivers so it still adds to 100, or give fault [] when none of them is
  at fault, and say in `what` that the other car is unknown.
- luck: every position a driver gained or lost to things they didn't control (§2.4): gains as carefully as losses.
- calls: who owned each stop or tyre call that mattered (team, driver or unknown), with the evidence.
- facts: facts filling the missing ones (with URLs). Never restate a timing fact.
- stewarding: every stewards' decision, with precedents dated before the race only.

Framework sections (from the doc):
"""

URLS = {"type": "array", "items": {"type": "string"}}


def schema(ids) -> dict:
    """The answer's shape; driver fields allow only the sheet's driver ids, so the CLI itself refuses a surname ("senna")."""
    obj = lambda props: {"type": "object", "required": list(props), "additionalProperties": False, "properties": props}
    lap = {"type": ["integer", "null"], "minimum": 0}
    driver = {"enum": sorted(ids)}
    drivers = {"type": "array", "items": driver}
    return obj({
        "claims": {"type": "array", "items": claims.CLAIM},
        "incidents": {"type": "array", "items": obj({
            "lap": lap, "drivers": drivers, "what": {"type": "string"},
            "fault": {"type": "array", "items": obj({"driver": driver, "percent": {"type": "integer", "minimum": 0, "maximum": 100, "multipleOf": 10}})},
            "source": {"type": ["string", "null"]}})},
        "luck": {"type": "array", "items": obj({"driver": driver, "positions": {"type": "integer"}, "cause": {"enum": CAUSES},
                                                 "lap": lap, "note": {"type": "string"}})},
        "calls": {"type": "array", "items": obj({"driver": driver, "lap": lap, "call": {"enum": ["stop", "tyre"]},
                                                  "owner": {"enum": ["team", "driver", "unknown"]}, "evidence": {"type": "string"}, "urls": URLS})},
        "facts": {"type": "array", "items": obj({"fills": {"type": ["string", "null"]}, "kind": {"type": "string"}, "subject": {"type": "string"},
                                                  "session": {"type": ["string", "null"]}, "value": {}, "urls": {**URLS, "minItems": 1}})},
        "stewarding": {"type": "array", "items": obj({
            "decision": {"type": "string"}, "session": {"type": ["string", "null"]}, "lap": lap, "drivers": drivers, "urls": URLS,
            "precedents": {"type": "array", "items": obj({"case": {"type": "string"}, "date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
                                                          "url": {"type": "string"}})}})},
    })


def moments(sheet: dict) -> list[dict]:
    """What the incident ledger has to explain: timing's losses and race control's messages about a car."""
    return datasheet.find(sheet, "time_loss") + datasheet.find(sheet, "race_control")


def check(sheet: dict, part: str = "events", batch=None):
    """Hard errors, always sent back: unknown drivers, a fault split not adding to 100, `fills` naming no missing fact.
    Completeness, sent back on the first answer only (so it never fails a run; `run` covers what is still left out): every
    timing loss (time_loss facts) named by an incident near its lap, and a fault split on every incident between drivers."""
    known, gaps = set(sheet["drivers"]), {f["id"] for f in datasheet.missing(sheet)}
    losses = [f for f in moments(sheet) if batch is None or f["subject"] in batch]
    seen = {"answers": 0}

    def errors(out) -> str | None:
        seen["answers"] += 1  # every answer counts: a retry after a hard error is never sent back again for completeness
        named = [d for i in out["incidents"] for d in i["drivers"] + [f["driver"] for f in i["fault"]]]
        named += [x["driver"] for x in out["luck"] + out["calls"]] + [d for s in out["stewarding"] for d in s["drivers"]]
        if unknown := sorted(set(named) - known):
            return f"unknown driver ids {unknown}: use the keys of `drivers`"
        for i in out["incidents"]:
            if i["fault"] and sum(f["percent"] for f in i["fault"]) not in (0, 100):  # 0: no driver at fault (a car problem)
                return f"incident on lap {i['lap']} ({i['what']}): the fault split must add up to 100 (or 0 when no driver is at fault)"
        if bad := sorted({f["fills"] for f in out["facts"] if f["fills"] is not None} - gaps):
            return f"`fills` {bad} is not a missing fact's ID: use one of {sorted(gaps)} or null"
        if seen["answers"] > 1:
            return None
        wanted = []
        for i in out["incidents"] if part == "events" else ():  # an empty split let each run decide fault on its own (2010 Bahrain Sutil: 5.5 to 7)
            if len(set(i["drivers"])) >= 2 and not i["fault"]:
                wanted.append(f"incident on lap {i['lap']} ({i['what']}) names {len(set(i['drivers']))} drivers: give its fault split "
                              f"(50/50 for a racing incident; source null when no source states it)")
        stops_missing = [f["id"] for f in datasheet.missing(sheet) if f["kind"] == "pit_stops"] if sheet.get("season", 9999) <= 2010 else []
        if part == "facts" and stops_missing and not any(f["kind"] in ("pit_stop", "pit_stops") for f in out["facts"]):  # 2010: no stop times, so no §6 pit guide
            wanted.append(f"{stops_missing[0]}: timing has no pit stops this season; give every stop as a pit_stop fact "
                          f"{{\"lap\", \"duration_s\"}} per driver (e.g. the official pit-stop summary), filling {stops_missing[0]}")
        if part == "events" and (left := unexplained(losses, out["incidents"])):
            wanted.append("timing or race control shows these with no incident naming the driver near that lap: "
                          + "; ".join(f"{f['id']} {f['subject']} lap {f['value']['lap']} ({_loss(f['value'])})" for f in left)
                          + ". Add an incident for each (what happened, every driver involved, the fault split); if no source explains one, say so in `what`")
        return llm.Incomplete(" | ".join(wanted)) if wanted else None
    return errors


def unexplained(losses: list[dict], incidents: list[dict]) -> list[dict]:
    """The timing losses and race control moments no incident names: that driver, within two laps (an incident without a
    lap counts anywhere). Race control logs a stopped car, and above all a ruling, laps after the event, so those look further back."""
    told = [(d, i["lap"]) for i in incidents for d in i["drivers"]]

    def back(v):
        if v["kind"] != "race_control":
            return 2
        return 10 if "INCIDENT" in v["message"] or "PENALTY" in v["message"] else 3

    return [f for f in losses if not any(d == f["subject"] and (lap is None or -2 <= f["value"]["lap"] - lap <= back(f["value"])) for d, lap in told)]


def _loss(v: dict) -> str:
    if v["kind"] == "race_control":
        return f"race control: {v['message']}"
    return (f"{v['places_lost']} places lost on lap 1" if v["kind"] == "lap1" else f"{v['lost_s']:g} s lost on one lap" if v["kind"] == "lap"
            else "slower from this lap to the end" if v["kind"] == "slowed" else f"out of the race ({v['status']})")


# Research runs as parallel calls, one per part of the answer: live, one Sonnet call for all of it ran past 480 s on every
# calibration round (2026-12-03), and a call per part does a third of the searching. Each part fills only its own keys.
PARTS = {"events": ("incidents", "luck", "calls", "stewarding"), "context": ("claims",), "facts": ("facts",)}


def researcher(ctx, sheet: dict, part: str = "events", batch=None) -> llm.Agent:
    gate ={"command": sys.executable, "args": ["-m", "f1pipeline.source_gate", "--db", str(ctx.config.db_path), "--numbers", str(ctx.config.numbers_path),
                                                 "--run", str(ctx.run_id), "--folder", str(ctx.folder)]}
    # shortcut: "Task" is Claude Code's subagent tool; check the name on other CLIs when a role moves there
    prompt = INSTRUCTIONS.replace("{part}", f"{part} ({', '.join(PARTS[part])})") + llm.rubric(ctx.framework, RULES)
    return llm.Agent(name="weekend_research", prompt=prompt, schema=schema(sheet["drivers"]), check=check(sheet, part, batch),
                     tools=("WebSearch", "Task", "mcp__source_gate__fetch"), mcp_servers={"source_gate": gate},
                     role="research_facts" if part == "facts" else "research", retry_timeout=True)


# --- story and form going into the weekend, in parallel batches of whole teams --------------------------------------

# --- the incident search in batches of whole teams: one call for the whole race lost events run to run ----------------

EVENT_TEAMS = 3  # teams per events call
BATCH_NOTE = ("`batch` lists the drivers this call covers: report every incident, penalty, spin, off, failure, luck, call and "
              "stewarding decision involving any of them, one at a time, and nothing that involves none of them. `race_control` "
              "facts are official: give each one an incident (what happened and why).")


def events(ctx, sheet: dict, asked: dict, extra: dict | None = None) -> dict:
    """The events part's ledgers, one call per batch of teams at once. An entry two batches both report (an incident
    between their drivers) is kept once."""
    teams = list(dict.fromkeys(v["team"] for v in sheet["drivers"].values()))
    batches = [[d for d, v in sheet["drivers"].items() if v["team"] in teams[i:i + EVENT_TEAMS]] for i in range(0, len(teams), EVENT_TEAMS)]

    def one(batch):
        step = "round:events" if len(batches) == 1 else f"round:events:{sheet['drivers'][batch[0]]['team']}"
        note = {} if len(batches) == 1 else {"batch": batch, "batch_note": BATCH_NOTE}
        return ctx.agent(researcher(ctx, sheet, "events", set(batch)), step, {**asked, "part": list(PARTS["events"]), **note, **(extra or {})})

    with ThreadPoolExecutor(max_workers=len(batches)) as pool:
        return merge_events(list(pool.map(one, batches)))


def merge_events(answers: list[dict]) -> dict:
    def same(key, a, b):
        near = a.get("lap") == b.get("lap") or None not in (a.get("lap"), b.get("lap")) and abs(a["lap"] - b["lap"]) <= 1
        if key == "luck":
            return near and (a["driver"], a["cause"]) == (b["driver"], b["cause"])
        if key == "calls":
            return near and (a["driver"], a["call"]) == (b["driver"], b["call"])
        return near and set(a["drivers"]) == set(b["drivers"])

    out = {}
    for key in PARTS["events"]:
        kept: list[dict] = []
        for answer in answers:
            before = list(kept)  # only across batches: two entries of one answer are two events
            kept += [x for x in answer[key] if not any(same(key, x, y) for y in before)]
        out[key] = kept
    return out


STORY = """You are the story researcher for a retrospective review of one Formula 1 round. Search the web with WebSearch and
read pages with the source gate `fetch` tool. For every driver in `batch` and for each of their teams (subject
"team:<team id>"), tell what they carried INTO this weekend, as known before it started: the championship fight or seat at
stake, recent form, momentum, setbacks, announced penalties, upgrades or engine changes, history at this track. Two to four
plain sentences each. Never judge or rate this weekend itself, never invent: leave a subject out when you find nothing.
`form` in the input is each driver's results in the races before this one, from timing: build on it, don't restate it.
"""
STORY_TEAMS = 3  # teams per story call


def story_schema() -> dict:
    obj = lambda props: {"type": "object", "required": list(props), "additionalProperties": False, "properties": props}
    return obj({"stories": {"type": "array", "items": obj({"subject": {"type": "string"}, "story": {"type": "string"}, "urls": URLS})}})


def stories(ctx, agent_tools: llm.Agent, asked: dict, sheet: dict, log: list[dict]) -> list[dict]:
    """[{subject, story, urls}]. Context only, so a failed batch is logged and the round goes on without it."""
    teams = list(dict.fromkeys(v["team"] for v in sheet["drivers"].values()))
    agent = replace(agent_tools, name="story", prompt=STORY, schema=story_schema(), check=None, retry_timeout=False)
    form = {f["subject"]: f["value"] for f in datasheet.find(sheet, "form")}

    def one(i):
        mine = teams[i:i + STORY_TEAMS]
        batch = {d: v for d, v in sheet["drivers"].items() if v["team"] in mine}
        question = {"season": asked["season"], "round": asked["round"], "race": asked["race"], "batch": batch,
                    "form": {d: form[d] for d in batch if d in form}}
        try:
            return ctx.agent(agent, f"story:{mine[0]}", question)["stories"]
        except (llm.CallFailed, llm.InvalidOutput) as exc:
            log.append({"what": "story", "item": mine, "reason": f"story research failed ({type(exc).__name__}: {exc})"})
            return []

    with ThreadPoolExecutor(max_workers=4) as pool:
        found = [s for part in pool.map(one, range(0, len(teams), STORY_TEAMS)) for s in part]
    return [{**s, "urls": [u for u in s["urls"] if not source_gate.blocked_source(ctx.framework.numbers, u)]} for s in found]


# --- the fact verifier: checks the ledgers against the data sheet and the sources, and fixes them --------------------

VERIFY = """You are the fact verifier for a retrospective review of one Formula 1 round. Another agent wrote the `incidents`
and `luck` ledgers below. Assume they contain mistakes. Check every entry against the data-sheet facts given (timing wins
over any article) and, where they don't settle it, against the web (WebSearch, source gate `fetch`).

Look for: fault given to a driver for something that was not their driving or conduct (a car failing scrutineering, a part
change, a mechanical failure, a pit-wall error: fault must be []); a fault split that is flipped or unsupported by what
stewards ruled; a no-further-action fight recorded as one driver's mistake without a source; wrong laps, wrong drivers, a
penalty or its size wrong; luck that is not luck (a penalty the team or driver earned) or luck missing its other side.

Return only what must change. `fixes`: ledger "incidents" or "luck", index (the entry's `index`), action "fix" or "drop",
and for a fix the corrected values (null: unchanged): what, fault, source (incidents), positions (luck). source: the URL of
the page you read that states the fault (a stewards' decision, the driver's own admission); an incident whose fault such a
page backs but which has no source needs one, or its mistake counts only half. reason: what you checked.
An entry you agree with is left out.
"""


def verify_schema(ids) -> dict:
    obj = lambda props: {"type": "object", "required": list(props), "additionalProperties": False, "properties": props}
    fault = {"type": ["array", "null"], "items": obj({"driver": {"enum": sorted(ids)}, "percent": {"type": "integer", "minimum": 0, "maximum": 100, "multipleOf": 10}})}
    return obj({"fixes": {"type": "array", "items": obj({
        "ledger": {"enum": ["incidents", "luck"]}, "index": {"type": "integer", "minimum": 0}, "action": {"enum": ["fix", "drop"]},
        "what": {"type": ["string", "null"]}, "fault": fault, "source": {"type": ["string", "null"]}, "positions": {"type": ["integer", "null"]}, "reason": {"type": "string"}})}})


def verified(ctx, agent_tools: llm.Agent, asked: dict, sheet: dict, out: dict, log: list[dict]) -> dict:
    """The incident and luck ledgers with the verifier's fixes applied (each logged). A failed call keeps them, logged."""
    if not (out["incidents"] or out["luck"]):
        return out
    agent = replace(agent_tools, name="verifier", prompt=VERIFY, schema=verify_schema(sheet["drivers"]), check=None, role="verifier", retry_timeout=False)
    question = {"season": asked["season"], "round": asked["round"], "race": asked["race"], "drivers": sheet["drivers"],
                "facts": [f for f in asked["facts"] if f["kind"] in ("classification", "grid", "neutralisation", "pit_stop", "time_loss", "race_control", "milestone")],
                **{k: [{"index": i, **e} for i, e in enumerate(out[k])] for k in ("incidents", "luck")}}
    try:
        fixes = ctx.agent(agent, "verify", question)["fixes"]
    except (llm.CallFailed, llm.InvalidOutput) as exc:
        log.append({"what": "verifier", "item": None, "reason": f"the ledgers are unverified: the verifier failed ({type(exc).__name__}: {exc})"})
        return out
    ledgers = {k: list(out[k]) for k in ("incidents", "luck")}
    for f in fixes:
        entries, i = ledgers[f["ledger"]], f["index"]
        if i >= len(entries) or entries[i] is None:
            continue
        before = entries[i]
        if f["action"] == "drop":
            entries[i] = None
        else:
            keys = ("what", "fault", "source") if f["ledger"] == "incidents" else ("positions",)
            after = {**before, **{k: f[k] for k in keys if f[k] is not None}}
            if after.get("fault") and sum(x["percent"] for x in after["fault"]) not in (0, 100):
                log.append({"what": "verifier", "item": f, "reason": "its fault split does not add up to 100: refused"})
                continue
            entries[i] = after
        log.append({"what": "verifier", "item": before, "reason": f"{f['action']}: {f['reason']}"})
    return {**out, **{k: [e for e in v if e is not None] for k, v in ledgers.items()}}


def params(ctx) -> dict:
    """What the stage reads besides the data sheet and season dossier (hashed): the race and the owner's hints."""
    with storage.connect(ctx.config.db_path) as conn:
        race = conn.execute("SELECT name, date FROM rounds WHERE season = ? AND round = ?", (ctx.season, ctx.round)).fetchone()
        hints = research.observations(conn, ctx.season, ctx.round) + ctx.facts  # fact feedback is checked like an observation
    return {"race": {"name": race["name"], "date": race["date"]}, "hints": hints}


def run(ctx, inputs: dict) -> dict:
    sheet, numbers = inputs["data_sheet"], ctx.framework.numbers
    asked = {"season": sheet["season"], "round": sheet["round"], "race": inputs["race"], "lap_convention": sheet["lap_convention"],
             "drivers": sheet["drivers"], "missing": datasheet.missing(sheet),
             "facts": [f for f in sheet["facts"] if f["source"] != "missing" and f["kind"] != "laps"],
             "season_dossier": inputs.get("season_dossier"), "hints": inputs["hints"]}
    agents = {p: researcher(ctx, sheet, p) for p in PARTS}
    ask = lambda p, extra=None: (events(ctx, sheet, asked, extra) if p == "events" else
                                 ctx.agent(agents[p], f"round:{p}", {**asked, "part": list(PARTS[p]), **(extra or {})}))
    log: list[dict] = []
    story_log: list[dict] = []
    with ThreadPoolExecutor(max_workers=len(PARTS) + 1) as pool:
        told = pool.submit(stories, ctx, agents["context"], asked, sheet, story_log)
        got = dict(zip(PARTS, pool.map(ask, PARTS)))
        told = told.result()
    out = {k: got[p][k] for p, keys in PARTS.items() for k in keys}
    out = verified(ctx, agents["events"], asked, sheet, out, log)
    checked, log = log, []
    merged, facts = _facts(sheet, out["facts"], log)
    flag = None
    if (why := disrupted(merged)) and not any(e["positions"] > 0 for e in out["luck"]):
        note = NO_GAINS.format(why=why)
        out = {**out, **{k: v for k, v in ask("events", {"note": note}).items() if k in PARTS["events"]}}  # the ledgers part again
        log, flag = [], None
        merged, facts = _facts(sheet, out["facts"], log)
        if not any(e["positions"] > 0 for e in out["luck"]):
            flag = f"the luck ledger lists no gains after a retry, though the round had {why}"
            log.append({"what": "luck ledger", "item": out["luck"], "reason": flag})
    for f in unexplained(moments(sheet), out["incidents"]):  # still left out: in the ledger anyway, flagged
        name = sheet["drivers"][f["subject"]]["name"]
        if not unexplained([f], out["incidents"]):
            continue  # an entry added just above already covers it
        out["incidents"].append({"lap": f["value"]["lap"], "drivers": [f["subject"]], "fault": [], "source": None,
                                 "what": f"Official data for {name}: {_loss(f['value'])}, on lap {f['value']['lap']} ({f['id']}); no source explains it."})
        log.append({"what": "incident", "item": f["id"], "reason": "a timing loss research did not explain: added with no cause"})
    race_day = date.fromisoformat(inputs["race"]["date"])
    result = {
        "facts": facts,
        "dossier": claims.numbered(_claims(numbers, out["claims"], log), "W"),
        "incidents": claims.numbered([_incident(numbers, i, log) for i in out["incidents"]], "I"),
        "luck": claims.numbered(out["luck"], "L"),
        "calls": claims.numbered([{**c, "urls": _allowed(numbers, c["urls"], c, "call", log)} for c in out["calls"]], "C"),
        "stewarding": claims.numbered([_ruling(numbers, s, race_day, log) for s in out["stewarding"]], "R"),
        "luck_flag": flag,
    }
    result["pages"] = _pages(ctx, result, log)
    result["stories"] = told
    return {**result, "log": checked + story_log + log}


def sheet(data_sheet: dict, research_out: dict) -> dict:
    """The data sheet with the research facts added: what every later stage reads."""
    return {**data_sheet, "facts": data_sheet["facts"] + research_out["facts"]}


def store(ctx, out: dict) -> None:
    """Write the dossier, ledgers, stewarding, page index and the data sheet with research facts into the round folder."""
    from f1pipeline import runs  # runs imports this module
    with storage.connect(ctx.config.db_path) as conn:
        timing = runs.sheet_of(conn, ctx.run_id)
    files = {"data_sheet.json": sheet(timing, out), "weekend_dossier.json": out["dossier"], "incident_ledger.json": out["incidents"],
             "luck_ledger.json": out["luck"], "call_owners.json": out["calls"], "stewarding.json": out["stewarding"], "sources/index.json": out["pages"]}
    for name, value in files.items():
        stages.write(ctx.folder / name, value)


def disrupted(sheet: dict) -> str | None:
    """What in the round hands out free positions (a safety car, a red flag, a retirement ahead of finishers), or None."""
    kinds = {f["value"]["type"] for f in datasheet.find(sheet, "neutralisation") if isinstance(f["value"], dict) and "type" in f["value"]}
    if found := sorted(kinds & {"safety_car", "red_flag"}):
        return " and ".join(k.replace("_", " ") for k in found)
    race = {f["subject"]: f["value"] for f in datasheet.find(sheet, "classification", session="race") if isinstance(f["value"], dict)}
    laps = {f["subject"]: {x["own_lap"]: x["position"] for x in f["value"]} for f in datasheet.find(sheet, "laps") if f["value"]}
    done = lambda v: v["status"] == "Finished" or re.match(r"\+\d+ Laps?$", v["status"])
    finishers = [d for d, v in race.items() if done(v)]
    for d, v in race.items():
        if done(v) or v["did_not_start"]:
            continue
        mine = laps.get(d)
        if not mine:
            return f"a retirement ({d})"  # no laps to tell where it was: it may have been ahead
        last = max(mine)
        if any(laps.get(f, {}).get(last, 0) > mine[last] for f in finishers):
            return f"a retirement ahead of finishers ({d})"
    return None


def _facts(timing: dict, found: list[dict], log: list[dict]) -> tuple[dict, list[dict]]:
    """Add research facts to a copy of the sheet; one that contradicts (or repeats) a timing fact is refused and logged."""
    sheet = copy.deepcopy(timing)
    for f in found:
        same = datasheet.find(timing, f["kind"], f["subject"], f["session"], source="timing")
        if same:
            agree = [t for t in same if _agrees(t["value"], f["value"])]
            reason = (f"already in timing as {agree[0]['id']}" if agree else
                      f"contradicts timing {', '.join(t['id'] for t in same)}: the timing fact wins")
            log.append({"what": "research fact", "item": f, "reason": reason})
            continue
        try:
            datasheet.add_research(sheet, f["kind"], f["subject"], f["value"], f["urls"], f["session"], f["fills"])
        except ValueError as exc:
            log.append({"what": "research fact", "item": f, "reason": str(exc)})
    return sheet, sheet["facts"][len(timing["facts"]):]


def _agrees(timing, found) -> bool:
    if isinstance(timing, dict) and isinstance(found, dict):
        return all(timing[k] == v for k, v in found.items() if k in timing)
    return timing == found


def _claims(numbers, found, log) -> list[dict]:
    """claims.keep, with every refused URL and dropped claim logged."""
    kept, dropped = claims.keep(numbers, found)
    for c in found:
        for u in c["urls"]:
            if why := source_gate.refusal(numbers, u):
                log.append({"what": "claim source", "item": c, "reason": f"{u} removed: {why}"})
    log += [{"what": "claim", "item": {k: v for k, v in d.items() if k != "reasons"}, "reason": "dropped: no source the §15 rules allow ("
             + "; ".join(d["reasons"].values()) + ")"} for d in dropped]
    return kept


def _allowed(numbers, urls, item, what, log) -> list[str]:
    for u in urls:
        if why := source_gate.blocked_source(numbers, u):
            log.append({"what": f"{what} source", "item": item, "reason": f"{u} removed: {why}"})
    return [u for u in urls if not source_gate.blocked_source(numbers, u)]


def _incident(numbers, i, log) -> dict:
    if not sum(f["percent"] for f in i["fault"]):  # all zeros: no driver at fault (a car problem), the same as no split
        i = {**i, "fault": []}
    source = (_allowed(numbers, [i["source"]], i, "incident", log) or [None])[0] if i["source"] else None
    if i["fault"] and source is None:
        log.append({"what": "incident", "item": i, "reason": "fault split has no source: marked low confidence"})
    return {**i, "source": source, "confidence": "sourced" if source else "low"}


def _ruling(numbers, s, race_day, log) -> dict:
    kept = []
    for p in s["precedents"]:
        try:
            when = date.fromisoformat(p["date"])
        except ValueError:  # the schema checks the shape only: "2010-02-30" gets here
            log.append({"what": "precedent", "item": p, "reason": f"dated {p['date']}, not a real date: rejected"})
            continue
        if when >= race_day:
            log.append({"what": "precedent", "item": p, "reason": f"dated {p['date']}, on or after the race ({race_day}): rejected"})
        elif source_gate.blocked_source(numbers, p["url"]):
            log.append({"what": "precedent", "item": p, "reason": f"source on the blocklist: {source_gate.blocked_source(numbers, p['url'])}"})
        else:
            kept.append(p)
    return {**s, "urls": _allowed(numbers, s["urls"], s, "stewarding", log), "precedents": kept}


def _pages(ctx, result, log) -> dict:
    """Every URL the output cites -> its saved page in the round folder (null: the research never read it)."""
    cited = [u for f in result["facts"] for u in f["urls"]] + [u for c in result["dossier"] for u in c["urls"]]
    cited += [i["source"] for i in result["incidents"] if i["source"]] + [u for c in result["calls"] for u in c["urls"]]
    cited += [u for s in result["stewarding"] for u in s["urls"] + [p["url"] for p in s["precedents"]]]
    pages = {}
    for u in dict.fromkeys(cited):
        pages[u] = source_gate.page_file(u) if (ctx.folder / source_gate.page_file(u)).exists() else None
        if pages[u] is None:
            log.append({"what": "source page", "item": u, "reason": "no saved page: the research cited it without reading it through the fetch tool"})
    return pages
