"""milestones.statements: the history gather() fetches, turned into statements (2010 Bahrain's real ones as the case)."""

from f1pipeline.milestones import ordinal, statements


def race(season, rnd, name, team="ferrari", team_name="Ferrari"):
    return {"season": season, "round": rnd, "race": name, "team": team, "team_name": team_name}


RESULTS = [{"driver_id": "alonso", "name": "Fernando Alonso", "constructor_id": "ferrari", "position": 1},
           {"driver_id": "massa", "name": "Felipe Massa", "constructor_id": "ferrari", "position": 2},
           {"driver_id": "michael_schumacher", "name": "Michael Schumacher", "constructor_id": "mercedes", "position": 6},
           {"driver_id": "hulkenberg", "name": "Nico Hülkenberg", "constructor_id": "williams", "position": 14},
           {"driver_id": "raikkonen", "name": "Kimi Räikkönen", "constructor_id": "ferrari", "position": 3}]


def history(**over):
    h = {"season": 2010, "round": 1, "previous": {"season": 2009, "round": 17, "teams": {"alonso": "renault", "massa": "ferrari", "raikkonen": "lotus_f1"}},
         "careers": {"michael_schumacher": race(2006, 18, "Brazilian Grand Prix"), "hulkenberg": None},
         "spells": {"alonso": None, "raikkonen": race(2009, 17, "Abu Dhabi Grand Prix")},
         "teams_back": {"mercedes": race(1955, 9, "Italian Grand Prix", "mercedes", "Mercedes")},
         "winner_spell": None, "driver_wins": [race(2008, 15, "Singapore Grand Prix", "renault", "Renault")] * 21 + [race(2011, 1, "Later Grand Prix")],
         "team_wins": [race(2008, 8, "French Grand Prix"), race(2009, 12, "Belgian Grand Prix")], "team_seconds": [race(2008, 8, "French Grand Prix")],
         "titles": []}
    return h | over


def said(h, subject):
    return [m["statement"] for m in statements(h, RESULTS) if m["subject"] == subject]


def test_debuts_returns_team_changes_and_returns_to_an_old_team():
    h = history()
    assert said(h, "hulkenberg") == ["Nico Hülkenberg made an F1 debut, for Williams."]
    assert said(h, "michael_schumacher") == ["Michael Schumacher's first race since the 2006 Brazilian Grand Prix, now for Mercedes."]
    assert said(h, "raikkonen") == ["Kimi Räikkönen was back at Ferrari, after Lotus F1: a first race for them since the 2009 Abu Dhabi Grand Prix."]
    assert said(h, "mercedes") == ["Mercedes' first F1 race since the 1955 Italian Grand Prix."]
    assert said(h, "massa") == []  # same team as the race before: nothing to say


def test_a_returning_champion_is_named_with_the_title_count():
    assert said(history(champions={"michael_schumacher": 7}), "michael_schumacher")[0].endswith("Michael Schumacher came back with 7 world titles.")


def test_a_winner_on_a_first_race_for_the_team_and_the_teams_first_one_two_since():
    h = history()
    assert said(h, "alonso") == ["Fernando Alonso's first race for Ferrari, after Renault.", "Fernando Alonso's 22nd F1 win, in a first race for Ferrari."]
    assert said(h, "ferrari") == ["Ferrari's first win since the 2009 Belgian Grand Prix.", "Ferrari's first one-two since the 2008 French Grand Prix."]


def test_back_to_back_wins_firsts_and_a_title():
    h = history(team_wins=[race(2009, 17, "Abu Dhabi Grand Prix")], team_seconds=[], driver_wins=[],
                titles=[{"kind": "driver", "id": "alonso", "count": 3}, {"kind": "constructor", "id": "ferrari", "count": None}])
    assert "Fernando Alonso's first F1 win, in a first race for Ferrari." in said(h, "alonso")
    assert said(h, "ferrari") == ["Ferrari won again, after winning the 2009 Abu Dhabi Grand Prix.", "Ferrari's first one-two."]
    assert said(h, "race") == ["Fernando Alonso won the 2010 drivers' title here, a 3rd title.", "Ferrari won the 2010 constructors' title here."]


def test_no_previous_race_known_says_nothing_and_ordinals():
    assert statements(history(previous={"season": None, "round": None, "teams": {}}), RESULTS) == []
    assert [ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 101, 111)] == ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "101st", "111th"]
