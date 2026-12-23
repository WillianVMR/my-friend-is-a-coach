"""What the comparison of a file with Intervals.icu says of one invented activity."""

from collections.abc import Callable
from dataclasses import replace
from datetime import date, timedelta
from typing import Any

import pytest

from app.athlete.heart import hr_load
from app.ingestion import fit_compare
from app.ingestion.fit import Recording, read_fit
from app.ingestion.fit_compare import (
    CADENCE_DOUBLED,
    CADENCE_HALVED,
    CANDIDATE_LINES,
    CANDIDATES,
    DAY,
    DISTANCE,
    ELAPSED_TIMES,
    HEART_RATE_LOAD,
    INDOORS,
    LAP_TIMES,
    LAPS,
    LINES,
    LONGER,
    MEASURED_POWER,
    MUCH_LONGER,
    MUCH_SHORTER,
    OWN_ELAPSED,
    SAMPLES,
    SHORTER,
    SPEED_RULES,
    SPORT,
    START,
    TYPE,
    WITHIN,
    WORK_LAPS,
    WORK_METRES,
    Facts,
    compare,
    elapsed_line,
    lap_line,
    load_line,
    mean_line,
    moving_line,
    own_line,
)
from app.ingestion.schemas import Activity, ActivityIntervals, ActivityStream
from tests.ingestion import fit_files
from tests.ingestion.both_sides import BothSides, ride, run, swim

RUNNING, MOVING, GREW, CAPPED, LEFT_OUT, *BY_LENGTHS_AND_LAPS = CANDIDATES
LENGTHS_TIMER, LENGTHS_ELAPSED, LAPS_TIMER, LAPS_ELAPSED = BY_LENGTHS_AND_LAPS
SESSION, SAMPLES_ALONE, TO_LAST_SAMPLE = ELAPSED_TIMES
BY_TIMER, BY_ELAPSED, BY_LENGTHS_TIMER, BY_LENGTHS_ELAPSED, ELAPSED_BY_ELAPSED = LAP_TIMES

# What a watch gives of any sport; the rest is of a pool swim alone.
OF_ANY_SPORT = (RUNNING, MOVING, GREW, CAPPED, LEFT_OUT)
EVERY_MOVING = {moving_line(candidate) for candidate in OF_ANY_SPORT}
EVERY_LOAD = {load_line(candidate) for candidate in OF_ANY_SPORT}
EVERY_ELAPSED = {elapsed_line(way) for way in ELAPSED_TIMES}
EVERY_LAP_TIME = {lap_line(way) for way in LAP_TIMES}
# The rules applied to Intervals.icu's own streams.
EVERY_OWN = {own_line(rule) for rule in SPEED_RULES}
OF_LAPS = {LAPS, WORK_LAPS, WORK_METRES, *EVERY_LAP_TIME}
# The cadence of the two sides is the same number, so doubled or halved it is not.
AT_REST = {CADENCE_DOUBLED, CADENCE_HALVED}
# The invented swim rests for 50 of its 815 seconds, and only the watch's running time has them.
RESTS_LEFT_OUT = {
    line(candidate)
    for candidate in CANDIDATES
    if candidate != RUNNING
    for line in (moving_line, load_line)
} - {moving_line(MOVING), load_line(MOVING)}
# Its last sample is five seconds before its end.
IN_A_POOL = (
    AT_REST
    | RESTS_LEFT_OUT
    | EVERY_OWN
    | {OWN_ELAPSED, elapsed_line(SAMPLES_ALONE), elapsed_line(TO_LAST_SAMPLE)}
)


def the_recording(made: BothSides) -> Recording:
    (recording,) = read_fit(made.file, "Europe/Lisbon")
    return recording


def facts(
    made: BothSides, *, recording: Recording | None = None, streams_read: bool = True
) -> Facts:
    streams = [ActivityStream.model_validate(stream) for stream in made.streams]
    return compare(
        Activity.model_validate(made.listed),
        the_recording(made) if recording is None else recording,
        streams if streams_read else None,
        None if made.intervals is None else ActivityIntervals.model_validate(made.intervals),
    )


