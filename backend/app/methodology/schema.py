"""What a methodology file holds, and the rules it must keep (spec 9.2).

Three sports, each with its own environments and anchors, which `cross_checks`
holds a template to: the bike, on the trainer or outdoors, against FTP or
LTHR; the run, outdoors or on a treadmill, against threshold pace; the swim, in
a pool or open water, against CSS. A step is measured by time, or, in a swim
only, by distance in metres. A field the models do not know is refused, so a
file cannot say something that nothing reads.

A duration is text with units in the file and whole seconds in the model
(`app.methodology.duration`). Shares are fractions of the week's time; a
target range is a fraction of its anchor, FTP, LTHR or threshold speed, but
for CSS, whose range is an offset in seconds per 100 m from the CSS pace.

What one field or one block can check on its own is checked by its model; what
needs the whole file, such as whether a template's levels match its steps, is
checked by `cross_checks`, which names the exact field at fault.

The load progression, a template's progression and the constraints name
primitives (`app.methodology.primitives`), each by its own discriminating
field; a name the registry does not hold is refused. A phase is kept here as
the file writes it: merged onto the base, it is checked as a whole file by
`app.methodology.phases`.
"""

import re
from collections.abc import Iterator, Sequence
from typing import Annotated, Any, Literal, TypeVar

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Discriminator,
    Field,
    Tag,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from app.methodology.duration import WRITTEN_WITH_UNITS, parse_duration
from app.methodology.errors import Problem, dotted
from app.methodology.primitives import TAGS as PRIMITIVE_TAGS
from app.methodology.primitives import (
    Constraint,
    KeyBikePowerSessionsOnTrainer,
    LoadProgression,
    MaxSessionsPerDay,
    MinHoursBetweenKeySessions,
    Primitive,
    RecoveryWeekEvery,
    StepCycle,
    TemplateProgression,
)

# The id a route takes for the athlete's choice: `PUT /methodologies/chosen`.
RESERVED_ID = "chosen"

_ID = re.compile(r"[a-z][a-z0-9_]*")
_URL = re.compile(r"https?://\S+")

# How far a sum of fractions may be from 1 and still be 1.
SUM_TOLERANCE = 1e-9


def _refuse(kind: str, reason: str) -> PydanticCustomError:
    return PydanticCustomError(kind, reason)


# --- values -----------------------------------------------------------------------------


def _not_blank(text: str) -> str:
    if not text.strip():
        raise _refuse("blank", "is empty")
    return text


def _an_id(text: str) -> str:
    if not _ID.fullmatch(text):
        raise _refuse("id", "an id is lower-case letters, digits and _, starting with a letter")
    return text


def _an_address(text: str) -> str:
    if not _URL.fullmatch(text):
        raise _refuse("url", "an address starts with http:// or https://")
    return text


def _seconds(value: object) -> int:
    # A bare number above all, which YAML also makes of `1:30`.
    if not isinstance(value, str):
        raise _refuse("duration", WRITTEN_WITH_UNITS)
    try:
        return parse_duration(value)
    except ValueError as wrong:
        raise _refuse("duration", str(wrong)) from None


def _level_value(value: object) -> object:
    # A level holds counts and durations. Which one a name holds is known only
    # from the steps that use it, so `cross_checks` checks the value itself.
    if isinstance(value, bool) or not isinstance(value, int | str):
        raise _refuse("level", "a level holds whole numbers and durations")
    return value


Text = Annotated[str, Field(strict=True), AfterValidator(_not_blank)]
Id = Annotated[str, Field(strict=True), AfterValidator(_an_id)]
Address = Annotated[str, Field(strict=True), AfterValidator(_an_address)]
# Seconds, read from text with units.
Duration = Annotated[int, BeforeValidator(_seconds)]
Count = Annotated[int, Field(strict=True, ge=1)]
Share = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]
Fraction = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]
LevelValue = Annotated[int | str, BeforeValidator(_level_value)]

Sport = Literal["bike", "run", "swim"]
Environment = Literal["trainer", "outdoor", "treadmill", "pool", "open_water"]
Category = Literal["low", "moderate", "high"]
# The application's disciplines of an event and the named formats of a
# triathlon, written here because this package does not import the athlete's:
# a test holds them equal to `app.athlete.goals`' `Discipline` and `FORMATS`.
Discipline = Literal["cycling", "running", "swimming", "triathlon"]
NamedFormat = Literal["sprint", "olympic", "half", "full"]
NAMED_FORMATS: tuple[NamedFormat, ...] = ("sprint", "olympic", "half", "full")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- the header -------------------------------------------------------------------------


class Source(_Model):
    """A published work that backs some of the file's numbers."""

    title: Text
    author: Text
    year: Annotated[int, Field(strict=True, ge=1)] | None = None
    url: Address | None = None
    supports: Text


# --- the distribution -------------------------------------------------------------------


class Zone(_Model):
    """The share of the week's time in one zone: what is aimed at, and the bounds."""

    target: Share
    min: Share
    max: Share

    @model_validator(mode="after")
    def _in_order(self) -> Zone:
        if not self.min <= self.target <= self.max:
            raise _refuse("zone", "a zone's shares are min <= target <= max")
        return self


class Zones(_Model):
    low: Zone
    moderate: Zone
    high: Zone

    @model_validator(mode="after")
    def _targets_make_a_whole(self) -> Zones:
        # Each zone keeps min <= target <= max, so when the targets sum to 1 the
        # mins sum to at most 1 and the maxes to at least 1: those two follow.
        total = self.low.target + self.moderate.target + self.high.target
        if abs(total - 1) > SUM_TOLERANCE:
            raise _refuse("zones", f"the targets sum to {round(total, 6):g}, not 1")
        return self


class ShortWeek(_Model):
    """Under `under` of planned time, the shares may miss by up to `tolerance` of time.

    A very short week cannot always meet a share (spec 11.1).
    """

    under: Duration
    tolerance: Duration


class Distribution(_Model):
    basis: Literal["time_in_zone"]
    scope: Literal["week"]
    zones: Zones
    short_week: ShortWeek


# --- targets and steps ------------------------------------------------------------------


def _low_to_high(bounds: tuple[float, float]) -> tuple[float, float]:
    low, high = bounds
    if low > high:
        raise _refuse("range", "the low end is above the high end")
    return bounds


Range = Annotated[tuple[Fraction, Fraction], AfterValidator(_low_to_high)]
# Seconds per 100 m from the CSS pace: zero, more (slower) or less (faster).
Offset = Annotated[float, Field(strict=True, allow_inf_nan=False)]
OffsetRange = Annotated[tuple[Offset, Offset], AfterValidator(_low_to_high)]


class FtpTarget(_Model):
    """A fraction range of FTP: the target of a ride on the trainer."""

    anchor: Literal["ftp"]
    range: Range


class LthrTarget(_Model):
    """A fraction range of LTHR: the target of a ride outdoors, or of a capped step.

    `power_equivalent` is the range of FTP the step stands for, from which the
    planned load of a ride by heart rate is worked out (spec 8.5).
    """

    anchor: Literal["lthr"]
    range: Range
    power_equivalent: Range


class ThresholdPaceTarget(_Model):
    """A fraction range of threshold speed: the target of a run."""

    anchor: Literal["threshold_pace"]
    range: Range


class CssTarget(_Model):
    """An offset range from the CSS pace, in seconds per 100 m: the target of a swim.

    The smaller number first: `[2, 6]` is from CSS + 2 s to CSS + 6 s per
    100 m, and an end below zero is faster than CSS.
    """

    anchor: Literal["css"]
    range: OffsetRange


AnyTarget = FtpTarget | LthrTarget | ThresholdPaceTarget | CssTarget

_ANCHOR_TAGS = {
    "ftp": "target:ftp",
    "lthr": "target:lthr",
    "threshold_pace": "target:threshold_pace",
    "css": "target:css",
}


def _anchor(value: Any) -> str | None:
    anchor = value.get("anchor") if isinstance(value, dict) else getattr(value, "anchor", None)
    return _ANCHOR_TAGS.get(anchor) if isinstance(anchor, str) else None


Target = Annotated[
    Annotated[FtpTarget, Tag("target:ftp")]
    | Annotated[LthrTarget, Tag("target:lthr")]
    | Annotated[ThresholdPaceTarget, Tag("target:threshold_pace")]
    | Annotated[CssTarget, Tag("target:css")],
    Discriminator(
        _anchor,
        custom_error_type="anchor",
        custom_error_message="a target's anchor is ftp, lthr, threshold_pace or css",
    ),
]


class LevelRef(_Model):
    """A count or a duration that each level of the template gives."""

    level: Annotated[str, Field(strict=True, min_length=1)]


def _ref_or(value_tag: str, ref_tag: str) -> Any:
    def choose(value: Any) -> str:
        return ref_tag if isinstance(value, dict | LevelRef) else value_tag

    return Discriminator(choose)


DurationOrLevel = Annotated[
    Annotated[Duration, Tag("duration:value")] | Annotated[LevelRef, Tag("duration:level")],
    _ref_or("duration:value", "duration:level"),
]
CountOrLevel = Annotated[
    Annotated[Count, Tag("count:value")] | Annotated[LevelRef, Tag("count:level")],
    _ref_or("count:value", "count:level"),
]


BOTH_LENGTHS = "a step has a duration or a distance_m, never both"
NO_LENGTH = "a step has a duration, or in a swim a distance_m"


class Step(_Model):
    """A stretch of a session at one target, measured by time or by distance.

    Exactly one of `duration` and `distance_m`, a whole number of metres from
    1. Only a swim step may be measured by distance, which `cross_checks`
    makes sure of; a swim step may still be measured by time.
    """

    type: Literal["warmup", "work", "recovery", "cooldown"]
    duration: DurationOrLevel | None = None
    distance_m: Count | None = None
    target: Target

    @field_validator("duration", "distance_m", mode="before")
    @classmethod
    def _written_with_a_value(cls, value: object) -> object:
        # Absent is how a step leaves one of the two out; `null` says nothing.
        if value is None:
            raise _refuse("blank", "is empty")
        return value

    @model_validator(mode="after")
    def _one_length(self) -> Step:
        if self.duration is not None and self.distance_m is not None:
            raise _refuse("step_length", BOTH_LENGTHS)
        if self.duration is None and self.distance_m is None:
            raise _refuse("step_length", NO_LENGTH)
        return self


def _not_a_repeat(value: object) -> object:
    if isinstance(value, dict) and value.get("type") == "repeat":
        raise _refuse("nested_repeat", "a repeat cannot hold another repeat")
    return value


_PLAIN_TYPES = frozenset({"warmup", "work", "recovery", "cooldown"})
_STEP_TYPES = "a step's type is warmup, work, recovery, cooldown or repeat"


def _step_kind(value: Any) -> str | None:
    kind = value.get("type") if isinstance(value, dict) else getattr(value, "type", None)
    if kind in _PLAIN_TYPES:
        return "step:plain"
    return "step:repeat" if kind == "repeat" else None


InnerStep = Annotated[Step, BeforeValidator(_not_a_repeat)]


class Repeat(_Model):
    """Steps done `count` times over. A repeat holds no repeat."""

    type: Literal["repeat"]
    count: CountOrLevel
    steps: Annotated[tuple[InnerStep, ...], Field(min_length=1)]


AnyStep = Annotated[
    Annotated[Step, Tag("step:plain")] | Annotated[Repeat, Tag("step:repeat")],
    Discriminator(_step_kind, custom_error_type="step", custom_error_message=_STEP_TYPES),
]

# Every tag above. Pydantic puts a union's tag in the path of an error inside
# it; a reader of the file never wrote one, so the path leaves them out.
_TAGS = PRIMITIVE_TAGS | frozenset(
    {
        *_ANCHOR_TAGS.values(),
        "duration:value",
        "duration:level",
        "count:value",
        "count:level",
        "step:plain",
        "step:repeat",
    }
)


# --- templates --------------------------------------------------------------------------


class HrCeiling(_Model):
    """A heart rate a key template's work steps stay at or below (spec 9.5).

    `below_lthr` beats below the LTHR of the template's sport: the bike's for a
    ride, the run's for a run. It holds on every step of type `work`, inside a
    repeat or not. A swim has none, and neither has a template whose targets
    are heart rates already (`cross_checks`).
    """

    below_lthr: Count

    def describe(self) -> str:
        """The ceiling, with its number, in one English sentence."""
        beats = "beat" if self.below_lthr == 1 else "beats"
        return f"A heart rate ceiling on every work step: {self.below_lthr} {beats} below LTHR."


LONG_IS_TRUE = "long is written true, or left out"


class KeyTemplate(_Model):
    """A quality session: the steps, and the levels it climbs through, if any.

    Of any of the three sports; its environment and its targets are its sport's
    own, which `cross_checks` makes sure of.

    `distance` names the triathlon format a template is for: a plan of that
    distance takes the templates of that distance in place of those with
    none (`key_templates_for`), and a file has one only for a format its
    `meant_for` names. `long` marks a bike or a run template as its sport's
    long session in a week that takes it; only `true` is written.
    """

    id: Id
    name: Text
    description: Text
    sport: Sport
    environment: Environment
    category: Category
    steps: Annotated[tuple[AnyStep, ...], Field(min_length=1)]
    levels: tuple[dict[str, LevelValue], ...] | None = None
    progression: TemplateProgression | None = None
    hr_ceiling: HrCeiling | None = None
    distance: NamedFormat | None = None
    long: Literal[True] | None = None

    @field_validator("hr_ceiling", "distance", mode="before")
    @classmethod
    def _written_with_a_value(cls, value: object) -> object:
        # Absent is how a template leaves one of these out; `null` says nothing.
        if value is None:
            raise _refuse("blank", "is empty")
        return value

    @field_validator("long", mode="before")
    @classmethod
    def _only_true(cls, value: object) -> object:
        # Absent is how a template is not long: `null` says nothing, and
        # `false`, or a 1 that Pydantic would take for true, is refused.
        if value is None:
            raise _refuse("blank", "is empty")
        if value is not True:
            raise _refuse("long", LONG_IS_TRUE)
        return value

    def level_values(self, index: int) -> dict[str, int]:
        """The counts and the durations, in seconds, that one level gives the steps.

        A count is written as a whole number and a duration as text, which
        `cross_checks` makes sure of before a template is loaded.
        """
        if self.levels is None:
            raise ValueError("this template has no levels")
        return {
            name: parse_duration(value) if isinstance(value, str) else value
            for name, value in self.levels[index].items()
        }


class DurationRange(_Model):
    min: Duration
    max: Duration

    @model_validator(mode="after")
    def _in_order(self) -> DurationRange:
        if self.min > self.max:
            raise _refuse("duration_range", "min is longer than max")
        return self


class FillTemplate(_Model):
    """An easy session of any sport: a length within bounds, at one target.

    Its environment and its target are its sport's own (`cross_checks`).
    """

    id: Id
    name: Text
    description: Text
    sport: Sport
    environment: Environment
    category: Literal["low"]
    duration: DurationRange
    target: Target


# --- the blocks -------------------------------------------------------------------------


class PerWeek(_Model):
    min: Annotated[int, Field(strict=True, ge=0)]
    max: Annotated[int, Field(strict=True, ge=0)]

    @model_validator(mode="after")
    def _in_order(self) -> PerWeek:
        if self.min > self.max:
            raise _refuse("per_week", "min is more than max")
        return self


def _hours(number: int) -> str:
    return f"{number} {'hour' if number == 1 else 'hours'}"


def _double_days(number: int) -> str:
    return f"{number} {'double day' if number == 1 else 'double days'}"


class DoubleDays(_Model):
    """That the file plans double threshold days, and their two bounds (spec 9.5, R77).

    A double day is two threshold sessions, key sessions of category
    `moderate`, on one day. `per_week_max` is the most such days a week;
    `hours_between_min` the whole hours from the end of the day's first
    session to the start of its second. What is not a number is fixed in
    code, not written in a file: the athlete names the weekdays, a double day
    is planned in build weeks only, each session at its template's first
    level, and in a day of one sport the template with the longer work step
    comes first.
    """

    per_week_max: Count
    hours_between_min: Annotated[int, Field(strict=True, ge=1, le=12)]

    def describe(self) -> str:
        """What a double day is, with the two numbers, in one English sentence."""
        return (
            "Double threshold days: two threshold sessions on one day, on the weekdays "
            "the athlete names, in build weeks only, each at its template's first level, "
            f"the second starting at least {_hours(self.hours_between_min)} after the first "
            f"ends; at most {_double_days(self.per_week_max)} a week."
        )


class KeySessions(_Model):
    per_week: PerWeek
    per_sport_max: dict[Sport, Annotated[int, Field(strict=True, ge=0)]]
    # Absent where the file plans no double day.
    double_days: DoubleDays | None = None
    templates: Annotated[tuple[KeyTemplate, ...], Field(min_length=1)]

    @field_validator("double_days", mode="before")
    @classmethod
    def _written_with_a_value(cls, value: object) -> object:
        # Absent is how a file leaves double days out; `null` says nothing.
        if value is None:
            raise _refuse("blank", "is empty")
        return value

    @model_validator(mode="after")
    def _reachable(self) -> KeySessions:
        reachable = sum(self.per_sport_max.values())
        if self.per_week.max > reachable:
            raise _refuse(
                "key_sessions",
                f"per_week.max is {self.per_week.max}, and per_sport_max adds up to {reachable}",
            )
        return self


class LongSession(_Model):
    max_share_of_week: Annotated[float, Field(strict=True, gt=0, le=1, allow_inf_nan=False)]


class FillSessions(_Model):
    templates: Annotated[tuple[FillTemplate, ...], Field(min_length=1)]
    long_session: dict[Sport, LongSession]


PhaseName = Literal["base", "build", "peak", "taper"]
# The phases of spec 10.2, in the order they come before an event.
PHASE_NAMES: tuple[PhaseName, ...] = ("base", "build", "peak", "taper")


class PhaseOverride(_Model):
    """What a phase changes of the blocks that shape a week, as the file writes it.

    Each block is kept as written: only once it is merged onto the base file
    (`app.methodology.phases`) is the whole checked, by the same model and
    the same cross-checks as the file itself.

    `weeks` is how long the phase lasts. It is not a block: it is never merged,
    and the merged view of a phase holds none. A build or a peak phase says it,
    and a base or a taper phase cannot (`cross_checks`): the base takes the
    weeks that remain, and the taper lasts as long as its load progression.
    """

    weeks: Count | None = None
    intensity_distribution: dict[str, Any] | None = None
    key_sessions: dict[str, Any] | None = None
    fill_sessions: dict[str, Any] | None = None
    progression: dict[str, Any] | None = None
    constraints: list[Any] | None = None


FORMATS_ONLY_FOR_A_TRIATHLON = "only a triathlon has formats"
A_FORMAT_TWICE = "a format is named twice"

_DISCIPLINE_WORDS: dict[Discipline, str] = {
    "cycling": "a cycling event",
    "running": "a running event",
    "swimming": "a swimming event",
    "triathlon": "a triathlon",
}
_FORMAT_WORDS: dict[NamedFormat, str] = {
    "sprint": "a sprint",
    "olympic": "an Olympic",
    "half": "a half",
    "full": "a full",
}


def _either(words: Sequence[str]) -> str:
    if len(words) == 1:
        return words[0]
    return f"{', '.join(words[:-1])} or {words[-1]}"


class MeantFor(_Model):
    """What a file is meant for: one discipline, and for a triathlon, which formats.

    Absent from a file, the file is meant for anything. `formats` names
    triathlon formats, at least one and each once, and only with the
    discipline `triathlon`; a format named here is one a key template's
    `distance` may name (`cross_checks`).
    """

    discipline: Discipline
    formats: Annotated[tuple[NamedFormat, ...], Field(min_length=1)] | None = None

    @field_validator("formats", mode="before")
    @classmethod
    def _written_with_a_value(cls, value: object) -> object:
        # Absent is how a file leaves the formats out; `null` says nothing.
        if value is None:
            raise _refuse("blank", "is empty")
        return value

    @field_validator("formats")
    @classmethod
    def _each_once(cls, value: tuple[str, ...] | None) -> tuple[str, ...] | None:
        if value is not None and len(set(value)) != len(value):
            raise _refuse("formats", A_FORMAT_TWICE)
        return value

    @model_validator(mode="after")
    def _formats_of_a_triathlon(self) -> MeantFor:
        if self.formats is not None and self.discipline != "triathlon":
            raise _refuse("meant_for", FORMATS_ONLY_FOR_A_TRIATHLON)
        return self

    def describe(self) -> str:
        """What the file is meant for, in one English sentence.

        The formats are said in the order sprint, olympic, half, full, however
        the file lists them.
        """
        if self.formats is None:
            return f"Meant for {_DISCIPLINE_WORDS[self.discipline]}."
        named = [_FORMAT_WORDS[one] for one in NAMED_FORMATS if one in self.formats]
        return f"Meant for {_either(named)} distance triathlon."


class Progression(_Model):
    """How the load changes from week to week: a load progression primitive."""

    weekly_load: LoadProgression


_Rule = TypeVar("_Rule", bound=Primitive)


class Methodology(_Model):
    """A whole methodology file."""

    schema_version: Literal[1]
    id: Id
    name: Text
    version: Annotated[int, Field(strict=True, ge=1)]
    summary: Text
    sports: Annotated[tuple[Sport, ...], Field(min_length=1)]
    # Absent where the file is meant for anything; a phase does not change it.
    meant_for: MeantFor | None = None
    sources: Annotated[tuple[Source, ...], Field(min_length=1)]
    intensity_distribution: Distribution
    key_sessions: KeySessions
    fill_sessions: FillSessions
    progression: Progression
    # Each rule at most once, which `cross_checks` makes sure of.
    constraints: tuple[Constraint, ...]
    # Empty in the merged view of a phase.
    phases: dict[PhaseName, PhaseOverride] = Field(default_factory=dict)

    def constraint(self, kind: type[_Rule]) -> _Rule | None:
        """The constraint of this kind the file names, if it names one."""
        for constraint in self.constraints:
            if isinstance(constraint, kind):
                return constraint
        return None

    @field_validator("meant_for", mode="before")
    @classmethod
    def _written_with_a_value(cls, value: object) -> object:
        # Absent is how a file is meant for anything; `null` says nothing.
        if value is None:
            raise _refuse("blank", "is empty")
        return value

    @field_validator("id")
    @classmethod
    def _not_reserved(cls, value: str) -> str:
        if value == RESERVED_ID:
            raise _refuse("id", f"{RESERVED_ID} is reserved by a route and cannot be an id")
        return value

    @field_validator("sports")
    @classmethod
    def _each_once(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise _refuse("sports", "a sport is named twice")
        return value


# --- which key templates a plan takes ---------------------------------------------------


def _taken(templates: Sequence[KeyTemplate], distance: NamedFormat | None) -> list[int]:
    if distance is not None:
        family = [index for index, one in enumerate(templates) if one.distance == distance]
        if family:
            return family
    return [index for index, one in enumerate(templates) if one.distance is None]


def key_templates_for(
    templates: Sequence[KeyTemplate], distance: NamedFormat | None
) -> tuple[KeyTemplate, ...]:
    """The key templates a plan of `distance` takes from a phase's list, in its order.

    The one place that decides it. When the plan has a distance and the list
    holds a template of that distance, the templates of that distance and no
    other; otherwise, a plan with no distance included, the templates with no
    distance. A plan takes exactly one group.
    """
    return tuple(templates[index] for index in _taken(templates, distance))


def _groups(methodology: Methodology) -> Iterator[tuple[NamedFormat | None, list[int]]]:
    # Every group of key templates a plan can take from this list, each once,
    # by the indices of its templates: no distance, then each format the file
    # is meant for that has templates of its own here. A format with none
    # takes the group with no distance, already given.
    templates = methodology.key_sessions.templates
    meant_for = methodology.meant_for
    formats = meant_for.formats if meant_for is not None and meant_for.formats else ()
    given: list[list[int]] = []
    for distance in (None, *formats):
        taken = _taken(templates, distance)
        if taken in given:
            continue
        given.append(taken)
        yield distance, taken


# --- Pydantic's errors as problems ------------------------------------------------------


def _reason(error: Any) -> str:
    kind = error["type"]
    if kind == "missing":
        return "is required"
    if kind == "extra_forbidden":
        return "is not a field here"
    if kind == "too_short" and error.get("ctx", {}).get("min_length") == 1:
        return "is empty"
    return str(error["msg"])


def _echo(error: Any) -> bool:
    # A list whose items all failed is also too short "after validation": the
    # items' own errors say why, and that one would only add noise.
    return error["type"] == "too_short" and bool(error["input"])


def problems_of(error: ValidationError) -> list[Problem]:
    """Each error Pydantic found, as a path a reader of the file can follow."""
    return [
        Problem(
            dotted(part for part in item["loc"] if part not in _TAGS and part != "[key]"),
            _reason(item),
        )
        for item in error.errors()
        if not _echo(item)
    ]


# --- what needs the whole file ----------------------------------------------------------

Path = tuple[str | int, ...]


def _level_refs(
    steps: Sequence[Step | Repeat], at: Path
) -> Iterator[tuple[Path, Literal["count", "duration"], LevelRef]]:
    for index, step in enumerate(steps):
        here = (*at, "steps", index)
        if isinstance(step, Repeat):
            if isinstance(step.count, LevelRef):
                yield (*here, "count"), "count", step.count
            yield from _level_refs(step.steps, here)
        elif isinstance(step.duration, LevelRef):
            yield (*here, "duration"), "duration", step.duration


def _targets(steps: Sequence[Step | Repeat], at: Path) -> Iterator[tuple[Path, AnyTarget]]:
    for index, step in enumerate(steps):
        here = (*at, "steps", index)
        if isinstance(step, Repeat):
            yield from _targets(step.steps, here)
        else:
            yield (*here, "target"), step.target


def _check_levels(template: KeyTemplate, at: Path) -> Iterator[Problem]:
    refs = list(_level_refs(template.steps, at))
    levels = template.levels
    if levels is None:
        if refs:
            yield Problem(dotted((*at, "levels")), "is required when a step refers to a level")
        if template.progression is not None:
            yield Problem(
                dotted((*at, "progression")), "only a template with levels has a progression"
            )
        return
    if template.progression is None:
        yield Problem(dotted((*at, "progression")), "is required with levels")
    if not refs:
        yield Problem(dotted((*at, "levels")), "no step refers to a level")
        return
    if len(levels) < 2:
        yield Problem(dotted((*at, "levels")), "a template climbs through at least two levels")
    names = set(levels[0])
    for index, level in enumerate(levels[1:], start=1):
        if set(level) != names:
            yield Problem(
                dotted((*at, "levels", index)), "does not have the same names as levels[0]"
            )
    uses: dict[str, Literal["count", "duration"]] = {}
    for path, use, ref in refs:
        if ref.level not in names:
            yield Problem(dotted(path), f"no level holds {ref.level}")
        elif uses.setdefault(ref.level, use) != use:
            yield Problem(
                dotted(path), f"the level {ref.level} is used as a count and as a duration"
            )
    for name in sorted(names - uses.keys()):
        yield Problem(dotted((*at, "levels", 0, name)), "no step refers to this level")
    for index, level in enumerate(levels):
        for name, value in level.items():
            where = dotted((*at, "levels", index, name))
            if uses.get(name) == "count" and not (isinstance(value, int) and value >= 1):
                yield Problem(where, "a count is a whole number of at least 1")
            if uses.get(name) == "duration":
                try:
                    _seconds(value)
                except PydanticCustomError as wrong:
                    yield Problem(where, wrong.message())


# Each sport's environments and anchors, and the sentences that hold a
# template to them.
ENVIRONMENTS: dict[Sport, frozenset[Environment]] = {
    "bike": frozenset({"trainer", "outdoor"}),
    "run": frozenset({"outdoor", "treadmill"}),
    "swim": frozenset({"pool", "open_water"}),
}
ANCHORS: dict[Sport, frozenset[str]] = {
    "bike": frozenset({"ftp", "lthr"}),
    "run": frozenset({"threshold_pace"}),
    "swim": frozenset({"css"}),
}
NOT_ITS_ENVIRONMENT: dict[Sport, str] = {
    "bike": "a bike template's environment is trainer or outdoor",
    "run": "a run template's environment is outdoor or treadmill",
    "swim": "a swim template's environment is pool or open_water",
}
NOT_ITS_ANCHOR: dict[Sport, str] = {
    "bike": "a bike template's targets are against ftp or lthr",
    "run": "a run template's targets are against threshold_pace",
    "swim": "a swim template's targets are against css",
}
DISTANCE_NOT_A_SWIM = (
    "only a swim step is measured by distance: a step of another sport has a duration"
)


def _check_environment(template: KeyTemplate | FillTemplate, at: Path) -> Iterator[Problem]:
    if template.environment not in ENVIRONMENTS[template.sport]:
        yield Problem(dotted((*at, "environment")), NOT_ITS_ENVIRONMENT[template.sport])


def _check_anchors(
    template: KeyTemplate | FillTemplate, targets: list[tuple[Path, AnyTarget]]
) -> Iterator[Problem]:
    for path, target in targets:
        if target.anchor not in ANCHORS[template.sport]:
            yield Problem(dotted(path), NOT_ITS_ANCHOR[template.sport])


def _distances(steps: Sequence[Step | Repeat], at: Path) -> Iterator[Path]:
    for index, step in enumerate(steps):
        here = (*at, "steps", index)
        if isinstance(step, Repeat):
            yield from _distances(step.steps, here)
        elif step.distance_m is not None:
            yield (*here, "distance_m")


def _check_distance(template: KeyTemplate, at: Path) -> Iterator[Problem]:
    if template.sport == "swim":
        return
    for path in _distances(template.steps, at):
        yield Problem(dotted(path), DISTANCE_NOT_A_SWIM)


def _check_outdoor(
    template: KeyTemplate | FillTemplate, at: Path, targets: list[tuple[Path, AnyTarget]]
) -> Iterator[Problem]:
    # Spec 10.5 and D3: power targets are for the trainer; outside, an easy
    # ride by heart rate.
    if template.sport != "bike" or template.environment != "outdoor":
        return
    if template.category != "low":
        yield Problem(dotted((*at, "category")), "an outdoor ride is low intensity (spec 10.5)")
    for path, target in targets:
        if target.anchor != "lthr":
            yield Problem(
                dotted(path), "an outdoor ride has heart rate targets, against lthr (spec 10.5)"
            )


def _check_on_trainer(
    template: KeyTemplate, at: Path, targets: list[tuple[Path, AnyTarget]]
) -> Iterator[Problem]:
    # Named in a file, key_bike_power_sessions_on_trainer (S-ENV, D3): a bike
    # key session above low intensity is ridden on the trainer, by power.
    rule = "key_bike_power_sessions_on_trainer"
    if template.sport != "bike" or template.category == "low":
        return
    if template.environment != "trainer":
        yield Problem(
            dotted((*at, "environment")),
            f"a key bike session above low intensity is on the trainer ({rule})",
        )
    for path, target in targets:
        if target.anchor != "ftp":
            yield Problem(
                dotted(path),
                f"a key bike session above low intensity has power targets, against ftp ({rule})",
            )


ONE_TARGET_KIND = "one target kind per workout: its steps are all against one anchor (spec 14.3)"


def _check_one_target_kind(at: Path, targets: list[tuple[Path, AnyTarget]]) -> Iterator[Problem]:
    # Spec 14.3 and R46: a workout is sent with one target kind, so a session of
    # two would have no workout text to publish. Every template, whatever its
    # sport, environment or category; once a template, at the template itself.
    if len({target.anchor for _, target in targets}) > 1:
        yield Problem(dotted(at), ONE_TARGET_KIND)


SWIM_HAS_NO_HR_CEILING = "a swim template has no heart rate ceiling"
HR_TARGETS_HAVE_NO_HR_CEILING = "a template with heart rate targets has no heart rate ceiling"
NO_WORK_FOR_THE_HR_CEILING = (
    "a heart rate ceiling is held on work steps, and this template has none"
)


def _works(steps: Sequence[Step | Repeat]) -> Iterator[Step]:
    for step in steps:
        if isinstance(step, Repeat):
            yield from _works(step.steps)
        elif step.type == "work":
            yield step


def _check_hr_ceiling(
    template: KeyTemplate, at: Path, targets: list[tuple[Path, AnyTarget]]
) -> Iterator[Problem]:
    # Spec 9.5 holds a ceiling on every work step. A swim has none, as the
    # plan of the Norwegian step decided (heart rate in the water is not
    # reliable enough to hold a session to), and nothing more is said of its
    # ceiling. A template by heart rate already needs no ceiling, and one with
    # no work step has nothing to hold it on.
    if template.hr_ceiling is None:
        return
    where = dotted((*at, "hr_ceiling"))
    if template.sport == "swim":
        yield Problem(where, SWIM_HAS_NO_HR_CEILING)
        return
    if any(target.anchor == "lthr" for _, target in targets):
        yield Problem(where, HR_TARGETS_HAVE_NO_HR_CEILING)
    if next(_works(template.steps), None) is None:
        yield Problem(where, NO_WORK_FOR_THE_HR_CEILING)


DISTANCE_NOT_MEANT_FOR = (
    "a key template has a distance only in a file meant for a triathlon of that format "
    "(meant_for.formats)"
)
SWIM_IS_NEVER_LONG = "a swim is never called long: only a bike or a run key template is"
NO_TEMPLATE_WITHOUT_A_DISTANCE = (
    "a plan with no distance takes the key templates with no distance, and this list has none"
)
LONG_BESIDE_DOUBLE_DAYS = (
    "a double day takes threshold templates by its own rule, so in a file with double "
    "days (key_sessions.double_days) a key template of category moderate is not marked long"
)
LONG_TWICE: dict[Sport, str] = {
    sport: (
        f"a plan takes at most one {sport} key template marked long, "
        f"and an earlier {sport} template it takes with this one is marked long"
    )
    for sport in ("bike", "run", "swim")
}


def _check_distance_meant_for(
    template: KeyTemplate, at: Path, meant_for: MeantFor | None
) -> Iterator[Problem]:
    if template.distance is None:
        return
    formats = meant_for.formats if meant_for is not None else None
    if formats is None or template.distance not in formats:
        yield Problem(dotted((*at, "distance")), DISTANCE_NOT_MEANT_FOR)


def _check_long(
    template: KeyTemplate, at: Path, double_days: DoubleDays | None
) -> Iterator[Problem]:
    if template.long and template.sport == "swim":
        yield Problem(dotted((*at, "long")), SWIM_IS_NEVER_LONG)
    # A double day takes its two threshold templates by its own rule (R2 of the
    # double-threshold days), so one marked long could stand on two double days
    # of one week: with the block, no template of category moderate is long
    # (a ruling of the checker, long distance, stage 3).
    if template.long and double_days is not None and template.category == "moderate":
        yield Problem(dotted((*at, "long")), LONG_BESIDE_DOUBLE_DAYS)


def _check_groups(methodology: Methodology) -> Iterator[Problem]:
    # Each group of key templates a plan can take holds at least one, and at
    # most one a sport marked long. Only the group with no distance can be
    # empty: a format's group is its own templates, or that one. The groups
    # share no template, so a template is reported once.
    templates = methodology.key_sessions.templates
    for _, taken in _groups(methodology):
        if not taken:
            yield Problem(dotted(("key_sessions", "templates")), NO_TEMPLATE_WITHOUT_A_DISTANCE)
        marked: set[Sport] = set()
        for index in taken:
            template = templates[index]
            if not template.long or template.sport == "swim":
                continue
            if template.sport in marked:
                yield Problem(
                    dotted(("key_sessions", "templates", index, "long")),
                    LONG_TWICE[template.sport],
                )
            marked.add(template.sport)


def _check_recovery(methodology: Methodology) -> Iterator[Problem]:
    # Named with a step cycle, recovery_week_every (B-RECOVERY) bounds the
    # build weeks: a cycle of as many build weeks as the bound would put a
    # recovery week further apart than it allows.
    rule = methodology.constraint(RecoveryWeekEvery)
    weekly_load = methodology.progression.weekly_load
    if rule is None or not isinstance(weekly_load, StepCycle):
        return
    room = rule.value - 1
    if weekly_load.params.build_weeks > room:
        weeks = "build week" if room == 1 else "build weeks"
        yield Problem(
            dotted(("progression", "weekly_load", "params", "build_weeks")),
            f"a recovery week at least every {rule.value} weeks leaves room for at most "
            f"{room} {weeks} ({rule.rule})",
        )


WEEKS_REQUIRED = "is required in a build or peak phase"
BASE_HAS_NO_WEEKS = "the base has no length of its own: it takes the weeks that remain"
TAPER_HAS_NO_WEEKS = "the taper has no length of its own: it lasts as long as its load progression"


STEP_CYCLE_OUTSIDE_TAPER = (
    "outside the taper phase the load progression is a step_cycle: "
    "a taper belongs to the taper phase only"
)


def _check_step_cycle(methodology: Methodology, phase: PhaseName | None) -> Iterator[Problem]:
    # The cycle of build and recovery weeks runs through the file, base, build
    # and peak; a taper is the taper phase's alone.
    if phase != "taper" and not isinstance(methodology.progression.weekly_load, StepCycle):
        yield Problem(dotted(("progression", "weekly_load", "strategy")), STEP_CYCLE_OUTSIDE_TAPER)


def _check_phase_weeks(methodology: Methodology) -> Iterator[Problem]:
    # A build or a peak lasts the weeks it says; the base takes what remains,
    # and the taper's length is its progression's. The merged view of a phase
    # has no phases, so this finds nothing there.
    for name in PHASE_NAMES:
        override = methodology.phases.get(name)
        if override is None:
            continue
        where = dotted(("phases", name, "weeks"))
        if name in ("build", "peak"):
            if override.weeks is None:
                yield Problem(where, WEEKS_REQUIRED)
        elif "weeks" in override.model_fields_set:
            yield Problem(where, BASE_HAS_NO_WEEKS if name == "base" else TAPER_HAS_NO_WEEKS)


MORE_DOUBLE_DAYS_THAN_KEY_SESSIONS = (
    "a double day is one of the week's key days, "
    "so there cannot be more of them than key sessions a week"
)
FEWER_THAN_TWO_THRESHOLD_TEMPLATES: dict[Sport, str] = {
    sport: (
        f"a double day of one sport holds that sport's two threshold templates, "
        f"and this file has fewer than two {sport} key templates of category moderate"
    )
    for sport in ("bike", "run", "swim")
}
FEWER_THAN_TWO_THRESHOLD_TEMPLATES_OF: dict[NamedFormat, dict[Sport, str]] = {
    distance: {
        sport: (
            f"a double day of one sport holds that sport's two threshold templates, "
            f"and the key templates a plan of the distance {distance} takes hold fewer "
            f"than two {sport} templates of category moderate"
        )
        for sport in ("bike", "run", "swim")
    }
    for distance in NAMED_FORMATS
}
ONE_SESSION_A_DAY_NO_DOUBLE_DAYS = (
    "allows one session a day, and a double day needs two (key_sessions.double_days)"
)
# The least hours between key sessions a file with double days must name: within a
# day, two starts are less than a day apart.
DOUBLE_DAYS_SPACING_MIN = 24
DOUBLE_DAYS_NEED_SPACING = (
    "a double day is measured as one unit against the hours between key sessions, so a "
    "file with double days names min_hours_between_key_sessions, at least 24 hours"
)


def _check_double_days(methodology: Methodology) -> Iterator[Problem]:
    # A double day is two threshold sessions on one day, counted once among
    # the week's key sessions (W-KEYS): it needs room for itself in those, a
    # sport's two threshold templates, and two sessions on a day (S-DAYMAX).
    key_sessions = methodology.key_sessions
    double_days = key_sessions.double_days
    if double_days is None:
        return
    if double_days.per_week_max > key_sessions.per_week.max:
        yield Problem(
            dotted(("key_sessions", "double_days", "per_week_max")),
            MORE_DOUBLE_DAYS_THAN_KEY_SESSIONS,
        )
    # In every group of key templates a plan can take; a file with no distance
    # has one group, the whole list.
    for distance, taken in _groups(methodology):
        for sport in methodology.sports:
            threshold = [
                index
                for index in taken
                if key_sessions.templates[index].sport == sport
                and key_sessions.templates[index].category == "moderate"
            ]
            if len(threshold) < 2:
                yield Problem(
                    dotted(("key_sessions", "double_days")),
                    FEWER_THAN_TWO_THRESHOLD_TEMPLATES[sport]
                    if distance is None
                    else FEWER_THAN_TWO_THRESHOLD_TEMPLATES_OF[distance][sport],
                )
    for index, constraint in enumerate(methodology.constraints):
        if isinstance(constraint, MaxSessionsPerDay) and constraint.value == 1:
            yield Problem(dotted(("constraints", index, "value")), ONE_SESSION_A_DAY_NO_DOUBLE_DAYS)
    # The week builder keeps every day to one key session but a double day the
    # athlete named (R4); with the hours between key sessions at least a day,
    # W-SPACING already did so before the block, so a week with no day named is
    # built as on the same file without it (double-threshold days of stage 3).
    spacing = [
        (index, constraint)
        for index, constraint in enumerate(methodology.constraints)
        if isinstance(constraint, MinHoursBetweenKeySessions)
    ]
    if not spacing:
        yield Problem(dotted(("key_sessions", "double_days")), DOUBLE_DAYS_NEED_SPACING)
    for index, constraint in spacing:
        if constraint.value < DOUBLE_DAYS_SPACING_MIN:
            yield Problem(dotted(("constraints", index, "value")), DOUBLE_DAYS_NEED_SPACING)


def _check_rules(methodology: Methodology) -> Iterator[Problem]:
    rules: set[str] = set()
    for index, constraint in enumerate(methodology.constraints):
        if constraint.rule in rules:
            yield Problem(
                dotted(("constraints", index, "rule")), "another constraint names this rule"
            )
        rules.add(constraint.rule)


def cross_checks(methodology: Methodology, phase: PhaseName | None = None) -> list[Problem]:
    """What a file must keep across its blocks, each problem at the field at fault.

    `phase` names the phase whose merged view `methodology` is, or None for
    the file itself.

    - Every sport named is a sport of the file, and no two templates share an id.
    - A key template's levels, progression and the steps that use them agree.
    - Every template, key or fill, is in an environment of its sport and has
      its targets against an anchor of its sport: a bike template on the
      trainer or outdoors, against FTP or LTHR; a run outdoors or on a
      treadmill, against threshold pace; a swim in a pool or open water,
      against CSS. Only a swim step is measured by distance.
    - An outdoor bike template is low and by heart rate (spec 10.5, D3); with
      `key_bike_power_sessions_on_trainer`, a bike key template above low is
      on the trainer and by power.
    - Every template's steps are against one anchor (spec 14.3, R46): one
      target kind per workout. Only a bike template, with two anchors of its
      own, can break this without breaking the anchors of its sport.
    - A key template's heart rate ceiling is on a ride or a run, never a swim;
      not on a template with targets against LTHR; and on one with a work step.
    - With `recovery_week_every` and a `step_cycle`, the cycle has fewer build
      weeks than the rule's value; and each rule is named at most once.
    - A build or a peak phase says how many weeks it lasts; a base or a taper
      phase does not.
    - The load progression is a `step_cycle`, but in the taper phase: a
      `taper` belongs to the taper phase only.
    - A key template has a `distance` only for a format the file's
      `meant_for` names, and is marked `long` only on a ride or a run, and
      not on a template of category `moderate` where `double_days` is named.
    - Each group of key templates a plan can take (`key_templates_for`: no
      distance, and each format `meant_for` names) holds at least one
      template, and at most one a sport marked long. A file with no distance
      has one group, the whole list.
    - With `double_days`, its `per_week_max` is no more than `per_week.max`,
      every sport of the file has at least two key templates of category
      `moderate` in each group a plan can take, `max_sessions_per_day` is not
      1, and `min_hours_between_key_sessions` is named, at least 24.

    That base, build and peak keep the file's cycle compares a phase with the
    file, and is checked with the phases (`app.methodology.phases`).
    """
    problems: list[Problem] = []
    sports = set(methodology.sports)
    key_sessions = methodology.key_sessions
    fill_sessions = methodology.fill_sessions

    for sport in key_sessions.per_sport_max:
        if sport not in sports:
            problems.append(
                Problem(
                    dotted(("key_sessions", "per_sport_max", sport)), "is not a sport of this file"
                )
            )
    for sport in fill_sessions.long_session:
        if sport not in sports:
            problems.append(
                Problem(
                    dotted(("fill_sessions", "long_session", sport)), "is not a sport of this file"
                )
            )

    on_trainer = methodology.constraint(KeyBikePowerSessionsOnTrainer) is not None
    seen: set[str] = set()
    templates: list[tuple[Path, KeyTemplate | FillTemplate]] = [
        *((("key_sessions", "templates", i), t) for i, t in enumerate(key_sessions.templates)),
        *((("fill_sessions", "templates", i), t) for i, t in enumerate(fill_sessions.templates)),
    ]
    for at, template in templates:
        if template.id in seen:
            problems.append(Problem(dotted((*at, "id")), "another template has this id"))
        seen.add(template.id)
        if template.sport not in sports:
            problems.append(Problem(dotted((*at, "sport")), "is not a sport of this file"))
        targets: list[tuple[Path, AnyTarget]]
        if isinstance(template, KeyTemplate):
            problems.extend(_check_levels(template, at))
            targets = list(_targets(template.steps, at))
        else:
            targets = [((*at, "target"), template.target)]
        problems.extend(_check_environment(template, at))
        problems.extend(_check_anchors(template, targets))
        if isinstance(template, KeyTemplate):
            problems.extend(_check_distance(template, at))
        problems.extend(_check_outdoor(template, at, targets))
        if on_trainer and isinstance(template, KeyTemplate):
            problems.extend(_check_on_trainer(template, at, targets))
        problems.extend(_check_one_target_kind(at, targets))
        if isinstance(template, KeyTemplate):
            problems.extend(_check_hr_ceiling(template, at, targets))
            problems.extend(_check_distance_meant_for(template, at, methodology.meant_for))
            problems.extend(_check_long(template, at, key_sessions.double_days))

    problems.extend(_check_groups(methodology))
    problems.extend(_check_recovery(methodology))
    problems.extend(_check_rules(methodology))
    problems.extend(_check_double_days(methodology))
    problems.extend(_check_phase_weeks(methodology))
    problems.extend(_check_step_cycle(methodology, phase))
    return problems
