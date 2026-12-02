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
  weekend_research.json   all of the above plus `log` and `luck_flag` (the stage output)
"""

import copy
import json
import re
import sys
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
you can, citing the missing fact's ID in `fills`, using the kind and value shape of the timing facts, e.g. pit_stop {"lap"},
neutralisation {"type": safety_car|vsc|red_flag, "from_lap", "to_lap"}), the season dossier if there is one, and `hints`.
Driver ids are the keys of `drivers`. Laps are the leader's lap (the data sheet's lap convention).

Return:
- claims: the weekend dossier, context the data sheet doesn't hold (statement, kind fact or claim, tier §10.2, urls, subject).
- incidents: every contact, penalty and failure: lap, drivers, what happened, the fault split in 10% steps adding to 100
  (§5), and the source URL of the split (null if no source gives one).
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


def check(sheet: dict):
    """Known drivers only, fault splits adding to 100, `fills` naming a missing fact: errors the AI can fix on a retry."""
    known, gaps = set(sheet["drivers"]), {f["id"] for f in datasheet.missing(sheet)}

    def errors(out) -> str | None:
        named = [d for i in out["incidents"] for d in i["drivers"] + [f["driver"] for f in i["fault"]]]
        named += [x["driver"] for x in out["luck"] + out["calls"]] + [d for s in out["stewarding"] for d in s["drivers"]]
        if unknown := sorted(set(named) - known):
            return f"unknown driver ids {unknown}: use the keys of `drivers`"
        for i in out["incidents"]:
            if i["fault"] and sum(f["percent"] for f in i["fault"]) != 100:
                return f"incident on lap {i['lap']} ({i['what']}): the fault split must add up to 100"
        if bad := sorted({f["fills"] for f in out["facts"] if f["fills"] is not None} - gaps):
            return f"`fills` {bad} is not a missing fact's ID: use one of {sorted(gaps)} or null"
        return None
    return errors


def researcher(ctx, sheet: dict) -> llm.Agent:
    gate ={"command": sys.executable, "args": ["-m", "f1pipeline.source_gate", "--db", str(ctx.config.db_path), "--numbers", str(ctx.config.numbers_path),
                                                 "--run", str(ctx.run_id), "--folder", str(ctx.folder)]}
    # shortcut: "Task" is Claude Code's subagent tool; check the name on other CLIs when a role moves there
    return llm.Agent(name="weekend_research", prompt=INSTRUCTIONS + llm.rubric(ctx.framework, RULES), schema=schema(sheet["drivers"]), check=check(sheet),
                     tools=("WebSearch", "Task", "mcp__source_gate__fetch"), mcp_servers={"source_gate": gate}, role="research")


def params(ctx) -> dict:
    """What the stage reads besides the data sheet and season dossier (hashed): the race and the owner's hints."""
    with storage.connect(ctx.config.db_path) as conn:
        race = conn.execute("SELECT name, date FROM rounds WHERE season = ? AND round = ?", (ctx.season, ctx.round)).fetchone()
        hints = research.observations(conn, ctx.season, ctx.round) + ctx.facts  # fact feedback is checked like an observation
    return {"race": {"name": race["name"], "date": race["date"]}, "hints": hints}


def run(ctx, inputs: dict) -> dict:
    sheet, numbers = inputs["data_sheet"], ctx.framework.numbers
    agent = researcher(ctx, sheet)
    asked = {"season": sheet["season"], "round": sheet["round"], "race": inputs["race"], "lap_convention": sheet["lap_convention"],
             "drivers": sheet["drivers"], "missing": datasheet.missing(sheet),
             "facts": [f for f in sheet["facts"] if f["source"] != "missing" and f["kind"] != "laps"],
             "season_dossier": inputs.get("season_dossier"), "hints": inputs["hints"]}
    out = ctx.agent(agent, "round", asked)
    log: list[dict] = []
    merged, facts = _facts(sheet, out["facts"], log)
    flag = None
    if (why := disrupted(merged)) and not any(e["positions"] > 0 for e in out["luck"]):
        note = NO_GAINS.format(why=why)
        out = ctx.agent(agent, "round", {**asked, "note": note})
        log, flag = [], None
        merged, facts = _facts(sheet, out["facts"], log)
        if not any(e["positions"] > 0 for e in out["luck"]):
            flag = f"the luck ledger lists no gains after a retry, though the round had {why}"
            log.append({"what": "luck ledger", "item": out["luck"], "reason": flag})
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
    return {**result, "log": log}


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
