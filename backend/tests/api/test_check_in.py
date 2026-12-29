"""How a workout went: its three routes and the Calendar's word on it (spec 4.1 and 16).

Every activity, session and answer here is made up. It is noon on Tuesday 1 December 2026
where the athletes live, in São Paulo, three hours behind UTC.
"""

import itertools
import logging
import time as clock
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select, text
from sqlalchemy.orm import Session

from app.adaptation.weekly import EFFORT_SENTENCE
from app.api.check_in import CheckIn
from app.athlete.check_in import (
    CARBS_OUT_OF_RANGE,
    EFFORT_OUT_OF_RANGE,
    FEELS,
    GUT_OUT_OF_RANGE,
    KEPT,
    NOTHING_ANSWERED,
    REASONS,
)
from app.athlete.check_in import SET_ASIDE as SET_ASIDE_SENTENCE
from app.athlete.inputs import set_planning
from app.db.locks import wait_for_lock
from app.db.models import Activity, ActivityCheckIn, ActivityStream, Athlete, PlannedSession
from app.ingestion.encoding import encode_samples
from app.planner.model import Reason
from tests.accounts import TwoAccounts
from tests.api.made_up_plans import Made, edited, ftp_step, store_plan
from tests.api.test_matched import MON, THRESHOLDS, Week, one_step, statements
from tests.api.unbound import unbind
from tests.planner.test_store import a_stored_week
from tests.planner.test_store_doubles import threshold

pytestmark = pytest.mark.db

NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
LATER = NOW + timedelta(hours=2)
TODAY = date(2026, 12, 1)

NOT_FOUND = {"detail": "No such activity. It may be gone from Intervals.icu"}
SET_ASIDE = {"detail": "This recording is set aside. Answer on the one that counts"}

# An answer with every part of how it went, and what it is stored as.
AN_ANSWER = {"rating": {"effort": 8, "feel": "poor", "reasons": ["heat", "tired", "heat"]}}
AS_STORED = {"effort": 8, "feel": "poor", "reasons": ["tired", "heat"]}

# What was taken, and nothing on how it went.
TAKEN = {"fuel": {"carbs_g": 90, "gut": 3}}

KEPT_PT = "Guardado com este treino. Não muda nada no seu plano."

_numbers = itertools.count(700001)


@pytest.fixture(autouse=True)
def noon(two: TwoAccounts) -> None:
    two.app.state.clock = lambda: NOW


def add(
    two: TwoAccounts,
    day: date = TODAY,
    *,
    athlete_id: uuid.UUID | None = None,
    at: str = "10:00",
    **values: Any,
) -> uuid.UUID:
    """An activity of the owner's on `day`, started at `at` in UTC."""
    values.setdefault("intervals_id", f"i{next(_numbers)}")
    values.setdefault("sport", "bike")
    values.setdefault("type", "VirtualRide")
    with Session(two.engine) as session, session.begin():
        activity = Activity(
            athlete_id=athlete_id or two.owner_id,
            start_time=datetime.combine(day, time.fromisoformat(at), tzinfo=UTC),
            local_date=day,
            raw={},
            **values,
        )
        session.add(activity)
        session.flush()
        return activity.id


def add_two_copies(two: TwoAccounts, day: date = TODAY) -> tuple[uuid.UUID, uuid.UUID]:
    """Two recordings of one workout: the one that counts, then the one set aside."""
    group = uuid.uuid7()
    return (
        add(two, day, dedup_group_id=group),
        add(two, day, dedup_group_id=group, is_canonical=False, at="10:01"),
    )


def said_of(two: TwoAccounts, activity_id: uuid.UUID, effort: int, at: datetime = NOW) -> None:
    """A row as an earlier answer left it."""
    with Session(two.engine) as session, session.begin():
        session.add(ActivityCheckIn(activity_id=activity_id, effort=effort, answered_at=at))


def rows(two: TwoAccounts) -> dict[uuid.UUID, tuple[int | None, str | None, list[str], datetime]]:
    with Session(two.engine) as session:
        return {
            row.activity_id: (row.effort, row.feel, row.reasons, row.answered_at.astimezone(UTC))
            for row in session.scalars(select(ActivityCheckIn))
        }


def taken_rows(two: TwoAccounts) -> dict[uuid.UUID, tuple[int | None, int | None]]:
    with Session(two.engine) as session:
        return {
            row.activity_id: (row.carbs_g, row.gut)
            for row in session.scalars(select(ActivityCheckIn))
        }


def took(two: TwoAccounts, activity_id: uuid.UUID, carbs_g: int, at: datetime = NOW) -> None:
    """A row of what was taken alone, as an earlier save left it."""
    with Session(two.engine) as session, session.begin():
        session.add(ActivityCheckIn(activity_id=activity_id, carbs_g=carbs_g, answered_at=at))


def url(activity_id: uuid.UUID) -> str:
    return f"/api/v1/activities/{activity_id}/check-in"


def read(client: TestClient, activity_id: uuid.UUID) -> dict[str, Any]:
    answer = client.get(url(activity_id))
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def save(client: TestClient, activity_id: uuid.UUID, body: dict[str, Any]) -> dict[str, Any]:
    answer = client.put(url(activity_id), json=body)
    assert answer.status_code == 200, answer.text
    said: dict[str, Any] = answer.json()
    return said


# --- reading, saving and removing -------------------------------------------------------------


def test_a_recent_ride_is_asked_about_with_what_the_form_offers(two: TwoAccounts) -> None:
    assert read(two.owner, add(two)) == {
        "state": "asked",
        "not_asked": None,
        "groups": ["rating", "fuel"],
        "rating": {
            "effort_min": 1,
            "effort_max": 10,
            "feels": list(FEELS),
            "reasons": list(REASONS),
            "reason_after": ["poor", "weak"],
            "reason_at_once": False,
            "answer": None,
        },
        "fuel": {
            "carbs_min": 0,
            "carbs_max": 2000,
            "gut_min": 0,
            "gut_max": 10,
            "answer": None,
            "taken_g_per_hour": None,
            "target": None,
        },
        "answered_at": None,
        "changes": None,
    }


def test_an_answer_is_kept_and_read_back(two: TwoAccounts) -> None:
    ride = add(two)

    kept = save(two.owner, ride, AN_ANSWER)

    assert kept["state"] == "given"
    assert kept["rating"]["answer"] == AS_STORED
    assert kept["answered_at"] == "2026-12-01T15:00:00Z"
    assert kept["changes"] == KEPT
    assert read(two.owner, ride) == kept
    assert rows(two) == {ride: (8, "poor", ["tired", "heat"], NOW)}


