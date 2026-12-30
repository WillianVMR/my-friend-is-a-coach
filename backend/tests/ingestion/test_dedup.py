"""The rules that decide which activities are the same workout (spec 7.3)."""

import itertools
import uuid
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.db.models import Activity
from app.ingestion.dedup import (
    Recording,
    Verdict,
    find_duplicates,
    mark_duplicates,
    share_enough,
)
from app.ingestion.fit import Recording as FileRecording
from app.ingestion.origin import FILE, INTERVALS
from tests.ingestion.fit_files import run
from tests.ingestion.test_recordings import an_athlete, store, the_one

START = datetime(2026, 11, 21, 10, 0, tzinfo=UTC)
HOUR = 3600


def recording(
    number: int,
    *,
    starts_after: float = 0,
    seconds: int | None = HOUR,
    sport: str = "bike",
    type: str = "VirtualRide",
    trainer_power: bool = False,
    heart_rate: bool = True,
    arrived_after: float | None = 0,
    intervals: bool = True,
    alone: bool = False,
    preferred_after: float | None = None,
    holds_one: bool = True,
) -> Recording:
    """A recording that starts `starts_after` seconds into the test hour."""
    return Recording(
        id=uuid.UUID(int=number),
        sport=sport,
        type=type,
        start=START + timedelta(seconds=starts_after),
        seconds=seconds,
        trainer_power=trainer_power,
        heart_rate=heart_rate,
        arrived=None if arrived_after is None else START + timedelta(seconds=arrived_after),
        intervals=intervals,
        alone=alone,
        preferred_at=(
            None if preferred_after is None else START + timedelta(seconds=preferred_after)
        ),
        recording=holds_one,
    )


def group_of(verdicts: dict[uuid.UUID, Verdict], number: int) -> uuid.UUID | None:
    return verdicts[uuid.UUID(int=number)].group_id


def canonical(verdicts: dict[uuid.UUID, Verdict]) -> set[int]:
    return {key.int for key, verdict in verdicts.items() if verdict.is_canonical}


ALONE = Verdict(group_id=None, is_canonical=True)


# --- which recordings are the same workout ------------------------------------------------


def test_a_trainer_ride_and_its_copy_from_the_watch_are_one_workout() -> None:
    zwift = recording(1, trainer_power=True)
    watch = recording(2, starts_after=28, seconds=HOUR + 70, type="Ride")

    verdicts = find_duplicates([zwift, watch])

    assert group_of(verdicts, 1) == group_of(verdicts, 2) is not None
    assert canonical(verdicts) == {1}


def test_a_recording_on_its_own_is_in_no_group_and_counts() -> None:
    assert find_duplicates([recording(1)]) == {uuid.UUID(int=1): ALONE}


def test_no_recordings_at_all() -> None:
    assert find_duplicates([]) == {}


def test_sharing_four_fifths_of_the_longer_recording_is_enough() -> None:
    # 100 minutes and 80 minutes, the second entirely inside the first.
    verdicts = find_duplicates([recording(1, seconds=6000), recording(2, seconds=4800)])

    assert group_of(verdicts, 1) is not None


def test_sharing_a_little_less_than_four_fifths_is_not() -> None:
    verdicts = find_duplicates([recording(1, seconds=6000), recording(2, seconds=4799)])

    assert set(verdicts.values()) == {ALONE}


def test_a_short_recording_inside_a_long_one_is_a_different_workout() -> None:
    # A 20-minute warm-up file and a two-hour ride that was already being
    # recorded: all of the short one is shared, but little of the long one.
    verdicts = find_duplicates([recording(1, seconds=2 * HOUR), recording(2, seconds=1200)])

    assert set(verdicts.values()) == {ALONE}


def test_two_sessions_one_after_the_other_are_different_workouts() -> None:
    # Seen on real data: the same sport twice a day, minutes apart.
    first = recording(1, seconds=1800)
    second = recording(2, starts_after=1800 + 11 * 60, seconds=1800)

    assert set(find_duplicates([first, second]).values()) == {ALONE}


