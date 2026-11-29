"""Pipeline API seam: the Race judge, the race score by code, the full writing (Writer) and the Race tab.

Each test records a race (test_compute.Race), records agent replies on the fake AI CLI, runs the round and reads
GET /runs/{id}/race.
"""

import json

from f1pipeline.app import REPO_ROOT

from tests.fakes.ai_cli import RACE_JUDGE, RACE_WRITER, TEAM_WRITER, WRITER, claude_result, race_judgment, race_writing, sentence
from tests.test_calendar_api import BASE, env  # noqa: F401 (env is a fixture)
from tests.test_compute import Race, ran
from tests.test_driver_ratings import agent_input, ai, finish  # noqa: F401 (ai is a fixture)
from tests.test_events import FIA, researched
from tests.test_runs_api import ok, page
from tests.test_stewarding import PENALTY, collision, decision, precedent, stewards_reply


VOICE = REPO_ROOT / "voice.md"


def calls(ai, prefix):
    return [c for c in ai.calls if c["stdin"].startswith(prefix)]


def test_the_race_judge_scores_the_six_categories_and_code_takes_the_mean_rounded_to_half_points(env, ai):
    ai.reply(RACE_JUDGE, claude_result(race_judgment(fight_for_win=8, battles=6, unpredictability=5, strategic_intrigue=7, stakes=6, significance=4)))
    ai.reply(RACE_WRITER, claude_result(race_writing(story=[sentence("Max led it home from pole.", "podium")] * 12)))
    finish(ai)
    with ran(env, Race()) as (c, _):
        race = ok(c.get("/runs/1/race"))
        run = ok(c.get("/runs/1"))
    assert {k: v["score"] for k, v in race["categories"].items()} == {
        "fight_for_win": 8, "battles": 6, "unpredictability": 5, "strategic_intrigue": 7, "stakes": 6, "significance": 4}
    assert (race["status"], race["score"]) == ("rated", 6.0)  # 36 / 6 = 6.0
    assert race["breakdown"]["mean"] == 6.0 and race["confidence"] == run["data_confidence"]
    assert race["categories"]["battles"]["note"] and race["categories"]["battles"]["cites"]
    assert race["story"].startswith("Max led it home from pole. Max led it home")
    assert race["one_liner"] and race["categories"]["battles"]["one_liner"]
    assert "10–20 sentences (no sample in the voice reference yet: work from the voice rules alone)" in calls(ai, RACE_WRITER)[0]["stdin"]
    [judge] = calls(ai, RACE_JUDGE)
    assert "## 7. Race categories" in judge["stdin"] and "Chaos counts only when it produced genuine racing" in judge["stdin"]
    inp = agent_input(judge)
    assert inp["rated"] == "race" and inp["pre_race_expectation"]["top3"] == ["verstappen", "perez", "leclerc"]
    assert '"score"' not in json.dumps(inp)


def resolves(inputs, cite):
    """A cite resolves when it is a dotted path into the writer's input, or an id the input carries."""
    x = inputs
    for part in cite.split("."):
        if isinstance(x, dict) and part in x:
            x = x[part]
        elif isinstance(x, list) and part.isdigit() and int(part) < len(x):
            x = x[int(part)]
        else:
            return f'"id": "{cite}"' in json.dumps(inputs)
    return True


def sentences(written):
    """Every {text, cites} sentence in a stored piece of writing."""
    if isinstance(written, list):
        return [s for x in written for s in sentences(x)]
    return [written] if "text" in written else [s for x in written.values() for s in sentences(x)]


WRITERS = (WRITER, TEAM_WRITER, RACE_WRITER)


