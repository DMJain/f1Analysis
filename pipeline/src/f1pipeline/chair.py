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

from f1pipeline import council, digest, llm, stages, storage, weekend

RUBRIC = ("§1", "§3", "§5", "§6", "§7", "§8", "§9")
VERDICTS = ("consistent", "too_harsh", "too_lenient", "missed", "procedurally_inconsistent", "insufficient_precedent")
COUNCIL_FILE = "council_review.json"

INTRO = """You are the Chair of the council, writing the {part} verdicts for one Formula 1 round, rated retrospectively on the
framework below.

Five council members rated the round blind to each other. Everything you need is in the input below; do not read files (you
have no web access). `council` holds their work, members anonymised as Member A, B, ...: every score with its median, min,
max and spread, each member's score and outlier re-check, and each member's reasoning per subject. `evidence` holds each
subject's evidence pack (checklist items with fact, ledger and claim IDs, its facts with lap-by-lap data summarised, its
ledger entries), `race` the race's facts and its incident and stewarding entries, `grid` the whole field's results,
`car_potential` every team's, `claims` the dossiers' claims and `voice` the owner's voice guide. The §9.1 anchors are in
the framework below. The input is your only source: never invent a number it doesn't hold.

Read `digest` first: each driver's whole weekend in order. You oversee the debate: where members differ, decide by the
better argument and the facts, not by counting heads. A driver is never charged for the car's or the team's failures, and
a recovery from one raises a score. Use the whole scale: a weekend among the best a driver could produce is 9.5 or 10.
If `judge` is in the input, the Judge disputes these scores of yours (`your_previous` holds them): answer each, by moving
the score or keeping it. Answer in full. Every why and paragraph is published to readers: write about the driving only,
never about the Judge, the council, its members, anchors or framework sections.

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
luck_removed (gains as carefully as losses), mistakes with their fault share (§5; a split marked low confidence in the
incident ledger, or disputed by the team, counts half), occasion (null unless §1 allows it: at most {occasion:g} either way,
and named).

Framework sections (from the doc):
"""

ROUND = """1. Every team in `teams`: final score, why, fact_ids, paragraph, category notes (§6). Its `guards` entry carries the data
   guide (results against the car, the win, podiums, failures it controls): stay inside that band and say in the why what
   moved the score from the guide (a call, a stop, a failure). Strategy and pit-wall calls are
   the team's; a driver's own crash is not. The team score is its execution and what it made of its car; an unknown
   category moves it neither way, and a rival's failure that promoted its cars is never charged against clean execution.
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
   takes it all", "Alonso wins on Ferrari debut"). Lead with the winner, the title, or a milestone from `milestones` (settled
   by code from the results history: a debut win, a first win or one-two since a year, a title). A rival's failure or other luck may follow, never be the subject that
   "hands" the result. It must be true, and never a verdict on a disputed call.

Framework sections (from the doc):
"""


# --- the agents ------------------------------------------------------------------------------------------------------

CHAIR_DRIVERS = 8  # drivers per Chair call (whole teams)


def _parts(n: dict):
    half = council.half(n, null=True)
    text = {"type": "string", "minLength": 1}
    ids = {"type": "array", "items": {"type": "string"}}
    return half, text, ids, {"type": "object", "additionalProperties": {"type": "string"}}