def test_short_recordings_that_start_together_and_last_as_long_are_one_workout() -> None:
    # Ten minutes each, four minutes apart: they share only six minutes, but
    # starts within 5 minutes and durations within 5% is the second rule.
    verdicts = find_duplicates(
        [recording(1, seconds=600), recording(2, starts_after=240, seconds=620)]
    )

    assert group_of(verdicts, 1) == group_of(verdicts, 2) is not None


def test_short_recordings_back_to_back_are_different_workouts() -> None:
    # Three minutes each, the second starting a minute after the first ended.
    # They start within 5 minutes and last as long, but they share no time at
    # all, and one workout recorded twice always does.
    verdicts = find_duplicates(
        [recording(1, seconds=180), recording(2, starts_after=240, seconds=180)]
    )

    assert set(verdicts.values()) == {ALONE}


def test_recordings_that_share_no_time_never_share_enough() -> None:
    # Three minutes each: they start close together and last as long, one after the other.
    ends = START + timedelta(seconds=180)

    for second in (ends, ends + timedelta(seconds=60)):
        assert not share_enough(START, 180, second, 180)
        assert not share_enough(second, 180, START, 180)
    assert share_enough(START, 180, ends - timedelta(seconds=1), 180)


@given(
    st.integers(-900, 900),
    st.sampled_from([60, 180, 600, 620, 4800, HOUR]),
    st.sampled_from([60, 180, 600, 620, 4800, HOUR]),
)
def test_two_recordings_of_a_sport_are_copies_when_they_share_enough(
    apart: int, first_seconds: int, second_seconds: int
) -> None:
    first = recording(1, starts_after=0, seconds=first_seconds)
    second = recording(2, starts_after=apart, seconds=second_seconds)

    paired = group_of(find_duplicates([first, second]), 1) is not None

    assert paired == share_enough(first.start, first_seconds, second.start, second_seconds)
    assert paired == share_enough(second.start, second_seconds, first.start, first_seconds)


def test_starting_more_than_five_minutes_apart_is_too_far() -> None:
    verdicts = find_duplicates(
        [recording(1, seconds=600), recording(2, starts_after=301, seconds=600)]
    )

    assert set(verdicts.values()) == {ALONE}


def test_starting_together_but_lasting_differently_is_not_enough() -> None:
    # 10 minutes against 11: more than 5% apart, and too little shared.
    verdicts = find_duplicates(
        [recording(1, seconds=600), recording(2, starts_after=240, seconds=660)]
    )

    assert set(verdicts.values()) == {ALONE}


def test_different_sports_at_the_same_time_are_different_workouts() -> None:
    ride = recording(1)
    run = recording(2, sport="run", type="VirtualRun")

    assert set(find_duplicates([ride, run]).values()) == {ALONE}


def test_road_and_virtual_rides_are_the_same_sport_family() -> None:
    verdicts = find_duplicates([recording(1, type="VirtualRide"), recording(2, type="Ride")])

    assert group_of(verdicts, 1) is not None


def test_other_activities_are_the_same_workout_only_when_they_are_the_same_kind() -> None:
    pilates = recording(1, sport="other", type="Pilates")
    pilates_again = recording(2, sport="other", type="Pilates")
    weights = recording(3, sport="other", type="WeightTraining")

    verdicts = find_duplicates([pilates, pilates_again, weights])

    assert group_of(verdicts, 1) == group_of(verdicts, 2) is not None
    assert verdicts[uuid.UUID(int=3)] == ALONE


def test_a_recording_without_a_duration_is_never_a_duplicate() -> None:
    # The complete recording comes first, so it is compared with the other two.
    verdicts = find_duplicates([recording(1), recording(2, seconds=None), recording(3, seconds=0)])

    assert set(verdicts.values()) == {ALONE}


# --- which copy counts ----------------------------------------------------------------------


def test_trainer_power_wins_over_everything_else() -> None:
    watch = recording(1, seconds=HOUR + 200, arrived_after=0)
    zwift = recording(2, seconds=HOUR, trainer_power=True, heart_rate=False, arrived_after=900)

    assert canonical(find_duplicates([watch, zwift])) == {2}


