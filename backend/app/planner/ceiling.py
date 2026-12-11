"""The ceiling of each phase: the most load a week of it can carry (spec 10.2).

The outline cuts a week's target at its phase's ceiling (`build_outline`). The
ceiling is the load of the heaviest week the week builder itself makes for the
athlete in that phase (decided by the athlete on 2026-12-03), so it writes no
rule of the builder again: every week comes from `weeks_by_count`. The week
is planned for the sports the plan is made for, the bike alone unless told
otherwise (`sports`, as `WeekInputs.sports`; step 9 of stage 3), with the
athlete's own split when there is one (`shares`, as `WeekInputs.shares`; events,
stage 3), never a week brief's: a brief is of one week, and the ceilings are of
every week of a phase. They read no double threshold day either
(`WeekInputs.doubles` stays empty here), as they read no brick and no brief
(double-threshold days, stage 3). They read the plan's distance (`distance`, as
`WeekInputs.distance`; long distance, stage 3): a phase's ceiling is of the key
templates a plan of that distance takes.
"""

from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from fractions import Fraction

from app.athlete.availability import WEEKDAYS, Limits, Weekday, Window
from app.athlete.preferences import Preferences
from app.athlete.week import DAYS_IN_A_WEEK, week_of
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PHASE_NAMES, NamedFormat, PhaseName, Sport
from app.planner.distance import planned_phase
from app.planner.model import Snapshot
from app.planner.outline import OutlineWeek
from app.planner.week import BIKE, Refusal, WeekInputs, build_week, key_cycle, weeks_by_count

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
    sports: tuple[Sport, ...] = (BIKE,),
    shares: Mapping[Sport, Fraction] | None = None,
    distance: NamedFormat | None = None,
) -> WeekInputs:
    """The week the ceiling of `phase` is built on: the whole week from `monday`.

    Seven planned days, each with the windows the template gives its weekday
    (none for a weekday it does not name), no week before, a fitness of 0, and
    `sports` the sports it is planned for, `shares` the athlete's own split (None
    for `SHARES`). A `monday` that is not a Monday is a ValueError, and so are a
    `sports` and `shares` that `WeekInputs` refuses.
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
        sports=sports,
        shares=shares,
        distance=distance,
    )


def heaviest(inputs: WeekInputs) -> float:
    """The load of the heaviest week `weeks_by_count` builds from the inputs, or 0.0.

    No target and W-RAMP not judged. Which key templates a week holds depends
    on where the week before stopped, so every start is tried: each index of
    the cycle of the key templates of the week's sports (`key_cycle`), and for
    each the week of every count of key sessions the builder tries. A refusal
    (a threshold missing) or no count with a week gives 0.0.
    """
    phase = planned_phase(inputs.methodology, inputs.week.phase, inputs.distance)
    starts = len(key_cycle(phase, inputs.sports))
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
    sports: tuple[Sport, ...] = (BIKE,),
    shares: Mapping[Sport, Fraction] | None = None,
    distance: NamedFormat | None = None,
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
                sports=sports,
                shares=shares,
                distance=distance,
            )
        )
        for phase in PHASE_NAMES
    }


def why_empty(
    phase: PhaseName,
    *,
    methodology: LoadedMethodology,
    template: Mapping[Weekday, Sequence[Window]],
    limits: Limits,
    preferences: Preferences,
    snapshot: Snapshot,
    levels: Mapping[str, int],
    sports: tuple[Sport, ...] = (BIKE,),
    shares: Mapping[Sport, Fraction] | None = None,
    distance: NamedFormat | None = None,
) -> Refusal | None:
    """Why the ceiling of `phase` is 0.0 (R39): the refusal of its own week, or None.

    A ruling: the answer is what `build_week` gives for the week the ceiling of
    the phase is built on (`ceiling_inputs` on `CEILING_MONDAY`: its target
    0.0, no week before, a fitness of 0). When the ceiling is 0.0 because no
    count has a week, whatever the start, with no target and W-RAMP not
    judged, `build_week` tries a subset of those weeks on the same inputs, so
    it refuses too, and that refusal is the answer; a refusal for a threshold
    is the same whatever the start.

    None, a ruling made after the plan of the step: the ceiling is also 0.0
    when the heaviest week the builder makes is a week with no session, as
    when the phase asks for no key session and no easy session of a planned
    sport (for the bike alone, no easy ride) fits a window of the template.
    There is then a week, an empty one, and no refusal to give. The function
    is meant for a phase whose ceiling is 0.0; asked about a phase that builds
    a heavier week it answers None as well, and it never raises on inputs the
    builder's constructors accept.
    """
    answer = build_week(
        ceiling_inputs(
            phase,
            monday=CEILING_MONDAY,
            methodology=methodology,
            template=template,
            limits=limits,
            preferences=preferences,
            snapshot=snapshot,
            levels=levels,
            sports=sports,
            shares=shares,
            distance=distance,
        )
    )
    return answer if isinstance(answer, Refusal) else None


def ceilings(
    *,
    methodology: LoadedMethodology,
    template: Mapping[Weekday, Sequence[Window]],
    limits: Limits,
    preferences: Preferences,
    snapshot: Snapshot,
    levels: Mapping[str, int],
    sports: tuple[Sport, ...] = (BIKE,),
    shares: Mapping[Sport, Fraction] | None = None,
    distance: NamedFormat | None = None,
) -> dict[PhaseName, float]:
    """One ceiling for each phase of `PHASE_NAMES`, in that order (spec 10.2).

    A phase's ceiling is the load of the heaviest week the week builder makes
    for the athlete in it: a whole week of the athlete's weekly template, from
    `CEILING_MONDAY`, planned for `sports` (the bike alone unless told
    otherwise) with the athlete's own split `shares` (None, the default, for
    `SHARES`), built with no target, W-RAMP not judged, no week before and a
    fitness of 0, over every start and every count of key sessions
    (`heaviest`). A phase for which nothing builds has a ceiling of 0.0. It
    never raises on inputs the builder's constructors accept, and equal inputs
    give an equal answer.

    A week `build_week` makes for the bike alone from the same template, with
    no week before, is never heavier than its phase's ceiling when the week's
    easy rides are all of one template: more easy riding is then always more
    load, and the ceiling's week has as much as the rules allow. When a week
    can mix two easy-ride templates of different load an hour, such as one
    indoors and one outdoors, more easy riding is not always more load, and a
    week built for a target can come out a little heavier than the ceiling.
    So may a week of several sports: its easy sessions are of several
    templates, of different load a second, and more easy training is not
    always more load there either, so nothing holds it under the ceiling.
    """
    return ceilings_on(
        CEILING_MONDAY,
        methodology=methodology,
        template=template,
        limits=limits,
        preferences=preferences,
        snapshot=snapshot,
        levels=levels,
        sports=sports,
        shares=shares,
        distance=distance,
    )
