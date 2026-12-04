"""The council, the outlier re-check and saving the council's scores (spec: The council, Council output, Aggregation;
stories 35-45, 52-55; framework §1, §2.4, §5, §6, §7, §9, §9.1, §11; ADR 0004).

Five members (Analyst, Racer, Engineer, Fan, Bias auditor) score the whole round in parallel, blind to each other: the
council role with its lens added to its instructions as which evidence it weighs more. Each member's work is split into
calls of at most GROUP_MAX drivers, whole teams together (teammates are compared in one call), all calls of all members at
once; the race goes with the first group. Code puts what a call needs in its input: the evidence packs of its subjects (facts
summarised, claims by ID), the race's facts and ledger entries, every team's car potential, the whole grid's results (so
every call sees the field it scores against) and the dossiers' claims. A call reads nothing through tool turns (live, one
call per member reading the folder took 55 turns and 6-9 minutes). Each call ranks its drivers, then scores them per
session, its teams and (first group) the race. Code checks the rules it can (NR only where §11 allows, occasion within its bound and named, evidence
IDs exist, a driver ranked above their teammate not scored below them without a note), sends violations back once (only that
call) and drops what still fails for that member and subject. A member any of whose calls fails twice is dropped with a note; fewer than
`council.min_members` members fails the stage (resumable: the members that succeeded are reused).

The outlier re-check stage takes the median of each score; a member further than `council.outlier_distance` from it
re-checks all its outliers in one call, seeing the data sheet and its own reasoning but no other score, and the median is
recomputed. Neither stage's output goes into the round folder: a member reading files there must never find another's
scores (the Chair writes what it needs there).

Stage outputs:
  council          {sessions, subjects: {drivers, teams: {team: [drivers]}, race}, data_sheet: {file, sha256},
                    members: {member: its checked answer}, dropped: [{member, reason}], log: [{member, subject, reason}]}
  outlier_recheck  {scores: [row], rechecks: {member: [{kind, subject, session, before, after, reason}]}, log: [...]}
  row              {kind: driver|team|race, subject, session, status: rated|NR, score (= median), median, min, max, spread,
                    split, council: {member: score|None (NR)}, first: {member: score before the re-check}, nr: {member: reason},
                    rechecks: {member: {before, after, reason}}}
Subjects: a driver id, "team:<team id>", "race" (as evidence packs).
"""

import hashlib
import json
import statistics
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from f1pipeline import datasheet, digest, evidence, llm, stages, storage, weekend

RUBRIC = ("§1", "§2.4", "§5", "§6", "§7", "§9", "§11")
NR_REASONS = ("did_not_start", "few_green_flag_laps")  # §11, the reasons code can check against the data sheet
LEDGERS = ("incidents", "luck", "calls", "stewarding")
SPRINT_GROUP_MAX = 3  # a sprint weekend scores four sessions a driver: live 2021 São Paulo, 6 drivers a call wrote 30-37k tokens in 150-180 s, 4 a call 209 s for the stage
GROUP_MAX = 4  # drivers per council call, whole teams: live 2010 Bahrain, one call for 24 drivers took 6-9 min; 6 a call, the stage 189-206 s; 4 a call: 140 s

# The lens: which evidence a member weighs more, never an attitude (spec: Council output). No member is told to disagree.
MEMBERS = {
    "analyst": ("Analyst", "the data: car potential from the pace model, teammate gaps in qualifying and race pace, lap times, "
                           "stints and the computed what-if gaps in the data sheet"),
    "racer": ("Racer", "what the car allowed on track: the start and lap 1, racecraft in passes and defence (§4.2), tyre "
                       "management, traffic and conditions, and how hard each move was in that car"),
    "engineer": ("Engineer", "strategy and the car: every stop and tyre call with its owner (call_owners.json), pit-stop "
                             "times, reliability, damage, upgrades and setup direction"),
    "fan": ("Fan", "the season's context and history from season_dossier.json and the earlier rounds' verdicts: the pecking "
                   "order, debuts, firsts, streaks, what this result meant in the season, with no favourite team or driver"),
    "bias_auditor": ("Bias auditor", "fairness: apply the name-swap test to every score (would the same drive by another "
                                     "name get the same score?), and check for champion halo, result bias, nationality bias "
                                     "and narrative bias (§10.1)"),
}

