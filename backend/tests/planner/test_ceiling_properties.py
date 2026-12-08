"""Properties of the ceiling of each phase (spec 10.2), over made-up athletes.

The examples come from `tests.strategies`; every number in them is made up.
The cases worked out by hand are in `test_ceiling.py`: these hold for every
athlete the constructors accept.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date
from typing import get_args

from hypothesis import given
from hypothesis import strategies as st

from app.athlete.availability import WEEKDAYS, Limits, Weekday, Window
from app.athlete.preferences import Preferences
from app.athlete.week import week_of
from app.methodology.schema import PHASE_NAMES, PhaseName, Sport
from app.planner.ceiling import CEILING_MONDAY, ceiling_inputs, ceilings, why_empty
from app.planner.model import Snapshot
from app.planner.outline import OutlineWeek, SetBy, WeekKind
from app.planner.week import (
    BuiltWeek,
    Refusal,
    WeekInputs,
    build_week,
    key_cycle,
    weeks_by_count,
)
from tests.strategies import (
    SET_BYS,
    SETS_OF_SPORTS,
    TARGETS,
    Shown,
    hundredths,
    levels,
    limits,
    mondays,
    preferences,
    shown_polarized,
    snapshots,
    week_methodologies,
    weekly_templates,
)

# How far a week built for a target may be past the ceiling and still be on it:
# two loads, each a sum of floats, reached by two searches.
ON_THE_CEILING = 1e-6

# The week the ceiling builds says "no target" by asking for none; the target its
# inputs carry is not read (`ceiling_inputs`).
UNREAD_TARGET = 0.0


@dataclass(frozen=True)
class Athlete:
    """What the ceilings are worked out from."""

    methodology: Shown
    template: Mapping[Weekday, tuple[Window, ...]]
    limits: Limits
    preferences: Preferences
    snapshot: Snapshot
    levels: Mapping[str, int]
    sports: tuple[Sport, ...] = ("bike",)

    def ceilings(self) -> dict[PhaseName, float]:
        return ceilings(
            methodology=self.methodology,
            template=self.template,
            limits=self.limits,
            preferences=self.preferences,
            snapshot=self.snapshot,
            levels=self.levels,
            sports=self.sports,
        )


@st.composite
def athletes(
    draw: st.DrawFn, *, one_easy_ride: bool = False, several_sports: bool = False
) -> Athlete:
    """An athlete: a methodology (`week_methodologies`), a weekly template
    (`weekly_templates`), limits, preferences and levels, drawn by the strategies
    `week_inputs` uses, and a snapshot of one of two choices: every threshold, or each
    there or not (`snapshots`).

    With `one_easy_ride`, an athlete who rides easy on the trainer and has an FTP and no
    LTHR: the files' easy rides outdoors are by heart rate, so only the one indoors, by
    power, can be made, and every easy ride is of that one template.

    With `several_sports`, drawn after all of that so that it is drawn as it was, the
    sports, one of `SETS_OF_SPORTS`, and the shipped Polarized file in place of the
    methodology by a drawn boolean (the first choice), since only it has easy runs and
    swims; the levels are drawn again for it."""
    methodology = draw(week_methodologies())
    if one_easy_ride:
        snapshot = replace(draw(snapshots(every=True)), lthr=None)
    else:
        snapshot = draw(snapshots(every=True) | snapshots())
    athlete = Athlete(
        methodology=methodology,
        template=draw(weekly_templates()),
        limits=draw(limits()),
        preferences=draw(preferences(easy_rides="trainer" if one_easy_ride else None)),
        snapshot=snapshot,
        levels=draw(levels(methodology)),
    )
    if not several_sports:
        return athlete
    if draw(st.booleans()):
        polarized = shown_polarized()
        athlete = replace(athlete, methodology=polarized, levels=draw(levels(polarized)))
    return replace(athlete, sports=draw(st.sampled_from(SETS_OF_SPORTS)))


def whole_week(athlete: Athlete, phase: PhaseName) -> WeekInputs:
    """The week the ceiling speaks of (`ceilings`): the seven days from `CEILING_MONDAY`,
    each with its weekday's windows, no week before and a fitness of 0."""
    week = week_of(CEILING_MONDAY)
    return WeekInputs(
        methodology=athlete.methodology,
        week=OutlineWeek(
            week=week,
            phase=phase,
            kind="build",
            planned_days=7,
            target_load=UNREAD_TARGET,
            set_by="progression",
        ),
        windows={day: athlete.template[WEEKDAYS[day.weekday()]] for day in week.days},
        limits=athlete.limits,
        preferences=athlete.preferences,
        snapshot=athlete.snapshot,
        levels=athlete.levels,
        fitness_before=0.0,
        sports=athlete.sports,
    )


@given(athletes())
def test_every_phase_has_a_finite_ceiling_from_zero_and_equal_inputs_an_equal_one(
    athlete: Athlete,
) -> None:
    found = athlete.ceilings()

    assert list(found) == list(PHASE_NAMES)
    for value in found.values():
        assert math.isfinite(value)
        assert value >= 0
    assert athlete.ceilings() == found


