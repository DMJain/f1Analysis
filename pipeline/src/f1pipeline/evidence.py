"""The evidence stage: the Retriever's evidence packs (spec: The round folder (the RAG store); stories 38, 38a, 38b; §2.4).

Code first indexes the round folder (manifest.json: the data sheet, ledgers, dossiers, framework sections and anchors,
earlier rounds, and every saved source page with its URL and title; pages on the §15.5 blocklist are left out). Code then
retrieves, per subject, its candidates: its data-sheet facts (lap-by-lap data summarised), the ledger entries naming it,
every dossier claim and the text of every indexed source page, and puts them in the Retriever's input, so a call reads
nothing through tool turns (live, reading the folder through tools took 18-25 turns and up to 3 minutes a call). The
Retriever (cwd = the round folder, file tools for a lookup only) builds, in parallel batches of subjects, one pack per
driver, team and the race: for every §2.4 checklist item, data-sheet fact IDs, ledger entry IDs, dossier claim IDs and short
quoted passages with their file, or a gap saying what is missing. Code verifies every pack (each ID exists, each quote is
an exact passage of its file after whitespace normalising, each checklist item is filled or a gap) and sends the failures
back once; what still fails is dropped and logged. A batch whose call fails twice gets code-only packs (logged). Code always
adds the subject's data-sheet facts and ledger entries, so no pack is empty.

Round folder (read by the council, Chair and Writer):
  framework.md       the framework doc as it stood for this run
  manifest.json      {files: [{file, what, sha256}], sources: [{file, url, title, published}], framework_sections: [...],
                      anchors: {file, section}, earlier_rounds: [round numbers in season_dossier.json]}
  packs/<name>.json  one pack per subject (pack_file): {subject, kind: driver|team|race, name, team, did_not_start, note,
                      source: retriever|code, items: [{item, question, facts: [D..], ledger: [I/L/C/R..],
                      claims: [{id, statement, tier, urls}], quotes: [{file, url, text}], gap}], facts: [...], ledger: [...]}
  evidence.json      the stage output: {manifest, packs: {subject: pack}, log: [{subject, reason}]}
Subjects: a driver id, "team:<team id>", "race".
"""

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor

from f1pipeline import datasheet, llm, source_gate, stages, weekend

BATCHES = 3  # spec: "a few parallel batches" (2-4 calls)
BATCH_MAX = 3  # subjects per call: no tool turns (candidates in the input), so time is the answer; live, 5 subjects wrote 16-24k tokens in 58-105 s

