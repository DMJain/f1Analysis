"""The council, the outlier re-check and saving the council's scores (spec: The council, Council output, Aggregation;
stories 35-45, 52-55; framework §1, §2.4, §5, §6, §7, §9, §9.1, §11; ADR 0004).

Five members (Analyst, Racer, Engineer, Fan, Bias auditor) score the whole round in parallel, blind to each other: the
council role with its lens added to its instructions as which evidence it weighs more. Each reads the evidence packs, the
data sheet and ledgers in full and the framework sections, ranks the grid, then scores every driver per session, every
team and the race. Code checks the rules it can (NR only where §11 allows, occasion within its bound and named, evidence
IDs exist, a driver ranked above their teammate not scored below them without a note), sends violations back once and
drops what still fails for that member and subject. A member whose call fails twice is dropped with a note; fewer than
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

from f1pipeline import datasheet, evidence, llm, stages, storage, weekend

RUBRIC = ("§1", "§2.4", "§5", "§6", "§7", "§9", "§11")
NR_REASONS = ("did_not_start", "few_green_flag_laps")  # §11, the reasons code can check against the data sheet
LEDGERS = ("incidents", "luck", "calls", "stewarding")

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

Your working directory is the round folder; search it with your file tools (Read, Grep, Glob), you have no web access.
Read each subject's evidence pack first (`evidence.packs`: the §2.4 checklist items with their evidence or a gap), then read
in full the files in `read_in_full` (the data sheet: every fact with an ID, D001...; the incident, luck, call-owner and
stewarding ledgers; the dossiers), and the anchors in framework.md §9.1. The folder is your only source: never invent a
number it doesn't hold. The framework sections you score by are below.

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
3. Every team in `teams`: score (strategy and pit-wall calls are the team's; a driver's own crash is not), category notes
   (§6), evidence points, why.
4. The race: score for the racing (§7), category notes, integrity_flag (null unless a disputed race-control call decided
   it, §8), evidence points, why.

If `rejected` is in the input, your previous answer broke those rules: answer again in full with them fixed.

Framework sections (from the doc):
"""

