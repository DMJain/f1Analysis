"""Scoring engine (seam 2): the framework maths applied directly to judged inputs."""

from pathlib import Path

import pytest

from f1pipeline.framework import load_framework
from f1pipeline.scoring import (
    ScoringError, pit_stop_score, race_score, reliability_score, score_session, team_score, weekend_score,
)

REPO = Path(__file__).resolve().parents[2]
FW = load_framework(REPO / "F1 Retrospective Rating Framework (2010–).md", REPO / "framework.yaml")
N = FW.numbers


def race(**kw):
    return score_session(N, {"session": "race", "driver": "VER", **kw})


@pytest.mark.parametrize(
    "finish, expected, score, row",
    [
        (1, [3, 5], 9, "win"),  # 8 + beat Expected by 2 (+1)
        (1, [1, 2], 8, "win"),
        (2, [4, 6], 8.5, "beat_expected"),  # 7.5 + 2 positions (+1)
        (4, [3, 5], 6.5, "matched_expected"),
        (7, [3, 5], 5, "below_expected"),  # gap exactly 2
        (8, [3, 5], 4.5, "below_expected"),  # gap exactly 3
        (9, [3, 5], 4.5, "below_expected"),
        (11, [3, 5], 4, "below_expected"),
        (12, [3, 5], 3.5, "below_expected"),
        (20, [3, 5], 3.5, "below_expected"),
    ],
)
def test_starting_point_from_controlled_result(finish, expected, score, row):
    r = race(finish=finish, expected=expected)
    assert r["status"] == "rated"
    assert r["score"] == score
    assert r["breakdown"]["start"]["row"] == row


def solo(impact=1.0, band="moderate", **kw):
    return {"id": "m1", "band": band, "impact": impact, "fault": {"VER": 1.0}, **kw}


def test_expected_win_starts_at_7_5():
    r = race(finish=1, expected=[1, 1], expected_win=True)
    assert (r["score"], r["breakdown"]["start"]["row"]) == (7.5, "expected_win")


def test_beat_expected_addition_stops_at_1_5():
    r = race(finish=2, expected=[7, 8])  # 5 positions above
    assert r["breakdown"]["additions"][0]["value"] == 1.5
    assert r["score"] == 9


def test_additions_stop_at_the_cap():
    adds = [{"name": "racecraft", "value": 1, "ref": "r1"}, {"name": "damage_management", "value": 1, "ref": "r2"}]
    assert race(finish=4, expected=[3, 5], additions=adds)["score"] == 8  # 6.5 + 2, cap 8
    assert race(finish=8, expected=[3, 5], additions=adds)["score"] == 6.5  # 4.5 + 2, cap 6.5


def test_addition_out_of_range_is_rejected_not_clipped():
    with pytest.raises(ScoringError, match="tyre_energy"):
        race(finish=4, expected=[3, 5], additions=[{"name": "tyre_energy", "value": 0.75}])
    with pytest.raises(ScoringError, match="racecraft"):
        race(finish=4, expected=[3, 5], additions=[{"name": "racecraft", "value": -0.5}])


def test_inherited_win_earns_additions_only_with_leaders_pace():
    adds = [{"name": "racecraft", "value": 1, "ref": "r"}]
    assert race(finish=1, expected=[3, 4], inherited_win=True)["score"] == 8
    with pytest.raises(ScoringError, match="leaders' pace"):
        race(finish=1, expected=[3, 4], inherited_win=True, additions=adds)
    assert race(finish=1, expected=[3, 4], inherited_win=True, matched_leaders_pace=True, additions=adds)["score"] == 10


def test_uncontrollable_loss_starts_from_on_course_result_without_deduction():
    r = race(finish=9, expected=[3, 5], neutralisations=[{"event": "puncture from debris", "adjust": -5, "ref": "n1"}])
    assert r["breakdown"]["start"]["controlled_position"] == 4
    assert r["score"] == 6.5 and r["breakdown"]["deductions"] == []


