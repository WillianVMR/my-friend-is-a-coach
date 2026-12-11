"""The reference weeks of the triathlete on Norwegian (spec 11.3): `tests.planner.reference`,
`NORWEGIAN_TRIATHLETE`.

The made-up triathlete exactly, planned with the Norwegian file (spec 9.5) in place
of Polarized, with no levels named, so every key template of this file stands at its
first level, and with one made-up number more: a run's LTHR of 170 bpm in her
snapshot, from which the file's heart rate ceiling on her threshold runs is worked
out. The file's phases and cycle of build and recovery weeks are Polarized's in
length, so the 12 weeks have her phases and kinds: the reference weeks start on 8
February, 15 February and 22 March 2027.

The file's key templates in its order are the bike's threshold 8-minute and
12-minute repeats and VO2max intervals, the run's VO2max intervals and threshold
6-minute and 3-minute repeats, the swim's threshold 100 m repeats, VO2max intervals
and threshold 200 m repeats; so the key cycle of the three sports (`key_cycle`) is
three rounds of a template of each sport. `per_week.max` is 3.

Every fact below is worked out from the athlete, the file and the rules, not read
from what the plan built. What the athlete accepted with the file's numbers is held
on this plan in `test_norwegian_weeks.py`.
"""

import json
from dataclasses import replace
from datetime import date, time
from functools import cache

from app.athlete.availability import WEEKDAYS
from app.planner.model import PlannedSession
from app.planner.week import BuiltWeek, key_cycle
from app.validation.week import ON_THE_BOUND, validate_week
from tests.planner.reference import (
    EVENT_DAY,
    NORWEGIAN_TRIATHLETE,
    NORWEGIAN_TRIATHLON_FIXTURE,
    TRIATHLETE,
    Planned,
    context_of,
    fixture,
    methodology_of,
    plan,
    reference_weeks,
)
from tests.planner.templates import template_of
from tests.planner.test_reference_weeks import differences

MINUTE = 60

# The cycle of the three sports' key templates, from the file by `key_cycle`'s rule:
# round r holds the r-th template of the bike, of the run and of the swim.
CYCLE = (
    "bike_threshold_8min",
    "run_vo2_intervals",
    "swim_threshold_100s",
    "bike_threshold_12min",
    "run_threshold_6min",
    "swim_vo2_intervals",
    "bike_vo2_intervals",
    "run_threshold_3min",
    "swim_threshold_200s",
)


@cache
def weeks() -> tuple[Planned, ...]:
    return reference_weeks(NORWEGIAN_TRIATHLETE)


def built_of(planned: Planned) -> BuiltWeek:
    assert isinstance(planned.answer, BuiltWeek), planned.answer
    return planned.answer


def sessions_of(planned: Planned) -> tuple[PlannedSession, ...]:
    return built_of(planned).week.sessions


def _seconds(moment: time) -> int:
    return moment.hour * 3_600 + moment.minute * 60


def test_the_athlete_is_the_triathlete_on_norwegian_with_a_runs_lthr_and_no_levels() -> None:
    athlete = NORWEGIAN_TRIATHLETE
    assert methodology_of(athlete).methodology.id == "norwegian"
    assert athlete.levels == {}
    # Her snapshot is the triathlete's with a run's LTHR of 170 bpm, and nothing else.
    assert athlete.snapshot == replace(TRIATHLETE.snapshot, run_lthr=170.0)
    assert TRIATHLETE.snapshot.run_lthr is None
    assert (
        athlete.template,
        athlete.limits,
        athlete.preferences,
        athlete.sports,
        athlete.reference_load,
        athlete.fitness,
    ) == (
        TRIATHLETE.template,
        TRIATHLETE.limits,
        TRIATHLETE.preferences,
        TRIATHLETE.sports,
        TRIATHLETE.reference_load,
        TRIATHLETE.fitness,
    )


def test_the_three_weeks_are_the_triathletes_mondays_phases_and_kinds() -> None:
    assert [
        (one.which, one.outline_week.week.first_day, one.outline_week.phase, one.outline_week.kind)
        for one in weeks()
    ] == [
        ("build", date(2027, 2, 8), "build", "build"),
        ("recovery", date(2027, 2, 15), "build", "recovery"),
        ("event", date(2027, 3, 22), "taper", "taper"),
    ]
    assert [one.outline_week.planned_days for one in weeks()] == [7, 7, 6]


def test_every_week_is_planned_with_the_norwegian_file_for_the_three_sports() -> None:
    for one in plan(NORWEGIAN_TRIATHLETE):
        assert one.inputs.methodology is methodology_of(NORWEGIAN_TRIATHLETE)
        assert one.inputs.sports == ("bike", "run", "swim")


def test_every_week_of_the_plan_passes_the_checks_in_the_context_it_was_built_in() -> None:
    # `plan` raises on a refused week, so none of the 12 is refused.
    planned = plan(NORWEGIAN_TRIATHLETE)
    assert len(planned) == 12
    for one in planned:
        assert validate_week(built_of(one).week, context_of(one.inputs)) == []
    # Of all three sports across the plan.
    assert {session.sport for one in planned for session in sessions_of(one)} == {
        "bike",
        "run",
        "swim",
    }


def test_the_key_cycle_of_the_three_sports_is_three_rounds_of_a_template_of_each() -> None:
    for phase in ("base", "build", "taper"):
        cycle = key_cycle(
            methodology_of(NORWEGIAN_TRIATHLETE).phase(phase), ("bike", "run", "swim")
        )
        assert tuple(one.id for one in cycle) == CYCLE


