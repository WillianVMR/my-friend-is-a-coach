"""The rules of a workout's conditions, with no database (spec 4.1). All of it is made up."""

import math
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest

from app.athlete.check_in import NotNow, Recording, Refused
from app.athlete.conditions import (
    ALTITUDE_FROM_MAX,
    ALTITUDE_FROM_MIN,
    ALTITUDE_FROM_OUT_OF_RANGE,
    HOT_FROM_OUT_OF_RANGE,
    NO_LINES,
    NOTHING,
    SET_ASIDE,
    TEMPERATURE_MAX,
    TEMPERATURE_MIN,
    TEMPERATURE_OUT_OF_RANGE,
    Conditions,
    Given,
    Lines,
    Mark,
    Said,
    Stored,
    check,
    check_lines,
    conditions_of,
    held_by,
    whole,
)
from app.ingestion.sport import Sport

NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)

NOT_MARKED = Mark(marked=False, by=None, removed=False)
BY_HAND = Mark(marked=True, by="hand", removed=False)
BY_CHECK_IN = Mark(marked=True, by="check_in", removed=False)
BY_NUMBER = Mark(marked=True, by="number", removed=False)
REMOVED = Mark(marked=False, by=None, removed=True)


def stored(
    device: float | None = None,
    weather: float | None = None,
    altitude: float | None = None,
    *,
    indoor: bool | None = False,
) -> Stored:
    return Stored(
        average_temp=device,
        average_weather_temp=weather,
        average_altitude=altitude,
        indoor=indoor,
    )


def shown(
    one: Stored,
    said: Said = NOTHING,
    *,
    heat: bool = False,
    lines: Lines = NO_LINES,
    sport: Sport = "bike",
) -> Conditions:
    return conditions_of(one, said, heat_in_check_in=heat, lines=lines, sport=sport)


def temperature(one: Stored, said: Said = NOTHING) -> tuple[int | None, str | None]:
    found = shown(one, said)
    return found.temperature_c, found.temperature_source


# --- the numbers ------------------------------------------------------------------------------


def test_an_activity_with_nothing_stored_and_nothing_said_shows_nothing() -> None:
    assert shown(stored()) == Conditions(
        temperature_c=None,
        temperature_source=None,
        altitude_m=None,
        hot=NOT_MARKED,
        at_altitude=NOT_MARKED,
        said=Said(hot=None, at_altitude=None, temperature_c=None, said_at=None),
    )


def test_the_temperature_is_the_first_there_is_in_its_order() -> None:
    typed = Said(temperature_c=30)

    assert temperature(stored(27.0, 24.0), typed) == (30, "typed")
    assert temperature(stored(27.0, 24.0)) == (24, "weather")
    assert temperature(stored(27.0)) == (27, "device")
    assert temperature(stored(), typed) == (30, "typed")


def test_nought_is_a_temperature_and_an_altitude() -> None:
    assert temperature(stored(27.0, 24.0), Said(temperature_c=0)) == (0, "typed")
    assert temperature(stored(27.0, 0.0)) == (0, "weather")
    assert shown(stored(altitude=0.0)).altitude_m == 0


def test_the_weathers_temperature_is_not_read_indoors() -> None:
    assert temperature(stored(27.0, 24.0, indoor=True)) == (27, "device")
    assert temperature(stored(weather=24.0, indoor=True)) == (None, None)
    assert temperature(stored(weather=24.0, indoor=True), Said(temperature_c=30)) == (30, "typed")


def test_the_altitude_is_not_shown_indoors() -> None:
    assert shown(stored(altitude=812.4)).altitude_m == 812
    assert shown(stored(altitude=812.4, indoor=True)).altitude_m is None


def test_an_activity_not_known_to_be_indoors_is_read_as_one_outdoors() -> None:
    one = stored(27.0, 24.0, 812.4, indoor=None)

    assert temperature(one) == (24, "weather")
    assert shown(one).altitude_m == 812


