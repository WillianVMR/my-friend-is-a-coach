"""The rules of a marker goal: what may be sent, its block, the form's days, reached (spec 3.2).

Pure functions; every day and number here is made up, and every expected value
is worked out by hand from the rule.
"""

from datetime import date, timedelta
from typing import Any

import pytest

from app.athlete.goals import (
    FOCUS_WEEKS_DEFAULT,
    FOCUS_WEEKS_MAX,
    FOCUS_WEEKS_MIN,
    FOCUS_WEEKS_OUT_OF_BOUNDS,
    MARKER_DAY_HAS_PASSED,
    MARKER_TOO_FAR_AHEAD,
    MARKERS,
    CheckedMarker,
    Refused,
    check_marker,
    form_test_days,
    reached,
)
from app.athlete.pace import CSS_FORM, PACE_FORM
from app.athlete.thresholds import THRESHOLDS
from app.athlete.week import block_first_day, block_last_day_from

# A Tuesday.
TODAY = date(2026, 12, 1)
# TODAY + 730 days (2028 is a leap year): the last day a test may be on.
LAST_DAY = date(2028, 11, 30)


def sent(**changed: Any) -> dict[str, Any]:
    """A marker goal to raise the FTP that passes every check, with `changed` in its place."""
    said: dict[str, Any] = {
        "marker": "ftp",
        "day": date(2027, 2, 21),
        "focus_weeks": None,
        "target_value": None,
        "target_pace": None,
    }
    said.update(changed)
    return said


def checked(**changed: Any) -> CheckedMarker:
    return check_marker(**sent(**changed), today=TODAY)


def refusal(**changed: Any) -> str:
    with pytest.raises(Refused) as refused:
        check_marker(**sent(**changed), today=TODAY)
    return refused.value.sentence


# --- the markers ---------------------------------------------------------------------------


def test_the_markers_are_the_ftp_the_runs_threshold_pace_and_the_swims_css() -> None:
    assert list(MARKERS.items()) == [("ftp", "bike"), ("threshold_pace", "run"), ("css", "swim")]


def test_each_marker_and_its_sport_is_a_threshold_and_every_threshold_but_a_heart_rate_is_one() -> (
    None
):
    pairs = [(sport, marker) for marker, sport in MARKERS.items()]

    assert all(pair in THRESHOLDS for pair in pairs)
    assert pairs == [pair for pair in THRESHOLDS if pair[1] not in ("lthr", "max_hr")]


@pytest.mark.parametrize(
    ("marker", "sport"), [("ftp", "bike"), ("threshold_pace", "run"), ("css", "swim")]
)
def test_the_sport_follows_the_marker(marker: str, sport: str) -> None:
    assert checked(marker=marker).sport == sport


# --- what passes ---------------------------------------------------------------------------


def test_what_passes_is_kept_with_the_default_block_and_no_target() -> None:
    assert checked() == CheckedMarker(
        marker="ftp", sport="bike", day=date(2027, 2, 21), focus_weeks=8, target_value=None
    )


def test_the_blocks_bounds_and_default_are_6_8_and_8() -> None:
    assert (FOCUS_WEEKS_MIN, FOCUS_WEEKS_MAX, FOCUS_WEEKS_DEFAULT) == (6, 8, 8)


@pytest.mark.parametrize("weeks", [6, 7, 8])
def test_a_block_of_6_7_or_8_weeks_is_kept(weeks: int) -> None:
    assert checked(focus_weeks=weeks).focus_weeks == weeks


@pytest.mark.parametrize("weeks", [-1, 0, 5, 9, 12, True, False])
def test_any_other_block_is_refused(weeks: int) -> None:
    assert refusal(focus_weeks=weeks) == FOCUS_WEEKS_OUT_OF_BOUNDS


def test_the_day_is_from_today_to_730_days_ahead_both_included() -> None:
    assert checked(day=TODAY).day == TODAY
    assert checked(day=LAST_DAY).day == LAST_DAY
    assert refusal(day=TODAY - timedelta(days=1)) == MARKER_DAY_HAS_PASSED
    assert refusal(day=LAST_DAY + timedelta(days=1)) == MARKER_TOO_FAR_AHEAD


# --- the target, by the threshold's own rule -----------------------------------------------


@pytest.mark.parametrize("watts", [50, 265, 600])
def test_an_ftp_target_is_kept_in_watts_up_to_its_bounds(watts: int) -> None:
    assert checked(target_value=watts).target_value == watts


