"""The framework doc and its numbers file, loaded as one immutable snapshot.

A run loads a snapshot when it starts and keeps it, so editing the doc mid-run
only affects the next run.
"""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

HEADING = re.compile(r"^(#{1,6})\s+(\d+(?:\.\d+)*)\.?\s", re.MULTILINE)


class FrameworkError(Exception):
    pass


START_CAP = ("start", "cap")
# Every key the code reads from framework.yaml: dotted path -> (§, kind, required sub-keys).
SCHEMA = {
    "scale.min": ("§9", "number"),
    "scale.max": ("§9", "number"),
    "scale.step": ("§9", "number"),
    "starting_points.win": ("§1", "start_cap"),
    "starting_points.expected_win": ("§1", "start_cap"),
    "starting_points.beat_expected": ("§1", "start_cap"),
    "starting_points.matched_expected": ("§1", "start_cap"),
    "starting_points.below_expected.cap": ("§1", "number"),
    "starting_points.below_expected.by_gap": ("§1", "gaps"),
    "additions.beat_expected_per_position": ("§1", "number"),
    "additions.beat_expected_max": ("§1", "number"),
    "additions.racecraft": ("§1", "range"),
    "additions.damage_management": ("§1", "range"),
    "additions.tyre_energy": ("§1", "range"),
    "additions.adaptability": ("§1", "range"),
    "additions.racing_iq": ("§1", "range"),
    "ceiling_caps.at": ("§9", "number"),
    "ceiling_caps.below": ("§9", "number"),
    "eye_test.max_abs": ("§1", "number"),
    "eye_test.may_exceed_cap": ("§1", "bool"),
    "impact_bands.minor": ("§5.2", "range"),
    "impact_bands.moderate": ("§5.2", "range"),
    "impact_bands.major": ("§5.2", "range"),
    "impact_bands.severe": ("§5.2", "range"),
    "fault_step": ("§5", "number"),
    "stakes_multiplier": ("§5.2", "range"),
    "human_allowance.changing_grip": ("§5.2", "number"),
    "human_allowance.damage_or_car_problem": ("§5.2", "range"),
    "human_allowance.illness_or_heat": ("§5.2", "range"),
    "human_allowance.combined_cap": ("§5.2", "number"),
    "pattern_rule_min_repeats": ("§5.2", "number"),
    "mechanical_dnf_min_distance": ("§11", "number"),
    "pace.clean_air_gap_s": ("§2.3", "number"),
    "pace.fuel_effect_s_per_kg": ("§2.3", "number"),
    "pace.race_fuel_kg": ("§2.3", "number"),
    "pace.min_clean_laps": ("§2.3", "number"),
    "pace.setup_bias_min_ranks": ("§2.3", "number"),
    "pace.drs_gap_s": ("§4.2", "number"),
    "pace.drs_from_season": ("§4.2", "number"),
    "regulations": ("§2.1", "strings"),
    "weekend_weights.normal": ("§11", "weights", ("race", "qualifying")),
    "weekend_weights.sprint": ("§11", "weights", ("race", "qualifying", "sprint")),
    "team_weights": ("§6", "weights", ("strategy", "pit_stops", "race_operations", "reliability", "car_fit_upgrades", "driver_management")),
    "customer_pu_failure_share": ("§6", "number"),
    "pit_stop_scoring.at_median": ("§6", "number"),
    "pit_stop_scoring.per_second": ("§6", "number"),
    "reliability_scoring.no_failures": ("§6", "number"),
    "reliability_scoring.per_failure": ("§6", "number"),
    "points_system.double_points_rounds": ("§11", "strings"),
    "points_system.fastest_lap_point_seasons": ("§11", "range"),
    "points_system.race_points": ("§2.1", "numbers"),
    "race_weights": ("§7", "weights", ("fight_for_win", "battles", "unpredictability", "strategic_intrigue", "stakes", "significance")),
    "pre_race_expectation": ("§7", "weights", ("grid", "practice_long_run", "last5_avg_finish")),
    "track_difficulty_min_races": ("§4.2", "number"),
    "research.max_extra_rounds": ("§15.4", "number"),
    "research.retrospective_after_days": ("§15.4", "number"),
    "source_tiers.unknown": ("§10.2", "number"),
    "source_tiers.domains": ("§14.1", "tiers"),
    "blocklist_domains": ("§15.5", "strings"),
    "blocklist_paths": ("§15.5", "strings"),
    "blocked_content_keywords": ("§15.4", "strings"),
}


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_range(v) -> bool:
    return isinstance(v, list) and len(v) == 2 and all(map(_is_number, v))


