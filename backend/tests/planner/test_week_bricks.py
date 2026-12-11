"""The week builder places bricks (the brick step of stage 3): `app.planner.bricks`, the
brick days in `place_keys`' passes, a held brick in `slots_by_sport`, `allocate`'s
`at_least`, and whole weeks.

The shipped Polarized file's build phase and the thresholds of `PACES` unless a
test says otherwise. Its easy templates, read from the file: a ride indoors 45 min
to 2 h, outdoors 1 h to 5 h (easy rides go outdoors in these tests, so the outdoor
one is tried first); a run outdoors 30 min to 2 h 30, on the treadmill 30 min to
1 h; a swim in the pool 30 min to 1 h 15. Every window, preference and threshold
is made up. Lengths are worked out by hand beside each test, in minutes unless it
says otherwise.
"""

from dataclasses import replace
from datetime import date, time

import pytest

from app.athlete.availability import Limits, Weekday, Window
from app.athlete.bricks import BrickKind
from app.athlete.preferences import Preferences
from app.methodology.schema import Sport
from app.planner import schedule
from app.planner.bricks import asked, brick_slots, left_out, legs
from app.planner.fill import BrickSlots, Slot, allocate, fill_sessions, slots_by_sport
from app.planner.model import PlannedSession, Snapshot
from app.planner.week import BuiltWeek, build_week
from tests.planner.templates import template_of
from tests.planner.week_inputs import built, context_of, inputs, polarized, window
from tests.validation.weeks import (
    DAYS,
    FRIDAY,
    MONDAY,
    PACES,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    WEEK,
)

MINUTE = 60
EVERY: tuple[Sport, ...] = ("bike", "run", "swim")
BIKE_RUN: tuple[Sport, ...] = ("bike", "run")
FAR_ABOVE = 100_000.0

# Monday to rest; Tuesday to Friday 06:00 to 07:30, Saturday 08:00 to 12:00 and
# Sunday 08:00 to 11:00, each for any sport; the long ride on Saturday, easy rides
# outdoors (`tests.planner.test_week_easy_sports`).
WINDOWS: dict[date, list[Window]] = {
    TUESDAY: [window(time(6, 0), time(7, 30))],
    WEDNESDAY: [window(time(6, 0), time(7, 30))],
    THURSDAY: [window(time(6, 0), time(7, 30))],
    FRIDAY: [window(time(6, 0), time(7, 30))],
    SATURDAY: [window(time(8, 0), time(12, 0))],
    SUNDAY: [window(time(8, 0), time(11, 0))],
}
WISHES = Preferences(long_ride_day="sat", rest_day="mon", easy_rides="outdoor")

NO_LIMIT = Limits(max_sessions_per_day=2, weekly_minutes_max=None)
Bricks = tuple[tuple[Weekday, BrickKind], ...]
TUESDAY_ONLY: tuple[Weekday, ...] = ("tue",)
SATURDAY_ONLY: tuple[Weekday, ...] = ("sat",)

Line = tuple[str, time, str, str, int, str, int | None]


def lines(sessions: tuple[PlannedSession, ...]) -> list[Line]:
    """Each session as (weekday, start, sport, template, minutes, reason, brick)."""
    return [
        (
            one.day.strftime("%a"),
            one.start,
            one.sport,
            template_of(one),
            one.seconds // MINUTE,
            one.reason,
            one.brick,
        )
        for one in sessions
    ]


def of_day(answer: BuiltWeek, day: date) -> list[Line]:
    return lines(tuple(one for one in answer.week.sessions if one.day == day))


def slots_of(
    kind: BrickKind, windows: list[Window], *, snapshot: Snapshot = PACES
) -> BrickSlots | None:
    """The brick of `kind` on Saturday among `windows`."""
    return brick_slots(
        SATURDAY,
        kind,
        windows,
        phase=polarized().phase("build"),
        preferences=WISHES,
        snapshot=snapshot,
    )


def main_session(brick: BrickSlots, seconds: int) -> PlannedSession:
    """The brick's main leg, of `seconds`, as the week builder makes it."""
    (main,) = fill_sessions((brick.main,), (seconds,), PACES)
    return main


def whole(kind: BrickKind, windows: list[Window], main_minutes: int) -> list[Line]:
    """The brick's legs with its main leg of `main_minutes`, in race order."""
    brick = slots_of(kind, windows)
    assert brick is not None
    made = (*legs(brick, main_minutes * MINUTE, PACES), main_session(brick, main_minutes * MINUTE))
    return lines(tuple(sorted(made, key=lambda one: one.start_seconds)))