@pytest.mark.parametrize(
    ("value", "rounded"),
    [
        (21.4, 21),
        (21.5, 22),
        (22.5, 23),
        (0.5, 1),
        (-0.5, 0),
        (-1.5, -1),
        (-2.5, -2),
        (-2.51, -3),
        (-2.4, -2),
        (-3.0, -3),
        # The last number below a half, which half added to it would carry to 1.
        (math.nextafter(0.5, 0), 0),
    ],
)
def test_a_half_goes_up_below_zero_too(value: float, rounded: int) -> None:
    assert whole(value) == rounded
    assert temperature(stored(value)) == (rounded, "device")
    assert temperature(stored(weather=value)) == (rounded, "weather")
    assert shown(stored(altitude=value)).altitude_m == rounded


# --- the marks --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("hand", "heat", "mark"),
    [
        (None, False, NOT_MARKED),
        (None, True, Mark(marked=True, by="check_in", removed=False)),
        (True, False, BY_HAND),
        (True, True, BY_HAND),
        # Removed only when something else would mark it.
        (False, False, NOT_MARKED),
        (False, True, Mark(marked=False, by=None, removed=True)),
    ],
)
def test_the_hand_wins_both_ways_over_the_check_in(
    hand: bool | None, heat: bool, mark: Mark
) -> None:
    found = shown(stored(), Said(hot=hand), heat=heat)

    assert found.hot == mark
    # Heat says nothing of altitude.
    assert found.at_altitude == NOT_MARKED


@pytest.mark.parametrize(
    ("hand", "mark"), [(None, NOT_MARKED), (True, BY_HAND), (False, NOT_MARKED)]
)
def test_the_hand_marks_altitude_with_no_number_set(hand: bool | None, mark: Mark) -> None:
    found = shown(stored(altitude=3200.0), Said(at_altitude=hand))

    assert found.at_altitude == mark
    assert found.hot == NOT_MARKED


def test_no_number_marks_a_session_while_the_athlete_set_none() -> None:
    found = shown(stored(41.0, 39.0, 3200.0), Said(temperature_c=40))

    assert (found.hot, found.at_altitude) == (NOT_MARKED, NOT_MARKED)


def test_an_indoor_session_is_marked_by_hand_as_any_other() -> None:
    said = Said(hot=True, at_altitude=True, temperature_c=29, said_at=NOW)
    found = shown(stored(indoor=True), said)

    assert (found.hot, found.at_altitude) == (BY_HAND, BY_HAND)
    assert found.said == said


# --- the marks by the athlete's numbers -------------------------------------------------------

LINES = Lines(hot_from_c=28, altitude_from_m=1800)


@pytest.mark.parametrize(
    ("degrees", "mark"), [(27.4, NOT_MARKED), (27.5, BY_NUMBER), (28.0, BY_NUMBER), (35, BY_NUMBER)]
)
def test_a_ride_or_a_run_is_hot_from_the_number_up_by_the_temperature_shown(
    degrees: float, mark: Mark
) -> None:
    assert shown(stored(degrees), lines=LINES).hot == mark
    assert shown(stored(degrees), lines=LINES, sport="run").hot == mark


@pytest.mark.parametrize(
    ("metres", "mark"),
    [(1799.4, NOT_MARKED), (1799.5, BY_NUMBER), (1800.0, BY_NUMBER), (3000.0, BY_NUMBER)],
)
def test_a_session_is_at_altitude_from_the_number_up_by_the_altitude_shown(
    metres: float, mark: Mark
) -> None:
    sports: tuple[Sport, ...] = ("bike", "run", "swim", "other")
    for sport in sports:
        assert shown(stored(altitude=metres), lines=LINES, sport=sport).at_altitude == mark


def test_it_is_the_one_temperature_shown_whosever_it_is() -> None:
    # The device alone reaches the number, and the weather's is shown.
    assert shown(stored(33.0, 24.0), lines=LINES).hot == NOT_MARKED
    assert shown(stored(24.0, 33.0), lines=LINES).hot == BY_NUMBER
    assert shown(stored(33.0, 33.0), Said(temperature_c=20), lines=LINES).hot == NOT_MARKED
    assert shown(stored(20.0, 20.0), Said(temperature_c=28), lines=LINES).hot == BY_NUMBER


def test_no_number_marks_a_session_with_nothing_measured() -> None:
    lowest = Lines(hot_from_c=TEMPERATURE_MIN, altitude_from_m=ALTITUDE_FROM_MIN)
    found = shown(stored(), lines=lowest)

    assert (found.hot, found.at_altitude) == (NOT_MARKED, NOT_MARKED)


