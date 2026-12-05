"""Pipeline API seam: lean writing (.scratch/lean-pipeline/spec.md, Phase 2): code builds the brief, the Writer makes one pass,
and `lean_writing` in the numbers file switches back to the old path."""

import yaml

from f1pipeline import writing_brief
from tests.fakes.ai_cli import AUDIENCE, CHAIR, COUNCIL, CRITIC, EDITOR, FIX, RESEARCH, WRITER, WRITER_LEAN
from tests.fakes.ai_cli import claude_result, fix, lean_written, research
from tests.test_calendar_api import REPO, env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_lean_scoring import asked, lean, settings  # noqa: F401 (lean is a fixture)
from tests.test_review_actions import act, rerun
from tests.test_runs_api import ok
from tests.test_staged_run import agent_input, ai, finish  # noqa: F401 (ai is a fixture)
from tests.test_writer import margin, writing

OLD = (EDITOR, AUDIENCE, CRITIC)


def old_calls(calls):
    return [c for c in calls if any(m in c["stdin"] for m in OLD)]


def test_one_writer_call_from_a_code_built_brief_tells_every_driver_once_and_code_assembles_the_documents(lean, ai):
    lean[0].voice_path.write_text("## Sample\n\nOWNER-VOICE-SAMPLE.", encoding="utf-8")
    incident = {"lap": 3, "drivers": ["leclerc", "sainz"], "what": "Sainz ran into Leclerc.",
                "fault": [{"driver": "sainz", "percent": 100}, {"driver": "leclerc", "percent": 0}], "source": None}
    ai.reply(RESEARCH, claude_result(research(incidents=[incident])))
    ai.reply(WRITER_LEAN, claude_result(lean_written(
        story="Verstappen won by 8 seconds. Perez never got close.",
        storylines=[("Red Bull alone", ["verstappen", "perez"], ["red_bull"]), ("Again", ["perez"], [])],
        others={"verstappen": "TOLD-ALREADY", "leclerc": "QUIET-LINE"})))
    ai.reply(FIX, claude_result(fix(("story", "Verstappen won by 5.5 seconds. Perez never got close."))))
    finish(ai)
    with ran(lean, margin(5.5)) as (c, _):
        run = ok(c.get("/runs/1"))
        w = writing(c)
        md = open(ok(c.post("/runs/1/script"))["path"], encoding="utf-8").read()
    assert not old_calls(ai.calls)
    [call] = asked(ai.calls, WRITER_LEAN)
    assert len(asked(ai.calls, WRITER)) == 1 and len(asked(ai.calls, FIX)) == 1  # the one pass, then the number check
    q = agent_input(call)
    assert "OWNER-VOICE-SAMPLE" in q["voice"]
    first = q["brief"]["candidates"][0]
    assert first["kind"] == "incident" and first["drivers"] == ["leclerc", "sainz"] and "I001" in first["ids"]
    assert first["verdicts"]["sainz"]["why"] == "Sainz did what the car allowed (D001)."
    assert [r["driver"] for r in q["brief"]["results"]] == q["order"] and q["brief"]["results"][0]["teammate"] == "perez"
    # every driver exactly once: a repeat is dropped, anyone left out gets a line from the Chair's reason
    assert "TOLD-ALREADY" not in md and "QUIET-LINE" in md and md.count("- **") == 4
    assert "### Red Bull alone" in md and "Verstappen Verstappen 8" in md
    assert w["story"] == "Verstappen won by 5.5 seconds. Perez never got close." and "won by 5.5 seconds" in md
    assert w["article"].startswith("## The race") and "## The scores" in w["article"] and "| Verstappen Verstappen | 8 |" in w["article"]
    assert w["script"] in md and run["roles"]["writer"]["lean_writing"] is True


