"""The athlete's preferences for planning (spec 3 and 16). Every day here is made up."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.db.base import Base
from app.db.models import Athlete, PlanningSetting
from app.main import create_app
from app.methodology.loader import load_installed
from tests.conftest import TEST_PASSWORD, make_settings
from tests.methodology.documents import document, write
from tests.methodology.test_double_days import with_double_days

pytestmark = pytest.mark.db

PREFERENCES = "/api/v1/preferences"
AVAILABILITY = "/api/v1/availability"

SATURDAY_LONG: dict[str, Any] = {
    "long_ride_day": "sat",
    "rest_day": "mon",
    "easy_rides": "outdoor",
    "long_run_day": "wed",
    "bricks": {},
    "doubles": [],
}
DEFAULTS: dict[str, Any] = {
    "long_ride_day": None,
    "rest_day": None,
    "easy_rides": "trainer",
    "long_run_day": None,
    "bricks": {},
    "doubles": [],
}
# What an answer says of the split for an athlete of the bike alone, the profile's
# default, with none stored: the rule's 5 and 10, and the bike's 100 to start from.
SPLIT_RULES: dict[str, Any] = {"step": 5, "least": 10}
NO_SPLIT: dict[str, Any] = {
    "split": None,
    "split_read": False,
    "split_rules": SPLIT_RULES,
    "split_start": [{"sport": "bike", "percent": 100}],
}
# With no methodology chosen, none plans double threshold days.
NOT_OFFERED: dict[str, Any] = {"doubles_offered": False}


@pytest.fixture
def anonymous(migrated_database: str) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    return anonymous


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete", intervals_athlete_id="i0001")
        session.add(athlete)
    return athlete


def put(api: TestClient, sent: dict[str, Any]) -> dict[str, Any]:
    response = api.put(PREFERENCES, json=sent)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def limits(max_sessions_per_day: int, weekly_hours_max: float | None) -> dict[str, Any]:
    return {
        "week": [
            {"day": day, "windows": []} for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
        ],
        "max_sessions_per_day": max_sessions_per_day,
        "weekly_hours_max": weekly_hours_max,
    }


def rows(engine: Engine) -> list[tuple[Any, ...]]:
    with Session(engine) as session:
        return [tuple(row) for row in session.execute(select(PlanningSetting.__table__))]


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


def test_every_route_needs_a_login(anonymous: TestClient, athlete: Athlete, engine: Engine) -> None:
    assert anonymous.get(PREFERENCES).status_code == 401
    assert anonymous.put(PREFERENCES, json=SATURDAY_LONG).status_code == 401
    assert rows(engine) == []


def test_every_answer_is_not_to_be_stored(api: TestClient, athlete: Athlete) -> None:
    for response in (
        api.get(PREFERENCES),
        api.put(PREFERENCES, json=SATURDAY_LONG),
        api.put(PREFERENCES, json=SATURDAY_LONG | {"rest_day": "sat"}),
    ):
        assert response.headers["cache-control"] == "no-store"


def test_before_there_is_an_athlete_the_defaults_say_so(api: TestClient) -> None:
    response = api.get(PREFERENCES)

    assert response.status_code == 200
    assert response.json() == {
        "athlete": False,
        **DEFAULTS,
        **NO_SPLIT,
        **NOT_OFFERED,
        # Before the first sync there are no sports to start from.
        "split_start": [],
    }


def test_before_anything_is_saved_the_defaults_hold(api: TestClient, athlete: Athlete) -> None:
    assert api.get(PREFERENCES).json() == {"athlete": True, **DEFAULTS, **NO_SPLIT, **NOT_OFFERED}


def test_preferences_go_round(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    after = put(api, SATURDAY_LONG)

    assert after == {"athlete": True, **SATURDAY_LONG, **NO_SPLIT, **NOT_OFFERED}
    assert api.get(PREFERENCES).json() == after
    with Session(engine) as session:
        row = session.scalars(select(PlanningSetting)).one()
        assert (
            row.athlete_id,
            row.long_ride_day,
            row.rest_day,
            row.easy_rides,
            row.long_run_day,
        ) == (athlete.id, "sat", "mon", "outdoor", "wed")
        # The limits made with the row are their defaults.
        assert (row.max_sessions_per_day, row.weekly_minutes_max) == (2, None)


def test_a_preference_can_be_taken_away(api: TestClient, athlete: Athlete) -> None:
    put(api, SATURDAY_LONG)

    after = put(
        api,
        {"long_ride_day": None, "rest_day": "mon", "easy_rides": "trainer", "long_run_day": None},
    )

    assert after == {
        "athlete": True,
        "long_ride_day": None,
        "rest_day": "mon",
        "easy_rides": "trainer",
        "long_run_day": None,
        "bricks": {},
        "doubles": [],
        **NO_SPLIT,
        **NOT_OFFERED,
    }


def test_a_body_without_the_long_run_day_says_none(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # Absent is null: a body of the three preferences of stage 2 still works, and
    # takes a long-run day stored before away.
    put(api, SATURDAY_LONG)
    without = {key: value for key, value in SATURDAY_LONG.items() if key != "long_run_day"}

    assert put(api, without) == {
        "athlete": True,
        **without,
        "long_run_day": None,
        **NO_SPLIT,
        **NOT_OFFERED,
    }
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().long_run_day is None


def test_only_a_long_run_day_makes_the_row(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    assert put(api, DEFAULTS | {"long_run_day": "sun"}) == {
        "athlete": True,
        **DEFAULTS,
        "long_run_day": "sun",
        **NO_SPLIT,
        **NOT_OFFERED,
    }
    with Session(engine) as session:
        row = session.scalars(select(PlanningSetting)).one()
        assert (row.long_ride_day, row.rest_day, row.easy_rides, row.long_run_day) == (
            None,
            None,
            "trainer",
            "sun",
        )


def test_the_defaults_sent_make_no_row(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    assert put(api, DEFAULTS) == {"athlete": True, **DEFAULTS, **NO_SPLIT, **NOT_OFFERED}
    assert rows(engine) == []


def test_the_same_preferences_twice_write_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = put(api, SATURDAY_LONG)
    before = every_table(engine)

    assert put(api, SATURDAY_LONG) == first
    # Every column, `updated_at` among them, is as it was.
    assert every_table(engine) == before


def test_the_preferences_leave_the_limits_as_they_were(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    assert api.put(AVAILABILITY, json=limits(1, 10.5)).status_code == 200

    put(api, SATURDAY_LONG)

    with Session(engine) as session:
        row = session.scalars(select(PlanningSetting)).one()
        # 10.5 hours is 630 minutes.
        assert (row.max_sessions_per_day, row.weekly_minutes_max) == (1, 630)
        assert (row.long_ride_day, row.rest_day, row.easy_rides) == ("sat", "mon", "outdoor")
    availability = api.get(AVAILABILITY).json()
    assert (availability["max_sessions_per_day"], availability["weekly_hours_max"]) == (1, 10.5)


def test_without_an_athlete_nothing_can_be_saved(api: TestClient, engine: Engine) -> None:
    assert (api.put(PREFERENCES, json=SATURDAY_LONG).status_code, rows(engine)) == (409, [])
    # Before the days are looked at.
    response = api.put(PREFERENCES, json=SATURDAY_LONG | {"rest_day": "sat"})
    assert (response.status_code, response.json()["detail"]) == (409, NO_ATHLETE)


def test_the_long_ride_and_the_rest_day_cannot_be_the_same_day(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, SATURDAY_LONG)
    before = every_table(engine)

    response = api.put(PREFERENCES, json=SATURDAY_LONG | {"rest_day": "sat"})

    assert (response.status_code, response.json()["detail"]) == (
        422,
        "The long ride and the rest day cannot be the same day",
    )
    assert every_table(engine) == before


@pytest.mark.parametrize(
    ("days", "sentence"),
    [
        (
            {"rest_day": "wed", "long_run_day": "wed"},
            "The long run and the rest day cannot be the same day",
        ),
        (
            {"long_run_day": "sat"},
            "The long run and the long ride cannot be the same day",
        ),
        (
            {"long_run_day": "sun"},
            "The long run cannot be the day after the long ride",
        ),
        # Both the rest day's and the day after's: the rest day's comes first.
        (
            {"rest_day": "sun", "long_run_day": "sun"},
            "The long run and the rest day cannot be the same day",
        ),
        # And the long ride's and the rest day's before every rule of the long run.
        (
            {"rest_day": "sat", "long_run_day": "sat"},
            "The long ride and the rest day cannot be the same day",
        ),
    ],
)
def test_a_long_run_day_that_does_not_go_with_the_others_is_refused(
    api: TestClient, athlete: Athlete, engine: Engine, days: dict[str, str], sentence: str
) -> None:
    put(api, SATURDAY_LONG)
    before = every_table(engine)

    response = api.put(PREFERENCES, json=SATURDAY_LONG | days)

    assert (response.status_code, response.json()["detail"]) == (422, sentence)
    assert every_table(engine) == before


def test_bricks_go_round_in_weekday_order(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # Sent with Sunday first; answered and read with Monday first.
    bricks = {"sun": "swim_run", "sat": "bike_run", "tue": "swim_bike"}

    after = put(api, SATURDAY_LONG | {"long_run_day": "thu", "bricks": bricks})

    assert list(after["bricks"].items()) == [
        ("tue", "swim_bike"),
        ("sat", "bike_run"),
        ("sun", "swim_run"),
    ]
    assert api.get(PREFERENCES).json() == after
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().bricks == bricks


def test_the_same_bricks_in_another_order_write_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = put(api, SATURDAY_LONG | {"bricks": {"tue": "swim_bike", "sat": "bike_run"}})
    before = every_table(engine)

    assert put(api, SATURDAY_LONG | {"bricks": {"sat": "bike_run", "tue": "swim_bike"}}) == first
    assert every_table(engine) == before


def test_only_a_brick_makes_the_row(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    assert put(api, DEFAULTS | {"bricks": {"fri": "swim_bike_run"}}) == {
        "athlete": True,
        **DEFAULTS,
        "bricks": {"fri": "swim_bike_run"},
        **NO_SPLIT,
        **NOT_OFFERED,
    }
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().bricks == {"fri": "swim_bike_run"}


def test_a_body_without_bricks_takes_them_away(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, SATURDAY_LONG | {"bricks": {"sat": "bike_run"}})
    without = {key: value for key, value in SATURDAY_LONG.items() if key != "bricks"}

    assert put(api, without)["bricks"] == {}
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().bricks == {}


@pytest.mark.parametrize(
    ("bricks", "days", "sentence"),
    [
        ({"mon": "bike_run"}, {}, "A brick cannot be on the rest day"),
        ({"sat": "swim_run"}, {}, "A brick on the long ride's day must have a ride in it"),
        (
            {"wed": "bike_run"},
            {},
            "A brick on the long run's day must be a swim and then a run",
        ),
        # The long run's rules come before every brick's.
        (
            {"mon": "bike_run"},
            {"long_run_day": "sun"},
            "The long run cannot be the day after the long ride",
        ),
        # The rest day's rule on every brick, before the long ride's on any.
        (
            {"sat": "swim_run", "sun": "bike_run"},
            {"rest_day": "sun"},
            "A brick cannot be on the rest day",
        ),
    ],
)
def test_bricks_that_do_not_go_with_the_days_are_refused(
    api: TestClient,
    athlete: Athlete,
    engine: Engine,
    bricks: dict[str, str],
    days: dict[str, str],
    sentence: str,
) -> None:
    put(api, SATURDAY_LONG)
    before = every_table(engine)

    response = api.put(PREFERENCES, json=SATURDAY_LONG | days | {"bricks": bricks})

    assert (response.status_code, response.json()["detail"]) == (422, sentence)
    assert every_table(engine) == before


def test_a_read_writes_nothing(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    put(api, SATURDAY_LONG)
    before = every_table(engine)

    assert api.get(PREFERENCES).status_code == 200
    assert every_table(engine) == before


@pytest.mark.parametrize(
    "sent",
    [
        SATURDAY_LONG | {"long_ride_day": "saturday"},
        SATURDAY_LONG | {"rest_day": "someday"},
        SATURDAY_LONG | {"easy_rides": "indoor"},
        SATURDAY_LONG | {"long_run_day": "wednesday"},
        SATURDAY_LONG | {"bricks": {"saturday": "bike_run"}},
        SATURDAY_LONG | {"bricks": {"sat": "run_bike"}},
        SATURDAY_LONG | {"bricks": ["sat", "bike_run"]},
        SATURDAY_LONG | {"split": {"ride": 100}},
        SATURDAY_LONG | {"split": [50, 50]},
        SATURDAY_LONG | {"split": {"bike": "most"}},
        {"long_ride_day": "sat", "rest_day": "mon"},
    ],
)
def test_what_the_framework_refuses_is_its_own_list(
    api: TestClient, athlete: Athlete, engine: Engine, sent: dict[str, Any]
) -> None:
    response = api.put(PREFERENCES, json=sent)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert rows(engine) == []


# --- the athlete's own split ----------------------------------------------------------------


def practising(engine: Engine, athlete: Athlete, sports: list[str]) -> None:
    with Session(engine) as session, session.begin():
        session.get_one(Athlete, athlete.id).sports = sports


THREE = {"bike": 50, "run": 30, "swim": 20}
THREE_ANSWERED = [
    {"sport": "bike", "percent": 50},
    {"sport": "run", "percent": 30},
    {"sport": "swim", "percent": 20},
]


def test_a_split_goes_round_in_sport_order(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    practising(engine, athlete, ["bike", "run", "swim"])

    # Sent with the swim first; answered with the bike first.
    after = put(api, SATURDAY_LONG | {"split": {"swim": 20, "bike": 50, "run": 30}})

    assert after["split"] == THREE_ANSWERED
    assert after["split_read"] is True
    assert api.get(PREFERENCES).json() == after
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().split == THREE


def test_a_split_of_other_sports_than_the_profiles_is_kept_and_not_read(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    practising(engine, athlete, ["bike", "run", "swim"])

    after = put(api, SATURDAY_LONG | {"split": {"bike": 60, "run": 40}})

    assert after["split"] == [
        {"sport": "bike", "percent": 60},
        {"sport": "run", "percent": 40},
    ]
    assert after["split_read"] is False
    # The profile changes, and the same split is read: worked out when read.
    practising(engine, athlete, ["bike", "run"])
    assert api.get(PREFERENCES).json()["split_read"] is True
    practising(engine, athlete, ["bike"])
    assert api.get(PREFERENCES).json()["split_read"] is False


def test_saving_a_split_never_looks_at_the_sports_practiced(
    api: TestClient, athlete: Athlete
) -> None:
    # The profile is the bike alone; a split of the swim alone is stored all the same.
    after = put(api, DEFAULTS | {"split": {"swim": 100}})

    assert (after["split"], after["split_read"]) == ([{"sport": "swim", "percent": 100}], False)


def test_only_a_split_makes_the_row(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    assert put(api, DEFAULTS | {"split": {"bike": 100}}) == {
        "athlete": True,
        **DEFAULTS,
        **NO_SPLIT,
        **NOT_OFFERED,
        "split": [{"sport": "bike", "percent": 100}],
        "split_read": True,
    }
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().split == {"bike": 100}


def test_the_defaults_with_a_null_split_make_no_row(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    assert put(api, DEFAULTS | {"split": None}) == {
        "athlete": True,
        **DEFAULTS,
        **NO_SPLIT,
        **NOT_OFFERED,
    }
    assert rows(engine) == []


def test_the_same_split_in_another_order_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = put(api, SATURDAY_LONG | {"split": THREE})
    before = every_table(engine)

    assert put(api, SATURDAY_LONG | {"split": {"run": 30, "swim": 20, "bike": 50}}) == first
    # A whole share sent as a float is that whole share.
    assert put(api, SATURDAY_LONG | {"split": {"bike": 50.0, "run": 30.0, "swim": 20.0}}) == first
    assert every_table(engine) == before


@pytest.mark.parametrize("without", [None, "absent"])
def test_a_body_without_a_split_takes_it_away(
    api: TestClient, athlete: Athlete, engine: Engine, without: str | None
) -> None:
    put(api, SATURDAY_LONG | {"split": THREE})
    sent = SATURDAY_LONG if without == "absent" else SATURDAY_LONG | {"split": None}

    after = put(api, sent)

    assert (after["split"], after["split_read"]) == (None, False)
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().split is None


@pytest.mark.parametrize(
    ("split", "sentence"),
    [
        ({"bike": 52, "run": 48}, "A sport's share is not on the split's steps"),
        # Not whole: the rule's sentence, not the framework's list.
        (
            {"bike": 33.3, "run": 33.3, "swim": 33.4},
            "A sport's share is not on the split's steps",
        ),
        ({"bike": 95, "run": 5}, "A sport's share is below the least a sport keeps"),
        ({"bike": 50, "run": 45}, "The shares of the split do not add up to the whole week"),
        # An empty split is not none: it adds up to nothing.
        ({}, "The shares of the split do not add up to the whole week"),
    ],
)
def test_a_split_that_breaks_the_rule_is_refused(
    api: TestClient,
    athlete: Athlete,
    engine: Engine,
    split: dict[str, float],
    sentence: str,
) -> None:
    put(api, SATURDAY_LONG | {"split": THREE})
    before = every_table(engine)

    response = api.put(PREFERENCES, json=SATURDAY_LONG | {"split": split})

    assert (response.status_code, response.json()["detail"]) == (422, sentence)
    assert every_table(engine) == before


@pytest.mark.parametrize(
    ("days", "sentence"),
    [
        ({"rest_day": "sat"}, "The long ride and the rest day cannot be the same day"),
        ({"bricks": {"mon": "bike_run"}}, "A brick cannot be on the rest day"),
        (
            {"bricks": {"wed": "bike_run"}},
            "A brick on the long run's day must be a swim and then a run",
        ),
    ],
)
def test_the_split_is_refused_after_the_days_and_the_bricks(
    api: TestClient, athlete: Athlete, days: dict[str, Any], sentence: str
) -> None:
    response = api.put(PREFERENCES, json=SATURDAY_LONG | days | {"split": {"bike": 3, "run": 5}})

    assert (response.status_code, response.json()["detail"]) == (422, sentence)


@pytest.mark.parametrize(
    ("sports", "start"),
    [
        (["bike"], [("bike", 100)]),
        # The planner's 50, 30 and 20, rescaled over the sports and put on the
        # steps: 5/8 and 3/8 of the week are 62.5 and 37.5 percent, the tie of
        # the last step going to the bike; 5/7 and 2/7 are 71.4 and 28.6.
        (["bike", "run"], [("bike", 65), ("run", 35)]),
        (["bike", "swim"], [("bike", 70), ("swim", 30)]),
        (["run", "swim"], [("run", 60), ("swim", 40)]),
        (["bike", "run", "swim"], [("bike", 50), ("run", 30), ("swim", 20)]),
    ],
)
def test_the_split_starts_from_the_planners_shares_of_the_profiles_sports(
    api: TestClient,
    athlete: Athlete,
    engine: Engine,
    sports: list[str],
    start: list[tuple[str, int]],
) -> None:
    practising(engine, athlete, sports)

    answer = api.get(PREFERENCES).json()

    assert answer["split_start"] == [{"sport": sport, "percent": p} for sport, p in start]
    assert answer["split_rules"] == SPLIT_RULES
    # What the form starts from is not a split stored.
    assert (answer["split"], answer["split_read"]) == (None, False)


# --- the double threshold days ------------------------------------------------------------


def test_double_days_go_round_in_weekday_order_a_day_twice_once(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # Sent with Friday first and Tuesday twice; answered and stored with Tuesday
    # first and once.
    after = put(api, SATURDAY_LONG | {"doubles": ["fri", "tue", "tue"]})

    assert after["doubles"] == ["tue", "fri"]
    assert after["doubles_offered"] is False
    assert api.get(PREFERENCES).json() == after
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().double_days == ["tue", "fri"]


def test_the_same_double_days_in_another_order_write_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = put(api, SATURDAY_LONG | {"doubles": ["tue", "fri"]})
    before = every_table(engine)

    assert put(api, SATURDAY_LONG | {"doubles": ["fri", "tue", "fri"]}) == first
    assert every_table(engine) == before


def test_only_double_days_make_the_row(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    assert put(api, DEFAULTS | {"doubles": ["thu"]}) == {
        "athlete": True,
        **DEFAULTS,
        "doubles": ["thu"],
        **NO_SPLIT,
        **NOT_OFFERED,
    }
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().double_days == ["thu"]


def test_a_body_without_double_days_takes_them_away(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, SATURDAY_LONG | {"doubles": ["tue"]})
    without = {key: value for key, value in SATURDAY_LONG.items() if key != "doubles"}

    assert put(api, without)["doubles"] == []
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().double_days == []


@pytest.mark.parametrize(
    ("sent", "sentence"),
    [
        # SATURDAY_LONG: the long ride on Saturday, the rest day on Monday, the
        # long run on Wednesday.
        ({"doubles": ["mon"]}, "A double threshold day cannot be on the rest day"),
        ({"doubles": ["sat"]}, "A double threshold day cannot be on the long ride's day"),
        ({"doubles": ["wed"]}, "A double threshold day cannot be on the long run's day"),
        (
            {"doubles": ["fri"], "bricks": {"fri": "bike_run"}},
            "A double threshold day cannot be on a brick's day",
        ),
        # The bricks' rules come before every double day's.
        (
            {"doubles": ["mon"], "bricks": {"mon": "bike_run"}},
            "A brick cannot be on the rest day",
        ),
        # The rest day's rule on every double day, before the long ride's on any.
        (
            {"doubles": ["sat", "mon"]},
            "A double threshold day cannot be on the rest day",
        ),
    ],
)
def test_double_days_that_do_not_go_with_the_days_are_refused(
    api: TestClient,
    athlete: Athlete,
    engine: Engine,
    sent: dict[str, Any],
    sentence: str,
) -> None:
    put(api, SATURDAY_LONG | {"doubles": ["tue"]})
    before = every_table(engine)

    response = api.put(PREFERENCES, json=SATURDAY_LONG | sent)

    assert (response.status_code, response.json()["detail"]) == (422, sentence)
    assert every_table(engine) == before


def test_the_split_is_refused_after_the_double_days(api: TestClient, athlete: Athlete) -> None:
    response = api.put(
        PREFERENCES, json=SATURDAY_LONG | {"doubles": ["mon"], "split": {"bike": 3, "run": 5}}
    )

    assert (response.status_code, response.json()["detail"]) == (
        422,
        "A double threshold day cannot be on the rest day",
    )


@pytest.fixture
def doubled(api: TestClient, tmp_path: Path) -> TestClient:
    """The application with two made-up files installed in place of the shipped ones:
    `doubled`, whose base plans double threshold days, and `made_up`, which plans none."""
    directory = tmp_path / "installed"
    directory.mkdir()
    write(directory, document())
    write(
        directory,
        with_double_days() | {"id": "doubled", "name": "Doubled method"},
        "doubled.yaml",
    )
    app: FastAPI = api.app  # type: ignore[assignment]
    app.state.methodologies = load_installed(directory)
    return api


def choosing(engine: Engine, athlete: Athlete, methodology_id: str) -> None:
    """Store a choice as `PUT /methodologies/chosen` would, installed or not."""
    with Session(engine) as session, session.begin():
        session.add(PlanningSetting(athlete_id=athlete.id, methodology_id=methodology_id))


def test_double_days_are_offered_when_the_methodology_chosen_plans_them(
    doubled: TestClient, athlete: Athlete
) -> None:
    assert doubled.put("/api/v1/methodologies/chosen", json={"id": "doubled"}).is_success

    assert doubled.get(PREFERENCES).json()["doubles_offered"] is True
    # And in the answer of a save.
    assert put(doubled, SATURDAY_LONG)["doubles_offered"] is True


def test_double_days_are_not_offered_with_none_chosen(
    doubled: TestClient, athlete: Athlete
) -> None:
    assert doubled.get(PREFERENCES).json()["doubles_offered"] is False


def test_double_days_are_not_offered_on_a_file_that_plans_none(
    doubled: TestClient, athlete: Athlete
) -> None:
    assert doubled.put("/api/v1/methodologies/chosen", json={"id": "made_up"}).is_success

    assert doubled.get(PREFERENCES).json()["doubles_offered"] is False


def test_double_days_are_not_offered_on_a_choice_no_longer_installed(
    doubled: TestClient, athlete: Athlete, engine: Engine
) -> None:
    choosing(engine, athlete, "no_longer_here")

    assert doubled.get(PREFERENCES).json()["doubles_offered"] is False


def test_double_days_are_not_offered_without_an_athlete(doubled: TestClient) -> None:
    assert doubled.get(PREFERENCES).json()["doubles_offered"] is False


def test_double_days_are_kept_whatever_the_methodology_chosen(
    doubled: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # Saved on a file that plans none, and kept when the athlete chooses another.
    assert doubled.put("/api/v1/methodologies/chosen", json={"id": "made_up"}).is_success
    assert put(doubled, SATURDAY_LONG | {"doubles": ["tue", "thu"]})["doubles"] == ["tue", "thu"]

    assert doubled.put("/api/v1/methodologies/chosen", json={"id": "doubled"}).is_success

    answer = doubled.get(PREFERENCES).json()
    assert (answer["doubles"], answer["doubles_offered"]) == (["tue", "thu"], True)
