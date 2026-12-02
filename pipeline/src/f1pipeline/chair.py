"""The Chair: the round's verdicts from the council's work (spec: Chair; stories 46-63, 77; framework §1, §3, §5, §6, §7, §8,
§9, §9.1; ADR 0004).

The Chair reads the council's scores and reasoning, members anonymised (`council_review.json`, written into the round
folder by this stage: the council's own outputs stay out of the folder so members can't read each other), with the evidence
packs, the data sheet and the ledgers. It runs as two parallel calls: the drivers (every session's final score and why, the
paragraph and the breakdown fields), and the round (teams, the race, stewarding, the Benchmark, three things a casual viewer
missed, the headline).

Code holds the Chair inside the council's range: a final score more than `council.chair_bound` beyond it, or beyond it at
all without a data-sheet fact ID, is clamped to the bound and flagged. A null score keeps the council's median; an NR
stays NR. A "why" that only restates the result, an occasion beyond §1's bound, and a stewarding verdict that breaks §8's
procedure for a result-deciding call are sent back once; what still fails is flagged (why) or logged. Stewarding verdicts
carry the precedents research gave (dated before the race); fewer than two makes the verdict "insufficient_precedent"
and neutralises nothing (§8).

Stage output (chair.json in the round folder, read by the Writer):
  {scores: [council row + {score (final), chair_score, fact_ids, bound, why, why_flag}],
   drivers: {id: {paragraph, car_potential, on_course_result, luck_removed, mistakes, occasion}},
   teams: {team: {paragraph, categories}}, race: {categories, integrity_flag} | None,
   stewarding: [{decision (R id), what, session, lap, drivers, precedents, verdict, merits, reasoning, deciding_call,
                 normal_procedure, neutralised: [{driver, positions, note}], learned_later}],
   benchmark: [{lap, who, what, ideal, cost}], missed: [{point, ids}], headline, log: [{subject, reason}]}
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor

from f1pipeline import council, evidence, llm, storage, weekend

RUBRIC = ("§1", "§3", "§5", "§6", "§7", "§8", "§9")
VERDICTS = ("consistent", "too_harsh", "too_lenient", "missed", "procedurally_inconsistent", "insufficient_precedent")
COUNCIL_FILE = "council_review.json"

INTRO = """You are the Chair of the council, writing the {part} verdicts for one Formula 1 round, rated retrospectively on the
framework below.

Five council members rated the round blind to each other. Their work is in council_review.json in your working directory
(the round folder), members anonymised as Member A, B, ...: every score with its median, min, max and spread, each member's
score and outlier re-check, and each member's reasoning per subject. Read it, each subject's evidence pack (`evidence.packs`),
the data sheet (every fact with an ID, D001...), the ledgers and the anchors in framework.md §9.1 with your file tools (Read,
Grep, Glob); you have no web access. The folder is your only source: never invent a number it doesn't hold.

Your score is final. Keep it inside the council's range (min to max). You may go at most {bound:g} beyond it, and only naming
in fact_ids the data-sheet fact IDs that justify it; code clamps anything else back and flags it. null keeps the council's
median. A score the council left NR stays NR: give null and say why.

Every why: one or two plain sentences naming the car's level, the decisive act and who owned it, and which way luck ran.
Never restate the result ("started 13th, finished 7th"), never use passive voice to hide who caused something, don't lean on
adjectives. Paragraphs: 3 to 6 sentences in the owner's spoken voice (voice.md in the folder).

If `rejected` is in the input, your previous answer broke those rules: answer again in full with them fixed.

"""

DRIVERS = """For every driver in `drivers`: for each session in `sessions` the final score (half points, or null) with its
why and fact_ids; the paragraph on their whole weekend; car_potential, on_course_result (the luck ledger removed),
luck_removed (gains as carefully as losses), mistakes with their fault share (§5), occasion (null unless §1 allows it: at
most {occasion:g} either way, and named).