INSTRUCTIONS = """You are a council member (the {title}) rating one Formula 1 round, retrospectively, on the framework below.
You score on your own: no other reviewer's scores are shown to you, and none are needed.

Your lens: weigh more heavily {lens}. The lens is which evidence you weigh more, not an attitude: judge every driver, team
and the race on all the evidence, as the framework says.

Everything you need is in the input below; do not read files (you have no web access).

Start with `digest`: each driver's whole weekend in order (what they carried in, their form, every session, positions
through the race, incidents with their own share of fault, luck, stewards). Read it as one story before any number: how
hard was what they did, and how often does a weekend like it happen? Only the driver's own driving and conduct counts
against them: a penalty or exclusion caused by the car or the team (fault [] or 0%) costs the driver nothing, and the
session is judged on what they did on track. A drive back through the field after such a setback is a difficulty that
raises the score, never a reason to hold it down. A fight stewards took no action on is not a mistake. Use the whole
scale: when a weekend is among the best a driver could produce, say 9.5 or 10; don't retreat to a safe 8 or 8.5.
Score what the §9 words mean, not the middle.

`evidence` holds each subject's
pack: the §2.4 checklist items with the fact, ledger and claim IDs that bear on them, quotes from sources, or a gap; its
data-sheet facts (lap-by-lap data summarised) and the ledger entries naming it. `race` holds the race's facts (neutralisations,
pit stops, stints, what-if gaps) and its incident and stewarding entries; `car_potential` every team's car potential; `grid`
every driver's qualifying, grid and race result (the whole field: you score only the drivers in `drivers`, against it);
`claims` the dossiers' claims (W.. weekend, S.. season) and `earlier_rounds` this season's earlier verdicts. The input is
your only source: never invent a number it doesn't hold. The framework sections you score by, with the §9.1 anchors, are
below; use the anchors so your scale is the same whichever drivers you are given.

1. `ranking`: every driver in `drivers`, best first, by how well each used their car (never by result).
2. Every driver: a score for each session in `sessions` on the §9 scale in half points, judged against that session's car
   potential (one-lap for qualifying). The weekend is a judgment of the whole weekend, not a weighting (§11). A score may be
   null only with its §11 reason in nr_reason: "did_not_start" (did not start that session), or "few_green_flag_laps"
   (under about 25% of the green-flag laps and not at fault; a driver partly or fully at fault is rated). Never NR for
   missing research. The weekend is NR only when every session is. Then car_potential, on_course_result (the luck ledger
   removed), luck_removed (gains as carefully as losses), mistakes with their fault share (§5), occasion (null unless §1
   allows it: at most half a point either way, and named), 2 or 3 evidence points each citing fact, ledger or claim IDs
   (D.., I.., L.., C.., R.., W.., S..), and the why: one or two plain sentences naming the car's level, the decisive act
   and who owned it, and which way luck ran (never restating the result, no passive voice hiding who caused it).
   note: required when you rank a driver above their teammate but score their weekend lower; say why.
   A fault split marked low confidence in the incident ledger (no source states it, or the team disputes it, e.g. blames
   the car) counts half: weigh that mistake at half its band, as §5 says. Weigh a mistake by what it cost against the whole drive (§5): an error that cost a place or two in a drive otherwise at
   or above the car's level is "one minor error" (§9: 8-8.5 for a strong drive), not the own-crash anchor (§9.1), which is
   for an error that ended the race or threw away the result.
3. Every team in `teams`: score (strategy and pit-wall calls are the team's; a driver's own crash is not), category notes
   (§6), evidence points, why. The team score judges the team's whole weekend against the Benchmark Team: its execution in
   the §6 categories and what it made of its car (both cars' results against the car's level in `car_potential`). A fast car
   alone earns nothing (raw car pace is a season-level grade), and a driver's own crash or under-delivery is the driver's
   score, not the team's. A category with no recorded call or owner is unknown: it moves the score neither way, so it never
   pulls a clean weekend down to par. Luck that came from another team (a rival's failure) is never charged against a team
   that executed cleanly: both cars home at or above the car's level, quick stops and no failure it controls is 8 or more,
   whatever it inherited. Apply §6's data guides: pit
   stops about ±2 per second of the team's figure in `pit_stops` (its median stop against this race's field median, from
   timing; pit-lane time depends on the circuit, so never compare with other races or estimate a median yourself; with no
   `pit_stops`, stops move the score only where a source names one as slow), about 4 off reliability per failure the team
   controls. Team
   anchors on the §9 scale (use the whole scale, as for drivers): about 9, a win or 1-2 with flawless stops and every call
   right; 8-8.5, both cars home at or above the car's level with quick stops and sound calls; 6-6.5, ordinary execution,
   nothing gained or lost; 5 or below, a poor call, or stops well behind the field in `pit_stops`, cost places; 3-4, a strategy call that lost a win, a
   podium or a title, or the field's slowest stops plus a failure the team controls.
4. The race, when `score_race` is true (otherwise race is null): score for the racing (§7), category notes, integrity_flag
   (null unless a disputed race-control call decided it, §8), evidence points, why. On the §9 scale for a race, par (6-6.5)
   is an ordinary race with some contested battles. Stakes and significance are categories of their own (§7): a title
   decided on the day, or a historic first, lifts a race above par (about 7 or more) even when passing was hard. A race with
   no more at stake than any round that was processional, or whose lead changed only through a failure rather than a fight,
   is below par (5.5 or lower). A real fight for the win or many merit passes is above par. Race anchors: 9-10, a classic
   where several categories are at their top (the win decided on track in the last laps, a comeback win from far back,
   chaos that produced genuine racing, a title decided on the day with a fight); 8-8.5, a strong race with a contested win
   or lasting battles through the field; 7-7.5, good racing with one category standing out.

If `rejected` is in the input, your previous answer broke those rules: answer again in full with them fixed.

Framework sections (from the doc):
"""

RECHECK = """You are re-checking scores you gave as a council member rating one Formula 1 round, retrospectively: the council's
debate. Each score in `scores` (with your own reasoning for it) is disputed: `others` holds the other members' scores and
reasons for it, unnamed. Defend your score or move: say which argument or fact decides it. Never move just to agree or to
meet in the middle; a lone score with the better facts should stand. `digest` tells each driver's weekend in order. A
driver is never charged for the car's or team's failures. Everything you need is in the input; do not read
files: `evidence` holds each subject's pack (its facts, ledger entries and checklist evidence), `race` the race's facts and
incidents, `grid` the whole field's results. Check each score against that evidence and the §9.1 anchors below. Keep the
score if the evidence holds it, or change it if it doesn't; either way give the reason, citing fact IDs. Answer for every
score in `scores`, in half points on the §9 scale.

Framework sections (from the doc):
"""