@pytest.mark.parametrize("body", [{"rating": {"effort": 3}}, {"rating": {"feel": "strong"}}])
def test_one_of_the_two_is_an_answer(two: TwoAccounts, body: dict[str, Any]) -> None:
    kept = save(two.owner, add(two), body)

    assert (
        kept["rating"]["answer"] == {"effort": None, "feel": None, "reasons": []} | body["rating"]
    )


def test_an_old_workout_of_another_sport_takes_an_answer_too(two: TwoAccounts) -> None:
    yoga = add(two, date(2025, 3, 4), sport="other", type="Yoga")

    assert read(two.owner, yoga)["state"] == "none"
    assert save(two.owner, yoga, AN_ANSWER)["state"] == "given"


def test_the_same_answer_twice_writes_nothing(two: TwoAccounts) -> None:
    ride = add(two)
    first = save(two.owner, ride, AN_ANSWER)
    two.app.state.clock = lambda: LATER

    assert save(two.owner, ride, AN_ANSWER) == first
    assert rows(two)[ride][-1] == NOW


@pytest.mark.parametrize(
    "changed",
    [
        {"effort": 7, "feel": "poor", "reasons": ["tired", "heat"]},
        {"effort": 8, "feel": "weak", "reasons": ["tired", "heat"]},
        {"effort": 8, "feel": "poor", "reasons": ["tired"]},
        {"effort": 8, "feel": None, "reasons": []},
    ],
)
def test_a_changed_answer_replaces_it_whole(two: TwoAccounts, changed: dict[str, Any]) -> None:
    ride = add(two)
    save(two.owner, ride, AN_ANSWER)
    two.app.state.clock = lambda: LATER

    said = save(two.owner, ride, {"rating": changed})

    assert said["rating"]["answer"] == changed
    assert said["answered_at"] == "2026-12-01T17:00:00Z"
    assert len(rows(two)) == 1


@pytest.mark.parametrize(("days_ago", "state"), [(0, "asked"), (6, "asked"), (7, "none")])
def test_a_removed_answer_is_gone_and_removing_it_again_is_the_same(
    two: TwoAccounts, days_ago: int, state: str
) -> None:
    ride = add(two, TODAY - timedelta(days=days_ago))
    before = read(two.owner, ride)
    save(two.owner, ride, AN_ANSWER)

    for _ in range(2):
        removed = two.owner.delete(url(ride))
        assert removed.status_code == 200
        assert removed.json() == before
        assert rows(two) == {}
    assert before["state"] == state
    assert read(two.owner, ride) == before


def test_the_day_is_the_athletes_and_not_the_servers(two: TwoAccounts) -> None:
    """At 01:00 UTC on the 8th it is still the 7th in São Paulo, six days after the 1st."""
    ride = add(two)

    two.app.state.clock = lambda: datetime(2026, 12, 8, 1, 0, tzinfo=UTC)
    assert read(two.owner, ride)["state"] == "asked"
    two.app.state.clock = lambda: datetime(2026, 12, 8, 4, 0, tzinfo=UTC)
    assert read(two.owner, ride)["state"] == "none"


def test_a_running_sync_stops_no_answer(two: TwoAccounts) -> None:
    ride = add(two)
    with two.engine.connect() as other:
        wait_for_lock(other, "intervals-sync", two.owner_id)
        save(two.owner, ride, AN_ANSWER)
        assert two.owner.delete(url(ride)).status_code == 200


# --- the copies of one workout ----------------------------------------------------------------


def test_a_copy_set_aside_takes_no_answer(two: TwoAccounts) -> None:
    _, copy = add_two_copies(two)
    said_of(two, copy, 4)
    before = rows(two)

    page = read(two.owner, copy)
    assert page["state"] == "set_aside"
    assert page["not_asked"] == SET_ASIDE_SENTENCE == f"{SET_ASIDE['detail']}."
    assert (page["rating"]["answer"], page["answered_at"], page["changes"]) == (None, None, None)

    for refused in (two.owner.put(url(copy), json=AN_ANSWER), two.owner.delete(url(copy))):
        assert (refused.status_code, refused.json()) == (409, SET_ASIDE)
    # Said before anything of the answer is judged.
    for body in ({}, {"rating": {"effort": 11}}):
        assert two.owner.put(url(copy), json=body).json() == SET_ASIDE
    assert rows(two) == before


def test_the_recording_that_counts_reads_the_newest_answer_of_its_copies(two: TwoAccounts) -> None:
    group = uuid.uuid7()
    counting = add(two, dedup_group_id=group)
    older, newer, gone = (
        add(two, dedup_group_id=group, is_canonical=False, deleted_at=deleted_at)
        for deleted_at in (None, None, NOW)
    )
    said_of(two, older, 3, NOW - timedelta(hours=5))
    said_of(two, newer, 6, NOW - timedelta(hours=4))
    said_of(two, gone, 9, NOW - timedelta(hours=3))

    page = read(two.owner, counting)

    assert (page["state"], page["rating"]["answer"]["effort"]) == ("given", 6)
    assert page["answered_at"] == "2026-12-01T11:00:00Z"


def test_a_write_leaves_the_workout_one_answer_or_none(two: TwoAccounts) -> None:
    counting, copy = add_two_copies(two)
    another = add(two)
    said_of(two, copy, 4)
    said_of(two, another, 5)

    save(two.owner, counting, AN_ANSWER)
    assert set(rows(two)) == {counting, another}

    said_of(two, copy, 4)
    removed = two.owner.delete(url(counting)).json()
    assert (removed["state"], removed["rating"]["answer"]) == ("asked", None)
    assert set(rows(two)) == {another}


# --- what was taken ---------------------------------------------------------------------------


def test_what_was_taken_is_kept_beside_how_it_went(two: TwoAccounts) -> None:
    ride = add(two, moving_seconds=5400, elapsed_seconds=7200)

    kept = save(two.owner, ride, AN_ANSWER | TAKEN)

    assert (kept["state"], kept["changes"]) == ("given", KEPT)
    assert kept["rating"]["answer"] == AS_STORED
    assert kept["fuel"] == {
        "carbs_min": 0,
        "carbs_max": 2000,
        "gut_min": 0,
        "gut_max": 10,
        "answer": {"carbs_g": 90, "gut": 3},
        # 90 g over the hour and a half it moved, not the two hours it took.
        "taken_g_per_hour": 60,
        "target": None,
    }
    assert read(two.owner, ride) == kept
    assert rows(two) == {ride: (8, "poor", ["tired", "heat"], NOW)}
    assert taken_rows(two) == {ride: (90, 3)}


