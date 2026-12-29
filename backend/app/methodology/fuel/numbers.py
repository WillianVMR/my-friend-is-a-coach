"""How much carbohydrate a session takes, as data of its own (step F1).

The numbers live in one file, `fuelling.yaml` beside this module, not in the
methodology files: a byte changed in a methodology file changes its hash, and
every plan made with it would lose its target and its edits (R58). What the
planner makes of them for one session is `app.planner.fuel`.

The file is read under the same strictness as a methodology file
(`app.methodology.loader.read_yaml`): plain YAML, no tag, anchor, alias, merge
key or key written twice. Its models are frozen and refuse a field they do not
know. What needs more than one field is checked by `cross_checks`, every problem
at once, each at the field at fault:

- the first band starts at nothing (it has no `at_least`), every other has one,
  and they rise strictly;
- a range has both its ends, the low one not above the high one, and neither
  above the file's ceiling; `none` and `optional` carry no number;
- the file's ceiling is not above `CEILING_MOST_G_PER_HOUR`, a rule of the code
  and not of the file, so that raising the ceiling takes a change of code;
- a mix is needed from below the ceiling;
- each number stands on a source or says that it is our reading; every source
  named is listed, and every source listed is named. A source is named by its
  first author and year, as a methodology's notes cite one
  (`app.methodology.citation`).
"""

import hashlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.methodology.citation import source_ids, uncitable
from app.methodology.errors import MethodologyError, Problem, dotted
from app.methodology.loader import read_yaml
from app.methodology.schema import Count, Duration, Source, Text, problems_of

# Where the shipped file lives: next to the code, so that the production image
# and the development mount both carry it.
FUELLING_FILE = Path(__file__).parent / "fuelling.yaml"

# The highest ceiling a file may have, in grams an hour.
CEILING_MOST_G_PER_HOUR = 90

FIRST_STARTS_AT_NOTHING = "the first band starts at nothing, so it has no at_least"
NEEDS_AT_LEAST = "a band after the first has an at_least"
NOT_LONGER_THAN_THE_LAST = "a band starts above where the one before starts"
RANGE_NEEDS_BOTH_ENDS = "a range has a low_g_per_hour and a high_g_per_hour"
LOW_ABOVE_HIGH = "the low end is above the high end"
ABOVE_THE_CEILING = "a range is never above ceiling_g_per_hour"
NO_NUMBER_HERE = "only a range carries a number"
CEILING_TOO_HIGH = (
    f"the ceiling is at most {CEILING_MOST_G_PER_HOUR} g an hour, a limit of the code"
)
MIX_NOT_BELOW_THE_CEILING = "mix_above_g_per_hour is below ceiling_g_per_hour"
NEEDS_A_SOURCE = "names its sources, or says in our_reading that no source gives it"
NO_SUCH_SOURCE = "no source listed has this id"
SOURCE_NOT_USED = "no number names this source"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _Backed(_Model):
    """What says where it comes from: the sources it stands on, by id, or in words that it
    is our reading, or both."""

    sources: tuple[Text, ...] = ()
    our_reading: Text | None = None


class Grams(_Backed):
    """One number of the file, in whole grams an hour."""

    value: Count


class Take(_Backed):
    """What a session of one column of a band takes: nothing, a small amount as an option
    (no number), or a range in whole grams an hour."""

    kind: Literal["none", "optional", "range"]
    low_g_per_hour: Count | None = None
    high_g_per_hour: Count | None = None


class Band(_Backed):
    """The sessions from `at_least` long up to where the next band starts, `easy` for
    category low and `key` for moderate and high. The sources are its cut point's."""

    at_least: Duration | None = None
    easy: Take
    key: Take

    @property
    def starts_at(self) -> int:
        """The shortest length in it, in seconds: 0 for the first band."""
        return self.at_least or 0


class FuellingNumbers(_Model):
    """The whole file: its version, its sources, its two limits and its bands."""

    version: Annotated[int, Field(strict=True, ge=1)]
    sources: Annotated[tuple[Source, ...], Field(min_length=1)]
    ceiling_g_per_hour: Grams
    mix_above_g_per_hour: Grams
    bands: Annotated[tuple[Band, ...], Field(min_length=1)]


@dataclass(frozen=True)
class LoadedFuelling:
    """A file that loaded: its data, the SHA-256 of its bytes in hex, and its name."""

    file: FuellingNumbers
    sha256: str
    file_name: str


def band_of(bands: Sequence[Band], seconds: int) -> Band:
    """The band a length falls in, its lower bound included.

    The bands are a loaded file's: the first starts at nothing and they rise.
    """
    return [band for band in bands if band.starts_at <= seconds][-1]


