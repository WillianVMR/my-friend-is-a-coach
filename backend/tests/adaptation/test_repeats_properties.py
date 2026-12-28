"""Properties of the rows of a key session's work (`app.adaptation.repeats`), over made-up
sessions and recordings with pauses and missing samples, placed by `measure`."""

import itertools
import math
from dataclasses import dataclass

from hypothesis import given
from hypothesis import strategies as st

from app.adaptation.measured import (
    PAUSE_OVER,
    Measured,
    laid,
    measure,
    on_seconds,
    work_places,
    work_steps,
)
from app.adaptation.repeats import HR_END_SECONDS, HR_RISE_MIN_SECONDS, Repeat, repeats
from app.adaptation.thinned import moments
from app.planner.model import (
    Anchor,
    Fractions,
    Item,
    PlannedRepeat,
    PlannedStep,
    Resolved,
    flat_steps,
)

NAN = math.nan

# Around the two lengths the rules turn on, and short ones, so that several fit.
LENGTHS = st.sampled_from(
    [5, HR_END_SECONDS - 1, HR_RISE_MIN_SECONDS - 1, HR_RISE_MIN_SECONDS, HR_RISE_MIN_SECONDS]
)
# The steps a watch records at, sometimes a pause.
STEPS = st.one_of(st.integers(1, 10), st.integers(5, 10), st.integers(5, 10), st.integers(11, 600))

# Each anchor's range and target, and the efforts a recording of it may hold.
TARGETS: dict[Anchor, tuple[Fractions, Fractions | None, Resolved]] = {
    "ftp": ((0.8, 0.88), None, (200, 220)),
    "threshold_pace": ((0.8, 0.9), None, (300, 338)),
    "lthr": ((0.9375, 1.0), (0.85, 0.95), (150, 160)),
}
HEART_RATES = st.one_of(st.integers(120, 180).map(float), st.sampled_from([NAN, 0.0, 29.0, 30.0]))
EFFORTS: dict[Anchor, st.SearchStrategy[float]] = {
    "ftp": st.one_of(st.integers(0, 400).map(float), st.just(NAN)),
    "threshold_pace": st.one_of(
        st.integers(100, 600).map(lambda one: one / 100), st.sampled_from([NAN, 0.0])
    ),
    "lthr": HEART_RATES,
}


@dataclass(frozen=True)
class Case:
    items: tuple[Item, ...]
    time: list[float]
    measured: Measured
    rows: tuple[Repeat, ...]