def differing(found: Facts) -> set[str]:
    return {line for line, agrees in found.agrees.items() if not agrees}


# --- the two sides of one activity agree --------------------------------------------------------


def test_a_ride_agrees_on_every_line_it_has() -> None:
    found = facts(ride())

    of_a_pool = {line(way) for way in BY_LENGTHS_AND_LAPS for line in (moving_line, load_line)}
    assert set(found.agrees) == set(LINES) - OF_LAPS - of_a_pool
    assert differing(found) == AT_REST
    assert found.apart == {}
    assert found.candidates == OF_ANY_SPORT
    assert (found.streams_only, found.file_only) == ((), ())
    assert (found.types, found.places, found.fixed) == (None, None, ())


def test_a_run_agrees_on_every_line_it_has() -> None:
    found = facts(run())

    assert differing(found) == set()
    # Its watch gives no moving time of its own, no power and no cadence.
    assert found.candidates == (RUNNING, GREW, CAPPED, LEFT_OUT)
    absent = {moving_line(MOVING), load_line(MOVING)}
    assert (EVERY_MOVING | EVERY_LOAD) - set(found.agrees) == absent
    assert mean_line("power") not in found.agrees
    assert CADENCE_DOUBLED not in found.agrees
    assert found.fixed == ()


def test_a_pool_swim_agrees_on_every_line_it_has() -> None:
    found = facts(swim())

    assert differing(found) == IN_A_POOL
    assert set(found.agrees) >= OF_LAPS
    # Made from its lengths, for its samples have a heart rate alone.
    made = {mean_line("distance"), mean_line("speed"), mean_line("cadence")}
    assert made <= set(found.agrees)
    assert found.candidates == tuple(name for name in CANDIDATES if name != MOVING)
    # Intervals.icu recorded no threshold on it.
    assert found.fixed == ("CSS", "heart rates")


# --- each line in turn --------------------------------------------------------------------------


def times(factor: float) -> Callable[[list[float]], list[float]]:
    return lambda samples: [sample * factor for sample in samples]


def plus(more: float) -> Callable[[list[float]], list[float]]:
    return lambda samples: [sample + more for sample in samples]


@pytest.mark.parametrize(
    ("said", "lines"),
    [
        ({"start_date": "2026-05-10T06:30:03Z"}, {START}),
        ({"start_date_local": "2026-05-09T23:59:00"}, {DAY}),
        ({"type": "GravelRide"}, {TYPE}),
        # A walk has no load from power, so those lines are not there to differ.
        ({"type": "Walk"}, {SPORT, TYPE}),
        ({"trainer": True}, {INDOORS}),
        ({"device_watts": False}, {MEASURED_POWER}),
        ({"device_watts": None}, {MEASURED_POWER}),
        # A ride's load reads no distance.
        ({"distance": 14400 * 1.02}, {DISTANCE}),
        ({"elapsed_time": 1803}, EVERY_ELAPSED | {OWN_ELAPSED}),
        # The load is of the moving time.
        ({"moving_time": 1600}, EVERY_MOVING | EVERY_LOAD | EVERY_OWN),
    ],
)
def test_a_record_that_differs_changes_its_line_and_no_other(
    said: dict[str, Any], lines: set[str]
) -> None:
    assert differing(facts(ride().saying(**said))) == lines | AT_REST


@pytest.mark.parametrize(
    ("type_", "change", "lines"),
    [
        ("watts", times(1.06), {mean_line("power"), *EVERY_LOAD}),
        ("heartrate", plus(9), {mean_line("heart_rate"), HEART_RATE_LOAD}),
        ("cadence", times(1.03), {mean_line("cadence")}),
        ("velocity_smooth", times(1.03), {mean_line("speed")}),
        ("distance", times(1.03), {mean_line("distance")}),
        ("altitude", times(1.03), {mean_line("altitude")}),
        # Twenty samples more, of nothing: 1.1% of 1800.
        ("time", lambda samples: [*samples, *range(1800, 1820)], {SAMPLES, OWN_ELAPSED}),
    ],
)
def test_a_stream_that_differs_changes_its_line_and_what_reads_it(
    type_: str, change: Callable[[list[float]], list[float]], lines: set[str]
) -> None:
    changed = ride().with_stream(type_, change(ride().stream(type_)))

    assert differing(facts(changed)) == lines | AT_REST