# --- what needs more than one field -----------------------------------------------------

_At = tuple[str | int, ...]


def _check_limits(file: FuellingNumbers) -> Iterator[Problem]:
    ceiling = file.ceiling_g_per_hour.value
    if ceiling > CEILING_MOST_G_PER_HOUR:
        yield Problem("ceiling_g_per_hour.value", CEILING_TOO_HIGH)
    if file.mix_above_g_per_hour.value >= ceiling:
        yield Problem("mix_above_g_per_hour.value", MIX_NOT_BELOW_THE_CEILING)


def _check_take(take: Take, ceiling: int, at: _At) -> Iterator[Problem]:
    ends = {"low_g_per_hour": take.low_g_per_hour, "high_g_per_hour": take.high_g_per_hour}
    if take.kind != "range":
        for name, value in ends.items():
            if value is not None:
                yield Problem(dotted((*at, name)), NO_NUMBER_HERE)
        return
    low, high = take.low_g_per_hour, take.high_g_per_hour
    if low is None or high is None:
        yield Problem(dotted(at), RANGE_NEEDS_BOTH_ENDS)
    elif low > high:
        yield Problem(dotted(at), LOW_ABOVE_HIGH)
    for name, value in ends.items():
        if value is not None and value > ceiling:
            yield Problem(dotted((*at, name)), ABOVE_THE_CEILING)


def _check_bands(file: FuellingNumbers) -> Iterator[Problem]:
    for index, band in enumerate(file.bands):
        at: _At = ("bands", index)
        if index == 0 and band.at_least is not None:
            yield Problem(dotted((*at, "at_least")), FIRST_STARTS_AT_NOTHING)
        if index > 0 and band.at_least is None:
            yield Problem(dotted(at), NEEDS_AT_LEAST)
        if (
            index > 0
            and band.at_least is not None
            and band.at_least <= file.bands[index - 1].starts_at
        ):
            yield Problem(dotted((*at, "at_least")), NOT_LONGER_THAN_THE_LAST)
        yield from _check_take(band.easy, file.ceiling_g_per_hour.value, (*at, "easy"))
        yield from _check_take(band.key, file.ceiling_g_per_hour.value, (*at, "key"))


def _backed(file: FuellingNumbers) -> Iterator[tuple[_At, _Backed]]:
    """Everything that says where it comes from, with its place, in the file's order."""
    yield ("ceiling_g_per_hour",), file.ceiling_g_per_hour
    yield ("mix_above_g_per_hour",), file.mix_above_g_per_hour
    for index, band in enumerate(file.bands):
        yield ("bands", index), band
        yield ("bands", index, "easy"), band.easy
        yield ("bands", index, "key"), band.key


def _check_sources(file: FuellingNumbers) -> Iterator[Problem]:
    without_a_name = uncitable(file.sources)
    if without_a_name:
        yield from without_a_name
        return
    ids = source_ids([(source.author, source.year) for source in file.sources])
    used: set[str] = set()
    for at, one in _backed(file):
        # A band with no cut point has nothing of its own to back.
        cuts = not isinstance(one, Band) or one.at_least is not None
        if cuts and not one.sources and one.our_reading is None:
            yield Problem(dotted(at), NEEDS_A_SOURCE)
        for place, named in enumerate(one.sources):
            if named not in ids:
                yield Problem(dotted((*at, "sources", place)), NO_SUCH_SOURCE)
        used.update(one.sources)
    for index, listed in enumerate(ids):
        if listed not in used:
            yield Problem(dotted(("sources", index)), SOURCE_NOT_USED)


def cross_checks(file: FuellingNumbers) -> list[Problem]:
    """What the file must keep across its fields, each problem at the field at fault."""
    return [*_check_limits(file), *_check_bands(file), *_check_sources(file)]


def load_fuelling(path: Path = FUELLING_FILE) -> LoadedFuelling:
    """Read the file once, hash its bytes, and validate what they hold.

    Raises MethodologyError with every problem found, one line each, naming
    the file and the field.
    """
    data = path.read_bytes()
    sha256 = hashlib.sha256(data).hexdigest()
    document = read_yaml(data, path.name)
    try:
        file = FuellingNumbers.model_validate(document)
    except ValidationError as invalid:
        raise MethodologyError.of(path.name, problems_of(invalid)) from None
    problems = cross_checks(file)
    if problems:
        raise MethodologyError.of(path.name, problems)
    return LoadedFuelling(file=file, sha256=sha256, file_name=path.name)