def test_good_luck_is_neutralised_too():
    r = race(finish=3, expected=[5, 6], neutralisations=[{"event": "lucky SC", "adjust": 2}])
    assert r["breakdown"]["start"]["row"] == "matched_expected"


def test_self_inflicted_loss_starts_from_on_course_result_and_takes_one_deduction():
    r = race(finish=15, on_course=4, expected=[3, 5], deductions=[solo(1.5, caused_loss=True)])
    # 6.5 from on-course P4 minus 1.5 once; not P15's 3.5 minus it again
    assert r["score"] == 5
    assert len(r["breakdown"]["deductions"]) == 1


def test_a_mistake_is_never_counted_twice():
    with pytest.raises(ScoringError, match="counted once"):
        race(finish=6, expected=[3, 5], deductions=[solo(), solo()])
    with pytest.raises(ScoringError, match="one deduction"):
        race(finish=15, on_course=4, expected=[3, 5],
             deductions=[solo(caused_loss=True), {**solo(caused_loss=True), "id": "m2"}])
    with pytest.raises(ScoringError, match="caused_loss"):
        race(finish=15, on_course=4, expected=[3, 5])


def test_deduction_formula():
    d = {"id": "c", "band": "major", "impact": 2, "fault": {"VER": 0.6, "HAM": 0.4}, "stakes": 1.25,
         "stakes_reason": "title", "allowances": [{"kind": "changing_grip"}]}
    r = race(finish=4, expected=[3, 5], deductions=[d])
    ded = r["breakdown"]["deductions"][0]
    assert ded["value"] == pytest.approx(1.125)  # 2 × 0.6 × 1.25 × 0.75
    assert r["breakdown"]["before_rounding"] == pytest.approx(5.375)
    assert r["score"] == 5.5


def test_combined_allowance_is_capped_at_0_5():
    exact = solo(2, "major", allowances=[{"kind": "changing_grip"}, {"kind": "illness_or_heat", "value": 0.25}])
    over = solo(2, "major", allowances=[{"kind": "changing_grip"}, {"kind": "damage_or_car_problem", "value": 0.5}])
    assert race(finish=4, expected=[3, 5], deductions=[exact])["breakdown"]["deductions"][0]["allowance"] == 0.5
    ded = race(finish=4, expected=[3, 5], deductions=[over])["breakdown"]["deductions"][0]
    assert (ded["allowance"], ded["value"]) == (0.5, 1)


@pytest.mark.parametrize(
    "change, message",
    [
        ({"impact": 2}, "impact for moderate"),
        ({"band": "huge"}, "unknown impact band"),
        ({"fault": {"VER": 0.65, "HAM": 0.35}}, "10% steps"),
        ({"fault": {"VER": 0.6, "HAM": 0.3}}, "100%"),
        ({"stakes": 1.3, "stakes_reason": "title"}, "stakes"),
        ({"stakes": 1.1}, "stakes_reason"),
        ({"allowances": [{"kind": "illness_or_heat", "value": 0.6}]}, "illness_or_heat"),
    ],
)
def test_invalid_deductions_are_rejected(change, message):
    with pytest.raises(ScoringError, match=message):
        race(finish=4, expected=[3, 5], deductions=[{**solo(), **change}])


def test_teammate_incident_includes_cost_to_team():
    d = solo(1.0, fault={"VER": 0.5, "PER": 0.5}, team_cost={"band": "severe", "impact": 4, "ref": "lost 1-2"})
    ded = race(finish=4, expected=[3, 5], deductions=[d])["breakdown"]["deductions"][0]
    assert ded["value"] == 2  # max(1, 4) × 0.5