@pytest.mark.parametrize(
    ("values", "candidate"),
    [
        ({"timer_seconds": 1600}, RUNNING),
        ({"device_moving_seconds": 1600}, MOVING),
        ({"advancing_seconds": 1600}, GREW),
    ],
)
def test_each_candidate_for_the_moving_time_has_lines_of_its_own(
    values: dict[str, Any], candidate: str
) -> None:
    recording = replace(the_recording(ride()), **values)

    found = differing(facts(ride(), recording=recording))

    assert found == {moving_line(candidate), load_line(candidate), *AT_REST}


@pytest.mark.parametrize(
    ("factor", "lines"),
    [
        (2.0, {mean_line("cadence"), CADENCE_HALVED}),
        (0.5, {mean_line("cadence"), CADENCE_DOUBLED}),
    ],
)
def test_a_cadence_of_one_leg_or_of_two(factor: float, lines: set[str]) -> None:
    changed = ride().with_stream("cadence", times(factor)(ride().stream("cadence")))

    assert differing(facts(changed)) == lines


def test_a_runs_load_reads_its_distance_and_each_sides_own_hills() -> None:
    further = differing(facts(run().saying(distance=5400 * 1.1)))
    loads = {load_line(way) for way in (RUNNING, GREW, CAPPED, LEFT_OUT)}
    assert further == {DISTANCE, *loads}

    # On the flat for Intervals.icu and uphill in the file: the climb is a third of the cost,
    # while the altitude's mean is made the same.
    mean = sum(run().stream("altitude")) / 1800
    flat = run().with_stream("altitude", [mean] * 1800)
    assert differing(facts(flat)) == loads

    # Indoors neither side has hills.
    indoors = replace(the_recording(run()), indoor=True)
    assert differing(facts(flat.saying(trainer=True), recording=indoors)) == set()


@pytest.mark.parametrize(
    ("change", "lines", "compared"),
    [
        # The last set gone: neither number is the same, so no set is held against another.
        (lambda laps: laps[:4], {LAPS, WORK_LAPS}, {LAPS, WORK_LAPS}),
        (
            lambda laps: [*laps[:3], *laps[4:]],
            {LAPS},
            OF_LAPS,
        ),
        (
            lambda laps: [*laps[:4], {**laps[4], "distance": 198.5}],
            {WORK_METRES},
            OF_LAPS,
        ),
        (
            lambda laps: [*laps[:4], {**laps[4], "moving_time": 187}],
            EVERY_LAP_TIME - {lap_line(ELAPSED_BY_ELAPSED)},
            OF_LAPS,
        ),
        (
            lambda laps: [*laps[:4], {**laps[4], "elapsed_time": 187}],
            {lap_line(ELAPSED_BY_ELAPSED)},
            OF_LAPS,
        ),
        # A rest's time is not looked at.
        (
            lambda laps: [laps[0], {**laps[1], "moving_time": 99}, *laps[2:]],
            set(),
            OF_LAPS,
        ),
        # A distance Intervals.icu does not give is not a disagreement.
        (
            lambda laps: [*laps[:4], {**laps[4], "distance": None}],
            set(),
            OF_LAPS - {WORK_METRES},
        ),
    ],
)
def test_a_pool_swims_laps(
    change: Callable[[list[Any]], list[Any]], lines: set[str], compared: set[str]
) -> None:
    made = swim()
    assert made.intervals is not None
    changed = replace(made, intervals={"icu_intervals": change(made.intervals["icu_intervals"])})

    found = facts(changed)

    assert differing(found) == lines | IN_A_POOL
    assert set(found.agrees) & OF_LAPS == compared


