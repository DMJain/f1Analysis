"""Calibration comparison (spec: Calibration comparison, story 86): a run against the six chat models' score tables
in calibration/ and the adjudicated calibration/verdicts.md."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from f1pipeline import calibration, storage
from f1pipeline.app import create_app
from tests.test_calendar_api import env  # noqa: F401 (fixture)

ROUNDS = {(2010, 1): (24, 12), (2010, 19): (24, 12), (2011, 7): (24, 12), (2012, 7): (24, 12),
          (2021, 2): (20, 10), (2021, 19): (20, 10), (2021, 22): (20, 10)}
MODELS = {"claude-haiku-5-5", "claude-opus-5-5", "claude-sonet-5-5", "gemini-3-1-pro", "gemini-hydrogen", "gemini-neon"}


def test_every_calibration_file_parses_seven_races_six_models_each_with_the_expected_rows():
    assert calibration.ROUNDS == set(ROUNDS)
    for (season, rnd), (drivers, teams) in ROUNDS.items():
        tables = calibration.tables(season, rnd)
        assert set(tables) == MODELS, (season, rnd)  # incl. the bharain / abu-dhani / " copy" file names
        for model, rows in tables.items():
            kinds = [r["kind"] for r in rows]
            extra = 1 if (season, rnd, model) == (2011, 7, "claude-sonet-5-5") else 0  # Sonnet adds the injured Pérez as NR
            assert (kinds.count("driver"), kinds.count("team"), kinds.count("race")) == (drivers + extra, teams, 1), (season, rnd, model)


def test_cells_are_numbers_nr_or_empty_and_only_sao_paulo_has_sprint_scores():
    alonso = next(r for r in calibration.tables(2010, 1)["claude-opus-5-5"] if r["name"] == "Fernando Alonso")
    assert alonso == {"kind": "driver", "name": "Fernando Alonso", "team": "Ferrari",
                      "qualifying": 7.5, "sprint": None, "race": 8.5, "weekend": 8.5}
    sonnet = calibration.tables(2011, 7)["claude-sonet-5-5"]
    assert next(r for r in sonnet if r["name"] == "Sergio Pérez")["weekend"] == "NR"
    assert all(r["sprint"] is not None for r in calibration.tables(2021, 19)["gemini-hydrogen"] if r["kind"] == "driver")


def test_a_round_without_calibration_files_has_no_tables_and_no_report():
    assert calibration.tables(2025, 14) is None
    assert calibration.report(2025, 14, RUN5) is None


RUN5 = json.loads((Path(__file__).parent / "fixtures" / "run5_2010_bahrain_v3.json").read_text(encoding="utf-8"))["ratings"]


def row(rep, kind, subject):
    return next(r for r in rep["rows"] if (r["kind"], r["subject"]) == (kind, subject))


def test_bahrain_2010_six_model_median_for_alonso_is_8_5():
    alonso = row(calibration.report(2010, 1, RUN5), "driver", "alonso")
    assert (alonso["median"], alonso["low"], alonso["high"], alonso["models"]) == (8.5, 8.0, 9.5, 6)


def test_run_5_scores_quoted_in_the_spec_compare_with_the_six_model_median():
    rep = calibration.report(2010, 1, RUN5)
    quoted = {"alguersuari": (8.5, 6.0), "bruno_senna": (8.0, 5.75), "rosberg": (9.0, 7.5), "hamilton": (6.5, 7.75), "petrov": (3.5, 6.0)}
    assert {s: (row(rep, "driver", s)["run"], row(rep, "driver", s)["median"]) for s in quoted} == quoted
    assert (row(rep, "team", "ferrari")["run"], row(rep, "team", "ferrari")["low"], row(rep, "team", "ferrari")["high"]) == (7.5, 8.0, 9.0)
    assert row(rep, "race", "race")["run"] == 3.5


def test_run_5_has_11_of_24_drivers_within_one_point_and_its_misses_are_listed_biggest_first():
    rep = calibration.report(2010, 1, RUN5)
    # 11 with |run - median| <= 1; the spec's "7 of 24" does not reproduce (see the ticket's Comments)
    assert rep["within"] == {"count": 11, "of": 24, "share": 11 / 24}
    assert round(rep["mean_offset"], 2) == 0.48  # (run - median) over the 24 drivers: run 5 scored high
    assert [(m["subject"], m["offset"]) for m in rep["misses"]] == [
        ("alguersuari", 2.5), ("hrt", 2.5), ("petrov", -2.5), ("bruno_senna", 2.25), ("trulli", 2.25)]  # HRT: 5.5 against 3
    assert row(rep, "driver", "chandhok")["within"] is True  # exactly one point counts
    assert row(rep, "driver", "chandhok")["nr"] == 3


def test_verdicts_are_read_per_subject_as_about_x_or_ranges_with_session_forms_and_nr():
    v = calibration.parse_verdicts()
    assert set(v) == calibration.ROUNDS
    bahrain = v[(2010, 1)]
    assert bahrain == {"ferrari": {"weekend": (8.5, 8.5)}, "alonso": {"weekend": (8.5, 8.5)}, "vettel": {"weekend": (8.5, 9.0)},
                       "sutil": {"weekend": (5.5, 6.0)}, "petrov": {"weekend": (5.5, 6.5)}, "race": {"weekend": (4.5, 5.0)}}
    assert v[(2010, 19)]["schumacher"] == {"weekend": (4.0, 4.0)} and v[(2010, 19)]["kubica"] == {"weekend": (8.0, 8.5)}
    assert v[(2011, 7)]["kovalainen"] == {"race": "NR"}
    assert {k: v[(2012, 7)][k] for k in ("alonso", "vettel", "resta", "rosa")} == {k: {"weekend": (6.5, 6.5) if k in ("resta", "rosa") else (7.5, 7.5)} for k in ("alonso", "vettel", "resta", "rosa")}
    assert v[(2021, 2)]["raikkonen"] == {"weekend": (6.0, 6.0)} and v[(2021, 2)]["perez"] == {"weekend": (5.0, 5.0)}
    assert v[(2021, 19)]["gasly"] == {"qualifying": (9.0, 9.0), "sprint": (6.0, 6.0), "race": (7.0, 7.0), "weekend": (7.5, 7.5)}
    assert v[(2021, 19)]["ferrari"] == {"weekend": (7.5, 7.5)}
    assert v[(2021, 22)]["race"] == {"weekend": (8.0, 8.0)} and v[(2021, 22)]["norris"] == {"weekend": (7.5, 8.0)}


def test_the_report_shows_the_verdict_and_whether_the_run_is_within_half_a_point_of_it():
    rep = calibration.report(2010, 1, RUN5)
    ferrari, petrov = row(rep, "team", "ferrari"), row(rep, "driver", "petrov")
    assert (ferrari["verdict"], ferrari["within"], ferrari["within_verdict"]) == ((8.5, 8.5), True, False)  # 7.5: a point off the median is within, a point off "about 8.5" is not
    assert (petrov["verdict"], petrov["within"], petrov["within_verdict"]) == ((5.5, 6.5), False, False)
    assert (row(rep, "driver", "vettel")["verdict"], row(rep, "driver", "vettel")["within_verdict"]) == ((8.5, 9.0), True)
    assert row(rep, "driver", "button")["verdict"] is None and row(rep, "driver", "button")["within_verdict"] is None


def seed(config):
    """Run 5 as it was recorded (2010 Bahrain v3), plus a run of a round with no calibration files."""
    storage.migrate(config.db_path)
    with storage.connect(config.db_path) as conn:
        for season, rnd in ((2010, 1), (2025, 14)):
            conn.execute("INSERT INTO rounds (season, round, name, date, circuit_id, circuit_name) VALUES (?, ?, 'GP', '2010-03-14', 'c', 'C')", (season, rnd))
        for run_id, season, rnd in ((5, 2010, 1), (6, 2025, 14)):
            conn.execute("INSERT INTO runs (id, season, round, version, reason, status, doc_sha256, numbers_sha256, provider, created_at)"
                         " VALUES (?, ?, ?, 1, 'new', 'failed', 'd', 'n', 'claude', '2026-12-01')", (run_id, season, rnd))
            for r in RUN5:
                conn.execute("INSERT INTO ratings (run_id, kind, subject, session, name, team, status, score, breakdown, notes)"
                             " VALUES (?, ?, ?, ?, ?, ?, ?, ?, '{}', '{}')", (run_id, r["kind"], r["subject"], r["session"], r["name"], r["team"], r["status"], r["score"]))


def test_the_api_reports_a_run_of_a_calibration_round_and_404s_for_other_rounds(env):
    config, _, _ = env
    seed(config)
    with TestClient(create_app(config)) as c:
        rep = c.get("/runs/5/calibration")
        assert rep.status_code == 200
        assert rep.json()["within"] == {"count": 11, "of": 24, "share": 11 / 24}
        assert c.get("/runs/6/calibration").status_code == 404  # the admin shows nothing
        assert c.get("/runs/99/calibration").status_code == 404


def test_the_command_line_prints_the_report_for_a_run(env, capsys):
    config, _, _ = env
    seed(config)
    assert calibration.main(["5", "--data-dir", str(config.data_dir)]) == 0
    out = capsys.readouterr().out
    assert "2010 round 1, run 5: 11 of 24 drivers within one point of the six-model median (46%), mean offset +0.48" in out
    assert "Jaime Alguersuari" in out and "Biggest misses: Jaime Alguersuari +2.5, hrt +2.5, Vitaly Petrov -2.5" in out
    assert calibration.main(["6", "--data-dir", str(config.data_dir)]) == 1
    assert "no calibration files for 2025 round 14" in capsys.readouterr().err


FACTS = Path(__file__).parent / "fixtures" / "verdict_facts.json"


def test_the_settled_facts_fixture_matches_verdicts_md_with_subjects_numbers_and_uncertain_marks():
    facts = json.loads(FACTS.read_text(encoding="utf-8"))["facts"]
    assert facts == calibration.parse_facts()  # regenerate: python -m f1pipeline.calibration --facts > tests/fixtures/verdict_facts.json
    assert len(facts) == 10 + 7 + 9 + 8 + 7 + 8 + 10 and {(f["season"], f["round"]) for f in facts} == calibration.ROUNDS
    spark = facts[0]
    assert (spark["id"], spark["subjects"], spark["uncertain"]) == ("2010-1-01", ["vettel"], False)
    assert {"33", "34", "2:01.5", "2:04", "5.5", "8"} <= set(spark["numbers"])
    sutil = next(f for f in facts if f["text"].startswith("Sutil hit Kubica"))
    assert sutil["uncertain"] is True and sutil["subjects"] == ["sutil", "kubica"]
    assert next(f for f in facts if "Williams, 69 points" in f["text"])["subjects"] == ["williams", "force_india", "barrichello", "sutil"]


def test_an_nr_against_a_number_is_a_miss_unless_the_verdict_says_nr():
    ratings = [r | ({"status": "NR", "score": None} if r["session"] == "weekend" and r["subject"] in ("alonso", "webber") else {}) for r in RUN5]
    rep = calibration.report(2010, 1, ratings, verdicts={(2010, 1): {"webber": {"weekend": "NR"}}})
    assert row(rep, "driver", "webber")["verdict"] == "NR" and row(rep, "driver", "webber")["within_verdict"] is True
    assert row(rep, "driver", "alonso")["run"] == "NR" and row(rep, "driver", "alonso")["within"] is False
    assert row(rep, "driver", "webber")["within"] is True
    assert rep["within"]["count"] == 10
