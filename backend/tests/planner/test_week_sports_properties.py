"""Properties of the week builder across sports (step 9 of stage 3), over made-up inputs.

The examples come from `tests.strategies.sports_week_inputs`, which draws any of the
seven sets of sports, a snapshot with every threshold and windows that name
sports; every number in them is made up. The cases worked out by hand are in
`test_week_easy_sports.py` and `test_fill_sports.py`.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date

from hypothesis import given

from app.athlete.availability import WEEKDAYS, Limits, Window
from app.athlete.preferences import Preferences
from app.methodology.schema import Methodology
from app.planner.fill import Slot, _largest, _slot, fill_templates, slots_by_sport
from app.planner.model import PlannedSession, Snapshot
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import WeekContext, sessions_per_day_max, validate_week
from tests.strategies import sports_week_inputs, week_inputs


def planned(inputs: WeekInputs) -> list[date]:
    return inputs.week.week.days[: inputs.week.planned_days]


def context_of(inputs: WeekInputs) -> WeekContext:
    return WeekContext(
        methodology=inputs.methodology,
        windows={day: tuple(inputs.windows.get(day, ())) for day in planned(inputs)},
        limits=inputs.limits,
        fitness_before=inputs.fitness_before,
        before=inputs.before,
        planned_days=inputs.week.planned_days,
    )


@given(sports_week_inputs())
def test_the_answer_is_a_week_or_a_refusal_and_never_an_exception(inputs: WeekInputs) -> None:
    assert isinstance(build_week(inputs), BuiltWeek | Refusal)


@given(sports_week_inputs())
def test_a_built_week_of_any_sports_passes_the_checks_and_keeps_to_its_sports(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return
    sessions = answer.week.sessions

    assert validate_week(answer.week, context_of(inputs)) == []
    # Of planned sports only.
    assert {one.sport for one in sessions} <= set(inputs.sports)
    # No long swim.
    assert not [one for one in sessions if one.sport == "swim" and one.reason == "long"]
    # No day with a ride and a run.
    sports_of: dict[date, set[str]] = defaultdict(set)
    for one in sessions:
        sports_of[one.day].add(one.sport)
    assert not [day for day, of_day in sports_of.items() if {"bike", "run"} <= of_day]
    # Each sport has at most one long session, and only with two easy sessions or more.
    for sport in inputs.sports:
        easy = [one for one in sessions if one.sport == sport and not one.key]
        longs = [one for one in easy if one.reason == "long"]
        assert len(longs) <= 1
        assert not longs or len(easy) >= 2


@given(sports_week_inputs())
def test_every_session_sits_in_a_window_that_allows_its_sport(inputs: WeekInputs) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return

    for one in answer.week.sessions:
        holding = [
            window
            for window in inputs.windows.get(one.day, ())
            if (window.sports is None or one.sport in window.sports)
            and window.start == one.start
            and one.end_seconds
            <= window.end.hour * 3_600 + window.end.minute * 60 + window.end.second
        ]
        assert len(holding) == 1


def _seconds_of(window: Window) -> int:
    return window.start.hour * 3_600 + window.start.minute * 60 + window.start.second


def todays_slots(
    *,
    phase: Methodology,
    days: Sequence[date],
    windows: Mapping[date, Sequence[Window]],
    keys: Sequence[PlannedSession],
    limits: Limits,
    preferences: Preferences,
    snapshot: Snapshot,
) -> tuple[Slot, ...]:
    """The rule of the bike's slots as it stood before the easy sessions went across
    sports (step 10 of stage 2), written out again as the oracle: each day keeps its
    largest slots up to its room; the long ride's slot; the largest of each day with
    neither a key session nor the long ride's slot; every slot left; each part by
    `_largest`."""
    templates = fill_templates(phase, preferences, snapshot)
    most_a_day = sessions_per_day_max(phase, limits)
    candidates: list[Slot] = []
    for day in days:
        if WEEKDAYS[day.weekday()] == preferences.rest_day:
            continue
        on_day = [one for one in keys if one.day == day]
        starts = {one.start_seconds for one in on_day}
        of_day = [
            slot
            for window in windows.get(day, ())
            if (window.sports is None or "bike" in window.sports)
            and _seconds_of(window) not in starts
            and (slot := _slot(day, window, templates)) is not None
        ]
        candidates.extend(sorted(of_day, key=_largest)[: max(most_a_day - len(on_day), 0)])
    if not candidates:
        return ()
    key_days = {one.day for one in keys}
    on_long_day = [
        one for one in candidates if WEEKDAYS[one.day.weekday()] == preferences.long_ride_day
    ]
    long = (
        min(on_long_day, key=_largest)
        if on_long_day
        else min(candidates, key=lambda one: (-one.most, one.day in key_days, *_largest(one)[1:]))
    )
    firsts: dict[date, Slot] = {}
    for slot in sorted(candidates, key=_largest):
        if slot.day not in key_days and slot.day != long.day:
            firsts.setdefault(slot.day, slot)
    second = sorted(firsts.values(), key=_largest)
    rest = sorted((one for one in candidates if one != long and one not in second), key=_largest)
    return (long, *second, *rest)


@given(week_inputs())
def test_for_the_bike_alone_the_slots_by_sport_are_todays_slots(inputs: WeekInputs) -> None:
    # The key sessions of the week built, when there is one, so that windows that
    # hold one are drawn; none otherwise.
    answer = build_week(inputs)
    keys = (
        tuple(one for one in answer.week.sessions if one.key)
        if isinstance(answer, BuiltWeek)
        else ()
    )
    phase = inputs.methodology.phase(inputs.week.phase)
    days = planned(inputs)

    assert slots_by_sport(
        phase=phase,
        days=days,
        windows=inputs.windows,
        keys=keys,
        limits=inputs.limits,
        preferences=inputs.preferences,
        snapshot=inputs.snapshot,
        sports=("bike",),
    ) == {
        "bike": todays_slots(
            phase=phase,
            days=days,
            windows=inputs.windows,
            keys=keys,
            limits=inputs.limits,
            preferences=inputs.preferences,
            snapshot=inputs.snapshot,
        )
    }