def test_a_swims_load_goes_with_the_cube_of_its_speed() -> None:
    # 815 s at 0.98 m/s on a CSS of 0.848 m/s is a load of about 35. 848 s in its place is 4%
    # longer, so the load is 8% smaller: 2.7 points. By the square, as for a run, 1.2.
    found = facts(swim().saying(threshold_pace=0.848, moving_time=848))

    assert differing(found) == {moving_line(RUNNING), load_line(RUNNING)} | IN_A_POOL
    assert found.apart[moving_line(RUNNING)] == {SHORTER: 1}


# --- how near is near ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("said", "line", "agrees"),
    [
        ({"start_date": "2026-05-10T06:30:02Z"}, START, True),
        ({"start_date": "2026-05-10T06:29:57Z"}, START, False),
        ({"elapsed_time": 1798}, elapsed_line(SESSION), True),
        ({"elapsed_time": 1797}, elapsed_line(SESSION), False),
        # The last sample is at 1799.
        ({"elapsed_time": 1801}, OWN_ELAPSED, True),
        ({"elapsed_time": 1802}, OWN_ELAPSED, False),
        # 1% of 1783 is 17.83: the watch's 1800 is 17 above it.
        ({"moving_time": 1783}, moving_line(RUNNING), True),
        ({"moving_time": 1782}, moving_line(RUNNING), False),
        # Of a zero only a zero.
        ({"distance": 0}, DISTANCE, False),
    ],
)
def test_the_limits(said: dict[str, Any], line: str, agrees: bool) -> None:
    assert facts(ride().saying(**said)).agrees[line] is agrees


def test_a_short_time_agrees_within_two_seconds() -> None:
    # 1% of a minute is under a second.
    for moving, agrees in ((62, True), (63, False)):
        recording = replace(the_recording(ride()), timer_seconds=60)
        found = facts(ride().saying(moving_time=moving), recording=recording)
        assert found.agrees[moving_line(RUNNING)] is agrees


def test_two_channels_of_zeros_agree() -> None:
    recording = the_recording(ride())
    channels: dict[str, list[float | None]] = {**recording.channels, "speed": [0.0] * 1800}
    still = ride().with_stream("velocity_smooth", [0.0] * 1800)

    found = facts(still, recording=replace(recording, channels=channels))

    assert found.agrees[mean_line("speed")] is True


# --- what one side has not ----------------------------------------------------------------------


def test_a_channel_of_one_side_is_named_and_not_compared() -> None:
    recording = the_recording(ride())
    channels = {name: kept for name, kept in recording.channels.items() if name != "heart_rate"}

    # All empty is as good as none, as our reader has it.
    found = facts(
        ride().with_stream("watts", [None] * 1800),
        recording=replace(recording, channels=channels),
    )

    assert (found.streams_only, found.file_only) == (("heart_rate",), ("power",))
    unknown = {mean_line("power"), mean_line("heart_rate"), HEART_RATE_LOAD, *EVERY_LOAD}
    assert unknown.isdisjoint(found.agrees)
    assert differing(found) == AT_REST
    assert found.fixed == ()


def test_a_missing_sample_is_left_out_of_the_mean_and_does_not_stop_a_load() -> None:
    holes: list[float | None] = [*ride().stream("heartrate")]
    holes[900] = None

    assert differing(facts(ride().with_stream("heartrate", holes))) == AT_REST


def test_without_streams_the_record_is_still_compared() -> None:
    found = facts(ride(), streams_read=False)

    assert differing(found) == set()
    assert {START, DISTANCE, *EVERY_MOVING} <= set(found.agrees)
    assert {SAMPLES, HEART_RATE_LOAD, OWN_ELAPSED, *EVERY_OWN, *EVERY_LOAD}.isdisjoint(found.agrees)
    assert (found.streams_only, found.file_only) == ((), ())


def test_without_streams_a_run_outdoors_has_no_load_to_compare_and_a_swim_has() -> None:
    # The file has the hill, and nothing says what Intervals.icu has.
    assert load_line(RUNNING) not in facts(run(), streams_read=False).agrees
    # Indoors for Intervals.icu, whose side then has no hills to miss.
    indoors = facts(run().saying(trainer=True), streams_read=False)
    assert load_line(RUNNING) in indoors.agrees
    assert facts(swim(), streams_read=False).agrees[load_line(RUNNING)] is True


