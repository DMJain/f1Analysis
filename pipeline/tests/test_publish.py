"""Pipeline API seam: publishing a run, the site export (published runs only) and database backups."""

import json
import sqlite3

from fastapi.testclient import TestClient

from f1pipeline import storage
from f1pipeline.app import create_app
from tests.fakes.ai_cli import CHAIR_ROUND, MEMBERS, RESEARCH, SIX, chair_round, claude_result, council, member, research
from tests.test_calendar_api import env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran, record_circuit, rename
from tests.test_runs_api import idle, ok, record_season, run_rounds, wait_until
from tests.test_staged_run import ai, finish  # noqa: F401 (ai is a fixture)


def publish(c, run_id, **body):
    return c.post(f"/runs/{run_id}/publish", json=body)


def statuses(c, *ids):
    return [ok(c.get(f"/runs/{i}"))["status"] for i in ids]


def read(config, path):
    return json.loads((config.export_dir / path).read_text(encoding="utf-8"))


def again(c, race):
    run_rounds(c, race.rnd, season=race.season)
    wait_until(c, idle)


def test_publishing_marks_the_run_published_supersedes_the_old_one_and_exports_only_published_runs(env, ai):
    finish(ai)
    config = env[0]
    race = Race()
    with ran(env, race) as (c, _):
        res = ok(publish(c, 1))
        assert res["run"]["status"] == "published" and res["build_command"] == "pnpm build:site"
        assert read(config, "rounds/2018-2.json")["version"] == 1
        again(c, race)  # v2 awaits review: the site still shows v1
        assert read(config, "rounds/2018-2.json")["version"] == 1
        ok(publish(c, 2))
        assert statuses(c, 1, 2) == ["superseded", "published"]
        assert publish(c, 2).status_code == 409  # already published
        assert publish(c, 1).status_code == 409  # unpublishing / going back is not a thing: publish a newer version instead
    index = read(config, "index.json")
    assert index["schema_version"] == 2 and index["seasons"] == [{"season": 2018, "published": 1}]
    season = read(config, "seasons/2018.json")
    [r2] = [r for r in season["rounds"] if r["round"] == 2]
    assert r2["published"]["version"] == 2 and all(r["published"] is None for r in season["rounds"] if r["round"] != 2)
    detail = read(config, "rounds/2018-2.json")
    assert detail["version"] == 2 and detail["data_confidence"]
    ver = next(d for d in detail["drivers"] if d["driver"] == "verstappen")
    assert ver["one_liner"] and ver["sessions"]["weekend"]["breakdown"]["council"] == {m: 6.5 for m in ("analyst", "racer", "engineer", "fan", "bias_auditor")}
    assert len(detail["teams"]) == 3 and detail["race"]["score"] == 6.5 and detail["race"]["story"] == "Verstappen controlled the race from the front and the car did the rest."  # the Writer's race story
    assert {"stewarding", "benchmark", "sources"} <= detail.keys()
    history = read(config, "drivers/verstappen.json")
    assert [(e["season"], e["round"]) for e in history["entries"]] == [(2018, 2)] and history["entries"][0]["score"] is not None
    framework = read(config, "framework.json")
    assert "Retrospective" in framework["doc"] and framework["doc_sha256"] == detail["framework"]["doc_sha256"]
    assert "links" in read(config, "lineage.json")


FIA = "https://www.fia.com/documents/decision-2021"


def test_the_export_carries_the_headline_integrity_flag_story_each_scores_why_and_council_split_and_the_stewarding_verdicts(env, ai):
    ruling = {"decision": "Only some lapped cars were let through", "session": "race", "lap": 11, "drivers": ["verstappen", "leclerc"],
              "urls": [FIA], "precedents": [{"case": "Eifel 2020", "date": "2020-10-11", "url": FIA + "-eifel"},
                                            {"case": "Germany 2019", "date": "2019-07-28", "url": FIA + "-germany"}]}
    ai.reply(RESEARCH, claude_result(research(stewarding=[ruling])))
    verdict = {"decision": "R001", "verdict": "procedurally_inconsistent", "merits": "Both raced cleanly.", "reasoning": "Unlike past practice.",
               "deciding_call": True, "normal_procedure": "Leclerc wins under the safety car.",
               "neutralised": [{"driver": "verstappen", "positions": 1, "note": "not credited"}, {"driver": "leclerc", "positions": -1, "note": "not held against"}],
               "learned_later": "An FIA review found the procedure misapplied."}
    flag = "A disputed race-control call decided the win."
    ai.reply(CHAIR_ROUND, claude_result(chair_round(race=8, integrity_flag=flag, stewarding=[verdict], headline="The restart that split a season")))
    for m, score in zip(MEMBERS, (6.5, 7, 7.5, 8, 8.5)):
        ai.reply(member(m), claude_result(council(SIX, verstappen=score, race=8)))
    finish(ai)
    config = env[0]
    with ran(env, Race(season=2021)) as (c, _):
        ok(publish(c, 1))
    detail = read(config, "rounds/2021-2.json")
    assert detail["schema_version"] == 2
    assert (detail["headline"], detail["integrity_flag"]) == ("The restart that split a season", flag)
    assert detail["race"]["story"] == "Verstappen controlled the race from the front and the car did the rest."
    ver = next(d for d in detail["drivers"] if d["driver"] == "verstappen")
    weekend = ver["sessions"]["weekend"]
    assert weekend["why"] == ver["one_liner"] == "Verstappen did what the car allowed (D001)." and ver["paragraph"]
    assert weekend["split"] == {"median": 7.5, "min": 6.5, "max": 8.5, "big": True}  # big at framework.yaml council.big_split (1.5)
    perez = next(d for d in detail["drivers"] if d["driver"] == "perez")["sessions"]["weekend"]
    assert perez["split"] == {"median": 6.5, "min": 6.5, "max": 6.5, "big": False}
    assert all(t["why"] and t["paragraph"] and "split" in t for t in detail["teams"])
    assert detail["race"]["why"] == detail["race"]["one_liner"] and detail["race"]["split"]["median"] == 8
    [s] = detail["stewarding"]
    assert (s["verdict"], s["learned_later"], s["what"]) == ("procedurally_inconsistent", "An FIA review found the procedure misapplied.", ruling["decision"])
    assert len(detail["benchmark"]) == 5  # the Chair's Benchmark divergences
    [r] = [x for x in read(config, "seasons/2021.json")["rounds"] if x["published"]]
    assert r["published"]["headline"] == "The restart that split a season" and r["published"]["race_status"] == "rated"