def test_heart_rate_wins_when_neither_has_trainer_power() -> None:
    without = recording(1, seconds=HOUR + 200, heart_rate=False)
    with_heart_rate = recording(2, seconds=HOUR)

    assert canonical(find_duplicates([without, with_heart_rate])) == {2}


def test_intervals_copy_wins_over_a_longer_upload_with_the_same_sensors() -> None:
    upload = recording(1, seconds=HOUR + 1, intervals=False, arrived_after=0)
    copy = recording(2, seconds=HOUR, arrived_after=900)

    assert canonical(find_duplicates([upload, copy])) == {2}


def test_an_upload_with_a_heart_rate_wins_over_intervals_copy_without() -> None:
    copy = recording(1, heart_rate=False)
    upload = recording(2, intervals=False)

    assert canonical(find_duplicates([copy, upload])) == {2}


def test_an_upload_with_trainer_power_wins_over_intervals_copy_without() -> None:
    copy = recording(1)
    upload = recording(2, trainer_power=True, intervals=False)

    assert canonical(find_duplicates([copy, upload])) == {2}


def test_the_longer_recording_wins_when_both_have_the_same_sensors() -> None:
    shorter = recording(1, seconds=HOUR)
    longer = recording(2, seconds=HOUR + 200, arrived_after=900)

    assert canonical(find_duplicates([shorter, longer])) == {2}


def test_the_earlier_arrival_wins_when_they_are_as_long() -> None:
    later = recording(1, arrived_after=900)
    earlier = recording(2, arrived_after=60)

    assert canonical(find_duplicates([later, earlier])) == {2}


def test_a_known_arrival_wins_over_an_unknown_one() -> None:
    unknown = recording(1, arrived_after=None)
    known = recording(2, arrived_after=900)

    assert canonical(find_duplicates([unknown, known])) == {2}


def test_with_nothing_to_tell_them_apart_the_first_one_stored_wins() -> None:
    # Ids are UUIDv7, so the smaller one was stored first.
    assert canonical(find_duplicates([recording(2), recording(1)])) == {1}


# What the copy without a recording has over the one with it, each enough to be the one that
# counts between two copies that both hold a recording.
BETTER: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
    "trainer power": ({"trainer_power": True}, {}),
    "heart rate": ({}, {"heart_rate": False}),
    "from Intervals.icu": ({}, {"intervals": False}),
    "longer": ({"seconds": HOUR + 200}, {}),
    "arrived earlier": ({}, {"arrived_after": 900}),
    "all of them": (
        {"trainer_power": True, "seconds": HOUR + 200},
        {"heart_rate": False, "intervals": False, "arrived_after": 900},
    ),
}


@pytest.mark.parametrize(("lacking", "holding"), BETTER.values(), ids=BETTER.keys())
def test_a_copy_with_a_recording_wins_over_one_without_whatever_else_that_one_has(
    lacking: dict[str, Any], holding: dict[str, Any]
) -> None:
    # Stored last, so between two that hold a recording only what it has over the other wins.
    without, with_one = recording(2, **lacking), recording(1, **holding)
    assert canonical(find_duplicates([without, with_one])) == {2}

    assert canonical(find_duplicates([replace(without, recording=False), with_one])) == {1}


def test_two_copies_without_a_recording_are_ranked_as_two_with_one() -> None:
    upload = recording(1, seconds=HOUR + 1, intervals=False, holds_one=False)
    copy = recording(2, arrived_after=900, holds_one=False)

    assert canonical(find_duplicates([upload, copy])) == {2}


@pytest.mark.parametrize(
    ("holding", "kept"),
    # By the rest of the order the first comes before the second, and that before the third.
    [({1, 2}, 1), ({1, 3}, 1), ({2, 3}, 2), ({1}, 1), ({2}, 2), ({3}, 3)],
)
def test_of_three_copies_the_best_of_those_with_a_recording_counts(
    holding: set[int], kept: int
) -> None:
    copies = [
        recording(1, trainer_power=True, holds_one=1 in holding),
        recording(2, holds_one=2 in holding),
        recording(3, heart_rate=False, holds_one=3 in holding),
    ]

    verdicts = find_duplicates(copies)

    assert len({verdict.group_id for verdict in verdicts.values()}) == 1
    assert canonical(verdicts) == {kept}