def test_a_record_with_nothing_said_is_not_a_disagreement() -> None:
    bare = {
        "start_date": None,
        "distance": None,
        "elapsed_time": None,
        "moving_time": None,
    }

    found = facts(ride().saying(**bare))

    times = EVERY_ELAPSED | EVERY_MOVING | EVERY_OWN | {OWN_ELAPSED}
    compared = {START, DISTANCE, *times, *EVERY_LOAD}
    assert compared.isdisjoint(found.agrees)
    assert differing(found) == AT_REST


def test_a_ride_not_sampled_once_a_second_has_no_load_from_power() -> None:
    every_other = [2.0 * second for second in range(1800)]

    found = facts(ride().with_stream("time", every_other))

    assert EVERY_LOAD.isdisjoint(found.agrees)


def test_laps_are_compared_only_for_a_pool_swim_that_has_some() -> None:
    laps = OF_LAPS
    empty: dict[str, Any] = {"icu_intervals": []}
    without = replace(the_recording(swim()), laps=())

    assert laps.isdisjoint(facts(replace(ride(), intervals=swim().intervals)).agrees)
    assert laps.isdisjoint(facts(replace(swim(), intervals=None)).agrees)
    neither = facts(replace(swim(), intervals=empty), recording=without)
    assert laps.isdisjoint(neither.agrees)
    # One side's laps against none are a difference, and the one looked for here.
    assert {LAPS, WORK_LAPS} <= differing(facts(replace(swim(), intervals=empty)))


# --- the time by speed --------------------------------------------------------------------------


def with_samples(times: list[float], speeds: list[float | None]) -> BothSides:
    """The ride, with a time and a speed for its only streams."""
    without = ("watts", "heartrate", "cadence", "distance", "altitude")
    made = ride().with_stream("time", times).with_stream("velocity_smooth", speeds)
    for type_ in without:
        made = made.with_stream(type_, None)
    return made


@pytest.mark.parametrize(
    ("times", "speeds", "capped", "left_out"),
    [
        # A sample stands for the time to the next one, and the last for none.
        ([0, 1, 2, 3], [3.0, 3.0, 3.0, 3.0], 3, 3),
        # 0.05 m/s is moving, and less is not.
        ([0, 1, 2, 3], [0.05, 0.049, 3.0, 3.0], 2, 2),
        # A pause of 60 seconds after a sample that was moving: ten of them, or none.
        ([0, 1, 2, 62, 63], [3.0, 3.0, 3.0, 3.0, 3.0], 13, 3),
        # Twice the median step still counts, and a second more does not.
        ([0, 3, 6, 9, 15, 22, 25], [3.0] * 7, 25, 18),
        # Of a watch that writes every fifteen seconds only one rule counts them whole.
        ([0, 15, 30, 45], [3.0] * 4, 30, 45),
        # With no speed it is not known to move.
        ([0, 1, 2, 3], [3.0, None, 3.0, 3.0], 2, 2),
    ],
)
def test_the_time_at_a_speed(
    times: list[float], speeds: list[float | None], capped: int, left_out: int
) -> None:
    made = with_samples(times, speeds)
    channels: dict[str, list[float | None]] = {"time": [*times], "speed": speeds}
    recording = replace(the_recording(ride()), channels=channels)
    rules = dict(zip((CAPPED, LEFT_OUT), SPEED_RULES, strict=True))

    for candidate, seconds in ((CAPPED, capped), (LEFT_OUT, left_out)):
        assert CANDIDATES[candidate](recording) == seconds
        # The same rule on Intervals.icu's own samples, held against its own moving time.
        for said, agrees in ((seconds + 2, True), (seconds + 3, False), (seconds - 3, False)):
            found = facts(made.saying(moving_time=said), recording=recording)
            assert found.agrees[own_line(rules[candidate])] is agrees
            assert found.agrees[moving_line(candidate)] is agrees


