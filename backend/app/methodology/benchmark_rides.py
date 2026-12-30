"""The benchmark rides, as data of their own (step B2).

A benchmark is one fixed easy session on the trainer, ridden every few weeks at the same
watts, so that heart rate at one power can be compared over months. It lives in
`benchmarks/benchmarks.yaml` beside this module, not in the methodology files: a byte
changed in a methodology file changes its hash, and every plan made with it would lose its
target and its edits (R58). Which watts it is ridden at is a series'
(`app.athlete.benchmark_series`).

The file is read as the threshold tests' is (`app.methodology.threshold_tests`): plain
YAML, frozen models that refuse a field they do not know, a key template's steps, and
every problem listed at once, each at the field at fault. `cross_checks` holds:

- the bike on the trainer, for now, and no id twice;
- no levels, every step by duration and every target against FTP;
- exactly one work step, both ends of whose range are the same, so that a series has one
  number of watts.

A planned session is known as a benchmark by its template id alone (`is_benchmark`), so a
benchmark's id is no template's and no test's (`apart_from_other_ids`), and a shipped id is
never removed or renamed.
"""

import hashlib
import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.methodology.errors import MethodologyError, Problem, dotted
from app.methodology.loader import LoadedMethodology, read_yaml
from app.methodology.schema import (
    AnyStep,
    Environment,
    Id,
    LevelRef,
    Repeat,
    Source,
    Sport,
    Step,
    Text,
    problems_of,
)
from app.methodology.threshold_tests import LoadedThresholdTests, template_ids

# Where the shipped file lives: next to the code, so that the production image
# and the development mount both carry it.
BENCHMARKS_FILE = Path(__file__).parent / "benchmarks" / "benchmarks.yaml"

ANOTHER_WITH_THIS_ID = "another benchmark has this id"
ONLY_THE_BIKE = "a benchmark's sport is bike, the only one for now"
ONLY_THE_TRAINER = "a benchmark's environment is trainer, the only one for now"
NO_LEVELS = "a benchmark has no levels: a duration or a count is written as it is"
BY_DURATION = "a benchmark's steps are measured by time: each has a duration"
AGAINST_FTP = "a benchmark has its targets against ftp"
ONE_WORK_STEP = "a benchmark has exactly one work step, done once"
ONE_VALUE = "the work step's range is one value, both its ends the same"
A_TEMPLATES_ID = "{id} is the id of a template of {file}: a benchmark's id is no template's"
A_TESTS_ID = "{id} is the id of a test of {file}: a benchmark's id is no test's"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Benchmark(_Model):
    """One benchmark: where it is ridden, and its steps."""

    id: Id
    name: Text
    sport: Sport
    environment: Environment
    steps: Annotated[tuple[AnyStep, ...], Field(min_length=1)]

    @property
    def steady(self) -> Step:
        """Its one work step; the cross-checks make sure there is exactly one."""
        (work,) = [step for _, step in _plain(self.steps, ()) if step.type == "work"]
        return work


class BenchmarkRides(_Model):
    """The whole file: its version, the sources its numbers rest on, and the benchmarks."""

    version: Annotated[int, Field(strict=True, ge=1)]
    sources: Annotated[tuple[Source, ...], Field(min_length=1)]
    benchmarks: Annotated[tuple[Benchmark, ...], Field(min_length=1)]


@dataclass(frozen=True)
class LoadedBenchmarks:
    """A file that loaded: its data, the SHA-256 of its bytes in hex, and its name."""

    file: BenchmarkRides
    sha256: str
    file_name: str

    @property
    def ride_sha256(self) -> str:
        """The SHA-256, in hex, of what makes the ride's session (`sha256_of`): what a series
        is held to. Its name, the sources, the comments and the version are not in it."""
        return sha256_of(self.ride)

    @property
    def ride(self) -> Benchmark:
        """The benchmark the athlete is offered: the file's first, and the only one shipped."""
        return self.file.benchmarks[0]


_At = tuple[str | int, ...]


def _plain(steps: Sequence[Step | Repeat], at: _At) -> Iterator[tuple[_At, Step]]:
    """Every step with its place, those inside a repeat once each."""
    for index, step in enumerate(steps):
        here = (*at, "steps", index)
        if isinstance(step, Repeat):
            yield from _plain(step.steps, here)
        else:
            yield here, step


def _what_makes(benchmark: Benchmark) -> dict[str, object]:
    """All of a benchmark that its session is made of: a change here is another ride."""

    def plain(step: Step) -> dict[str, object]:
        return {
            "type": step.type,
            "seconds": step.duration,
            "anchor": step.target.anchor,
            "range": list(step.target.range),
        }

    return {
        "id": benchmark.id,
        "sport": benchmark.sport,
        "environment": benchmark.environment,
        "steps": [
            {"type": "repeat", "count": one.count, "steps": [plain(step) for step in one.steps]}
            if isinstance(one, Repeat)
            else plain(one)
            for one in benchmark.steps
        ],
    }


def sha256_of(benchmark: Benchmark) -> str:
    """The SHA-256, in hex, of what makes a benchmark's session (`_what_makes`): the hash a
    series is held to (`LoadedBenchmarks.ride_sha256`) and the one a plan asked for the ride
    keeps (`app.planner.stored.parameters`; step B4, part 2), so the two say "the same ride"
    by one rule."""
    canonical = json.dumps(_what_makes(benchmark), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _check_benchmark(benchmark: Benchmark, at: _At) -> Iterator[Problem]:
    if benchmark.sport != "bike":
        yield Problem(dotted((*at, "sport")), ONLY_THE_BIKE)
    if benchmark.environment != "trainer":
        yield Problem(dotted((*at, "environment")), ONLY_THE_TRAINER)
    work_repeated = False
    for index, item in enumerate(benchmark.steps):
        if isinstance(item, Repeat):
            if isinstance(item.count, LevelRef):
                yield Problem(dotted((*at, "steps", index, "count")), NO_LEVELS)
            if item.count != 1 and any(step.type == "work" for step in item.steps):
                work_repeated = True
    works: list[tuple[_At, Step]] = []
    for path, step in _plain(benchmark.steps, at):
        if isinstance(step.duration, LevelRef):
            yield Problem(dotted((*path, "duration")), NO_LEVELS)
        if step.distance_m is not None:
            yield Problem(dotted((*path, "distance_m")), BY_DURATION)
        if step.target.anchor != "ftp":
            yield Problem(dotted((*path, "target")), AGAINST_FTP)
        if step.type == "work":
            works.append((path, step))
    if len(works) != 1 or work_repeated:
        yield Problem(dotted((*at, "steps")), ONE_WORK_STEP)
        return
    ((path, steady),) = works
    low, high = steady.target.range
    if low != high:
        yield Problem(dotted((*path, "target", "range")), ONE_VALUE)


def cross_checks(file: BenchmarkRides) -> list[Problem]:
    """What the file must keep across its fields, each problem at the field at fault."""
    problems: list[Problem] = []
    ids: set[str] = set()
    for index, benchmark in enumerate(file.benchmarks):
        at: _At = ("benchmarks", index)
        if benchmark.id in ids:
            problems.append(Problem(dotted((*at, "id")), ANOTHER_WITH_THIS_ID))
        ids.add(benchmark.id)
        problems.extend(_check_benchmark(benchmark, at))
    return problems


def load_benchmarks(path: Path = BENCHMARKS_FILE) -> LoadedBenchmarks:
    """Read the file once, hash its bytes, and validate what they hold.

    Raises MethodologyError with every problem found, one line each, naming
    the file and the field.
    """
    data = path.read_bytes()
    sha256 = hashlib.sha256(data).hexdigest()
    document = read_yaml(data, path.name)
    try:
        file = BenchmarkRides.model_validate(document)
    except ValidationError as invalid:
        raise MethodologyError.of(path.name, problems_of(invalid)) from None
    problems = cross_checks(file)
    if problems:
        raise MethodologyError.of(path.name, problems)
    return LoadedBenchmarks(file=file, sha256=sha256, file_name=path.name)


@cache
def shipped() -> LoadedBenchmarks:
    """The file that ships, read once."""
    return load_benchmarks()


def is_benchmark(template_id: str | None) -> bool:
    """Whether a session's template id is a shipped benchmark's."""
    return any(one.id == template_id for one in shipped().file.benchmarks)


def apart_from_other_ids(
    benchmarks: LoadedBenchmarks,
    tests: LoadedThresholdTests,
    installed: Mapping[str, LoadedMethodology],
) -> None:
    """Refuse the benchmarks when one's id is a threshold test's, or that of a key or a fill
    template of an installed methodology, in any phase: a planned session is known as a
    benchmark by its template id alone.

    MethodologyError with every problem at once, the benchmarks in their order and the
    methodology files by name. Checked when the application starts (`app.main.create_app`).
    """
    problems: list[Problem] = []
    of_the_tests = {test.id for test in tests.file.tests}
    by_name = sorted(installed.values(), key=lambda one: one.file_name)
    for index, benchmark in enumerate(benchmarks.file.benchmarks):
        at = dotted(("benchmarks", index, "id"))
        if benchmark.id in of_the_tests:
            problems.append(Problem(at, A_TESTS_ID.format(id=benchmark.id, file=tests.file_name)))
        problems.extend(
            Problem(at, A_TEMPLATES_ID.format(id=benchmark.id, file=loaded.file_name))
            for loaded in by_name
            if benchmark.id in template_ids(loaded)
        )
    if problems:
        raise MethodologyError.of(benchmarks.file_name, problems)