@st.composite
def cases(draw: st.DrawFn, *, rising: bool = False) -> Case:
    """A session with at least one work step, its recording, and the rows made of both.

    With `rising`, mostly ones that have a rise: repeats done more than once, long enough
    for one, on a recording that holds most of them and has a heart rate.
    """
    anchor = draw(st.sampled_from(sorted(TARGETS)))
    fractions, power_equivalent, resolved = TARGETS[anchor]

    def steps(kinds: st.SearchStrategy[str]) -> st.SearchStrategy[PlannedStep]:
        return st.builds(
            PlannedStep,
            kind=kinds,
            seconds=st.sampled_from([HR_RISE_MIN_SECONDS, HR_RISE_MIN_SECONDS + 20])
            if rising
            else LENGTHS,
            anchor=st.just(anchor),
            range=st.just(fractions),
            power_equivalent=st.just(power_equivalent),
            resolved=st.just(resolved),
        )

    some = steps(st.sampled_from(["work", "work", "recovery"]))
    blocks = st.builds(
        PlannedRepeat,
        count=st.sampled_from([3, 2] if rising else [3, 2, 1]),
        steps=st.lists(some, min_size=1, max_size=2).map(tuple),
    )
    items: list[Item] = [*draw(st.lists(some, max_size=1))]
    items.extend(draw(st.lists(blocks, min_size=1, max_size=2)))
    if not work_steps(items):
        items.append(draw(steps(st.just("work"))))

    # Recordings with room for the whole plan, for part of it, and for next to nothing. A
    # long one goes round a short list of steps and readings, so that it costs little to
    # draw.
    planned = sum(step.seconds for step in flat_steps(items))
    rooms = [planned + 60, planned, planned * 2 // 3]
    room = draw(st.sampled_from(rooms if rising else [*rooms, 20, 0]))
    gaps = draw(st.lists(STEPS, min_size=1, max_size=12))
    # A pause stands for one second, as the last sample does.
    recorded = itertools.accumulate(
        gap if gap <= PAUSE_OVER else 1 for gap in itertools.cycle(gaps)
    )
    count = sum(1 for _ in itertools.takewhile(lambda one: one <= room, recorded))
    going_round = itertools.islice(itertools.cycle(gaps), max(count - 1, 0))
    time = [float(one) for one in itertools.accumulate(going_round, initial=0)][:count]

    def channel(readings: st.SearchStrategy[float]) -> list[float]:
        some_of_them = draw(st.lists(readings, min_size=1, max_size=40))
        return list(itertools.islice(itertools.cycle(some_of_them), count))

    effort = channel(EFFORTS[anchor])
    heart = channel(HEART_RATES) if rising or draw(st.booleans()) else None
    found = measure(items, time=time, effort=effort, heart_rate=heart)
    spans = on_seconds(time)
    return Case(
        items=tuple(items),
        time=time,
        measured=found,
        rows=repeats(
            items,
            starts=found.starts,
            moments=moments(time),
            effort=laid(effort, spans),
            heart_rate=None if heart is None else laid(heart, spans),
        ),
    )


@given(cases())
def test_one_row_a_work_step_in_order_whatever_measure_accepted(case: Case) -> None:
    steps = [step for _, step in work_steps(case.items)]
    assert [(one.seconds, one.low, one.high) for one in case.rows] == [
        (step.seconds, step.low, step.high) for step in steps
    ]
    assert [(one.block, one.number, one.of) for one in case.rows] == [
        (place.block, place.number, place.of) for place in work_places(case.items)
    ]
    assert [one.found for one in case.rows] == [start is not None for start in case.measured.starts]


@given(cases())
def test_a_row_not_found_has_nothing_measured(case: Case) -> None:
    for one in case.rows:
        if not one.found:
            assert (one.starts_at, one.ends_at, one.held, one.verdict) == (None,) * 4
            assert (one.hr_end, one.hr_rise) == (None, None)
        assert (one.held is None) == (one.verdict is None)


@given(cases())
def test_a_rise_only_in_a_block_and_from_the_least_length(case: Case) -> None:
    for one in case.rows:
        if one.block is None or one.number == 1 or one.seconds < HR_RISE_MIN_SECONDS:
            assert one.hr_rise is None
        if one.hr_rise is not None:
            assert one.hr_end is not None


@given(st.one_of(cases(), cases(rising=True), cases(rising=True)))
def test_a_rise_is_from_the_first_found_of_its_block_and_part(case: Case) -> None:
    """The reference found the slow way, by asking every row before."""
    parts = [(place.block, place.part) for place in work_places(case.items)]
    for index, one in enumerate(case.rows):
        before = [
            other
            for other, part in zip(case.rows[:index], parts[:index], strict=True)
            if part == parts[index] and other.found
        ]
        reference = before[0].hr_end if before and one.block is not None else None
        if one.seconds < HR_RISE_MIN_SECONDS or one.hr_end is None or reference is None:
            assert one.hr_rise is None
        else:
            assert one.hr_rise == one.hr_end - reference


@given(cases())
def test_a_found_row_is_at_least_its_step_long_on_the_clock_and_in_order(case: Case) -> None:
    end = 0
    for one in case.rows:
        if not one.found:
            continue
        assert one.starts_at is not None
        assert one.ends_at is not None
        assert one.starts_at >= end
        assert one.ends_at - one.starts_at >= one.seconds
        end = one.ends_at
    assert not case.time or end <= case.time[-1] + 1