Framework sections (from the doc):
"""

ROUND = """1. Every team in `teams`: final score, why, fact_ids, paragraph, category notes (§6). Strategy and pit-wall calls are
   the team's; a driver's own crash is not.
2. The race: its score for the racing (§7), why, fact_ids, category notes, and integrity_flag: null unless a disputed
   race-control call decided the result (§8); the flag never changes the race score.
3. stewarding: every decision in stewarding.json that changed a result, by its R id in `decision`. Rate the incident on its
   merits first (§5), then give the §8 verdict against its precedents and the rules and practice of that time. deciding_call:
   true for a race-control call that decided the result; then normal_procedure says what the normal procedure would have
   produced. neutralised: every driver the decision moved, in both directions (positions it gained them +, lost them -), so
   no driver's score is raised or lowered by it. learned_later: anything learned afterwards (an FIA review, a rule change),
   in its own field, never used to judge the call. No loaded words ("robbed", "gifted"); how fans felt may be told as their
   reaction.
4. benchmark: the 5 to 10 moments where a driver or team diverged from the best call available on the information then (§3):
   lap, who, what they did, the ideal call, what it cost.
5. missed: three things a casual viewer missed, each citing IDs.
6. headline: the round's defining story the way a fan would remember it, in a few words ("Hamilton masterclass", "Mercedes
   takes it all"). It must be true, and never a verdict on a disputed call.

