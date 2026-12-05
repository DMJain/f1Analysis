"""The checks: code tests every number the Chair and the Writer wrote against the data sheet, and flags loaded words
(spec: Checks; stories 69-72; framework §12 data hygiene; ADR 0004). A failed check never fails the round.

Number check: every gap or time ("5.5 s", "1:54.2"), lap ("lap 34"), position ("P3", "finished 3rd") and points figure
("25 points") in a text is matched against the data-sheet facts (with research facts) of the drivers and teams the text is
about: those its sentence names and those its place in the output names. A figure matches when it equals a sheet value to
the precision it is written in (5.5 covers 5.45-5.55, 6 covers 5.5-6.5); "about", "around", "nearly" and the like widen
that to a tenth of the value (at least one unit of the last digit; two laps for a lap). Texts with wrong figures go back,
in one correction call per stage that wrote them (the Chair or the Writer, in parallel), with the wrong figures named; a
figure still wrong afterwards has its sentence removed, or, when that would leave nothing, is marked "[unverified]".

Wording check: words from the numbers file's `loaded_words` ("robbed", "gifted", "choked") are flagged for the owner, never
removed.

Stage output (checks.json in the round folder):
  {chair: the Chair's output, texts checked, writer: the Writer's output, texts checked, script: the video script (Markdown),
   numbers: {checked: figures checked, flagged: [{owner, path, figure, kind, reason, outcome: corrected|removed|unverified}], log},
   wording: [{owner, path, word, text}]}
"""

import copy
import re
import statistics
from concurrent.futures import ThreadPoolExecutor

from f1pipeline import chair, council, datasheet, llm, stages, weekend, writer

SECONDS = re.compile(r"(?<![\d.:])(\d+(?:\.\d+)?) ?(?:s|secs?|seconds?)\b")
LAPTIME = re.compile(r"(?<![\d:])(\d{1,2}):(\d{2}(?:\.\d+)?)(?![\d:])")
LAP = re.compile(r"\blap (\d+)\b", re.I)
# A position: "P3", or an ordinal read as a place ("finished 3rd", "3rd place"), not a count ("his 3rd win").
POSITION = re.compile(r"\bP(\d{1,2})\b|\b(?:finished|finishing|from|to|qualified|started|ran|running|in|was|up|down|classified)\s+(\d{1,2})(?:st|nd|rd|th)\b"
                      r"|\b(\d{1,2})(?:st|nd|rd|th)\s+(?:place|position|on the grid)\b", re.I)
POINTS = re.compile(r"\b(\d+) points?\b")
ABOUT = re.compile(r"\b(?:about|around|roughly|nearly|almost|approximately|close to|over|under|more than|less than|just|some)\s*$", re.I)
PIT = re.compile(r"\b(?:pit|pits|pitted|pitting|boxed|box)\b|\bstop(?:s|ped)?\b(?!\s+(?:it|him|her|them)\b)", re.I)  # "stopped him" is a retirement
SENTENCE = re.compile(r"((?<=[.!?])\s+|\n+)")  # sentence or line breaks, kept when a text is put back together
CLAUSE = re.compile(r"[,;:]|\b(?:and|but|while|before|after)\b", re.I)  # a pit word speaks for the laps in its own clause only
KINDS = ("s", "lap", "pos", "pts", "stop")

FIX = """You wrote texts for a Formula 1 round review and code checked their numbers against the data sheet (data_sheet.json in
your working directory, the round folder, and story_editor.json's `stakes` for standings; read them with your file tools, Read, Grep, Glob). Each text in `problems` has figures
that don't match the data sheet: `figures` names them and why. Rewrite each text with those figures corrected to what the
data sheet says, or with the claim left out if the data sheet doesn't hold it. Change nothing else: same voice, same verdicts,
no new facts. Answer with every path you were given and its whole rewritten text.
"""