class TooFewMembers(Exception):
    """Fewer than council.min_members members succeeded: the run fails at the council stage (resume retries the rest)."""


def sha(value) -> str:
    """The sha256 of a JSON value: put in an agent's inputs, so a changed file in the round folder never reuses an old call."""
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


# --- schema and the checks that make an answer unusable (retried by the runner, then the member fails) -----------------

def obj(props: dict, optional=()) -> dict:
    """JSON Schema of an object with exactly these properties, all required but `optional`."""
    return {"type": "object", "required": [k for k in props if k not in optional], "additionalProperties": False, "properties": props}


def half(n: dict, null: bool = False) -> dict:
    """JSON Schema of a score on the §9 scale (half points); null: or null."""
    return {"type": ["number", "null"] if null else "number", "minimum": n["scale"]["min"], "maximum": n["scale"]["max"], "multipleOf": n["scale"]["step"]}


def occasion_within(o: dict, n: dict) -> bool:
    """An occasion moves a score by at most occasion_max either way, never 0 (§1)."""
    return 0 < abs(o["value"]) <= n["council"]["occasion_max"]


def schema(n: dict, sessions: list[str], race: bool = True) -> dict:
    text = {"type": "string", "minLength": 1}
    points = {"type": "array", "minItems": 2, "maxItems": 3, "items": obj({"point": text, "ids": {"type": "array", "minItems": 1, "items": {"type": "string"}}})}
    cell = obj({"score": half(n, null=True), "nr_reason": {"enum": [*NR_REASONS, None]}})
    notes = {"type": "object", "additionalProperties": {"type": "string"}}
    return obj({
        "ranking": {"type": "array", "items": {"type": "string"}},
        "drivers": {"type": "array", "items": obj({
            "driver": {"type": "string"}, "scores": obj({s: cell for s in sessions}), "car_potential": text, "on_course_result": text,
            "luck_removed": text, "mistakes": {"type": "array", "items": obj({"what": text, "fault_percent": {"type": "integer", "minimum": 0, "maximum": 100}})},
            "occasion": {"anyOf": [{"type": "null"}, obj({"value": {"type": "number"}, "reason": {"type": "string"}})]},
            "evidence": points, "why": text, "note": {"type": ["string", "null"]}})},
        "teams": {"type": "array", "items": obj({"team": {"type": "string"}, "score": half(n), "categories": notes, "evidence": points, "why": text})},
        "race": (lambda r: r if race else {"anyOf": [{"type": "null"}, r]})(
            obj({"score": half(n), "categories": notes, "integrity_flag": {"type": ["string", "null"]}, "evidence": points, "why": text})),
    })


def complete(drivers: list[str], teams: list[str]):
    """Every driver ranked and scored once, every team once (subjects not asked for are ignored: `only` drops them); an NR
    cell has its reason and a scored one none."""
    def errors(out) -> str | None:
        ranked = [d for d in out["ranking"] if d in drivers]
        if sorted(ranked) != sorted(drivers):
            return f"rank every driver in `drivers` exactly once: expected {sorted(drivers)}, got {sorted(ranked)}"
        if sorted(d["driver"] for d in out["drivers"] if d["driver"] in drivers) != sorted(drivers):
            return f"score every driver in `drivers` exactly once: expected {sorted(drivers)}, got {sorted(d['driver'] for d in out['drivers'] if d['driver'] in drivers)}"
        if sorted(t["team"] for t in out["teams"] if t["team"] in teams) != sorted(teams):
            return f"score every team in `teams` exactly once: expected {sorted(teams)}, got {sorted(t['team'] for t in out['teams'] if t['team'] in teams)}"
        for d in (d for d in out["drivers"] if d["driver"] in drivers):
            for s, c in d["scores"].items():
                if (c["score"] is None) != (c["nr_reason"] is not None):
                    return f"{d['driver']} {s}: a score has nr_reason null; an NR has score null and its §11 reason"
        return None
    return errors


def member(fw, name: str, drivers: list[str], teams: list[str], sessions: list[str], race: bool = True) -> llm.Agent:
    """One council member's call: the council role with its lens. Agent name "council" for all (feedback and calibration notes
    reach every member); the step subject is the member's name (with its group number when the round is split)."""
    title, lens = MEMBERS[name]
    return llm.Agent(name="council", prompt=INSTRUCTIONS.format(title=title, lens=lens) + llm.rubric(fw, RUBRIC),
                     schema=schema(fw.numbers, sessions, race), check=complete(drivers, teams), role="council_member")


# --- the rules code checks per subject (sent back once, then that member's score for the subject is dropped) -----------