Framework sections (from the doc):
"""


# --- the agents ------------------------------------------------------------------------------------------------------

def _obj(props, optional=()):
    return {"type": "object", "required": [k for k in props if k not in optional], "additionalProperties": False, "properties": props}


def _parts(n: dict):
    half = {"type": ["number", "null"], "minimum": n["scale"]["min"], "maximum": n["scale"]["max"], "multipleOf": n["scale"]["step"]}
    text = {"type": "string", "minLength": 1}
    ids = {"type": "array", "items": {"type": "string"}}
    return half, text, ids, {"type": "object", "additionalProperties": {"type": "string"}}


def drivers_agent(fw, drivers: list[str], sessions: list[str]) -> llm.Agent:
    n = fw.numbers
    half, text, ids, _ = _parts(n)
    schema = _obj({"drivers": {"type": "array", "items": _obj({
        "driver": {"type": "string"}, "scores": {"type": "object", "additionalProperties": _obj({"score": half, "why": text, "fact_ids": ids})},
        "paragraph": text, "car_potential": text, "on_course_result": text, "luck_removed": text,
        "mistakes": {"type": "array", "items": _obj({"what": text, "fault_percent": {"type": "integer", "minimum": 0, "maximum": 100}})},
        "occasion": {"anyOf": [{"type": "null"}, _obj({"value": {"type": "number"}, "reason": {"type": "string"}})]}})}})

    def check(out):
        got = {d["driver"]: d for d in out["drivers"]}
        if missing := [d for d in drivers if d not in got]:
            return f"give a verdict for every driver in `drivers`: missing {missing}"
        if missing := [f"{d} {s}" for d in drivers for s in sessions if s not in got[d]["scores"]]:
            return f"give every session in `sessions` for every driver: missing {missing}"
        return None

    prompt = INTRO.format(part="drivers'", bound=n["council"]["chair_bound"]) + DRIVERS.format(occasion=n["council"]["occasion_max"])
    return llm.Agent(name="chair", prompt=prompt + llm.rubric(fw, RUBRIC), schema=schema, check=check, role="chair")


def round_agent(fw, teams: list[str]) -> llm.Agent:
    n = fw.numbers
    half, text, ids, notes = _parts(n)
    maybe = {"type": ["string", "null"]}
    schema = _obj({
        "teams": {"type": "array", "items": _obj({"team": {"type": "string"}, "score": half, "fact_ids": ids, "why": text, "paragraph": text, "categories": notes})},
        "race": _obj({"score": half, "fact_ids": ids, "why": text, "categories": notes, "integrity_flag": maybe}),
        "stewarding": {"type": "array", "items": _obj({
            "decision": {"type": "string"}, "verdict": {"enum": list(VERDICTS)}, "merits": text, "reasoning": text, "deciding_call": {"type": "boolean"},
            "normal_procedure": maybe, "neutralised": {"type": "array", "items": _obj({"driver": {"type": "string"}, "positions": {"type": "integer"}, "note": {"type": "string"}})},
            "learned_later": maybe})},
        "benchmark": {"type": "array", "minItems": 5, "maxItems": 10, "items": _obj({
            "lap": {"type": ["integer", "null"]}, "who": text, "what": text, "ideal": text, "cost": text})},
        "missed": {"type": "array", "minItems": 3, "maxItems": 3, "items": _obj({"point": text, "ids": ids})},
        "headline": {"type": "string", "minLength": 1, "maxLength": 100}})

    def check(out):
        got = {t["team"] for t in out["teams"]}
        return f"give a verdict for every team in `teams`: missing {[t for t in teams if t not in got]}" if not set(teams) <= got else None

    prompt = INTRO.format(part="round's", bound=n["council"]["chair_bound"]) + ROUND
    return llm.Agent(name="chair", prompt=prompt + llm.rubric(fw, RUBRIC), schema=schema, check=check, role="chair")


# --- the checks sent back once ---------------------------------------------------------------------------------------

# Words a result-only "why" is made of; what's left must say something about the car, the act or luck.
RESULT_WORDS = set("started start finished finish from to qualified qualifying grid place places position positions up down gained "
                   "lost and the in on at of a an then he she they his her their was were is it race p".split())


def restates(why: str) -> bool:
    """A why that only restates the result: fewer than three words left once positions, numbers, fact IDs and the words of a
    result ("started 13th, finished 7th") are taken out. shortcut: a word count, not a reading; a name plus two words passes."""
    left = re.findall(r"[a-z']+", re.sub(r"\b[A-Z]\d{3}\b|\bP\d+\b|\d+(st|nd|rd|th)?", " ", why).lower())
    return len([w for w in left if w not in RESULT_WORDS]) < 3


def _whys(out: dict, rows: dict) -> list[tuple[str, str]]:
    """[(subject key, message)] for every rated score whose why restates the result."""
    found = []
    for d in out.get("drivers", []):
        for s, c in d["scores"].items():
            if (r := rows.get(("driver", d["driver"], s))) and r["status"] == "rated" and restates(c["why"]):
                found.append((d["driver"], f"{d['driver']} {s}: the why {c['why']!r} only restates the result: name the car's level, the decisive act and who owned it, and which way luck ran"))
    for t in out.get("teams", []):
        if ("team", t["team"], "race") in rows and restates(t["why"]):
            found.append((f"team:{t['team']}", f"team {t['team']}: the why {t['why']!r} only restates the result: say what the team did with its car"))
    if out.get("race") and restates(out["race"]["why"]):
        found.append(("race", f"race: the why {out['race']['why']!r} only restates the result: say what made the racing"))
    return found


def _rules(out: dict, ledger: dict, n: dict) -> list[str]:
    """Other rules code checks: occasion within §1's bound and named; a result-deciding call handled as §8 says."""
    errors = []
    for d in out.get("drivers", []):
        if (o := d["occasion"]) is not None and (not 0 < abs(o["value"]) <= n["council"]["occasion_max"] or not o["reason"].strip()):
            errors.append(f"{d['driver']}: occasion {o['value']:+g} is not allowed: at most ±{n['council']['occasion_max']:g}, never 0, and named (§1); use null if none applies")
    for v in out.get("stewarding", []):
        if v["decision"] not in ledger:
            errors.append(f"stewarding: {v['decision']} is not a decision in stewarding.json: use its R id")
        elif v["deciding_call"]:
            if not (v["normal_procedure"] or "").strip():
                errors.append(f"stewarding {v['decision']}: a result-deciding call needs normal_procedure: what the normal procedure would have produced (§8)")
            if missing := [x for x in ledger[v["decision"]]["drivers"] if x not in {m["driver"] for m in v["neutralised"]}]:
                errors.append(f"stewarding {v['decision']}: neutralise its effect for every driver it moved, both ways: missing {missing} (§8)")
            if not (out["race"]["integrity_flag"] or "").strip():
                errors.append(f"stewarding {v['decision']}: a disputed race-control call decided the result: set the race's integrity_flag (§7, §8)")
    return errors


