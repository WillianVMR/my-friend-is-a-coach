"""The athlete's profile: the time zone shown, the sports practiced, the weighting (spec 3.1, 16).

Every athlete here is made up.
"""

import math
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE, NOT_A_WEIGHTING
from app.athlete.compute import MODEL_VERSION
from app.athlete.conditions import ALTITUDE_FROM_OUT_OF_RANGE, HOT_FROM_OUT_OF_RANGE
from app.athlete.heart import WEIGHTINGS
from app.db.base import Base
from app.db.models import Activity, Athlete, DailyLoad, Threshold, WellnessDay
from app.ingestion.encoding import encode_hr_time
from app.main import create_app
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

PROFILE = "/api/v1/athlete"

# The two numbers of the conditions, none set.
NO_LINES: dict[str, Any] = {"hot_from_c": None, "altitude_from_m": None}
WHOLE: dict[str, Any] = {"sports": ["bike"], "hr_weighting": None, **NO_LINES}


@pytest.fixture
def anonymous(migrated_database: str) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: datetime(2026, 12, 5, 15, 0, tzinfo=UTC)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    return anonymous


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(
            name="Test Athlete", intervals_athlete_id="i0001", timezone="Europe/Lisbon"
        )
        session.add(athlete)
    return athlete


def put(api: TestClient, sent: dict[str, Any]) -> dict[str, Any]:
    """Save the profile, with no number of the conditions unless `sent` names one."""
    response = api.put(PROFILE, json={**NO_LINES, **sent})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def stored(engine: Engine) -> list[tuple[Any, ...]]:
    with Session(engine) as session:
        return [tuple(row) for row in session.execute(select(Athlete.__table__))]


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


def test_both_routes_need_a_login(anonymous: TestClient, athlete: Athlete, engine: Engine) -> None:
    before = every_table(engine)

    assert anonymous.get(PROFILE).status_code == 401
    assert anonymous.put(PROFILE, json={"sports": ["run"]}).status_code == 401
    assert every_table(engine) == before


def test_every_answer_is_not_to_be_stored(api: TestClient, athlete: Athlete) -> None:
    for response in (
        api.get(PROFILE),
        api.put(PROFILE, json={"sports": ["bike", "run"], "hr_weighting": None, **NO_LINES}),
        api.put(PROFILE, json={"sports": []}),
    ):
        assert response.headers["cache-control"] == "no-store"


def test_before_there_is_an_athlete_the_profile_is_empty(api: TestClient, engine: Engine) -> None:
    response = api.get(PROFILE)

    assert response.status_code == 200
    assert response.json() == {"timezone": None, "sports": [], "hr_weighting": None, **NO_LINES}
    assert stored(engine) == []


def test_before_there_is_an_athlete_nothing_can_be_saved(api: TestClient, engine: Engine) -> None:
    response = api.put(PROFILE, json={"sports": ["bike", "run"], "hr_weighting": 1.92, **NO_LINES})

    assert (response.status_code, response.json()["detail"]) == (409, NO_ATHLETE)
    assert stored(engine) == []


@pytest.mark.parametrize(
    "sent",
    [{"sports": []}, {"sports": ["bike"], "timezone": "Europe/Lisbon"}, {}],
)
def test_before_there_is_an_athlete_a_body_it_cannot_take_is_still_the_frameworks_422(
    api: TestClient, engine: Engine, sent: dict[str, Any]
) -> None:
    # The framework reads the body before the route runs, so its own 422 comes
    # before the route's 409 (spec 16).
    response = api.put(PROFILE, json=sent)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert stored(engine) == []


def test_the_athlete_practices_the_bike_alone_until_they_say_otherwise(
    api: TestClient, athlete: Athlete
) -> None:
    assert api.get(PROFILE).json() == {
        "timezone": "Europe/Lisbon",
        "sports": ["bike"],
        "hr_weighting": None,
        **NO_LINES,
    }


