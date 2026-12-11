"""The reference triathlete's weeks (spec 11.3): `tests.planner.reference`, `TRIATHLETE`.

The made-up triathlete has the cyclist's calendar, so the same 12 weeks, phases
and places in the cycle of build and recovery weeks as the cyclist's
(`test_reference_weeks.py` works them out): the last build week of the build
phase that a recovery week follows starts on 8 February 2027, the recovery
week on 15 February, and the event's week, which plans its six days before
the event's Sunday, 28 March, on 22 March.

The Polarized file (spec 9.3) gives each of the three sports two key
templates in every phase, short intervals then long, so the key cycle of the
bike, the run and the swim (`key_cycle`) is two rounds of a template of each
sport: bike short, run short, swim short, bike long, run long, swim long.
`per_week.max` is 2, under the sum of `per_sport_max` (2 + 1 + 1), so a week
holds at most two key sessions; how many it holds is chosen among the counts
by the distance from the phase's zone shares (`_chosen`), which cannot be
worked out by hand here, so the rotation is asserted as a property.

Every fact below is worked out from the triathlete, the file and the rules,
not read from what the plan built, but for the premise the slot test names.
"""

import json
from datetime import date, time, timedelta
from functools import cache

from app.athlete.availability import WEEKDAYS
from app.planner.fill import Slot, slots_by_sport
from app.planner.model import PlannedSession
from app.planner.week import BuiltWeek, key_cycle
from app.validation.week import ON_THE_BOUND, validate_week
from tests.planner.reference import (
    EVENT_DAY,
    TRIATHLETE,
    TRIATHLON_FIXTURE,
    TRIATHLON_LIMITS,
    TRIATHLON_TEMPLATE,
    Planned,
    context_of,
    described_item,
    fixture,
    plan,
    polarized,
    reference_weeks,
)
from tests.planner.templates import template_of
from tests.planner.test_reference_weeks import differences
from tests.validation.weeks import run_step, swim_step

MINUTE = 60

# The cycle of the three sports' key templates, from the file by `key_cycle`'s rule.
CYCLE = (
    "bike_short_intervals",
    "run_short_intervals",
    "swim_short_intervals",
    "bike_long_intervals",
    "run_long_intervals",
    "swim_long_intervals",
)


@cache
def weeks() -> tuple[Planned, ...]:
    return reference_weeks(TRIATHLETE)


def built_of(planned: Planned) -> BuiltWeek:
    assert isinstance(planned.answer, BuiltWeek), planned.answer
    return planned.answer


def sessions_of(planned: Planned) -> tuple[PlannedSession, ...]:
    return built_of(planned).week.sessions


def _seconds(moment: time) -> int:
    return moment.hour * 3_600 + moment.minute * 60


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


def test_every_week_is_planned_for_the_three_sports() -> None:
    assert all(one.inputs.sports == ("bike", "run", "swim") for one in plan(TRIATHLETE))


def test_every_week_of_the_plan_passes_the_checks_in_the_context_it_was_built_in() -> None:
    planned = plan(TRIATHLETE)
    # The cyclist's calendar: 12 weeks from 4 January 2027.
    assert len(planned) == 12
    for one in planned:
        assert validate_week(built_of(one).week, context_of(one.inputs)) == []


def test_the_key_cycle_of_the_three_sports_is_two_rounds_of_a_template_of_each() -> None:
    # Each phase merged keeps the base's key templates: no phase of the file
    # names its own.
    for phase in ("base", "build", "taper"):
        cycle = key_cycle(polarized().phase(phase), ("bike", "run", "swim"))
        assert tuple(one.id for one in cycle) == CYCLE


def test_the_weeks_key_sessions_take_the_cycle_in_turn_from_its_first_place() -> None:
    # Week after week, the key sessions are the next places of the cycle: a
    # week of k key sessions takes the k places after those of the week before
    # (`_first_after`, `_choose`: two places next to each other are of two
    # sports, so `per_sport_max` skips none), wrapping round, the first week
    # starting at the first place. No place is skipped or repeated.
    at = 0
    for one in plan(TRIATHLETE):
        keys = [template_of(session) for session in sessions_of(one) if session.key]
        expected = [CYCLE[(at + step) % len(CYCLE)] for step in range(len(keys))]
        assert sorted(keys) == sorted(expected), (one.outline_week.week.first_day, keys)
        at += len(keys)
    # Every week of seven planned days holds at least one key session
    # (`per_week.min`) and at most two (`per_week.max`).
    for one in plan(TRIATHLETE):
        count = sum(session.key for session in sessions_of(one))
        least = 1 if one.outline_week.planned_days == 7 else 0
        assert least <= count <= 2


def test_no_session_on_a_monday_nor_on_the_events_day() -> None:
    for planned in plan(TRIATHLETE):
        for one in sessions_of(planned):
            assert one.day.weekday() != 0
            assert one.day != EVENT_DAY


