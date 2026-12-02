"""Scale helpers and the §6 pit-stop guide (the old §1/§11 score arithmetic is gone: ADR 0004)."""

from pathlib import Path

import pytest

from f1pipeline.framework import load_framework
from f1pipeline.scoring import clamp, half, pit_stop_score

REPO = Path(__file__).resolve().parents[2]
N = load_framework(REPO / "F1 Retrospective Rating Framework (2010–).md", REPO / "framework.yaml").numbers


@pytest.mark.parametrize("x, score", [(6.25, 6.5), (6.75, 7), (6.24, 6), (6.74, 6.5)])
def test_half_point_tie_rule(x, score):
    assert half(x) == score


def test_clamped_to_scale():
    assert (clamp(N, 11), clamp(N, 0.2), clamp(N, 7)) == (10, 1, 7)


def test_pit_stops_against_era_median():
    assert pit_stop_score(N, [2.3, 2.5], 2.4)["score"] == 6.5
    assert pit_stop_score(N, [2.0, 2.2], 2.6)["score"] == 7.5  # 0.5 s faster → +1
    assert pit_stop_score(N, [], 2.4)["status"] == "N/A"