@pytest.mark.parametrize(
    ("fuel", "an_hour"),
    [
        ({"carbs_g": 80}, 80),
        ({"gut": 4}, None),
        # Zero is an answer, of either.
        ({"carbs_g": 0}, 0),
        ({"gut": 0}, None),
        ({"carbs_g": 2000, "gut": 10}, 2000),
    ],
)
def test_what_was_taken_alone_is_kept_and_is_no_answer_to_how_it_went(
    two: TwoAccounts, fuel: dict[str, int], an_hour: int | None
) -> None:
    ride = add(two, moving_seconds=3600)
    before = read(two.owner, ride)

    kept = save(two.owner, ride, {"fuel": fuel})

    # All but the fuel is as with no row.
    assert kept | {"fuel": None} == before | {"fuel": None}
    assert (kept["state"], kept["answered_at"], kept["changes"]) == ("asked", None, None)
    assert kept["fuel"]["answer"] == {"carbs_g": None, "gut": None} | fuel
    assert kept["fuel"]["taken_g_per_hour"] == an_hour
    assert read(two.owner, ride) == kept
    assert cards(two.owner, TODAY, TODAY) == {ride: "asked"}


def test_reasons_sent_with_no_rating_are_dropped_and_the_fuel_is_kept(two: TwoAccounts) -> None:
    ride = add(two)
    body = TAKEN | {"rating": {"reasons": ["ill", "heat"]}}

    first = save(two.owner, ride, body)
    assert (first["state"], first["rating"]["answer"]) == ("asked", None)
    assert first["fuel"]["answer"] == TAKEN["fuel"]
    assert rows(two) == {ride: (None, None, [], NOW)}

    two.app.state.clock = lambda: LATER
    with statements(two.app.state.engine) as again:
        assert save(two.owner, ride, body) == first
    assert not [one for one in again if one.lstrip().upper().startswith(("INSERT", "UPDATE"))]
    assert rows(two) == {ride: (None, None, [], NOW)}


def test_whole_grams_sent_with_a_decimal_are_kept_whole(two: TwoAccounts) -> None:
    ride = add(two)

    answer = two.owner.put(
        url(ride),
        content='{"fuel": {"carbs_g": 50.0}}',
        headers={"Content-Type": "application/json"},
    )

    assert answer.status_code == 200, answer.text
    assert '"carbs_g":50,' in answer.text
    assert taken_rows(two) == {ride: (50, None)}


def test_grams_that_are_true_or_false_are_no_number(two: TwoAccounts) -> None:
    refused = two.owner.put(url(add(two)), json={"fuel": {"carbs_g": True}})

    assert refused.status_code == 422
    assert rows(two) == {}


@pytest.mark.parametrize("seconds", [None, 0])
def test_without_a_moving_time_there_is_no_rate(two: TwoAccounts, seconds: int | None) -> None:
    ride = add(two, moving_seconds=seconds, elapsed_seconds=3600)

    fuel = save(two.owner, ride, TAKEN)["fuel"]

    assert (fuel["answer"], fuel["taken_g_per_hour"]) == (TAKEN["fuel"], None)


def test_the_same_fuel_twice_writes_nothing_and_a_changed_one_is_written(two: TwoAccounts) -> None:
    ride = add(two)
    first = save(two.owner, ride, AN_ANSWER | TAKEN)
    two.app.state.clock = lambda: LATER

    assert save(two.owner, ride, AN_ANSWER | TAKEN) == first
    assert rows(two)[ride][-1] == NOW

    for fuel in ({"carbs_g": 91, "gut": 3}, {"carbs_g": 91, "gut": 4}):
        two.app.state.clock = lambda: NOW
        save(two.owner, ride, AN_ANSWER | TAKEN)
        two.app.state.clock = lambda: LATER
        assert save(two.owner, ride, AN_ANSWER | {"fuel": fuel})["fuel"]["answer"] == fuel
        assert rows(two)[ride][-1] == LATER


@pytest.mark.parametrize("absent", [{}, {"fuel": None}, {"fuel": {}}], ids=str)
def test_a_group_not_sent_is_none(two: TwoAccounts, absent: dict[str, Any]) -> None:
    ride = add(two)
    save(two.owner, ride, AN_ANSWER | TAKEN)

    assert save(two.owner, ride, AN_ANSWER | absent)["fuel"]["answer"] is None
    assert taken_rows(two) == {ride: (None, None)}

    save(two.owner, ride, AN_ANSWER | TAKEN)
    said = save(two.owner, ride, TAKEN)
    assert (said["state"], said["rating"]["answer"]) == ("asked", None)
    assert rows(two)[ride][:3] == (None, None, [])


def test_removing_what_was_taken_alone_leaves_nothing(two: TwoAccounts) -> None:
    ride = add(two)
    before = read(two.owner, ride)
    save(two.owner, ride, TAKEN)

    removed = two.owner.delete(url(ride))

    assert (removed.status_code, removed.json()) == (200, before)
    assert rows(two) == {}


@pytest.mark.parametrize(
    ("body", "sentence"),
    [
        ({"fuel": {"carbs_g": -1}}, CARBS_OUT_OF_RANGE),
        ({"fuel": {"carbs_g": 2001, "gut": 11}}, CARBS_OUT_OF_RANGE),
        ({"rating": {"effort": 5}, "fuel": {"carbs_g": 50.5}}, CARBS_OUT_OF_RANGE),
        ({"fuel": {"carbs_g": 60, "gut": 11}}, GUT_OUT_OF_RANGE),
        ({"rating": {"effort": 11}, "fuel": {"carbs_g": 2001}}, EFFORT_OUT_OF_RANGE),
    ],
)
def test_what_was_taken_out_of_its_bounds_is_refused_and_writes_nothing(
    two: TwoAccounts, body: dict[str, Any], sentence: str
) -> None:
    ride = add(two)
    save(two.owner, ride, AN_ANSWER | TAKEN)
    before = (rows(two), taken_rows(two))

    refused = two.owner.put(url(ride), json=body)

    assert (refused.status_code, refused.json()) == (422, {"detail": sentence})
    assert (rows(two), taken_rows(two)) == before