def test_a_number_of_nought_or_below_marks_as_any_other() -> None:
    assert shown(stored(0.0), lines=Lines(0, None)).hot == BY_NUMBER
    assert shown(stored(-5.0), lines=Lines(-5, None)).hot == BY_NUMBER
    assert shown(stored(-6.0), lines=Lines(-5, None)).hot == NOT_MARKED


def test_each_number_marks_alone() -> None:
    one = stored(35.0, altitude=2500.0)
    hot, high = (shown(one, lines=lines) for lines in (Lines(28, None), Lines(None, 1800)))

    assert (hot.hot, hot.at_altitude) == (BY_NUMBER, NOT_MARKED)
    assert (high.hot, high.at_altitude) == (NOT_MARKED, BY_NUMBER)


@pytest.mark.parametrize("sport", ["swim", "other"])
def test_no_temperature_marks_a_swim_or_another_sport(sport: Sport) -> None:
    one = stored(35.0, 35.0)

    assert shown(one, lines=LINES, sport=sport).hot == NOT_MARKED
    # The hand has nothing to remove, and the check-in and the hand mark it all the same.
    assert shown(one, Said(hot=False), lines=LINES, sport=sport).hot == NOT_MARKED
    assert shown(one, lines=LINES, sport=sport, heat=True).hot == BY_CHECK_IN
    assert shown(one, Said(hot=True), lines=LINES, sport=sport).hot == BY_HAND


@pytest.mark.parametrize("sport", ["bike", "run"])
def test_no_number_marks_a_session_known_to_be_indoors(sport: Sport) -> None:
    one = stored(35.0, 35.0, 2500.0, indoor=True)
    # A typed temperature is shown indoors, and marks nothing either.
    for said in (NOTHING, Said(temperature_c=40)):
        found = shown(one, said, lines=LINES, sport=sport)
        assert (found.hot, found.at_altitude) == (NOT_MARKED, NOT_MARKED)
    unknown = shown(stored(35.0, None, 2500.0, indoor=None), lines=LINES, sport=sport)
    assert (unknown.hot, unknown.at_altitude) == (BY_NUMBER, BY_NUMBER)


@pytest.mark.parametrize(
    ("hand", "heat", "reached", "mark"),
    [
        (None, False, True, BY_NUMBER),
        # The check-in is said before the number.
        (None, True, True, BY_CHECK_IN),
        (None, True, False, BY_CHECK_IN),
        (True, True, True, BY_HAND),
        (True, False, True, BY_HAND),
        (False, False, True, REMOVED),
        (False, True, True, REMOVED),
        (False, True, False, REMOVED),
        (False, False, False, NOT_MARKED),
    ],
)
def test_hot_is_the_hands_then_the_check_ins_then_the_numbers(
    hand: bool | None, heat: bool, reached: bool, mark: Mark
) -> None:
    one = stored(35.0 if reached else 20.0)

    assert shown(one, Said(hot=hand), heat=heat, lines=LINES).hot == mark


@pytest.mark.parametrize(
    ("hand", "reached", "mark"),
    [
        (None, True, BY_NUMBER),
        (True, True, BY_HAND),
        (True, False, BY_HAND),
        (False, True, REMOVED),
        (False, False, NOT_MARKED),
    ],
)
def test_at_altitude_is_the_hands_then_the_numbers(
    hand: bool | None, reached: bool, mark: Mark
) -> None:
    one = stored(altitude=2500.0 if reached else 100.0)

    assert shown(one, Said(at_altitude=hand), lines=LINES).at_altitude == mark


@pytest.mark.parametrize(
    ("hot", "altitude", "kept"),
    [
        (None, None, NO_LINES),
        (28.0, 1800.0, LINES),
        (TEMPERATURE_MIN, ALTITUDE_FROM_MIN, Lines(-40, 1)),
        (TEMPERATURE_MAX, ALTITUDE_FROM_MAX, Lines(60, 9000)),
    ],
)
def test_the_two_numbers_are_kept_whole(
    hot: float | None, altitude: float | None, kept: Lines
) -> None:
    found = check_lines(hot, altitude)

    assert found == kept
    assert all(one is None or type(one) is int for one in (found.hot_from_c, found.altitude_from_m))