# --- the stage -------------------------------------------------------------------------------------------------------

def run(ctx, inputs: dict) -> dict:
    subjects = inputs["council"]["subjects"]
    if not (focus := set(inputs.get("focus") or ())):
        return judge(ctx, inputs, subjects["drivers"], list(subjects["teams"]), whole=True)
    teams = [t for t in subjects["teams"] if f"team:{t}" in focus]
    got = judge(ctx, inputs, [d for d in subjects["drivers"] if d in focus], teams, whole=bool(teams) or "race" in focus)
    return merge(inputs["parent"], got, focus)


def merge(parent: dict, got: dict, focus: set) -> dict:
    """A feedback re-run's verdicts: the parent's, with the focus subjects' scores and verdicts replaced by the new ones.
    The race, stewarding, Benchmark, what was missed and the headline are new only when the race is in focus."""
    focused = lambda r: council.subject_of(r["kind"], r["subject"]) in focus
    new = {(r["kind"], r["subject"], r["session"]): r for r in got["scores"] if focused(r)}
    scores = [new.pop((r["kind"], r["subject"], r["session"]), None) if focused(r) else r for r in parent["scores"]]
    out = {**parent, "scores": [r for r in scores if r] + list(new.values()),
           "drivers": {**{d: v for d, v in parent["drivers"].items() if d not in focus}, **got["drivers"]},
           "teams": {**{t: v for t, v in parent["teams"].items() if f"team:{t}" not in focus}, **{t: v for t, v in got["teams"].items() if f"team:{t}" in focus}},
           "log": [x for x in parent["log"] if x["subject"] not in focus] + got["log"]}
    if "race" in focus:
        out |= {k: got[k] for k in ("race", "stewarding", "benchmark", "missed", "headline")}
    return out


def judge(ctx, inputs: dict, drivers: list[str], teams: list[str], whole: bool = True) -> dict:
    """The Chair's verdicts on these drivers (one call) and, when whole, on the teams, the race, stewarding, the Benchmark,
    what a casual viewer missed and the headline (a second call, in parallel). A feedback re-run of one driver passes that
    driver and whole=False; its output then covers only that driver's scores (merge with the parent's)."""
    n, members = ctx.framework.numbers, inputs["council"]["members"]
    sheet = weekend.sheet(inputs["data_sheet"], inputs["weekend_research"])
    known = {f["id"] for f in sheet["facts"]}
    ledger = {r["id"]: r for r in inputs["weekend_research"]["stewarding"]}
    rows = {(r["kind"], r["subject"], r["session"]): r for r in inputs["outlier_recheck"]["scores"]
            if (r["kind"] == "driver" and r["subject"] in drivers) or (whole and (r["kind"] == "race" or r["kind"] == "team" and r["subject"] in teams))}
    review = _review(members, list(rows.values()))
    ctx.folder.mkdir(parents=True, exist_ok=True)
    (ctx.folder / COUNCIL_FILE).write_text(json.dumps(review, indent=1, ensure_ascii=False), encoding="utf-8")
    sessions = inputs["council"]["sessions"]
    asked = {"season": sheet["season"], "round": sheet["round"], "sessions": sessions,
             "council": {"file": COUNCIL_FILE, "sha256": council._sha(review)}, "data_sheet": inputs["council"]["data_sheet"],
             "read_in_full": [f for f, _ in evidence.FILES if f != "framework.md"] + ["voice.md", "framework.md (§9.1 anchors)"],
             "evidence": {"manifest": "manifest.json", "sha256": council._sha(inputs["evidence"])}}
    log: list[dict] = []

    def ask(agent, subject, question):
        out = ctx.agent(agent, subject, question)
        whys, rules = _whys(out, rows), _rules(out, ledger, n)
        if whys or rules:
            try:
                out = ctx.agent(agent, subject, {**question, "rejected": [m for _, m in whys] + rules})
                whys, rules = _whys(out, rows), _rules(out, ledger, n)
            except (llm.CallFailed, llm.InvalidOutput) as exc:
                log.append({"subject": subject, "reason": f"its correction failed ({type(exc).__name__}: {exc}): its first answer is used"})
            log.extend({"subject": s, "reason": f"still after the retry: {m}"} for s, m in whys)
            log.extend({"subject": subject, "reason": f"still after the retry: {m}"} for m in rules)
        return out

    calls = []
    if drivers:
        calls.append((drivers_agent(ctx.framework, drivers, sessions), "drivers",
                      {**asked, "drivers": drivers, "evidence": {**asked["evidence"], "packs": {d: evidence.pack_file(d) for d in drivers}}}))
    if whole:
        calls.append((round_agent(ctx.framework, teams), "verdicts",
                      {**asked, "teams": teams, "evidence": {**asked["evidence"], "packs": {s: evidence.pack_file(s) for s in [*(f"team:{t}" for t in teams), "race"]}}}))
    with ThreadPoolExecutor(max_workers=len(calls) or 1) as pool:
        answers = dict(zip((s for _, s, _ in calls), pool.map(lambda c: ask(*c), calls)))
    return _verdicts(answers.get("drivers") or {"drivers": []}, answers.get("verdicts"), rows, known, ledger, n, log)