# --- a brick's window and legs -----------------------------------------------------------

SATURDAY_MORNING = [window(time(8, 0), time(12, 0))]


def test_a_bike_run_is_a_ride_sized_like_any_then_the_shortest_run() -> None:
    # The run lasts its template's least, 30. The window's 240 less 30 leave the
    # ride 210: the outdoor ride's least 60, its most min(210, 300) = 210. The ride
    # starts at 08:00; the run when the ride ends: after 150 min of riding, 10:30.
    brick = slots_of("bike_run", SATURDAY_MORNING)

    assert brick is not None
    assert (brick.main.template.id, brick.main.least, brick.main.most) == (
        "bike_endurance_outdoor",
        60 * MINUTE,
        210 * MINUTE,
    )
    assert (brick.main.after, brick.main.brick) == (0, 1)
    assert brick.before == ()
    assert [(one.template.id, one.seconds, one.brick) for one in brick.after] == [
        ("run_endurance_outdoor", 30 * MINUTE, 2)
    ]
    assert whole("bike_run", SATURDAY_MORNING, 150) == [
        ("Sat", time(8, 0), "bike", "bike_endurance_outdoor", 150, "fill", 1),
        ("Sat", time(10, 30), "run", "run_endurance_outdoor", 30, "fill", 2),
    ]


def test_a_swim_bike_starts_the_ride_when_the_shortest_swim_ends() -> None:
    # The swim 30 from 08:00; the ride from 08:30, with 240 - 30 = 210 at most.
    brick = slots_of("swim_bike", SATURDAY_MORNING)

    assert brick is not None
    assert (brick.main.least, brick.main.most, brick.main.after, brick.main.brick) == (
        60 * MINUTE,
        210 * MINUTE,
        30 * MINUTE,
        2,
    )
    assert whole("swim_bike", SATURDAY_MORNING, 210) == [
        ("Sat", time(8, 0), "swim", "swim_endurance_pool", 30, "fill", 1),
        ("Sat", time(8, 30), "bike", "bike_endurance_outdoor", 210, "fill", 2),
    ]


def test_a_swim_run_makes_the_run_the_main_leg() -> None:
    # No ride: the run is the main leg. The swim 30 from 08:00; the run from 08:30,
    # of the outdoor run, its least 30 and its most min(240 - 30, 150) = 150.
    brick = slots_of("swim_run", SATURDAY_MORNING)

    assert brick is not None
    assert (brick.main.template.id, brick.main.least, brick.main.most) == (
        "run_endurance_outdoor",
        30 * MINUTE,
        150 * MINUTE,
    )
    assert (brick.main.after, brick.main.brick) == (30 * MINUTE, 2)
    assert whole("swim_run", SATURDAY_MORNING, 45) == [
        ("Sat", time(8, 0), "swim", "swim_endurance_pool", 30, "fill", 1),
        ("Sat", time(8, 30), "run", "run_endurance_outdoor", 45, "fill", 2),
    ]


def test_a_swim_bike_run_starts_the_run_when_the_ride_ends() -> None:
    # The swim 30 and the run 30 leave the ride 240 - 60 = 180 at most. The swim
    # from 08:00, the ride from 08:30; with a ride of 100, the run from 10:10.
    brick = slots_of("swim_bike_run", SATURDAY_MORNING)

    assert brick is not None
    assert (brick.main.least, brick.main.most, brick.main.after, brick.main.brick) == (
        60 * MINUTE,
        180 * MINUTE,
        30 * MINUTE,
        2,
    )
    assert [one.brick for one in brick.before] == [1]
    assert [one.brick for one in brick.after] == [3]
    assert whole("swim_bike_run", SATURDAY_MORNING, 100) == [
        ("Sat", time(8, 0), "swim", "swim_endurance_pool", 30, "fill", 1),
        ("Sat", time(8, 30), "bike", "bike_endurance_outdoor", 100, "fill", 2),
        ("Sat", time(10, 10), "run", "run_endurance_outdoor", 30, "fill", 3),
    ]


def test_a_main_leg_of_no_length_leaves_the_later_legs_where_it_would_start() -> None:
    brick = slots_of("swim_bike_run", SATURDAY_MORNING)
    assert brick is not None

    assert lines(legs(brick, None, PACES)) == [
        ("Sat", time(8, 0), "swim", "swim_endurance_pool", 30, "fill", 1),
        ("Sat", time(8, 30), "run", "run_endurance_outdoor", 30, "fill", 3),
    ]