def test_what_was_taken_on_the_one_that_counts_hides_no_answer_of_a_copy(two: TwoAccounts) -> None:
    """Each logged on its own before the two were found to be one workout."""
    counting, copy = add_two_copies(two)
    said_of(two, copy, 6, NOW - timedelta(hours=4))
    took(two, counting, 70)

    page = read(two.owner, counting)

    assert (page["state"], page["rating"]["answer"]["effort"]) == ("given", 6)
    assert page["answered_at"] == "2026-12-01T11:00:00Z"
    assert page["fuel"]["answer"] == {"carbs_g": 70, "gut": None}
    assert cards(two.owner, TODAY, TODAY) == {counting: "given", copy: None}
    assert read(two.owner, copy)["fuel"]["answer"] is None

    # A write leaves the one row, with both.
    save(two.owner, counting, {"rating": {"effort": 6}, "fuel": {"carbs_g": 70}})
    assert taken_rows(two) == {counting: (70, None)}


def test_what_was_taken_on_a_copy_alone_makes_no_answer(two: TwoAccounts) -> None:
    counting, copy = add_two_copies(two)
    took(two, copy, 70)

    page = read(two.owner, counting)

    assert (page["state"], page["rating"]["answer"]) == ("asked", None)
    assert page["fuel"]["answer"] == {"carbs_g": 70, "gut": None}
    assert cards(two.owner, TODAY, TODAY) == {counting: "asked", copy: None}


def logged_then_found_a_copy(two: TwoAccounts) -> tuple[uuid.UUID, uuid.UUID]:
    """What was taken is logged on a recording, which is then set aside for another: the one
    that counts, then that copy."""
    counting, copy = add(two, moving_seconds=5400), add(two, moving_seconds=3600)
    save(two.owner, copy, TAKEN)
    group = uuid.uuid7()
    with Session(two.engine) as session, session.begin():
        for one in (counting, copy):
            session.get_one(Activity, one).dedup_group_id = group
        session.get_one(Activity, copy).is_canonical = False
    return counting, copy


def test_saving_what_the_read_gave_back_loses_nothing_of_a_copy(two: TwoAccounts) -> None:
    counting, _ = logged_then_found_a_copy(two)
    fuel = read(two.owner, counting)["fuel"]
    # Over the time of the one that counts.
    assert (fuel["answer"], fuel["taken_g_per_hour"]) == (TAKEN["fuel"], 60)

    save(two.owner, counting, AN_ANSWER | {"fuel": fuel["answer"]})

    assert rows(two) == {counting: (8, "poor", ["tired", "heat"], NOW)}
    assert taken_rows(two) == {counting: (90, 3)}


def test_a_rating_sent_alone_clears_what_was_taken_on_a_copy_too(two: TwoAccounts) -> None:
    counting, _ = logged_then_found_a_copy(two)

    assert save(two.owner, counting, AN_ANSWER)["fuel"]["answer"] is None
    assert taken_rows(two) == {counting: (None, None)}


def test_removing_removes_what_was_taken_on_a_copy_alone(two: TwoAccounts) -> None:
    counting, copy = logged_then_found_a_copy(two)
    assert two.owner.delete(url(copy)).status_code == 409
    assert taken_rows(two) == {copy: (90, 3)}

    removed = two.owner.delete(url(counting))

    assert (removed.status_code, removed.json()["fuel"]["answer"]) == (200, None)
    assert rows(two) == {}


def test_what_was_taken_is_each_accounts_own(two: TwoAccounts) -> None:
    mine, theirs = add(two), add(two, athlete_id=two.second_id)
    save(two.owner, mine, TAKEN)
    save(two.second, theirs, {"fuel": {"carbs_g": 45}})
    before = taken_rows(two)

    for answer in (
        two.second.get(url(mine)),
        two.second.put(url(mine), json={"fuel": {"carbs_g": 10}}),
        two.second.put(url(mine), json={"fuel": {"carbs_g": 2001}}),
        two.second.delete(url(mine)),
    ):
        assert (answer.status_code, answer.json()) == (404, NOT_FOUND)

    assert taken_rows(two) == before == {mine: (90, 3), theirs: (45, None)}
    assert read(two.second, theirs)["fuel"]["answer"] == {"carbs_g": 45, "gut": None}


# --- what was planned to be taken ---------------------------------------------------------------


def page_fuel(two: TwoAccounts, session_id: uuid.UUID) -> dict[str, Any]:
    answer = two.owner.get(f"/api/v1/plan/sessions/{session_id}")
    assert answer.status_code == 200, answer.text
    fuel: dict[str, Any] = answer.json()["fuel"]
    return fuel


def of_seconds(
    seconds: int, start: str, sport: str = "bike", category: str = "low", brick: int | None = None
) -> Made:
    """Tuesday's session of `seconds`, its load as long."""
    return Made(
        TUE,
        time.fromisoformat(start),
        "A made-up session",
        seconds / 60,
        one_step(sport, seconds),
        sport=sport,
        environment={"bike": "trainer", "run": "outdoor", "swim": "pool"}[sport],
        snapshot=THRESHOLDS,
        category=category,
        brick=brick,
    )


def a_tuesday(two: TwoAccounts, *sessions: Made) -> list[uuid.UUID]:
    made_at = datetime(2026, 11, 20, tzinfo=UTC)
    return store_plan(two.engine, two.owner_id, MON, sessions, made_at=made_at)


def test_the_target_is_the_paired_sessions_as_its_own_page_says_it(two: TwoAccounts) -> None:
    (planned,) = a_tuesday(two, of_seconds(3 * 3600, "07:00", category="high"))
    ride = add(two, TUE, moving_seconds=3 * 3600, intervals_load=180)
    another = add(two, TODAY, moving_seconds=3600)

    said = save(two.owner, ride, {"fuel": {"carbs_g": 200}})["fuel"]

    # 3 h x 60 = 180 g and 3 x 90 = 270 g; 200 g over 3 h is 66.7.
    target = said["target"]
    assert (target["kind"], target["low_g_per_hour"], target["high_g_per_hour"]) == (
        "range",
        60,
        90,
    )
    assert (target["low_g"], target["high_g"], said["taken_g_per_hour"]) == (180, 270, 67)
    assert target == page_fuel(two, planned)
    # The same with nothing logged, and none without a session.
    assert two.owner.delete(url(ride)).json()["fuel"]["target"] == target
    assert read(two.owner, another)["fuel"]["target"] is None


def test_the_target_of_a_bricks_leg_is_the_whole_bricks(two: TwoAccounts) -> None:
    """Half an hour of running takes nothing alone; after two hours of riding, 60 to 90 g an
    hour, as its own page says."""
    _, run = a_tuesday(
        two,
        of_seconds(2 * 3600, "07:00", brick=1),
        of_seconds(1800, "09:00", "run", brick=2),
    )
    done = add(two, TUE, sport="run", type="Run", moving_seconds=1800, intervals_load=30)

    target = read(two.owner, done)["fuel"]["target"]

    assert (target["kind"], target["low_g"], target["high_g"]) == ("range", 30, 45)
    assert target["by_brick"] is True
    assert target == page_fuel(two, run)