RECHECK = """You are re-checking scores you gave as a council member rating one Formula 1 round, retrospectively. Each score
in `scores` (with your own reasoning for it) was flagged for a re-check. Your working directory is the round folder: check
each score against the data sheet (data_sheet.json), the ledgers and the anchors in framework.md §9.1 with your file
tools (Read, Grep, Glob). Keep the score if the evidence holds it, or change it if it doesn't; either way give the reason,
citing fact IDs. Answer for every score in `scores`, in half points on the §9 scale.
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


def schema(n: dict, sessions: list[str]) -> dict:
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
        "race": obj({"score": half(n), "categories": notes, "integrity_flag": {"type": ["string", "null"]}, "evidence": points, "why": text}),
    })


def complete(drivers: list[str], teams: list[str]):
    """Every driver ranked and scored once, every team once; an NR cell has its reason and a scored one none."""
    def errors(out) -> str | None:
        if sorted(out["ranking"]) != sorted(drivers):
            return f"rank every driver in `drivers` exactly once: expected {sorted(drivers)}, got {sorted(out['ranking'])}"
        if sorted(d["driver"] for d in out["drivers"]) != sorted(drivers):
            return f"score every driver in `drivers` exactly once: expected {sorted(drivers)}, got {sorted(d['driver'] for d in out['drivers'])}"
        if sorted(t["team"] for t in out["teams"]) != sorted(teams):
            return f"score every team in `teams` exactly once: expected {sorted(teams)}, got {sorted(t['team'] for t in out['teams'])}"
        for d in out["drivers"]:
            for s, c in d["scores"].items():
                if (c["score"] is None) != (c["nr_reason"] is not None):
                    return f"{d['driver']} {s}: a score has nr_reason null; an NR has score null and its §11 reason"
        return None
    return errors


def member(fw, name: str, drivers: list[str], teams: list[str], sessions: list[str]) -> llm.Agent:
    """One council member: the council role with its lens. Agent name "council" for all (feedback and calibration notes
    reach every member); the step subject is the member's name."""
    title, lens = MEMBERS[name]
    return llm.Agent(name="council", prompt=INSTRUCTIONS.format(title=title, lens=lens) + llm.rubric(fw, RUBRIC),
                     schema=schema(fw.numbers, sessions), check=complete(drivers, teams), role="council_member")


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
    asked = {"season": sheet["season"], "round": sheet["round"], "sprint": sprint, "sessions": sessions, "drivers": drivers, "teams": teams,
             "data_sheet": sheet_file,  # read from the folder; its hash keys the call, so a changed sheet is never answered from an old call
             "read_in_full": [f for f, _ in evidence.FILES if f != "framework.md"] + ["framework.md (§9.1 anchors)"],
             "evidence": {"manifest": "manifest.json", "packs": {s: evidence.pack_file(s) for s in inputs["evidence"]["packs"]},
                          "sha256": sha(inputs["evidence"])}}
    known = ({f["id"] for f in sheet["facts"]} | {e["id"] for k in LEDGERS for e in research[k]} | {c["id"] for c in research["dossier"]}
             | {c["id"] for c in (inputs.get("season_dossier") or {}).get("claims") or []})
    log: list[dict] = []

    def one(name):
        agent = member(ctx.framework, name, drivers, list(teams), sessions)
        failure = None
        for _ in (1, 2):
            try:
                out = ctx.agent(agent, name, asked)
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
                out = ctx.agent(agent, name, {**asked, "rejected": [m for _, m in errors]})
                errors = violations(out, sheet, research, known, n)
            except (llm.CallFailed, llm.InvalidOutput) as exc:
                log.append({"member": name, "subject": None, "reason": f"its correction failed ({type(exc).__name__}: {exc}): its first answer is used"})
            log.extend({"member": name, "subject": s, "reason": f"dropped after the retry: {m}"} for s, m in errors)
            out = _without(out, {s for s, _ in errors})
        return out, None

    with ThreadPoolExecutor(max_workers=len(MEMBERS)) as pool:
        got = dict(zip(MEMBERS, pool.map(one, MEMBERS)))
    members = {m: out for m, (out, _) in got.items() if out is not None}
    dropped = [{"member": m, "reason": f"dropped for this round: {why}"} for m, (out, why) in got.items() if out is None]
    if len(members) < n["council"]["min_members"]:
        raise TooFewMembers(f"only {len(members)} of {len(MEMBERS)} council members succeeded (at least {n['council']['min_members']:g} needed): "
                            + "; ".join(f"{d['member']} {d['reason']}" for d in dropped) + ". Resume the run to retry them")
    return {"sessions": sessions, "subjects": {"drivers": drivers, "teams": teams, "race": True}, "data_sheet": sheet_file,
            "members": members, "dropped": dropped, "log": log}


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


def recheck_agent(n: dict) -> llm.Agent:
    item = obj({"kind": {"enum": ["driver", "team", "race"]}, "subject": {"type": "string"}, "session": {"type": "string"},
                "score": half(n), "reason": {"type": "string", "minLength": 1}})
    return llm.Agent(name="council_recheck", prompt=RECHECK, role="council_member", schema=obj({"scores": {"type": "array", "items": item}}))


def recheck(ctx, inputs: dict) -> dict:
    """The outlier re-check stage: each member with outliers re-checks them all in one call, in parallel, blind."""
    council, n = inputs["council"], ctx.framework.numbers
    focus = set(inputs.get("focus") or ())  # a feedback re-run: only its subjects are re-checked, the parent's re-checks stand
    first = aggregate(council["members"], n)
    flagged: dict = {}
    for r in (r for r in first if not focus or subject_of(r["kind"], r["subject"]) in focus):
        for m, s in r["council"].items():
            if s is not None and r["median"] is not None and abs(s - r["median"]) > n["council"]["outlier_distance"]:
                flagged.setdefault(m, []).append(r)
    agent, log = recheck_agent(n), []

    def one(m):
        answer = council["members"][m]
        asked = {"member": m, "data_sheet": council["data_sheet"],
                 "scores": [{"kind": r["kind"], "subject": r["subject"], "session": r["session"], "score": r["council"][m],
                             "your_reasoning": own(answer, r["kind"], r["subject"])} for r in flagged[m]]}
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
