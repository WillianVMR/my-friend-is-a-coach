"""The ceiling of each phase: the most load a week of it can carry (spec 10.2).

The outline cuts a week's target at its phase's ceiling (`build_outline`). The
ceiling is the load of the heaviest week the week builder itself makes for the
athlete in that phase (decided by the athlete on 2026-12-03), so it writes no
rule of the builder again: every week comes from `weeks_by_count`.
"""

from collections.abc import Mapping, Sequence
from datetime import date, timedelta

from app.athlete.availability import WEEKDAYS, Limits, Weekday, Window
from app.athlete.preferences import Preferences
from app.athlete.week import DAYS_IN_A_WEEK, week_of
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PHASE_NAMES, PhaseName
from app.planner.model import Snapshot
from app.planner.outline import OutlineWeek
from app.planner.week import BIKE, Refusal, WeekInputs, weeks_by_count

# The Monday the ceiling's week starts on. Any Monday gives the same answer: the
# builder reads a day through its weekday (the rest day, the long ride's day,
# the windows of the template) and the hours between sessions, and the week has
# no week before it. One fixed Monday keeps the answer the same for the same
# inputs.
CEILING_MONDAY = date(2026, 1, 5)


def ceiling_inputs(
    phase: PhaseName,
    *,
    monday: date,
    methodology: LoadedMethodology,
    template: Mapping[Weekday, Sequence[Window]],
    limits: Limits,
    preferences: Preferences,
    snapshot: Snapshot,
    levels: Mapping[str, int],
) -> WeekInputs:
    """The week the ceiling of `phase` is built on: the whole week from `monday`.

    Seven planned days, each with the windows the template gives its weekday
    (none for a weekday it does not name), no week before and a fitness of 0.
    A `monday` that is not a Monday is a ValueError.
    """
    week = week_of(monday)
    if week.first_day != monday:
        raise ValueError("the ceiling's week starts on a Monday")
    windows = {
        monday + timedelta(days=at): tuple(template.get(WEEKDAYS[at], ()))
        for at in range(DAYS_IN_A_WEEK)
    }
    return WeekInputs(
        methodology=methodology,
        # The ceiling's path, `weeks_by_count` with `target=None`, reads only
        # the week, the phase and the planned days of this: "no target" is said
        # by `target=None`, not by the 0.0, and the kind and set_by say nothing.
        week=OutlineWeek(
            week=week,
            phase=phase,
            kind="taper" if phase == "taper" else "build",
            planned_days=DAYS_IN_A_WEEK,
            target_load=0.0,
            set_by="progression",
        ),
        windows=windows,
        limits=limits,
        preferences=preferences,
        snapshot=snapshot,
        levels=levels,
        # Read only by W-RAMP, which the ceiling does not judge.
        fitness_before=0.0,
    )


def heaviest(inputs: WeekInputs) -> float:
    """The load of the heaviest week `weeks_by_count` builds from the inputs, or 0.0.

    No target and W-RAMP not judged. Which key templates a week holds depends
    on where the week before stopped, so every start is tried: each index of
    the phase's key templates of the bike, and for each the week of every
    count of key sessions the builder tries. A refusal (a threshold missing)
    or no count with a week gives 0.0.
    """
    phase = inputs.methodology.phase(inputs.week.phase)
    starts = sum(one.sport == BIKE for one in phase.key_sessions.templates)
    most = 0.0
    for first in range(starts):
        answer = weeks_by_count(inputs, target=None, judge_ramp=False, first=first)
        if isinstance(answer, Refusal):
            # A refusal is for a threshold, whatever the start.
            return 0.0
        for one in answer:
            if one.built is not None:
                most = max(most, one.built.load)
    return most


def ceilings_on(
    monday: date,
    *,
    methodology: LoadedMethodology,
    template: Mapping[Weekday, Sequence[Window]],
    limits: Limits,
    preferences: Preferences,
    snapshot: Snapshot,
    levels: Mapping[str, int],
) -> dict[PhaseName, float]:
    """`ceilings` with its week starting on `monday`."""
    return {
        phase: heaviest(
            ceiling_inputs(
                phase,
                monday=monday,
                methodology=methodology,
                template=template,
                limits=limits,
                preferences=preferences,
                snapshot=snapshot,
                levels=levels,
            )
        )
        for phase in PHASE_NAMES
    }


def ceilings(
    *,
    methodology: LoadedMethodology,
    template: Mapping[Weekday, Sequence[Window]],
    limits: Limits,
    preferences: Preferences,
    snapshot: Snapshot,
    levels: Mapping[str, int],
) -> dict[PhaseName, float]:
    """One ceiling for each phase of `PHASE_NAMES`, in that order (spec 10.2).

    A phase's ceiling is the load of the heaviest week the week builder makes
    for the athlete in it: a whole week of the athlete's weekly template, from
    `CEILING_MONDAY`, built with no target, W-RAMP not judged, no week before
    and a fitness of 0, over every start and every count of key sessions
    (`heaviest`). A phase for which nothing builds has a ceiling of 0.0. It
    never raises on inputs the builder's constructors accept, and equal inputs
    give an equal answer.

    A week `build_week` makes from the same template, with no week before, is
    never heavier than its phase's ceiling when the week's easy rides are all
    of one template: more easy riding is then always more load, and the
    ceiling's week has as much as the rules allow. When a week can mix two
    easy-ride templates of different load an hour, such as one indoors and
    one outdoors, more easy riding is not always more load, and a week built
    for a target can come out a little heavier than the ceiling.
    """
    return ceilings_on(
        CEILING_MONDAY,
        methodology=methodology,
        template=template,
        limits=limits,
        preferences=preferences,
        snapshot=snapshot,
        levels=levels,
    )