def test_the_window_where_the_main_leg_may_last_most_is_chosen_the_earliest_among_equals() -> None:
    # 06:00 to 07:30 leaves the ride 90 - 30 = 60; 14:00 to 17:00 leaves 150;
    # 18:00 to 21:00 leaves 150 too, but starts later.
    windows = [
        window(time(6, 0), time(7, 30)),
        window(time(18, 0), time(21, 0)),
        window(time(14, 0), time(17, 0)),
    ]
    brick = slots_of("bike_run", windows)

    assert brick is not None
    assert (brick.main.window.start, brick.main.most) == (time(14, 0), 150 * MINUTE)


def test_a_window_that_does_not_allow_every_sport_of_the_brick_is_not_its_window() -> None:
    # The long window allows the bike alone; the short one allows both, 90 - 30
    # leaving the ride 60, its least.
    windows = [
        window(time(8, 0), time(12, 0), "bike"),
        window(time(14, 0), time(15, 30), "bike", "run"),
    ]
    brick = slots_of("bike_run", windows)

    assert brick is not None
    assert (brick.main.window.start, brick.main.most) == (time(14, 0), 60 * MINUTE)
    assert slots_of("bike_run", [window(time(8, 0), time(12, 0), "bike", "swim")]) is None


def test_a_brick_with_no_room_or_no_template_has_no_window() -> None:
    # 85 min less the run's 30 leave 55: under the outdoor ride's least of 60, so
    # the next template, the indoor ride, 45 to min(55, 120) = 55.
    brick = slots_of("bike_run", [window(time(8, 0), time(9, 25))])
    assert brick is not None
    assert (brick.main.template.id, brick.main.least, brick.main.most) == (
        "bike_endurance_trainer",
        45 * MINUTE,
        55 * MINUTE,
    )
    # 70 min less 30 leave 40: no ride fits.
    assert slots_of("bike_run", [window(time(8, 0), time(9, 10))]) is None
    # No threshold pace: no run can be made, so no leg of it.
    assert slots_of("bike_run", SATURDAY_MORNING, snapshot=replace(PACES, threshold_pace=None)) is (
        None
    )
    assert slots_of("bike_run", []) is None


# --- which bricks a week asks ------------------------------------------------------------


def test_a_brick_is_asked_on_a_planned_day_not_the_rest_day_with_its_sports_planned() -> None:
    bricks: Bricks = (
        ("mon", "bike_run"),
        ("wed", "swim_run"),
        ("sat", "swim_bike_run"),
        ("sun", "bike_run"),
    )

    assert asked(bricks, WEEK, 7, "mon", EVERY) == (
        (WEDNESDAY, "swim_run"),
        (SATURDAY, "swim_bike_run"),
        (SUNDAY, "bike_run"),
    )
    # The swim not planned: only the bike_run.
    assert asked(bricks, WEEK, 7, "mon", BIKE_RUN) == ((SUNDAY, "bike_run"),)
    # Five planned days, Monday to Friday.
    assert asked(bricks, WEEK, 5, None, EVERY) == (
        (MONDAY, "bike_run"),
        (WEDNESDAY, "swim_run"),
    )


def test_left_out_names_the_asked_bricks_whose_day_holds_no_leg() -> None:
    bricks: Bricks = (("sat", "bike_run"), ("sun", "bike_run"))
    brick = slots_of("bike_run", SATURDAY_MORNING)
    assert brick is not None
    sessions = (main_session(brick, 60 * MINUTE), *legs(brick, 60 * MINUTE, PACES))

    assert left_out(bricks, WEEK, 7, None, BIKE_RUN, sessions) == ((SUNDAY, "bike_run"),)
    assert left_out(bricks, WEEK, 7, None, ("bike",), sessions) == ()


# --- the passes of the key sessions ------------------------------------------------------


