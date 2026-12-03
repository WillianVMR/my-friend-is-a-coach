"""The week builder: a week of the outline made into planned sessions (spec 10.2, 10.3).

One pure function, `build_week`, puts together what the planner's other parts
make: the key sessions (`app.planner.sessions`), where they go
(`app.planner.schedule`), where the easy rides go and how long each is
(`app.planner.fill`), and the checks of a finished week
(`app.validation.week`). It writes none of their rules again.

It answers a week whose every session passes the checks of spec 11.1, or a
refusal that says why there is none, in a fixed sentence with no number and
nothing of the athlete's. The same inputs give an equal answer.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.athlete.availability import Limits, Window
from app.athlete.preferences import Preferences
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import FillTemplate, KeyTemplate, Methodology
from app.planner.model import PlannedSession, PlannedWeek, Snapshot
from app.planner.outline import OutlineWeek
from app.planner.sessions import can_resolve
from app.validation.violation import InvariantId

# What stopped the easy riding from being five minutes longer.
LimitedBy = Literal["target", "hours", "windows", "distribution", "ramp"]
# Why a week has no plan.
RefusalCase = Literal[
    "no_ftp",
    "no_lthr",
    "no_window_for_a_key_session",
    "key_sessions_cannot_be_placed",
    "no_week_passes",
]

# One fixed sentence a refusal, in plain English, with no number and nothing of
# the athlete's.
SENTENCES: dict[RefusalCase, str] = {
    "no_ftp": "A week cannot be planned without an FTP.",
    "no_lthr": "Easy rides outdoors and sessions by heart rate cannot be planned without an LTHR.",
    "no_window_for_a_key_session": "No window of the week is long enough for a key session.",
    "key_sessions_cannot_be_placed": (
        "The week's windows cannot hold the key sessions the methodology asks for "
        "and keep its rules between them."
    ),
    "no_week_passes": "No week that the windows can hold passes the methodology's rules.",
}


@dataclass(frozen=True)
class WeekInputs:
    """What a week is built from.

    `windows` holds each day's windows as they hold that day; only those of the
    week's planned days are read. `snapshot` holds the thresholds in force on
    every day of the week. `levels` gives, by key template id, the index of the
    level the template stands at; a template it does not name stands at its
    first, and a level past the template's last is its last. `fitness_before`
    is fitness on the day before the week (spec 8.6), and `before` the planned
    sessions of the week before.
    """

    methodology: LoadedMethodology
    week: OutlineWeek
    windows: Mapping[date, Sequence[Window]]
    limits: Limits
    preferences: Preferences
    snapshot: Snapshot
    levels: Mapping[str, int]
    fitness_before: float
    before: Sequence[PlannedSession] = ()

    def __post_init__(self) -> None:
        for level in self.levels.values():
            # True is an int to Python, and never a level.
            if not isinstance(level, int) or isinstance(level, bool) or level < 0:
                raise ValueError("a template's level is a whole number from 0")
        fitness = self.fitness_before
        if (
            not isinstance(fitness, int | float)
            or isinstance(fitness, bool)
            or not math.isfinite(fitness)
        ):
            raise ValueError("the fitness before the week is a finite number")


@dataclass(frozen=True)
class BuiltWeek:
    """A week built: its sessions in order of day and start, and what they come to.

    `load` is the sum of its sessions' planned loads. `limited_by` says what
    stopped the easy riding from being five minutes longer (spec 10.2 item 5).
    `above_target` says that the fewest key sessions the week could hold were
    alone above the week's target, so that the week has no easy riding.
    """

    week: PlannedWeek
    load: float
    limited_by: LimitedBy
    above_target: bool


@dataclass(frozen=True)
class Refusal:
    """Why a week has no plan, in a fixed sentence (`SENTENCES`).

    `broken` names, for `no_week_passes`, the invariants the fullest attempt
    broke, each once, in the order of the table of spec 11.1; it is empty for
    any other case.
    """

    case: RefusalCase
    sentence: str
    broken: tuple[InvariantId, ...]


def _refusal(case: RefusalCase, broken: tuple[InvariantId, ...] = ()) -> Refusal:
    return Refusal(case=case, sentence=SENTENCES[case], broken=broken)


@dataclass(frozen=True)
class CountWeek:
    """What one count of key sessions came to.

    `keys` are the key sessions of the count as made, before they are placed;
    `placed` the same sessions where they go, or None when they cannot all be
    placed; `built` the week of the count, or None when there is none.
    `broken` names, when the sessions were placed and no week passed, the
    invariants the attempt at the most easy riding broke, each once, in the
    order of the table of spec 11.1; it is empty otherwise.
    """

    count: int
    keys: tuple[PlannedSession, ...]
    placed: tuple[PlannedSession, ...] | None
    built: BuiltWeek | None
    broken: tuple[InvariantId, ...]


def _thresholds(phase: Methodology, inputs: WeekInputs) -> Refusal | None:
    """The refusal for a threshold the week cannot be planned without, or None.

    No FTP refuses every week: every key session of the bike is by power, and
    a key template by heart rate needs an FTP too for its load. Without an
    LTHR, a key template of the phase by heart rate, or a fill template of the
    phase in the environment the athlete prefers by heart rate, refuses the
    week; a fill template of the other environment is simply not used.
    """
    snapshot = inputs.snapshot
    if snapshot.ftp is None:
        return _refusal("no_ftp")
    # With an FTP, a template the snapshot cannot resolve is one by heart rate.
    needed: list[KeyTemplate | FillTemplate] = [
        *phase.key_sessions.templates,
        *(
            one
            for one in phase.fill_sessions.templates
            if one.environment == inputs.preferences.easy_rides
        ),
    ]
    if any(not can_resolve(one, snapshot) for one in needed):
        return _refusal("no_lthr")
    return None


def weeks_by_count(
    inputs: WeekInputs, *, target: float | None, judge_ramp: bool, first: int | None
) -> Refusal | tuple[CountWeek, ...]:
    """Not built yet."""
    phase = inputs.methodology.phase(inputs.week.phase)
    refused = _thresholds(phase, inputs)
    if refused is not None:
        return refused
    raise NotImplementedError


def build_week(inputs: WeekInputs) -> BuiltWeek | Refusal:
    """Not built yet."""
    answer = weeks_by_count(inputs, target=inputs.week.target_load, judge_ramp=True, first=None)
    if isinstance(answer, Refusal):
        return answer
    raise NotImplementedError
