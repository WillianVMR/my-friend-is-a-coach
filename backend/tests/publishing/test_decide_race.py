"""What a publish would do with the legs of race days, and what the race-day page says of
each (spec 10.6, 14.2; step B2 of stage 5, part 2). Pure: made-up events, thresholds and
rows, no database.

Today is Wednesday 13 January 2027: the window runs from the 13th to 13 + 13 = the 26th,
both included.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime

from app.planner import race
from app.planner.model import Snapshot
from app.publishing.decide_race import (
    CANNOT_LEG,
    PUBLISHED_SENTENCES,
    RaceToPublish,
    StoredLeg,
    leg_published,
    race_day_published,
    what_to_publish_legs,
)
from app.publishing.events import sent_hash
from app.publishing.race import NO_RANGE, CannotSend, leg_event, leg_external_id, leg_name

TODAY = date(2027, 1, 13)
LAST_DAY = date(2027, 1, 26)
SENT_AT = datetime(2027, 1, 10, 12, 0, tzinfo=UTC)

EVERY = Snapshot(ftp=240, lthr=158, threshold_pace=280, css=110, run_lthr=166)

HALF_ID = uuid.UUID("019a8f2e-7b10-7c3e-9d41-000000000001")
TEN_ID = uuid.UUID("019a8f2e-7b10-7c3e-9d41-000000000002")
RIDE_ID = uuid.UUID("019a8f2e-7b10-7c3e-9d41-000000000003")


@dataclass(frozen=True)
class Event:
    """A made-up event, as a stored goal holds it."""

    discipline: str
    format: str | None = None
    swim_m: int | None = None
    bike_m: int | None = None
    run_m: int | None = None
    distance_m: int | None = None
    duration_s: int | None = None


HALF = Event("triathlon", "half", 1_900, 90_000, 21_100, 113_000)
TEN = Event("running", distance_m=10_000)
# A cycling event with only a distance: no row, no range.
RIDE_BY_DISTANCE = Event("cycling", distance_m=100_000)


def half(day: date = date(2027, 1, 24), snapshot: Snapshot = EVERY) -> RaceToPublish:
    return RaceToPublish(
        HALF_ID, "Made-up Bay Half", day, "triathlon", race.race_day(HALF, snapshot).legs
    )


def ten(day: date = date(2027, 1, 17), snapshot: Snapshot = EVERY) -> RaceToPublish:
    return RaceToPublish(
        TEN_ID, "Made-up Riverside 10K", day, "running", race.race_day(TEN, snapshot).legs
    )


def row_of(made: RaceToPublish, place: int, *, hash: str | None = None) -> StoredLeg:
    """The row a publish stores of a leg sent as it is now, or with another hash."""
    leg = made.legs[place - 1]
    event = leg_event(
        made.goal_id, made.event_name, made.day, place, leg, discipline=made.discipline
    )
    assert not isinstance(event, CannotSend)
    return StoredLeg(
        id=uuid.uuid7(),
        goal_id=made.goal_id,
        leg=place,
        remote_event_id=5_000 + place,
        external_id=leg_external_id(made.goal_id, place),
        day=made.day,
        sport=leg.sport,
        event_name=made.event_name,
        name=leg_name(made.event_name, leg.sport),
        published_hash=sent_hash(event) if hash is None else hash,
        published_at=SENT_AT,
    )


def actions(
    today: date, races: list[RaceToPublish], rows: list[StoredLeg]
) -> list[tuple[uuid.UUID, int, str]]:
    return [
        (one.goal_id, one.leg, one.action) for one in what_to_publish_legs(today, races, rows).legs
    ]


# --- each action ------------------------------------------------------------------------------


def test_legs_never_sent_are_created_with_their_events_and_hashes() -> None:
    made = half()

    found = what_to_publish_legs(TODAY, [made], [])

    assert [(one.leg, one.sport, one.action) for one in found.legs] == [
        (1, "swim", "create"),
        (2, "bike", "create"),
        (3, "run", "create"),
    ]
    for place, one in enumerate(found.legs, start=1):
        assert one.event == leg_event(
            HALF_ID, made.event_name, made.day, place, made.legs[place - 1], discipline="triathlon"
        )
        assert one.event is not None
        assert one.hash == sent_hash(one.event)
        assert one.name == f"Made-up Bay Half · {('Swim', 'Ride', 'Run')[place - 1]}"
        assert (one.stored, one.cannot_sentence) == (None, None)
    assert found.pending is True
    assert len(found.create) == 3


def test_legs_sent_as_they_are_now_are_unchanged_and_nothing_is_pending() -> None:
    made = half()
    rows = [row_of(made, place) for place in (1, 2, 3)]

    found = what_to_publish_legs(TODAY, [made], rows)

    assert [one.action for one in found.legs] == ["unchanged"] * 3
    assert found.pending is False


def test_a_triathlons_swim_is_sent_in_open_water() -> None:
    """The athlete's answer of 2026-12-21 (R404): a triathlon's swim is open water."""
    (swim, *_) = what_to_publish_legs(TODAY, [half()], []).legs

    assert swim.event is not None
    assert (swim.event.type, swim.event.indoor) == ("OpenWaterSwim", False)


def test_a_threshold_changed_since_the_legs_were_sent_updates_the_legs_it_reaches() -> None:
    """The FTP from 240 to 250 W: the ride's power line moves (its step is in shares of the
    LTHR, which stay), the swim and the run stay as sent."""
    rows = [row_of(half(), place) for place in (1, 2, 3)]
    changed = half(snapshot=replace(EVERY, ftp=250))

    found = what_to_publish_legs(TODAY, [changed], rows)

    assert [one.action for one in found.legs] == ["unchanged", "update", "unchanged"]
    (update,) = found.update
    assert update.stored == rows[1]
    assert update.event is not None
    assert update.hash == sent_hash(update.event)


def test_a_race_moved_to_another_day_of_the_window_updates_its_legs_in_place() -> None:
    """The upsert on the same external_id moves the event: nothing is removed."""
    rows = [row_of(half(), place) for place in (1, 2, 3)]

    found = what_to_publish_legs(TODAY, [half(day=date(2027, 1, 25))], rows)

    assert [one.action for one in found.legs] == ["update"] * 3
    assert found.remove == ()


def test_a_leg_whose_threshold_is_missing_cannot_be_sent_and_says_so() -> None:
    made = ten(snapshot=replace(EVERY, threshold_pace=None))

    (one,) = what_to_publish_legs(TODAY, [made], []).legs

    assert (one.action, one.cannot_sentence, one.event, one.hash) == (
        "cannot",
        CANNOT_LEG,
        None,
        None,
    )
    assert one.name == "Made-up Riverside 10K · Run"


def test_a_leg_with_no_range_cannot_be_sent_with_its_own_sentence() -> None:
    made = RaceToPublish(
        RIDE_ID,
        "Made-up Century",
        date(2027, 1, 20),
        "cycling",
        race.race_day(RIDE_BY_DISTANCE, EVERY).legs,
    )

    (one,) = what_to_publish_legs(TODAY, [made], []).legs

    assert (one.action, one.cannot_sentence) == ("cannot", NO_RANGE)


def test_a_leg_sent_that_now_cannot_be_is_left_as_it_is_not_removed() -> None:
    row = row_of(ten(), 1)

    (one,) = what_to_publish_legs(
        TODAY, [ten(snapshot=replace(EVERY, threshold_pace=None))], [row]
    ).legs

    assert (one.action, one.stored) == ("cannot", row)


# --- removed ----------------------------------------------------------------------------------


def test_a_race_no_longer_in_the_list_has_its_legs_removed_by_what_was_stored() -> None:
    """Set aside, deleted, no longer in force, or moved outside the window: the caller
    hands no race for it, and every row whose day is today or later is removed."""
    rows = [row_of(half(), place) for place in (1, 2, 3)]

    found = what_to_publish_legs(TODAY, [], rows)

    assert [(one.leg, one.action, one.stored) for one in found.legs] == [
        (1, "remove", rows[0]),
        (2, "remove", rows[1]),
        (3, "remove", rows[2]),
    ]
    assert [(one.name, one.day, one.sport) for one in found.legs] == [
        (row.name, row.day, row.sport) for row in rows
    ]
    assert found.pending is True


def test_a_race_moved_beyond_the_window_has_its_legs_removed() -> None:
    rows = [row_of(half(), place) for place in (1, 2, 3)]

    found = what_to_publish_legs(TODAY, [half(day=date(2027, 1, 27))], rows)

    assert [one.action for one in found.legs] == ["remove"] * 3


def test_a_race_with_fewer_legs_now_has_the_others_removed() -> None:
    """The half, sent, made a 10 km run under the same goal: its first leg is now a run."""
    rows = [row_of(half(), place) for place in (1, 2, 3)]
    run = RaceToPublish(
        HALF_ID, "Made-up Bay Half", date(2027, 1, 24), "running", race.race_day(TEN, EVERY).legs
    )

    found = what_to_publish_legs(TODAY, [run], rows)

    assert [(one.leg, one.sport, one.action) for one in found.legs] == [
        (1, "run", "update"),
        (2, "bike", "remove"),
        (3, "run", "remove"),
    ]


def test_a_row_of_a_day_gone_by_is_left_as_it_is_and_listed_nowhere() -> None:
    raced = half(day=date(2027, 1, 12))
    rows = [row_of(raced, place) for place in (1, 2, 3)]

    assert what_to_publish_legs(TODAY, [], rows).legs == ()


# --- the window and the order -----------------------------------------------------------------


def test_only_races_inside_the_window_are_looked_at() -> None:
    assert actions(TODAY, [half(day=TODAY), ten(day=LAST_DAY)], []) == [
        (HALF_ID, 1, "create"),
        (HALF_ID, 2, "create"),
        (HALF_ID, 3, "create"),
        (TEN_ID, 1, "create"),
    ]
    assert actions(TODAY, [half(day=date(2027, 1, 27)), ten(day=date(2027, 1, 12))], []) == []


def test_legs_are_in_the_order_day_event_name_leg() -> None:
    """The 10K on the 17th before the half on the 24th; on one day, by the event's name."""
    same_day = RaceToPublish(
        uuid.UUID("019a8f2e-7b10-7c3e-9d41-000000000009"),
        "A made-up aquathlon",
        date(2027, 1, 24),
        "running",
        race.race_day(TEN, EVERY).legs,
    )

    found = what_to_publish_legs(TODAY, [half(), same_day, ten()], [])

    assert [(one.event_name, one.leg) for one in found.legs] == [
        ("Made-up Riverside 10K", 1),
        ("A made-up aquathlon", 1),
        ("Made-up Bay Half", 1),
        ("Made-up Bay Half", 2),
        ("Made-up Bay Half", 3),
    ]