def test_publishing_an_older_version_needs_a_confirm_and_the_latest_stays_a_draft(env, ai):
    finish(ai)
    race = Race()
    with ran(env, race) as (c, _):
        again(c, race)
        refused = publish(c, 1)
        assert refused.status_code == 409 and "not the latest" in refused.json()["detail"]
        assert statuses(c, 1, 2) == ["needs_review", "needs_review"]
        ok(publish(c, 1, confirm=True))
        assert statuses(c, 1, 2) == ["published", "needs_review"]


def test_a_round_with_open_audit_issues_asks_for_a_confirm_before_publishing(env, ai):
    finish(ai)
    with ran(env, Race()) as (c, _):
        with storage.connect(env[0].db_path) as conn:  # an older run the Auditor left an issue open on
            conn.execute("INSERT INTO audit_issues VALUES (1, 1, 'writer', 'verstappen', 'race.one_liner', 'sentiment_as_evidence',"
                         " 'kudos is sentiment, not evidence', '[]', 'open', 0)")
        refused = publish(c, 1)
        assert refused.status_code == 409 and "1 audit issue(s) still open" in refused.json()["detail"]
        assert ok(publish(c, 1, confirm=True))["run"]["status"] == "published"


def test_the_export_never_holds_drafts_prompts_raw_ai_output_or_unverified_findings(env, ai):
    finish(ai)
    config = env[0]
    with ran(env, Race()) as (c, _):
        with storage.connect(config.db_path) as conn:
            for status, text in (("unverified", "UNVERIFIED-CLAIM"), ("verified", "VERIFIED-FACT")):
                conn.execute("INSERT INTO findings (run_id, batch, origin, kind, statement, tier, status, reasons, sources)"
                             " VALUES (1, 'initial', 'research', 'fact', ?, 1, ?, '[]', '[]')", (text, status))
        ok(publish(c, 1))
        run_rounds(c, 1, season=2018)  # a draft of another round
        wait_until(c, idle)
    dump = "".join(p.read_text(encoding="utf-8") for p in config.export_dir.rglob("*.json"))
    rounds = sorted(p.name for p in (config.export_dir / "rounds").iterdir())
    assert rounds == ["2018-2.json"]  # round 1 only has a draft
    assert "VERIFIED-FACT" in dump and "UNVERIFIED-CLAIM" not in dump
    assert "You are the" not in dump  # no agent prompt
    assert "structured_output" not in dump and "total_cost_usd" not in dump  # no raw AI CLI output
    detail = read(config, "rounds/2018-2.json")
    assert [s["statement"] for s in detail["sources"]] == ["VERIFIED-FACT"]


def test_a_council_run_publishes_its_weekend_dossier_claims_as_the_rounds_sources_with_their_urls(env, ai):
    url = "https://www.formula1.com/en/latest/article/race-report.html"
    found = {"statement": "Red Bull brought a new floor.", "kind": "claim", "tier": 1, "urls": [url], "subject": "red_bull", "date": "2018-04-08"}
    ai.reply(RESEARCH, claude_result(research(claims=[found])))
    finish(ai)
    with ran(env, Race(), pages=[url]) as (c, _):
        ok(publish(c, 1))
    assert read(env[0], "rounds/2018-2.json")["sources"] == [
        {"id": "W001", "kind": "claim", "statement": "Red Bull brought a new floor.", "subject": "red_bull", "tier": 1, "sources": [{"url": url}]}]


