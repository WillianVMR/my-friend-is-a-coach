"""The primitives a methodology file names (spec 9.4).

A file holds no formula: it names a primitive and gives its parameters, and
the behaviour is here, in typed and tested code. Three kinds are built, those
the Polarized file names:

- a load progression, `progression.weekly_load`, by `strategy`: `step_cycle`
  and `taper`, each with the factor of a week's load;
- a template progression, a key template's `progression`, by `strategy`:
  `ladder`, with the level a template stands at after the sessions planned at
  its level;
- a constraint, an item of `constraints`, by `rule`: six of them, each naming
  the invariant of spec 11.1 it bounds. The validator checks each against a
  week or an outline (`app.validation`).

`linear`, `hold`, `extend_duration` and the rules about runs come with the
files that name them.

Each primitive says what it does in one sentence, `describe()`, which a reader
of the plan is shown: counts of weeks, days and sessions up to ten in words,
other numbers as the file holds them, and shares as percentages.
"""

import math
from collections.abc import Mapping, Sequence
from itertools import pairwise
from typing import Annotated, Any, ClassVar, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    Tag,
    ValidationInfo,
    field_validator,
)
from pydantic_core import PydanticCustomError

_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")

Count = Annotated[int, Field(strict=True, ge=1)]
# Strictly between 0 and 1.
Part = Annotated[float, Field(strict=True, gt=0, lt=1, allow_inf_nan=False)]


def _count(number: int) -> str:
    return _WORDS[number] if 0 <= number < len(_WORDS) else str(number)


def _counted(number: int, one: str, many: str) -> str:
    return f"{_count(number)} {one if number == 1 else many}"


def _first(sentence: str) -> str:
    return sentence[0].upper() + sentence[1:]


def _percent(share: float) -> str:
    # Rounded only to shed the noise of binary fractions: 0.06 is 6%, 0.065 is 6.5%.
    return f"{round(share * 100, 6):g}%"


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def _listed(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} then {items[-1]}"


class Primitive(BaseModel):
    """A named, typed piece of behaviour a methodology file refers to."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    def describe(self) -> str:
        """What the primitive does, with its parameters, in one English sentence."""
        raise NotImplementedError


class _Params(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- load progressions ------------------------------------------------------------------


def _a_load(load: float) -> float:
    if not math.isfinite(load) or load < 0:
        raise ValueError("a load is a finite number of at least 0")
    return load


class StepCycleParams(_Params):
    build_weeks: Count
    recovery_weeks: Count
    increase: Part
    recovery_factor: Part


class StepCycle(Primitive):
    """Build weeks that climb, then lighter recovery weeks, over and over.

    A run starts with a build week at 1.0. Each build week is `increase` above
    the build week before it, across the recoveries between them; each
    recovery week is `recovery_factor` times the last build week before it
    (decision 8 of step 2.8).
    """

    strategy: Literal["step_cycle"]
    params: StepCycleParams

    def factor(self, week: int) -> float:
        """The load of week `week` (0 is the first) against the first week's."""
        if week < 0:
            raise ValueError("a run has no week before its first, week 0")
        build, recovery = self.params.build_weeks, self.params.recovery_weeks
        cycle, place = divmod(week, build + recovery)
        growth = 1 + self.params.increase
        if place < build:
            return float(growth ** (cycle * build + place))
        return float(self.params.recovery_factor * growth ** (cycle * build + build - 1))

    def is_recovery_week(self, week: int) -> bool:
        """Whether week `week` of a run (0 is the first, as in `factor`) is a recovery week.

        A run starts with its build weeks, so a week is a recovery week when its
        place in the cycle comes after them.
        """
        if week < 0:
            raise ValueError("a run has no week before its first, week 0")
        build, recovery = self.params.build_weeks, self.params.recovery_weeks
        return week % (build + recovery) >= build

    def next_build_load(self, load: float) -> float:
        """The load of the build week that follows a build week of load `load`.

        It is `increase` above it, whatever recovery weeks come between them.
        """
        return _a_load(load) * (1 + self.params.increase)

    def recovery_load(self, load: float) -> float:
        """The load of a recovery week after a build week of load `load`.

        It is `recovery_factor` times that build week, however many recovery
        weeks there are.
        """
        return _a_load(load) * self.params.recovery_factor

    def describe(self) -> str:
        params = self.params
        return _first(
            f"{_counted(params.build_weeks, 'week', 'weeks')} of building, "
            f"each {_percent(params.increase)} above the build week before it, "
            f"then {_counted(params.recovery_weeks, 'lighter week', 'lighter weeks')} "
            f"at {_percent(params.recovery_factor)} of the last build week."
        )