# --- what the race-day page says --------------------------------------------------------------


def test_the_page_says_sent_changed_and_not_sent_inside_the_window() -> None:
    made = half()
    rows = [row_of(made, 1), row_of(made, 2, hash="0" * 64)]

    said = race_day_published(
        TODAY, HALF_ID, made.event_name, made.day, "triathlon", made.legs, rows
    )

    assert [(one.published, one.published_at, one.sentence) for one in said] == [
        ("sent", SENT_AT, PUBLISHED_SENTENCES["sent"]),
        ("changed", SENT_AT, PUBLISHED_SENTENCES["changed"]),
        ("not_sent", None, PUBLISHED_SENTENCES["not_sent"]),
    ]


def test_the_page_says_too_far_beyond_the_window_and_cannot_whatever_the_day() -> None:
    far = half(day=date(2027, 6, 13))
    missing = ten(day=date(2027, 6, 13), snapshot=replace(EVERY, threshold_pace=None))

    (one, *_) = race_day_published(
        TODAY, HALF_ID, far.event_name, far.day, "triathlon", far.legs, []
    )
    (run,) = race_day_published(
        TODAY, TEN_ID, missing.event_name, missing.day, "running", missing.legs, []
    )

    assert (one.published, one.published_at, one.sentence) == (
        "too_far",
        None,
        PUBLISHED_SENTENCES["too_far"],
    )
    assert (run.published, run.sentence) == ("cannot", PUBLISHED_SENTENCES["cannot"])


def test_the_page_says_cannot_with_piece_1s_sentence_for_a_leg_with_no_range() -> None:
    (leg,) = race.race_day(RIDE_BY_DISTANCE, EVERY).legs

    said = leg_published(
        TODAY, RIDE_ID, "Made-up Century", date(2027, 1, 20), 1, leg, None, discipline="cycling"
    )

    assert (said.published, said.sentence) == ("cannot", NO_RANGE)


def test_the_page_reads_only_the_rows_of_its_own_goal() -> None:
    made = ten()
    other = replace(row_of(half(), 1), leg=1)

    (said,) = race_day_published(
        TODAY, TEN_ID, made.event_name, made.day, "running", made.legs, [other]
    )

    assert said.published == "not_sent"