def test_the_passes_leave_the_brick_days_free_and_give_up_the_long_days_first() -> None:
    given = inputs()
    context = context_of(given)
    wishes = Preferences(long_ride_day="sat", rest_day="fri", easy_rides="outdoor")
    mon, tue, wed, thu, fri, sat, sun = DAYS

    # Without the rest day, the long ride's day and the brick day; then without the
    # rest day and the brick day; then without the rest day; then every day.
    assert schedule._passes(WEEK, context, wishes, ("bike",), TUESDAY_ONLY) == [
        [mon, wed, thu, sun],
        [mon, wed, thu, sat, sun],
        [mon, tue, wed, thu, sat, sun],
        [mon, tue, wed, thu, fri, sat, sun],
    ]
    # A brick on the long ride's day: the second pass would allow what the first
    # did, and is skipped.
    assert schedule._passes(WEEK, context, wishes, ("bike",), SATURDAY_ONLY) == [
        [mon, tue, wed, thu, sun],
        [mon, tue, wed, thu, sat, sun],
        [mon, tue, wed, thu, fri, sat, sun],
    ]
    # No brick day: the three passes there were.
    assert schedule._passes(WEEK, context, wishes, ("bike",)) == [
        [mon, tue, wed, thu, sun],
        [mon, tue, wed, thu, sat, sun],
        [mon, tue, wed, thu, fri, sat, sun],
    ]


# --- allocate from at least n slots ------------------------------------------------------


def _slot(day: date, least: int, most: int, brick: int | None = None) -> Slot:
    (template,) = [
        one
        for one in polarized().phase("build").fill_sessions.templates
        if one.id == "bike_endurance_outdoor"
    ]
    return Slot(
        day=day,
        window=window(time(8, 0), time(13, 0)),
        template=template,
        least=least * MINUTE,
        most=most * MINUTE,
        brick=brick,
    )