def test_a_paired_swim_says_that_nothing_is_taken_in_the_water(two: TwoAccounts) -> None:
    a_tuesday(two, of_seconds(3600, "07:00", "swim"))
    done = add(two, TUE, sport="swim", type="Swim", moving_seconds=3600, intervals_load=60)

    assert read(two.owner, done)["fuel"]["target"]["kind"] == "not_in_water"


def test_what_the_fuel_costs_to_read(two: TwoAccounts) -> None:
    """The moving time only with carbohydrate logged; the session paired only with a pair, and
    its brick's legs only for a leg."""
    alone = add(two, TODAY, moving_seconds=3600)
    a_tuesday(
        two,
        of_seconds(2 * 3600, "07:00", brick=1),
        of_seconds(1800, "09:00", "run", brick=2),
        of_seconds(1800, "18:00", "swim"),
    )
    run = add(two, TUE, sport="run", type="Run", moving_seconds=1800, intervals_load=30)
    swim = add(two, TUE, sport="swim", type="Swim", moving_seconds=1800, intervals_load=30)

    def heard(activity_id: uuid.UUID) -> list[str]:
        with statements(two.app.state.engine) as reading:
            read(two.owner, activity_id)
        assert all(one.lstrip().upper().startswith("SELECT") for one in reading)
        return reading

    heard(alone)
    nothing = len(heard(alone))
    save(two.owner, alone, {"fuel": {"gut": 2}})
    assert len(heard(alone)) == nothing
    save(two.owner, alone, TAKEN)
    assert len(heard(alone)) == nothing + 1
    assert len([one for one in heard(alone) if "activity_check_in" in one]) == 1
    # Alike but for the brick's legs.
    assert len(heard(run)) == len(heard(swim)) + 1
    # The session paired is read by its id for its title, and once more for its fuel.
    by_id = [one for one in heard(swim) if "WHERE planned_session.id = " in one]
    assert len(by_id) == 2


# --- what is refused --------------------------------------------------------------------------


@pytest.mark.parametrize("effort", [0, 11])
def test_an_effort_out_of_its_bounds_is_refused_and_writes_nothing(
    two: TwoAccounts, effort: int
) -> None:
    ride = add(two)

    refused = two.owner.put(url(ride), json={"rating": {"effort": effort, "feel": "good"}})

    assert (refused.status_code, refused.json()) == (422, {"detail": EFFORT_OUT_OF_RANGE})
    assert rows(two) == {}


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"rating": None, "fuel": None},
        {"rating": {}, "fuel": {}},
        {"fuel": {"carbs_g": None, "gut": None}},
        {"rating": {"reasons": ["ill"]}},
    ],
    ids=["no group", "null groups", "empty groups", "nothing taken", "reasons alone"],
)
def test_nothing_answered_is_refused_and_leaves_what_was_there(
    two: TwoAccounts, body: dict[str, Any]
) -> None:
    ride = add(two)
    save(two.owner, ride, AN_ANSWER)

    refused = two.owner.put(url(ride), json=body)

    assert (refused.status_code, refused.json()) == (422, {"detail": NOTHING_ANSWERED})
    assert rows(two) == {ride: (8, "poor", ["tired", "heat"], NOW)}


# Each holds a value no message of the framework's own has.
@pytest.mark.parametrize(
    ("body", "value"),
    [
        ({"rating": {"effort": 6.25}}, "6.25"),
        ({"rating": {"effort": "sixish"}}, "sixish"),
        ({"rating": {"feel": "dreadful"}}, "dreadful"),
        ({"rating": {"effort": 9, "reasons": ["a private one"]}}, "private"),
        ({"rating": {"effort": 6, "note": "a private one"}}, "private"),
        ({"rating": {"effort": 6}, "note": "a private one"}, "private"),
        ({"fuel": {"carbs_g": "61.25"}}, "61.25"),
        ({"fuel": {"carbs_g": "sixtyish"}}, "sixtyish"),
        ({"fuel": {"gut": 6.25}}, "6.25"),
        ({"fuel": {"gut": "sixish"}}, "sixish"),
        ({"fuel": {"gut": 6, "note": "a private one"}}, "private"),
    ],
)
def test_what_the_form_never_sends_is_refused_and_not_shown(
    two: TwoAccounts, body: dict[str, Any], value: str
) -> None:
    refused = two.owner.put(url(add(two)), json=body)

    assert refused.status_code == 422
    assert value not in refused.text
    # The framework's own list, without what was sent.
    (one,) = refused.json()["detail"]
    assert set(one) == {"type", "loc", "msg"}
    assert rows(two) == {}


