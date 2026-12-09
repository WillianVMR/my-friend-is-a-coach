"""The reference weeks of the cyclist on Norwegian (spec 11.3): `tests.planner.reference`,
`NORWEGIAN_CYCLIST`.

The made-up cyclist exactly, planned with the Norwegian file (spec 9.5) in place of
Polarized, with no levels named: the cyclist's levels name only Polarized's
templates, so every key template of this file stands at its first level. The file's
build lasts 7 weeks and its taper 2, its cycle of build and recovery weeks is
Polarized's, so the 12 weeks have the cyclist's phases and kinds
(`test_reference_weeks.py` works them out): the reference weeks start on 8
February, 15 February and 22 March 2027.

Every fact below is worked out from the athlete, the file and the rules, not read
from what the plan built. What the athlete accepted with the file's numbers is held
on this plan in `test_norwegian_weeks.py`.
"""

import json
from datetime import date, time
from functools import cache

from app.athlete.availability import WEEKDAYS
from app.planner.model import PlannedSession
from app.planner.week import BuiltWeek
from app.validation.week import ON_THE_BOUND, validate_week
from tests.planner.reference import (
    CYCLIST,
    EVENT_DAY,
    NORWEGIAN_CYCLIST,
    NORWEGIAN_FIXTURE,
    Planned,
    context_of,
    fixture,
    methodology_of,
    plan,
    reference_weeks,
)
from tests.planner.test_reference_weeks import differences

MINUTE = 60


@cache
def weeks() -> tuple[Planned, ...]:
    return reference_weeks(NORWEGIAN_CYCLIST)


def built_of(planned: Planned) -> BuiltWeek:
    assert isinstance(planned.answer, BuiltWeek), planned.answer
    return planned.answer


def sessions_of(planned: Planned) -> tuple[PlannedSession, ...]:
    return built_of(planned).week.sessions


def _seconds(moment: time) -> int:
    return moment.hour * 3_600 + moment.minute * 60


def test_the_athlete_is_the_cyclist_planned_with_the_norwegian_file_and_no_levels() -> None:
    athlete = NORWEGIAN_CYCLIST
    assert methodology_of(athlete).methodology.id == "norwegian"
    assert methodology_of(CYCLIST).methodology.id == "polarized_80_20"
    assert athlete.levels == {}
    # The cyclist's snapshot, with no run's LTHR: he plans no run.
    assert athlete.snapshot.run_lthr is None
    assert (
        athlete.snapshot,
        athlete.template,
        athlete.limits,
        athlete.preferences,
        athlete.sports,
        athlete.reference_load,
        athlete.fitness,
    ) == (
        CYCLIST.snapshot,
        CYCLIST.template,
        CYCLIST.limits,
        CYCLIST.preferences,
        CYCLIST.sports,
        CYCLIST.reference_load,
        CYCLIST.fitness,
    )


def test_every_week_is_planned_with_the_norwegian_file_for_the_bike_alone() -> None:
    for one in plan(NORWEGIAN_CYCLIST):
        assert one.inputs.methodology is methodology_of(NORWEGIAN_CYCLIST)
        assert one.inputs.sports == ("bike",)


def test_the_three_weeks_are_the_cyclists_mondays_phases_and_kinds() -> None:
    assert [
        (one.which, one.outline_week.week.first_day, one.outline_week.phase, one.outline_week.kind)
        for one in weeks()
    ] == [
        ("build", date(2027, 2, 8), "build", "build"),
        ("recovery", date(2027, 2, 15), "build", "recovery"),
        ("event", date(2027, 3, 22), "taper", "taper"),
    ]
    assert [one.outline_week.planned_days for one in weeks()] == [7, 7, 6]


def test_every_week_of_the_plan_passes_the_checks_in_the_context_it_was_built_in() -> None:
    # `plan` raises on a refused week, so none of the 12 is refused.
    planned = plan(NORWEGIAN_CYCLIST)
    assert len(planned) == 12
    for one in planned:
        assert validate_week(built_of(one).week, context_of(one.inputs)) == []