def test_the_events_week_plans_six_days_and_nothing_on_its_sunday() -> None:
    event = weeks()[2]
    assert event.outline_week.planned_days == 6
    saturday = date(2027, 3, 22) + timedelta(days=5)
    assert all(one.day <= saturday for one in sessions_of(event))


def test_every_session_starts_a_window_of_its_weekday_that_allows_its_sport_and_fits_in_it() -> (
    None
):
    for planned in plan(TRIATHLETE):
        for one in sessions_of(planned):
            windows = TRIATHLON_TEMPLATE[WEEKDAYS[one.day.weekday()]]
            holding = [
                window
                for window in windows
                if window.start == one.start
                and one.end_seconds <= _seconds(window.end)
                and (window.sports is None or one.sport in window.sports)
            ]
            assert holding, (one.day, one.start, one.sport, one.seconds)


def test_no_day_holds_a_ride_and_a_run_nor_more_than_two_sessions() -> None:
    for planned in plan(TRIATHLETE):
        by_day: dict[date, list[str]] = {}
        for one in sessions_of(planned):
            by_day.setdefault(one.day, []).append(one.sport)
        for sports in by_day.values():
            assert len(sports) <= 2
            assert not {"bike", "run"} <= set(sports)


def test_the_planned_minutes_are_at_most_the_triathletes_twelve_hours() -> None:
    # 12 h a week is 720 minutes.
    assert TRIATHLON_LIMITS.weekly_minutes_max == 720
    for planned in plan(TRIATHLETE):
        assert sum(one.seconds for one in sessions_of(planned)) <= 720 * MINUTE


def test_each_weeks_load_is_at_or_under_its_target_unless_marked_above_it() -> None:
    for planned in plan(TRIATHLETE):
        built = built_of(planned)
        if not built.above_target:
            assert built.load <= planned.outline_week.target_load + ON_THE_BOUND


def test_a_long_ride_is_on_saturday_and_a_long_run_on_wednesday() -> None:
    # Saturday's window of 5 h is the largest the bike may take, and the long
    # ride's day; Wednesday's window of 1 h 30 is the long run's day, and is
    # neither Saturday nor the day after it. A key session sits on neither:
    # the long run's day is left free of them first (`place_keys`), and no key
    # template is longer than Saturday's window.
    for planned in weeks():
        for one in sessions_of(planned):
            if one.reason == "long" and one.sport == "bike":
                assert one.day.weekday() == 5
            if one.reason == "long" and one.sport == "run":
                assert one.day.weekday() == 2
            assert not (one.reason == "long" and one.sport == "swim")


def test_the_evening_windows_hold_only_swims() -> None:
    # The windows of Tuesday and Thursday at 18:30 are for the swim alone.
    for planned in plan(TRIATHLETE):
        for one in sessions_of(planned):
            if one.start == time(18, 30):
                assert one.sport == "swim"


# --- the build week, by the slot rules ----------------------------------------------------


def _slot_line(slot: Slot) -> tuple[str, time, str]:
    return (slot.day.strftime("%a"), slot.window.start, slot.template.id)