def test_every_sentence_of_the_writing_cites_something_that_resolves_and_an_unresolved_cite_is_sent_back(env, ai):
    ai.reply(RACE_WRITER, claude_result(race_writing(story=[sentence("Max won from nowhere.", "podium.0", "made.up.path")] * 12)), once=True)
    finish(ai)
    with ran(env, Race()) as (c, _):
        race = ok(c.get("/runs/1/race"))
        drivers = {d["driver"]: d for d in ok(c.get("/runs/1/drivers"))["drivers"]}
        teams = {t["team"]: t for t in ok(c.get("/runs/1/teams"))["teams"]}
    [first, retry] = calls(ai, RACE_WRITER)
    assert "made.up.path" in retry["stdin"].split("previous reply was rejected", 1)[1]
    assert race["story"].startswith("It went the way the numbers say.")  # the retried reply
    inputs = {agent_input(x)["rated"]: agent_input(x) for x in ai.calls if x["stdin"].startswith(WRITERS)}
    written = [("writer:race", race["notes"]["writing"])] + [(d, s["notes"]["writing"]) for d, r in drivers.items() for s in r["sessions"].values()] \
        + [(f"writer:team:{t}", r["notes"]["writing"]) for t, r in teams.items()]
    checked = 0
    for rated, w in written:
        for s in sentences(w):
            assert s["cites"] and all(resolves(inputs[rated], c) for c in s["cites"]), (rated, s)
            checked += 1
    # race: 7 one-liners + 12 story; 6 drivers: qualifying, race, weekend lines + paragraph; 3 teams: line + paragraph
    assert checked == 7 + 12 + 6 * (3 + 3) + 3 * (1 + 3)
    assert drivers["verstappen"]["paragraph"] == " ".join(["It went the way the numbers say."] * 3)
    assert "made.up.path" not in json.dumps(race["notes"]["writing"])


def test_the_stewarding_review_is_shown_beside_the_race_score_and_never_changes_it(env, ai):
    researched(ai, ("hamilton", "Hamilton got 5 seconds for a similar collision in Bahrain 2018."),
               ("vettel", "Vettel got 5 seconds for a similar collision in China 2018."))
    collision(ai)
    stewards_reply(ai, decision("too_harsh", ["leclerc"], effects=[("leclerc", -1), ("sainz", 1)], precedents=[precedent("F1"), precedent("F2")]))
    ai.reply(RACE_JUDGE, claude_result(race_judgment(fight_for_win=7, battles=7, unpredictability=7, strategic_intrigue=7, stakes=7, significance=8)))
    finish(ai)
    r = Race()
    r.race_control = [PENALTY]
    with ran(env, r, pages=[FIA]) as (c, _):
        race = ok(c.get("/runs/1/race"))
    assert [s["verdict"] for s in race["stewarding"]] == ["too_harsh"]
    assert race["score"] == 7.0  # 43 / 6 = 7.17 -> 7.0, the verdict changes nothing
    inp = json.dumps(agent_input(calls(ai, RACE_JUDGE)[0]))
    assert "too_harsh" not in inp and "STEWARDS" not in inp


def test_a_shortened_red_flagged_race_is_rated_on_what_was_run_and_notes_the_reduced_points(env, ai):
    finish(ai)
    race = Race(laps=4)
    race.status = {3: "5", 4: "5"}

    def half_points(transport, _):  # Spa 2021: half points for a race that barely ran
        url = f"{BASE}/2018/2/results.json?limit=100&offset=0"
        transport.add(url, json.loads(json.dumps(transport.routes[url]).replace('"points": "0"', '"points": "12.5"', 1)))

    with ran(env, race, half_points) as (c, _):
        rated = ok(c.get("/runs/1/race"))
    inp = agent_input(calls(ai, RACE_JUDGE)[0])
    assert inp["reduced_points"] == {"winner_points": 12.5, "full_points": 25, "laps_run": 4}
    assert inp["neutralised"]["by_kind"]["red_flag"] == [3, 4]
    assert rated["status"] == "rated" and rated["notes"]["reduced_points"]["winner_points"] == 12.5
    assert agent_input(calls(ai, RACE_WRITER)[0])["reduced_points"]["full_points"] == 25
    assert "shortened" in calls(ai, RACE_WRITER)[0]["stdin"] and "## 11. Edge cases" in calls(ai, RACE_JUDGE)[0]["stdin"]