@pytest.mark.parametrize(
    "deduct, band, score",
    [(0.25, "minor", 6.5), (0.75, "moderate", 6), (1.25, "moderate", 5.5)],  # 6.25 → 6.5, 5.75 → 6, 5.25 → 5.5
)
def test_half_point_tie_rule(deduct, band, score):
    assert race(finish=4, expected=[3, 5], deductions=[solo(deduct, band)])["score"] == score


def test_clamped_to_scale():
    r = race(finish=20, expected=[1, 2], deductions=[solo(5, "severe")])
    assert r["breakdown"]["before_rounding"] < 1 and r["score"] == 1


def test_eye_test_after_rounding_may_pass_the_cap():
    r = race(finish=4, expected=[3, 5], additions=[{"name": "racecraft", "value": 1}, {"name": "racing_iq", "value": 0.5}],
             eye_test={"value": 1, "reason": "drove past the car"})
    assert (r["breakdown"]["rounded"], r["score"]) == (8, 9)


def test_eye_test_at_exactly_10_is_clamped_again():
    r = race(finish=1, expected=[4, 5], additions=[{"name": "racecraft", "value": 0.5}],
             eye_test={"value": 0.5, "reason": "x"})
    assert (r["breakdown"]["rounded"], r["score"]) == (10, 10)


@pytest.mark.parametrize("eye", [{"value": 1.5, "reason": "x"}, {"value": 0.5}, {"value": 0.3, "reason": "x"}])
def test_eye_test_limits(eye):
    with pytest.raises(ScoringError, match="eye test"):
        race(finish=4, expected=[3, 5], eye_test=eye)


def test_override_is_kept_next_to_the_original():
    r = race(finish=4, expected=[3, 5], override={"score": 7, "reason": "owner"})
    assert r["score"] == 7 and r["breakdown"]["rounded"] == 6.5
    assert r["breakdown"]["override"]["reason"] == "owner"


def test_breakdown_has_every_part():
    r = race(finish=2, expected=[3, 5], additions=[{"name": "racecraft", "value": 0.5, "ref": "lap 12 pass"}],
             neutralisations=[{"event": "VSC", "adjust": 0, "ref": "n"}], deductions=[solo(0.25, "minor", ref="lock-up")],
             eye_test={"value": -0.5, "reason": "x"})
    b = r["breakdown"]
    assert b["start"] == {"row": "beat_expected", "value": 7.5, "cap": 10, "controlled_position": 2, "expected": [3, 5]}
    assert b["additions"][1] == {"name": "racecraft", "range": [0, 1], "value": 0.5, "ref": "lap 12 pass"}
    ded = b["deductions"][0]
    assert {k: ded[k] for k in ("band", "band_range", "impact", "fault_share", "stakes", "allowance", "value", "ref")} == {
        "band": "minor", "band_range": [0.25, 0.5], "impact": 0.25, "fault_share": 1.0, "stakes": 1.0,
        "allowance": 0, "value": 0.25, "ref": "lock-up"}
    assert b["neutralisations"][0]["event"] == "VSC"
    assert b["eye_test"]["value"] == -0.5 and b["override"] is None


def test_qualifying_pole_is_the_win_row_and_sprint_uses_race_rows():
    q = score_session(N, {"session": "qualifying", "driver": "VER", "finish": 1, "expected": [1, 2]})
    s = score_session(N, {"session": "sprint", "driver": "VER", "finish": 6, "expected": [3, 4]})
    assert (q["breakdown"]["start"]["row"], q["score"]) == ("win", 8)
    assert (s["breakdown"]["start"]["row"], s["score"]) == ("below_expected", 5)


def test_nr_and_na_are_distinct_from_zero_and_each_other():
    nr, na = race(status="NR"), race(status="N/A")
    assert (nr["status"], na["status"]) == ("NR", "N/A")
    assert nr["score"] is None and na["score"] is None