def test_the_build_weeks_easy_sessions_take_the_slots_worked_out_by_hand() -> None:
    build = weeks()[0]
    sessions = sessions_of(build)
    keys = [one for one in sessions if one.key]
    # The premise, read from the build: which key sessions the week holds and
    # where. How many key sessions a week holds is not worked out by hand (see
    # the docstring), so the place of the cycle the week starts at is not
    # either; everything after is worked out from these.
    assert [(one.day.strftime("%a"), one.start, one.template_id) for one in keys] == [
        ("Tue", time(6, 0), "bike_long_intervals"),
        ("Thu", time(6, 0), "swim_short_intervals"),
    ]
    # Worked out by hand from `slots_by_sport`'s rules, minutes in brackets
    # being a slot's most. The windows that hold a key session (Tuesday and
    # Thursday at 06:00) are no candidate; the evening ones allow only the swim.
    # Candidates: the bike, outdoors first (60 to 300 min a ride): Wednesday
    # (90), Friday (60), Saturday (300), Sunday (180). The run, outdoors (30 to
    # 150): Wednesday (90), Friday (60), Saturday (150), Sunday (150). The swim,
    # in the pool (30 to 75): Tuesday 18:30 (60), Wednesday (75), Thursday
    # 18:30 (60), Friday (60), Saturday (75), Sunday (75). At most 2 sessions a
    # day (the file's 2 and the triathlete's 2).
    # Seconds so far, as minutes: bike 75 (its key session), run 0, swim 27.7
    # (1,500 m of its key session at its paces).
    # 1. The long ride: Saturday's slot, the long ride's day. Bike 375.
    # 2. The long run: Saturday now holds a ride, which a run never shares a
    #    day with; Sunday is the day after the long ride; Wednesday is the long
    #    run's day and has a slot: Wednesday. Run 90.
    # 3. Behind its share (seconds over 0.50, 0.30, 0.20): bike 750, run 300,
    #    swim 138: the swim. Open to it: Tuesday 18:30, Thursday 18:30, Friday,
    #    Sunday (Wednesday's and Saturday's windows are taken). Windows no other
    #    sport may take come first: the evening ones, both on a day that holds a
    #    session, both 60: the earlier, Tuesday 18:30. Swim 87.7 (438).
    # 4. The run (300): Friday and Sunday are open, both shared and on free
    #    days: the larger, Sunday (150). Run 240 (800).
    # 5. The swim (438): Thursday 18:30, no other sport's, before Friday. Swim
    #    147.7 (738).
    # 6. The swim (738, under the bike's 750): Friday, the last open to it.
    #    Swim 207.7.
    # 7. The bike: Wednesday and Sunday hold a run, Friday's and Saturday's
    #    windows are taken; the run: no window is left. Done.
    expected = {
        "bike": [("Sat", time(7, 0), "bike_endurance_outdoor")],
        "run": [
            ("Wed", time(6, 0), "run_endurance_outdoor"),
            ("Sun", time(7, 0), "run_endurance_outdoor"),
        ],
        "swim": [
            ("Tue", time(18, 30), "swim_endurance_pool"),
            ("Thu", time(18, 30), "swim_endurance_pool"),
            ("Fri", time(6, 0), "swim_endurance_pool"),
        ],
    }
    inputs = build.inputs
    days = inputs.week.week.days[: inputs.week.planned_days]
    slots = slots_by_sport(
        phase=polarized().phase("build"),
        days=days,
        windows=inputs.windows,
        keys=keys,
        limits=inputs.limits,
        preferences=inputs.preferences,
        snapshot=inputs.snapshot,
        sports=inputs.sports,
        before=inputs.before,
    )
    assert {sport: [_slot_line(one) for one in found] for sport, found in slots.items()} == expected
    # Each sport's easy sessions take the first of its slots, in order
    # (`allocate`); its first is its long one when it has two or more, and a
    # swim is never long.
    for sport, lines in expected.items():
        easy = [
            (one.day.strftime("%a"), one.start, one.template_id)
            for one in sessions
            if not one.key and one.sport == sport
        ]
        easy.sort(key=lambda line: [found[:2] for found in lines].index(line[:2]))
        assert easy == lines[: len(easy)]
        reasons = [
            one.reason
            for line in easy
            for one in sessions
            if (one.day.strftime("%a"), one.start) == line[:2]
        ]
        if sport != "swim" and len(easy) >= 2:
            assert reasons == ["long"] + ["fill"] * (len(easy) - 1)
        else:
            assert set(reasons) <= {"fill"}


def test_the_build_week_holds_every_planned_sport() -> None:
    # The bike and the swim hold a key session (the premise above). The run
    # holds none, so with no easy session it is at 0 s, the furthest behind its
    # share, and is the first sport the walk of the easy training moves up
    # (`_Easy`): any state with easy training has a run. The states are tried
    # from the top down within the target, no easy training last, so the week
    # holds easy training unless no state with it passes, which the first
    # assertion rules out.
    sessions = sessions_of(weeks()[0])
    assert any(not one.key for one in sessions)
    assert {one.sport for one in sessions} == {"bike", "run", "swim"}


# --- in words -------------------------------------------------------------------------------


def test_a_step_by_pace_is_described_as_the_workout_text_writes_a_pace() -> None:
    # Made-up steps: 4 min at 245 to 260 s/km, faster end first; 100 m at 101
    # to 104 s/100 m.
    assert described_item(run_step(4 * MINUTE, resolved=(245, 260))) == (
        "4 min at 4:05/km to 4:20/km"
    )
    assert described_item(swim_step(103, resolved=(101, 104), metres=100)) == (
        "100 m at 1:41/100m to 1:44/100m"
    )


# --- the stored file ---------------------------------------------------------------------


def test_the_plan_built_anew_equals_the_stored_file() -> None:
    # The file is written by `python -m tests.planner.reference --write`; a
    # difference fails until it is written anew on purpose, with the reason
    # in the commit message (spec 11.3).
    text = TRIATHLON_FIXTURE.read_text(encoding="utf-8")
    stored = json.loads(text)
    assert differences(stored, fixture(TRIATHLETE)) == []
    # In the form `--write` writes: indented by two, a newline at the end.
    assert text == json.dumps(stored, indent=2) + "\n"


def test_the_stored_file_writes_a_run_and_a_swim_step_by_their_own_keys() -> None:
    stored = json.loads(TRIATHLON_FIXTURE.read_text(encoding="utf-8"))
    steps = [
        step
        for week in stored
        for session in week["sessions"]
        for item in session["steps"]
        for step in (item["steps"] if item["kind"] == "repeat" else [item])
    ]
    assert all("sport" in session for week in stored for session in week["sessions"])
    for step in steps:
        if step["anchor"] == "css":
            assert "offset" in step
            assert "fraction" not in step
        else:
            assert "fraction" in step
            assert "offset" not in step
            assert "metres" not in step
    # The key swim's steps are by distance (the file's `distance_m`).
    assert any(step.get("metres") == 100 for step in steps)