def test_allocate_starts_from_at_least_that_many_slots() -> None:
    slots = (_slot(SATURDAY, 60, 120), _slot(SUNDAY, 60, 90, brick=1))

    def lay(minutes: int, at_least: int) -> tuple[int, ...] | None:
        found = allocate(
            slots,
            minutes * MINUTE,
            other_sessions=0,
            other_seconds=0,
            long_share=None,
            at_least=at_least,
        )
        return None if found is None else tuple(one // MINUTE for one in found)

    # 60 in one slot from 1; from 2 the first would take 60 - 60 = 0, under its
    # least, and there is no third: none.
    assert lay(60, 1) == (60,)
    assert lay(60, 2) is None
    # 150 from 2: the first takes min(120, 150 - 60) = 90, the second its 60.
    assert lay(150, 2) == (90, 60)
    # From 1, one slot cannot hold 150, over its most of 120, so two give the same.
    assert lay(150, 1) == (90, 60)
    # 120 from 1 is one slot of 120; from 2, 60 and 60.
    assert lay(120, 1) == (120,)
    assert lay(120, 2) == (60, 60)


# --- slots with a held brick -------------------------------------------------------------


def test_a_held_bricks_day_is_closed_but_for_its_main_slot() -> None:
    # The bike and the run. Thursday 06:00 to 07:30; Saturday 08:00 to 12:00 and
    # 14:00 to 16:00, a bike_run held on Saturday. No key session.
    #
    # The brick: the run 30, the ride of the morning window, 240 - 30 = 210 at most
    # (the afternoon leaves 120 - 30 = 90). Candidates: the ride's Thursday 60 to
    # 90 and the brick's main slot; the run's Thursday 30 to 90; nothing else of
    # Saturday. 1. The long ride, of the long ride's day: the main slot. 2. The long
    # run: Thursday. The main slot is taken already. 3. Thursday holds a run, so no
    # ride: nothing more.
    windows = {
        THURSDAY: [window(time(6, 0), time(7, 30))],
        SATURDAY: [window(time(8, 0), time(12, 0)), window(time(14, 0), time(16, 0))],
    }
    brick = brick_slots(
        SATURDAY,
        "bike_run",
        windows[SATURDAY],
        phase=polarized().phase("build"),
        preferences=WISHES,
        snapshot=PACES,
    )
    assert brick is not None

    found = slots_by_sport(
        phase=polarized().phase("build"),
        days=DAYS,
        windows=windows,
        keys=(),
        limits=Limits(max_sessions_per_day=2, weekly_minutes_max=None),
        preferences=WISHES,
        snapshot=PACES,
        sports=BIKE_RUN,
        bricks=(brick,),
    )

    assert found["bike"] == (brick.main,)
    assert [(one.day, one.least // MINUTE, one.most // MINUTE) for one in found["run"]] == [
        (THURSDAY, 30, 90)
    ]


def test_a_held_bricks_other_legs_are_time_of_their_sport() -> None:
    # The bike and the swim. Wednesday 18:00 to 19:00; Saturday 08:00 to 09:30, a
    # swim_bike held there: the swim 30, the ride 90 - 30 = 60, its least and most.
    #
    # 1. The long ride: the main slot, 60 of the bike. 3. Wednesday: the bike at
    # 3,600 / 0.5 = 7,200, the swim at its leg's 1,800 / 0.2 = 9,000: the bike is
    # further behind and takes it, as a ride of 60. Were the leg not counted, the
    # swim at 0 would take it.
    windows = {
        WEDNESDAY: [window(time(18, 0), time(19, 0))],
        SATURDAY: [window(time(8, 0), time(9, 30))],
    }
    brick = brick_slots(
        SATURDAY,
        "swim_bike",
        windows[SATURDAY],
        phase=polarized().phase("build"),
        preferences=WISHES,
        snapshot=PACES,
    )
    assert brick is not None

    found = slots_by_sport(
        phase=polarized().phase("build"),
        days=DAYS,
        windows=windows,
        keys=(),
        limits=Limits(max_sessions_per_day=2, weekly_minutes_max=None),
        preferences=WISHES,
        snapshot=PACES,
        sports=("bike", "swim"),
        bricks=(brick,),
    )

    assert [(one.day, one.brick) for one in found["bike"]] == [(SATURDAY, 2), (WEDNESDAY, None)]
    assert found["swim"] == ()


def test_a_bricks_other_legs_are_listed_in_race_order() -> None:
    brick = slots_of("swim_bike_run", SATURDAY_MORNING)
    assert brick is not None
    assert [(one.sport, one.seconds // MINUTE, one.brick) for one in brick.legs] == [
        ("swim", 30, 1),
        ("run", 30, 3),
    ]


# --- whole weeks -------------------------------------------------------------------------


def week_of(
    bricks: Bricks,
    *,
    sports: tuple[Sport, ...] = EVERY,
    windows: dict[date, list[Window]] = WINDOWS,
    limits: Limits = NO_LIMIT,
    target: float = FAR_ABOVE,
) -> tuple[BuiltWeek, tuple[tuple[date, BrickKind], ...]]:
    """The week built with the bricks, checked, and the bricks it left out."""
    wishes = replace(WISHES, bricks=bricks)
    given = inputs(
        windows=windows,
        preferences=wishes,
        snapshot=PACES,
        sports=sports,
        target=target,
        limits=limits,
    )
    answer = built(build_week(given), given)
    return answer, left_out(wishes.bricks, WEEK, 7, wishes.rest_day, sports, answer.week.sessions)


def test_a_brick_on_the_long_rides_day_is_the_long_ride() -> None:
    # The bike and the run, a bike_run on Saturday, the long ride's day. Its ride is
    # the long ride's slot, of the morning window (240 - 30 = 210 at most); the
    # bike has a second easy ride, on Sunday, so the first is long. The run starts
    # when the ride ends: 08:00 + 140 = 10:20.
    answer, out = week_of((("sat", "bike_run"),), sports=BIKE_RUN)

    assert out == ()
    assert of_day(answer, SATURDAY) == [
        ("Sat", time(8, 0), "bike", "bike_endurance_outdoor", 140, "long", 1),
        ("Sat", time(10, 20), "run", "run_endurance_outdoor", 30, "fill", 2),
    ]
    assert of_day(answer, SUNDAY) == [
        ("Sun", time(8, 0), "bike", "bike_endurance_outdoor", 140, "fill", None),
    ]


def test_a_brick_off_the_long_rides_day_has_the_second_easy_ride() -> None:
    # The same with the brick on Sunday: the long ride is Saturday's, and the
    # brick's ride is the bike's second easy ride, which is no long one.
    answer, out = week_of((("sun", "bike_run"),), sports=BIKE_RUN)

    assert out == ()
    assert of_day(answer, SATURDAY) == [
        ("Sat", time(8, 0), "bike", "bike_endurance_outdoor", 140, "long", None),
    ]
    assert of_day(answer, SUNDAY) == [
        ("Sun", time(8, 0), "bike", "bike_endurance_outdoor", 140, "fill", 1),
        ("Sun", time(10, 20), "run", "run_endurance_outdoor", 30, "fill", 2),
    ]


def test_a_swim_bike_runs_run_starts_when_its_ride_ends() -> None:
    answer, out = week_of((("sun", "swim_bike_run"),))

    assert out == ()
    assert of_day(answer, SUNDAY) == [
        ("Sun", time(8, 0), "swim", "swim_endurance_pool", 30, "fill", 1),
        ("Sun", time(8, 30), "bike", "bike_endurance_outdoor", 120, "fill", 2),
        ("Sun", time(10, 30), "run", "run_endurance_outdoor", 30, "fill", 3),
    ]


def test_a_bricks_day_holds_nothing_else_though_it_has_other_windows() -> None:
    windows = {
        **WINDOWS,
        SUNDAY: [window(time(8, 0), time(11, 0)), window(time(17, 0), time(19, 0))],
    }
    answer, out = week_of((("sun", "swim_bike_run"),), windows=windows)

    assert out == ()
    assert [line[-1] for line in of_day(answer, SUNDAY)] == [1, 2, 3]


def test_a_key_session_that_fits_nowhere_else_takes_the_day_and_the_brick_is_left_out() -> None:
    # Only Tuesday's window holds a key session of 70 min; the brick asked there
    # gives way, and the week is the one with no brick.
    windows = {
        TUESDAY: [window(time(6, 0), time(9, 0))],
        WEDNESDAY: [window(time(6, 0), time(6, 45))],
        THURSDAY: [window(time(6, 0), time(6, 45))],
        SATURDAY: [window(time(6, 0), time(6, 45))],
    }
    answer, out = week_of((("tue", "bike_run"),), sports=BIKE_RUN, windows=windows)
    without, _ = week_of((), sports=BIKE_RUN, windows=windows)

    assert out == ((TUESDAY, "bike_run"),)
    assert answer == without
    assert [line[3] for line in of_day(answer, TUESDAY)] == ["bike_short_intervals"]


def test_a_brick_no_window_allows_or_none_has_room_for_is_left_out() -> None:
    by_bike = {**WINDOWS, SATURDAY: [window(time(8, 0), time(12, 0), "bike")]}
    answer, out = week_of((("sat", "bike_run"),), sports=BIKE_RUN, windows=by_bike)
    assert out == ((SATURDAY, "bike_run"),)
    assert answer == week_of((), sports=BIKE_RUN, windows=by_bike)[0]

    # Saturday's 70 min less the run's 30 leave 40, too short for a ride.
    short = {**WINDOWS, SATURDAY: [window(time(8, 0), time(9, 10))]}
    answer, out = week_of((("sat", "bike_run"),), sports=BIKE_RUN, windows=short)
    assert out == ((SATURDAY, "bike_run"),)
    assert answer == week_of((), sports=BIKE_RUN, windows=short)[0]


def test_a_week_with_too_few_hours_for_two_bricks_leaves_the_earliest_out() -> None:
    # Four hours a week. A swim_bike_run on Saturday and a swim_run on Sunday need
    # at least one key session (the short intervals, 70), a ride of 60, a run of 30
    # and three legs of 30 each: 250, over 240, so no week holds both. Without
    # Saturday's, the swim_run is a run of 30 at least and a swim of 30: it is held.
    answer, out = week_of(
        (("sat", "swim_bike_run"), ("sun", "swim_run")),
        limits=Limits(max_sessions_per_day=2, weekly_minutes_max=240),
    )

    assert out == ((SATURDAY, "swim_bike_run"),)
    assert [(line[2], line[-1]) for line in of_day(answer, SUNDAY)] == [("swim", 1), ("run", 2)]


@pytest.mark.parametrize(
    ("bricks", "sports", "planned_days"),
    [
        # The swim not planned.
        ((("sat", "swim_bike"),), BIKE_RUN, 7),
        # Sunday not planned.
        ((("sun", "bike_run"),), BIKE_RUN, 6),
        # On the rest day.
        ((("mon", "bike_run"),), BIKE_RUN, 7),
    ],
)
def test_a_brick_not_asked_changes_nothing(
    bricks: Bricks, sports: tuple[Sport, ...], planned_days: int
) -> None:
    def answer(wishes: Preferences) -> object:
        return build_week(
            inputs(
                windows={**WINDOWS, MONDAY: [window(time(6, 0), time(9, 0))]},
                preferences=wishes,
                snapshot=PACES,
                sports=sports,
                target=FAR_ABOVE,
                planned_days=planned_days,
            )
        )

    assert answer(replace(WISHES, bricks=bricks)) == answer(WISHES)


def test_a_brick_is_whole_even_above_the_target() -> None:
    # A target of 1: no easy session is within it, and the week planned is the
    # first state from the top up that passes, which holds the brick whole.
    answer, out = week_of((("sat", "bike_run"),), sports=BIKE_RUN, target=1.0)

    assert out == ()
    assert answer.above_target
    assert [(line[2], line[-1]) for line in of_day(answer, SATURDAY)] == [
        ("bike", 1),
        ("run", 2),
    ]
