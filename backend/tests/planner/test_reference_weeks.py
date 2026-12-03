"""The reference weeks (spec 11.3): `tests.planner.reference`.

The made-up cyclist and the Polarized file (spec 9.3) give a plan of 12 weeks,
from Monday 4 January 2027 to the event's week, which starts on Monday 22 March
(4 January + 11 x 7 days) and holds the event on its Sunday, 28 March.

Counted back from the event (spec 10.2): the taper takes its 2 weeks (15 and
22 March), the build its 7 (1 February to 8 March), the base the 3 left
(4 to 18 January). The weeks before the taper are numbered back from it, 1
being 8 March, and week n has the place (3 - n) mod 4, a place of 3 being a
recovery week: 8, 1 March and 22 February are build weeks (places 2, 1, 0),
15 February a recovery week (n = 4, place 3), 8 and 1 February and 25 January
build weeks again (n = 5 to 7), and 18 January, the base's last, a recovery
week (n = 8). So the last build week of the build phase that a recovery week
follows starts on 8 February, the recovery week on 15 February, and the
event's week, which plans its six days before the Sunday, on 22 March.

Every fact below is worked out from the cyclist and the file, not read from
what the plan built.
"""

from datetime import date, time, timedelta
from functools import cache

from app.athlete.availability import WEEKDAYS
from app.planner.model import PlannedSession
from app.planner.week import BuiltWeek
from app.validation.week import ON_THE_BOUND
from tests.planner.plans import lthr_step, repeat, step
from tests.planner.reference import (
    EVENT_DAY,
    LIMITS,
    TEMPLATE,
    Planned,
    described_item,
    reference_weeks,
)

MINUTE = 60


@cache
def weeks() -> tuple[Planned, ...]:
    return reference_weeks()


def built_of(planned: Planned) -> BuiltWeek:
    assert isinstance(planned.answer, BuiltWeek), planned.answer
    return planned.answer


def sessions_of(planned: Planned) -> tuple[PlannedSession, ...]:
    return built_of(planned).week.sessions


def _seconds(moment: time) -> int:
    return moment.hour * 3_600 + moment.minute * 60


def test_the_three_weeks_are_the_build_week_before_a_recovery_week_that_week_and_the_events() -> (
    None
):
    # The Mondays, phases, kinds and planned days of the docstring above.
    assert [
        (one.which, one.outline_week.week.first_day, one.outline_week.phase, one.outline_week.kind)
        for one in weeks()
    ] == [
        ("build", date(2027, 2, 8), "build", "build"),
        ("recovery", date(2027, 2, 15), "build", "recovery"),
        ("event", date(2027, 3, 22), "taper", "taper"),
    ]
    assert [one.outline_week.planned_days for one in weeks()] == [7, 7, 6]


def test_no_session_on_a_monday_nor_on_the_events_day() -> None:
    # The template gives Monday no window, and Monday is the rest day; the
    # event's day, Sunday 28 March, is not planned.
    for planned in weeks():
        for one in sessions_of(planned):
            assert one.day.weekday() != 0
            assert one.day != EVENT_DAY


def test_the_events_week_plans_six_days_and_nothing_after_its_saturday() -> None:
    event = weeks()[2]
    assert event.outline_week.planned_days == 6
    saturday = date(2027, 3, 22) + timedelta(days=5)
    assert all(one.day <= saturday for one in sessions_of(event))


def test_every_session_starts_a_window_of_the_template_for_its_weekday_and_fits_in_it() -> None:
    for planned in weeks():
        for one in sessions_of(planned):
            windows = TEMPLATE[WEEKDAYS[one.day.weekday()]]
            holding = [
                window
                for window in windows
                if window.start == one.start and one.end_seconds <= _seconds(window.end)
            ]
            assert holding, (one.day, one.start, one.seconds)


def test_the_build_weeks_long_ride_is_on_saturday_when_it_has_one() -> None:
    # The cyclist wishes the long ride on Saturday, whose window of 5 h is the
    # longest of the week.
    for one in sessions_of(weeks()[0]):
        if one.reason == "long":
            assert one.day.weekday() == 5


def test_each_weeks_load_is_at_or_under_its_target_unless_marked_above_it() -> None:
    for planned in weeks():
        built = built_of(planned)
        if not built.above_target:
            assert built.load <= planned.outline_week.target_load + ON_THE_BOUND


def test_the_planned_minutes_are_at_most_the_cyclists_ten_hours() -> None:
    # 10 h a week is 600 minutes.
    assert LIMITS.weekly_minutes_max == 600
    for planned in weeks():
        assert sum(one.seconds for one in sessions_of(planned)) <= 600 * MINUTE


def test_a_step_by_power_and_a_repeat_are_described_in_minutes_and_watts() -> None:
    # Made-up steps: 20 min at 140 to 188 W; 3 x (8 min, 2 min 30 s).
    assert described_item(step(20 * MINUTE, resolved=(140, 188))) == "20 min at 140 to 188 W"
    assert (
        described_item(
            repeat(
                3,
                step(8 * MINUTE, resolved=(263, 275)),
                step(150, kind="recovery", resolved=(125, 150)),
            )
        )
        == "3 x (8 min at 263 to 275 W, 2 min 30 s at 125 to 150 W)"
    )


def test_a_step_by_heart_rate_is_described_in_beats_per_minute() -> None:
    assert described_item(lthr_step(90 * MINUTE, resolved=(110, 133))) == "90 min at 110 to 133 bpm"