# --- groups ---------------------------------------------------------------------------------


def test_three_copies_are_one_group_with_one_that_counts() -> None:
    copies = [recording(1), recording(2, trainer_power=True), recording(3, starts_after=20)]

    verdicts = find_duplicates(copies)

    assert len({verdict.group_id for verdict in verdicts.values()}) == 1
    assert canonical(verdicts) == {2}


def test_copies_linked_through_a_third_are_one_group() -> None:
    # The first and the last share too little with each other, but each is a
    # copy of the one in the middle.
    first = recording(1, seconds=6000)
    middle = recording(2, starts_after=1000, seconds=6000)
    last = recording(3, starts_after=2000, seconds=6000)

    verdicts = find_duplicates([first, middle, last])

    assert group_of(verdicts, 1) == group_of(verdicts, 2) == group_of(verdicts, 3) is not None
    assert len(canonical(verdicts)) == 1


def test_a_group_is_named_after_its_first_stored_member_whatever_the_order() -> None:
    recordings = [
        recording(7, trainer_power=True),
        recording(5),
        recording(9, starts_after=40),
        recording(20, starts_after=5 * HOUR),
        recording(21, starts_after=5 * HOUR, heart_rate=False),
    ]
    expected = find_duplicates(recordings)

    assert group_of(expected, 7) == uuid.UUID(int=5)
    assert group_of(expected, 20) == uuid.UUID(int=20)
    assert canonical(expected) == {7, 20}
    for reordered in itertools.permutations(recordings):
        assert find_duplicates(reordered) == expected


def test_two_workouts_in_one_day_each_with_a_copy_stay_two_groups() -> None:
    morning = [recording(1, trainer_power=True), recording(2)]
    evening = [
        recording(3, starts_after=8 * HOUR, trainer_power=True),
        recording(4, starts_after=8 * HOUR),
    ]

    verdicts = find_duplicates(morning + evening)

    assert group_of(verdicts, 1) == group_of(verdicts, 2)
    assert group_of(verdicts, 3) == group_of(verdicts, 4)
    assert group_of(verdicts, 1) != group_of(verdicts, 3)
    assert canonical(verdicts) == {1, 3}


# --- the athlete's own word -------------------------------------------------------------------


def test_a_recording_the_athlete_calls_no_copy_is_in_no_group_and_counts() -> None:
    zwift = recording(1, trainer_power=True)
    watch = recording(2, starts_after=28, alone=True)

    verdicts = find_duplicates([zwift, watch])

    assert verdicts == {zwift.id: ALONE, watch.id: ALONE}


def test_the_others_stay_one_workout_when_one_of_three_is_called_no_copy() -> None:
    copies = [
        recording(1, trainer_power=True),
        recording(2, starts_after=10),
        recording(3, starts_after=20, alone=True),
    ]

    verdicts = find_duplicates(copies)

    assert group_of(verdicts, 1) == group_of(verdicts, 2) is not None
    assert group_of(verdicts, 3) is None
    assert canonical(verdicts) == {1, 3}


def test_a_recording_called_no_copy_links_no_two_others() -> None:
    # The first and the last are one workout only through the one in the middle.
    first = recording(1, seconds=6000)
    middle = recording(2, starts_after=1000, seconds=6000, alone=True)
    last = recording(3, starts_after=2000, seconds=6000)

    verdicts = find_duplicates([first, middle, last])

    assert set(verdicts.values()) == {ALONE}


def test_the_recording_the_athlete_chose_counts_whatever_the_rules_prefer() -> None:
    zwift = recording(1, trainer_power=True)
    watch = recording(2, starts_after=28, heart_rate=False, preferred_after=HOUR)

    verdicts = find_duplicates([zwift, watch])

    assert group_of(verdicts, 1) == group_of(verdicts, 2) is not None
    assert canonical(verdicts) == {2}


