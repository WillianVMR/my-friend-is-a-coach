"""W-CROSS with a key template marked long (long distance, stage 3, L5).

A key session of a template the week's phase marks `long` is its sport's long session,
read by one reading (`is_long`), which the week builder's slots read too. The made-up
file of three sports (`three_sport_methodology`) with its first ride and its run marked
long (`long_laid`): `bike_made_up_intervals` and `run_made_up_repeats`;
`bike_made_up_tempo` is not marked. Every session is made up.
"""

from dataclasses import replace
from datetime import date, time
from pathlib import Path

from app.planner.model import PlannedSession
from app.validation.week import is_long, long_key_ids, long_sports
from tests.strategies import long_laid
from tests.validation.weeks import (
    BEFORE,
    MONDAY,
    SATURDAY,
    SUNDAY,
    check,
    context,
    key_ride,
    low,
    planned,
    ride,
    run,
    three_sport_methodology,
)

INTERVALS = "bike_made_up_intervals"
TEMPO = "bike_made_up_tempo"
REPEATS = "run_made_up_repeats"


def long_key_ride(day: date, start: time = time(6, 0)) -> PlannedSession:
    """A key ride of one high hour, of the template marked long."""
    return replace(key_ride(day, start), template_id=INTERVALS)


def long_key_run(day: date, start: time = time(6, 0)) -> PlannedSession:
    """A key run of one hour, of the template marked long."""
    return replace(run(day=day, start=start, key=True), template_id=REPEATS)


def easy_long_ride(day: date) -> PlannedSession:
    """The week's long ride: three low hours, its reason `long`."""
    return ride(low(3 * 3_600), day=day, reason="long")


def test_the_ids_of_the_templates_marked_long(tmp_path: Path) -> None:
    loaded = three_sport_methodology(tmp_path)

    assert long_key_ids(long_laid(loaded).phase("build")) == {INTERVALS, REPEATS}
    assert long_key_ids(long_laid(loaded, at=1).phase("build")) == {TEMPO, REPEATS}
    assert long_key_ids(loaded.phase("build")) == set()


def test_a_session_is_long_by_its_reason_or_as_a_key_session_of_a_template_marked_long() -> None:
    ids = {INTERVALS}

    assert is_long(easy_long_ride(SATURDAY), ids)
    assert is_long(easy_long_ride(SATURDAY), ())
    assert is_long(long_key_ride(SATURDAY), ids)
    assert not is_long(long_key_ride(SATURDAY), ())
    # An easy session of that template id is not a key session: only its reason counts.
    assert not is_long(replace(ride(day=SATURDAY), template_id=INTERVALS), ids)
    assert long_sports([long_key_ride(SATURDAY), run(day=SUNDAY)], ids) == {"bike"}
    assert long_sports([long_key_ride(SATURDAY), easy_long_ride(SUNDAY)], ()) == {"bike"}


def test_a_long_run_the_day_after_a_long_key_ride_fails_at_the_run(tmp_path: Path) -> None:
    marked = long_laid(three_sport_methodology(tmp_path))
    week = planned(long_key_ride(SATURDAY), run(day=SUNDAY, reason="long"))

    assert check(week, context(marked), "W-CROSS") == [
        ("long_run_after_long_ride", SUNDAY, time(6, 0), None, None)
    ]
    # On the file with nothing marked, the key ride is no long ride.
    assert check(week, context(three_sport_methodology(tmp_path)), "W-CROSS") == []


def test_a_long_key_run_the_day_after_a_long_ride_fails_at_the_run(tmp_path: Path) -> None:
    marked = long_laid(three_sport_methodology(tmp_path))
    week = planned(easy_long_ride(SATURDAY), long_key_run(SUNDAY))

    assert check(week, context(marked), "W-CROSS") == [
        ("long_run_after_long_ride", SUNDAY, time(6, 0), None, None)
    ]
    assert check(week, context(three_sport_methodology(tmp_path)), "W-CROSS") == []


def test_two_long_key_sessions_a_day_apart_fail(tmp_path: Path) -> None:
    marked = long_laid(three_sport_methodology(tmp_path))
    # A key ride at 06:00 on Saturday, a key run at 18:00 on Sunday: 36 hours apart, so
    # only the rule of the long sessions breaks.
    week = planned(long_key_ride(SATURDAY), long_key_run(SUNDAY, time(18, 0)))

    assert check(week, context(marked), "W-CROSS") == [
        ("long_run_after_long_ride", SUNDAY, time(18, 0), None, None)
    ]


def test_a_key_ride_of_a_template_not_marked_long_is_no_long_ride(tmp_path: Path) -> None:
    marked = long_laid(three_sport_methodology(tmp_path))
    tempo = replace(key_ride(SATURDAY), template_id=TEMPO)
    week = planned(tempo, run(day=SUNDAY, reason="long"))

    assert check(week, context(marked), "W-CROSS") == []


def test_a_long_key_ride_on_the_sunday_before_holds_a_long_run_off_monday(tmp_path: Path) -> None:
    marked = long_laid(three_sport_methodology(tmp_path))
    # The week before's key ride at 06:00 on Sunday, the long run at 18:00 on Monday.
    before = [long_key_ride(BEFORE[6])]
    week = planned(run(day=MONDAY, start=time(18, 0), reason="long"))

    assert check(week, context(marked, before=before), "W-CROSS") == [
        ("long_run_after_long_ride", MONDAY, time(18, 0), None, None)
    ]
    assert check(week, context(three_sport_methodology(tmp_path), before=before), "W-CROSS") == []