@pytest.mark.parametrize("distance, status", [(0.24, "NR"), (0.25, "rated")])
def test_mechanical_dnf_needs_a_quarter_distance(distance, status):
    r = race(finish=18, expected=[3, 5], neutralisations=[{"event": "engine", "adjust": -14}],
             mechanical_dnf={"distance_run": distance})
    assert r["status"] == status


def test_lap1_retirement():
    hit = {"id": "t1", "band": "severe", "impact": 3, "fault": {"VER": 0, "HAM": 1.0}, "caused_loss": True}
    assert race(finish=20, on_course=4, expected=[3, 5], lap1_retirement=True, deductions=[hit])["status"] == "NR"
    part = {**hit, "fault": {"VER": 0.3, "HAM": 0.7}}
    r = race(finish=20, on_course=4, expected=[3, 5], lap1_retirement=True, deductions=[part])
    assert r["status"] == "rated" and r["score"] == 5.5  # 6.5 − 3 × 0.3 = 5.6


def test_stakes_for_double_points_and_fastest_lap_eras():
    dp = solo(1, stakes=1.25, stakes_reason="double_points")
    assert race(season=2014, round=19, finish=4, expected=[3, 5], deductions=[dp])["status"] == "rated"
    with pytest.raises(ScoringError, match="double-points"):
        race(season=2015, round=19, finish=4, expected=[3, 5], deductions=[dp])
    fl = solo(1, stakes=1.1, stakes_reason="fastest_lap_point")
    for season in (2019, 2024):
        assert race(season=season, finish=4, expected=[3, 5], deductions=[fl])["status"] == "rated"
    for season in (2018, 2025):
        with pytest.raises(ScoringError, match="fastest-lap"):
            race(season=season, finish=4, expected=[3, 5], deductions=[fl])


def rated(score):
    return {"status": "rated", "score": score}


def test_weekend_weights():
    assert weekend_score(N, {"race": rated(8), "qualifying": rated(6)})["score"] == 7.5  # 7.4
    r = weekend_score(N, {"race": rated(8), "qualifying": rated(6), "sprint": rated(4)})
    assert r["breakdown"]["mean"] == pytest.approx(6.9) and r["score"] == 7


def test_weekend_drops_unrated_sessions_and_scales_back_up():
    r = weekend_score(N, {"race": race(status="NR"), "qualifying": rated(6), "sprint": rated(9)})
    assert r["score"] == 7  # (6×0.25 + 9×0.15) / 0.4 = 7.125
    assert weekend_score(N, {"race": race(status="NR"), "qualifying": race(status="N/A")})["status"] == "NR"


def test_team_score_weighted_mean_with_car_fit_at_half():
    cats = {"strategy": 8, "pit_stops": 8, "race_operations": 8, "reliability": 8, "car_fit_upgrades": 2, "driver_management": 8}
    r = team_score(N, cats)
    assert r["breakdown"]["mean"] == pytest.approx(41 / 5.5) and r["score"] == 7.5
    with pytest.raises(ScoringError, match="categories"):
        team_score(N, {"strategy": 8})


def test_pit_stops_against_era_median():
    assert pit_stop_score(N, [2.3, 2.5], 2.4)["score"] == 6.5
    assert pit_stop_score(N, [2.0, 2.2], 2.6)["score"] == 7.5  # 0.5 s faster → +1
    assert pit_stop_score(N, [], 2.4)["status"] == "N/A"


def test_reliability_customer_pu_failure_counts_half():
    assert reliability_score(N, [])["score"] == 10
    assert reliability_score(N, [{"kind": "team"}])["score"] == 6
    assert reliability_score(N, [{"kind": "customer_pu"}])["score"] == 8


def test_race_score_equal_weight_mean_rounded_to_half():
    cats = {"fight_for_win": 9, "battles": 7, "unpredictability": 6, "strategic_intrigue": 7, "stakes": 8, "significance": 6}
    r = race_score(N, cats)
    assert r["breakdown"]["mean"] == pytest.approx(43 / 6) and r["score"] == 7