def test_the_sports_are_stored_and_answered_in_the_order_bike_run_swim(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    after = put(api, {"sports": ["swim", "bike"], "hr_weighting": None})

    assert after == {
        "timezone": "Europe/Lisbon",
        "sports": ["bike", "swim"],
        "hr_weighting": None,
        **NO_LINES,
    }
    assert api.get(PROFILE).json() == after
    with Session(engine) as session:
        assert session.get_one(Athlete, athlete.id).sports == ["bike", "swim"]


def test_a_save_is_just_the_new_set(api: TestClient, athlete: Athlete) -> None:
    put(api, {"sports": ["bike", "run", "swim"], "hr_weighting": None})

    assert put(api, {"sports": ["run"], "hr_weighting": None})["sports"] == ["run"]
    assert api.get(PROFILE).json()["sports"] == ["run"]


def test_the_same_sports_twice_write_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = put(api, {"sports": ["swim", "bike"], "hr_weighting": None})
    before = every_table(engine)

    # In another order: the same set.
    assert put(api, {"sports": ["bike", "swim"], "hr_weighting": None}) == first
    # Every column, `updated_at` among them, is as it was.
    assert every_table(engine) == before


def test_the_sports_the_athlete_starts_with_sent_again_write_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # The first request brings the accounts into their table (spec 5.6); here it has been.
    api.get(PROFILE)
    before = every_table(engine)

    assert put(api, {"sports": ["bike"], "hr_weighting": None})["sports"] == ["bike"]
    assert every_table(engine) == before


def test_a_read_writes_nothing(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    put(api, {"sports": ["bike", "run"], "hr_weighting": None})
    before = every_table(engine)

    assert api.get(PROFILE).status_code == 200
    assert every_table(engine) == before


@pytest.mark.parametrize(
    "sent",
    [
        {"sports": []},
        {"sports": ["bike", "bike"]},
        {"sports": ["ski"]},
        {"sports": ["bike", None]},
        {"sports": "bike"},
        # The time zone is changed in Intervals.icu, not here (decided by the
        # athlete on 2026-12-05, step 1 of stage 3), and no other field is taken.
        {"sports": ["bike"], "timezone": "Europe/Lisbon"},
        {"sports": ["bike"], "units": "metric"},
        {"timezone": "Europe/Lisbon"},
        {},
        # The weighting is always sent, null for none (step 4 of stage 3).
        {"sports": ["bike"]},
        {"hr_weighting": 1.92},
        # Only the two published constants, as numbers.
        {"sports": ["bike"], "hr_weighting": 1.8},
        {"sports": ["bike"], "hr_weighting": 2},
        {"sports": ["bike"], "hr_weighting": 0},
        {"sports": ["bike"], "hr_weighting": "1.92"},
        {"sports": ["bike"], "hr_weighting": "none"},
        {"sports": ["bike"], "hr_weighting": [1.67]},
        # The two numbers of the conditions are always sent too, as numbers.
        {**WHOLE, "hot_from_c": "28"},
        {**WHOLE, "hot_from_c": True},
        {**WHOLE, "altitude_from_m": [1800]},
        {name: value for name, value in WHOLE.items() if name != "hot_from_c"},
        {name: value for name, value in WHOLE.items() if name != "altitude_from_m"},
    ],
)
def test_what_the_framework_refuses_is_its_own_list(
    api: TestClient, athlete: Athlete, engine: Engine, sent: dict[str, Any]
) -> None:
    before = every_table(engine)

    response = api.put(PROFILE, json=sent)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    # Its own fault, and not only that a number of the conditions is missing.
    if "hot_from_c" not in sent and "altitude_from_m" not in sent:
        assert api.put(PROFILE, json={**NO_LINES, **sent}).status_code == 422
    assert every_table(engine) == before


def test_the_profile_is_in_the_openapi_document(api: TestClient) -> None:
    described = api.get("/api/openapi.json").json()
    routes = described["paths"][PROFILE]

    assert routes["get"]["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/Profile"
    }
    assert routes["put"]["requestBody"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ProfileSent"
    }
    assert set(routes["put"]["responses"]) == {"200", "409", "422"}
    sent = described["components"]["schemas"]["ProfileSent"]
    assert (sent["required"], sent["additionalProperties"]) == (
        ["sports", "hr_weighting", "hot_from_c", "altitude_from_m"],
        False,
    )


# --- the heart-rate weighting (step 4 of stage 3) -------------------------------------------


@pytest.mark.parametrize("weighting", [1.67, 1.92])
def test_either_published_weighting_is_stored_and_answered(
    api: TestClient, athlete: Athlete, engine: Engine, weighting: float
) -> None:
    after = put(api, {"sports": ["bike"], "hr_weighting": weighting})

    assert after == {
        "timezone": "Europe/Lisbon",
        "sports": ["bike"],
        "hr_weighting": weighting,
        **NO_LINES,
    }
    assert api.get(PROFILE).json() == after
    with Session(engine) as session:
        assert session.get_one(Athlete, athlete.id).hr_weighting == weighting


def test_the_weighting_can_be_changed_and_set_back_to_none(
    api: TestClient, athlete: Athlete
) -> None:
    put(api, {"sports": ["bike"], "hr_weighting": 1.67})

    assert put(api, {"sports": ["bike"], "hr_weighting": 1.92})["hr_weighting"] == 1.92
    assert put(api, {"sports": ["bike"], "hr_weighting": None})["hr_weighting"] is None
    assert api.get(PROFILE).json()["hr_weighting"] is None


def test_the_sports_and_the_weighting_are_saved_together(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    after = put(api, {"sports": ["run", "bike"], "hr_weighting": 1.92})

    assert (after["sports"], after["hr_weighting"]) == (["bike", "run"], 1.92)
    with Session(engine) as session:
        stored_athlete = session.get_one(Athlete, athlete.id)
        assert (stored_athlete.sports, stored_athlete.hr_weighting) == (["bike", "run"], 1.92)


def test_a_new_weighting_leaves_the_sports_as_they_are(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, {"sports": ["bike", "swim"], "hr_weighting": None})

    after = put(api, {"sports": ["bike", "swim"], "hr_weighting": 1.67})

    assert after["sports"] == ["bike", "swim"]
    assert api.get(PROFILE).json()["sports"] == ["bike", "swim"]


def test_the_same_weighting_twice_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = put(api, {"sports": ["bike"], "hr_weighting": 1.92})
    before = every_table(engine)

    assert put(api, {"sports": ["bike"], "hr_weighting": 1.92}) == first
    assert every_table(engine) == before


def test_a_weighting_refused_says_so_in_a_fixed_sentence(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    before = every_table(engine)

    response = api.put(PROFILE, json={"sports": ["bike"], "hr_weighting": 1.8, **NO_LINES})

    assert response.status_code == 422
    (refused,) = response.json()["detail"]
    assert refused["loc"] == ["body", "hr_weighting"]
    assert refused["msg"] == f"Value error, {NOT_A_WEIGHTING}"
    assert every_table(engine) == before


def an_outdoor_ride(engine: Engine, athlete: Athlete) -> None:
    """Half an hour at 175 beats a minute on 1 December, outdoors, with Intervals.icu's load of 40.

    The athlete's LTHR of 160 and maximum of 190 hold, and the day's resting
    heart rate is 50.
    """
    seconds = [0.0] * 176
    seconds[175] = 1800.0
    day = date(2026, 12, 1)
    with Session(engine) as session, session.begin():
        session.add(
            Activity(
                athlete_id=athlete.id,
                intervals_id="i1",
                sport="bike",
                type="Ride",
                start_time=datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
                local_date=day,
                raw={},
                moving_seconds=1800,
                measured_power=False,
                intervals_load=40,
                hr_time=encode_hr_time(seconds),
                model_version=MODEL_VERSION,
            )
        )
        session.add(WellnessDay(athlete_id=athlete.id, local_date=day, resting_hr=50))
        for kind, value in (("lthr", 160), ("max_hr", 190)):
            session.add(
                Threshold(
                    athlete_id=athlete.id,
                    sport="bike",
                    kind=kind,
                    value=value,
                    source="manual",
                    valid_from=date(2026, 11, 1),
                    confirmed_at=datetime(2026, 11, 1, tzinfo=UTC),
                )
            )


def ride_and_day(engine: Engine) -> tuple[Any, Any]:
    """The ride's load of ours, and the stored load of all sports on its day."""
    with Session(engine) as session:
        ours = session.scalars(select(Activity.load)).one()
        day = session.scalars(
            select(DailyLoad.load).where(
                DailyLoad.sport == "all", DailyLoad.local_date == date(2026, 12, 1)
            )
        ).one_or_none()
        return ours, day


def half_an_hour_at_175(k: float) -> float:
    """x = 125 / 140 and xL = 110 / 140: 100 x 1800 x x e^(k x) / (3600 x xL e^(k xL))."""
    x, lthr = 125 / 140, 110 / 140
    return 100 * 1800 * x * math.exp(k * x) / (3600 * lthr * math.exp(k * lthr))


def test_a_new_weighting_brings_the_heart_rate_loads_and_the_series_before_the_answer(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    an_outdoor_ride(engine, athlete)

    for k in WEIGHTINGS:
        answer = put(api, {"sports": ["bike"], "hr_weighting": k})

        assert answer["hr_weighting"] == k
        # The answer is the profile and says nothing of the loads.
        assert "loads_changed" not in answer
        assert ride_and_day(engine) == (
            pytest.approx(half_an_hour_at_175(k)),
            pytest.approx(half_an_hour_at_175(k)),
        )

    # Without a weighting, Intervals.icu's load is the day's again.
    put(api, {"sports": ["bike"], "hr_weighting": None})

    assert ride_and_day(engine) == (None, pytest.approx(40.0))


def test_saving_again_finishes_a_first_save_cut_before_the_rebuilds(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    an_outdoor_ride(engine, athlete)
    # The weighting was committed, and the loads are still those of before.
    with Session(engine) as session, session.begin():
        session.get_one(Athlete, athlete.id).hr_weighting = WEIGHTINGS[0]

    put(api, {"sports": ["bike"], "hr_weighting": WEIGHTINGS[0]})

    assert ride_and_day(engine) == (
        pytest.approx(half_an_hour_at_175(WEIGHTINGS[0])),
        pytest.approx(half_an_hour_at_175(WEIGHTINGS[0])),
    )


# --- the two numbers of the conditions ------------------------------------------------------


def lines_stored(engine: Engine, athlete: Athlete) -> tuple[int | None, int | None]:
    with Session(engine) as session:
        row = session.get_one(Athlete, athlete.id)
        return row.hot_from_c, row.altitude_from_m


@pytest.mark.parametrize(
    ("hot", "altitude"), [(-40, 1), (0, 1800), (28.0, 1500.0), (60, 9000), (28, None), (None, 9)]
)
def test_the_numbers_are_kept_and_answered_whole(
    api: TestClient,
    athlete: Athlete,
    engine: Engine,
    hot: float | None,
    altitude: float | None,
) -> None:
    after = put(api, {**WHOLE, "hot_from_c": hot, "altitude_from_m": altitude})

    assert (after["hot_from_c"], after["altitude_from_m"]) == (hot, altitude)
    assert api.get(PROFILE).json() == after
    assert lines_stored(engine, athlete) == (hot, altitude)
    assert put(api, WHOLE)["hot_from_c"] is None
    assert lines_stored(engine, athlete) == (None, None)


def test_the_same_numbers_twice_write_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    sent = {**WHOLE, "hot_from_c": 28, "altitude_from_m": 1800}
    first = put(api, sent)
    before = every_table(engine)

    assert put(api, sent) == first
    assert every_table(engine) == before


@pytest.mark.parametrize(
    ("hot", "altitude", "sentence"),
    [
        *(
            (typed, "1800", HOT_FROM_OUT_OF_RANGE)
            for typed in ("-41", "61", "24.5", "NaN", "1e999")
        ),
        *((("28"), typed, ALTITUDE_FROM_OUT_OF_RANGE) for typed in ("0", "9001", "-5", "1500.5")),
        ("28", "9" * 40, ALTITUDE_FROM_OUT_OF_RANGE),
        # Both wrong: the temperature is said first.
        ("61", "0", HOT_FROM_OUT_OF_RANGE),
    ],
)
def test_a_number_that_cannot_be_is_refused_and_nothing_of_the_save_is_written(
    api: TestClient, athlete: Athlete, engine: Engine, hot: str, altitude: str, sentence: str
) -> None:
    put(api, {**WHOLE, "hot_from_c": 20, "altitude_from_m": 1000})
    before = every_table(engine)

    refused = api.put(
        PROFILE,
        content=(
            f'{{"sports": ["run"], "hr_weighting": 1.92, "hot_from_c": {hot},'
            f' "altitude_from_m": {altitude}}}'
        ),
        headers={"Content-Type": "application/json"},
    )

    assert (refused.status_code, refused.json()) == (422, {"detail": sentence})
    assert every_table(engine) == before


def test_the_refusals_stand_after_the_ones_of_before(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    wrong = {"hot_from_c": 61, "altitude_from_m": 0}

    # The framework's own, of a body it cannot take, is a list.
    body = api.put(PROFILE, json={"sports": [], "hr_weighting": None, **wrong}).json()
    assert isinstance(body["detail"], list)
    with Session(engine) as session, session.begin():
        session.delete(session.get_one(Athlete, athlete.id))
    # Then that there is no athlete.
    refused = api.put(PROFILE, json={**WHOLE, **wrong})
    assert (refused.status_code, refused.json()) == (409, {"detail": NO_ATHLETE})


def test_the_refusals_are_worded_as_they_leave(api: TestClient, athlete: Athlete) -> None:
    portuguese = {"Accept-Language": "pt"}

    hot = api.put(PROFILE, json={**WHOLE, "hot_from_c": 61}, headers=portuguese).json()
    high = api.put(PROFILE, json={**WHOLE, "altitude_from_m": 0}, headers=portuguese).json()

    assert hot["detail"] == (
        "A temperatura a partir da qual um treino conta como treino no calor é um número"
        " inteiro de -40 a 60"
    )
    assert high["detail"] == (
        "A altitude a partir da qual um treino conta como treino em altitude é um número"
        " inteiro de 1 a 9000"
    )


def test_the_numbers_change_no_number_of_the_training(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    an_outdoor_ride(engine, athlete)
    put(api, {**WHOLE, "hr_weighting": 1.92})
    theirs = ("athlete",)
    before = {name: rows for name, rows in every_table(engine).items() if name not in theirs}

    put(api, {**WHOLE, "hr_weighting": 1.92, "hot_from_c": -40, "altitude_from_m": 1})

    assert {n: rows for n, rows in every_table(engine).items() if n not in theirs} == before