@pytest.mark.parametrize(
    ("hot", "altitude", "sentence"),
    [
        *((one, None, HOT_FROM_OUT_OF_RANGE) for one in (-41, 61, 24.5, 10**400, math.nan)),
        *((None, one, ALTITUDE_FROM_OUT_OF_RANGE) for one in (0, 9001, 0.5, math.inf, math.nan)),
        # The temperature is judged first.
        (61, 0, HOT_FROM_OUT_OF_RANGE),
    ],
)
def test_any_other_number_is_refused(
    hot: float | None, altitude: float | None, sentence: str
) -> None:
    with pytest.raises(Refused) as refused:
        check_lines(hot, altitude)
    assert refused.value.sentence == sentence


# --- what may be said -------------------------------------------------------------------------


@pytest.mark.parametrize("typed", [None, TEMPERATURE_MIN, -1, 0, 24, 24.0, TEMPERATURE_MAX])
def test_a_whole_number_within_the_bounds_or_none_is_taken(typed: float | None) -> None:
    check(Said(temperature_c=typed), counts=True)
    check(Said(hot=False, at_altitude=True, temperature_c=typed), counts=True)


@pytest.mark.parametrize(
    "typed",
    [
        TEMPERATURE_MIN - 1,
        TEMPERATURE_MAX + 1,
        24.5,
        -0.1,
        10**400,
        math.nan,
        math.inf,
        -math.inf,
    ],
)
def test_any_other_temperature_is_refused(typed: float) -> None:
    with pytest.raises(Refused) as refused:
        check(Said(hot=True, temperature_c=typed), counts=True)
    assert refused.value.sentence == TEMPERATURE_OUT_OF_RANGE


@pytest.mark.parametrize("said", [NOTHING, Said(hot=True), Said(temperature_c=24.5)])
def test_a_copy_set_aside_is_refused_before_the_temperature(said: Said) -> None:
    with pytest.raises(NotNow) as refused:
        check(said, counts=False)
    assert refused.value.sentence == SET_ASIDE


def test_the_sentences() -> None:
    assert SET_ASIDE == "This recording is set aside. Mark the one that counts."
    assert TEMPERATURE_OUT_OF_RANGE == "A temperature is a whole number from -40 to 60"
    assert HOT_FROM_OUT_OF_RANGE == (
        "The temperature a session counts as hot from is a whole number from -40 to 60"
    )
    assert ALTITUDE_FROM_OUT_OF_RANGE == (
        "The altitude a session counts as at altitude from is a whole number from 1 to 9000"
    )


# --- the copies of one workout ----------------------------------------------------------------


def recording(*, counts: bool = True, group: uuid.UUID | None = None) -> Recording:
    return Recording(
        id=uuid.uuid7(), sport="bike", day=date(2026, 12, 1), counts=counts, group=group
    )


def given(one: Recording, typed: int, at: datetime = NOW) -> Given:
    return Given(one.id, one.group, Said(temperature_c=typed, said_at=at), at)


def test_the_one_that_counts_holds_its_own_word_whenever_it_was_said() -> None:
    group = uuid.uuid7()
    counting, copy = recording(group=group), recording(counts=False, group=group)
    words = [given(copy, 30), given(counting, 20, NOW - timedelta(days=2))]

    assert held_by(counting, words).temperature_c == 20


def test_without_its_own_it_holds_the_newest_of_its_copies() -> None:
    group = uuid.uuid7()
    counting = recording(group=group)
    older, newer = (recording(counts=False, group=group) for _ in range(2))
    another = recording(group=uuid.uuid7())
    words = [
        given(older, 20, NOW - timedelta(hours=2)),
        given(newer, 25, NOW - timedelta(hours=1)),
        given(another, 30),
        given(recording(), 35),
    ]

    for order in (words, words[::-1]):
        assert held_by(counting, order).temperature_c == 25
    # With no copy, an activity with no group either is no copy of it.
    assert held_by(recording(), words) == NOTHING


def test_a_copy_set_aside_holds_nothing_its_own_word_included() -> None:
    copy = recording(counts=False, group=uuid.uuid7())

    assert held_by(copy, [given(copy, 20)]) == NOTHING
