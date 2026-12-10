"""The three threshold tests, as data of their own (step 16 of stage 3).

A marker goal raises one threshold, the bike's FTP, the run's threshold pace or
the swim's CSS, and its block ends with a test of that threshold. The three
test sessions live in one file, `tests/threshold_tests.yaml` beside this
module, not in the methodology files: a byte changed in a methodology file
changes its hash, and every plan made with it would lose its target and its
edits (R58). Nothing reads the tests in part 1 of step 16 but this loader,
`create_app` and tests; part 2's planner will build a session from one.

The file is read under the same strictness as a methodology file
(`app.methodology.loader.read_yaml`): plain YAML, no tag, anchor, alias, merge
key or key written twice. Its models are frozen and refuse a field they do not
know. A test's steps are a key template's steps, `Step` and `Repeat` with their
targets, imported from `app.methodology.schema`, so a test is built into a
session by the same machinery as a template, with no second model of a step.

What needs the whole file is checked by `cross_checks`, every problem at once,
each at the field at fault, as the methodology files' are:

- exactly one test for each of the three markers, and no two tests share an id;
- a test's sport is its marker's (`app.athlete.goals.MARKERS`), and its
  environment one of its sport's (`ENVIRONMENTS`);
- every target of a test is against its own marker, so a test needs no
  threshold but the one it tests;
- only a swim step is measured by distance;
- a test has no levels, so a duration and a count are written as they are;
- a test has at least one work step.

What needs the installed methodologies too is checked by `apart_from_templates`
when the application starts (step 16 of stage 3, part 2): a session is known as
a test by its template id, so no test's id may be a template's id.
"""