# §2.4 checklists; the race's follows the §7 categories and the §8 stewarding review (§2.4 has none for the race).
CHECKLIST = {
    "driver": {
        "car_potential": "Car potential on one lap and on long runs, and whether the car was qualifying- or race-biased",
        "teammate": "Gap to teammate in qualifying and race pace, and whether the machinery was equal (engine age, upgrades, damage)",
        "qualifying_vs_grid": "On-track qualifying position vs grid, and any penalties, labelled (on-track, after disqualification, after penalty)",
        "start": "Start tyre and why; the start and lap 1: positions gained or lost, and who caused it",
        "stops": "Each stop: lap, whose call, and whether under SC/VSC",
        "incidents": "Every incident, with fault split and source; every penalty served and what it changed",
        "luck": "Luck gained and luck lost, in positions",
        "problems": "Damage, illness, practice time lost, reliability problems (claims verified against data, §10.3)",
        "passes": "Passes made with or without a tyre or DRS advantage, and how hard passing was here",
        "role": "Role: team orders, wingman duties, tows; stakes in the championship or for the seat",
        "green_flag_laps": "Laps of green-flag running (for NR, §11)",
    },
    "team": {
        "pace": "Car pace vs expectation; upgrades, rulings and setup direction",
        "strategy": "Every strategy call, judged on what was known at the time",
        "pit_stops": "Pit stops (stationary and pit-lane times) and race operations",
        "reliability": "Reliability, in practice and the race",
        "equal_treatment": "Whether both cars got equal treatment and clear orders",
    },
    "race": {
        "fight_for_win": "Fight for the win: lead contested, lead changes, final gap",
        "battles": "Battles through the field: merit passes (§4.2), normalised by era",
        "unpredictability": "Unpredictability: actual podium vs the pre-race expectation",
        "strategy": "Strategic intrigue: different strategies, undercut/overcut battles",
        "stakes": "Stakes: championship impact",
        "significance": "Significance: historic moments (first win, title decider, comeback drive)",
        "stewarding": "Stewarding: every decision and disputed race-control call (§8)",
    },
}
LEDGERS = {"incidents": "incident_ledger.json", "luck": "luck_ledger.json", "calls": "call_owners.json", "stewarding": "stewarding.json"}
FILES = [
    ("data_sheet.json", "the data sheet: every fact timing data settles, plus research facts, each with an ID (D001..), kind, session, subject, value, source"),
    ("incident_ledger.json", "incident ledger: I001.. {lap, drivers, what, fault split, source, confidence}"),
    ("luck_ledger.json", "luck ledger: L001.. {driver, positions gained (+) or lost (-), cause, lap, note}"),
    ("call_owners.json", "owner of each strategy call: C001.. {driver, lap, call, owner team|driver|unknown, evidence, urls}"),
    ("stewarding.json", "stewarding decisions: R001.. {decision, session, lap, drivers, urls, precedents}"),
    ("weekend_dossier.json", "weekend dossier: claims W001.. {statement, kind, tier (§10.2), urls, subject}"),
    ("season_dossier.json", "season dossier: claims S001.. {statement, kind, tier, urls, subject}, and `rounds`: earlier rounds' verdicts (headline, podium, key results)"),
    ("framework.md", "the rating framework: §2.4 the checklists, §9.1 the anchors"),
]
QUOTE_MAX = 400
FAILED = "the Retriever failed for this batch: no evidence found by search"

INSTRUCTIONS = """You are the Retriever for a retrospective rating of one Formula 1 round. Everything you need is in the input
below: each subject in `subjects` comes with its candidates (`facts`: its data-sheet facts with IDs; `ledger`: the incident,
luck, call-owner and stewarding entries naming it), `claims` holds every dossier claim (W.. weekend, S.. season) and `sources`
the text of every saved source page by file. Do not read files: the input is the folder's content. You have no web access.

For every subject in `subjects`, and for every item of its checklist (`checklists`, by the subject's kind), return the
evidence that bears on it:
- facts: data-sheet fact IDs (D001, ...)
- ledger: ledger entry IDs (I.. incidents, L.. luck, C.. call owners, R.. stewarding)
- claims: dossier claim IDs (W.. weekend dossier, S.. season dossier)
- quotes: short passages (one or two sentences) copied exactly from a page in `sources`, with that page's file
- gap: when nothing in the input covers the item, say what is missing (otherwise null)
Cite only IDs and passages that are in the input: code checks every one. Do not judge or score anything. If `rejected` is in
the input, your previous answer failed those checks: answer again for the whole batch with them fixed.
"""


