"""The rules of a check-in, with no database (spec 4.1). Every answer here is made up."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import get_args

import pytest

from app.athlete.check_in import (
    ASK_DAYS,
    ASKED_SPORTS,
    CARBS_MAX,
    CARBS_MIN,
    CARBS_OUT_OF_RANGE,
    EFFORT_MAX,
    EFFORT_MIN,
    EFFORT_OUT_OF_RANGE,
    FEELS,
    GUT_MAX,
    GUT_MIN,
    GUT_OUT_OF_RANGE,
    KEPT,
    NOTHING_ANSWERED,
    REASON_AFTER,
    REASONS,
    SET_ASIDE,
    Answer,
    Feel,
    Fuelled,
    FuelTyped,
    Given,
    NotNow,
    Rating,
    Reason,
    Recording,
    Refused,
    check,
    check_in_state,
    fuel_held_by,
    fuel_kept,
    held_by,
    reasons_in_order,
    reasons_kept,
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


def took(carbs_g: int | None = None, gut: int | None = None) -> Fuelled:
    return Fuelled(carbs_g=carbs_g, gut=gut)


NO_FUEL = took()


def typed(carbs_g: float | None = None, gut: int | None = None) -> FuelTyped:
    return FuelTyped(carbs_g=carbs_g, gut=gut)


NONE_TYPED = typed()


def given(one: Recording, effort: int | None, at: datetime = NOW, fuel: Fuelled = NO_FUEL) -> Given:
    return Given(activity_id=one.id, group=one.group, answer=Answer(rated(effort), fuel, at))


# --- what may be said -------------------------------------------------------------------------


def test_the_words_offered_are_the_words_taken() -> None:
    assert get_args(Feel) == FEELS
    assert get_args(Reason) == REASONS
    assert set(REASON_AFTER) < set(FEELS)


def test_the_reasons_are_kept_in_their_order_each_once() -> None:
    assert reasons_in_order(["pain", "tired", "pain", "too_hard"]) == ("too_hard", "tired", "pain")
    assert reasons_in_order(list(reversed(REASONS))) == REASONS
    assert reasons_in_order([]) == ()


def test_reasons_are_kept_with_an_effort_or_a_feel_and_dropped_without() -> None:
    for rating in (rated(5, reasons=("ill",)), rated(None, "good", ("ill",))):
        assert reasons_kept(rating) == ("ill",)
    assert reasons_kept(rated(reasons=("ill", "heat"))) == ()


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
    check(rating, NONE_TYPED, counts=True)


@pytest.mark.parametrize(
    "fuel",
    [typed(CARBS_MIN), typed(CARBS_MAX), typed(gut=GUT_MIN), typed(gut=GUT_MAX), typed(85, 3)],
    ids=str,
)
@pytest.mark.parametrize("rating", [rated(), rated(reasons=("ill",)), rated(5)], ids=str)
def test_what_was_taken_may_be_said_alone_and_zero_is_an_answer(
    rating: Rating, fuel: FuelTyped
) -> None:
    check(rating, fuel, counts=True)


@pytest.mark.parametrize("effort", [EFFORT_MIN - 1, EFFORT_MAX + 1, -3])
def test_an_effort_out_of_its_bounds_is_refused(effort: int) -> None:
    with pytest.raises(Refused) as refused:
        check(rated(effort, "good"), NONE_TYPED, counts=True)
    assert refused.value.sentence == EFFORT_OUT_OF_RANGE


@pytest.mark.parametrize("rating", [rated(), rated(reasons=("tired",))])
def test_no_effort_no_feel_and_nothing_taken_is_no_answer(rating: Rating) -> None:
    with pytest.raises(Refused) as refused:
        check(rating, NONE_TYPED, counts=True)
    assert refused.value.sentence == NOTHING_ANSWERED


@pytest.mark.parametrize("rating", [rated(5), rated(EFFORT_MAX + 1), rated()])
def test_a_copy_set_aside_is_refused_before_anything_of_the_answer(rating: Rating) -> None:
    with pytest.raises(NotNow) as refused:
        check(rating, typed(CARBS_MAX + 1, GUT_MAX + 1), counts=False)
    assert refused.value.sentence == SET_ASIDE


TOO_MUCH, TOO_BAD = CARBS_MAX + 1, GUT_MAX + 1


@pytest.mark.parametrize(
    ("rating", "fuel", "sentence"),
    [
        (rated(), typed(CARBS_MIN - 1), CARBS_OUT_OF_RANGE),
        (rated(), typed(TOO_MUCH), CARBS_OUT_OF_RANGE),
        # Not whole, or no number to count with.
        *(
            (rated(), typed(grams, TOO_BAD), CARBS_OUT_OF_RANGE)
            for grams in (50.5, 0.5, float("nan"), float("inf"), float("-inf"))
        ),
        (rated(EFFORT_MAX + 1), typed(50.5), EFFORT_OUT_OF_RANGE),
        (rated(), typed(gut=GUT_MIN - 1), GUT_OUT_OF_RANGE),
        (rated(), typed(gut=TOO_BAD), GUT_OUT_OF_RANGE),
        # Whatever else was answered.
        (rated(5, "good"), typed(TOO_MUCH, 2), CARBS_OUT_OF_RANGE),
        (rated(5, "good"), typed(60, TOO_BAD), GUT_OUT_OF_RANGE),
        # Each before the ones after it.
        (rated(EFFORT_MAX + 1), NONE_TYPED, EFFORT_OUT_OF_RANGE),
        (rated(EFFORT_MAX + 1), typed(TOO_MUCH), EFFORT_OUT_OF_RANGE),
        (rated(EFFORT_MAX + 1), typed(gut=TOO_BAD), EFFORT_OUT_OF_RANGE),
        (rated(), typed(TOO_MUCH, TOO_BAD), CARBS_OUT_OF_RANGE),
    ],
    ids=str,
)
def test_what_is_out_of_its_bounds_is_refused_in_order(
    rating: Rating, fuel: FuelTyped, sentence: str
) -> None:
    with pytest.raises(Refused) as refused:
        check(rating, fuel, counts=True)
    assert refused.value.sentence == sentence


def test_what_a_page_says_has_its_full_stop_and_what_is_only_refused_has_none() -> None:
    assert EFFORT_OUT_OF_RANGE == "The effort is a whole number from 1 to 10"
    assert CARBS_OUT_OF_RANGE == (
        "The carbohydrate taken is a whole number of grams from 0 to 2000"
    )
    assert GUT_OUT_OF_RANGE == "How your gut felt is a whole number from 0 to 10"
    assert NOTHING_ANSWERED == "Answer the effort or how it felt, or log what you took"
    for sentence in (EFFORT_OUT_OF_RANGE, CARBS_OUT_OF_RANGE, GUT_OUT_OF_RANGE, NOTHING_ANSWERED):
        assert not sentence.endswith(".")
    for sentence in (SET_ASIDE, KEPT):
        assert sentence.endswith(".")


def test_whole_grams_written_with_a_decimal_are_kept_whole() -> None:
    check(rated(), typed(50.0), counts=True)
    kept = fuel_kept(typed(50.0, 3))

    assert (kept, type(kept.carbs_g)) == (took(50, 3), int)
    assert fuel_kept(NONE_TYPED) == NO_FUEL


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


# --- what was taken, which is no answer to how it went -----------------------------------------


def test_a_row_of_what_was_taken_alone_is_no_answer() -> None:
    alone = recording()
    row = given(alone, None, fuel=took(80, 2))

    assert held_by(alone, [row]) is None
    assert fuel_held_by(alone, [row]) == took(80, 2)


def test_what_was_taken_hides_no_answer_of_a_copy() -> None:
    group = uuid.uuid7()
    counting = recording(group=group)
    older, newer = (recording(group=group, counts=False) for _ in range(2))
    rows = [
        given(counting, None, NOW, took(80)),
        given(newer, None, NOW, took(50)),
        given(older, 7, NOW - timedelta(days=1), took(30)),
    ]

    for order in (rows, rows[::-1]):
        found = held_by(counting, order)
        assert found is not None
        assert found.rating.effort == 7
        assert fuel_held_by(counting, order) == took(80)


def test_what_was_taken_is_its_own_else_the_newest_of_its_copies() -> None:
    group = uuid.uuid7()
    counting = recording(group=group)
    older, newer = (recording(group=group, counts=False) for _ in range(2))
    rows = [
        given(counting, 6),
        given(older, None, NOW - timedelta(hours=1), took(30)),
        given(newer, 4, NOW, took(gut=0)),
    ]

    for order in (rows, rows[::-1]):
        assert fuel_held_by(counting, order) == took(gut=0)
        assert fuel_held_by(recording(), order) is None
    assert fuel_held_by(counting, rows[:1]) is None


def test_a_copy_set_aside_holds_nothing_taken_even_with_a_row_of_its_own() -> None:
    copy = recording(counts=False, group=uuid.uuid7())

    assert fuel_held_by(copy, [given(copy, None, fuel=took(80))]) is None
