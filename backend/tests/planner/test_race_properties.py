"""Properties of a race day (step B1 of stage 5), over made-up events and thresholds.

Every event is inside the bounds of `app.athlete.goals` and every threshold inside its
own (`app.athlete.thresholds.BOUNDS`), each there or not. The cases worked out by hand
are in `test_race.py`.
"""

from collections.abc import Iterator
from dataclasses import dataclass

from hypothesis import given
from hypothesis import strategies as st

from app.athlete import goals
from app.athlete.thresholds import BOUNDS
from app.planner.model import Snapshot
from app.planner.race import RaceDay, RaceLeg, RaceRepeat, RaceStep, RaceTarget, race_day
from app.validation.week import (
    BEATS_MAX,
    BEATS_MIN,
    RUN_PACE_MAX,
    RUN_PACE_MIN,
    SWIM_PACE_MAX,
    SWIM_PACE_MIN,
    WATTS_MAX,
    WATTS_MIN,
)
from tests.planner.test_race import Event


def _threshold(sport: str, kind: str, *, half: bool = False) -> st.SearchStrategy[float | None]:
    bounds = BOUNDS[(sport, kind)]  # type: ignore[index]
    if half:
        whole = st.integers(2 * bounds.lowest, 2 * bounds.highest).map(lambda n: n / 2)
    else:
        whole = st.integers(bounds.lowest, bounds.highest).map(float)
    return st.none() | whole


SNAPSHOTS = st.builds(
    Snapshot,
    ftp=_threshold("bike", "ftp"),
    lthr=_threshold("bike", "lthr"),
    threshold_pace=_threshold("run", "threshold_pace"),
    css=_threshold("swim", "css", half=True),
    run_lthr=_threshold("run", "lthr"),
)
EVERY = st.builds(
    Snapshot,
    ftp=st.integers(50, 600).map(float),
    lthr=st.integers(80, 220).map(float),
    threshold_pace=st.integers(150, 600).map(float),
    css=st.integers(100, 600).map(lambda n: n / 2),
    run_lthr=st.integers(80, 220).map(float),
)

KM = 1000
DISTANCES = st.integers(goals.DISTANCE_KM_MIN * KM, goals.DISTANCE_KM_MAX * KM)
SWIMS = st.integers(round(goals.SWIM_KM_MIN * KM), goals.SWIM_KM_MAX * KM)
# Whole minutes, as an event's duration is written.
DURATIONS = st.integers(goals.DURATION_S_MIN // 60, goals.DURATION_S_MAX // 60).map(
    lambda minutes: minutes * 60
)


def _sized(discipline: str, distances: st.SearchStrategy[int]) -> st.SearchStrategy[Event]:
    return st.one_of(
        st.builds(Event, st.just(discipline), distance_m=distances),
        st.builds(Event, st.just(discipline), duration_s=DURATIONS),
        st.builds(Event, st.just(discipline), distance_m=distances, duration_s=DURATIONS),
    )


def _named(name: goals.NamedFormat) -> Event:
    legs = goals.FORMATS[name]
    return Event("triathlon", name, legs.swim_m, legs.bike_m, legs.run_m, legs.total_m)


def _custom(swim_m: int, bike_m: int, run_m: int) -> Event:
    return Event("triathlon", "custom", swim_m, bike_m, run_m, swim_m + bike_m + run_m)


EVENTS = st.one_of(
    _sized("running", DISTANCES),
    _sized("cycling", DISTANCES),
    _sized("swimming", SWIMS),
    st.sampled_from(list(goals.FORMATS)).map(_named),
    st.builds(_custom, SWIMS, DISTANCES, DISTANCES),
)

SANE = {
    "lthr": (BEATS_MIN, BEATS_MAX),
    "threshold_pace": (RUN_PACE_MIN, RUN_PACE_MAX),
    "css": (SWIM_PACE_MIN, SWIM_PACE_MAX),
}


def _targets(day: RaceDay) -> Iterator[RaceTarget]:
    for leg in day.legs:
        if leg.target is not None:
            yield leg.target
    for warmup in day.warmups:
        for item in warmup.items:
            steps: tuple[RaceStep, ...] = item.steps if isinstance(item, RaceRepeat) else (item,)
            yield from (step.target for step in steps)


def _whole_in_order(pair: tuple[int, int] | None, low: int, high: int) -> None:
    if pair is None:
        return
    first, second = pair
    assert isinstance(first, int)
    assert isinstance(second, int)
    assert low <= first <= second <= high