def test_the_rules_of_speed_read_each_side_by_itself() -> None:
    # Standing still for a third of it, says Intervals.icu's stream alone.
    speeds = [0.0 if second % 3 == 0 else 8.0 for second in range(1800)]

    found = facts(ride().with_stream("velocity_smooth", speeds))

    assert differing(found) == {mean_line("speed"), *EVERY_OWN, *AT_REST}
    assert [found.apart[line] for line in sorted(EVERY_OWN)] == [{MUCH_SHORTER: 1}] * 2


def test_without_a_speed_there_is_no_time_by_it() -> None:
    recording = the_recording(ride())
    channels = {name: kept for name, kept in recording.channels.items() if name != "speed"}

    found = facts(
        ride().with_stream("velocity_smooth", None),
        recording=replace(recording, channels=channels),
    )

    assert found.candidates == (RUNNING, MOVING, GREW)
    assert EVERY_OWN.isdisjoint(found.agrees)


# --- the time by lengths and laps ---------------------------------------------------------------


def a_swim_with_pauses() -> Recording:
    """The invented swim, its every time another: a lap is running for 10 seconds less than the
    clock, and its lengths together for 20 and 30 less."""
    recording = the_recording(swim())
    laps = tuple(
        replace(lap, moving_seconds=(lap.elapsed_seconds or 0) - 10) for lap in recording.laps
    )
    seen: set[int | None] = set()
    lengths = []
    for length in recording.lengths:
        first, elapsed = length.lap not in seen, length.elapsed_seconds or 0
        seen.add(length.lap)
        lengths.append(
            replace(
                length,
                elapsed_seconds=elapsed - 20 * first,
                moving_seconds=elapsed - 30 * first,
            )
        )
    return replace(recording, laps=laps, lengths=tuple(lengths))


def test_the_times_of_the_lengths_swum_and_of_the_work_laps() -> None:
    recording = a_swim_with_pauses()

    # 765 seconds are swum, in three laps; the rests count for nothing.
    assert [round(CANDIDATES[way](recording) or 0) for way in BY_LENGTHS_AND_LAPS] == [
        *(765 - 3 * 30, 765 - 3 * 20, 765 - 3 * 10, 765)
    ]


@pytest.mark.parametrize("without", ["laps", "lengths"])
def test_a_total_with_a_part_missing_is_none(without: str) -> None:
    recording = the_recording(swim())
    if without == "laps":
        ways = (LAPS_TIMER, LAPS_ELAPSED)
        lap, *laps = recording.laps
        one_missing = replace(recording, laps=(replace(lap, moving_seconds=None), *laps))
        none_there = replace(recording, laps=())
    else:
        ways = (LENGTHS_TIMER, LENGTHS_ELAPSED)
        length, *lengths = recording.lengths
        one_missing = replace(recording, lengths=(replace(length, moving_seconds=None), *lengths))
        none_there = replace(recording, lengths=())

    assert [CANDIDATES[way](one_missing) for way in ways] == [None, 765]
    assert [CANDIDATES[way](none_there) for way in ways] == [None, None]


@pytest.mark.parametrize(
    ("way", "less"),
    [(BY_TIMER, 10), (BY_ELAPSED, 0), (BY_LENGTHS_TIMER, 30), (BY_LENGTHS_ELAPSED, 20)],
)
def test_each_way_to_time_a_lap_has_a_line_of_its_own(way: str, less: int) -> None:
    made = swim()
    assert made.intervals is not None
    laps = [
        {**lap, "moving_time": lap["moving_time"] - less} for lap in made.intervals["icu_intervals"]
    ]

    found = facts(replace(made, intervals={"icu_intervals": laps}), recording=a_swim_with_pauses())

    others = {BY_TIMER, BY_ELAPSED, BY_LENGTHS_TIMER, BY_LENGTHS_ELAPSED} - {way}
    assert differing(found) & EVERY_LAP_TIME == {lap_line(other) for other in others}
    assert found.apart[lap_line(way)] == {WITHIN: 3}


def test_a_lap_with_no_length_swum_has_no_time_by_its_lengths() -> None:
    recording = the_recording(swim())
    lengths = tuple(length for length in recording.lengths if length.lap != 2)

    found = facts(swim(), recording=replace(recording, lengths=lengths))

    assert {lap_line(BY_LENGTHS_TIMER), lap_line(BY_LENGTHS_ELAPSED)}.isdisjoint(found.agrees)
    assert lap_line(BY_TIMER) in found.agrees