def violations(out: dict, sheet: dict, research: dict, known: set, n: dict) -> list[tuple[str, str]]:
    """[(subject, message)] for every rule the answer breaks."""
    errors = []
    team_of = {d: v["team"] for d, v in sheet["drivers"].items()}
    at_fault = {}
    for i in research["incidents"]:
        for f in i["fault"]:
            if f["percent"] > 0:
                at_fault.setdefault(f["driver"], []).append(i["id"])
    for d in out["drivers"]:
        name = d["driver"]
        for s, c in d["scores"].items():
            if c["score"] is None and (why := _nr_wrong(sheet, n, name, s, c["nr_reason"], d["scores"], at_fault.get(name))):
                errors.append((name, f"{name} {s}: {why}"))
        if (o := d["occasion"]) is not None:
            if not occasion_within(o, n) or not o["reason"].strip():
                errors.append((name, f"{name}: occasion {o['value']:+g} is not allowed: it moves a score by at most "
                                     f"±{n['council']['occasion_max']:g}, never 0, and must be named (§1); use null if none applies"))
        errors += [(name, f"{name}: evidence ID {i} is not in the round folder") for i in _ids(d) if i not in known]
    for t in out["teams"]:
        errors += [(f"team:{t['team']}", f"team {t['team']}: evidence ID {i} is not in the round folder") for i in _ids(t) if i not in known]
    if out["race"]:
        errors += [("race", f"race: evidence ID {i} is not in the round folder") for i in _ids(out["race"]) if i not in known]
    rank = {d: i for i, d in enumerate(out["ranking"])}
    weekend_of = {d["driver"]: d["scores"]["weekend"]["score"] for d in out["drivers"]}
    for d in out["drivers"]:
        a = d["driver"]
        for b in [x for x in weekend_of if x != a and team_of.get(x) == team_of.get(a)]:
            if rank[a] < rank[b] and None not in (weekend_of[a], weekend_of[b]) and weekend_of[a] < weekend_of[b] and not (d["note"] or "").strip():
                errors.append((a, f"{a}: ranked above teammate {b} but scored lower for the weekend ({weekend_of[a]:g} against {weekend_of[b]:g}) "
                                  f"without a note: give the reason in note, or fix the ranking or the score"))
    return errors


def _ids(entry) -> list[str]:
    return [i for p in entry["evidence"] for i in p["ids"]]


def _nr_wrong(sheet, n, driver, session, reason, cells, fault) -> str | None:
    """Why this NR breaks §11 (None: allowed). Only what the data sheet and ledgers can settle is checked."""
    if session == "weekend":
        if all(cells[s]["score"] is None for s in cells if s != "weekend"):
            return None
        return "the weekend is NR only when every session is NR (§11): judge the weekend on the sessions they drove"
    cls = _value(sheet, "classification", driver, session)
    if reason == "did_not_start":
        no_lap = session == "qualifying" and not any(cls.get(k) for k in ("q1", "q2", "q3")) if cls else False
        if cls is None or cls.get("did_not_start") or cls.get("position") is None or no_lap:
            return None
        return f"NR for did_not_start, but the data sheet classifies them in {session}: score it (§11: never NR for missing research)"
    if session == "qualifying":
        return "few_green_flag_laps does not apply to qualifying: score it (§11)"
    share = None
    if session == "race" and (g := _value(sheet, "green_flag_laps", driver, "race")):
        share = g.get("share")
    if share is None and cls is not None:
        laps = [v.get("laps") or 0 for f in datasheet.find(sheet, "classification", session=session) if isinstance(v := f["value"], dict)]
        share = (cls.get("laps") or 0) / max(laps) if laps and max(laps) else None
    limit = n["mechanical_dnf_min_distance"]
    if share is not None and share >= limit:
        return f"NR for few green-flag laps, but they ran {share:.0%} of them: §11 allows NR only under about {limit:.0%}, never for missing research; score it"
    if fault:
        return f"partly or fully at fault in {', '.join(fault)}: rated, with the mistake weighed for their share (§11, §5)"
    return None


def _value(sheet, kind, driver, session):
    found = [f["value"] for f in datasheet.find(sheet, kind, subject=driver, session=session) if isinstance(f["value"], dict)]
    return found[0] if found else None


def only(out: dict, drivers: list[str], teams, race: bool) -> dict:
    """The answer for what the call asked: its drivers, teams and (first call) the race; anything else is dropped."""
    return {"ranking": [d for d in out["ranking"] if d in drivers], "drivers": [d for d in out["drivers"] if d["driver"] in drivers],
            "teams": [t for t in out["teams"] if t["team"] in teams], "race": out["race"] if race else None}


def _without(out: dict, subjects: set) -> dict:
    return {**out, "drivers": [d for d in out["drivers"] if d["driver"] not in subjects],
            "teams": [t for t in out["teams"] if f"team:{t['team']}" not in subjects], "race": None if "race" in subjects else out["race"]}


# --- the council stage -----------------------------------------------------------------------------------------------

def run(ctx, inputs: dict) -> dict:
    sheet = weekend.sheet(inputs["data_sheet"], inputs["weekend_research"])  # what data_sheet.json in the folder holds
    teams = {}
    for d, v in sheet["drivers"].items():
        teams.setdefault(v["team"], []).append(d)
    if not (focus := set(inputs.get("focus") or ())):
        return score(ctx, inputs, sheet, list(sheet["drivers"]), teams)
    got = score(ctx, inputs, sheet, [d for d in sheet["drivers"] if d in focus], {t: ds for t, ds in teams.items() if f"team:{t}" in focus})
    return merge(inputs["parent"], got, focus)


def subject_of(kind: str, subject: str) -> str:
    """A score row's subject as evidence packs and feedback name it: a driver id, "team:<id>" or "race"."""
    return {"driver": subject, "team": f"team:{subject}"}.get(kind, "race")