@pytest.mark.parametrize("watts", [49, 601])
def test_an_ftp_target_just_outside_its_bounds_is_refused_with_the_ftps_sentence(
    watts: int,
) -> None:
    assert refusal(target_value=watts) == "An FTP is between 50 and 600 watts"


def test_an_ftp_target_off_a_whole_watt_is_refused_with_the_ftps_sentence() -> None:
    assert refusal(target_value=265.5) == "An FTP is a whole number of watts"


@pytest.mark.parametrize("number", [float("nan"), float("inf"), float("-inf")])
def test_an_ftp_target_that_is_not_finite_is_refused_with_the_ftps_sentence(
    number: float,
) -> None:
    # The sentence the threshold's own rule says for a number off its steps.
    assert refusal(target_value=number) == "An FTP is a whole number of watts"


@pytest.mark.parametrize(
    ("marker", "sentence"),
    [
        ("threshold_pace", "A threshold pace is a whole number of seconds per kilometre"),
        ("css", "A CSS is a whole or a half number of seconds per 100 m"),
    ],
)
def test_a_pace_target_that_is_not_finite_as_a_number_is_refused_with_its_own_sentence(
    marker: str, sentence: str
) -> None:
    assert refusal(marker=marker, target_value=float("nan")) == sentence


@pytest.mark.parametrize("number", [float("nan"), float("inf")])
def test_a_target_that_is_not_finite_is_checked_after_the_block(number: float) -> None:
    assert refusal(focus_weeks=5, target_value=number) == FOCUS_WEEKS_OUT_OF_BOUNDS


@pytest.mark.parametrize(
    ("text", "seconds"),
    # 2 * 60 + 30 = 150 and 10 * 60 = 600, the bounds; 4 * 60 + 5 = 245.
    [("2:30", 150), ("4:05", 245), (" 4:05 ", 245), ("10:00", 600)],
)
def test_a_threshold_pace_target_typed_as_text_is_kept_in_seconds_per_kilometre(
    text: str, seconds: int
) -> None:
    assert checked(marker="threshold_pace", target_pace=text).target_value == seconds


@pytest.mark.parametrize("text", ["2:29", "10:01"])
def test_a_threshold_pace_target_just_outside_its_bounds_is_refused(text: str) -> None:
    assert (
        refusal(marker="threshold_pace", target_pace=text)
        == "A threshold pace is between 2:30 and 10:00 per kilometre"
    )


@pytest.mark.parametrize("text", ["4:05.5", "4.05", "245", "4:5", ""])
def test_a_threshold_pace_target_not_written_as_a_pace_is_refused(text: str) -> None:
    assert refusal(marker="threshold_pace", target_pace=text) == PACE_FORM


@pytest.mark.parametrize(
    ("text", "seconds"),
    # 50 and 300, the bounds; 1 * 60 + 40 + 0.5 = 100.5, on a half step.
    [("0:50", 50), ("1:40", 100), ("1:40.5", 100.5), ("5:00", 300)],
)
def test_a_css_target_is_kept_on_a_whole_or_a_half_second(text: str, seconds: float) -> None:
    assert checked(marker="css", target_pace=text).target_value == seconds


@pytest.mark.parametrize("text", ["0:49.5", "5:00.5"])
def test_a_css_target_just_outside_its_bounds_is_refused(text: str) -> None:
    assert refusal(marker="css", target_pace=text) == "A CSS is between 0:50 and 5:00 per 100 m"


@pytest.mark.parametrize("text", ["1:40.25", "1:40.0", "1.40"])
def test_a_css_target_off_a_half_step_as_text_is_refused_with_the_css_form(text: str) -> None:
    assert refusal(marker="css", target_pace=text) == CSS_FORM


def test_a_css_target_off_a_half_step_as_a_number_is_refused_with_the_css_sentence() -> None:
    assert (
        refusal(marker="css", target_value=100.25)
        == "A CSS is a whole or a half number of seconds per 100 m"
    )


def test_a_pace_given_as_text_is_read_before_a_number() -> None:
    assert (
        checked(marker="threshold_pace", target_value=300, target_pace="4:05").target_value == 245
    )