def test_a_race_run_almost_entirely_behind_the_safety_car_scores_low_on_battles_and_the_story_says_why(env, ai):
    ai.reply(RACE_JUDGE, claude_result({**race_judgment(battles=1), "categories": {**race_judgment()["categories"], "battles": {
        "score": 1, "note": "ten of twelve laps behind the safety car: no racing", "cites": ["neutralised.share"]}}}))
    ai.reply(RACE_WRITER, claude_result(race_writing(battles="Ten laps behind the safety car, so nobody raced.", story=[
        sentence("The safety car led for ten laps.", "neutralised.share"), *[sentence("Nobody could pass.", "categories.battles.note")] * 11])))
    finish(ai)
    race = Race()
    race.status = {lap: "4" for lap in range(2, 12)}
    with ran(env, race) as (c, _):
        rated = ok(c.get("/runs/1/race"))
    assert agent_input(calls(ai, RACE_JUDGE)[0])["neutralised"]["share"] == 0.83  # 10 / 12 laps
    w = agent_input(calls(ai, RACE_WRITER)[0])
    assert w["neutralised"]["share"] == 0.83 and w["categories"]["battles"] == {"score": 1, "note": "ten of twelve laps behind the safety car: no racing"}
    assert rated["categories"]["battles"]["score"] == 1 and rated["categories"]["battles"]["one_liner"].startswith("Ten laps behind")
    assert rated["story"].startswith("The safety car led for ten laps.")
    assert "safety car, say that is why the battles score is low" in calls(ai, RACE_WRITER)[0]["stdin"]


def test_with_the_owners_sample_pasted_the_writer_reads_it_and_the_story_is_about_its_length(env, ai, tmp_path):
    config, _, _ = env
    spoken = "So, Vegas. Max took pole. Then he binned it at turn one. Lando picked it up. Kudos to him. Shame on the strategy wall. Wild night. That's Vegas."
    config.voice_path = tmp_path / "voice.md"
    config.voice_path.write_text(VOICE.read_text(encoding="utf-8").replace("<!-- The owner's", f"{spoken}\n<!-- The owner's"), encoding="utf-8")
    ai.reply(RACE_WRITER, claude_result(race_writing(story=[sentence("Twelve is too long for this sample.", "score")] * 12)), once=True)
    ai.reply(RACE_WRITER, claude_result(race_writing(story=[sentence("Eight fits.", "score")] * 8)))
    finish(ai)
    with ran(env, Race()) as (c, _):
        race = ok(c.get("/runs/1/race"))
    first, retry = calls(ai, RACE_WRITER)
    assert spoken in first["stdin"] and "about as long as the owner's sample (6–10 sentences)" in first["stdin"]  # 8 sentences ±25%
    assert "previous reply was rejected" in retry["stdin"]
    assert race["story"] == " ".join(["Eight fits."] * 8)


def test_a_season_decider_gets_stakes_and_significance_from_the_computed_standings(env, ai):
    finish(ai)
    race = Race(rnd=3)  # the season's last round

    def decider(transport, _):  # Abu Dhabi 2021: level on points before the last race, the winner takes the title
        prev = f"{BASE}/2018/2"
        ds = [{"position": str(i + 1), "points": p, "wins": "9", "Driver": {"driverId": d}} for i, (d, p) in enumerate([("verstappen", "369.5"), ("leclerc", "369.5"), ("perez", "190")])]
        cs = [{"position": "1", "points": "600", "wins": "9", "Constructor": {"constructorId": "red_bull"}}, {"position": "2", "points": "580", "wins": "9", "Constructor": {"constructorId": "ferrari"}}]
        transport.add(f"{prev}/driverstandings.json?limit=100&offset=0", page({"StandingsTable": {"StandingsLists": [{"DriverStandings": ds}]}}, len(ds)))
        transport.add(f"{prev}/constructorstandings.json?limit=100&offset=0", page({"StandingsTable": {"StandingsLists": [{"ConstructorStandings": cs}]}}, len(cs)))
        url = f"{BASE}/2018/3/results.json?limit=100&offset=0"
        text = json.dumps(transport.routes[url])
        for pts in ("25", "18", "15"):
            text = text.replace('"points": "0"', f'"points": "{pts}"', 1)
        transport.add(url, json.loads(text))

    with ran(env, race, decider) as (c, _):
        rated = ok(c.get("/runs/1/race"))
    stakes = agent_input(calls(ai, RACE_JUDGE)[0])["stakes"]
    assert (stakes["rounds_remaining"], stakes["final_round"]) == (0, True)
    title = stakes["drivers"]
    assert title["contenders_before"] == ["leclerc", "verstappen"] and title["contenders_after"] == ["verstappen"]
    assert (title["decided_here"], title["champion"]) == (True, "verstappen")
    assert title["after"][:2] == [["verstappen", 394.5], ["leclerc", 384.5]]  # 369.5 + 25 (P1), 369.5 + 15 (P3)
    assert stakes["constructors"]["contenders_before"] == ["ferrari", "red_bull"]
    assert rated["notes"]["stakes"]["drivers"]["champion"] == "verstappen"