def _check(path: str, sect: str, kind: str, value, keys=()) -> None:
    def bad(why: str):
        raise FrameworkError(f"framework.yaml: {path} ({sect}) {why}")

    if kind == "number" and not _is_number(value):
        bad("must be a number")
    if kind == "bool" and not isinstance(value, bool):
        bad("must be true or false")
    if kind == "range":
        if not _is_range(value):
            bad("must be a [min, max] pair of numbers")
        if value[0] > value[1]:
            bad(f"range is not ordered: {value[0]} > {value[1]}")
    if kind == "start_cap":
        if not isinstance(value, dict) or not all(_is_number(value.get(k)) for k in START_CAP):
            bad("must have numeric start and cap")
        if value["start"] > value["cap"]:
            bad("start is above cap")
    if kind == "gaps":
        if not isinstance(value, list) or not value or not all(
            isinstance(r, dict) and _is_number(r.get("max_gap")) and _is_number(r.get("start")) for r in value
        ):
            bad("must be a non-empty list of {max_gap, start}")
    if kind == "strings" and not (isinstance(value, list) and value and all(isinstance(s, str) for s in value)):
        bad("must be a non-empty list of strings")
    if kind == "numbers" and not (isinstance(value, list) and value and all(map(_is_number, value))):
        bad("must be a non-empty list of numbers")
    if kind == "tiers" and not (isinstance(value, dict) and value and all(isinstance(v, dict) and _is_number(v.get("tier")) for v in value.values())):
        bad("must map each domain to {tier, country?}")
    if kind == "weights":
        if not isinstance(value, dict):
            bad("must be a mapping of weights")
        for k in keys:
            if k not in value:
                raise FrameworkError(f"framework.yaml: missing key {path}.{k} ({sect})")
        for k, w in value.items():
            if not _is_number(w) or w < 0:
                raise FrameworkError(f"framework.yaml: {path}.{k} ({sect}) weight must be a non-negative number")


def validate_numbers(numbers) -> None:
    if not isinstance(numbers, dict):
        raise FrameworkError("framework.yaml: must be a mapping of keys")
    for path, (sect, kind, *keys) in SCHEMA.items():
        node = numbers
        parts = path.split(".")
        for i, part in enumerate(parts):
            if not isinstance(node, dict) or part not in node:
                raise FrameworkError(f"framework.yaml: missing key {'.'.join(parts[: i + 1])} ({sect})")
            node = node[part]
        _check(path, sect, kind, node, *keys)
    scale = numbers["scale"]
    if scale["min"] > scale["max"]:
        raise FrameworkError("framework.yaml: scale.min (§9) is above scale.max")
    if scale["step"] != 0.5:
        raise FrameworkError(f"framework.yaml: scale.step (§9) must be 0.5, got {scale['step']}")


@dataclass(frozen=True)
class Framework:
    doc_text: str
    numbers: dict
    doc_sha256: str
    numbers_sha256: str

    def section(self, ref: str) -> str:
        """Text of a § section by heading number, e.g. "§5.2", including its subsections."""
        number = ref.removeprefix("§").strip()
        headings = list(HEADING.finditer(self.doc_text))
        for i, h in enumerate(headings):
            if h.group(2) == number:
                level = len(h.group(1))
                end = len(self.doc_text)
                # any heading at the same or a higher level ends the section, numbered or not
                for nxt in re.finditer(r"^(#{1,6})\s", self.doc_text[h.end():], re.MULTILINE):
                    if len(nxt.group(1)) <= level:
                        end = h.end() + nxt.start()
                        break
                return self.doc_text[h.start():end].rstrip() + "\n"
        raise FrameworkError(f"unknown framework section {ref!r}")


def load_framework(doc_path: Path, numbers_path: Path) -> Framework:
    doc_bytes = Path(doc_path).read_bytes()
    numbers_bytes = Path(numbers_path).read_bytes()
    numbers = yaml.safe_load(numbers_bytes) or {}
    validate_numbers(numbers)
    return Framework(
        doc_text=doc_bytes.decode("utf-8"),
        numbers=numbers,
        doc_sha256=hashlib.sha256(doc_bytes).hexdigest(),
        numbers_sha256=hashlib.sha256(numbers_bytes).hexdigest(),
    )
