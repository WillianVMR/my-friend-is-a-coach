"""The overrides of single days (spec 3 and 16).

Every day, time and sport here is made up.
"""

from collections.abc import Iterator
from datetime import UTC, date, datetime, time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.db.base import Base
from app.db.models import Athlete, AvailabilityOverride, AvailabilityWindow
from app.main import create_app
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

OVERRIDES = "/api/v1/availability/overrides"
AVAILABILITY = "/api/v1/availability"

# Noon on 1 December where the athlete lives (America/Sao_Paulo, three hours behind UTC).
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
TODAY = "2026-12-01"
# 2026-12-01 + 365 days: the 365 days to 2027-12-01 hold no 29 February.
LAST_DAY = "2027-12-01"

PASSED = "A day that has passed cannot be changed"
TOO_FAR = "A day can be set at most 365 days ahead"


def win(start: str, end: str, sports: list[str] | None = None) -> dict[str, Any]:
    return {"start": start, "end": end, "sports": sports}


# A made-up day with two windows, one for any sport and one for the bike and the run.
TWO = [win("06:00", "07:00"), win("17:30", "19:00", ["bike", "run"])]


class Clock:
    """The time the application reads. A test moves it."""

    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def anonymous(migrated_database: str, clock: Clock) -> Iterator[TestClient]:
    """The application on a real database, with nobody logged in."""
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = clock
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


def put(api: TestClient, day: str, windows: list[dict[str, Any]]) -> dict[str, Any]:
    response = api.put(f"{OVERRIDES}/{day}", json={"windows": windows})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def delete(api: TestClient, day: str) -> dict[str, Any]:
    response = api.delete(f"{OVERRIDES}/{day}")
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def refusal(response: Any) -> tuple[int, Any]:
    return response.status_code, response.json()["detail"]


def rows(engine: Engine) -> list[tuple[Any, ...]]:
    """Every override row, every column, in a fixed order."""
    with Session(engine) as session:
        return [
            tuple(row)
            for row in session.execute(
                select(AvailabilityOverride.__table__).order_by(AvailabilityOverride.local_date)
            )
        ]


def stored(engine: Engine) -> dict[date, Any]:
    """The stored windows of each day, as kept in the JSON column."""
    with Session(engine) as session:
        return {
            row.local_date: row.windows for row in session.scalars(select(AvailabilityOverride))
        }


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    """Every row of every table, in a fixed order: what a read or a refusal must leave as it was."""
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


# --- the login ---------------------------------------------------------------------------------


def test_every_route_needs_a_login(anonymous: TestClient, athlete: Athlete, engine: Engine) -> None:
    assert anonymous.get(OVERRIDES).status_code == 401
    assert anonymous.put(f"{OVERRIDES}/2026-12-05", json={"windows": TWO}).status_code == 401
    assert anonymous.delete(f"{OVERRIDES}/2026-12-05").status_code == 401
    assert rows(engine) == []


def test_every_answer_is_not_to_be_stored(api: TestClient, athlete: Athlete) -> None:
    for response in (
        api.get(OVERRIDES),
        api.put(f"{OVERRIDES}/2026-12-05", json={"windows": TWO}),
        api.put(f"{OVERRIDES}/2026-11-30", json={"windows": TWO}),
        api.put(f"{OVERRIDES}/someday", json={"windows": TWO}),
        api.delete(f"{OVERRIDES}/2026-12-05"),
        api.delete(f"{OVERRIDES}/2026-11-30"),
    ):
        assert response.headers["cache-control"] == "no-store"


# --- reading -----------------------------------------------------------------------------------


def test_before_there_is_an_athlete_there_is_no_day_and_no_override(api: TestClient) -> None:
    response = api.get(OVERRIDES)

    assert response.status_code == 200
    assert response.json() == {"today": None, "last_day": None, "overrides": []}


def test_with_an_athlete_and_no_override_the_days_are_given(
    api: TestClient, athlete: Athlete
) -> None:
    assert api.get(OVERRIDES).json() == {"today": TODAY, "last_day": LAST_DAY, "overrides": []}


def test_today_is_today_where_the_athlete_lives(
    api: TestClient, athlete: Athlete, clock: Clock
) -> None:
    # 01:30 UTC on 2 December is 22:30 on 1 December in Sao Paulo.
    clock.now = datetime(2026, 12, 2, 1, 30, tzinfo=UTC)

    after = put(api, TODAY, TWO)

    assert (after["today"], after["last_day"]) == (TODAY, LAST_DAY)
    assert [one["date"] for one in after["overrides"]] == [TODAY]