class TaperParams(_Params):
    weeks: Count
    volume_factors: tuple[Part, ...]
    keep_intensity: Annotated[bool, Field(strict=True)]

    @field_validator("volume_factors")
    @classmethod
    def _one_a_week_and_falling(
        cls, factors: tuple[float, ...], info: ValidationInfo
    ) -> tuple[float, ...]:
        weeks = info.data.get("weeks")
        if weeks is not None and len(factors) != weeks:
            raise PydanticCustomError(
                "volume_factors", f"there are {len(factors)} factors for {weeks} weeks"
            )
        if any(later >= earlier for earlier, later in pairwise(factors)):
            # B-TAPER: the load decreases through the taper.
            raise PydanticCustomError(
                "volume_factors", "each factor is below the one before (B-TAPER)"
            )
        return factors

    @field_validator("keep_intensity")
    @classmethod
    def _keeps_the_intensity(cls, keep: bool) -> bool:
        # A taper's key sessions are planned like any week's, which is what
        # keeping the intensity says; nothing would read false, and a file does
        # not say what nothing reads (spec 9.2).
        if not keep:
            raise PydanticCustomError(
                "keep_intensity",
                "a taper that drops the intensity is not built: keep_intensity is true",
            )
        return keep


class Taper(Primitive):
    """Less volume, week by week, before an event, keeping the intensity.

    Week n of the taper carries `volume_factors[n]` of the load of the last
    week before the taper; the factors fall every week (B-TAPER). A plan's
    taper lasts these weeks, and the event's duration is not read (spec 9.4,
    R26).
    """

    strategy: Literal["taper"]
    params: TaperParams

    def factor(self, week: int) -> float:
        """The load of week `week` of the taper (0 is the first).

        It is a share of the load of the last week before the taper, not of the
        taper's week before it.
        """
        if not 0 <= week < self.params.weeks:
            raise ValueError("the taper has no such week")
        return self.params.volume_factors[week]

    def last_factor(self) -> float:
        """The factor of the taper's last week, the lowest, since the factors fall.

        What a lighter day before a B event weighs in its week's target, as a
        share of a planned day (decided by the athlete on 2026-12-08).
        """
        return self.params.volume_factors[-1]

    def describe(self) -> str:
        params = self.params
        shares = _listed([_percent(factor) for factor in params.volume_factors])
        # keep_intensity is always true: a file that says false is refused.
        return _first(
            f"{_counted(params.weeks, 'week', 'weeks')} of tapering, at {shares} "
            f"of the load of the last week before the taper, keeping the intensity."
        )


# --- template progressions --------------------------------------------------------------


class LadderParams(_Params):
    advance_after: Count
    hold_on_miss: Annotated[bool, Field(strict=True)]