@given(EVENTS, SNAPSHOTS)
def test_every_range_and_number_is_in_order_whole_and_sane(
    event: Event, snapshot: Snapshot
) -> None:
    day = race_day(event, snapshot)

    for target in _targets(day):
        assert target.range[0] <= target.range[1]
        if target.power_equivalent is not None:
            assert target.power_equivalent[0] <= target.power_equivalent[1]
        _whole_in_order(target.resolved, *SANE[target.anchor])
        _whole_in_order(target.watts, WATTS_MIN, WATTS_MAX)
    for leg in day.legs:
        _whole_in_order(leg.times, 1, 10**9)
        if leg.hr_ceiling is not None:
            assert 0 < leg.hr_ceiling.share < 1
            if leg.hr_ceiling.beats is not None:
                assert isinstance(leg.hr_ceiling.beats, int)
                assert BEATS_MIN <= leg.hr_ceiling.beats <= BEATS_MAX
    for warmup in day.warmups:
        assert warmup.seconds > 0


@given(EVENTS, EVERY)
def test_with_every_threshold_every_number_is_resolved(event: Event, snapshot: Snapshot) -> None:
    day = race_day(event, snapshot)

    for target in _targets(day):
        assert target.resolved is not None
        assert (target.watts is None) == (target.anchor != "lthr")
    for leg in day.legs:
        assert leg.missing == ()
        if leg.hr_ceiling is not None:
            assert leg.hr_ceiling.beats is not None


def _not_faster(shorter: RaceLeg, longer: RaceLeg) -> None:
    """The longer leg is no faster: a share no higher at either end, a pace or a CSS
    offset no lower, beats and watts no higher, and a ceiling kept and no higher."""
    assert shorter.target is not None
    assert longer.target is not None
    short, long = shorter.target, longer.target
    if short.anchor == "css":
        assert long.range[0] >= short.range[0]
        assert long.range[1] >= short.range[1]
    else:
        assert long.range[0] <= short.range[0]
        assert long.range[1] <= short.range[1]
    if short.resolved is not None and long.resolved is not None:
        if short.anchor == "lthr":
            assert long.resolved[0] <= short.resolved[0]
            assert long.resolved[1] <= short.resolved[1]
        else:
            assert long.resolved[0] >= short.resolved[0]
            assert long.resolved[1] >= short.resolved[1]
    if short.watts is not None and long.watts is not None:
        assert long.watts[0] <= short.watts[0]
        assert long.watts[1] <= short.watts[1]
    if shorter.hr_ceiling is not None:
        assert longer.hr_ceiling is not None
        assert longer.hr_ceiling.share <= shorter.hr_ceiling.share


@dataclass(frozen=True)
class Pair:
    shorter: Event
    longer: Event


def _pairs(discipline: str, lengths: st.SearchStrategy[int], field: str) -> st.SearchStrategy[Pair]:
    def event(length: int) -> Event:
        if field == "distance_m":
            return Event(discipline, distance_m=length)
        return Event(discipline, duration_s=length)

    def pair(a: int, b: int) -> Pair:
        low, high = sorted((a, b))
        return Pair(event(low), event(high))

    return st.builds(pair, lengths, lengths)


def _custom_pairs() -> st.SearchStrategy[Pair]:
    def pair(swims: list[int], rides: list[int], runs: list[int]) -> Pair:
        (s1, s2), (b1, b2), (r1, r2) = sorted(swims), sorted(rides), sorted(runs)
        return Pair(_custom(s1, b1, r1), _custom(s2, b2, r2))

    two = st.lists
    return st.builds(
        pair,
        two(SWIMS, min_size=2, max_size=2),
        two(DISTANCES, min_size=2, max_size=2),
        two(DISTANCES, min_size=2, max_size=2),
    )


PAIRS = st.one_of(
    _pairs("running", DISTANCES, "distance_m"),
    _pairs("running", DURATIONS, "duration_s"),
    _pairs("cycling", DURATIONS, "duration_s"),
    _pairs("swimming", SWIMS, "distance_m"),
    _custom_pairs(),
    st.lists(st.sampled_from(list(goals.FORMATS)), min_size=2, max_size=2).map(
        lambda names: Pair(*(_named(name) for name in sorted(names, key=list(goals.FORMATS).index)))
    ),
)


@given(PAIRS, SNAPSHOTS)
def test_a_longer_leg_of_the_same_sport_is_never_faster(pair: Pair, snapshot: Snapshot) -> None:
    shorter = race_day(pair.shorter, snapshot)
    longer = race_day(pair.longer, snapshot)

    for one, other in zip(shorter.legs, longer.legs, strict=True):
        assert one.sport == other.sport
        _not_faster(one, other)
