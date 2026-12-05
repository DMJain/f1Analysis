"""Pipeline API seam: the admin Calendar, fed by cached Jolpica data."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from f1pipeline import storage
from f1pipeline.app import Config, create_app
from f1pipeline.fetch import FetchClient
from tests.fakes import FakeAICli, FakeFastF1, FakeTransport
from tests.fakes.ai_cli import claude_result, default_agents

REPO = Path(__file__).resolve().parents[2]
BASE = "https://api.jolpi.ca/ergast/f1"
# the repo's voice.md with the sample slot emptied: tests run on the default story length unless they paste a sample
EMPTY_VOICE = (REPO / "voice.md").read_text(encoding="utf-8").split("## Sample", 1)[0] + "## Sample\n\n<!-- The owner's sample goes here. -->\n"


def season_url(season):
    return f"{BASE}/{season}.json?limit=100"


def race(season, rnd, name, date, circuit="albert_park", time="13:00:00Z", **sessions):
    return {
        "season": str(season), "round": str(rnd), "raceName": name, "date": date, "time": time,
        "Circuit": {"circuitId": circuit, "circuitName": f"{circuit} circuit",
                    "Location": {"locality": "Town", "country": "Country"}},
        **sessions,
    }


def calendar(season, *races):
    return {"MRData": {"total": str(len(races)), "RaceTable": {"season": str(season), "Races": list(races)}}}


class Clock:
    """Fake wall clock; sleeping advances it instead of waiting."""

    def __init__(self, when: datetime):
        self.t = when.timestamp()
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.t += seconds


def research_cli(tmp_path):
    """Default fake AI CLI: plain driver judgments and reasons; initial research finds nothing.
    Tests re-create FakeAICli(tmp_path / "ai") to record others (then call default_agents for the rest)."""
    ai = FakeAICli(tmp_path / "ai")
    default_agents(ai)
    ai.reply("", claude_result({"findings": []}))
    return ai.command


@pytest.fixture
def env(tmp_path):
    transport = FakeTransport()
    clock = Clock(datetime(2026, 11, 29, 12, tzinfo=UTC))
    voice = tmp_path / "voice.md"
    voice.write_text(EMPTY_VOICE, encoding="utf-8")
    # the older design (five members, debate, Judge), still a setting, so those paths stay tested; test_lean_scoring runs the shipped one
    numbers = yaml.safe_load((REPO / "framework.yaml").read_text(encoding="utf-8"))
    numbers["council"].update(members=["analyst", "racer", "engineer", "fan", "bias_auditor"], group_max=8, sprint_group_max=3, min_members=3,
                              debate=True, judge=True)
    numbers["lean_writing"] = False  # the old writing path, likewise; test_lean_writing runs the shipped one
    (tmp_path / "numbers.yaml").write_text(yaml.safe_dump(numbers, sort_keys=False, allow_unicode=True), encoding="utf-8")
    config = Config(
        doc_path=REPO / "F1 Retrospective Rating Framework (2010–).md",
        voice_path=voice,
        numbers_path=tmp_path / "numbers.yaml",
        data_dir=tmp_path / "data",
        export_dir=tmp_path / "export",
        scripts_dir=tmp_path / "scripts",
        transport=transport,
        clock=clock,
        sleep=clock.sleep,
        fastf1=FakeFastF1(),
        commands={"uv": ["uv"], "claude": research_cli(tmp_path), "opencode": ["opencode"]},
        milestones=False,  # no recorded Jolpica history; milestones.py has its own tests
        retriever="ai",  # the recorded Retriever calls; the code retriever has its own tests (test_evidence)
    )
    return config, transport, clock


def get(config, path):
    res = TestClient(create_app(config)).get(path)
    assert res.status_code == 200, res.text
    return res.json()


def test_season_shows_rounds_with_name_date_circuit_and_sprint_flag(env):
    config, transport, _ = env
    transport.add(season_url(2011), calendar(2011,
        race(2011, 1, "Australian Grand Prix", "2011-03-27", "albert_park"),
        race(2011, 2, "Malaysian Grand Prix", "2011-04-10", "sepang"),
    ))
    rounds = get(config, "/calendar/2011")["rounds"]
    assert [(r["round"], r["name"], r["date"], r["circuit_id"], r["sprint"]) for r in rounds] == [
        (1, "Australian Grand Prix", "2011-03-27", "albert_park", None),
        (2, "Malaysian Grand Prix", "2011-04-10", "sepang", None),
    ]
    assert all(r["selectable"] for r in rounds)


def test_requests_send_a_generic_user_agent(env):
    config, transport, _ = env
    seen = []
    handle = transport._handle
    transport.handler = lambda request: (seen.append(request.headers["user-agent"]), handle(request))[1]
    transport.add(season_url(2011), calendar(2011, race(2011, 1, "Australian Grand Prix", "2011-03-27")))
    get(config, "/calendar/2011")
    assert seen == ["f1-analysis/0.1"]


def test_loading_a_season_again_makes_zero_transport_calls(env):
    config, transport, _ = env
    transport.add(season_url(2011), calendar(2011, race(2011, 1, "Australian Grand Prix", "2011-03-27")))
    first = get(config, "/calendar/2011")
    transport.requests.clear()
    assert get(config, "/calendar/2011") == first  # also a fresh app: the cache is on disk
    assert transport.requests == []


def test_response_is_written_to_disk_before_use(env):
    config, transport, _ = env
    transport.add(season_url(2011), "not json")
    with pytest.raises(Exception):
        get(config, "/calendar/2011")
    assert any((config.data_dir / "cache").rglob("*.json"))


def test_past_seasons_are_cached_forever(env):
    config, transport, clock = env
    transport.add(season_url(2011), calendar(2011, race(2011, 1, "Australian Grand Prix", "2011-03-27")))
    get(config, "/calendar/2011")
    transport.requests.clear()
    clock.t += 400 * 86400
    get(config, "/calendar/2011")
    assert transport.requests == []


def test_current_season_completed_rounds_selectable_future_disabled_rechecked_daily(env):
    config, transport, clock = env  # now: 2026-11-29 12:00 UTC
    transport.add(season_url(2026), calendar(2026,
        race(2026, 22, "Qatar Grand Prix", "2026-11-22", time="16:00:00Z"),
        race(2026, 23, "Abu Dhabi Grand Prix", "2026-12-06", time="13:00:00Z"),
    ))
    rounds = get(config, "/calendar/2026")["rounds"]
    assert [r["selectable"] for r in rounds] == [True, False]

    clock.t += 3600  # same day: no re-check
    get(config, "/calendar/2026")
    assert len(transport.requests) == 1

    clock.t += 8 * 86400  # after Abu Dhabi has finished
    rounds = get(config, "/calendar/2026")["rounds"]
    assert len(transport.requests) == 2
    assert [r["selectable"] for r in rounds] == [True, True]


def test_todays_round_is_disabled_until_the_race_has_finished(env):
    config, transport, clock = env  # now: 2026-11-29 12:00 UTC
    transport.add(season_url(2026), calendar(2026, race(2026, 23, "Abu Dhabi Grand Prix", "2026-11-29", time="13:00:00Z")))
    assert get(config, "/calendar/2026")["rounds"][0]["selectable"] is False
    clock.t += 6 * 3600
    assert get(config, "/calendar/2026")["rounds"][0]["selectable"] is True


def test_2020_rebuilt_calendar_shows_as_reported_with_two_races_at_one_circuit(env):
    config, transport, _ = env
    transport.add(season_url(2020), calendar(2020,
        race(2020, 1, "Austrian Grand Prix", "2020-07-05", "red_bull_ring"),
        race(2020, 2, "Styrian Grand Prix", "2020-07-12", "red_bull_ring"),
        race(2020, 15, "Bahrain Grand Prix", "2020-11-29", "bahrain"),
        race(2020, 16, "Sakhir Grand Prix", "2020-12-06", "bahrain"),
    ))
    rounds = get(config, "/calendar/2020")["rounds"]
    assert [(r["season"], r["round"], r["name"]) for r in rounds] == [
        (2020, 1, "Austrian Grand Prix"), (2020, 2, "Styrian Grand Prix"),
        (2020, 15, "Bahrain Grand Prix"), (2020, 16, "Sakhir Grand Prix"),
    ]


def test_sprint_format_type_is_recorded(env):
    config, transport, _ = env
    sprint = {"Sprint": {"date": "2021-07-17"}}
    transport.add(season_url(2021), calendar(2021,
        race(2021, 10, "British Grand Prix", "2021-07-18", **sprint),
        race(2021, 11, "Hungarian Grand Prix", "2021-08-01"),
    ))
    transport.add(season_url(2023), calendar(2023,
        race(2023, 4, "Azerbaijan Grand Prix", "2023-04-30", **sprint, SprintShootout={"date": "2023-04-29"}),
    ))
    assert [r["sprint"] for r in get(config, "/calendar/2021")["rounds"]] == ["sprint_qualifying", None]
    assert [r["sprint"] for r in get(config, "/calendar/2023")["rounds"]] == ["sprint_shootout"]


def test_rounds_are_stored_in_the_database(env):
    config, transport, _ = env
    transport.add(season_url(2011), calendar(2011, race(2011, 1, "Australian Grand Prix", "2011-03-27")))
    get(config, "/calendar/2011")
    with storage.connect(config.db_path) as conn:
        rows = [tuple(r) for r in conn.execute("SELECT season, round, name FROM rounds")]
    assert rows == [(2011, 1, "Australian Grand Prix")]


def test_season_outside_2010_to_now_is_rejected(env):
    config, _, _ = env
    client = TestClient(create_app(config))
    assert client.get("/calendar/2009").status_code == 404
    assert client.get("/calendar/2027").status_code == 404


def test_jolpica_is_limited_to_2_requests_per_second(env):
    config, transport, clock = env
    client = TestClient(create_app(config))
    for season in (2011, 2012, 2013):
        transport.add(season_url(season), calendar(season, race(season, 1, "Australian Grand Prix", f"{season}-03-27")))
        assert client.get(f"/calendar/{season}").status_code == 200
    assert sum(clock.slept) >= 1.0  # third request waits for the 1 s window


def test_jolpica_is_limited_to_400_requests_per_hour(tmp_path):
    clock = Clock(datetime(2026, 11, 29, 12, tzinfo=UTC))
    urls = [f"{BASE}/2011/{n}/results.json" for n in range(401)]
    fetch = FetchClient(tmp_path, FakeTransport({u: {} for u in urls}), clock, clock.sleep)
    start = clock.t
    for u in urls[:400]:
        fetch.get_json(u)
    assert clock.t - start < 3600
    fetch.get_json(urls[400])
    assert clock.t - start >= 3600


def test_the_hourly_jolpica_count_survives_an_app_restart(tmp_path):
    clock = Clock(datetime(2026, 11, 29, 12, tzinfo=UTC))
    urls = [f"{BASE}/2011/{n}/results.json" for n in range(401)]
    transport = FakeTransport({u: {} for u in urls})
    start = clock.t
    first = FetchClient(tmp_path, transport, clock, clock.sleep)
    for u in urls[:400]:
        first.get_json(u)
    assert clock.t - start < 3600
    FetchClient(tmp_path, transport, clock, clock.sleep).get_json(urls[400])  # a new process: same cache dir
    assert clock.t - start >= 3600