import hashlib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.athlete.markers import MARKERS, Marker
from app.methodology.errors import MethodologyError, Problem, dotted
from app.methodology.loader import LoadedMethodology, read_yaml
from app.methodology.schema import (
    DISTANCE_NOT_A_SWIM,
    ENVIRONMENTS,
    PHASE_NAMES,
    AnyStep,
    AnyTarget,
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

# Where the shipped file lives: next to the code, so that the production image
# and the development mount both carry it.
THRESHOLD_TESTS_FILE = Path(__file__).parent / "tests" / "threshold_tests.yaml"

NO_TEST_FOR = "no test is for {marker}"
ANOTHER_TEST_FOR_THIS_MARKER = "another test is for this marker"
ANOTHER_TEST_WITH_THIS_ID = "another test has this id"
NOT_ITS_MARKERS_SPORT = "a test's sport is its marker's: " + ", ".join(
    f"{sport} for {marker}" for marker, sport in MARKERS.items()
)
NOT_ITS_ENVIRONMENT = "a {sport} test's environment is {environments}"
NOT_ITS_MARKER = "a test of {marker} has its targets against {marker}"
NO_LEVELS = "a test has no levels: a duration or a count is written as it is"
NO_WORK = "a test has at least one work step"
A_TEMPLATES_ID = "{id} is the id of a template of {file}: a test's id is no template's"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ThresholdTest(_Model):
    """One test session: the threshold it tests, where, and its steps."""

    id: Id
    name: Text
    marker: Marker
    sport: Sport
    environment: Environment
    steps: Annotated[tuple[AnyStep, ...], Field(min_length=1)]


class ThresholdTests(_Model):
    """The whole file: its version, the sources its numbers rest on, and the tests."""

    version: Annotated[int, Field(strict=True, ge=1)]
    sources: Annotated[tuple[Source, ...], Field(min_length=1)]
    tests: Annotated[tuple[ThresholdTest, ...], Field(min_length=1)]


@dataclass(frozen=True)
class LoadedThresholdTests:
    """A file that loaded: the tests by marker, the file's data, and its hash."""

    file: ThresholdTests
    # SHA-256, in hex, of the bytes that were parsed.
    sha256: str
    file_name: str

    @property
    def by_marker(self) -> Mapping[Marker, ThresholdTest]:
        """The test of each marker; the cross-checks make sure there is exactly one."""
        return MappingProxyType({test.marker: test for test in self.file.tests})


_At = tuple[str | int, ...]


def _plain(steps: Sequence[Step | Repeat], at: _At) -> Iterator[tuple[_At, Step]]:
    for index, step in enumerate(steps):
        here = (*at, "steps", index)
        if isinstance(step, Repeat):
            yield from _plain(step.steps, here)
        else:
            yield here, step


def _repeats(steps: Sequence[Step | Repeat], at: _At) -> Iterator[tuple[_At, Repeat]]:
    for index, step in enumerate(steps):
        if isinstance(step, Repeat):
            yield (*at, "steps", index), step


def _check_test(test: ThresholdTest, at: _At) -> Iterator[Problem]:
    if test.sport != MARKERS[test.marker]:
        yield Problem(dotted((*at, "sport")), NOT_ITS_MARKERS_SPORT)
    if test.environment not in ENVIRONMENTS[test.sport]:
        environments = " or ".join(sorted(ENVIRONMENTS[test.sport]))
        yield Problem(
            dotted((*at, "environment")),
            NOT_ITS_ENVIRONMENT.format(sport=test.sport, environments=environments),
        )
    for path, repeat in _repeats(test.steps, at):
        if isinstance(repeat.count, LevelRef):
            yield Problem(dotted((*path, "count")), NO_LEVELS)
    plain = list(_plain(test.steps, at))
    for path, step in plain:
        if isinstance(step.duration, LevelRef):
            yield Problem(dotted((*path, "duration")), NO_LEVELS)
        if step.distance_m is not None and test.sport != "swim":
            yield Problem(dotted((*path, "distance_m")), DISTANCE_NOT_A_SWIM)
        target: AnyTarget = step.target
        if target.anchor != test.marker:
            yield Problem(dotted((*path, "target")), NOT_ITS_MARKER.format(marker=test.marker))
    if not any(step.type == "work" for _, step in plain):
        yield Problem(dotted((*at, "steps")), NO_WORK)


def cross_checks(file: ThresholdTests) -> list[Problem]:
    """What the file must keep across its tests, each problem at the field at fault."""
    problems: list[Problem] = []
    markers: set[str] = set()
    ids: set[str] = set()
    for index, test in enumerate(file.tests):
        at: _At = ("tests", index)
        if test.id in ids:
            problems.append(Problem(dotted((*at, "id")), ANOTHER_TEST_WITH_THIS_ID))
        ids.add(test.id)
        if test.marker in markers:
            problems.append(Problem(dotted((*at, "marker")), ANOTHER_TEST_FOR_THIS_MARKER))
        markers.add(test.marker)
        problems.extend(_check_test(test, at))
    for marker in MARKERS:
        if marker not in markers:
            problems.append(Problem("tests", NO_TEST_FOR.format(marker=marker)))
    return problems


def load_threshold_tests(path: Path = THRESHOLD_TESTS_FILE) -> LoadedThresholdTests:
    """Read the file once, hash its bytes, and validate what they hold.

    Raises MethodologyError with every problem found, one line each, naming
    the file and the field.
    """
    data = path.read_bytes()
    sha256 = hashlib.sha256(data).hexdigest()
    document = read_yaml(data, path.name)
    try:
        file = ThresholdTests.model_validate(document)
    except ValidationError as invalid:
        raise MethodologyError.of(path.name, problems_of(invalid)) from None
    problems = cross_checks(file)
    if problems:
        raise MethodologyError.of(path.name, problems)
    return LoadedThresholdTests(file=file, sha256=sha256, file_name=path.name)


def apart_from_templates(
    tests: LoadedThresholdTests, installed: Mapping[str, LoadedMethodology]
) -> None:
    """Refuse the tests when a test's id is the id of a key or a fill template of an
    installed methodology, in any phase (step 16 of stage 3, part 2; ruling 5 approved by
    the athlete on 2026-12-10): a planned session is known as a test by its template id
    alone (`app.planner.plan.title_of`, the routes), so the two cannot share one.

    MethodologyError naming the tests' file, the test's id field and the methodology
    file, every problem at once, the tests in their order and the files by name.
    Checked when the application starts (`app.main.create_app`).
    """
    problems: list[Problem] = []
    by_name = sorted(installed.values(), key=lambda one: one.file_name)
    for index, test in enumerate(tests.file.tests):
        for loaded in by_name:
            if test.id in _template_ids(loaded):
                problems.append(
                    Problem(
                        dotted(("tests", index, "id")),
                        A_TEMPLATES_ID.format(id=test.id, file=loaded.file_name),
                    )
                )
    if problems:
        raise MethodologyError.of(tests.file_name, problems)


def _template_ids(loaded: LoadedMethodology) -> frozenset[str]:
    """The ids of every key and fill template of a file, in every phase, merged."""
    found: set[str] = set()
    for name in PHASE_NAMES:
        merged = loaded.phase(name)
        found.update(one.id for one in merged.key_sessions.templates)
        found.update(one.id for one in merged.fill_sessions.templates)
    return frozenset(found)