class Ladder(Primitive):
    """Climb a template's levels: the next one after `advance_after` sessions that count.

    With `hold_on_miss`, a missed session keeps the template at its level:
    only completed sessions count. Without it, every planned session at the
    level counts, missed or not. `level_after` says where a template stands
    after the sessions planned at its level; which sessions were completed is
    the caller's to say (spec 9.4, 13.1).
    """

    strategy: Literal["ladder"]
    params: LadderParams

    def level_after(self, level: int, outcomes: Sequence[bool], levels: int) -> int:
        """The template's level after the sessions planned at `level` since it was reached.

        `level` is the index of the level now, `levels` how many levels the
        template has, and `outcomes` one entry for each session planned at this
        level, oldest first: True for one completed, False for one missed. When
        the sessions that count reach `advance_after`, the answer is the next
        level, and otherwise `level`. It never climbs more than one level, and
        the top level stays the top. Raises ValueError for fewer than one level,
        or a level outside 0 to `levels` - 1.
        """
        if levels < 1:
            raise ValueError("a template climbs through at least one level")
        if not 0 <= level < levels:
            raise ValueError(
                f"the template has no level {level}: its levels run from 0 to {levels - 1}"
            )
        counted = sum(outcomes) if self.params.hold_on_miss else len(outcomes)
        if counted >= self.params.advance_after:
            return min(level + 1, levels - 1)
        return level

    def describe(self) -> str:
        params = self.params
        if params.hold_on_miss:
            return (
                f"Moves to the next level after "
                f"{_counted(params.advance_after, 'completed session', 'completed sessions')} "
                f"at a level, and a missed session holds the level where it is."
            )
        return (
            f"Moves to the next level after "
            f"{_counted(params.advance_after, 'planned session', 'planned sessions')} "
            f"at a level, completed or missed."
        )


# --- constraints ------------------------------------------------------------------------


class MaxHardDaysInRow(Primitive):
    """No more than `value` hard days one after the other (W-HARDROW).

    A day is hard when a session on it has time above low (spec 11.1).
    """

    invariant: ClassVar[str] = "W-HARDROW"
    rule: Literal["max_hard_days_in_row"]
    value: Count

    def describe(self) -> str:
        return f"At most {_counted(self.value, 'hard day', 'hard days')} in a row."


class MinHoursBetweenKeySessions(Primitive):
    """At least `value` hours between two key sessions (W-SPACING).

    The hours run from one key session's start to the next's (spec 11.1).
    """

    invariant: ClassVar[str] = "W-SPACING"
    rule: Literal["min_hours_between_key_sessions"]
    value: Count

    def describe(self) -> str:
        return f"At least {self.value} hours between two key sessions."


class MaxFitnessRampPerWeek(Primitive):
    """Projected fitness, the CTL of spec 8.6, rises by at most `value` a week (W-RAMP)."""

    invariant: ClassVar[str] = "W-RAMP"
    rule: Literal["max_fitness_ramp_per_week"]
    value: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]

    def describe(self) -> str:
        return f"Fitness rises by at most {_number(self.value)} a week."


class MaxSessionsPerDay(Primitive):
    """At most `value` sessions on a day, 1 or 2 (S-DAYMAX).

    A methodology may only tighten the default of two (spec 10.4). The lowest
    of the three limits holds, the athlete's, the methodology's and that
    default (spec 3.3); the planner applies it.
    """

    invariant: ClassVar[str] = "S-DAYMAX"
    rule: Literal["max_sessions_per_day"]
    value: Annotated[int, Field(strict=True, ge=1, le=2)]

    def describe(self) -> str:
        return f"At most {_counted(self.value, 'session', 'sessions')} on a day."


class KeyBikePowerSessionsOnTrainer(Primitive):
    """Key bike sessions above low intensity are on the trainer, by power (S-ENV, D3).

    Named in a file, every bike key template that is not low must be a
    trainer template whose targets are all against FTP, which loading checks.
    """

    invariant: ClassVar[str] = "S-ENV"
    rule: Literal["key_bike_power_sessions_on_trainer"]

    def describe(self) -> str:
        return "Key bike sessions above low intensity are ridden on the trainer, by power."