# --- the order of the refusals ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("changed", "sentence"),
    [
        # The day has passed before the block.
        ({"day": TODAY - timedelta(days=1), "focus_weeks": 5}, MARKER_DAY_HAS_PASSED),
        # Too far ahead before the block.
        ({"day": LAST_DAY + timedelta(days=1), "focus_weeks": 9}, MARKER_TOO_FAR_AHEAD),
        # The day has passed before the target.
        ({"day": TODAY - timedelta(days=1), "target_value": 10}, MARKER_DAY_HAS_PASSED),
        # Too far ahead before the target.
        ({"day": LAST_DAY + timedelta(days=1), "target_value": 10}, MARKER_TOO_FAR_AHEAD),
        # The block before the target, a number or a text.
        ({"focus_weeks": 5, "target_value": 10}, FOCUS_WEEKS_OUT_OF_BOUNDS),
        (
            {"marker": "threshold_pace", "focus_weeks": 9, "target_pace": "fast"},
            FOCUS_WEEKS_OUT_OF_BOUNDS,
        ),
    ],
)
def test_of_two_neighbouring_faults_the_earlier_is_said(
    changed: dict[str, Any], sentence: str
) -> None:
    assert refusal(**changed) == sentence


def test_the_sentences_hold_no_full_stop_and_no_value() -> None:
    assert [MARKER_DAY_HAS_PASSED, MARKER_TOO_FAR_AHEAD, FOCUS_WEEKS_OUT_OF_BOUNDS] == [
        "A marker goal's test cannot be on a day that has passed",
        "A marker goal's test can be at most two years ahead",
        "A focus block lasts 6, 7 or 8 weeks",
    ]


# --- the block -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "test_day",
    # The Monday, the Wednesday and the Sunday of the week of 15 February 2027.
    [date(2027, 2, 15), date(2027, 2, 17), date(2027, 2, 21)],
)
@pytest.mark.parametrize(
    ("weeks", "first_day"),
    # The test week begins on Monday 15 February; 5, 6 and 7 weeks before it are
    # Mondays 11 January, 4 January and 28 December.
    [(6, date(2027, 1, 11)), (7, date(2027, 1, 4)), (8, date(2026, 12, 28))],
)
def test_the_block_ends_with_the_week_of_its_day_and_begins_on_a_monday(
    test_day: date, weeks: int, first_day: date
) -> None:
    assert block_first_day(test_day, weeks) == first_day


@pytest.mark.parametrize(
    "today",
    # The Monday, the Tuesday and the Sunday of the week of 30 November 2026.
    [date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 6)],
)
def test_the_form_starts_from_the_last_day_of_a_block_counted_from_next_week(
    today: date,
) -> None:
    # Next week begins on Monday 7 December; 6 weeks on is Sunday 17 January,
    # 7 is Sunday 24 January and 8 is Sunday 31 January.
    expected = {6: date(2027, 1, 17), 7: date(2027, 1, 24), 8: date(2027, 1, 31)}

    assert form_test_days(today) == expected
    assert {weeks: block_last_day_from(today, weeks) for weeks in (6, 7, 8)} == expected


def test_on_the_next_monday_the_forms_days_move_a_week() -> None:
    assert form_test_days(date(2026, 12, 7)) == {
        6: date(2027, 1, 24),
        7: date(2027, 1, 31),
        8: date(2027, 2, 7),
    }


def test_a_block_counted_from_next_week_ends_with_the_week_of_its_last_day() -> None:
    # Today Tuesday 1 December: a block of 8 weeks ending on Sunday 31 January begins
    # on Monday 7 December, next week.
    assert block_first_day(form_test_days(TODAY)[8], 8) == date(2026, 12, 7)


# --- reached -------------------------------------------------------------------------------


@pytest.mark.parametrize(("now", "expected"), [(264.0, False), (265.0, True), (266.0, True)])
def test_an_ftp_reaches_its_target_at_or_above_it(now: float, expected: bool) -> None:
    assert reached("ftp", 265.0, now) is expected


@pytest.mark.parametrize(("now", "expected"), [(244.0, True), (245.0, True), (246.0, False)])
def test_a_threshold_pace_reaches_its_target_at_or_below_it(now: float, expected: bool) -> None:
    assert reached("threshold_pace", 245.0, now) is expected


@pytest.mark.parametrize(("now", "expected"), [(100.0, True), (100.5, True), (101.0, False)])
def test_a_css_reaches_its_target_at_or_below_it_on_half_steps(now: float, expected: bool) -> None:
    assert reached("css", 100.5, now) is expected


@pytest.mark.parametrize("marker", ["ftp", "threshold_pace", "css"])
def test_without_a_target_or_a_threshold_nothing_is_reached_or_missed(marker: Any) -> None:
    assert reached(marker, None, 250.0) is None
    assert reached(marker, 250.0, None) is None
    assert reached(marker, None, None) is None