def _review(members: dict, rows: list[dict]) -> dict:
    """The council's work with members anonymised: Member A, B, ... (in a fixed order) for its scores and reasoning."""
    alias = {m: f"Member {chr(65 + i)}" for i, m in enumerate(m for m in council.MEMBERS if m in members)}
    by = lambda d: {alias[m]: v for m, v in d.items()}
    scores = [{**{k: r[k] for k in ("kind", "subject", "session", "status", "median", "min", "max", "spread", "split")},
               "scores": by(r["council"]), "first": by(r["first"]), "nr": by(r["nr"]), "rechecks": by(r["rechecks"])} for r in rows]
    reasoning: dict = {}
    for r in rows:
        key = r["subject"] if r["kind"] == "driver" else f"team:{r['subject']}" if r["kind"] == "team" else "race"
        if key not in reasoning:
            reasoning[key] = {alias[m]: e for m, a in members.items() if (e := council._own(a, r["kind"], r["subject"])) is not None}
    return {"members": list(alias.values()), "scores": scores, "reasoning": reasoning}


def _verdicts(drv: dict, rnd: dict | None, rows: dict, known: set, ledger: dict, n: dict, log: list) -> dict:
    cells = {("driver", d["driver"], s): c for d in drv["drivers"] for s, c in d["scores"].items()}
    if rnd:
        cells |= {("team", t["team"], "race"): t for t in rnd["teams"]} | {("race", "race", "race"): rnd["race"]}
    scores = []
    for key, r in rows.items():
        c = cells[key]
        scores.append({**r, **_bound(r, c["score"], [i for i in c["fact_ids"] if i in known], n["council"]["chair_bound"]), "why": c["why"],
                       "why_flag": "restates the result" if r["status"] == "rated" and restates(c["why"]) else None})
    out = {"scores": scores,
           "drivers": {d["driver"]: {**{k: d[k] for k in ("paragraph", "car_potential", "on_course_result", "luck_removed", "mistakes")},
                                     "occasion": d["occasion"] if d["occasion"] and 0 < abs(d["occasion"]["value"]) <= n["council"]["occasion_max"] else None}
                       for d in drv["drivers"] if ("driver", d["driver"], "weekend") in rows},
           "teams": {}, "race": None, "stewarding": [], "benchmark": [], "missed": [], "headline": None, "log": log}
    if rnd:
        out |= {"teams": {t["team"]: {"paragraph": t["paragraph"], "categories": t["categories"]} for t in rnd["teams"] if ("team", t["team"], "race") in rows},
                "race": {"categories": rnd["race"]["categories"], "integrity_flag": rnd["race"]["integrity_flag"]},
                "stewarding": [_stewarding(v, ledger, log) for v in rnd["stewarding"] if v["decision"] in ledger],
                "benchmark": rnd["benchmark"], "missed": rnd["missed"], "headline": rnd["headline"].strip()}
    return out