def merge(parent: dict, got: dict, focus: set) -> dict:
    """A feedback re-run's council output: the parent's answers with the focus subjects' entries replaced by the new ones
    (the race only when it is in focus: every call answers it, but only the race's feedback re-judges it)."""
    order = {s: i for i, s in enumerate(parent["subjects"]["drivers"])} | {s: i for i, s in enumerate(parent["subjects"]["teams"])}
    members = {}
    for m in MEMBERS:
        old, new = parent["members"].get(m), got["members"].get(m)
        if old is None and new is None:
            continue
        base = _without(old, focus) if old else {"ranking": [], "drivers": [], "teams": [], "race": None}
        if new:
            base = {**base, "drivers": base["drivers"] + [d for d in new["drivers"] if d["driver"] in focus],
                    "teams": base["teams"] + [t for t in new["teams"] if f"team:{t['team']}" in focus],
                    "race": new["race"] if "race" in focus else base["race"]}
        members[m] = {**base, "drivers": sorted(base["drivers"], key=lambda d: order[d["driver"]]), "teams": sorted(base["teams"], key=lambda t: order[t["team"]])}
    failed = {d["member"]: d["reason"] for d in got["dropped"]}
    return {**parent, "members": members, "focus": sorted(focus),
            "dropped": [d for d in parent["dropped"] if d["member"] not in got["members"]] + [d for d in got["dropped"] if d["member"] not in parent["members"]],
            "log": [x for x in parent["log"] if x["subject"] not in focus] + got["log"]
                   + [{"member": m, "subject": s, "reason": why} for m, why in failed.items() if m in parent["members"] for s in sorted(focus)]}


def score(ctx, inputs: dict, sheet: dict, drivers: list[str], teams: dict) -> dict:
    """Every member scores these drivers and teams (and the race), in parallel. A subset scores only those subjects (a
    feedback re-run of one driver or team)."""
    research, n = inputs["weekend_research"], ctx.framework.numbers
    _round_files(ctx)
    sprint = bool(datasheet.find(sheet, "classification", session="sprint"))
    sessions = ["qualifying", *(["sprint"] if sprint else []), "race", "weekend"]
    sheet_file = {"file": "data_sheet.json", "sha256": sha(sheet)}
    base = {"season": sheet["season"], "round": sheet["round"], "sprint": sprint, "sessions": sessions,
            "data_sheet": sheet_file}  # its hash keys the call, so a changed sheet is never answered from an old call
    known = ({f["id"] for f in sheet["facts"]} | {e["id"] for k in LEDGERS for e in research[k]} | {c["id"] for c in research["dossier"]}
             | {c["id"] for c in (inputs.get("season_dossier") or {}).get("claims") or []})
    shared = context(sheet, research, inputs.get("season_dossier"))
    log: list[dict] = []
    split = groups(sheet, drivers, teams, SPRINT_GROUP_MAX if sprint else GROUP_MAX)
    jobs = [(m, i) for m in MEMBERS for i in range(len(split))]

    def one(job):
        name, i = job
        ds, ts = split[i]
        race = i == 0
        agent = member(ctx.framework, name, ds, list(ts), sessions, race)
        packs = inputs["evidence"]["packs"]
        subjects = [*ds, *(f"team:{t}" for t in dict.fromkeys(sheet["drivers"][d]["team"] for d in ds)), *(f"team:{t}" for t in ts)]
        asked = {**base, "drivers": ds, "teams": ts, "score_race": race, **shared, "digest": digest.field(sheet, research, ds),
                 "evidence": {s: brief(packs[s]) for s in dict.fromkeys(subjects) if s in packs}}
        step = name if len(split) == 1 else f"{name}:{i + 1}"
        failure = None
        for _ in (1, 2):
            try:
                out = only(ctx.agent(agent, step, asked), ds, ts, race)
                break
            except llm.InvalidOutput as exc:  # the runner already asked twice
                return None, f"InvalidOutput: {exc}"
            except llm.CallFailed as exc:
                failure = f"{type(exc).__name__}: {exc}"
        else:
            return None, f"failed twice ({failure})"
        errors = violations(out, sheet, research, known, n)
        if errors:
            try:
                out = only(ctx.agent(agent, step, {**asked, "rejected": [m for _, m in errors]}), ds, ts, race)
                errors = violations(out, sheet, research, known, n)
            except (llm.CallFailed, llm.InvalidOutput) as exc:
                log.append({"member": name, "subject": None, "reason": f"its correction failed ({type(exc).__name__}: {exc}): its first answer is used"})
            log.extend({"member": name, "subject": s, "reason": f"dropped after the retry: {m}"} for s, m in errors)
            out = _without(out, {s for s, _ in errors})
        return out, None

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        done = dict(zip(jobs, pool.map(one, jobs)))
    members, dropped = {}, []
    for m in MEMBERS:
        parts = [done[(m, i)] for i in range(len(split))]
        if failed := [why for out, why in parts if out is None]:
            dropped.append({"member": m, "reason": f"dropped for this round: {'; '.join(failed)}"})
            continue
        outs = [out for out, _ in parts]
        members[m] = {"ranking": [d for o in outs for d in o["ranking"]], "drivers": [d for o in outs for d in o["drivers"]],
                      "teams": [t for o in outs for t in o["teams"]], "race": outs[0]["race"]}
    if len(members) < n["council"]["min_members"]:
        raise TooFewMembers(f"only {len(members)} of {len(MEMBERS)} council members succeeded (at least {n['council']['min_members']:g} needed): "
                            + "; ".join(f"{d['member']} {d['reason']}" for d in dropped) + ". Resume the run to retry them")
    return {"sessions": sessions, "subjects": {"drivers": drivers, "teams": teams, "race": True}, "data_sheet": sheet_file,
            "members": members, "dropped": dropped, "log": log}