def test_the_weeks_key_sessions_take_the_cycle_in_turn_from_its_first_place() -> None:
    # As on Polarized and Pyramidal: a week of k key sessions takes the k places of
    # the cycle after those of the week before, wrapping round, the first week
    # starting at the first place.
    at = 0
    for one in plan(NORWEGIAN_TRIATHLETE):
        keys = [template_of(session) for session in sessions_of(one) if session.key]
        expected = [CYCLE[(at + step) % len(CYCLE)] for step in range(len(keys))]
        assert sorted(keys) == sorted(expected), (one.outline_week.week.first_day, keys)
        at += len(keys)


def test_every_key_session_stands_at_its_first_level() -> None:
    for planned in plan(NORWEGIAN_TRIATHLETE):
        for one in sessions_of(planned):
            if one.key:
                assert one.level == 0, (one.day, one.template_id)


def test_no_session_on_a_monday_nor_on_the_events_day() -> None:
    for planned in plan(NORWEGIAN_TRIATHLETE):
        for one in sessions_of(planned):
            assert one.day.weekday() != 0
            assert one.day != EVENT_DAY


def test_every_session_starts_a_window_of_its_weekday_that_allows_its_sport_and_fits_in_it() -> (
    None
):
    for planned in plan(NORWEGIAN_TRIATHLETE):
        for one in sessions_of(planned):
            windows = NORWEGIAN_TRIATHLETE.template[WEEKDAYS[one.day.weekday()]]
            assert any(
                window.start == one.start
                and one.end_seconds <= _seconds(window.end)
                and (window.sports is None or one.sport in window.sports)
                for window in windows
            ), (one.day, one.start, one.sport, one.seconds)


def test_no_day_holds_a_ride_and_a_run_nor_more_than_two_sessions() -> None:
    for planned in plan(NORWEGIAN_TRIATHLETE):
        by_day: dict[date, list[str]] = {}
        for one in sessions_of(planned):
            by_day.setdefault(one.day, []).append(one.sport)
        for sports in by_day.values():
            assert len(sports) <= 2
            assert not {"bike", "run"} <= set(sports)


def test_the_planned_minutes_are_at_most_the_triathletes_twelve_hours() -> None:
    assert NORWEGIAN_TRIATHLETE.limits.weekly_minutes_max == 720
    for planned in plan(NORWEGIAN_TRIATHLETE):
        assert sum(one.seconds for one in sessions_of(planned)) <= 720 * MINUTE


def test_each_weeks_load_is_at_or_under_its_target_unless_marked_above_it() -> None:
    for planned in plan(NORWEGIAN_TRIATHLETE):
        built = built_of(planned)
        if not built.above_target:
            assert built.load <= planned.outline_week.target_load + ON_THE_BOUND


def test_a_long_ride_is_on_saturday_and_a_long_run_on_wednesday() -> None:
    for planned in plan(NORWEGIAN_TRIATHLETE):
        for one in sessions_of(planned):
            if one.reason == "long" and one.sport == "bike":
                assert one.day.weekday() == 5
            if one.reason == "long" and one.sport == "run":
                assert one.day.weekday() == 2
            assert not (one.reason == "long" and one.sport == "swim")


def test_the_evening_windows_hold_only_swims() -> None:
    for planned in plan(NORWEGIAN_TRIATHLETE):
        for one in sessions_of(planned):
            if one.start == time(18, 30):
                assert one.sport == "swim"


# --- the stored file ---------------------------------------------------------------------


def test_the_plan_built_anew_equals_the_stored_file() -> None:
    # The file is written by `python -m tests.planner.reference --write`; a
    # difference fails until it is written anew on purpose, with the reason
    # in the commit message (spec 11.3).
    text = NORWEGIAN_TRIATHLON_FIXTURE.read_text(encoding="utf-8")
    stored = json.loads(text)
    assert differences(stored, fixture(NORWEGIAN_TRIATHLETE)) == []
    # In the form `--write` writes: indented by two, a newline at the end.
    assert text == json.dumps(stored, indent=2) + "\n"


def test_the_stored_file_writes_each_step_by_its_own_keys_and_a_ceiling_where_one_is() -> None:
    # The file's threshold rides and runs have a ceiling 5 below LTHR: 160 - 5 = 155 bpm
    # on a ride's work step, 170 - 5 = 165 on a run's; every other step writes none.
    beats = {
        "bike_threshold_8min": 155,
        "bike_threshold_12min": 155,
        "run_threshold_6min": 165,
        "run_threshold_3min": 165,
    }
    stored = json.loads(NORWEGIAN_TRIATHLON_FIXTURE.read_text(encoding="utf-8"))
    assert all("sport" in session for week in stored for session in week["sessions"])
    found: set[int] = set()
    for week in stored:
        for session in week["sessions"]:
            for item in session["steps"]:
                for step in item["steps"] if item["kind"] == "repeat" else [item]:
                    if step["anchor"] == "css":
                        assert "offset" in step
                        assert "fraction" not in step
                    else:
                        assert "fraction" in step
                        assert "offset" not in step
                        assert "metres" not in step
                    if session["template_id"] in beats and step["kind"] == "work":
                        expected = beats[session["template_id"]]
                        assert step["hr_ceiling"] == {"below_lthr": 5, "beats": expected}
                        found.add(expected)
                    else:
                        assert "hr_ceiling" not in step
    # Both a ride's and a run's ceiling are among the three weeks.
    assert found == {155, 165}