class RecoveryWeekEvery(Primitive):
    """A recovery week at least once in every `value` weeks (B-RECOVERY).

    Named with a `step_cycle` load progression, the cycle's build weeks must
    be fewer than `value`, which loading checks.
    """

    invariant: ClassVar[str] = "B-RECOVERY"
    rule: Literal["recovery_week_every"]
    value: Annotated[int, Field(strict=True, ge=2)]

    def describe(self) -> str:
        return f"A recovery week at least every {_counted(self.value, 'week', 'weeks')}."


# --- the registry and the unions --------------------------------------------------------

LOAD_PROGRESSIONS: Mapping[str, type[Primitive]] = {"step_cycle": StepCycle, "taper": Taper}
TEMPLATE_PROGRESSIONS: Mapping[str, type[Primitive]] = {"ladder": Ladder}
CONSTRAINTS: Mapping[str, type[Primitive]] = {
    "max_hard_days_in_row": MaxHardDaysInRow,
    "min_hours_between_key_sessions": MinHoursBetweenKeySessions,
    "max_fitness_ramp_per_week": MaxFitnessRampPerWeek,
    "max_sessions_per_day": MaxSessionsPerDay,
    "key_bike_power_sessions_on_trainer": KeyBikePowerSessionsOnTrainer,
    "recovery_week_every": RecoveryWeekEvery,
}
REGISTRY: Mapping[str, Mapping[str, type[Primitive]]] = {
    "load_progression": LOAD_PROGRESSIONS,
    "template_progression": TEMPLATE_PROGRESSIONS,
    "constraint": CONSTRAINTS,
}


def _named_by(field: str, prefix: str) -> Any:
    def choose(value: Any) -> str | None:
        name = value.get(field) if isinstance(value, dict) else getattr(value, field, None)
        return f"{prefix}:{name}" if isinstance(name, str) else None

    return choose


def _one_of(names: Mapping[str, object]) -> str:
    listed = list(names)
    return listed[0] if len(listed) == 1 else f"{', '.join(listed[:-1])} or {listed[-1]}"


LoadProgression = Annotated[
    Annotated[StepCycle, Tag("load:step_cycle")] | Annotated[Taper, Tag("load:taper")],
    Discriminator(
        _named_by("strategy", "load"),
        custom_error_type="strategy",
        custom_error_message=(f"a load progression's strategy is {_one_of(LOAD_PROGRESSIONS)}"),
    ),
]

TemplateProgression = Annotated[
    Annotated[Ladder, Tag("template:ladder")],
    Discriminator(
        _named_by("strategy", "template"),
        custom_error_type="strategy",
        custom_error_message=(
            f"a template progression's strategy is {_one_of(TEMPLATE_PROGRESSIONS)}"
        ),
    ),
]

Constraint = Annotated[
    Annotated[MaxHardDaysInRow, Tag("rule:max_hard_days_in_row")]
    | Annotated[MinHoursBetweenKeySessions, Tag("rule:min_hours_between_key_sessions")]
    | Annotated[MaxFitnessRampPerWeek, Tag("rule:max_fitness_ramp_per_week")]
    | Annotated[MaxSessionsPerDay, Tag("rule:max_sessions_per_day")]
    | Annotated[KeyBikePowerSessionsOnTrainer, Tag("rule:key_bike_power_sessions_on_trainer")]
    | Annotated[RecoveryWeekEvery, Tag("rule:recovery_week_every")],
    Discriminator(
        _named_by("rule", "rule"),
        custom_error_type="rule",
        custom_error_message=f"a constraint's rule is {_one_of(CONSTRAINTS)}",
    ),
]

# The tags of the unions above. Pydantic puts a union's tag in the path of an
# error inside it; a reader of the file never wrote one, so the path leaves
# them out.
TAGS = frozenset(
    {f"load:{name}" for name in LOAD_PROGRESSIONS}
    | {f"template:{name}" for name in TEMPLATE_PROGRESSIONS}
    | {f"rule:{name}" for name in CONSTRAINTS}
)
