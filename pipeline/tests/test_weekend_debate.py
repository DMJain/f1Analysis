"""The digest each judge reads, and the fact verifier's fixes to the ledgers."""

from f1pipeline import datasheet, digest, llm, weekend

SHEET = {"drivers": {"hamilton": {"name": "Lewis Hamilton", "team": "mercedes"}}, "facts": [
    {"id": "D001", "kind": "classification", "session": "race", "subject": "hamilton", "value": {"position": 1, "status": "Finished"}},
    {"id": "D002", "kind": "grid", "session": "race", "subject": "hamilton", "value": {"grid": 10}}]}


def test_the_digest_tells_the_weekend_with_each_drivers_own_share_of_fault():
    research = {"incidents": [{"id": "I001", "lap": None, "drivers": ["hamilton"], "what": "Rear wing failed the test", "fault": []}],
                "stories": [{"subject": "team:mercedes", "story": "Trailing in the title fight.", "urls": []}]}
    got = digest.driver(SHEET, research, "hamilton")
    assert "race: started P10, finished P1, +9 places [D001]" in got["weekend"]
    assert "incident, off the race laps: Rear wing failed the test (no driver at fault) [I001]" in got["weekend"]
    assert got["going_in"] == "Trailing in the title fight."


class Ctx:
    def __init__(self, answer):
        self.answer = answer

    def agent(self, agent, subject, question):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def test_the_verifiers_fixes_are_applied_and_logged_and_a_failed_verifier_keeps_the_ledgers():
    entry = {"lap": None, "drivers": ["hamilton"], "what": "wing", "fault": [{"driver": "hamilton", "percent": 100}], "source": None}
    out = {"incidents": [entry, {**entry, "what": "not real"}], "luck": []}
    fix = {"ledger": "incidents", "index": 0, "action": "fix", "what": None, "fault": [], "source": "https://fia.com/doc", "positions": None, "reason": "the team's wing"}
    drop = {**fix, "index": 1, "action": "drop"}
    agent = llm.Agent(name="x", prompt="", schema={})
    asked = {"season": 2021, "round": 19, "race": {}, "facts": []}
    log = []
    got = weekend.verified(Ctx({"fixes": [fix, drop]}), agent, asked, SHEET, out, log)
    assert got["incidents"] == [{**entry, "fault": [], "source": "https://fia.com/doc"}] and len(log) == 2
    log = []
    assert weekend.verified(Ctx(llm.CallFailed("boom")), agent, asked, SHEET, out, log) == out and "unverified" in log[0]["reason"]


def test_without_track_status_a_safety_car_lap_is_not_a_time_loss():
    def race(slow):  # lap 3 is slow for everyone when `slow`, and one driver is 12 s off the rest
        laps = {d: {n: {"pos": 1, "time": 90.0} for n in range(1, 7)} for d in "abc"}
        for d in "abc":
            laps[d][3] = {"pos": 1, "time": 130.0 if slow else 90.0}
        laps["a"][3] = {"pos": 1, "time": laps["a"][3]["time"] + 12}
        return {"laps": laps, "total": 6, "pit_laps": {"b": {5}}, "starts": set(), "status": None}
    assert datasheet.time_losses(race(slow=True), {}, {}) == []
    assert [x["driver"] for x in datasheet.time_losses(race(slow=False), {}, {})] == ["a"]


def test_race_control_names_every_car_in_an_event_or_incident_and_skips_flags():
    messages = [{"lap": 62, "category": "Other", "message": "TURN 6 INCIDENT INVOLVING CARS 8 (GRO) AND 20 (MAG) - NO INVESTIGATION NECESSARY"},
                {"lap": 53, "category": "CarEvent", "message": "CAR 44 (HAM) OFF TRACK AND CONTINUED AT TURN 1"},
                {"lap": 5, "category": "Flag", "message": "WAVED BLUE FLAG FOR CAR 44 (HAM)"}]
    got = datasheet.race_control_events(messages, {"8": "grosjean", "20": "magnussen", "44": "hamilton"})
    assert [(x["driver"], x["lap"]) for x in got] == [("grosjean", 62), ("magnussen", 62), ("hamilton", 53)]


def test_an_incident_two_batches_report_is_kept_once_and_two_in_one_answer_are_both_kept():
    incident = {"lap": 61, "drivers": ["gasly", "albon"], "what": "contact"}
    empty = {"luck": [], "calls": [], "stewarding": []}
    merged = weekend.merge_events([{**empty, "incidents": [incident, {**incident, "what": "second"}]},
                                   {**empty, "incidents": [{**incident, "lap": 62}]}])
    assert [i["what"] for i in merged["incidents"]] == ["contact", "second"]


def test_a_ruling_logged_laps_later_is_covered_by_the_earlier_incident_but_a_later_off_is_not():
    incidents = [{"lap": 3, "drivers": ["leclerc"]}]
    ruling = {"subject": "leclerc", "value": {"kind": "race_control", "lap": 13, "message": "TEAM FINE - PIT LANE INCIDENT INVOLVING CAR 16"}}
    off = {"subject": "leclerc", "value": {"kind": "race_control", "lap": 13, "message": "CAR 16 (LEC) OFF TRACK"}}
    assert weekend.unexplained([ruling, off], incidents) == [off]