def groups(sheet: dict, drivers: list[str], teams: dict, size: int = GROUP_MAX) -> list[tuple[list[str], dict]]:
    """The council calls of one member: [(drivers, {team: its drivers})], whole teams together, at most GROUP_MAX drivers a
    call (a team bigger than that still goes in one call). A team scored without its drivers (a feedback re-run) goes with them
    or alone. Always at least one call (it scores the race)."""
    out: list[tuple[list[str], dict]] = []
    cur_d: list[str] = []
    cur_t: dict = {}
    for t in dict.fromkeys(v["team"] for v in sheet["drivers"].values()):
        ds = [d for d in drivers if sheet["drivers"][d]["team"] == t]
        if not ds and t not in teams:
            continue
        if cur_d and len(cur_d) + len(ds) > size:
            out.append((cur_d, cur_t))
            cur_d, cur_t = [], {}
        cur_d = cur_d + ds
        if t in teams:
            cur_t = {**cur_t, t: teams[t]}
    if cur_d or cur_t or not out:
        out.append((cur_d, cur_t))
    return out


def brief(pack: dict) -> dict:
    """A pack as a council call's input carries it: checklist items by ID (claim statements are in `claims`), facts summarised."""
    items = [{"item": i["item"], "facts": i["facts"], "ledger": i["ledger"], "claims": [c["id"] for c in i["claims"]],
              "quotes": [q["text"] for q in i["quotes"]], "gap": i["gap"]} for i in pack["items"]]
    return {"kind": pack["kind"], "name": pack["name"], "team": pack.get("team"), "did_not_start": pack.get("did_not_start"), "note": pack.get("note"),
            "items": items, "facts": [evidence.compact(f) for f in pack["facts"]], "ledger": pack["ledger"]}


TIME_FIELDS = ("duration_s", "stationary_or_total_s", "stationary_s", "pit_time_s", "total_s", "time_s")  # the names research has used for a stop's time


def pit_stops(sheet: dict) -> dict | None:
    """§6 pit stops against this race's field: each team's median counted stop and its gap to the field's median (pit-lane
    time depends on the circuit, so the data sheet's earlier-rounds guide can't be compared across circuits). None when
    timing has no stop durations (before 2011: research gives laps only). Green-flag stops only: a stop under a safety car
    or VSC costs less pit-lane time (live 2021 São Paulo: ~18 s against ~22.7 s), so mixing them made teams that stopped
    under green look slow."""
    neutral = set()
    for f in datasheet.find(sheet, "neutralisation") + datasheet.find(sheet, "neutralisations"):
        for v in f["value"] if isinstance(f["value"], list) else [f["value"]]:
            if isinstance(v, dict) and isinstance(v.get("from_lap"), int):
                neutral.update(range(v["from_lap"], (v.get("to_lap") or v["from_lap"]) + 2))  # +1: the in-lap of a stop under it
    stops = [(f["value"]["team"], f["value"]["duration_s"], f["id"]) for f in datasheet.find(sheet, "pit_stop")
             if isinstance(f["value"], dict) and f["value"].get("team") and isinstance(f["value"].get("duration_s"), (int, float))
             and f["value"].get("counted") is not False and f["value"].get("lap") not in neutral]
    if not stops:  # before 2011 timing has no durations: research fills them, as one list or a fact per stop, in any of these fields
        team = {d: v["team"] for d, v in (sheet.get("drivers") or {}).items()}
        def time_of(v):  # the known names first, then any seconds field: research names it freely (pit_time_s, stationary_s, ...)
            known = [v[k] for k in TIME_FIELDS if isinstance(v.get(k), (int, float))]
            other = [x for k, x in v.items() if k.endswith("_s") and "gap" not in k and "lap" not in k and isinstance(x, (int, float)) and 10 <= x <= 120]
            return (known or other or [None])[0]
        found = [(f["id"], {**s, "driver": s.get("driver")}) for f in datasheet.find(sheet, "pit_stops") if isinstance(f["value"], list)
                 for s in f["value"] if isinstance(s, dict)]
        found += [(f["id"], {**f["value"], "driver": f["subject"]}) for f in datasheet.find(sheet, "pit_stop", source="research") if isinstance(f["value"], dict)]
        stops = [(team[v["driver"]], time_of(v), i) for i, v in found if v["driver"] in team and time_of(v) is not None
                 and not v.get("under_sc") and v.get("counted") is not False and v.get("lap") not in neutral]
    if not stops:
        return None
    field = statistics.median(t for _, t, _ in stops)
    teams = {}
    for team in dict.fromkeys(t for t, _, _ in stops):
        mine = [x for x in stops if x[0] == team]
        med = statistics.median(t for _, t, _ in mine)
        teams[team] = {"stops": len(mine), "median_s": round(med, 3), "vs_field_s": round(med - field, 3), "facts": [i for _, _, i in mine]}
    return {"field_median_s": round(field, 3), "by_team": teams}


