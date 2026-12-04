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
BATCH_MAX = 2  # subjects per call: all calls run at once, so the stage takes its slowest call; live 2010 Bahrain, 3 subjects took 40-100 s, 1 took 36 s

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
    urls = {s["file"]: s["url"] for s in manifest["sources"]}
    if getattr(ctx.config, "retriever", "code") == "code":  # the default: code routes the evidence, no model call
        packs = {s: _pack(v, code_items(v, sheet, research, claims, asked["sources"]), "", sheet, research, claims, urls, source="code-retriever")
                 for s, v in subjects.items()}
        return {"manifest": manifest, "packs": packs, "log": log}
    candidates = {s: {**v, "facts": [compact(f) for f in facts_of(s, sheet)], "ledger": ledger_of(v, research)} for s, v in subjects.items()}
    agent = retriever()
    split = batches(list(subjects))
    with ThreadPoolExecutor(max_workers=len(split)) as pool:
        found = list(pool.map(lambda b: _batch(ctx, agent, {s: candidates[s] for s in b}, asked, known, log), split))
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


# --- the code retriever: the same packs in milliseconds -------------------------------------------------------------------
# Facts and ledger entries go to checklist items by kind; claims and source sentences by the subject's name and the item's
# words. Every pack also carries all of the subject's facts and ledger entries (below), so routing only orders the evidence.

FACT_ITEMS = {
    "driver": {"car_potential": ("car_potential",), "teammate": ("teammate_gap",), "qualifying_vs_grid": ("grid", "classification:qualifying",
               "classification:sprint_qualifying", "classification:sprint"), "start": ("laps", "stints"), "stops": ("pit_stop", "pit_passage", "stints", "pit_stops"),
               "luck": ("what_if",), "passes": ("laps", "classification:race"), "role": ("milestone",), "green_flag_laps": ("green_flag_laps", "classification:race")},
    "team": {"pace": ("car_potential", "milestone", "teammate_gap"), "strategy": ("stints", "what_if"), "pit_stops": ("pit_stop_guide", "pit_stop", "pit_stops"),
             "reliability": ("reliability_guide",), "equal_treatment": ("teammate_gap",)},
    "race": {"fight_for_win": ("what_if", "classification:race"), "battles": ("race_segments", "laps"), "strategy": ("pit_loss", "neutralisation", "neutralisations"),
             "stakes": ("milestone",), "significance": ("milestone",)},
}
LEDGER_ITEMS = {"incidents": {"driver": "incidents", "team": "reliability", "race": "battles"}, "luck": {"driver": "luck", "team": "strategy", "race": "unpredictability"},
                "calls": {"driver": "stops", "team": "strategy", "race": "strategy"}, "stewarding": {"driver": "incidents", "team": "strategy", "race": "stewarding"}}
WORDS = {  # an item's words, for claims and source sentences (stems: "overtak" matches overtake, overtaking, overtaken)
    "car_potential": "pace quick fast slow upgrade package downforce setup balance car", "teammate": "teammate team-mate",
    "qualifying_vs_grid": "qualif grid pole penalty", "start": "start getaway first lap opening lap turn 1 lap 1",
    "stops": "stop pit tyre tire strategy undercut overcut", "incidents": "collision contact crash spun spin hit penalty stewards investigat",
    "luck": "luck fortune safety car retire", "problems": "failure engine hydraulic gearbox damage ill overheat brake practice reliab problem issue",
    "passes": "pass overtak move", "role": "debut contract seat orders championship title points return", "green_flag_laps": "laps retire",
    "pace": "pace quick fast slow upgrade package downforce", "strategy": "strategy stop tyre call pit", "pit_stops": "stop pit crew",
    "reliability": "failure engine hydraulic gearbox reliab retire problem", "equal_treatment": "orders equal parts treatment",
    "fight_for_win": "lead win led victory", "battles": "pass overtak battle fight", "unpredictability": "surprise unexpected",
    "stakes": "championship title points", "significance": "first debut record histor milestone", "stewarding": "stewards penalty investigat",
}
QUOTES_PER_ITEM = 2


def _names(subject: dict, sheet: dict) -> list[str]:
    """Words that name a subject in text: a driver's surname, a team's name ("red bull"), nothing for the race."""
    if subject["kind"] == "driver":
        return [subject["name"].split()[-1].lower()]
    if subject["kind"] == "team":
        return [subject["name"].removesuffix("_racing").replace("_", " ").lower()]
    return []