def compact(fact: dict) -> dict:
    """A fact as a prompt carries it: lap-by-lap data summarised (positions by lap, best and middle lap), the rest as is. The
    ID stays, so citing it is citing the full fact in data_sheet.json."""
    v = fact.get("value")
    if fact["kind"] != "laps" or not isinstance(v, list):
        return fact
    times = sorted(x["time_s"] for x in v if isinstance(x.get("time_s"), (int, float)))
    summary = {"laps": len(v), "positions_by_lap": " ".join(str(x.get("position", "-")) for x in v),
               "best_s": times[0] if times else None, "middle_lap_s": times[len(times) // 2] if times else None}
    return {**fact, "value": summary}


def named(subject: dict, entry: dict) -> bool:
    """Does a ledger entry name this subject (a driver, a team's drivers, or the race: every incident and stewarding entry)?"""
    if subject["kind"] == "race":
        return True
    drivers = {subject["subject"]} if subject["kind"] == "driver" else set(subject.get("drivers", []))
    return bool(drivers & set(entry.get("drivers") or [entry.get("driver")]))


def ledger_of(subject: dict, research: dict) -> list[dict]:
    return [e for k in LEDGERS for e in research[k] if named(subject, e) and (subject["kind"] != "race" or k in ("incidents", "stewarding"))]


def facts_of(subject: str, sheet: dict) -> list[dict]:
    return datasheet.find(sheet, subject=subject.removeprefix("team:"))


def sources_text(folder, manifest: dict) -> dict:
    """{file: text} of every indexed source page (blocklisted pages are not in the manifest)."""
    # shortcut: every page goes in every call's input; fine at a few pages (2010 Bahrain: 3, 37 KB), rank passages per subject if pages grow past ~100 KB
    return {s["file"]: (folder / s["file"]).read_text(encoding="utf-8") for s in manifest["sources"]}


def kind_of(subject: str) -> str:
    return "race" if subject == "race" else "team" if subject.startswith("team:") else "driver"


def pack_file(subject: str) -> str:
    """Where a subject's pack is saved, relative to the round folder: packs/verstappen.json, packs/team-ferrari.json, packs/race.json."""
    return f"packs/{subject.replace(':', '-')}.json"


def schema() -> dict:
    obj = lambda props: {"type": "object", "required": list(props), "additionalProperties": False, "properties": props}
    ids = {"type": "array", "items": {"type": "string"}}
    items = [k for c in CHECKLIST.values() for k in c]
    return obj({"packs": {"type": "array", "items": obj({"subject": {"type": "string"}, "items": {"type": "array", "items": obj({
        "item": {"enum": sorted(set(items))}, "facts": ids, "ledger": ids, "claims": ids,
        "quotes": {"type": "array", "items": obj({"file": {"type": "string"}, "text": {"type": "string", "minLength": 1, "maxLength": QUOTE_MAX}})},
        "gap": {"type": ["string", "null"]}})}})}})


def retriever() -> llm.Agent:
    return llm.Agent(name="retriever", prompt=INSTRUCTIONS, schema=schema(), role="retriever")


def params(ctx) -> dict:
    return {"framework": ctx.framework.doc_sha256}


def batches(keys: list) -> list[list]:
    """The subjects in order, split evenly into BATCHES calls, or more when a call would get over BATCH_MAX subjects."""
    count = max(BATCHES, -(-len(keys) // BATCH_MAX))
    size = -(-len(keys) // count)
    return [keys[i:i + size] for i in range(0, len(keys), size)]


def run(ctx, inputs: dict) -> dict:
    sheet = weekend.sheet(inputs["data_sheet"], inputs["weekend_research"])  # what data_sheet.json in the folder holds
    research, numbers = inputs["weekend_research"], ctx.framework.numbers
    log: list[dict] = []
    (ctx.folder / "framework.md").write_text(ctx.framework.doc_text, encoding="utf-8")
    manifest = index(ctx.folder, ctx.framework.doc_text, inputs["season_dossier"], numbers, log)
    _write(ctx.folder / "manifest.json", manifest)
    subjects = _subjects(sheet)
    claims = {c["id"]: c for c in research["dossier"] + ((inputs["season_dossier"] or {}).get("claims") or [])}
    known = {"facts": {f["id"] for f in sheet["facts"]}, "ledger": {e["id"] for k in LEDGERS for e in research[k]}, "claims": claims,
             "files": {f["file"] for f in manifest["files"]} | {s["file"] for s in manifest["sources"]}}
    asked = {"season": sheet["season"], "round": sheet["round"],
             # its hash (covering every file's hash) keys the calls, so a changed folder is never answered from an old call
             "manifest": {"file": "manifest.json", "sha256": hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()},
             "claims": [{k: c.get(k) for k in ("id", "statement", "kind", "tier", "subject")} for c in claims.values()],
             "sources": sources_text(ctx.folder, manifest)}
    candidates = {s: {**v, "facts": [compact(f) for f in facts_of(s, sheet)], "ledger": ledger_of(v, research)} for s, v in subjects.items()}
    agent = retriever()
    split = batches(list(subjects))
    with ThreadPoolExecutor(max_workers=len(split)) as pool:
        found = list(pool.map(lambda b: _batch(ctx, agent, {s: candidates[s] for s in b}, asked, known, log), split))
    urls = {s["file"]: s["url"] for s in manifest["sources"]}
    packs = {}
    for got in found:
        for s, (items, why) in got.items():
            packs[s] = _pack(subjects[s], items, why, sheet, research, claims, urls)
    return {"manifest": manifest, "packs": packs, "log": log}


def store(ctx, out: dict) -> None:
    """Write the framework, the manifest and one file per pack into the round folder (fresh or reused output)."""
    (ctx.folder / "framework.md").write_text(ctx.framework.doc_text, encoding="utf-8")
    _write(ctx.folder / "manifest.json", out["manifest"])
    for s, p in out["packs"].items():
        _write(ctx.folder / pack_file(s), p)


def index(folder, doc: str, season_dossier: dict | None, numbers: dict, log: list[dict]) -> dict:
    """The manifest the Retriever reads first: every file in the round folder with what it holds."""
    files = [{"file": f, "what": what, "sha256": hashlib.sha256((folder / f).read_bytes()).hexdigest()} for f, what in FILES if (folder / f).exists()]
    sources = []
    for path in sorted((folder / "sources").glob("*.txt")):
        head = dict(line.split(": ", 1) for line in path.read_text(encoding="utf-8").split("\n\n", 1)[0].splitlines() if ": " in line)
        if why := source_gate.blocked_source(numbers, head.get("URL", "")):
            log.append({"subject": None, "reason": f"source page {head.get('URL')} left out of the index: {why}"})
            continue
        sources.append({"file": f"sources/{path.name}", "url": head.get("URL"), "title": head.get("Title"), "published": head.get("Published"),
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    return {"files": files, "sources": sources,
            "framework_sections": [m.group(1) for m in re.finditer(r"^#{2,3} (\d[^\r\n]*)", doc, re.M)],
            "anchors": {"file": "framework.md", "section": "9.1 Anchors"},
            "earlier_rounds": [r["round"] for r in (season_dossier or {}).get("rounds", [])]}


def _subjects(sheet: dict) -> dict:
    race = {f["subject"]: f["value"] for f in datasheet.find(sheet, "classification", session="race") if isinstance(f["value"], dict)}
    out = {d: {"subject": d, "kind": "driver", "name": v["name"], "team": v["team"], "did_not_start": bool((race.get(d) or {}).get("did_not_start"))}
           for d, v in sheet["drivers"].items()}
    for t in dict.fromkeys(v["team"] for v in sheet["drivers"].values()):
        out[f"team:{t}"] = {"subject": f"team:{t}", "kind": "team", "name": t, "drivers": [d for d, v in sheet["drivers"].items() if v["team"] == t]}
    out["race"] = {"subject": "race", "kind": "race", "name": "race"}
    return out


def _batch(ctx, agent, subjects: dict, asked: dict, known: dict, log: list[dict]) -> dict:
    """{subject: (verified items, why missing items are gaps)} for one batch; a failed batch gives code-only packs."""
    label, out = " ".join(subjects), None
    asked = {**asked, "batch": label, "subjects": list(subjects.values()), "checklists": {k: CHECKLIST[k] for k in dict.fromkeys(s["kind"] for s in subjects.values())}}
    for attempt in (1, 2):
        try:
            out = ctx.agent(agent, f"batch:{label}", asked)
            break
        except (llm.CallFailed, llm.InvalidOutput) as exc:
            failure = f"{type(exc).__name__}: {exc}"
    if out is None:
        log += [{"subject": s, "reason": f"the Retriever failed twice ({failure}): code-only pack"} for s in subjects]
        return {s: ({}, FAILED) for s in subjects}
    items, errors = verify(out, subjects, known, ctx.folder)
    if errors:
        try:
            items, errors = verify(ctx.agent(agent, f"batch:{label}", {**asked, "rejected": [e for _, e in errors]}), subjects, known, ctx.folder)
        except (llm.CallFailed, llm.InvalidOutput) as exc:
            log.append({"subject": None, "reason": f"the Retriever's correction for {label} failed ({type(exc).__name__}: {exc}): its first answer is used"})
        log += [{"subject": s, "reason": f"dropped after the retry: {e}"} for s, e in errors]
    return {s: (items.get(s, {}), "the Retriever gave no verified evidence and no gap") for s in subjects}


def verify(out: dict, subjects: dict, known: dict, folder) -> tuple[dict, list[tuple[str, str]]]:
    """The verified part of a Retriever answer ({subject: {item: evidence}}) and every failure as (subject, message)."""
    errors, kept, texts = [], {}, {}

    def text(file):
        if file not in texts:
            texts[file] = _norm((folder / file).read_text(encoding="utf-8")) if file in known["files"] else None
        return texts[file]

    for p in out["packs"]:
        s = p["subject"]
        if s not in subjects or s in kept:
            continue  # another batch's subject (or a repeat): ignored
        kind, items = subjects[s]["kind"], {}
        for it in p["items"]:
            where = f"{s} / {it['item']}"
            if it["item"] not in CHECKLIST[kind]:
                errors.append((s, f"{where}: not an item of the {kind} checklist"))
                continue
            good = {"facts": [], "ledger": [], "claims": [], "quotes": []}
            for f in it["facts"]:
                good["facts"].append(f) if f in known["facts"] else errors.append((s, f"{where}: fact {f} is not in data_sheet.json"))
            for e in it["ledger"]:
                good["ledger"].append(e) if e in known["ledger"] else errors.append((s, f"{where}: ledger entry {e} is not in any ledger"))
            for c in it["claims"]:
                good["claims"].append(c) if c in known["claims"] else errors.append((s, f"{where}: claim {c} is not in either dossier"))
            for q in it["quotes"]:
                body = text(q["file"])
                if body is None:
                    errors.append((s, f"{where}: quote file {q['file']} is not in manifest.json"))
                elif _norm(q["text"]) not in body:
                    errors.append((s, f"{where}: the quote \"{q['text']}\" is not a passage of {q['file']}"))
                else:
                    good["quotes"].append({"file": q["file"], "text": _norm(q["text"])})
            cited = any(it[k] for k in good)
            if not cited and not (it["gap"] or "").strip():
                errors.append((s, f"{where}: no evidence and no gap: cite evidence or say in `gap` what is missing"))
            elif any(good.values()) or (it["gap"] or "").strip():
                items[it["item"]] = {**good, "gap": (it["gap"] or "").strip() or None}
        errors += [(s, f"{s} / {k}: missing: every checklist item needs evidence or a gap") for k in CHECKLIST[kind] if k not in {i["item"] for i in p["items"]}]
        kept[s] = items
    errors += [(s, f"{s}: no pack: give one for every subject in `subjects`") for s in subjects if s not in kept]
    return kept, errors


def _pack(subject: dict, items: dict, why: str, sheet: dict, research: dict, claims: dict, urls: dict) -> dict:
    s, kind = subject["subject"], subject["kind"]
    out = []
    for key, question in CHECKLIST[kind].items():
        ev = items.get(key) or {"facts": [], "ledger": [], "claims": [], "quotes": [], "gap": why}
        out.append({"item": key, "question": question, "facts": ev["facts"], "ledger": ev["ledger"],
                    "claims": [{"id": c, **{k: claims[c].get(k) for k in ("statement", "tier", "urls")}} for c in ev["claims"]],
                    "quotes": [{"file": q["file"], "url": urls.get(q["file"]), "text": q["text"]} for q in ev["quotes"]], "gap": ev["gap"]})
    ledger, facts = ledger_of(subject, research), facts_of(s, sheet)
    dns = subject.get("did_not_start", False)
    return {"subject": s, "kind": kind, "name": subject["name"], "team": subject.get("team"), "did_not_start": dns,
            "note": "Did not start the race: no race laps to judge." if dns else None,
            "source": "code" if why == FAILED else "retriever",
            "items": out, "facts": facts, "ledger": ledger}


def _norm(text: str) -> str:
    return " ".join(text.split())


def _write(path, value) -> None:
    stages.write(path, value)