def fix_agent(owner: str) -> llm.Agent:
    schema = {"type": "object", "required": ["texts"], "additionalProperties": False, "properties": {"texts": {"type": "array", "items": {
        "type": "object", "required": ["path", "text"], "additionalProperties": False, "properties": {"path": {"type": "string"}, "text": {"type": "string"}}}}}}
    return llm.Agent(name=owner, prompt=FIX, schema=schema, role=owner)


# --- what the data sheet holds -----------------------------------------------------------------------------------------

def _kind(key: str) -> str | None:
    if key.endswith("_s") or key in ("seconds", "duration", *datasheet.compute.QUALI):
        return "s"
    if "lap" in key:
        return "lap"
    if "position" in key or key == "grid":
        return "pos"
    return "pts" if key.endswith("points") else None


def _numbers(value, key=""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _numbers(v, k)
    elif isinstance(value, list):
        for v in value:
            yield from _numbers(v, key)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        yield key, value


class Known:
    """The sheet's values per subject (driver id, team id, "race") and kind: s (seconds), lap, pos, pts, stop (pit-stop laps)."""

    def __init__(self, sheet: dict, scale_max: float):
        self.sheet, self.scale_max = sheet, scale_max
        self.by: dict = {}
        for f in sheet["facts"]:
            got = self.of(f["subject"])
            for key, v in _numbers(f["value"]):
                key = "lap" if f["kind"] == "race_segments" else key
                if k := _kind(key):
                    got[k].add(v)
                    if f["kind"] == "pit_stop" and k == "lap":
                        got["stop"].add(v)
        self.drivers = sheet["drivers"]
        self.teams = {}
        for d, x in self.drivers.items():
            self.teams.setdefault(x["team"], []).append(d)
        self.names = {d: {d, x["name"].split()[-1].lower()} for d, x in self.drivers.items()} | {
            t: {t, t.replace("_", " ")} for t in self.teams}
        self._medians(sheet)
        # finishing gaps between cars classified next to each other (shortcut: gaps at other laps aren't candidates unless
        # both drivers are named; upgrade if the Writer starts quoting mid-race gaps)
        finish = writer.order(sheet)
        for a, b in zip(finish, finish[1:]):
            self._gap(a, b)

    def _medians(self, sheet):
        """The pit-stop medians the texts compare, per team and for the field, and each team's difference to the field."""
        stops = {(f["subject"], f["value"].get("lap")): f["value"]["duration_s"] for f in sheet["facts"]
                 if f["kind"] == "pit_stop" and f["value"] and f["value"].get("duration_s") is not None}
        if not stops:
            return
        field = statistics.median(stops.values())
        self.of("race")["s"].add(field)
        for team, drivers in self.teams.items():
            if own := [v for (d, _), v in stops.items() if d in drivers]:
                self.of(team)["s"].update({statistics.median(own), abs(statistics.median(own) - field)})

    def of(self, subject):
        return self.by.setdefault(subject, {k: set() for k in KINDS})

    def _last(self, d):
        laps = datasheet._laps(self.sheet, d)
        return max(laps) if laps else None

    def _gap(self, a, b):
        la, lb = self._last(a), self._last(b)
        if la and la == lb and (g := datasheet.gap(self.sheet, a, b, la)) is not None:
            self.of(a)["s"].add(abs(g))
            self.of(b)["s"].add(abs(g))

    def named(self, sentence: str, about) -> set:
        low = sentence.lower()
        found = {x for x, words in self.names.items() if any(re.search(rf"\b{re.escape(w)}\b", low) for w in words)}
        found |= {x for x in about if x in self.names}
        return found | {d for t in found if t in self.teams for d in self.teams[t]}

    def pool(self, named: set, kind: str) -> set:
        subjects = named or set(self.by)
        subjects |= {self.drivers[d]["team"] for d in subjects if d in self.drivers}  # a driver's car: their team's facts (car potential)
        return set().union(*(self.of(x)[kind] for x in subjects | {"race"}))

    def wrong(self, sentence: str, about) -> list[dict]:
        """The figures in one sentence the sheet doesn't hold: [{figure, kind, reason}]."""
        named = self.named(sentence, about)
        clean = writer.ID.sub(lambda m: " " * len(m.group()), sentence)  # fact IDs aren't figures
        for d in sorted(named & set(self.drivers)):  # gaps between two drivers the sentence names
            for e in sorted(named & set(self.drivers)):
                if d < e:
                    self._gap(d, e)
        bad = []
        for kind, rx in (("s", SECONDS), ("s", LAPTIME), ("lap", LAP), ("pos", POSITION), ("pts", POINTS)):
            for m in rx.finditer(clean):
                about_ = bool(ABOUT.search(clean[max(0, m.start() - 20):m.start()]))
                num = next(g for g in m.groups() if g is not None)
                if rx is LAPTIME:
                    value, digits = int(m.group(1)) * 60 + float(m.group(2)), m.group(2)
                else:
                    value, digits = float(num), num
                decimals = len(digits.split(".")[1]) if "." in digits else 0
                clause = CLAUSE.split(clean[:m.start()])[-1] + m.group() + CLAUSE.split(clean[m.end():])[0]
                if reason := self._fails(kind, value, decimals, about_, named, clause):
                    bad.append({"figure": m.group().strip(), "kind": kind, "reason": reason})
        return bad

    def _fails(self, kind, value, decimals, about, named, clause) -> str | None:
        if kind == "s":
            pool = self.pool(named, "s")
            unit = 10 ** -decimals
            tol = max(unit, value * 0.1) if about else unit / 2
            return None if not pool or any(abs(abs(v) - value) <= tol + 1e-9 for v in pool) else "no gap or time in the data sheet matches it"
        if kind == "lap":
            slack = 2 if about else 0
            stops = self.pool(named, "stop") if named and PIT.search(clause) else set()
            if stops:
                return None if any(abs(v - value) <= slack for v in stops) else f"the data sheet has their stops on laps {sorted(int(v) for v in stops)}"
            last = max(self.pool(named, "lap"), default=None)
            return None if last is None or 1 <= value <= last + slack else f"the data sheet's laps run to {int(last)}"
        if kind == "pos":
            if not named:
                return None if 1 <= value <= len(self.drivers) else f"the field was {len(self.drivers)} cars"
            pool = self.pool(named, "pos")
            return None if not pool or value in pool else "none of their positions in the data sheet is that"
        pool = self.pool(named, "pts")
        # shortcut: "points" also counts rating points (a score is at most the scale's top); upgrade if that hides wrong championship points
        return None if not pool or value in pool or value <= self.scale_max else "no points total in the data sheet matches it"


# --- the stage ---------------------------------------------------------------------------------------------------------

def _sentences(text: str) -> list[str]:
    return SENTENCE.split(text)  # even items: sentences; odd: the breaks between them


def _wrong(known: Known, text: str, about) -> list[dict]:
    return [b for i, s in enumerate(_sentences(text)) if i % 2 == 0 for b in known.wrong(s, about)]


def _strip(known: Known, text: str, about) -> tuple[str, list[dict]]:
    """Remove every sentence holding a wrong figure; if that leaves nothing, mark the wrong figures [unverified] instead."""
    parts, gone, kept = _sentences(text) + [""], [], []
    for sentence, brk in zip(parts[::2], parts[1::2]):
        bad = known.wrong(sentence, about)
        gone += [{**b, "outcome": "removed"} for b in bad]
        if not bad:
            kept += [sentence + brk]
        elif "\n" in brk and kept:  # a removed sentence takes its break with it, never a paragraph's end
            kept[-1] = kept[-1].rstrip() + brk
    if not gone:
        return text, []
    if out := "".join(kept).strip():
        return out, gone
    for b in gone:
        text = text.replace(b["figure"], f"{b['figure']} [unverified]", 1)
    return text, [{**b, "outcome": "unverified"} for b in gone]


def run(ctx, inputs: dict) -> dict:
    sheet = weekend.sheet(inputs["data_sheet"], inputs["weekend_research"])
    top = ctx.framework.numbers["scale"]["max"]
    # the Writer may also quote the story editor's standings; the Chair never saw them
    known = {"chair": Known(sheet, top), "writer": Known({**sheet, "facts": sheet["facts"] + inputs["story_editor"]["stakes"]}, top)}
    out = {"chair": copy.deepcopy(inputs["chair"]), "writer": copy.deepcopy(inputs["writer"])}
    prose = {o: {p: (t, a) for p, t, a in writer.texts(out[o])} for o in out}
    checked = sum(len(rx.findall(t)) for o in prose for t, _ in prose[o].values() for rx in (SECONDS, LAPTIME, LAP, POSITION, POINTS))
    first = {o: {p: bad for p, (t, a) in prose[o].items() if (bad := _wrong(known[o], t, a))} for o in out}
    log: list[dict] = []

    def correct(owner):
        question = {"problems": [{"path": p, "text": prose[owner][p][0], "figures": bad} for p, bad in first[owner].items()],
                    "data_sheet": {"file": "data_sheet.json", "sha256": council.sha(inputs["data_sheet"])}}
        try:
            answer = ctx.agent(fix_agent(owner), "numbers", question)
        except stages.Overrun:  # the stage's budget killed the call: finish with code alone, never fail the round (story 70)
            log.append({"owner": owner, "reason": "the correction call ran past the checks stage's budget and was stopped: wrong figures are removed"})
            return {}
        except (llm.CallFailed, llm.InvalidOutput) as exc:
            log.append({"owner": owner, "reason": f"the correction call failed ({type(exc).__name__}: {exc}): wrong figures are removed"})
            return {}
        return {t["path"]: t["text"] for t in answer["texts"] if t["path"] in first[owner]}

    asked = [o for o in out if first[o]]
    with ThreadPoolExecutor(max_workers=len(asked) or 1) as pool:
        fixed = dict(zip(asked, pool.map(correct, asked)))
    flagged = []
    for o in asked:
        for path, bad in first[o].items():
            text, about = fixed[o].get(path, prose[o][path][0]), prose[o][path][1]
            still = {b["figure"] for b in _wrong(known[o], text, about)}
            flagged += [{"owner": o, "path": path, **b, "outcome": "corrected"} for b in bad if path in fixed[o] and b["figure"] not in still]
            text, outcomes = _strip(known[o], text, about)
            flagged += [{"owner": o, "path": path, **b} for b in outcomes]
            writer.put(out[o], path, text)
    words = ctx.framework.numbers["loaded_words"]
    loaded = re.compile(rf"\b({'|'.join(map(re.escape, words))})\b", re.I)
    wording = [{"owner": o, "path": p, "word": m.group(1).lower(), "text": t} for o in out for p, t, _ in writer.texts(out[o]) for m in loaded.finditer(t)]
    script = writer.script(out["chair"], out["writer"], sheet)
    if "candidates" in inputs["story_editor"]:  # lean writing: code adds the tables, after the number check
        out["writer"]["article"] += "\n\n" + writer.score_tables(out["chair"], out["writer"], sheet)
    return {**out, "script": script, "numbers": {"checked": checked, "flagged": flagged, "log": log},
            "wording": wording}


def store(ctx, out: dict) -> None:
    """The checked headline goes with the run (a correction may have changed it)."""
    chair.store(ctx, out["chair"])


def params(ctx) -> dict:
    return {"guidance": ctx.guidance(), "loaded_words": ctx.framework.numbers["loaded_words"]}


def ratings(ctx, inputs: dict) -> list[dict]:
    """The save stage: the Chair's ratings from its checked texts; the race's paragraph is the Writer's race story."""
    checked = inputs["checks"]
    rows = chair.ratings(ctx, {**inputs, "chair": checked["chair"]})
    return [{**r, "paragraph": checked["writer"]["story"]} if r["kind"] == "race" else r for r in rows]
