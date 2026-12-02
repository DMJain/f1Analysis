"""Records the API answers the admin's page tests render (admin/test/fixtures/), from a full run with the fake AI CLI.

Skipped unless RECORD_ADMIN_FIXTURES=1: `RECORD_ADMIN_FIXTURES=1 uv run pytest tests/test_admin_fixtures.py`. Run 1 has a
council split, a Chair score clamped to its bound, evidence packs with facts, a ledger entry, a sourced claim and gaps, and a
race integrity flag; run 2 re-runs the Chair on another model, for Compare.
"""

import json
import os
from pathlib import Path

import pytest

from f1pipeline import source_gate
from tests.fakes.ai_cli import CHAIR_DRIVERS, CHAIR_ROUND, RESEARCH, batch, chair_drivers, chair_round, claude_result, item, pack, research, retriever
from tests.test_ai_roles import write_roles
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_council import scores
from tests.test_runs_api import idle, ok, wait_until
from tests.test_staged_run import ai, finish  # noqa: F401 (ai is a fixture)
from tests.test_weekend_research import AUTOSPORT, claim, gain

OUT = Path(__file__).resolve().parents[2] / "admin" / "test" / "fixtures"
FLAG = "A late safety car decided the win: the leader had already pitted under green."
PATHS = ["", "/drivers", "/teams", "/race", "/data-sheet", "/verdicts", "/writing", "/research", "/audit", "/feedback", "/research-requests",
         "/data", "/events", "/stewarding", "/benchmark", "/calibration"]


def record(c, run_id: int, season: int) -> dict:
    """{path: JSON body} for every path that answers 200 (a missing key is a 404 to the admin)."""
    got = {f"/runs/{run_id}{p}": c.get(f"/runs/{run_id}{p}") for p in PATHS}
    got[f"/calendar/{season}"] = c.get(f"/calendar/{season}")
    return {k: r.json() for k, r in got.items() if r.status_code == 200}


@pytest.mark.skipif(not os.environ.get("RECORD_ADMIN_FIXTURES"), reason="records admin fixtures on demand")
def test_record_admin_fixtures(env, ai, tmp_path):
    scores(ai, {"analyst": {"verstappen": 7.5, "sargeant": 3}, "racer": {"verstappen": 7.5, "sargeant": 5}, "engineer": {"verstappen": 8, "sargeant": 5},
                "fan": {"verstappen": 8, "sargeant": 5}, "bias_auditor": {"verstappen": 8, "sargeant": 5.5}})  # Sargeant: a 2.5-point split, the analyst re-checked
    chair = chair_drivers(verstappen={"weekend": 9.5}, facts={"verstappen": ["D001"]})  # clamped to the bound
    chair["drivers"][0]["mistakes"] = [{"what": "Ran wide at turn 1 on lap 3", "fault_percent": 100}]
    ai.reply(CHAIR_DRIVERS, claude_result(chair), once=True)
    ai.reply(CHAIR_ROUND, claude_result(chair_round(race=7, integrity_flag=FLAG)), once=True)
    ai.reply(RESEARCH, claude_result(research(claims=[claim("Verstappen managed his tyres better than anyone in the second stint.", AUTOSPORT,
                                                            subject="verstappen")],
                                              luck=[gain("perez", 1, "safety_car", 10, "gained a place in the stops")])))
    ai.reply(batch("verstappen"), claude_result(retriever(pack("verstappen", item("car_potential", facts=["D001"]),
                                                               item("luck", ledger=["L001"]),
                                                               item("stops", claims=["W001"], quotes=[(source_gate.page_file(AUTOSPORT), f"Page {AUTOSPORT}.")])))))
    finish(ai)
    config = env[0]
    with ran(env, Race(), pages=(AUTOSPORT,)) as (c, _):
        first = record(c, 1, 2018)
        write_roles(config, tmp_path, chair={"model": "sonnet"})
        ok(c.post("/runs/1/rerun", json={"step": "chair"}))
        wait_until(c, idle)
        second = record(c, 2, 2018)
        compare = ok(c.get("/runs/compare?a=1&b=2"))
        # /settings/health runs the CLIs and the network, which tests forbid: the admin test adds a recorded-by-hand answer
        settings = {p: ok(c.get(p)) for p in ("/settings/roles", "/settings/framework", "/settings/backup", "/settings/calibration-notes", "/queue")}
    settings["/settings/roles"]["path"] = "ai-roles.yaml"  # not the machine's temp folder
    OUT.mkdir(parents=True, exist_ok=True)
    for name, body in (("run1", first), ("run2", second), ("compare", {"/runs/compare?a=1&b=2": compare}), ("settings", settings)):
        (OUT / f"{name}.json").write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