def _bound(row: dict, given, facts: list[str], bound: float) -> dict:
    """The final score: the Chair's, held to the council's range (± bound with a fact ID). null keeps the median; NR stays NR."""
    out = {"chair_score": given, "fact_ids": facts, "bound": None}
    if row["status"] != "rated" or given is None:
        return out
    lo, hi = row["min"], row["max"]
    reach = bound if facts else 0
    final = min(max(given, lo - reach), hi + reach)
    if final != given:
        why = f"more than {bound:g} beyond the council's {lo:g}-{hi:g}" if facts else f"outside the council's {lo:g}-{hi:g} without a fact ID"
        out["bound"] = f"clamped from {given:g} to {final:g}: {why}"
    return {**out, "score": final}


def _stewarding(v: dict, ledger: dict, log: list) -> dict:
    """The verdict with the decision and precedents research gave; fewer than two precedents neutralises nothing (§8)."""
    r = ledger[v["decision"]]
    out = {**v, "decision": r["id"], "what": r["decision"], "session": r["session"], "lap": r["lap"], "drivers": r["drivers"], "precedents": r["precedents"]}
    if len(r["precedents"]) < 2 and (v["verdict"] != "insufficient_precedent" or v["neutralised"]):
        log.append({"subject": r["id"], "reason": f"only {len(r['precedents'])} precedent(s) from before the race: insufficient precedent, nothing neutralised (§8)"})
        out |= {"verdict": "insufficient_precedent", "neutralised": []}
    return out


def store(ctx, out: dict) -> None:
    """The headline and the race's integrity flag go with the run (fresh or a re-run's saved output)."""
    if out["race"] is None:
        return
    with storage.connect(ctx.config.db_path) as conn:
        conn.execute("UPDATE runs SET headline = ?, integrity_flag = ? WHERE id = ?", (out["headline"], out["race"]["integrity_flag"], ctx.run_id))


def params(ctx) -> dict:
    return {"guidance": ctx.guidance(), "council_numbers": ctx.framework.numbers["council"]} | ctx.focused("chair")


# --- the save stage --------------------------------------------------------------------------------------------------

def ratings(ctx, inputs: dict) -> list[dict]:
    """The council's ratings with the Chair's verdict on top: its final score and why, the bound flag, the paragraph and the
    breakdown fields. A score the Chair didn't cover keeps the council's."""
    verdict = inputs["chair"]
    by = {(r["kind"], r["subject"], r["session"]): r for r in verdict["scores"]}
    out = []
    for row in council.ratings(ctx, inputs):
        c = by.get((row["kind"], row["subject"], row["session"]))
        if c is None:
            out.append(row)
            continue
        bd = {**row["breakdown"], **{k: c[k] for k in ("chair_score", "fact_ids", "bound", "why_flag")}, "why_from": "chair"}
        paragraph = None
        if row["kind"] == "driver":
            d = verdict["drivers"][row["subject"]]
            bd |= {k: d[k] for k in ("car_potential", "on_course_result", "luck_removed", "mistakes", "occasion")}
            paragraph = d["paragraph"] if row["session"] == "weekend" else None
        elif row["kind"] == "team":
            t = verdict["teams"][row["subject"]]
            bd["categories"], paragraph = t["categories"], t["paragraph"]
        else:
            bd |= {"categories": verdict["race"]["categories"], "integrity_flag": verdict["race"]["integrity_flag"]}
        out.append({**row, "score": c["score"], "why": c["why"], "paragraph": paragraph, "breakdown": bd})
    return out
