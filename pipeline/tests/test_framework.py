import re
from pathlib import Path

import pytest
import yaml

from f1pipeline.framework import load_framework, FrameworkError

REPO = Path(__file__).resolve().parents[2]
DOC = REPO / "F1 Retrospective Rating Framework (2010–).md"
NUMBERS = REPO / "framework.yaml"


def test_section_returns_that_subsection_only():
    fw = load_framework(DOC, NUMBERS)
    text = fw.section("§5.2")
    assert text.startswith("### 5.2 Impact bands")
    assert "Pattern rule" in text
    assert "## 6. Team categories" not in text


def test_unknown_section_is_an_error():
    fw = load_framework(DOC, NUMBERS)
    with pytest.raises(FrameworkError, match="§99.1"):
        fw.section("§99.1")


def test_old_13_and_new_15_both_resolve():
    fw = load_framework(DOC, NUMBERS)
    assert fw.section("§13").startswith("## 13. Data sources by year")
    assert "### 13.2" in fw.section("§13")
    assert fw.section("§15").startswith("## 15. Sources: data, context and blocklist")
    assert fw.section("§15.5").startswith("### 15.5 Full blocklist")


def test_doc_with_en_dash_and_spaces_in_name_loads(tmp_path):
    doc = tmp_path / "F1 Retrospective Rating Framework (2010–).md"
    doc.write_bytes(DOC.read_bytes())
    assert load_framework(doc, NUMBERS).section("§9").startswith("## 9. Scale")


def test_snapshot_keeps_its_fingerprints_when_doc_is_edited(tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("## 1. One\nold text\n", encoding="utf-8")
    started = load_framework(doc, NUMBERS)

    doc.write_text("## 1. One\nnew text\n", encoding="utf-8")
    assert "old text" in started.section("§1")

    nxt = load_framework(doc, NUMBERS)
    assert "new text" in nxt.section("§1")
    assert nxt.doc_sha256 != started.doc_sha256
    assert nxt.numbers_sha256 == started.numbers_sha256


def numbers_with(tmp_path, change):
    data = yaml.safe_load(NUMBERS.read_text(encoding="utf-8"))
    change(data)
    path = tmp_path / "framework.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def test_real_numbers_file_is_valid():
    fw = load_framework(DOC, NUMBERS)
    assert fw.numbers["scale"]["step"] == 0.5


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda d: d["scale"].pop("step"), "scale.step (§9)"),
        (lambda d: d.pop("impact_bands"), "impact_bands (§5.2)"),
        (lambda d: d["starting_points"]["below_expected"].pop("by_gap"), "starting_points.below_expected.by_gap (§1)"),
        (lambda d: d.pop("blocklist_domains"), "blocklist_domains (§15.5)"),
        (lambda d: d["research"].pop("max_extra_rounds"), "research.max_extra_rounds (§15.4)"),
        (lambda d: d["weekend_weights"].pop("sprint"), "weekend_weights.sprint (§11)"),
        (lambda d: d.update(fault_step="ten"), "fault_step (§5)"),
    ],
)
def test_missing_or_malformed_key_names_key_and_section(tmp_path, change, message):
    with pytest.raises(FrameworkError, match=re.escape(message)):
        load_framework(DOC, numbers_with(tmp_path, change))


def test_range_must_be_ordered(tmp_path):
    def flip(d):
        d["impact_bands"]["major"] = [3, 1.5]

    with pytest.raises(FrameworkError, match=re.escape("impact_bands.major (§5.2)")):
        load_framework(DOC, numbers_with(tmp_path, flip))


def test_weights_must_be_non_negative(tmp_path):
    def negative(d):
        d["team_weights"]["strategy"] = -1

    with pytest.raises(FrameworkError, match=re.escape("team_weights.strategy (§6)")):
        load_framework(DOC, numbers_with(tmp_path, negative))


def test_scale_step_must_be_half(tmp_path):
    def step(d):
        d["scale"]["step"] = 1

    with pytest.raises(FrameworkError, match=re.escape("scale.step (§9)")):
        load_framework(DOC, numbers_with(tmp_path, step))


def test_fingerprints_are_sha256_of_file_bytes(tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_bytes(b"abc")
    # known SHA-256 of b"abc"
    assert load_framework(doc, NUMBERS).doc_sha256 == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )
