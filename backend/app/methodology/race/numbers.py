"""The numbers of a race day, as data of their own (step B1 of stage 5).

A race day is what an event asks on its own day: the range each leg is raced at,
the run's heart rate ceiling where it has one, and the warm-up before the start.
Its numbers live in one file, `race_day.yaml` beside this module, not in the
methodology files: a byte changed in a methodology file changes its hash, and
every plan made with it would lose its target and its edits (R58). What the
planner makes of them is `app.planner.race`.

The file is read under the same strictness as a methodology file
(`app.methodology.loader.read_yaml`): plain YAML, no tag, anchor, alias, merge
key or key written twice. Its models are frozen and refuse a field they do not
know. A target is a methodology file's target (`app.methodology.schema`): a
ride's against the LTHR with its power equivalent (a race's ride is outdoors,
by heart rate, D3), a run's against the threshold pace, a swim's against the
CSS. A warm-up's step is a step by time with a target of its sport, or written
`race: true` and no target, at the leg's own race range.

The file has a table for each discipline. A table's rows are its ranges, from
the shortest event to the longest; its bands say which row an event's length
falls in, a band's lower end in it and its upper end in the next. What needs a
whole table is checked by `cross_checks`, every problem at once, each at the
field at fault:

- a table's rows have ids of their own; a triathlon's are the named formats in
  their order;
- a table's bands name its rows, each once, in the rows' order; the first has no
  lower end, the last no upper end, every other both, each band's lower end the
  one before's upper end and below its own upper end: so the bands cover every
  length, with no gap and no overlap;
- a longer event is never harder than a shorter one: down a table, neither end of
  a share of a threshold rises, neither end of a CSS offset falls (a slower swim
  is a larger offset), and a run's heart rate ceiling, once a row has one, is
  there in every longer row and never higher;
- a warm-up's targets are its sport's; a triathlon's warm-up has no ride (the
  checker's ruling 5) and no sport twice.

A run's heart rate ceiling is a share of the run's LTHR below 1: a ceiling at or
above the LTHR is no ceiling (the checker's ruling 1), so the model refuses one.
"""

import hashlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    Tag,
    ValidationError,
    model_validator,
)
from pydantic_core import PydanticCustomError

from app.methodology.errors import MethodologyError, Problem, dotted
from app.methodology.loader import read_yaml
from app.methodology.schema import (
    NAMED_FORMATS,
    Count,
    CssTarget,
    Duration,
    Id,
    LthrTarget,
    NamedFormat,
    Source,
    Sport,
    Target,
    ThresholdPaceTarget,
    problems_of,
)

# Where the shipped file lives: next to the code, so that the production image
# and the development mount both carry it.
RACE_DAY_FILE = Path(__file__).parent / "race_day.yaml"

ANOTHER_ROW_WITH_THIS_ID = "another row has this id"
NOT_THE_FORMATS = "a triathlon's rows are " + ", ".join(NAMED_FORMATS) + ", in that order"
NO_SUCH_ROW = "no row has this id"
NOT_EACH_ROW_ONCE = "the bands name every row once, in the rows' order"
FIRST_HAS_NO_LOWER_END = "the first band has no lower end"
LAST_HAS_NO_UPPER_END = "the last band has no upper end"
NEEDS_A_LOWER_END = "a band after the first has a lower end"
NEEDS_AN_UPPER_END = "a band before the last has an upper end"
NOT_WHERE_THE_LAST_ENDED = "a band starts where the one before ends"
ENDS_BEFORE_IT_STARTS = "a band's upper end is above its lower end"
HARDER_THAN_A_SHORTER_ONE = "a longer event is never harder than a shorter one"
CEILING_LOST = "a longer event keeps the ceiling of a shorter one"
NOT_ITS_SPORT = "a {sport} warm-up's targets are against {anchor}"
A_RIDE_BEFORE_A_TRIATHLON = "a triathlon has no bike warm-up"
A_SPORT_TWICE = "a warm-up names each sport once"

# The anchor of each sport's race-day targets: a ride outdoors by heart rate.
RACE_ANCHORS: dict[Sport, str] = {"bike": "lthr", "run": "threshold_pace", "swim": "css"}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# A share of the run's LTHR below 1.
Ceiling = Annotated[float, Field(strict=True, gt=0, lt=1, allow_inf_nan=False)]
ONE_TARGET = "a warm-up step has a target or race: true, never both"


class WarmupStep(_Model):
    """A stretch of a warm-up at one target, measured by time: a target of its sport, or
    `race`, the leg's own race range."""

    type: Literal["warmup", "work", "recovery"]
    duration: Duration
    target: Target | None = None
    race: Literal[True] | None = None

    @model_validator(mode="after")
    def _one_target(self) -> WarmupStep:
        if (self.target is None) == (self.race is None):
            raise PydanticCustomError("warmup_target", ONE_TARGET)
        return self


class WarmupRepeat(_Model):
    """Steps done `count` times over. A repeat holds no repeat."""

    type: Literal["repeat"]
    count: Count
    steps: Annotated[tuple[WarmupStep, ...], Field(min_length=1)]


def _kind(value: Any) -> str | None:
    kind = value.get("type") if isinstance(value, dict) else getattr(value, "type", None)
    if kind == "repeat":
        return "step:repeat"
    return "step:plain" if kind in ("warmup", "work", "recovery") else None


WarmupItem = Annotated[
    Annotated[WarmupStep, Tag("step:plain")] | Annotated[WarmupRepeat, Tag("step:repeat")],
    Discriminator(
        _kind,
        custom_error_type="step",
        custom_error_message="a warm-up step's type is warmup, work, recovery or repeat",
    ),
]
Warmup = tuple[WarmupItem, ...]


class WarmupBlock(_Model):
    """A triathlon's warm-up in one sport."""

    sport: Sport
    steps: Annotated[Warmup, Field(min_length=1)]


class TriathlonRow(_Model):
    """A named format's ranges, ceiling and warm-up."""

    id: NamedFormat
    swim: CssTarget
    bike: LthrTarget
    run: ThresholdPaceTarget
    hr_ceiling: Ceiling | None = None
    warmup: tuple[WarmupBlock, ...]


class RunningRow(_Model):
    id: Id
    run: ThresholdPaceTarget
    hr_ceiling: Ceiling | None = None
    warmup: Warmup


class CyclingRow(_Model):
    id: Id
    bike: LthrTarget
    warmup: Warmup


class SwimmingRow(_Model):
    id: Id
    swim: CssTarget
    warmup: Warmup


class MetreBand(_Model):
    """The lengths, in whole metres, that take a row: from `at_least_m`, under `under_m`."""

    row: Id
    at_least_m: Count | None = None
    under_m: Count | None = None

    @property
    def ends(self) -> tuple[int | None, int | None]:
        return self.at_least_m, self.under_m


class DurationBand(_Model):
    """The durations that take a row: from `at_least`, under `under`."""

    row: Id
    at_least: Duration | None = None
    under: Duration | None = None

    @property
    def ends(self) -> tuple[int | None, int | None]:
        return self.at_least, self.under


MetreBands = Annotated[tuple[MetreBand, ...], Field(min_length=1)]
DurationBands = Annotated[tuple[DurationBand, ...], Field(min_length=1)]


class TriathlonBands(_Model):
    """A custom triathlon's legs, each by its own length."""

    swim: MetreBands
    bike: MetreBands
    run: MetreBands


class Triathlon(_Model):
    rows: Annotated[tuple[TriathlonRow, ...], Field(min_length=1)]
    bands: TriathlonBands


class Running(_Model):
    rows: Annotated[tuple[RunningRow, ...], Field(min_length=1)]
    by_distance: MetreBands
    by_duration: DurationBands


class Cycling(_Model):
    rows: Annotated[tuple[CyclingRow, ...], Field(min_length=1)]
    by_duration: DurationBands


class Swimming(_Model):
    rows: Annotated[tuple[SwimmingRow, ...], Field(min_length=1)]
    by_distance: MetreBands


class RaceDayNumbers(_Model):
    """The whole file: its version, the sources its numbers rest on, and a table a discipline."""

    version: Annotated[int, Field(strict=True, ge=1)]
    sources: Annotated[tuple[Source, ...], Field(min_length=1)]
    triathlon: Triathlon
    running: Running
    cycling: Cycling
    swimming: Swimming


@dataclass(frozen=True)
class LoadedRaceDay:
    """A file that loaded: its data, the SHA-256 of its bytes in hex, and its name."""

    file: RaceDayNumbers
    sha256: str
    file_name: str


# --- what needs a whole table ----------------------------------------------------------

_At = tuple[str | int, ...]
_Band = MetreBand | DurationBand
_Row = TriathlonRow | RunningRow | CyclingRow | SwimmingRow


def band_of[B: _Band](bands: Sequence[B], length: int) -> B:
    """The band a length falls in: its lower end in it, its upper end in the next.

    The bands are a loaded file's, which cover every length with no gap and no overlap.
    """
    for band in bands:
        low, high = band.ends
        if (low is None or length >= low) and (high is None or length < high):
            return band
    raise ValueError("the bands cover every length")


def _check_ids(rows: Sequence[_Row], at: _At) -> Iterator[Problem]:
    seen: set[str] = set()
    for index, row in enumerate(rows):
        if row.id in seen:
            yield Problem(dotted((*at, "rows", index, "id")), ANOTHER_ROW_WITH_THIS_ID)
        seen.add(row.id)


def _check_bands(bands: Sequence[_Band], ids: Sequence[str], at: _At) -> Iterator[Problem]:
    for index, band in enumerate(bands):
        if band.row not in ids:
            yield Problem(dotted((*at, index, "row")), NO_SUCH_ROW)
    if [band.row for band in bands] != list(ids):
        yield Problem(dotted(at), NOT_EACH_ROW_ONCE)
    last = len(bands) - 1
    for index, band in enumerate(bands):
        low, high = band.ends
        lower, upper = _end_names(band)
        if index == 0 and low is not None:
            yield Problem(dotted((*at, index, lower)), FIRST_HAS_NO_LOWER_END)
        if index > 0 and low is None:
            yield Problem(dotted((*at, index)), NEEDS_A_LOWER_END)
        if index == last and high is not None:
            yield Problem(dotted((*at, index, upper)), LAST_HAS_NO_UPPER_END)
        if index < last and high is None:
            yield Problem(dotted((*at, index)), NEEDS_AN_UPPER_END)
        if low is not None and high is not None and high <= low:
            yield Problem(dotted((*at, index, upper)), ENDS_BEFORE_IT_STARTS)
        if index > 0 and low is not None and low != bands[index - 1].ends[1]:
            yield Problem(dotted((*at, index, lower)), NOT_WHERE_THE_LAST_ENDED)


def _end_names(band: _Band) -> tuple[str, str]:
    return ("at_least_m", "under_m") if isinstance(band, MetreBand) else ("at_least", "under")


def _not_harder(shorter: tuple[float, float], longer: tuple[float, float], *, offset: bool) -> bool:
    """Whether the longer event's range is no harder than the shorter's: a share no
    higher at either end, a CSS offset no lower (no faster) at either end."""
    if offset:
        return longer[0] >= shorter[0] and longer[1] >= shorter[1]
    return longer[0] <= shorter[0] and longer[1] <= shorter[1]


def _ranges(row: _Row) -> Iterator[tuple[str, tuple[float, float], bool]]:
    """Each range of a row, by the field that holds it, and whether it is a CSS offset."""
    if isinstance(row, TriathlonRow | SwimmingRow):
        yield "swim", row.swim.range, True
    if isinstance(row, TriathlonRow | CyclingRow):
        yield "bike", row.bike.range, False
        yield "bike.power_equivalent", row.bike.power_equivalent, False
    if isinstance(row, TriathlonRow | RunningRow):
        yield "run", row.run.range, False


def _check_order(rows: Sequence[_Row], at: _At) -> Iterator[Problem]:
    for index in range(1, len(rows)):
        shorter, longer = rows[index - 1], rows[index]
        before = {name: (bounds, offset) for name, bounds, offset in _ranges(shorter)}
        for name, bounds, offset in _ranges(longer):
            if not _not_harder(before[name][0], bounds, offset=offset):
                yield Problem(dotted((*at, "rows", index, name)), HARDER_THAN_A_SHORTER_ONE)
        if isinstance(shorter, TriathlonRow | RunningRow) and isinstance(
            longer, TriathlonRow | RunningRow
        ):
            if shorter.hr_ceiling is not None and longer.hr_ceiling is None:
                yield Problem(dotted((*at, "rows", index)), CEILING_LOST)
            if (
                shorter.hr_ceiling is not None
                and longer.hr_ceiling is not None
                and longer.hr_ceiling > shorter.hr_ceiling
            ):
                yield Problem(dotted((*at, "rows", index, "hr_ceiling")), HARDER_THAN_A_SHORTER_ONE)


def _check_warmup(steps: Warmup, sport: Sport, at: _At) -> Iterator[Problem]:
    anchor = RACE_ANCHORS[sport]
    for index, item in enumerate(steps):
        inner = item.steps if isinstance(item, WarmupRepeat) else (item,)
        for place, step in enumerate(inner):
            where = (*at, index, "steps", place) if isinstance(item, WarmupRepeat) else (*at, index)
            if step.target is not None and step.target.anchor != anchor:
                yield Problem(
                    dotted((*where, "target")), NOT_ITS_SPORT.format(sport=sport, anchor=anchor)
                )


def _check_triathlon(triathlon: Triathlon) -> Iterator[Problem]:
    at: _At = ("triathlon",)
    if tuple(row.id for row in triathlon.rows) != NAMED_FORMATS:
        yield Problem(dotted((*at, "rows")), NOT_THE_FORMATS)
    yield from _check_ids(triathlon.rows, at)
    yield from _check_order(triathlon.rows, at)
    ids = [row.id for row in triathlon.rows]
    for sport in ("swim", "bike", "run"):
        bands: Sequence[_Band] = getattr(triathlon.bands, sport)
        yield from _check_bands(bands, ids, (*at, "bands", sport))
    for index, row in enumerate(triathlon.rows):
        seen: set[str] = set()
        for place, block in enumerate(row.warmup):
            here = (*at, "rows", index, "warmup", place)
            if block.sport == "bike":
                yield Problem(dotted((*here, "sport")), A_RIDE_BEFORE_A_TRIATHLON)
            if block.sport in seen:
                yield Problem(dotted((*here, "sport")), A_SPORT_TWICE)
            seen.add(block.sport)
            yield from _check_warmup(block.steps, block.sport, (*here, "steps"))


def _check_table(
    name: str, rows: Sequence[RunningRow | CyclingRow | SwimmingRow], sport: Sport
) -> Iterator[Problem]:
    at: _At = (name,)
    yield from _check_ids(rows, at)
    yield from _check_order(rows, at)
    for index, row in enumerate(rows):
        yield from _check_warmup(row.warmup, sport, (*at, "rows", index, "warmup"))


def cross_checks(file: RaceDayNumbers) -> list[Problem]:
    """What each table must keep across its rows and bands, each problem at the field at
    fault, in the file's order."""
    problems = list(_check_triathlon(file.triathlon))
    running, cycling, swimming = file.running, file.cycling, file.swimming
    problems.extend(_check_table("running", running.rows, "run"))
    run_ids = [row.id for row in running.rows]
    problems.extend(_check_bands(running.by_distance, run_ids, ("running", "by_distance")))
    problems.extend(_check_bands(running.by_duration, run_ids, ("running", "by_duration")))
    problems.extend(_check_table("cycling", cycling.rows, "bike"))
    ride_ids = [row.id for row in cycling.rows]
    problems.extend(_check_bands(cycling.by_duration, ride_ids, ("cycling", "by_duration")))
    problems.extend(_check_table("swimming", swimming.rows, "swim"))
    swim_ids = [row.id for row in swimming.rows]
    problems.extend(_check_bands(swimming.by_distance, swim_ids, ("swimming", "by_distance")))
    return problems


def load_race_day(path: Path = RACE_DAY_FILE) -> LoadedRaceDay:
    """Read the file once, hash its bytes, and validate what they hold.

    Raises MethodologyError with every problem found, one line each, naming
    the file and the field.
    """
    data = path.read_bytes()
    sha256 = hashlib.sha256(data).hexdigest()
    document = read_yaml(data, path.name)
    try:
        file = RaceDayNumbers.model_validate(document)
    except ValidationError as invalid:
        raise MethodologyError.of(path.name, problems_of(invalid)) from None
    problems = cross_checks(file)
    if problems:
        raise MethodologyError.of(path.name, problems)
    return LoadedRaceDay(file=file, sha256=sha256, file_name=path.name)