def drivers_agent(fw, drivers: list[str], sessions: list[str]) -> llm.Agent:
    n = fw.numbers
    half, text, ids, _ = _parts(n)
    schema = council.obj({"drivers": {"type": "array", "items": council.obj({
        "driver": {"type": "string"}, "scores": {"type": "object", "additionalProperties": council.obj({"score": half, "why": text, "fact_ids": ids})},
        "paragraph": text, "car_potential": text, "on_course_result": text, "luck_removed": text,
        "mistakes": {"type": "array", "items": council.obj({"what": text, "fault_percent": {"type": "integer", "minimum": 0, "maximum": 100}})},
        "occasion": {"anyOf": [{"type": "null"}, council.obj({"value": {"type": "number"}, "reason": {"type": "string"}})]}})}})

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
    schema = council.obj({
        "teams": {"type": "array", "items": council.obj({"team": {"type": "string"}, "score": half, "fact_ids": ids, "why": text, "paragraph": text, "categories": notes})},
        "race": council.obj({"score": half, "fact_ids": ids, "why": text, "categories": notes, "integrity_flag": maybe}),
        "stewarding": {"type": "array", "items": council.obj({
            "decision": {"type": "string"}, "verdict": {"enum": list(VERDICTS)}, "merits": text, "reasoning": text, "deciding_call": {"type": "boolean"},
            "normal_procedure": maybe, "neutralised": {"type": "array", "items": council.obj({"driver": {"type": "string"}, "positions": {"type": "integer"}, "note": {"type": "string"}})},
            "learned_later": maybe})},
        "benchmark": {"type": "array", "minItems": 5, "maxItems": 10, "items": council.obj({
            "lap": {"type": ["integer", "null"]}, "who": text, "what": text, "ideal": text, "cost": text})},
        "missed": {"type": "array", "minItems": 3, "maxItems": 3, "items": council.obj({"point": text, "ids": ids})},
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
        if (o := d["occasion"]) is not None and (not council.occasion_within(o, n) or not o["reason"].strip()):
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


# --- guards: bounds the data settles, enforced in code whatever the council or Chair said (§9.1 anchors) -----------------

FINISHED = re.compile(r"^(Finished|\+\d+ Laps?)$")
NOT_A_FAILURE = ("Accident", "Collision", "Spun off", "Disqualified", "Did not start", "Withdrew")


def guards(shared: dict, research: dict) -> dict:
    """{(kind, subject, session): (low, high, reason)}. A team that won with both cars home at or above the car's level (once retirements of
    faster cars are taken out of the level), stops at or under the field's median and no fault or penalty is
    at least 8.5 (a win or 1-2 from clean execution is never par). The field's slowest stops (3 s or more over its median) plus a failure is at most 4.5. A race
    winner with no fault or penalty is at least 8 (an inherited win from a clear P2, flawless, is 8-8.5)."""
    grid, cars, stops = shared["grid"], shared["car_potential"], (shared.get("pit_stops") or {}).get("by_team") or {}
    at_fault = {f["driver"] for i in research["incidents"] for f in i["fault"] if f["percent"] > 0}
    penalised = {d for r in research["stewarding"] for d in r["drivers"]}
    race = {d: g["race"] or {} for d, g in grid.items()}
    winner = next((d for d, r in race.items() if r.get("position") == 1), None)
    slowest = max(stops, key=lambda t: stops[t]["vs_field_s"], default=None)
    finished = lambda d: bool(FINISHED.match(str(race[d].get("status"))))

    def band_of(team):  # the car's level as positions, long run first; None when unknown
        car = cars.get(team) or {}
        return ((car.get("long_run") or {}).get("positions")) or ((car.get("one_lap") or {}).get("positions"))

    out = {}
    for team in dict.fromkeys(g["team"] for g in grid.values()):
        ds = [d for d, g in grid.items() if g["team"] == team]
        if band := band_of(team):
            # Retirements of faster cars move a car up without its doing: the level shifts up by how many there were.
            ahead_out = sum(1 for d, g in grid.items() if g["team"] != team and not finished(d) and (b := band_of(g["team"])) and b[0] < band[0])
            lo, hi = band[0] - ahead_out, band[1] - ahead_out
            home = all(finished(d) and (race[d].get("position") or 99) <= hi for d in ds)
            # Only with the win: a car beaten by a place or two is the driver's credit (calibration: 2021 Interlagos Williams,
            # Russell two places up, is a par 6.25 team weekend), while a clean win or 1-2 is never par (2010 Bahrain Ferrari 8.5).
            if winner in ds and len(ds) == 2 and home and not set(ds) & (at_fault | penalised) and team in stops and stops[team]["vs_field_s"] <= 0:
                out[("team", team, "race")] = (8.5, None, f"both cars home at or above the car's level (P{lo}-{hi} once {ahead_out} "
                                               f"retirement(s) of faster cars are taken out), stops at or under the field's median, "
                                               f"no fault or penalty, and the win")
        failed = [d for d in ds if race[d].get("status") and not FINISHED.match(race[d]["status"]) and race[d]["status"] not in NOT_A_FAILURE]
        if team == slowest and stops[team]["vs_field_s"] >= 3 and failed:
            out[("team", team, "race")] = (None, 4.5, f"the field's slowest stops ({stops[team]['vs_field_s']:+g} s) and a failure ({', '.join(failed)})")
    if winner and winner not in at_fault | penalised:
        for s in ("race", "weekend"):
            out[("driver", winner, s)] = (8, None, "a race win with no fault or penalty")
    return out


def _guarded(key, score, found: dict):
    """The score held to its guard, and what was changed (or None)."""
    if (g := found.get(key)) is None or score is None:
        return score, None
    lo, hi, why = g
    final = score if lo is None else max(score, lo)
    final = final if hi is None else min(final, hi)
    return final, (f"guard: {score:g} -> {final:g}, {why}" if final != score else None)


def _guard_errors(out: dict, found: dict) -> list[str]:
    errors = []
    for t in out.get("teams", []):
        if (s := t["score"]) is not None and _guarded(("team", t["team"], "race"), s, found)[1]:
            lo, hi, why = found[("team", t["team"], "race")]
            errors.append(f"team {t['team']}: {s:g} breaks a data guard ({why}): the score must be {'at least ' + format(lo, 'g') if lo is not None else 'at most ' + format(hi, 'g')}, and the why and paragraph must match it")
    for d in out.get("drivers", []):
        for s, c in d["scores"].items():
            if c["score"] is not None and _guarded(("driver", d["driver"], s), c["score"], found)[1]:
                errors.append(f"{d['driver']} {s}: {c['score']:g} breaks a data guard ({found[('driver', d['driver'], s)][2]}): at least {found[('driver', d['driver'], s)][0]:g}")
    return errors


def _headline_errors(out: dict, winner_surname: str | None) -> list[str]:
    h = out.get("headline")
    if h is None or not winner_surname or winner_surname.lower() in h.lower():
        return []
    return [f"headline {h!r}: lead with the winner, {winner_surname}, and the milestone the claims record; luck may follow"]


# --- the Judge: argues against the Chair's driver scores once; the Chair then defends or moves ------------------------

JUDGE = """You are the Judge of a retrospective Formula 1 review. The Chair has scored every driver; you hunt for scores a
knowledgeable fan would call plainly wrong, in either direction, and argue against them. `digest` is each driver's weekend,
`verdicts` the Chair's scores and reasons, `council` the members' work. Test each score against the §9 words and the §9.1
anchors below, and ask: Is the difficulty counted (a recovery from the back, a car that wasn't the fastest, a penalty that
was the team's)? Is a driver charged for something that was not their driving? Is an exceptional weekend squashed into a
safe 8 or 8.5, or an ordinary one inflated by the result or the name? Does the weekend score fit its sessions and the best
thing done in it, rather than average them? Would the order of drivers by weekend score survive an argument?

Object only where the score should move by at least half a point and you can say which fact proves it; no objection is the
right answer when the scores hold. Never invent a fact.

Framework sections (from the doc):
"""


def judge_agent(fw) -> llm.Agent:
    n = fw.numbers
    schema = council.obj({"objections": {"type": "array", "items": council.obj(
        {"driver": {"type": "string"}, "session": {"type": "string"}, "should_be": council.half(n), "argument": {"type": "string", "minLength": 1}})}})
    return llm.Agent(name="judge", prompt=JUDGE + llm.rubric(fw, RUBRIC), schema=schema, role="judge")


# --- the stage -------------------------------------------------------------------------------------------------------

def run(ctx, inputs: dict) -> dict:
    subjects = inputs["council"]["subjects"]
    if not (focus := set(inputs.get("focus") or ())):
        return judge(ctx, inputs, subjects["drivers"], list(subjects["teams"]), whole=True)
    teams = [t for t in subjects["teams"] if f"team:{t}" in focus]
    got = judge(ctx, inputs, [d for d in subjects["drivers"] if d in focus], teams, whole=bool(teams) or "race" in focus, headline="race" in focus)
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


def judge(ctx, inputs: dict, drivers: list[str], teams: list[str], whole: bool = True, headline: bool = True) -> dict:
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
    # each call gets only what it judges: a driver call its drivers' rows, the round call the team and race rows (ADR 0006)
    scoped = lambda keep: _review(members, [r for k, r in rows.items() if keep(k)])
    ctx.folder.mkdir(parents=True, exist_ok=True)
    stages.write(ctx.folder / COUNCIL_FILE, review)
    sessions = inputs["council"]["sessions"]
    shared = council.context(sheet, inputs["weekend_research"], inputs.get("season_dossier"))
    packs = inputs["evidence"]["packs"]
    brief = lambda subjects: {s: council.brief(packs[s]) for s in subjects if s in packs}
    voice = ctx.config.voice_path.read_text(encoding="utf-8") if ctx.config.voice_path.exists() else None
    found = guards(shared, inputs["weekend_research"])
    winner = next((g["name"].split()[-1] for g in shared["grid"].values() if (g["race"] or {}).get("position") == 1), None)
    guarded = [{"kind": k[0], "subject": k[1], "session": k[2], "at_least": lo, "at_most": hi, "why": why} for k, (lo, hi, why) in found.items() if k in rows]
    asked = {"guards": guarded,
             "season": sheet["season"], "round": sheet["round"], "sessions": sessions, "council": review, "data_sheet": inputs["council"]["data_sheet"],
             **{k: shared[k] for k in ("grid", "car_potential", "race", "claims", "pit_stops")}, "voice": voice,
             "milestones": [{"id": f["id"], "subject": f["subject"], "statement": f["value"]["statement"]} for f in sheet["facts"] if f["kind"] == "milestone" and f["value"]]}
    log: list[dict] = []

    def ask(agent, subject, question, step=None):
        subject = step or subject
        out = ctx.agent(agent, subject, question)
        check = lambda o: _rules(o, ledger, n) + _guard_errors(o, {k: v for k, v in found.items() if k in rows}) + (_headline_errors(o, winner) if headline else [])
        whys, rules = _whys(out, rows), check(out)
        if whys or rules:
            try:
                out = ctx.agent(agent, subject, {**question, "rejected": [m for _, m in whys] + rules})
                whys, rules = _whys(out, rows), check(out)
            except (llm.CallFailed, llm.InvalidOutput) as exc:
                log.append({"subject": subject, "reason": f"its correction failed ({type(exc).__name__}: {exc}): its first answer is used"})
            log.extend({"subject": s, "reason": f"still after the retry: {m}"} for s, m in whys)
            log.extend({"subject": subject, "reason": f"still after the retry: {m}"} for m in rules)
        return out

    calls = []
    # Whole teams together (teammates judged side by side), at most CHAIR_DRIVERS a call, all calls at once: live 2010 Bahrain,
    # one call for all 24 drivers took 100 s; the Chair still sees the whole field in `grid`.
    chunks = [ds for ds, _ in council.groups(sheet, drivers, {}, CHAIR_DRIVERS)] if drivers else []
    for i, ds in enumerate(chunks):
        calls.append((drivers_agent(ctx.framework, ds, sessions), "drivers" if len(chunks) == 1 else f"drivers:{i + 1}",
                      {**asked, "guards": [g for g in guarded if g["kind"] == "driver"], "council": scoped(lambda k: k[0] == "driver" and k[1] in ds),
                       "drivers": ds, "digest": digest.field(sheet, inputs["weekend_research"], ds), "evidence": brief(ds)}))
    if whole:
        calls.append((round_agent(ctx.framework, teams), "verdicts",
                      {**asked, "guards": [g for g in guarded if g["kind"] != "driver"], "council": scoped(lambda k: k[0] != "driver"),
                       "teams": teams, "evidence": brief([*(f"team:{t}" for t in teams), "race"])}))
    with ThreadPoolExecutor(max_workers=len(calls) or 1) as pool:
        answers = dict(zip((s for _, s, _ in calls), pool.map(lambda c: ask(*c), calls)))
    if drivers and n["council"]["judge"]:
        _defend(ctx, inputs, sheet, calls, answers, ask, log, scoped(lambda k: k[0] == "driver")["scores"])
    drv = {"drivers": [d for k, a in answers.items() if k.startswith("drivers") for d in a["drivers"]]}
    return _verdicts(drv, answers.get("verdicts"), rows, known, ledger, n, log, found)


def _defend(ctx, inputs, sheet, calls, answers, ask, log, scores) -> None:
    """One round of argument: the Judge objects to the Chair's driver scores, and each Chair call with an objected driver
    answers again (in `answers`). A failed Judge or defence keeps the first verdicts, logged."""
    mine = [d for k, a in answers.items() if k.startswith("drivers") for d in a["drivers"]]
    names = [d["driver"] for d in mine]
    first = calls[0][2]
    question = {"season": sheet["season"], "round": sheet["round"], "digest": digest.field(sheet, inputs["weekend_research"], names),
                "verdicts": [{"driver": d["driver"], "scores": {s: {"score": c["score"], "why": c["why"]} for s, c in d["scores"].items()}} for d in mine],
                "council": {"scores": scores}, "car_potential": first["car_potential"]}
    try:
        objections = ctx.agent(judge_agent(ctx.framework), "judge", question)["objections"]
    except (llm.CallFailed, llm.InvalidOutput) as exc:
        log.append({"subject": "judge", "reason": f"the Judge failed ({type(exc).__name__}: {exc}): the Chair's first verdicts stand"})
        return
    for agent, subject, asked in calls:
        if not subject.startswith("drivers"):
            continue
        against = [o for o in objections if o["driver"] in asked["drivers"]]
        if not against:
            continue
        previous = {d["driver"]: {s: c["score"] for s, c in d["scores"].items()} for d in answers[subject]["drivers"]}
        try:
            answers[subject] = ask(agent, subject, {**asked, "judge": against, "your_previous": previous}, f"{subject}:defence")
        except (llm.CallFailed, llm.InvalidOutput) as exc:
            log.append({"subject": "judge", "reason": f"the defence failed ({type(exc).__name__}: {exc}): the first verdicts stand"})
            continue
        log.extend({"subject": o["driver"], "reason": f"Judge: {o['session']} should be {o['should_be']:g}: {o['argument']}"} for o in against)


def _review(members: dict, rows: list[dict]) -> dict:
    """The council's work with members anonymised: Member A, B, ... (in a fixed order) for its scores and reasoning."""
    alias = {m: f"Member {chr(65 + i)}" for i, m in enumerate(members)}
    by = lambda d: {alias[m]: v for m, v in d.items()}
    scores = [{**{k: r[k] for k in ("kind", "subject", "session", "status", "median", "min", "max", "spread", "split")},
               "scores": by(r["council"]), "first": by(r["first"]), "nr": by(r["nr"]), "rechecks": by(r["rechecks"])} for r in rows]
    reasoning: dict = {}
    for r in rows:
        key = council.subject_of(r["kind"], r["subject"])
        if key not in reasoning:
            reasoning[key] = {alias[m]: e for m, a in members.items() if (e := council.own(a, r["kind"], r["subject"])) is not None}
    return {"members": list(alias.values()), "scores": scores, "reasoning": reasoning}


def _verdicts(drv: dict, rnd: dict | None, rows: dict, known: set, ledger: dict, n: dict, log: list, found: dict | None = None) -> dict:
    cells = {("driver", d["driver"], s): c for d in drv["drivers"] for s, c in d["scores"].items()}
    if rnd:
        cells |= {("team", t["team"], "race"): t for t in rnd["teams"]} | {("race", "race", "race"): rnd["race"]}
    scores = []
    for key, r in rows.items():
        c = cells[key]
        b = _bound(r, c["score"], [i for i in c["fact_ids"] if i in known], n["council"]["chair_bound"])
        if r["status"] == "rated":
            score, held = _guarded(key, b.get("score", r.get("score", r["median"])), found or {})
            if held:
                b["score"] = score  # the data guard wins over the council's range: a council that drifted can't hold a settled score down
                b["bound"] = held
                log.append({"subject": council.subject_of(key[0], key[1]), "reason": held})
        scores.append({**r, **b, "why": c["why"],
                       "why_flag": "restates the result" if r["status"] == "rated" and restates(c["why"]) else None})
    out = {"scores": scores,
           "drivers": {d["driver"]: {**{k: d[k] for k in ("paragraph", "car_potential", "on_course_result", "luck_removed", "mistakes")},
                                     "occasion": d["occasion"] if d["occasion"] and council.occasion_within(d["occasion"], n) else None}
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