def test_between_two_chosen_recordings_the_later_choice_counts() -> None:
    first = recording(1, trainer_power=True, preferred_after=100)
    second = recording(2, starts_after=28, preferred_after=200)

    assert canonical(find_duplicates([first, second])) == {2}
    assert canonical(find_duplicates([second, first])) == {2}


def test_a_chosen_copy_counts_though_it_holds_no_recording() -> None:
    upload = recording(1, trainer_power=True, intervals=False)
    chosen = recording(2, starts_after=28, holds_one=False, preferred_after=HOUR)

    assert canonical(find_duplicates([upload, chosen])) == {2}


def test_a_choice_on_a_recording_with_no_copy_changes_nothing() -> None:
    lone = recording(1, preferred_after=10)

    assert find_duplicates([lone]) == {lone.id: ALONE}


def test_a_chosen_recording_called_no_copy_is_no_copy() -> None:
    zwift = recording(1, trainer_power=True)
    watch = recording(2, starts_after=28, alone=True, preferred_after=HOUR)

    assert find_duplicates([zwift, watch]) == {zwift.id: ALONE, watch.id: ALONE}


# --- what uploads did not change --------------------------------------------------------------


def the_preference_before_uploads(one: Recording) -> tuple[object, ...]:
    """The order of preference as it was before an activity could come from a file."""
    chosen = one.preferred_at
    return (
        chosen is None,
        -chosen.timestamp() if chosen is not None else 0.0,
        not one.trainer_power,
        not one.heart_rate,
        -(one.seconds or 0),
        one.arrived or datetime.max.replace(tzinfo=UTC),
        one.id,
    )


@st.composite
def recordings_of_intervals(
    draw: st.DrawFn, *, uploads: bool = False, without: bool = False
) -> list[Recording]:
    """Up to six recordings of Intervals.icu's of one morning, close enough to be copies.

    With `uploads`, drawn after the rest, any of them may have come another way. With
    `without`, drawn last, any may be known to hold no recording.
    """
    minutes = st.integers(0, 12).map(lambda count: count * 60)
    drawn = [
        recording(
            number,
            starts_after=draw(minutes),
            seconds=draw(st.sampled_from([None, 600, 620, HOUR, HOUR + 70])),
            sport=draw(st.sampled_from(["bike", "bike", "run"])),
            trainer_power=draw(st.booleans()),
            heart_rate=draw(st.booleans()),
            arrived_after=draw(st.none() | minutes),
            alone=draw(st.sampled_from([False, False, False, True])),
            preferred_after=draw(st.none() | minutes),
        )
        for number in range(1, draw(st.integers(0, 6)) + 1)
    ]
    if uploads:
        drawn = [replace(one, intervals=draw(st.booleans())) for one in drawn]
    if without:
        drawn = [replace(one, recording=draw(st.booleans())) for one in drawn]
    return drawn


@given(recordings_of_intervals())
def test_with_no_upload_the_copy_that_counts_is_the_one_of_before(drawn: list[Recording]) -> None:
    assert_the_copies_that_count_are_the_first_by(the_preference_before_uploads, drawn)


def assert_the_copies_that_count_are_the_first_by(
    preference: Callable[[Recording], tuple[Any, ...]], drawn: list[Recording]
) -> None:
    """The groups never read the preference, so the copy that counts is all there is to hold."""
    verdicts = find_duplicates(drawn)

    groups: dict[uuid.UUID | None, list[Recording]] = {}
    for one in drawn:
        groups.setdefault(verdicts[one.id].group_id, []).append(one)
    counting = {one.id for one in groups.pop(None, [])}
    counting |= {min(copies, key=preference).id for copies in groups.values()}
    assert {one for one, verdict in verdicts.items() if verdict.is_canonical} == counting


# --- what a copy without a recording did not change -------------------------------------------


def the_preference_between_recordings(one: Recording) -> tuple[Any, ...]:
    """The order of preference between copies that all hold a recording."""
    chosen = one.preferred_at
    return (
        chosen is None,
        -chosen.timestamp() if chosen is not None else 0.0,
        not one.trainer_power,
        not one.heart_rate,
        not one.intervals,
        -(one.seconds or 0),
        one.arrived or datetime.max.replace(tzinfo=UTC),
        one.id,
    )