def _hits(text: str, item: str) -> int:
    """How many of the item's word stems start a word in the text ("ill" counts "illness", never "will")."""
    low = text.lower()
    return sum(bool(re.search(rf"\b{re.escape(w)}", low)) for w in WORDS.get(item, "").split())


def _sentences(text: str) -> list[str]:
    """Whole sentences of a page (after its header lines), whitespace normalised as `verify` compares quotes; headings and
    fragments (under 8 words, or not ending a sentence) are left out."""
    body = _norm(text.split("\n\n", 1)[-1])
    return [x for x in re.split(r"(?<=[.!?])\s+(?=[A-Z\"'(])", body) if len(x.split()) >= 8 and len(x) <= QUOTE_MAX and x[-1] in ".!?\"'"]


def code_items(subject: dict, sheet: dict, research: dict, claims: dict, sources: dict) -> dict:
    """{item: {facts, ledger, claims, quotes, gap}} for one subject, routed by code."""
    kind, s = subject["kind"], subject["subject"]
    items = {k: {"facts": [], "ledger": [], "claims": [], "quotes": [], "gap": None} for k in CHECKLIST[kind]}
    own = facts_of(s, sheet)
    if kind == "driver":  # the team's car potential is the driver's too
        own += [f for f in datasheet.find(sheet, "car_potential", subject=subject["team"])]
    elif kind == "team":  # its drivers' stops, stints and teammate gaps
        own += [f for d in subject["drivers"] for f in datasheet.find(sheet, subject=d) if f["kind"] in ("pit_stop", "stints", "teammate_gap")]
    drivers = {s} if kind == "driver" else set(subject.get("drivers", []))
    if drivers:  # race-level lists research filled (2010: every stop in one pit_stops fact) that name this subject's drivers
        own += [f for f in datasheet.find(sheet, subject="race") if isinstance(f["value"], list)
                and any(isinstance(x, dict) and x.get("driver") in drivers for x in f["value"])]
    for item, kinds in FACT_ITEMS[kind].items():
        for f in own:
            if f["kind"] in kinds or f"{f['kind']}:{f.get('session')}" in kinds:
                items[item]["facts"].append(f["id"])
    for k in LEDGERS:
        for e in research[k]:
            if named(subject, e) and (kind != "race" or k in ("incidents", "stewarding", "calls")):
                item = LEDGER_ITEMS[k][kind]
                if k == "incidents" and kind == "driver" and _hits(e.get("what", ""), "problems") > _hits(e.get("what", ""), "incidents"):
                    item = "problems"  # a failure, not a contact
                items[item]["ledger"].append(e["id"])
    names = _names(subject, sheet)
    mine = lambda text, about: about == s.removeprefix("team:") or (kind == "race" and about in (None, "race")) or any(n in text.lower() for n in names)
    best = lambda text: max(CHECKLIST[kind], key=lambda k: _hits(text, k))  # ties: the first item in checklist order
    fallback = {"driver": "role", "team": "pace", "race": "significance"}[kind]
    for c in claims.values():
        if mine(c["statement"], c.get("subject")):
            item = best(c["statement"])
            items[item if _hits(c["statement"], item) else fallback]["claims"].append(c["id"])
    for file, text in sources.items():
        if not names and kind != "race":
            continue
        for sentence in _sentences(text):
            if names and not any(n in sentence.lower() for n in names):
                continue
            item = best(sentence)
            if _hits(sentence, item) and len(items[item]["quotes"]) < QUOTES_PER_ITEM:
                items[item]["quotes"].append({"file": file, "text": sentence})
    for v in items.values():
        if not any(v[k] for k in ("facts", "ledger", "claims", "quotes")):
            v["gap"] = "nothing in the data sheet, the ledgers, the dossiers or the source pages bears on this"
    return items


def _pack(subject: dict, items: dict, why: str, sheet: dict, research: dict, claims: dict, urls: dict, source: str | None = None) -> dict:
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
            "source": source or ("code" if why == FAILED else "retriever"),
            "items": out, "facts": facts, "ledger": ledger}


def _norm(text: str) -> str:
    return " ".join(text.split())


def _write(path, value) -> None:
    stages.write(path, value)