@given(athletes())
def test_a_ceiling_is_the_load_of_the_heaviest_week_the_builder_makes(athlete: Athlete) -> None:
    found = athlete.ceilings()

    for phase in PHASE_NAMES:
        inputs = whole_week(athlete, phase)
        templates = inputs.methodology.phase(phase).key_sessions.templates
        loads: list[float] = []
        # Every start among the phase's key templates of the bike, as the week
        # before may leave any of them next.
        for first in range(sum(one.sport == "bike" for one in templates)):
            answer = weeks_by_count(inputs, target=None, judge_ramp=False, first=first)
            if isinstance(answer, Refusal):
                continue
            loads += [one.built.load for one in answer if one.built is not None]
        if loads:
            assert found[phase] in loads
            assert found[phase] == max(loads)
        else:
            assert found[phase] == 0.0


@given(
    athletes(one_easy_ride=True),
    mondays(),
    st.sampled_from(PHASE_NAMES),
    TARGETS,
    hundredths(0, 15_000),
    st.sampled_from(get_args(WeekKind)),
    st.sampled_from(SET_BYS),
)
def test_a_week_of_one_easy_ride_template_is_never_heavier_than_its_ceiling(
    athlete: Athlete,
    monday: date,
    phase: PhaseName,
    target: float,
    fitness: float,
    kind: WeekKind,
    set_by: SetBy,
) -> None:
    # Any Monday, any target and any fitness: the ceiling's docstring states this
    # only for a week of the athlete's template with no week before, and only with
    # easy rides of one template (`ceilings`).
    week = week_of(monday)
    inputs = WeekInputs(
        methodology=athlete.methodology,
        week=OutlineWeek(
            week=week,
            phase=phase,
            kind=kind,
            planned_days=7,
            target_load=target,
            set_by=set_by,
        ),
        windows={day: athlete.template[WEEKDAYS[day.weekday()]] for day in week.days},
        limits=athlete.limits,
        preferences=athlete.preferences,
        snapshot=athlete.snapshot,
        levels=athlete.levels,
        fitness_before=fitness,
    )

    answer = build_week(inputs)

    if isinstance(answer, BuiltWeek):
        assert answer.load <= athlete.ceilings()[phase] + ON_THE_CEILING


@given(athletes())
def test_a_phase_whose_ceiling_is_zero_has_a_refusal_or_only_an_empty_week(
    athlete: Athlete,
) -> None:
    found = athlete.ceilings()

    for phase in PHASE_NAMES:
        if found[phase] != 0.0:
            continue
        reason = why_empty(
            phase,
            methodology=athlete.methodology,
            template=athlete.template,
            limits=athlete.limits,
            preferences=athlete.preferences,
            snapshot=athlete.snapshot,
            levels=athlete.levels,
        )
        if reason is None:
            week = build_week(
                ceiling_inputs(
                    phase,
                    monday=CEILING_MONDAY,
                    methodology=athlete.methodology,
                    template=athlete.template,
                    limits=athlete.limits,
                    preferences=athlete.preferences,
                    snapshot=athlete.snapshot,
                    levels=athlete.levels,
                )
            )
            assert isinstance(week, BuiltWeek)
            assert week.week.sessions == ()
        else:
            assert isinstance(reason, Refusal)


# --- several sports (step 9 of stage 3) ----------------------------------------------------
#
# The properties above, for athletes of any set of sports. One is left out: that a
# week built for a target is never heavier than the ceiling when its easy rides are
# of one template. Its argument does not carry over: a week of several sports has
# easy sessions of several templates, of each sport, of different load a second, so
# more easy training is not always more load, as with two easy-ride templates
# (`ceilings`), and nothing holds such a week under the ceiling.


@given(athletes(several_sports=True))
def test_with_several_sports_every_ceiling_is_finite_from_zero_and_equal_inputs_equal(
    athlete: Athlete,
) -> None:
    found = athlete.ceilings()

    assert list(found) == list(PHASE_NAMES)
    for value in found.values():
        assert math.isfinite(value)
        assert value >= 0
    assert athlete.ceilings() == found


@given(athletes(several_sports=True))
def test_with_several_sports_a_ceiling_is_the_heaviest_week_the_builder_makes(
    athlete: Athlete,
) -> None:
    found = athlete.ceilings()

    for phase in PHASE_NAMES:
        inputs = whole_week(athlete, phase)
        loads: list[float] = []
        # Every start in the cycle of the key templates of the athlete's sports,
        # as the week before may leave any of them next.
        for first in range(len(key_cycle(inputs.methodology.phase(phase), athlete.sports))):
            answer = weeks_by_count(inputs, target=None, judge_ramp=False, first=first)
            if isinstance(answer, Refusal):
                continue
            loads += [one.built.load for one in answer if one.built is not None]
        if loads:
            assert found[phase] == max(loads)
        else:
            assert found[phase] == 0.0


@given(athletes(several_sports=True))
def test_with_several_sports_a_ceiling_of_zero_has_a_refusal_or_only_an_empty_week(
    athlete: Athlete,
) -> None:
    found = athlete.ceilings()

    for phase in PHASE_NAMES:
        if found[phase] != 0.0:
            continue
        reason = why_empty(
            phase,
            methodology=athlete.methodology,
            template=athlete.template,
            limits=athlete.limits,
            preferences=athlete.preferences,
            snapshot=athlete.snapshot,
            levels=athlete.levels,
            sports=athlete.sports,
        )
        if reason is None:
            week = build_week(whole_week(athlete, phase))
            assert isinstance(week, BuiltWeek)
            assert week.week.sessions == ()
        else:
            assert isinstance(reason, Refusal)