def test_switching_the_setting_and_rerunning_the_writer_rewrites_only_the_writing_both_ways(env, ai, tmp_path):
    finish(ai)  # env: the old writing path

    def switch(on):
        numbers = yaml.safe_load(env[0].numbers_path.read_text(encoding="utf-8")) | {"lean_writing": on}
        env[0].numbers_path = tmp_path / f"lean-{on}.yaml"
        env[0].numbers_path.write_text(yaml.safe_dump(numbers), encoding="utf-8")

    with ran(env, Race()) as (c, _):
        assert old_calls(ai.calls) and not asked(ai.calls, WRITER_LEAN)
        old = writing(c)
        switch(True)
        first = len(ai.calls)
        new = rerun(c, step="writer")
        again = ai.calls[first:]
        assert len(again) == 1 and WRITER_LEAN in again[0]["stdin"]  # nothing researched or scored again
        assert "## The scores" in writing(c, new["id"])["article"] and writing(c)["article"] == old["article"]
        switch(False)
        first = len(ai.calls)
        back = rerun(c, new["id"], step="writer")
        again = ai.calls[first:]
        assert not [x for x in again if any(m in x["stdin"] for m in (RESEARCH, COUNCIL, CHAIR, WRITER_LEAN))]
        assert asked(again, EDITOR) and len(asked(again, WRITER)) == 3
        assert writing(c, back["id"])["article"] == old["article"]


def test_candidates_are_ranked_stakes_and_milestones_then_incidents_then_gaps_then_luck():
    drivers = {d: {"name": d.title(), "team": f"team_{d}"} for d in "abcdefgh"}
    fact = lambda i, kind, subject, value, session="race": {"id": i, "kind": kind, "subject": subject, "session": session, "value": value}
    facts = [fact(f"D{n:03d}", "classification", d, {"position": n, "status": "Finished"}) for n, d in enumerate("abcdefgh", 1)]
    facts += [fact("D101", "grid", "a", {"grid": 8}), fact("D102", "grid", "b", {"grid": 2}),
              fact("D200", "milestone", "c", {"statement": "C's first podium."}, None)]
    stakes = [fact("K001", "stakes", "b", {"position": 1, "statement": "B leads."}, None),
              fact("K002", "stakes", "h", {"position": 9, "statement": "H is ninth."}, None)]
    chair = {"scores": [{"kind": "driver", "subject": d, "session": "weekend", "status": "rated", "score": 6.0, "why": f"{d} why", "fact_ids": ["D001"]}
                        for d in drivers], "drivers": {}}
    ledgers = {"incidents": [{"id": "I001", "lap": 2, "drivers": ["d", "e"], "what": "Contact.", "fault": [{"driver": "d", "percent": 100}]},
                             {"id": "I002", "lap": 9, "drivers": ["f"], "what": "Engine.", "fault": []}],
               "luck": [{"id": "L001", "driver": "g", "positions": -4, "cause": "x", "lap": 1, "note": "Puncture."}]}
    got = writing_brief.build({"drivers": drivers, "facts": facts}, chair, ledgers, stakes, list(drivers))["candidates"]
    assert [(c["kind"], c["drivers"]) for c in got] == [("stakes", ["b"]), ("milestone", ["c"]), ("incident", ["d", "e"]), ("gap", ["a"]), ("luck", ["g"])]
    assert got[0]["ids"][0] == "K001" and got[3]["ids"][0] == "D101"


def test_the_articles_score_table_follows_overrides_the_eye_test_and_owner_edits(lean, ai):
    ai.reply(WRITER_LEAN, claude_result(lean_written(story="Verstappen won.")))
    finish(ai)
    who = {"kind": "driver", "subject": "verstappen", "session": "weekend"}
    with ran(lean, margin(5.5)) as (c, _):
        ok(act(c, **who, action="override", value=6, reason="lucky"))
        assert "| Verstappen Verstappen | 6 |" in writing(c)["article"]
        edited = "Mine.\n\n" + writing(c)["article"] + "\n\nAfter the table."
        ok(act(c, kind="race", subject="race", session="race", action="edit", field="article", value=edited))
        ok(act(c, **who, action="eye_test", value=1, reason="onboard"))
        ok(act(c, **who, action="override", value=9, reason="better"))
        article = writing(c)["article"]
        assert article == edited.replace("| Verstappen Verstappen | 6 |", "| Verstappen Verstappen | 9 |")
        new = rerun(c, step="writer")  # the carried edit isn't flagged for a table that only follows the scores
        assert writing(c, new["id"])["article"] == article
        assert not [a for a in ok(c.get(f"/runs/{new['id']}/actions"))["actions"] if a["field"] == "article" and a["check_note"]]