# --- the elapsed time ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("said", "ways"),
    [
        (1000, {SESSION}),
        (600, {SAMPLES_ALONE}),
        (640, {TO_LAST_SAMPLE}),
        (1799, {OWN_ELAPSED}),
    ],
)
def test_each_way_to_count_the_elapsed_time_has_a_line_of_its_own(
    said: int, ways: set[str]
) -> None:
    recording = replace(
        the_recording(ride()),
        elapsed_seconds=1000,
        first_sample_after=40,
        channels={"time": [0.0, 300.0, 600.0]},
    )

    found = facts(ride().saying(elapsed_time=said), recording=recording)

    lines = {*EVERY_ELAPSED, OWN_ELAPSED}
    agreeing = {way if way == OWN_ELAPSED else elapsed_line(way) for way in ways}
    assert lines - differing(found) == agreeing
    assert set(found.apart) & lines == lines - agreeing


# --- which way a miss goes ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ours", "size"),
    [(950, SHORTER), (949, MUCH_SHORTER), (1050, LONGER), (1051, MUCH_LONGER), (1010, None)],
)
def test_a_miss_is_shorter_or_longer_by_a_little_or_by_more(ours: int, size: str | None) -> None:
    recording = replace(the_recording(ride()), timer_seconds=ours, elapsed_seconds=ours)

    found = facts(ride().saying(moving_time=1000, elapsed_time=1000), recording=recording)

    assert found.apart.get(moving_line(RUNNING)) == (None if size is None else {size: 1})
    # Ten seconds are within 1% and not within two seconds.
    assert found.apart[elapsed_line(SESSION)] == {size or LONGER: 1}


def test_the_laps_are_counted_one_by_one() -> None:
    made = swim()
    assert made.intervals is not None
    laps = made.intervals["icu_intervals"]
    # Work laps of 400, 180 and 185 seconds in the file.
    changed = [{**laps[0], "moving_time": 399}, laps[1], {**laps[2], "moving_time": 175}, laps[3]]
    changed.append({**laps[4], "moving_time": 200})

    found = facts(replace(made, intervals={"icu_intervals": changed}))

    assert found.apart[lap_line(BY_TIMER)] == {WITHIN: 1, LONGER: 1, MUCH_SHORTER: 1}
    assert found.apart[lap_line(ELAPSED_BY_ELAPSED)] == {WITHIN: 3}


def test_only_a_time_has_misses_of_a_size() -> None:
    found = facts(swim().saying(distance=1, elapsed_time=1, moving_time=1))

    assert set(found.apart) <= set(CANDIDATE_LINES) <= set(LINES)
    assert not any(line.startswith("load") for line in found.apart)
    assert DISTANCE in differing(found)


# --- the thresholds -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("made", "said", "fixed"),
    [
        (ride, {"icu_ftp": None}, ("FTP",)),
        (ride, {"icu_ftp": 0}, ("FTP",)),
        (ride, {"lthr": None}, ("heart rates",)),
        (ride, {"icu_resting_hr": None}, ("heart rates",)),
        # Three the formula refuses together.
        (ride, {"icu_resting_hr": 175}, ("heart rates",)),
        (run, {"threshold_pace": None}, ("threshold pace of a run",)),
        (run, {"threshold_pace": 0}, ("threshold pace of a run",)),
        (swim, {}, ("CSS", "heart rates")),
        (swim, {"threshold_pace": 1.13}, ("heart rates",)),
    ],
)
def test_a_fixed_threshold_stands_in_for_one_not_recorded(
    made: Callable[[], BothSides], said: dict[str, Any], fixed: tuple[str, ...]
) -> None:
    found = facts(made().saying(**said))

    assert found.fixed == fixed
    assert found.agrees[HEART_RATE_LOAD] is True
    assert found.agrees[load_line(RUNNING)] is True


