"""The tool `get_race_day` (spec 10.6 and 15; step B2 of stage 5). Every event and number
here is made up."""

import json
import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.race_day import BASIS, NO_EVENT, NO_RACE_DAY
from app.chat.numbers import Support, unsupported
from app.chat.tools.race_day import GET_RACE_DAY, NO_EVENT_THAT_DAY
from app.methodology.loader import Installed
from app.planner import race
from tests.api.test_plan import a_threshold, an_athlete
from tests.api.test_race_day import add_event, add_marker
from tests.chat.tools.world import athlete_of, call, read, refusal

pytestmark = pytest.mark.db

# Today is Wednesday 13 January 2027 (`world.NOW`).
SOONER = date(2027, 2, 7)
LATER = date(2027, 6, 13)
THRESHOLDS_FROM = date(2026, 12, 1)


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    """An athlete with a threshold pace of 280 s/km and a CSS of 110 s/100 m, no FTP or
    LTHR, a 10 km run on 7 February and a half triathlon on 13 June."""
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        a_threshold(session, athlete.id, "threshold_pace", 280, THRESHOLDS_FROM, sport="run")
        a_threshold(session, athlete.id, "css", 110, THRESHOLDS_FROM, sport="swim")
        athlete_id = athlete.id
    athlete = athlete_of(engine, athlete_id)
    add_event(engine, athlete, distance_m=10_000, day=SOONER, name="Made-up Riverside 10K")
    add_event(
        engine,
        athlete,
        discipline="triathlon",
        format="half",
        legs=(1_900, 90_000, 21_100),
        day=LATER,
        name="Made-up Bay Half",
    )
    return athlete_id


def test_with_no_day_the_next_event_is_read_worked_out_by_hand(
    engine: Engine, installed: Installed, athlete_id: uuid.UUID
) -> None:
    result = call(engine, installed, athlete_id, GET_RACE_DAY, {"day": None})

    assert {key: result[key] for key in ("name", "day", "priority", "discipline", "format")} == {
        "name": "Made-up Riverside 10K",
        "day": "2027-02-07",
        "priority": "A",
        "discipline": "running",
        "format": None,
    }
    assert result["basis"] == BASIS
    # 0.97 to 1.02 of the threshold speed: 280 / 1.02 = 274.5, up to 275; 280 / 0.97 =
    # 288.66, to 289 seconds a kilometre; 10 km at each.
    assert result["legs"] == [
        {
            "sport": "run",
            "row": "ten_k",
            "distance_m": 10_000,
            "duration_seconds": None,
            "target": {
                "anchor": "threshold_pace",
                "range_ratio": [0.97, 1.02],
                "css_offset_s_per_100m": None,
                "target_bpm": None,
                "target_s_per_km": [275, 289],
                "target_s_per_100m": None,
                "power_ftp_ratio": None,
                "power_watts": None,
            },
            "hr_ceiling_bpm": None,
            "hr_ceiling_run_lthr_ratio": None,
            "time_seconds": [2750, 2890],
            "missing": [],
            "sentences": [],
        }
    ]
    (warmup,) = result["warmups"]
    assert warmup["sport"] == "run"
    assert [set(one) for one in warmup["steps"]] == [
        {"kind", "seconds", "target"},
        {"times", "steps"},
    ]


def test_an_event_is_named_by_its_day_and_says_what_is_missing(
    engine: Engine, installed: Installed, athlete_id: uuid.UUID
) -> None:
    result = call(engine, installed, athlete_id, GET_RACE_DAY, {"day": LATER.isoformat()})

    assert result["name"] == "Made-up Bay Half"
    swim, bike, run = result["legs"]
    assert swim["missing"] == []
    assert swim["target"]["target_s_per_100m"] is not None
    # No FTP and no bike LTHR: the ride keeps its shares and says so.
    assert bike["missing"] == ["lthr", "ftp"]
    assert bike["sentences"] == [race.MISSING["lthr"], race.MISSING["ftp"]]
    assert bike["target"]["range_ratio"] is not None
    assert (bike["target"]["target_bpm"], bike["target"]["power_watts"]) == (None, None)
    # The run has a ceiling, whose beats need the run's LTHR.
    assert run["missing"] == ["run_lthr"]
    assert run["hr_ceiling_bpm"] is None
    assert run["hr_ceiling_run_lthr_ratio"] is not None


def test_the_tool_says_what_the_page_says(
    engine: Engine, installed: Installed, athlete_id: uuid.UUID, api: TestClient
) -> None:
    """The same numbers and sentences as `GET /goals/{id}/race-day`, renamed."""
    result = call(engine, installed, athlete_id, GET_RACE_DAY, {"day": LATER.isoformat()})
    goals = read(api, "/api/v1/goals")
    (goal_id,) = [one["id"] for one in goals["in_force"] if one["date"] == LATER.isoformat()]
    page = read(api, f"/api/v1/goals/{goal_id}/race-day")

    for leg, shown in zip(result["legs"], page["legs"], strict=True):
        assert leg["target"]["range_ratio"] == shown["target"]["share_of_anchor"]
        assert leg["target"]["target_s_per_100m"] == shown["target"]["target_s_per_100m"]
        assert leg["target"]["target_s_per_km"] == shown["target"]["target_s_per_km"]
        assert leg["time_seconds"] == shown["time_seconds"]
        assert (leg["missing"], leg["sentences"]) == (shown["missing"], shown["sentences"])
    assert [one["seconds"] for one in result["warmups"]] == [
        one["seconds"] for one in page["warmups"]
    ]


def test_its_numbers_support_a_reply_in_their_units(
    engine: Engine, installed: Installed, athlete_id: uuid.UUID
) -> None:
    """A pace as m:ss, a time as h:mm:ss or minutes, a share above one as a percent."""
    support = Support()
    support.add_result(json.dumps(call(engine, installed, athlete_id, GET_RACE_DAY, {"day": None})))
    reply = (
        "Hold 4:35 to 4:49 per km, 97 to 102% of threshold speed, which takes 45:50 to"
        " 48:10 for the 10 km."
    )

    assert unsupported(reply, support) == ()
    assert unsupported("Run it in 44:00.", support) == ("44:00",)


def test_a_day_with_no_event_in_force_is_refused(
    engine: Engine, installed: Installed, athlete_id: uuid.UUID
) -> None:
    athlete = athlete_of(engine, athlete_id)
    add_event(engine, athlete, distance_m=5_000, day=date(2027, 3, 7), status="set_aside")
    add_marker(engine, athlete, date(2027, 3, 14))

    for day in ("2027-02-08", "2027-03-07", "2027-03-14", "2027-01-01"):
        assert (
            refusal(engine, installed, athlete_id, GET_RACE_DAY, {"day": day}) == NO_EVENT_THAT_DAY
        )


def test_with_no_event_in_force_there_is_none(engine: Engine, installed: Installed) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id

    assert refusal(engine, installed, athlete_id, GET_RACE_DAY, {"day": None}) == NO_EVENT
    assert NO_EVENT != NO_RACE_DAY


def test_without_an_athlete_it_refuses(engine: Engine, installed: Installed) -> None:
    assert refusal(engine, installed, uuid.uuid4(), GET_RACE_DAY, {"day": None}) == NO_ATHLETE
