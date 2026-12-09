"""What a double threshold day is: `app.planner.doubles` (spec 9.5, R77).

A day of exactly two key sessions, both of category `moderate`, on a phase whose
file has a `double_days` block. Every session is made up (`tests.validation.weeks`).
"""

from dataclasses import replace
from datetime import time
from pathlib import Path
from typing import Any

from app.methodology.schema import Methodology
from app.planner.doubles import double_days, is_threshold, wished
from app.planner.model import PlannedSession
from tests.strategies import double_days_laid
from tests.validation.weeks import (
    BEFORE,
    THURSDAY,
    TUESDAY,
    key_ride,
    methodology,
    moderate,
    ride,
    run,
    swim,
)


def with_block(tmp_path: Path) -> Methodology:
    """The made-up file's base, with double days laid on."""
    return double_days_laid(methodology(tmp_path)).methodology


def threshold(**changes: Any) -> PlannedSession:
    """A key ride of one moderate hour on Tuesday at 06:00 unless told otherwise."""
    made = ride(moderate(), day=TUESDAY, key=True, category="moderate")
    return replace(made, **changes)


def test_a_threshold_session_is_a_key_session_of_category_moderate() -> None:
    assert is_threshold(threshold())
    # Moderate but not key: an easy session made moderate by hand is no threshold session.
    assert not is_threshold(threshold(key=False, reason="fill"))
    # Key but high.
    assert not is_threshold(key_ride(TUESDAY))


def test_a_phase_without_the_block_has_no_double_day(tmp_path: Path) -> None:
    # The very day that is a double day with the block.
    pair = [threshold(), threshold(start=time(18, 0))]

    assert double_days(pair, methodology(tmp_path).methodology) == {}


def test_two_threshold_key_sessions_on_a_day_are_a_double_day_in_time_order(
    tmp_path: Path,
) -> None:
    morning = threshold()
    evening = threshold(start=time(18, 0))

    # Given evening first, answered morning first.
    assert double_days([evening, morning], with_block(tmp_path)) == {TUESDAY: (morning, evening)}


def test_two_starting_together_are_ordered_by_end_then_template(tmp_path: Path) -> None:
    # Both at 06:00: the one ending first comes first; ending together, by template id.
    long = threshold(steps=(moderate(2 * 3_600),))
    short = threshold()
    other = threshold(template_id="a_made_up_ride")

    assert double_days([long, short], with_block(tmp_path)) == {TUESDAY: (short, long)}
    assert double_days([short, other], with_block(tmp_path)) == {TUESDAY: (other, short)}


def test_two_sports_and_any_level_or_hours_make_a_double_day(tmp_path: Path) -> None:
    # Neither the sports, nor the level, nor the hours between decide it: those
    # are W-DOUBLE's to judge.
    a_swim = swim(day=TUESDAY, start=time(6, 0), key=True, category="moderate")
    a_run = replace(run(day=TUESDAY, start=time(6, 30), key=True, category="moderate"), level=3)

    assert double_days([a_run, a_swim], with_block(tmp_path)) == {TUESDAY: (a_swim, a_run)}


def test_a_threshold_and_a_high_session_are_no_double_day(tmp_path: Path) -> None:
    pair = [threshold(), key_ride(TUESDAY, time(18, 0))]

    assert double_days(pair, with_block(tmp_path)) == {}


def test_three_key_sessions_are_no_double_day(tmp_path: Path) -> None:
    three = [threshold(), threshold(start=time(12, 0)), threshold(start=time(18, 0))]

    assert double_days(three, with_block(tmp_path)) == {}


def test_two_easy_sessions_and_a_key_one_are_no_double_day(tmp_path: Path) -> None:
    # One key session: the easy ones, moderate or not, are not counted.
    day = [
        threshold(),
        ride(day=TUESDAY, start=time(12, 0)),
        ride(moderate(), day=TUESDAY, start=time(18, 0), category="moderate"),
    ]

    assert double_days(day, with_block(tmp_path)) == {}


def test_a_day_of_the_week_before_is_found_when_given(tmp_path: Path) -> None:
    sunday_before = BEFORE[6]
    first = threshold(day=sunday_before)
    second = threshold(day=sunday_before, start=time(18, 0))
    thursday = [threshold(day=THURSDAY), threshold(day=THURSDAY, start=time(18, 0))]

    assert double_days([second, *thursday, first], with_block(tmp_path)) == {
        sunday_before: (first, second),
        THURSDAY: (thursday[0], thursday[1]),
    }


# --- which weeks wish double days (`wished`, piece 4b) ------------------------------------


def test_a_build_week_wishes_the_athletes_double_days_as_given() -> None:
    assert wished(("tue", "thu"), "build") == ("tue", "thu")
    assert wished(["wed"], "build") == ("wed",)
    assert wished((), "build") == ()


def test_a_recovery_or_a_taper_week_wishes_none() -> None:
    assert wished(("tue", "thu"), "recovery") == ()
    assert wished(("tue", "thu"), "taper") == ()