def context(sheet: dict, research: dict, season_dossier: dict | None) -> dict:
    """What every council call of the round gets: the whole grid's results, every team's car potential, the race's facts and
    incidents, the dossiers' claims and the earlier rounds."""
    def value(kind, d, session):
        found = [f for f in datasheet.find(sheet, kind, subject=d, session=session)]
        return (found[0]["id"], found[0]["value"]) if found else (None, None)

    grid = {}
    for d, v in sheet["drivers"].items():
        q, g, r = value("classification", d, "qualifying"), value("grid", d, "race"), value("classification", d, "race")
        grid[d] = {"name": v["name"], "team": v["team"],
                   "qualifying": {"fact": q[0], "position": (q[1] or {}).get("position")} if q[0] else None,
                   "grid": {"fact": g[0], "grid": (g[1] or {}).get("grid"), "pit_lane_start": (g[1] or {}).get("pit_lane_start")} if g[0] else None,
                   "race": {"fact": r[0], **{k: (r[1] or {}).get(k) for k in ("position", "status", "laps", "did_not_start", "disqualified")}} if r[0] else None}
        if s := value("classification", d, "sprint")[1]:
            grid[d]["sprint"] = {k: s.get(k) for k in ("position", "status", "laps")}
    claims = research["dossier"] + ((season_dossier or {}).get("claims") or [])
    return {"grid": grid, "pit_stops": pit_stops(sheet), "car_potential": {f["subject"]: {"fact": f["id"], **(f["value"] or {})} for f in datasheet.find(sheet, "car_potential")},
            "race": {"facts": [evidence.compact(f) for f in datasheet.find(sheet, subject="race")],
                     "ledger": [e for k in ("incidents", "stewarding") for e in research[k]]},
            "claims": [{k: c.get(k) for k in ("id", "statement", "tier", "subject")} for c in claims],
            "earlier_rounds": (season_dossier or {}).get("rounds") or []}


def params(ctx) -> dict:
    return {"guidance": ctx.guidance()} | ctx.focused("council")


def _round_files(ctx) -> None:
    """The voice guide and the active calibration notes go into the round folder (spec: The round folder)."""
    ctx.folder.mkdir(parents=True, exist_ok=True)
    if ctx.config.voice_path.exists():
        (ctx.folder / "voice.md").write_text(ctx.config.voice_path.read_text(encoding="utf-8"), encoding="utf-8")
    notes = [{k: n[k] for k in ("id", "text", "agent", "circuit", "team", "driver")} for n in ctx.notes]
    stages.write(ctx.folder / "calibration_notes.json", notes)


# --- aggregation and the outlier re-check stage ----------------------------------------------------------------------

def cells(members: dict) -> dict:
    """{(kind, subject, session): {member: {score, nr_reason}}} in subject order."""
    out: dict = {}
    for m, a in members.items():
        for d in a["drivers"]:
            for s, c in d["scores"].items():
                out.setdefault(("driver", d["driver"], s), {})[m] = c
        for t in a["teams"]:
            out.setdefault(("team", t["team"], "race"), {})[m] = {"score": t["score"], "nr_reason": None}
        if a["race"]:
            out.setdefault(("race", "race", "race"), {})[m] = {"score": a["race"]["score"], "nr_reason": None}
    return out


def aggregate(members: dict, n: dict, changed: dict | None = None) -> list[dict]:
    """One row per score: the median of the members who scored it, min, max, each member's score. changed: re-checked
    scores {(member, kind, subject, session): {before, after, reason}}. NR when more members gave NR than a score."""
    changed = changed or {}
    rows = []
    for (kind, subject, session), by in cells(members).items():
        first = {m: c["score"] for m, c in by.items()}
        rechecks = {m: changed[(m, kind, subject, session)] for m in by if (m, kind, subject, session) in changed}
        final = {m: rechecks[m]["after"] if m in rechecks else s for m, s in first.items()}
        rated = [s for s in final.values() if s is not None]
        nr = {m: c["nr_reason"] for m, c in by.items() if c["score"] is None}
        status = "rated" if rated and len(rated) >= len(nr) else "NR"
        med = statistics.median(rated) if rated else None
        lo, hi = (min(rated), max(rated)) if rated else (None, None)
        rows.append({"kind": kind, "subject": subject, "session": session, "status": status, "score": med if status == "rated" else None,
                     "median": med, "min": lo, "max": hi, "spread": None if med is None else hi - lo,
                     "split": med is not None and hi - lo >= n["council"]["big_split"],
                     "council": final, "first": first, "nr": nr, "rechecks": rechecks})
    return rows


def own(answer: dict, kind: str, subject: str) -> dict | None:
    """The member's own entry (its reasoning) for a subject."""
    if kind == "race":
        return answer["race"]
    key, entries = ("driver", answer["drivers"]) if kind == "driver" else ("team", answer["teams"])
    return next((e for e in entries if e[key] == subject), None)


def recheck_agent(fw) -> llm.Agent:
    n = fw.numbers
    item = obj({"kind": {"enum": ["driver", "team", "race"]}, "subject": {"type": "string"}, "session": {"type": "string"},
                "score": half(n), "reason": {"type": "string", "minLength": 1}})
    return llm.Agent(name="council_recheck", prompt=RECHECK + llm.rubric(fw, RUBRIC), role="council_member", schema=obj({"scores": {"type": "array", "items": item}}))


