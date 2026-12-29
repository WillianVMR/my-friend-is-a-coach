"""The rules of a check-in, with no database (spec 4.1). Every answer here is made up."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import get_args

import pytest

from app.athlete.check_in import (
    ASK_DAYS,
    ASKED_SPORTS,
    EFFORT_MAX,
    EFFORT_MIN,
    EFFORT_OUT_OF_RANGE,
    FEELS,
    KEPT,
    NOTHING_ANSWERED,
    REASON_AFTER,
    REASONS,
    SET_ASIDE,
    Answer,
    Feel,
    Given,
    NotNow,
    Rating,
    Reason,
    Recording,
    Refused,
    check,
    check_in_state,
    held_by,
    reasons_in_order,
)
from app.ingestion.sport import Sport

TODAY = date(2026, 12, 1)
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)


def rated(
    effort: int | None = None, feel: Feel | None = None, reasons: tuple[Reason, ...] = ()
) -> Rating:
    return Rating(effort=effort, feel=feel, reasons=reasons)


def recording(
    day: date = TODAY,
    *,
    sport: Sport = "bike",
    counts: bool = True,
    group: uuid.UUID | None = None,
) -> Recording:
    return Recording(id=uuid.uuid7(), sport=sport, day=day, counts=counts, group=group)


def given(one: Recording, effort: int, at: datetime = NOW) -> Given:
    return Given(activity_id=one.id, group=one.group, answer=Answer(rated(effort), at))


# --- what may be said -------------------------------------------------------------------------


def test_the_words_offered_are_the_words_taken() -> None:
    assert get_args(Feel) == FEELS
    assert get_args(Reason) == REASONS
    assert set(REASON_AFTER) < set(FEELS)


def test_the_reasons_are_kept_in_their_order_each_once() -> None:
    assert reasons_in_order(["pain", "tired", "pain", "too_hard"]) == ("too_hard", "tired", "pain")
    assert reasons_in_order(list(reversed(REASONS))) == REASONS
    assert reasons_in_order([]) == ()


@pytest.mark.parametrize(
    "rating",
    [
        rated(EFFORT_MIN),
        rated(EFFORT_MAX),
        rated(None, "strong"),
        rated(6, "weak", ("ill",)),
        # A reason with a feel that asks for none, and with no feel at all.
        rated(4, "good", ("heat",)),
        rated(4, None, ("no_time",)),
    ],
)
def test_an_effort_or_a_feel_is_an_answer(rating: Rating) -> None:
    check(rating, counts=True)


@pytest.mark.parametrize("effort", [EFFORT_MIN - 1, EFFORT_MAX + 1, -3])
def test_an_effort_out_of_its_bounds_is_refused(effort: int) -> None:
    with pytest.raises(Refused) as refused:
        check(rated(effort, "good"), counts=True)
    assert refused.value.sentence == EFFORT_OUT_OF_RANGE


@pytest.mark.parametrize("rating", [rated(), rated(reasons=("tired",))])
def test_neither_an_effort_nor_a_feel_is_no_answer(rating: Rating) -> None:
    with pytest.raises(Refused) as refused:
        check(rating, counts=True)
    assert refused.value.sentence == NOTHING_ANSWERED


@pytest.mark.parametrize("rating", [rated(5), rated(EFFORT_MAX + 1), rated()])
def test_a_copy_set_aside_is_refused_before_anything_of_the_answer(rating: Rating) -> None:
    with pytest.raises(NotNow) as refused:
        check(rating, counts=False)
    assert refused.value.sentence == SET_ASIDE


def test_an_effort_out_of_its_bounds_is_refused_before_nothing_else_answered() -> None:
    with pytest.raises(Refused) as refused:
        check(rated(EFFORT_MAX + 1), counts=True)
    assert refused.value.sentence == EFFORT_OUT_OF_RANGE


def test_what_a_page_says_has_its_full_stop_and_what_is_only_refused_has_none() -> None:
    assert EFFORT_OUT_OF_RANGE == "The effort is a whole number from 1 to 10"
    for sentence in (EFFORT_OUT_OF_RANGE, NOTHING_ANSWERED):
        assert not sentence.endswith(".")
    for sentence in (SET_ASIDE, KEPT):
        assert sentence.endswith(".")


# --- the state --------------------------------------------------------------------------------


@pytest.mark.parametrize("sport", ASKED_SPORTS)
@pytest.mark.parametrize(
    ("days_ago", "state"),
    [(-1, "asked"), (0, "asked"), (ASK_DAYS - 1, "asked"), (ASK_DAYS, "none"), (400, "none")],
)
def test_a_workout_with_no_answer_is_asked_about_for_seven_days(
    sport: Sport, days_ago: int, state: str
) -> None:
    one = recording(TODAY - timedelta(days=days_ago), sport=sport)

    assert check_in_state(one, answered=False, today=TODAY) == state


def test_the_days_asked_about_are_today_and_the_six_before() -> None:
    assert ASK_DAYS == 7
    asked = [
        day
        for day in (TODAY - timedelta(days=back) for back in range(10))
        if check_in_state(recording(day), answered=False, today=TODAY) == "asked"
    ]
    assert (asked[0], asked[-1], len(asked)) == (TODAY, date(2026, 11, 25), 7)


def test_another_sport_is_not_asked_about() -> None:
    assert check_in_state(recording(sport="other"), answered=False, today=TODAY) == "none"


@pytest.mark.parametrize("sport", [*ASKED_SPORTS, "other"])
@pytest.mark.parametrize("days_ago", [0, 400])
def test_a_workout_with_an_answer_is_given_whatever_its_sport_and_day(
    sport: Sport, days_ago: int
) -> None:
    one = recording(TODAY - timedelta(days=days_ago), sport=sport)

    assert check_in_state(one, answered=True, today=TODAY) == "given"


@pytest.mark.parametrize("answered", [True, False])
def test_a_copy_set_aside_is_neither_asked_about_nor_given(answered: bool) -> None:
    assert check_in_state(recording(counts=False), answered=answered, today=TODAY) == "set_aside"


# --- which recording holds the answer ---------------------------------------------------------


def test_the_answer_is_its_own_before_a_newer_one_of_a_copy() -> None:
    group = uuid.uuid7()
    counting, copy = recording(group=group), recording(group=group, counts=False)
    rows = [given(copy, 9, NOW), given(counting, 4, NOW - timedelta(days=1))]

    found = held_by(counting, rows)

    assert found is not None
    assert found.rating.effort == 4


def test_with_none_of_its_own_the_newest_among_its_copies() -> None:
    group = uuid.uuid7()
    counting = recording(group=group)
    older, newer = (recording(group=group, counts=False) for _ in range(2))
    rows = [given(newer, 8, NOW), given(older, 3, NOW - timedelta(hours=1))]

    for order in (rows, rows[::-1]):
        found = held_by(counting, order)
        assert found is not None
        assert found.rating.effort == 8


def test_an_answer_of_another_workout_is_not_its_own() -> None:
    alone, another = recording(), recording()
    grouped = recording(group=uuid.uuid7())
    rows = [given(another, 5), given(recording(group=uuid.uuid7()), 6)]

    assert held_by(alone, rows) is None
    assert held_by(grouped, rows) is None


def test_a_copy_set_aside_holds_no_answer_even_with_a_row_of_its_own() -> None:
    copy = recording(counts=False, group=uuid.uuid7())

    assert held_by(copy, [given(copy, 5)]) is None
