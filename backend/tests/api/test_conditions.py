"""A workout's conditions: the field of its detail, and the route that keeps the athlete's word
on them (spec 4.1 and 16).

Every activity and value here is made up. It is noon on Tuesday 1 December 2026 where the
athletes live, in São Paulo, three hours behind UTC.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete.activity_load import rebuild_activity_loads
from app.athlete.compute import MODEL_VERSION
from app.athlete.conditions import SET_ASIDE, TEMPERATURE_OUT_OF_RANGE
from app.athlete.daily import rebuild_daily_load
from app.db.locks import wait_for_lock
from app.db.models import Activity, ActivityCheckIn, ActivityConditions, Athlete, DailyLoad
from tests.accounts import TwoAccounts
from tests.api.test_check_in import NOT_FOUND, NOW, add, add_two_copies
from tests.api.test_matched import statements
from tests.api.unbound import unbind

pytestmark = pytest.mark.db

LATER = NOW + timedelta(hours=2)

NOT_MARKED = {"marked": False, "by": None, "removed": False}
BY_HAND = {"marked": True, "by": "hand", "removed": False}
BY_CHECK_IN = {"marked": True, "by": "check_in", "removed": False}
BY_NUMBER = {"marked": True, "by": "number", "removed": False}
REMOVED = {"marked": False, "by": None, "removed": True}
NOTHING_SAID = {"hot": None, "at_altitude": None, "temperature_c": None}

# A word with every part of it.
A_WORD = {"hot": True, "at_altitude": False, "temperature_c": 31}

Row = tuple[bool | None, bool | None, int | None, datetime]


@pytest.fixture(autouse=True)
def noon(two: TwoAccounts) -> None:
    two.app.state.clock = lambda: NOW


def url(activity_id: uuid.UUID) -> str:
    return f"/api/v1/activities/{activity_id}/conditions"


def read(client: TestClient, activity_id: uuid.UUID) -> dict[str, Any]:
    answer = client.get(f"/api/v1/activities/{activity_id}")
    assert answer.status_code == 200, answer.text
    shown: dict[str, Any] = answer.json()["conditions"]
    return shown


def save(client: TestClient, activity_id: uuid.UUID, body: dict[str, Any]) -> dict[str, Any]:
    answer = client.put(url(activity_id), json=body)
    assert answer.status_code == 200, answer.text
    kept: dict[str, Any] = answer.json()
    return kept


def said_of(two: TwoAccounts, activity_id: uuid.UUID, temperature: int, at: datetime = NOW) -> None:
    """A row as an earlier write left it."""
    with Session(two.engine) as session, session.begin():
        session.add(
            ActivityConditions(activity_id=activity_id, temperature_c=temperature, said_at=at)
        )


def check_in(two: TwoAccounts, activity_id: uuid.UUID, *reasons: str) -> None:
    with Session(two.engine) as session, session.begin():
        session.add(
            ActivityCheckIn(
                activity_id=activity_id, feel="poor", reasons=list(reasons), answered_at=NOW
            )
        )


def rows(two: TwoAccounts) -> dict[uuid.UUID, Row]:
    with Session(two.engine) as session:
        return {
            row.activity_id: (
                row.hot,
                row.at_altitude,
                row.temperature_c,
                row.said_at.astimezone(UTC),
            )
            for row in session.scalars(select(ActivityConditions))
        }


# --- what is shown ----------------------------------------------------------------------------


def test_an_activity_with_nothing_stored_shows_nothing(two: TwoAccounts) -> None:
    assert read(two.owner, add(two)) == {
        "temperature_c": None,
        "temperature_source": None,
        "altitude_m": None,
        "hot": NOT_MARKED,
        "at_altitude": NOT_MARKED,
        "said": NOTHING_SAID,
    }


def test_the_stored_numbers_are_shown_whole_with_whose_they_are(two: TwoAccounts) -> None:
    ride = add(
        two, average_temp=27.5, average_weather_temp=-2.5, average_altitude=812.4, indoor=False
    )
    device_alone = add(two, average_temp=27.5, average_altitude=811.5)

    shown = read(two.owner, ride)
    assert (shown["temperature_c"], shown["temperature_source"]) == (-2, "weather")
    assert shown["altitude_m"] == 812
    shown = read(two.owner, device_alone)
    assert (shown["temperature_c"], shown["temperature_source"]) == (28, "device")
    assert shown["altitude_m"] == 812


def test_indoors_neither_the_weather_nor_the_altitude_is_shown(two: TwoAccounts) -> None:
    ride = add(two, average_weather_temp=19.0, average_altitude=140.0, indoor=True)

    shown = read(two.owner, ride)

    assert (shown["temperature_c"], shown["altitude_m"]) == (None, None)


def test_heat_among_the_reasons_of_the_check_in_marks_it_hot(two: TwoAccounts) -> None:
    hot, tired = add(two), add(two)
    check_in(two, hot, "tired", "heat")
    check_in(two, tired, "tired")

    assert (read(two.owner, hot)["hot"], read(two.owner, tired)["hot"]) == (BY_CHECK_IN, NOT_MARKED)
    # The hand wins, and taking it back leaves the check-in's.
    assert save(two.owner, hot, {"hot": False})["hot"] == REMOVED
    assert save(two.owner, hot, {"hot": True})["hot"] == BY_HAND
    assert save(two.owner, hot, {"hot": None})["hot"] == BY_CHECK_IN


def set_lines(two: TwoAccounts, athlete_id: uuid.UUID, hot: int, altitude: int) -> None:
    with Session(two.engine) as session, session.begin():
        athlete = session.get_one(Athlete, athlete_id)
        athlete.hot_from_c, athlete.altitude_from_m = hot, altitude


def test_the_athletes_numbers_mark_a_workout(two: TwoAccounts) -> None:
    measured: dict[str, Any] = {"average_temp": 30.0, "average_altitude": 2000.0}
    ride = add(two, type="Ride", indoor=False, **measured)
    swim = add(two, sport="swim", type="OpenWaterSwim", **measured)
    trainer = add(two, indoor=True, **measured)
    theirs = add(two, athlete_id=two.second_id, **measured)
    set_lines(two, two.owner_id, 30, 2000)

    def marks(shown: dict[str, Any]) -> tuple[Any, Any]:
        return shown["hot"], shown["at_altitude"]

    assert marks(read(two.owner, ride)) == (BY_NUMBER, BY_NUMBER)
    assert marks(read(two.owner, swim)) == (NOT_MARKED, BY_NUMBER)
    assert marks(read(two.owner, trainer)) == (NOT_MARKED, NOT_MARKED)
    # Another athlete's numbers mark nothing of this one's.
    assert marks(read(two.second, theirs)) == (NOT_MARKED, NOT_MARKED)
    # The write answers by them too: the hand wins, and a typed temperature is the one shown.
    assert marks(save(two.owner, ride, {"hot": False, "at_altitude": False})) == (REMOVED, REMOVED)
    assert marks(save(two.owner, ride, {"temperature_c": 29})) == (NOT_MARKED, BY_NUMBER)
    check_in(two, ride, "heat")
    assert read(two.owner, ride)["hot"] == BY_CHECK_IN


def test_no_number_marks_a_copy_set_aside(two: TwoAccounts) -> None:
    group = uuid.uuid7()
    add(two, dedup_group_id=group)
    copy = add(
        two, dedup_group_id=group, is_canonical=False, average_temp=35.0, average_altitude=2500.0
    )
    set_lines(two, two.owner_id, 20, 1000)

    shown = read(two.owner, copy)

    assert (shown["hot"], shown["at_altitude"]) == (NOT_MARKED, NOT_MARKED)
    assert (shown["temperature_c"], shown["altitude_m"]) == (35, 2500)


# --- what is said -----------------------------------------------------------------------------


def test_what_is_said_is_kept_and_read_back(two: TwoAccounts) -> None:
    ride = add(two, average_temp=27.0, average_altitude=812.0)

    kept = save(two.owner, ride, A_WORD)

    assert kept == {
        "temperature_c": 31,
        "temperature_source": "typed",
        "altitude_m": 812,
        "hot": BY_HAND,
        "at_altitude": NOT_MARKED,
        "said": A_WORD,
    }
    assert read(two.owner, ride) == kept
    assert rows(two) == {ride: (True, False, 31, NOW)}


@pytest.mark.parametrize("typed", [-40, 0, 24.0, 60])
def test_a_whole_number_within_the_bounds_is_kept(two: TwoAccounts, typed: float) -> None:
    kept = save(two.owner, add(two), {"temperature_c": typed})

    assert (kept["temperature_c"], kept["said"]["temperature_c"]) == (typed, typed)


def test_the_same_thing_twice_is_written_once(two: TwoAccounts) -> None:
    ride = add(two)
    first = save(two.owner, ride, A_WORD)
    two.app.state.clock = lambda: LATER

    assert save(two.owner, ride, A_WORD) == first
    assert rows(two) == {ride: (True, False, 31, NOW)}


@pytest.mark.parametrize(
    "changed",
    [
        {"hot": False, "at_altitude": False, "temperature_c": 31},
        {"hot": True, "at_altitude": True, "temperature_c": 31},
        {"hot": True, "at_altitude": False, "temperature_c": 30},
        {"hot": None, "at_altitude": False, "temperature_c": None},
    ],
)
def test_a_changed_word_replaces_the_whole_of_it(two: TwoAccounts, changed: dict[str, Any]) -> None:
    ride = add(two)
    save(two.owner, ride, A_WORD)
    two.app.state.clock = lambda: LATER

    assert save(two.owner, ride, changed)["said"] == changed
    assert rows(two) == {ride: (*changed.values(), LATER)}


@pytest.mark.parametrize("nothing", [{}, NOTHING_SAID])
def test_nothing_said_keeps_no_row(two: TwoAccounts, nothing: dict[str, Any]) -> None:
    ride = add(two)
    before = read(two.owner, ride)
    assert save(two.owner, ride, nothing) == before
    assert rows(two) == {}

    save(two.owner, ride, A_WORD)
    for _ in range(2):
        assert save(two.owner, ride, nothing) == before
        assert rows(two) == {}


def test_a_running_sync_stops_nothing(two: TwoAccounts) -> None:
    ride = add(two)
    with two.engine.connect() as other:
        wait_for_lock(other, "intervals-sync", two.owner_id)
        save(two.owner, ride, A_WORD)
    assert set(rows(two)) == {ride}


def test_a_mark_changes_no_number_of_the_training(two: TwoAccounts) -> None:
    ride = add(
        two,
        moving_seconds=3600,
        measured_power=True,
        normalized_watts=200.0,
        intervals_ftp=250,
        intervals_load=61,
        model_version=MODEL_VERSION,
        average_temp=33.0,
    )
    add(two, sport="run", type="Run", intervals_load=40, moving_seconds=1800)
    rebuild_activity_loads(two.engine, two.owner_id)
    rebuild_daily_load(two.engine, two.owner_id, now=NOW)

    def numbers() -> tuple[list[tuple[Any, ...]], list[tuple[Any, ...]]]:
        """Every column of every activity and of every day, the time it was written included."""
        with two.engine.connect() as connection:
            activities = connection.execute(select(Activity.__table__).order_by(Activity.id))
            days = connection.execute(select(DailyLoad.__table__).order_by(DailyLoad.id))
            return [tuple(row) for row in activities], [tuple(row) for row in days]

    before = numbers()
    with Session(two.engine) as session:
        # A load of ours stands: an hour at 0.8 of the FTP.
        assert session.get_one(Activity, ride).load == pytest.approx(64)
    assert before[1]

    save(two.owner, ride, {"hot": True, "at_altitude": True, "temperature_c": 38})
    assert numbers() == before
    # And a rebuild afterwards finds nothing to change either.
    rebuild_activity_loads(two.engine, two.owner_id)
    rebuild_daily_load(two.engine, two.owner_id, now=NOW)
    assert numbers() == before


# --- the copies of one workout ----------------------------------------------------------------


def test_a_copy_set_aside_takes_no_mark_and_shows_its_stored_numbers_alone(
    two: TwoAccounts,
) -> None:
    group = uuid.uuid7()
    counting = add(two, dedup_group_id=group)
    copy = add(
        two, dedup_group_id=group, is_canonical=False, average_temp=26.0, average_altitude=700.0
    )
    said_of(two, copy, 20)
    check_in(two, copy, "heat")
    before = rows(two)

    assert read(two.owner, copy) == {
        "temperature_c": 26,
        "temperature_source": "device",
        "altitude_m": 700,
        "hot": NOT_MARKED,
        "at_altitude": NOT_MARKED,
        "said": NOTHING_SAID,
    }
    # Said before the temperature is judged.
    for body in (A_WORD, {}, {"temperature_c": 24.5}):
        refused = two.owner.put(url(copy), json=body)
        assert (refused.status_code, refused.json()) == (
            409,
            {"detail": SET_ASIDE.removesuffix(".")},
        )
    assert rows(two) == before
    # The one that counts holds both, and shows its own stored numbers.
    shown = read(two.owner, counting)
    assert (shown["temperature_c"], shown["temperature_source"]) == (20, "typed")
    assert (shown["altitude_m"], shown["hot"]) == (None, BY_CHECK_IN)


def test_the_recording_that_counts_reads_the_newest_word_of_its_copies(two: TwoAccounts) -> None:
    group = uuid.uuid7()
    counting = add(two, dedup_group_id=group)
    older, newer, gone = (
        add(two, dedup_group_id=group, is_canonical=False, deleted_at=deleted_at)
        for deleted_at in (None, None, NOW)
    )
    said_of(two, older, 21, NOW - timedelta(hours=5))
    said_of(two, newer, 22, NOW - timedelta(hours=4))
    said_of(two, gone, 23, NOW - timedelta(hours=3))

    assert read(two.owner, counting)["temperature_c"] == 22


def test_a_write_leaves_the_workout_one_word_or_none(two: TwoAccounts) -> None:
    counting, copy = add_two_copies(two)
    another = add(two)
    said_of(two, copy, 21)
    said_of(two, another, 25)

    save(two.owner, counting, A_WORD)
    assert set(rows(two)) == {counting, another}

    said_of(two, copy, 21)
    assert save(two.owner, counting, {})["said"] == NOTHING_SAID
    assert set(rows(two)) == {another}


# --- what is refused --------------------------------------------------------------------------


@pytest.mark.parametrize("typed", ["-41", "61", "24.5", "-0.5", "1e999", "NaN", "9" * 40])
def test_a_temperature_that_cannot_be_is_refused_and_leaves_what_was_there(
    two: TwoAccounts, typed: str
) -> None:
    ride = add(two)
    save(two.owner, ride, A_WORD)

    refused = two.owner.put(
        url(ride),
        content=f'{{"hot": false, "temperature_c": {typed}}}',
        headers={"Content-Type": "application/json"},
    )

    assert (refused.status_code, refused.json()) == (422, {"detail": TEMPERATURE_OUT_OF_RANGE})
    assert rows(two) == {ride: (True, False, 31, NOW)}


@pytest.mark.parametrize(
    "body",
    [
        {"temperature_c": "24"},
        {"temperature_c": True},
        {"hot": 1},
        {"at_altitude": "yes"},
        {"hot": True, "cold": True},
    ],
)
def test_what_the_form_never_sends_is_refused(two: TwoAccounts, body: dict[str, Any]) -> None:
    assert two.owner.put(url(add(two)), json=body).status_code == 422
    assert rows(two) == {}


def test_a_refusal_is_worded_as_it_leaves(two: TwoAccounts) -> None:
    counting, copy = add_two_copies(two)
    portuguese = {"Accept-Language": "pt"}

    aside = two.owner.put(url(copy), json=A_WORD, headers=portuguese).json()
    assert aside["detail"] == "Este registro foi deixado de lado. Marque o que conta"
    refused = two.owner.put(url(counting), json={"temperature_c": 61}, headers=portuguese).json()
    assert refused["detail"] == "Uma temperatura é um número inteiro de -40 a 60"


def test_the_route_needs_a_login(two: TwoAccounts) -> None:
    ride = add(two)

    assert TestClient(two.app).put(url(ride), json=A_WORD).status_code == 401
    assert rows(two) == {}


# --- whose, and what is gone ------------------------------------------------------------------


def not_found(client: TestClient, activity_id: uuid.UUID) -> None:
    # Before anything of what was said is judged.
    for body in (A_WORD, {}, {"temperature_c": 61}):
        answer = client.put(url(activity_id), json=body)
        assert (answer.status_code, answer.json()) == (404, NOT_FOUND)


def test_an_activity_never_stored_or_marked_deleted_is_not_found(two: TwoAccounts) -> None:
    gone = add(two, deleted_at=NOW)
    said_of(two, gone, 21)
    before = rows(two)

    not_found(two.owner, uuid.uuid7())
    not_found(two.owner, gone)
    not_found(two.owner, add(two, deleted_at=NOW, is_canonical=False))

    assert rows(two) == before


@pytest.mark.parametrize("bound", [True, False], ids=["with an athlete", "with none"])
def test_another_accounts_activity_is_not_found_and_not_changed(
    two: TwoAccounts, bound: bool
) -> None:
    said, unsaid = add(two), add(two)
    _, copy = add_two_copies(two)
    save(two.owner, said, A_WORD)
    before = rows(two)
    if not bound:
        unbind(two)

    for activity_id in (said, unsaid, copy):
        not_found(two.second, activity_id)

    assert rows(two) == before


def test_each_account_marks_its_own(two: TwoAccounts) -> None:
    mine, theirs = add(two), add(two, athlete_id=two.second_id)

    save(two.owner, mine, {"temperature_c": 20})
    save(two.second, theirs, {"temperature_c": 30})

    assert read(two.owner, mine)["temperature_c"] == 20
    assert read(two.second, theirs)["temperature_c"] == 30


def test_an_erased_upload_takes_what_was_said_with_it(two: TwoAccounts) -> None:
    upload = add(two, origin="file", origin_id="made-up", intervals_id=None)
    other = add(two, at="18:00")
    save(two.owner, upload, A_WORD)
    save(two.owner, other, A_WORD)

    assert two.owner.delete(f"/api/v1/activities/{upload}").status_code == 204

    assert set(rows(two)) == {other}


# --- the statements ---------------------------------------------------------------------------


def test_the_detail_reads_what_was_said_in_one_statement_and_of_a_copy_in_none(
    two: TwoAccounts,
) -> None:
    counting, copy = add_two_copies(two)

    def of_the_marks(activity_id: uuid.UUID) -> tuple[int, int]:
        with statements(two.app.state.engine) as heard:
            read(two.owner, activity_id)
        assert all(one.lstrip().upper().startswith("SELECT") for one in heard)
        said, answers = (
            [one for one in heard if table in one]
            for table in ("activity_conditions", "activity_check_in")
        )
        return len(said), len(answers)

    assert of_the_marks(counting) == (1, 1)
    assert of_the_marks(copy) == (0, 0)


def test_a_write_touches_only_its_own_row(two: TwoAccounts) -> None:
    counting, _ = add_two_copies(two)

    def written(body: dict[str, Any]) -> list[str]:
        with statements(two.app.state.engine) as heard:
            save(two.owner, counting, body)
        verbs = [one.split(maxsplit=1)[0].upper() for one in heard]
        return [verb for verb in verbs if verb != "SELECT"]

    # The delete is of what was said of another recording of the workout.
    assert written(A_WORD) == ["INSERT", "DELETE"]
    assert written(A_WORD) == ["DELETE"]
    assert written({"hot": False}) == ["UPDATE", "DELETE"]
    assert written({}) == ["DELETE", "DELETE"]