def without_the_field(one: Recording) -> Recording:
    """The same, made by one that says nothing of whether it holds a recording."""
    return Recording(
        id=one.id,
        sport=one.sport,
        type=one.type,
        start=one.start,
        seconds=one.seconds,
        trainer_power=one.trainer_power,
        heart_rate=one.heart_rate,
        arrived=one.arrived,
        intervals=one.intervals,
        alone=one.alone,
        preferred_at=one.preferred_at,
    )


@given(recordings_of_intervals(uploads=True))
def test_with_a_recording_in_every_copy_or_in_none_the_order_is_the_one_of_before(
    drawn: list[Recording],
) -> None:
    every = [replace(one, recording=True) for one in drawn]
    none = [replace(one, recording=False) for one in drawn]

    assert find_duplicates(every) == find_duplicates([without_the_field(one) for one in drawn])
    assert find_duplicates(every) == find_duplicates(none)
    assert_the_copies_that_count_are_the_first_by(the_preference_between_recordings, every)


@given(recordings_of_intervals(uploads=True, without=True))
def test_the_copy_that_counts_holds_a_recording_when_any_copy_does(
    drawn: list[Recording],
) -> None:
    """The athlete chose none of them: left as drawn, almost every group would hold a choice."""
    unchosen = [replace(one, preferred_at=None) for one in drawn]
    verdicts = find_duplicates(unchosen)

    groups: dict[uuid.UUID, list[Recording]] = {}
    for one in unchosen:
        if (group_id := verdicts[one.id].group_id) is not None:
            groups.setdefault(group_id, []).append(one)
    for copies in groups.values():
        (kept,) = [one for one in copies if verdicts[one.id].is_canonical]
        assert kept.recording == any(one.recording for one in copies)


# --- the copies marked --------------------------------------------------------------------------


NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)


def an_upload_and_its_copy(engine: Engine, **streams: Any) -> uuid.UUID:
    """A run uploaded, and Intervals.icu's copy of the same time. The athlete's id."""
    athlete_id = an_athlete(engine)
    uploaded: FileRecording = the_one(run())
    store(engine, athlete_id, uploaded)
    with Session(engine) as session, session.begin():
        session.add(
            Activity(
                athlete_id=athlete_id,
                origin=INTERVALS,
                intervals_id="i900001",
                sport=uploaded.sport,
                type=uploaded.type,
                start_time=uploaded.start,
                local_date=uploaded.local_date,
                elapsed_seconds=uploaded.elapsed_seconds,
                average_heartrate=uploaded.average_heart_rate,
                raw={},
                **streams,
            )
        )
    return athlete_id


def counting_after_a_pass(engine: Engine, athlete_id: uuid.UUID) -> list[str]:
    """Where the copy that counts is from, with the two in one group."""
    with Session(engine) as session, session.begin():
        mark_duplicates(session, athlete_id)
    with Session(engine) as session:
        both = session.scalars(select(Activity)).all()
    assert len(both) == 2
    assert len({one.dedup_group_id for one in both} - {None}) == 1
    return [one.origin for one in both if one.is_canonical]


@pytest.mark.db
@pytest.mark.parametrize(
    "streams",
    [{"streams_error": "HTTP 404"}, {"streams_fetched_at": NOW}],
    ids=["refused", "read and empty"],
)
def test_an_upload_counts_beside_a_copy_of_intervals_without_its_recording(
    engine: Engine, streams: dict[str, Any]
) -> None:
    assert counting_after_a_pass(engine, an_upload_and_its_copy(engine, **streams)) == [FILE]


@pytest.mark.db
def test_a_copy_whose_recording_was_not_asked_for_yet_counts_until_it_is_refused(
    engine: Engine,
) -> None:
    athlete_id = an_upload_and_its_copy(engine)
    assert counting_after_a_pass(engine, athlete_id) == [INTERVALS]

    with engine.begin() as connection:
        connection.execute(
            update(Activity).where(Activity.origin == INTERVALS).values(streams_error="HTTP 404")
        )

    assert counting_after_a_pass(engine, athlete_id) == [FILE]