def test_no_log_line_holds_an_answer(two: TwoAccounts, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    ride = add(two)

    save(two.owner, ride, AN_ANSWER)
    two.owner.put(url(ride), json={"rating": {"effort": 987654}})
    two.owner.put(url(ride), json={"rating": {"feel": "dreadful"}})
    two.owner.put(url(ride), json={"fuel": {"carbs_g": 876543}})
    two.owner.put(url(ride), json={"fuel": {"carbs_g": 654.321}})
    two.owner.put(url(ride), json={"fuel": {"gut": 765432}})
    two.owner.put(url(ride), json={"fuel": {"carbs_g": "sixtyish", "gut": "sixish"}})
    read(two.owner, ride)
    two.owner.delete(url(ride))

    refused = ("987654", "dreadful", "876543", "654.321", "765432", "sixtyish", "sixish")
    for told in ("poor", "tired", "heat", *refused):
        assert told not in caplog.text

    # Two amounts within their bounds are told of alike: no line holds either.
    def lines(fuel: dict[str, int]) -> list[str]:
        caplog.clear()
        save(two.owner, ride, {"fuel": fuel})
        read(two.owner, ride)
        two.owner.delete(url(ride))
        return [record.getMessage() for record in caplog.records]

    assert lines({"carbs_g": 1357, "gut": 8}) == lines({"carbs_g": 246, "gut": 5})


def test_the_routes_need_a_login(two: TwoAccounts) -> None:
    ride = add(two)
    anonymous = TestClient(two.app)

    for answer in (
        anonymous.get(url(ride)),
        anonymous.put(url(ride), json=AN_ANSWER),
        anonymous.delete(url(ride)),
    ):
        assert answer.status_code == 401


# --- whose, and what is gone ------------------------------------------------------------------


def not_found_on_all_three(client: TestClient, activity_id: uuid.UUID) -> None:
    for answer in (
        client.get(url(activity_id)),
        client.put(url(activity_id), json=AN_ANSWER),
        # Not found before anything of the answer is judged.
        client.put(url(activity_id), json={"rating": {"effort": 11}}),
        client.put(url(activity_id), json={}),
        client.delete(url(activity_id)),
    ):
        assert (answer.status_code, answer.json()) == (404, NOT_FOUND)


def test_an_activity_never_stored_or_marked_deleted_is_not_found(two: TwoAccounts) -> None:
    gone = add(two, deleted_at=NOW)
    said_of(two, gone, 5)
    before = rows(two)

    not_found_on_all_three(two.owner, uuid.uuid7())
    not_found_on_all_three(two.owner, gone)
    # A copy set aside that is gone too: not found, and not that it is set aside.
    not_found_on_all_three(two.owner, add(two, deleted_at=NOW, is_canonical=False))

    assert rows(two) == before


@pytest.mark.parametrize("bound", [True, False], ids=["with an athlete", "with none"])
def test_another_accounts_activity_is_not_found_and_not_changed(
    two: TwoAccounts, bound: bool
) -> None:
    answered, unanswered = add(two), add(two)
    _, copy = add_two_copies(two)
    save(two.owner, answered, AN_ANSWER)
    before = rows(two)
    if not bound:
        unbind(two)

    for activity_id in (answered, unanswered, copy):
        not_found_on_all_three(two.second, activity_id)

    assert rows(two) == before


def test_each_account_answers_for_its_own(two: TwoAccounts) -> None:
    mine, theirs = add(two), add(two, athlete_id=two.second_id)

    save(two.owner, mine, {"rating": {"effort": 2}})
    save(two.second, theirs, {"rating": {"effort": 9}})

    assert read(two.owner, mine)["rating"]["answer"]["effort"] == 2
    assert read(two.second, theirs)["rating"]["answer"]["effort"] == 9


def test_an_erased_upload_takes_its_answer_with_it(two: TwoAccounts) -> None:
    upload, other = (
        add(two, origin="file", origin_id="made-up", intervals_id=None),
        add(two, at="18:00"),
    )
    save(two.owner, upload, AN_ANSWER)
    save(two.owner, other, AN_ANSWER)

    assert two.owner.delete(f"/api/v1/activities/{upload}").status_code == 204

    assert set(rows(two)) == {other}


def test_an_answer_for_an_upload_being_erased_is_not_found(
    two: TwoAccounts, caplog: pytest.LogCaptureFixture
) -> None:
    """It waits for the erasing to end, and does not fail with the answer in the log."""
    caplog.set_level(logging.DEBUG)
    upload = add(two, origin="file", origin_id="made-up", intervals_id=None)
    waiting = text("select count(*) from pg_locks where not granted")

    with ThreadPoolExecutor(1) as pool, two.engine.connect() as erasing:
        erasing.execute(delete(Activity).where(Activity.id == upload))
        sent = pool.submit(two.owner.put, url(upload), json=AN_ANSWER)
        with two.engine.connect() as watching:
            for _ in range(500):
                if watching.scalar(waiting) or sent.done():
                    break
                clock.sleep(0.01)
        assert not sent.done()
        erasing.commit()
        answer = sent.result(timeout=30)

    assert (answer.status_code, answer.json()) == (404, NOT_FOUND)
    assert "poor" not in caplog.text


# --- a session done in part -------------------------------------------------------------------


def test_why_is_asked_at_once_after_a_session_done_in_part(
    engine: Engine, two: TwoAccounts
) -> None:
    """The week of `tests/api/test_matched.py`: Wednesday's run is half of what was planned,
    Tuesday's ride as planned, Thursday's longer, its swim unplanned, and yoga is not read."""
    week = a_planned_week(engine, two)

    at_once = {
        name: read(two.owner, activity_id)["rating"]["reason_at_once"]
        for name, activity_id in {
            "partial": week.wed_run,
            "as planned": week.tue_ride,
            "exceeded": week.thu_ride,
            "no class": week.mon_run,
            "unplanned": week.thu_swim,
            "a copy": week.tue_copy,
            "another sport": week.wed_yoga,
        }.items()
    }

    assert [name for name, asked in at_once.items() if asked] == ["partial"]
    # An answer changes nothing of it.
    assert save(two.owner, week.wed_run, AN_ANSWER)["rating"]["reason_at_once"] is True


def a_planned_week(engine: Engine, two: TwoAccounts) -> Week:
    with Session(engine, expire_on_commit=False) as session:
        return Week(engine, session.get_one(Athlete, two.owner_id))


# --- what an effort changes ---------------------------------------------------------------------

TUE = MON + timedelta(days=1)
SHORT = "bike_short_intervals"


def choose(two: TwoAccounts, methodology_id: str | None = "polarized_80_20") -> None:
    with Session(two.engine) as session, session.begin():
        set_planning(session, two.owner_id, {"methodology_id": methodology_id})


def a_key_ride(
    two: TwoAccounts,
    *,
    level: int | None = 0,
    reason: Reason = "key",
    template_id: str | None = SHORT,
    seconds: int = 3600,
    day: date | None = None,
    tuesday: date = TUE,
    **columns: Any,
) -> uuid.UUID:
    """A Tuesday's session of an hour and a load of 60, its week generated, and a ride of
    `seconds`, its load as long, that day or on another: the ride."""
    step = ftp_step("work", 3600, (0.56, 0.75), (140, 188))
    planned = Made(tuesday, time(7, 0), "A made-up ride", 60.0, step, reason=reason, level=level)
    (one,) = store_plan(
        two.engine,
        two.owner_id,
        tuesday - timedelta(days=1),
        [planned],
        made_at=datetime(2026, 8, 20, tzinfo=UTC),
    )
    edited(two.engine, one, template_id=template_id, **columns)
    return add(two, day or tuesday, moving_seconds=seconds, intervals_load=seconds // 60)


def changes(two: TwoAccounts, ride: uuid.UUID, effort: int | None = 9) -> str | None:
    """What is said when it is kept, which a read says again."""
    rating = {"effort": effort, "feel": "weak", "reasons": ["too_hard"]}
    said = save(two.owner, ride, {"rating": rating})
    assert read(two.owner, ride) == said
    sentence: str | None = said["changes"]
    return sentence


# As planned; exceeded; on the day after; with no level stored; at the level below the last.
@pytest.mark.parametrize("effort", [9, 10])
@pytest.mark.parametrize(
    "case",
    [{}, {"seconds": 5400}, {"day": TUE + timedelta(days=1)}, {"level": None}, {"level": 3}],
    ids=str,
)
def test_an_effort_of_9_or_10_keeps_a_key_session_from_counting(
    two: TwoAccounts, case: dict[str, Any], effort: int
) -> None:
    choose(two)
    assert changes(two, a_key_ride(two, **case), effort) == EFFORT_SENTENCE


@pytest.mark.parametrize("effort", [8, 1, None])
def test_a_lower_effort_or_none_changes_nothing(two: TwoAccounts, effort: int | None) -> None:
    choose(two)
    assert changes(two, a_key_ride(two), effort) == KEPT


@pytest.mark.parametrize(
    "case",
    [
        # Its last level, of five, and one past it.
        {"level": 4},
        {"level": 7},
        # Done in part.
        {"seconds": 1800},
        {"reason": "fill", "template_id": "bike_endurance_trainer"},
        # No template of the file that climbs.
        {"template_id": "bike_endurance_trainer"},
        {"template_id": "a_template_of_another_file"},
        # The coach's own, which has no template.
        {"template_id": None, "origin": "coach", "purpose": "A made-up purpose."},
        # Nothing planned it.
        {"status": "skipped"},
        {"day": TUE + timedelta(days=3)},
    ],
    ids=str,
)
def test_an_effort_of_9_changes_nothing_where_no_level_would_have_moved(
    two: TwoAccounts, case: dict[str, Any]
) -> None:
    choose(two)
    assert changes(two, a_key_ride(two, **case)) == KEPT


def test_an_effort_changes_nothing_once_its_template_was_planned_at_another_level(
    two: TwoAccounts,
) -> None:
    choose(two)
    earlier = a_key_ride(two, level=1, tuesday=TUE - timedelta(weeks=1))
    assert changes(two, earlier) == EFFORT_SENTENCE

    # The next one at the same level: both are in the run.
    later = a_key_ride(two, level=1)
    assert changes(two, earlier) == changes(two, later) == EFFORT_SENTENCE

    # This week's is planned a level higher, today, and is not ridden yet.
    a_key_ride(two, level=2, tuesday=TODAY, day=TODAY - timedelta(days=30))
    assert changes(two, earlier) == changes(two, later) == KEPT


def test_an_effort_changes_nothing_on_a_session_older_than_the_runs_weeks(
    two: TwoAccounts,
) -> None:
    """The week to be made is of Monday 7 December, and its run reads from Monday 14
    September, 12 weeks before."""
    choose(two)
    first = a_key_ride(two, tuesday=date(2026, 9, 15))
    before = a_key_ride(two, tuesday=date(2026, 9, 8))

    assert changes(two, first) == EFFORT_SENTENCE
    assert changes(two, before) == KEPT


@pytest.mark.parametrize("chosen", [None, "no_longer_installed"])
def test_an_effort_of_9_changes_nothing_with_no_methodology_to_read_the_rules_with(
    two: TwoAccounts, chosen: str | None
) -> None:
    ride = a_key_ride(two)
    assert changes(two, ride) == KEPT
    choose(two, chosen)
    assert changes(two, ride) == KEPT


def test_an_effort_of_9_changes_nothing_when_what_was_done_already_does_not_count(
    two: TwoAccounts,
) -> None:
    """All of the work below its range of 140 W to 188 W: that is the rules' outcome."""
    choose(two)
    ride = a_key_ride(two)
    with Session(two.engine) as session, session.begin():
        row = session.get_one(Activity, ride)
        row.measured_power, row.streams_fetched_at = True, NOW
        for channel, samples in (
            ("time", [float(one) for one in range(3600)]),
            ("power", [100.0] * 3600),
        ):
            data = encode_samples(samples)
            session.add(
                ActivityStream(activity_id=ride, channel=channel, sample_count=3600, data=data)
            )

    assert changes(two, ride) == KEPT


def test_a_session_of_a_double_threshold_day_moves_no_level(two: TwoAccounts) -> None:
    choose(two, "norwegian")
    with Session(two.engine) as session, session.begin():
        a_stored_week(
            session,
            session.get_one(Athlete, two.owner_id),
            MON,
            [
                threshold(TUE, time(6, 0), "bike_threshold_8min", 0),
                threshold(TUE, time(17, 30), "bike_threshold_12min", 0),
                threshold(TUE + timedelta(days=2), time(6, 0), "bike_threshold_8min", 0),
            ],
            made_at=datetime(2026, 11, 20, tzinfo=UTC),
        )
        (one, *_) = session.scalars(select(PlannedSession).order_by(PlannedSession.start_time))
        done: dict[str, Any] = {
            "moving_seconds": one.seconds,
            "intervals_load": round(one.planned_load),
        }
    double = add(two, TUE, at="09:00", **done)
    single = add(two, TUE + timedelta(days=2), at="09:00", **done)

    assert changes(two, double) == KEPT
    assert changes(two, single) == EFFORT_SENTENCE


def test_an_answer_given_on_a_copy_says_it_on_the_recording_that_counts(two: TwoAccounts) -> None:
    choose(two)
    ride = a_key_ride(two)
    copy, group = add(two, TUE, is_canonical=False), uuid.uuid7()
    with Session(two.engine) as session, session.begin():
        for one in (ride, copy):
            session.get_one(Activity, one).dedup_group_id = group
    said_of(two, copy, 9)

    assert read(two.owner, ride)["changes"] == EFFORT_SENTENCE
    assert read(two.owner, copy)["changes"] is None
    # What was taken, logged on the one that counts, hides none of it.
    took(two, ride, 70)
    assert read(two.owner, ride)["changes"] == EFFORT_SENTENCE


def test_what_an_effort_changes_is_read_of_the_sessions_own_athlete(two: TwoAccounts) -> None:
    choose(two)
    mine = a_key_ride(two)
    theirs = add(two, TUE, athlete_id=two.second_id, moving_seconds=3600, intervals_load=60)
    rating = {"rating": {"effort": 9}}

    assert save(two.second, theirs, rating)["changes"] == KEPT
    assert save(two.owner, mine, rating)["changes"] == EFFORT_SENTENCE
    not_found_on_all_three(two.second, mine)


def test_what_an_effort_changes_is_worded_and_costs_nothing_below_9(two: TwoAccounts) -> None:
    choose(two)
    ride = a_key_ride(two)

    def heard(effort: int) -> int:
        save(two.owner, ride, {"rating": {"effort": effort}})
        with statements(two.app.state.engine) as reading:
            read(two.owner, ride)
        assert all(one.lstrip().upper().startswith("SELECT") for one in reading)
        return len(reading)

    # The choice 1, the key sessions 2, the matching 3, and the session, its activity and its
    # answer 3; no recording is fetched, so no channel is read.
    assert heard(9) == heard(8) + 9
    said = two.owner.get(url(ride), headers={"Accept-Language": "pt"}).json()
    assert said["changes"] == KEPT_PT
    save(two.owner, ride, {"rating": {"effort": 9}})
    said = two.owner.get(url(ride), headers={"Accept-Language": "pt"}).json()
    assert said["changes"] == (
        "Esforço avaliado em 9 ou 10, por isso este treino não conta para o próximo nível."
    )


# --- the Calendar -----------------------------------------------------------------------------


def cards(client: TestClient, first: date, last: date) -> dict[uuid.UUID, str | None]:
    answer = client.get(
        "/api/v1/calendar", params={"from": first.isoformat(), "to": last.isoformat()}
    )
    assert answer.status_code == 200, answer.text
    return {
        uuid.UUID(one["id"]): one["check_in"]
        for week in answer.json()["weeks"]
        for day in week["days"]
        for one in day["activities"]
    }


def test_the_calendar_says_what_is_asked_and_what_is_given(two: TwoAccounts) -> None:
    six, seven = (TODAY - timedelta(days=back) for back in (6, 7))
    counting, copy = add_two_copies(two)
    answered_copy_counts, answered_copy = add_two_copies(two)
    said_of(two, answered_copy, 5)
    expected: dict[uuid.UUID, str | None] = {
        add(two): "asked",
        add(two, six, sport="run", type="Run"): "asked",
        add(two, six, sport="swim", type="Swim"): "asked",
        add(two, seven): None,
        add(two, sport="other", type="Yoga"): None,
        counting: "asked",
        copy: None,
        # Its workout's answer was given on the copy.
        answered_copy_counts: "given",
        answered_copy: None,
    }
    for one in (add(two), add(two, seven), add(two, sport="other", type="Yoga")):
        save(two.owner, one, AN_ANSWER)
        expected[one] = "given"
    before = rows(two)

    assert cards(two.owner, seven, TODAY) == expected
    assert rows(two) == before


def test_an_answer_given_on_a_copy_of_another_week_is_found(two: TwoAccounts) -> None:
    """Two recordings of one workout can sit either side of midnight."""
    group = uuid.uuid7()
    monday = date(2026, 11, 30)
    counting = add(two, monday, dedup_group_id=group)
    copy = add(two, monday - timedelta(days=1), dedup_group_id=group, is_canonical=False)
    said_of(two, copy, 5)

    assert cards(two.owner, monday, monday) == {counting: "given"}


def test_the_calendar_says_nothing_of_another_accounts_answers(two: TwoAccounts) -> None:
    save(two.owner, add(two), AN_ANSWER)
    theirs = add(two, athlete_id=two.second_id)

    assert cards(two.second, TODAY, TODAY) == {theirs: "asked"}


def test_the_calendar_reads_the_answers_in_one_query_a_period(two: TwoAccounts) -> None:
    def heard() -> list[str]:
        with statements(two.app.state.engine) as inside:
            cards(two.owner, MON, TODAY)
        assert all(one.lstrip().upper().startswith("SELECT") for one in inside)
        return inside

    empty = heard()
    assert not [one for one in empty if "activity_check_in" in one]

    for day in (MON, TODAY):
        for _ in range(3):
            save(two.owner, add(two, day), AN_ANSWER)
        add_two_copies(two, day)
    many = heard()
    assert len([one for one in many if "activity_check_in" in one]) == 1


def test_the_statements_of_each_route(two: TwoAccounts) -> None:
    """Of the read's eight, four find the session's athlete, one each reads the activity and its
    answer, and two are the matching's, more when a week is planned near. A write reads the
    check-in back."""
    counting, _ = add_two_copies(two)
    engine = two.app.state.engine
    # The accounts are brought in by the first request that needs them.
    read(two.owner, counting)

    with statements(engine) as reading:
        read(two.owner, counting)
    with statements(engine) as saving:
        save(two.owner, counting, AN_ANSWER)
    with statements(engine) as again:
        save(two.owner, counting, AN_ANSWER)
    with statements(engine) as removing:
        two.owner.delete(url(counting))

    assert (len(reading), len(saving), len(again), len(removing)) == (8, 15, 14, 14)

    def written(heard: list[str]) -> list[str]:
        verbs = [one.split(maxsplit=1)[0].upper() for one in heard]
        return [verb for verb in verbs if verb != "SELECT"]

    assert written(reading) == []
    # The delete is of what was given on another recording of the workout.
    assert written(saving) == ["INSERT", "DELETE"]
    assert written(again) == ["DELETE"]
    assert written(removing) == ["DELETE", "DELETE"]


def test_a_refusal_of_what_was_taken_is_worded_as_it_leaves(two: TwoAccounts) -> None:
    ride = add(two)

    def refused(body: dict[str, Any], language: str) -> str:
        answer = two.owner.put(url(ride), json=body, headers={"Accept-Language": language})
        detail: str = answer.json()["detail"]
        return detail

    for language in ("pt", "es"):
        told = {
            refused(body, language)
            for body in ({}, {"fuel": {"carbs_g": 2001}}, {"fuel": {"gut": 11}})
        }
        assert len(told) == 3
        assert not told & {NOTHING_ANSWERED, CARBS_OUT_OF_RANGE, GUT_OUT_OF_RANGE}


def test_a_check_in_is_worded_as_it_leaves(two: TwoAccounts) -> None:
    counting, copy = add_two_copies(two)
    portuguese = {"Accept-Language": "pt"}

    aside = two.owner.get(url(copy), headers=portuguese).json()
    assert aside["not_asked"] == "Este registro foi deixado de lado. Responda no que conta."
    refused = two.owner.put(url(copy), json=AN_ANSWER, headers=portuguese).json()
    assert refused["detail"] == "Este registro foi deixado de lado. Responda no que conta"
    kept = two.owner.put(url(counting), json=AN_ANSWER, headers=portuguese).json()
    assert kept["changes"] == KEPT_PT
    # A word of an answer is a code in every language.
    assert CheckIn.model_validate(kept).rating.answer is not None
    assert kept["rating"]["answer"] == AS_STORED