def recheck(ctx, inputs: dict) -> dict:
    """The outlier re-check stage: each member with outliers re-checks them all in one call, in parallel, blind."""
    council, n = inputs["council"], ctx.framework.numbers
    focus = set(inputs.get("focus") or ())  # a feedback re-run: only its subjects are re-checked, the parent's re-checks stand
    first = aggregate(council["members"], n)
    flagged: dict = {}
    for r in (r for r in first if not focus or subject_of(r["kind"], r["subject"]) in focus):
        for m, s in r["council"].items():
            far = s is not None and r["median"] is not None and abs(s - r["median"]) > n["council"]["outlier_distance"]
            # a disputed score is debated by everyone who isn't on the median; an outlier always is
            if far or (s is not None and r["spread"] is not None and r["spread"] >= n["council"]["debate_spread"] and s != r["median"]):
                flagged.setdefault(m, []).append(r)
    agent, log = recheck_agent(ctx.framework), []
    sheet = weekend.sheet(inputs["data_sheet"], inputs["weekend_research"])
    shared = context(sheet, inputs["weekend_research"], inputs.get("season_dossier"))
    packs = inputs["evidence"]["packs"]

    def others(m, r):
        return [{"score": s, "why": (own(council["members"][x], r["kind"], r["subject"]) or {}).get("why")}
                for x, s in r["council"].items() if x != m and s is not None]

    def one(m):
        answer = council["members"][m]
        subjects = dict.fromkeys(subject_of(r["kind"], r["subject"]) for r in flagged[m])
        asked = {"member": m, "data_sheet": council["data_sheet"], "grid": shared["grid"], "race": shared["race"],
                 "evidence": {s: brief(packs[s]) for s in subjects if s in packs and s != "race"},
                 "digest": digest.field(sheet, inputs["weekend_research"], subjects),
                 "scores": [{"kind": r["kind"], "subject": r["subject"], "session": r["session"], "score": r["council"][m],
                             "your_reasoning": own(answer, r["kind"], r["subject"]), "others": others(m, r)} for r in flagged[m]]}
        try:
            return ctx.agent(agent, m, asked)["scores"]
        except (llm.CallFailed, llm.InvalidOutput) as exc:
            log.append({"member": m, "reason": f"re-check failed ({type(exc).__name__}: {exc}): its scores are kept"})
            return []

    with ThreadPoolExecutor(max_workers=max(1, len(flagged))) as pool:
        answers = dict(zip(flagged, pool.map(one, flagged)))
    changed, rechecks = {}, {}
    for m, done in (inputs["parent"]["rechecks"] if focus else {}).items():
        for x in done:
            if subject_of(x["kind"], x["subject"]) not in focus:
                changed[(m, x["kind"], x["subject"], x["session"])] = {k: x[k] for k in ("before", "after", "reason")}
                rechecks.setdefault(m, []).append(x)
    if focus:
        log = [*inputs["parent"]["log"], *log]
    for m, got in answers.items():
        asked = {(r["kind"], r["subject"], r["session"]): r["council"][m] for r in flagged[m]}
        said = {(a["kind"], a["subject"], a["session"]): a for a in got}
        for key, before in asked.items():
            a = said.get(key)
            if a is None:
                log.append({"member": m, "reason": f"no re-check answer for {' '.join(key)}: its score is kept"})
            entry = {"before": before, "after": a["score"] if a else before, "reason": a["reason"] if a else None}
            changed[(m, *key)] = entry
            rechecks.setdefault(m, []).append({"kind": key[0], "subject": key[1], "session": key[2], **entry})
    return {"scores": aggregate(council["members"], n, changed), "rechecks": rechecks, "log": log}


def recheck_params(ctx) -> dict:
    return {"council_numbers": ctx.framework.numbers["council"]} | ctx.focused("outlier_recheck")


# --- the save stage --------------------------------------------------------------------------------------------------

def ratings(ctx, inputs: dict) -> list[dict]:
    """One rating per score, with the council's detail in the breakdown. Until the Chair writes the reasons, the why is
    that of the member closest to the median (an NR's: of a member who gave NR)."""
    sheet, council = inputs["data_sheet"], inputs["council"]
    out = []
    for r in inputs["outlier_recheck"]["scores"]:
        kind, subject = r["kind"], r["subject"]
        scored = {m: s for m, s in r["council"].items() if s is not None}
        by = (min(scored, key=lambda m: abs(scored[m] - r["median"])) if r["status"] == "rated"
              else next(iter(r["nr"])))
        entry = own(council["members"][by], kind, subject)
        dropped = council["dropped"] + [{"member": x["member"], "reason": x["reason"]} for x in council["log"] if x["subject"] == subject_of(kind, subject)]
        breakdown = {k: r[k] for k in ("council", "median", "min", "max", "spread", "split", "first", "nr")}
        breakdown |= {"rechecks": r["rechecks"], "dropped": dropped, "why_from": by,
                      "nr_reason": Counter(r["nr"].values()).most_common(1)[0][0] if r["status"] == "NR" else None,
                      "evidence": entry["evidence"]}
        if kind == "driver":
            breakdown |= {k: entry[k] for k in ("car_potential", "on_course_result", "luck_removed", "mistakes", "occasion", "note")}
            name, team = sheet["drivers"][subject]["name"], sheet["drivers"][subject]["team"]
        else:
            breakdown["categories"] = entry["categories"]
            if kind == "race":
                breakdown["integrity_flags"] = {m: a["race"]["integrity_flag"] for m, a in council["members"].items() if a["race"] and a["race"]["integrity_flag"]}
            name, team = subject, subject if kind == "team" else None
        out.append({"kind": kind, "subject": subject, "session": r["session"], "name": name, "team": team, "status": r["status"],
                    "score": r["score"], "why": entry["why"], "breakdown": breakdown})
    return out


def store(ctx, rows: list[dict]) -> None:
    """Write the ratings (fresh or from a saved stage output: a re-run version has no rows until this runs)."""
    with storage.connect(ctx.config.db_path) as conn:
        conn.execute("DELETE FROM ratings WHERE run_id = ?", (ctx.run_id,))
        conn.executemany("INSERT INTO ratings (run_id, kind, subject, session, name, team, status, score, confidence, breakdown, notes, one_liner, paragraph)"
                         " VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, '{}', ?, ?)",
                         [(ctx.run_id, r["kind"], r["subject"], r["session"], r["name"], r["team"], r["status"], r["score"],
                           json.dumps(r["breakdown"]), r["why"], r.get("paragraph")) for r in rows])
