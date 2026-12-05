"""Pipeline API seam: awkward weekends and interruptions (framework §11), run end to end from fetch to the published export.

Each test records a race (test_compute.Race) and council replies, runs the round, publishes it through the API and checks
both the review API and the exported site data. `swept` also checks the export holds only published data.
(The per-session judging edge cases went with the old judges: the council judges the weekend whole, ADR 0004.)
"""

import json
from contextlib import contextmanager

from tests.fakes.ai_cli import CLAUDE_USAGE_LIMIT, COUNCIL
from tests.test_calendar_api import BASE, env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_runs_api import ok
from tests.test_staged_run import ai, council_calls, finish  # noqa: F401 (ai is a fixture)


@contextmanager
def swept(env, race, before=None, pages=(), stopped=None):
    """Run the round, publish it and yield (client, data, exported round detail); the export must hold only published data."""
    config = env[0]
    with ran(env, race, before, pages, stopped) as (c, data):
        ok(c.post("/runs/1/publish", json={"confirm": True}))
        files = {p.relative_to(config.export_dir).as_posix(): p.read_text(encoding="utf-8") for p in config.export_dir.rglob("*.json")}
        assert [f for f in files if f.startswith("rounds/")] == [f"rounds/{race.season}-{race.rnd}.json"]
        dump = "".join(files.values())
        for private in ('"notes"', '"prompt"', '"raw_output"', "You are ", "structured_output", "total_cost_usd"):
            assert private not in dump, private
        detail = json.loads(files[f"rounds/{race.season}-{race.rnd}.json"])
        assert detail["version"] == ok(c.get("/runs/1"))["version"] and ok(c.get("/runs/1"))["status"] == "published"
        yield c, data, detail


def rated(detail):
    return {d["driver"]: d["sessions"]["weekend"]["status"] for d in detail["drivers"]}


def test_a_2010_thin_data_race_with_no_pit_data_or_fastf1_runs_to_the_end_with_the_gaps_marked_missing(env, ai):
    finish(ai)
    race = Race(season=2010)
    race.timing = False  # no FastF1 before 2018; Bridgestone tyres, no compound data
    with swept(env, race) as (c, data, detail):
        run = ok(c.get("/runs/1"))
        sheet = ok(c.get("/runs/1/data-sheet"))
    assert run["data_confidence"] == detail["data_confidence"] == "thin"
    assert {"pit_stops", "tyres"} <= set(data["unknown"])
    assert any(f["source"] == "missing" for f in sheet["facts"])  # left for the weekend research stage to fill
    assert set(rated(detail).values()) == {"rated"}


def test_offline_mid_fetch_pauses_the_run_and_resume_finishes_it_with_no_repeated_fetches(env, ai):
    finish(ai)
    transport = env[1]
    url = f"{BASE}/2018/2/qualifying.json?limit=100&offset=0"
    seen = {}

    def drop(t, _):
        t.fail(url, *["network"] * 6)  # the first try and every retry fail

    def resume(c, run):
        assert run["status"] == "paused_offline"
        seen["before"] = set(transport.requests) - {url}
        transport.requests.clear()
        ok(c.post("/runs/1/resume"))

    with swept(env, Race(), drop, stopped=resume) as (_, _, detail):
        pass
    assert transport.requests[0] == url and not set(transport.requests) & seen["before"]
    assert set(rated(detail).values()) == {"rated"}


def test_a_usage_limit_mid_run_pauses_the_queue_and_resume_finishes_it_from_the_council_stage(env, ai):
    ai.reply(COUNCIL, CLAUDE_USAGE_LIMIT, once=True)
    finish(ai)

    def resume(c, run):
        assert run["status"] == "paused_limit" and ok(c.get("/queue"))["paused"]
        ok(c.post("/queue/resume"))

    with swept(env, Race(), stopped=resume) as (c, _, detail):
        run = ok(c.get("/runs/1"))
    assert {s["name"]: s["attempts"] for s in run["stages"]} == {"season_dossier": 1, "data_sheet": 1, "weekend_research": 1, "evidence": 1, "council": 2, "outlier_recheck": 1, "chair": 1, "story_editor": 1, "writer": 1, "checks": 1, "save": 1}
    assert len(council_calls(ai)) == 5 + 1 and set(rated(detail).values()) == {"rated"}