def test_the_threshold_of_the_activity_is_the_one_the_loads_are_worked_out_on() -> None:
    # 2% of the watts apart is 4% of the load, which is within 2 points while the load is small
    # and not when it is large. At an FTP of 263 the load is about 40, at 100 about 280.
    apart = ride().with_stream("watts", times(1.02)(ride().stream("watts")))

    assert facts(apart).agrees[load_line(RUNNING)] is True
    assert facts(apart.saying(icu_ftp=100)).agrees[load_line(RUNNING)] is False


def test_a_heart_rate_load_agrees_only_by_both_weightings(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[float | None] = []

    def by_one_only(time_at: list[float], *, k: float | None, **rates: Any) -> float | None:
        # The file's side is the first asked by each weighting; one of them is far off.
        value = hr_load(time_at, k=k, **rates)
        calls.append(k)
        return value if value is None or calls.count(k) != 2 or k != 1.92 else value + 50

    monkeypatch.setattr("app.ingestion.fit_compare.hr_load", by_one_only)

    assert facts(ride()).agrees[HEART_RATE_LOAD] is False


# --- names --------------------------------------------------------------------------------------


def test_types_and_places_that_differ_are_named_from_intervals_to_the_file() -> None:
    found = facts(ride().saying(type="VirtualRide", trainer=True))

    assert found.types == ("VirtualRide", "Ride (cycling, road)")
    assert found.places == ("VirtualRide indoors", "Ride outdoors")


def test_a_type_that_is_no_plain_name_is_not_repeated() -> None:
    found = facts(ride().saying(type="A ride to Nowhere", trainer=True))

    assert found.types == ("not a plain name", "Ride (cycling, road)")
    assert found.places == ("not a plain name indoors", "Ride outdoors")


def test_a_sport_of_the_file_that_is_no_plain_name_is_not_repeated() -> None:
    recording = replace(the_recording(ride()), file_sport="to Nowhere", file_sub_sport="unknown")

    found = facts(ride().saying(type="Pilates"), recording=recording)

    assert found.types == ("Pilates", "Ride (not a plain name, unknown)")


def test_the_type_is_read_without_stray_characters() -> None:
    assert facts(ride().saying(type=" Ride\x00 ")).agrees[TYPE] is True


# --- one sport of a longer file -----------------------------------------------------------------


def test_an_activity_is_held_against_the_recording_that_starts_nearest() -> None:
    recordings = read_fit(fit_files.triathlon(), "Europe/Lisbon")
    assert [recording.sport for recording in recordings] == ["swim", "bike", "run"]

    for seconds, sport in ((-5, "swim"), (14, "bike"), (31, "run"), (4000, "run")):
        start = fit_files.after(seconds)
        record = Activity.model_validate({"id": "i1", "start_date": start.isoformat()})
        assert fit_compare.nearest(record, recordings).sport == sport

    # Without a start there is nothing to choose by.
    assert fit_compare.nearest(Activity(id="i1"), recordings).sport == "swim"


def test_a_start_with_no_zone_is_in_utc() -> None:
    assert facts(ride().saying(start_date="2026-05-10T06:30:00")).agrees[START] is True


def test_the_recording_of_these_tests_is_of_the_day_they_say() -> None:
    recording = the_recording(ride())
    assert recording.local_date == date(2026, 5, 10)
    assert timedelta(hours=2) == fit_files.WATCH_IS_AHEAD


# --- what a file is -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("data", "name"),
    [
        (fit_files.run(), "FIT"),
        (b"\x1f\x8b\x08 and more", "gzip"),
        (b"PK\x03\x04 and more", "ZIP"),
        (b"PK\x05\x06 and more", "ZIP"),
        (b"<?xml version='1.0'?>", "other"),
        (b"", "other"),
    ],
)
def test_a_file_is_told_by_its_first_bytes(data: bytes, name: str) -> None:
    assert fit_compare.format_of(data) == name


def test_facts_hold_no_value_of_the_athletes() -> None:
    said = repr(facts(ride().saying(type="Run", trainer=True, start_date=None)))

    for value in ("263", "171", "189", "47", "1800", "14400", "2026", "Nowhere", "i987654"):
        assert value not in said, value