def test_feedback_and_calibration_notes_never_reach_the_export(env, ai):
    finish(ai)
    config = env[0]
    judged = {"kind": "driver", "subject": "verstappen", "session": "weekend"}
    with ran(env, Race()) as (c, _):
        two = ok(c.post("/runs/1/feedback", json={**judged, "text": "FEEDBACK-NOTE-TEXT",
                                                  "remember": {"agent": "council", "driver": "verstappen"}}))["run_id"]
        wait_until(c, idle)
        three = ok(c.post(f"/runs/{two}/feedback", json={**judged, "text": "FACT-FEEDBACK-TEXT", "fact": True}))["run_id"]
        wait_until(c, idle)
        with storage.connect(config.db_path) as conn:  # make the remembered note's text distinct from the feedback's
            conn.execute("UPDATE calibration_notes SET text = 'CALIBRATION-NOTE-TEXT'")
        [latest] = run_rounds(c, 2, season=2018)["created"]  # a new version that uses the calibration note
        wait_until(c, idle)
        assert latest == three + 1 and ok(c.get(f"/runs/{latest}"))["calibration_notes"]
        ok(publish(c, latest))
    dump = "".join(p.read_text(encoding="utf-8") for p in config.export_dir.rglob("*.json"))
    for private in ("FEEDBACK-NOTE-TEXT", "FACT-FEEDBACK-TEXT", "CALIBRATION-NOTE-TEXT", "calibration_notes", "owner_feedback"):
        assert private not in dump, private


def test_a_team_renamed_mid_season_keeps_each_drivers_team_per_round_and_the_lineage_map_links_the_two(env, ai):
    for team in ("force_india", "racing_point"):  # the council scores the round's teams by their names that weekend
        ai.reply(f'"{team}": [', claude_result(council(SIX, team={"verstappen": team, "perez": team})))
    finish(ai)
    config, transport, _ = env
    record_season(transport, 2018)
    record_circuit(transport, 2017, 1)
    for rnd, team in ((1, "force_india"), (2, "racing_point")):  # 2018: Force India became Racing Point after round 12
        Race(rnd=rnd).record(transport, config.fastf1)
        for kind in ("results", "qualifying"):
            rename(transport, f"https://api.jolpi.ca/ergast/f1/2018/{rnd}/{kind}.json?limit=100&offset=0", "red_bull", team)
    with TestClient(create_app(config)) as c:
        ok(c.get("/calendar/2018"))
        run_rounds(c, 1, 2, season=2018)
        wait_until(c, idle)
        assert statuses(c, 1, 2) == ["needs_review", "needs_review"], ok(c.get("/runs/2"))["error"]
        ok(publish(c, 1))
        ok(publish(c, 2))
    # team history files (with their previous/next links) come back with team ratings, a later council stage
    assert {"from": "force_india", "to": "racing_point", "season": 2018} in read(config, "lineage.json")["links"]
    perez = read(config, "drivers/perez.json")["entries"]
    assert [(e["round"], e["team"]) for e in perez] == [(1, "force_india"), (2, "racing_point")]


def backups_in(folder):
    return sorted(p.name for p in folder.glob("f1-*.sqlite3"))


def test_every_publish_backs_the_database_up_to_the_settings_folder_keeping_the_last_30(env, ai, tmp_path):
    finish(ai)
    folder = tmp_path / "OneDrive" / "f1-backups"
    folder.mkdir(parents=True)
    old = [f"f1-20260101T0000{i:02d}000000.sqlite3" for i in range(30)]
    for name in old:
        (folder / name).write_bytes(b"")
    with ran(env, Race()) as (c, _):
        assert ok(c.put("/settings/backup", json={"folder": str(folder)}))["folder"] == str(folder)
        res = ok(publish(c, 1))
        assert res["backup_warning"] is None
        status = ok(c.get("/settings/backup"))
    names = backups_in(folder)
    assert len(names) == 30 and old[0] not in names and old[1] in names  # the oldest copy went
    with sqlite3.connect(folder / names[-1]) as db:  # a real copy, taken after the publish
        assert db.execute("SELECT status FROM runs WHERE id = 1").fetchone() == ("published",)
    assert status["last"] and status["error"] is None


def test_a_missing_backup_folder_warns_but_the_publish_succeeds_and_the_backup_is_retried_next_time(env, ai, tmp_path):
    finish(ai)
    config, _, clock = env
    folder = tmp_path / "offline-drive"
    with ran(env, Race()) as (c, _):
        ok(c.put("/settings/backup", json={"folder": str(folder)}))
        res = ok(publish(c, 1))
        assert res["run"]["status"] == "published" and "backup failed" in res["backup_warning"]
        assert "backup failed" in ok(c.get("/settings/backup"))["error"]
    folder.mkdir()  # the drive is back
    with TestClient(create_app(config)) as c:  # the daily check runs when the admin starts
        assert ok(c.get("/settings/backup"))["error"] is None
    assert len(backups_in(folder)) == 1
    with TestClient(create_app(config)):  # backed up less than a day ago: no second daily copy
        pass
    assert len(backups_in(folder)) == 1
    clock.t += 25 * 3600
    with TestClient(create_app(config)):
        pass
    assert len(backups_in(folder)) == 2