def test_every_key_session_stands_at_its_first_level() -> None:
    for planned in plan(NORWEGIAN_CYCLIST):
        for one in sessions_of(planned):
            if one.key:
                assert one.level == 0, (one.day, one.template_id)


def test_no_session_on_a_monday_nor_on_the_events_day() -> None:
    for planned in plan(NORWEGIAN_CYCLIST):
        for one in sessions_of(planned):
            assert one.day.weekday() != 0
            assert one.day != EVENT_DAY


def test_every_session_starts_a_window_of_the_template_for_its_weekday_and_fits_in_it() -> None:
    for planned in plan(NORWEGIAN_CYCLIST):
        for one in sessions_of(planned):
            windows = NORWEGIAN_CYCLIST.template[WEEKDAYS[one.day.weekday()]]
            assert any(
                window.start == one.start and one.end_seconds <= _seconds(window.end)
                for window in windows
            ), (one.day, one.start, one.seconds)


def test_the_planned_minutes_are_at_most_the_cyclists_ten_hours() -> None:
    assert NORWEGIAN_CYCLIST.limits.weekly_minutes_max == 600
    for planned in plan(NORWEGIAN_CYCLIST):
        assert sum(one.seconds for one in sessions_of(planned)) <= 600 * MINUTE


def test_each_weeks_load_is_at_or_under_its_target_unless_marked_above_it() -> None:
    for planned in plan(NORWEGIAN_CYCLIST):
        built = built_of(planned)
        if not built.above_target:
            assert built.load <= planned.outline_week.target_load + ON_THE_BOUND


def test_a_long_ride_is_on_saturday() -> None:
    for planned in plan(NORWEGIAN_CYCLIST):
        for one in sessions_of(planned):
            if one.reason == "long":
                assert one.day.weekday() == 5


# --- the stored file ---------------------------------------------------------------------


def test_the_plan_built_anew_equals_the_stored_file() -> None:
    # The file is written by `python -m tests.planner.reference --write`; a
    # difference fails until it is written anew on purpose, with the reason
    # in the commit message (spec 11.3).
    text = NORWEGIAN_FIXTURE.read_text(encoding="utf-8")
    stored = json.loads(text)
    assert differences(stored, fixture(NORWEGIAN_CYCLIST)) == []
    # In the form `--write` writes: indented by two, a newline at the end.
    assert text == json.dumps(stored, indent=2) + "\n"


def test_the_stored_file_keeps_the_form_of_a_week_of_the_bike_alone() -> None:
    # A week planned for the bike alone writes no `sport` and no `brick` (stage 2's form).
    stored = json.loads(NORWEGIAN_FIXTURE.read_text(encoding="utf-8"))
    for week in stored:
        for session in week["sessions"]:
            assert "sport" not in session
            assert "brick" not in session


def test_the_stored_file_writes_a_heart_rate_ceiling_on_the_work_steps_of_a_threshold_ride() -> (
    None
):
    # The file's two threshold rides have a ceiling 5 below LTHR: 160 - 5 = 155 bpm on
    # each work step, as the stored form writes it; every other step writes none.
    stored = json.loads(NORWEGIAN_FIXTURE.read_text(encoding="utf-8"))
    ceilinged = 0
    for week in stored:
        for session in week["sessions"]:
            for item in session["steps"]:
                for step in item["steps"] if item["kind"] == "repeat" else [item]:
                    if session["template_id"] in (
                        "bike_threshold_8min",
                        "bike_threshold_12min",
                    ) and (step["kind"] == "work"):
                        assert step["hr_ceiling"] == {"below_lthr": 5, "beats": 155}
                        ceilinged += 1
                    else:
                        assert "hr_ceiling" not in step
    assert ceilinged > 0