def test_a_read_writes_nothing(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    put(api, "2026-12-05", TWO)
    before = every_table(engine)

    assert api.get(OVERRIDES).status_code == 200
    assert every_table(engine) == before


def test_the_overrides_are_listed_oldest_first(api: TestClient, athlete: Athlete) -> None:
    for day in ("2027-03-10", TODAY, "2026-12-24", LAST_DAY, "2026-12-02"):
        put(api, day, [])

    assert [one["date"] for one in api.get(OVERRIDES).json()["overrides"]] == [
        TODAY,
        "2026-12-02",
        "2026-12-24",
        "2027-03-10",
        LAST_DAY,
    ]


def test_an_override_past_the_last_day_is_listed_all_the_same(
    api: TestClient, athlete: Athlete, clock: Clock
) -> None:
    put(api, LAST_DAY, TWO)
    # A day earlier the last day is 2027-11-30, before the override's.
    clock.now = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)

    after = api.get(OVERRIDES).json()

    assert after["last_day"] == "2027-11-30"
    assert [one["date"] for one in after["overrides"]] == [LAST_DAY]


# --- setting a day -----------------------------------------------------------------------------


def test_a_day_with_windows_goes_round(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    # Sent out of order, and the sports too.
    sent = [win("17:30", "19:00", ["run", "bike"]), win("06:00", "07:00")]

    after = put(api, "2026-12-05", sent)

    assert after == {
        "today": TODAY,
        "last_day": LAST_DAY,
        "overrides": [{"date": "2026-12-05", "windows": TWO}],
    }
    assert api.get(OVERRIDES).json() == after
    assert stored(engine) == {
        date(2026, 12, 5): [
            {"start": "06:00", "end": "07:00", "sports": None},
            {"start": "17:30", "end": "19:00", "sports": ["bike", "run"]},
        ]
    }
    with Session(engine) as session:
        assert session.scalars(select(AvailabilityOverride.athlete_id)).one() == athlete.id


def test_a_day_not_available_goes_round(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    after = put(api, "2026-12-25", [])

    assert after["overrides"] == [{"date": "2026-12-25", "windows": []}]
    assert api.get(OVERRIDES).json() == after
    assert stored(engine) == {date(2026, 12, 25): []}


def test_today_and_the_last_day_may_be_set(api: TestClient, athlete: Athlete) -> None:
    put(api, TODAY, TWO)
    after = put(api, LAST_DAY, [])

    assert [one["date"] for one in after["overrides"]] == [TODAY, LAST_DAY]


def test_a_day_set_again_is_replaced_in_place(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, "2026-12-05", TWO)
    with Session(engine) as session:
        first = session.scalars(select(AvailabilityOverride)).one()
        first_id, created, updated = first.id, first.created_at, first.updated_at

    after = put(api, "2026-12-05", [win("09:00", "11:00", ["swim"])])

    assert after["overrides"] == [
        {"date": "2026-12-05", "windows": [win("09:00", "11:00", ["swim"])]}
    ]
    with Session(engine) as session:
        row = session.scalars(select(AvailabilityOverride)).one()
        assert (row.id, row.created_at) == (first_id, created)
        assert row.updated_at > updated
        assert row.windows == [{"start": "09:00", "end": "11:00", "sports": ["swim"]}]


def test_a_day_with_windows_can_become_a_day_not_available(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, "2026-12-05", TWO)

    assert put(api, "2026-12-05", [])["overrides"] == [{"date": "2026-12-05", "windows": []}]
    assert stored(engine) == {date(2026, 12, 5): []}


def test_the_same_windows_twice_write_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, "2026-12-05", TWO)
    before = every_table(engine)

    again = put(api, "2026-12-05", TWO)
    # In another order, with the sports in another order: the same windows.
    reordered = put(api, "2026-12-05", [win("17:30", "19:00", ["run", "bike"]), TWO[0]])

    assert again == reordered
    assert every_table(engine) == before


def test_the_same_day_not_available_twice_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, "2026-12-05", [])
    before = every_table(engine)

    put(api, "2026-12-05", [])

    assert every_table(engine) == before


def test_setting_a_day_leaves_the_template_alone(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    week = [
        {"day": day, "windows": [win("06:00", "07:00")] if day == "sat" else []}
        for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    ]
    sent = {"week": week, "max_sessions_per_day": 2, "weekly_hours_max": None}
    assert api.put(AVAILABILITY, json=sent).status_code == 200
    before = api.get(AVAILABILITY).json()

    # 2026-12-05 is a Saturday.
    put(api, "2026-12-05", [])

    assert api.get(AVAILABILITY).json() == before


# --- what is refused ---------------------------------------------------------------------------


def test_without_an_athlete_nothing_can_be_set_or_given_back(
    api: TestClient, engine: Engine
) -> None:
    assert refusal(api.put(f"{OVERRIDES}/2026-12-05", json={"windows": TWO})) == (409, NO_ATHLETE)
    # Before the day and the windows are looked at.
    faulty = {"windows": [win("07:00", "06:00")]}
    assert refusal(api.put(f"{OVERRIDES}/2020-01-01", json=faulty)) == (409, NO_ATHLETE)
    assert refusal(api.delete(f"{OVERRIDES}/2026-12-05")) == (409, NO_ATHLETE)
    assert refusal(api.delete(f"{OVERRIDES}/2020-01-01")) == (409, NO_ATHLETE)
    assert rows(engine) == []


FIVE = [win(f"0{hour}:00", f"0{hour}:30") for hour in range(1, 6)]


@pytest.mark.parametrize(
    ("day", "windows", "sentence"),
    [
        ("2026-11-30", TWO, PASSED),
        ("2020-01-01", [], PASSED),
        ("2027-12-02", TWO, TOO_FAR),
        ("2030-01-01", [], TOO_FAR),
        ("2026-12-05", FIVE, "A day can have at most 4 windows"),
        ("2026-12-05", [win("07:00", "07:00")], "A window has to end after it starts"),
        ("2026-12-05", [win("22:00", "01:00")], "A window has to end after it starts"),
        # 06:00 to 06:14 is 14 minutes.
        ("2026-12-05", [win("06:00", "06:14")], "A window has to be at least 15 minutes long"),
        (
            "2026-12-05",
            [win("06:00", "07:00", [])],
            "A window that names sports has to name at least one",
        ),
        ("2026-12-05", [win("07:00", "08:00"), win("06:00", "07:01")], "Two windows overlap"),
        # The first fault in order: the day before the windows.
        ("2026-11-30", [win("07:00", "06:00")], PASSED),
        ("2027-12-02", [win("07:00", "06:00")], TOO_FAR),
        # Within the windows: too many, before any window's own fault.
        ("2026-12-05", [win("07:00", "06:00")] * 5, "A day can have at most 4 windows"),
        # Each window in the order sent, before the overlap.
        (
            "2026-12-05",
            [win("06:00", "08:00"), win("07:00", "09:00"), win("18:00", "19:00", [])],
            "A window that names sports has to name at least one",
        ),
    ],
)
def test_what_cannot_be_set_is_refused_with_its_sentence(
    api: TestClient,
    athlete: Athlete,
    engine: Engine,
    day: str,
    windows: list[dict[str, Any]],
    sentence: str,
) -> None:
    assert refusal(api.put(f"{OVERRIDES}/{day}", json={"windows": windows})) == (422, sentence)
    assert rows(engine) == []


def test_a_refused_write_writes_nothing(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    put(api, "2026-12-05", TWO)
    before = every_table(engine)

    # The day is good and has an override; the windows are not.
    response = api.put(f"{OVERRIDES}/2026-12-05", json={"windows": [win("07:00", "06:00")]})

    assert response.status_code == 422
    assert every_table(engine) == before


@pytest.mark.parametrize(
    "sent",
    [
        {"windows": [win("06:00", "24:00")]},
        {"windows": [win("6:00", "07:00")]},
        {"windows": [win("06:00", "07:00", ["ski"])]},
        {"windows": [win("06:00", "07:00", ["bike", "bike"])]},
        {"windows": None},
        {},
    ],
)
def test_what_the_framework_refuses_is_its_own_list(
    api: TestClient, athlete: Athlete, engine: Engine, sent: dict[str, Any]
) -> None:
    response = api.put(f"{OVERRIDES}/2026-12-05", json=sent)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert rows(engine) == []


@pytest.mark.parametrize("day", ["someday", "2026-13-01", "2026-02-30", "05-12-2026"])
def test_a_day_that_is_not_a_date_is_the_frameworks_own_refusal(
    api: TestClient, athlete: Athlete, engine: Engine, day: str
) -> None:
    for response in (
        api.put(f"{OVERRIDES}/{day}", json={"windows": TWO}),
        api.delete(f"{OVERRIDES}/{day}"),
    ):
        assert response.status_code == 422
        assert isinstance(response.json()["detail"], list)
    assert rows(engine) == []


# --- a day that has passed ---------------------------------------------------------------------


def test_a_day_that_has_passed_stays_stored_is_not_listed_and_cannot_be_changed(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    put(api, "2026-12-03", TWO)
    put(api, "2026-12-08", [])
    # Two days after the first override's day.
    clock.now = datetime(2026, 12, 5, 15, 0, tzinfo=UTC)
    before = every_table(engine)

    after = api.get(OVERRIDES).json()
    assert after == {
        "today": "2026-12-05",
        "last_day": "2027-12-05",
        "overrides": [{"date": "2026-12-08", "windows": []}],
    }
    assert refusal(api.put(f"{OVERRIDES}/2026-12-03", json={"windows": []})) == (422, PASSED)
    assert refusal(api.delete(f"{OVERRIDES}/2026-12-03")) == (422, PASSED)
    assert every_table(engine) == before
    assert sorted(stored(engine)) == [date(2026, 12, 3), date(2026, 12, 8)]


# --- giving a day back -------------------------------------------------------------------------


def test_a_day_given_back_goes_back_to_the_template(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, "2026-12-05", TWO)
    put(api, "2026-12-06", [])

    after = delete(api, "2026-12-05")

    assert after == {
        "today": TODAY,
        "last_day": LAST_DAY,
        "overrides": [{"date": "2026-12-06", "windows": []}],
    }
    assert api.get(OVERRIDES).json() == after
    assert sorted(stored(engine)) == [date(2026, 12, 6)]


def test_giving_a_day_back_twice_in_a_row_answers_the_same_and_writes_nothing_the_second_time(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, "2026-12-05", TWO)
    put(api, "2026-12-06", TWO)

    first = delete(api, "2026-12-05")
    before = every_table(engine)
    second = delete(api, "2026-12-05")

    assert first == second
    assert every_table(engine) == before


@pytest.mark.parametrize("day", [TODAY, "2026-12-07", LAST_DAY, "2027-12-02", "2030-01-01"])
def test_a_day_without_an_override_given_back_changes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine, day: str
) -> None:
    put(api, "2026-12-05", TWO)
    before = every_table(engine)

    after = delete(api, day)

    assert after["overrides"] == [{"date": "2026-12-05", "windows": TWO}]
    assert every_table(engine) == before


def test_giving_a_day_back_today_is_allowed(api: TestClient, athlete: Athlete) -> None:
    put(api, TODAY, TWO)

    assert delete(api, TODAY)["overrides"] == []


def test_a_day_that_has_passed_cannot_be_given_back_even_without_an_override(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    assert refusal(api.delete(f"{OVERRIDES}/2026-11-30")) == (422, PASSED)
    assert rows(engine) == []


def test_giving_a_day_back_removes_that_row_and_no_other(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        other = Athlete(name="Other Athlete", intervals_athlete_id="i0002")
        session.add(other)
        session.flush()
        # The other athlete's override of the same day, and a window of each template.
        session.add(
            AvailabilityOverride(athlete_id=other.id, local_date=date(2026, 12, 5), windows=[])
        )
        for whose in (athlete.id, other.id):
            session.add(
                AvailabilityWindow(
                    athlete_id=whose,
                    weekday="sat",
                    start_time=time(6, 0),
                    end_time=time(7, 0),
                    sports=None,
                )
            )
    put(api, "2026-12-05", TWO)
    put(api, "2026-12-06", [])
    put(api, "2026-12-12", TWO)
    before = every_table(engine)

    delete(api, "2026-12-05")

    after = every_table(engine)
    gone = [
        row for row in before["availability_override"] if row not in after["availability_override"]
    ]
    assert len(gone) == 1
    with Session(engine) as session:
        left = session.execute(
            select(AvailabilityOverride.athlete_id, AvailabilityOverride.local_date)
        ).all()
    assert sorted(left, key=repr) == sorted(
        [
            (other.id, date(2026, 12, 5)),
            (athlete.id, date(2026, 12, 6)),
            (athlete.id, date(2026, 12, 12)),
        ],
        key=repr,
    )
    assert {name: rows for name, rows in after.items() if name != "availability_override"} == {
        name: rows for name, rows in before.items() if name != "availability_override"
    }
