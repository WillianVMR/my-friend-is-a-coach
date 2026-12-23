"""One activity as our reader has it from its file, held against Intervals.icu's (step G3).

Pure: a record, a recording, the streams and the intervals in, facts out. It asks nothing,
prints nothing and holds no number of the athlete's in what it answers: whether two numbers
agree, which side has what, and names of types. `app.ingestion.fit_check` asks, counts and
prints.

Only what both sides have is compared. The loads of both sides go through our own formulas,
on the same thresholds: one side takes the file's samples and times, the other Intervals.icu's.

Which rule Intervals.icu counts a moving, an elapsed or a lap's time by is not known. So every
rule that may be it is a candidate here, with a line of its own, and none is in the reader.
"""

import math
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from itertools import pairwise
from statistics import median
from typing import Literal

from app.athlete.check import load_within
from app.athlete.grade import DESCENTS, WINDOW_M, grade_factor
from app.athlete.heart import MAX_STEP_SECONDS, WEIGHTINGS, hr_load, time_at_heart_rate
from app.athlete.load import PACED, load_ftp, load_heart_rates, load_pace
from app.athlete.paced import run_load, swim_load
from app.athlete.power import load as power_load
from app.athlete.power import normalized_power, sampled_once_a_second
from app.ingestion import fit
from app.ingestion.check import plain_value
from app.ingestion.fit import Lap, Length, Recording
from app.ingestion.laps import lap_kind
from app.ingestion.schemas import Activity, ActivityInterval, ActivityIntervals, ActivityStream
from app.ingestion.sport import clean_text, is_pool_swim, sport_of
from app.ingestion.streams import CHANNELS

# --- when two numbers agree ----------------------------------------------------------------

SECONDS_WITHIN = 2
SHARE_WITHIN = 0.01
LAP_METRES_WITHIN = 1.0
LAP_SECONDS_WITHIN = 1.0

# How a time that does not agree misses: ours, or what a rule makes of Intervals.icu's own
# samples, against the time Intervals.icu says. The share only sorts the misses.
SMALL_MISS = 0.05
SHORTER = "shorter by up to 5%"
MUCH_SHORTER = "shorter by more than 5%"
LONGER = "longer by up to 5%"
MUCH_LONGER = "longer by more than 5%"
# A lap that agrees, since a swim's laps are counted one by one.
WITHIN = "within 1 second"
SIZES = (WITHIN, SHORTER, MUCH_SHORTER, LONGER, MUCH_LONGER)

# --- the time by speed ----------------------------------------------------------------------

# A channel's samples, NaN where one is missing, as the formulas take them.
type _Channels = dict[str, list[float]]

# Moving is this many metres a second or more, says the site's developer on its forum
# (2023-07-10). What it does with a gap between two samples is not said there.
MOVING_SPEED = 0.05


def _at_most_ten_seconds(step: float, usual: float) -> float:
    return min(step, MAX_STEP_SECONDS)


def _no_long_step(step: float, usual: float) -> float:
    return 0.0 if step > 2 * usual else step


# What a step between two samples counts for, given the recording's median step.
SPEED_RULES: dict[str, Callable[[float, float], float]] = {
    "the time at 0.05 m/s or more, a step at most 10 seconds": _at_most_ten_seconds,
    "the time at 0.05 m/s or more, long steps left out": _no_long_step,
}


def _time_by_speed(channels: _Channels, counts_for: Callable[[float, float], float]) -> int | None:
    """The seconds at a speed that is moving. A sample stands for the time to the next one, as in
    the heart-rate load; the last, for none."""
    if "time" not in channels or "speed" not in channels:
        return None
    samples = [
        (at, speed)
        for at, speed in zip(channels["time"], channels["speed"], strict=False)
        if math.isfinite(at)
    ]
    steps = [(after - at, speed) for (at, speed), (after, _) in pairwise(samples) if after > at]
    if not steps:
        return None
    usual = median(step for step, _ in steps)
    # Not a number is not fast enough.
    return round(math.fsum(counts_for(step, usual) for step, v in steps if v >= MOVING_SPEED))


def _of_a_recording(
    counts_for: Callable[[float, float], float],
) -> Callable[[Recording], int | None]:
    return lambda recording: _time_by_speed(_of_the_file(recording), counts_for)


def _total(parts: Iterable[float | None]) -> float | None:
    """The parts added up; None when one is missing, or none is there."""
    known: list[float] = []
    for part in parts:
        if part is None:
            return None
        known.append(part)
    return math.fsum(known) if known else None


def _whole(seconds: float | None) -> int | None:
    return None if seconds is None else round(seconds)


def _work(recording: Recording) -> list[Lap]:
    return [lap for lap in recording.laps if lap.kind == "work"]


def _swum(recording: Recording) -> list[Length]:
    return [length for length in recording.lengths if length.swum]


# --- what is compared, by the words it is printed in ----------------------------------------

START = "start within 2 seconds"
DAY = "local day"
SPORT = "sport"
TYPE = "type"
INDOORS = "indoors"
MEASURED_POWER = "measured power"
DISTANCE = "distance within 1%"

# A recording's times that may be Intervals.icu's moving time, in the order they are
# tried, each in the words it is printed in.
CANDIDATES: dict[str, Callable[[Recording], int | None]] = {
    "the watch's running time": lambda recording: recording.timer_seconds,
    "the watch's moving time": lambda recording: recording.device_moving_seconds,
    "the time the distance grew": lambda recording: recording.advancing_seconds,
    **{rule: _of_a_recording(counts_for) for rule, counts_for in SPEED_RULES.items()},
    "the lengths swum, their running time": lambda recording: _whole(
        _total(length.moving_seconds for length in _swum(recording))
    ),
    "the lengths swum, their elapsed time": lambda recording: _whole(
        _total(length.elapsed_seconds for length in _swum(recording))
    ),
    "the work laps, their running time": lambda recording: _whole(
        _total(lap.moving_seconds for lap in _work(recording))
    ),
    "the work laps, their elapsed time": lambda recording: _whole(
        _total(lap.elapsed_seconds for lap in _work(recording))
    ),
}


def _last_sample(recording: Recording) -> float | None:
    """When the last sample came, from the first."""
    times = recording.channels.get("time")
    return times[-1] if times else None


# The same for its elapsed time.
ELAPSED_TIMES: dict[str, Callable[[Recording], float | None]] = {
    "the session's": lambda recording: recording.elapsed_seconds,
    "first to last sample": _last_sample,
    "session start to last sample": lambda recording: _total(
        (recording.first_sample_after, _last_sample(recording))
    ),
}

# The times of a pool swim's work laps, each in the words it is printed in: ours of a lap and
# of its lengths swum, and Intervals.icu's.
LAP_TIMES: dict[
    str,
    tuple[Callable[[Lap, list[Length]], float | None], Callable[[ActivityInterval], float | None]],
] = {
    "moving times within 1 second, the lap's running time": (
        lambda lap, lengths: lap.moving_seconds,
        lambda lap: lap.moving_time,
    ),
    "moving times within 1 second, the lap's elapsed time": (
        lambda lap, lengths: lap.elapsed_seconds,
        lambda lap: lap.moving_time,
    ),
    "moving times within 1 second, its swum lengths' running time": (
        lambda lap, lengths: _total(length.moving_seconds for length in lengths),
        lambda lap: lap.moving_time,
    ),
    "moving times within 1 second, its swum lengths' elapsed time": (
        lambda lap, lengths: _total(length.elapsed_seconds for length in lengths),
        lambda lap: lap.moving_time,
    ),
    "elapsed times within 1 second, the lap's elapsed time": (
        lambda lap, lengths: lap.elapsed_seconds,
        lambda lap: lap.elapsed_time,
    ),
}

SAMPLES = "number of samples within 1%"
CADENCE_DOUBLED = "mean cadence within 1%, the file's doubled"
CADENCE_HALVED = "mean cadence within 1%, the file's halved"
HEART_RATE_LOAD = "load from heart rate, by both weightings"
LAPS = "a pool swim's number of laps"
WORK_LAPS = "a pool swim's number of work laps"
WORK_METRES = "its work laps' distances within 1 m"
OWN_ELAPSED = "Intervals.icu's elapsed time within 2 seconds, its own last sample"

# Every channel but the time, whose mean says nothing.
MEASURED_CHANNELS = tuple(channel for channel in CHANNELS.values() if channel != "time")


def moving_line(candidate: str) -> str:
    return f"moving time within 2 seconds or 1%, {candidate}"


def own_line(rule: str) -> str:
    """Intervals.icu's moving time against its own samples: whether the rule is right, whatever
    our samples say."""
    return f"Intervals.icu's moving time within 2 seconds or 1%, its own samples, {rule}"


def elapsed_line(candidate: str) -> str:
    return f"elapsed time within 2 seconds, {candidate}"


def lap_line(candidate: str) -> str:
    return f"its work laps' {candidate}"


def mean_line(channel: str) -> str:
    return f"mean {channel} within 1%"


def load_line(candidate: str) -> str:
    return f"load from power or pace, {candidate}"


LINES = (
    *(START, DAY, SPORT, TYPE, INDOORS, MEASURED_POWER, DISTANCE),
    *(elapsed_line(candidate) for candidate in ELAPSED_TIMES),
    OWN_ELAPSED,
    *(moving_line(candidate) for candidate in CANDIDATES),
    *(own_line(rule) for rule in SPEED_RULES),
    SAMPLES,
    *(mean_line(channel) for channel in MEASURED_CHANNELS),
    *(CADENCE_DOUBLED, CADENCE_HALVED),
    *(load_line(candidate) for candidate in CANDIDATES),
    HEART_RATE_LOAD,
    *(LAPS, WORK_LAPS, WORK_METRES),
    *(lap_line(candidate) for candidate in LAP_TIMES),
)

# The lines of one way to count a time among several.
CANDIDATE_LINES = frozenset(
    {
        *(elapsed_line(candidate) for candidate in ELAPSED_TIMES),
        OWN_ELAPSED,
        *(moving_line(candidate) for candidate in CANDIDATES),
        *(own_line(rule) for rule in SPEED_RULES),
        *(load_line(candidate) for candidate in CANDIDATES),
        *(lap_line(candidate) for candidate in LAP_TIMES),
    }
)

# --- thresholds for an activity Intervals.icu recorded none on -------------------------------

# Made up, nobody's: both sides use the same ones, so they only set the scale of the two loads
# that are compared.
FIXED_FTP = 200  # watts
FIXED_PACES = {"run": 300.0, "swim": 120.0}  # seconds per km, and per 100 m
FIXED_LTHR, FIXED_MAX_HR, FIXED_REST = 160.0, 185.0, 50.0

# The kinds of threshold a load may have been worked out on a fixed one of.
FTP = "FTP"
HEART_RATES = "heart rates"
_PACE_KINDS = {"run": "threshold pace of a run", "swim": "CSS"}
FIXED_KINDS = (FTP, *_PACE_KINDS.values(), HEART_RATES)


@dataclass(frozen=True)
class Facts:
    """What one activity says: nothing in it is a value of the athlete's."""

    # By a line of `LINES`: whether the two sides agree. A line that could not be compared
    # is not in it.
    agrees: Mapping[str, bool]
    # By a line of a time that does not agree: which of `SIZES` the miss is. By a line of a
    # swim's laps: how many of them are of each, those that agree among them.
    apart: Mapping[str, Counter[str]]
    # The candidates for the moving time the recording has.
    candidates: tuple[str, ...]
    # The channels one side has and the other has not; empty when no streams were read.
    streams_only: tuple[str, ...]
    file_only: tuple[str, ...]
    # Intervals.icu's name and the file's, where they differ. The file's type comes with the
    # file's own words for the sport and the sub-sport.
    types: tuple[str, str] | None
    places: tuple[str, str] | None
    # The kinds of threshold a load that was compared took from the fixed ones.
    fixed: tuple[str, ...]


def format_of(data: bytes) -> Literal["FIT", "gzip", "ZIP", "other"]:
    """What a file is, by its first bytes, as `fit.unpacked` tells it."""
    if data.startswith(fit._GZIP):
        return "gzip"
    if data.startswith(fit._ZIP):
        return "ZIP"
    return "FIT" if fit._is_fit(data) else "other"


def type_by_intervals(record: Activity) -> str:
    """Intervals.icu's type, cleaned as the sync cleans a text; empty without one."""
    return clean_text(record.type) or ""


def sport_by_intervals(record: Activity) -> str:
    """bike, run, swim or other, by Intervals.icu's type of the activity."""
    return sport_of(type_by_intervals(record))


def nearest(record: Activity, recordings: Sequence[Recording]) -> Recording:
    """The recording that starts nearest to the activity: one sport of a longer file."""
    start = _start(record)
    if start is None:
        return recordings[0]
    return min(recordings, key=lambda recording: abs(recording.start - start))


def compare(
    record: Activity,
    recording: Recording,
    streams: Sequence[ActivityStream] | None,
    intervals: ActivityIntervals | None,
) -> Facts:
    """What the two sides agree on. `streams` and `intervals` are None when they were not read."""
    type_ = type_by_intervals(record)
    sport = sport_of(type_)
    ours = _of_the_file(recording)
    theirs = {} if streams is None else _of_intervals(streams)
    seconds = {candidate: read(recording) for candidate, read in CANDIDATES.items()}

    apart: dict[str, Counter[str]] = {}

    def hold(line: str, ours: float | None, theirs: float | None, *, or_a_share: bool) -> None:
        """One time against Intervals.icu's, when both are there."""
        if ours is None or theirs is None:
            return
        near = abs(ours - theirs) <= SECONDS_WITHIN
        agrees[line] = near or (or_a_share and _within_share(ours, theirs))
        if not agrees[line]:
            apart[line] = Counter([_size(ours, theirs)])

    agrees = {
        SPORT: recording.sport == sport,
        TYPE: recording.type == type_,
        INDOORS: recording.indoor == bool(record.trainer),
        MEASURED_POWER: recording.measured_power == bool(record.device_watts),
    }
    start = _start(record)
    if start is not None:
        agrees[START] = abs((recording.start - start).total_seconds()) <= SECONDS_WITHIN
    if record.start_date_local is not None:
        agrees[DAY] = recording.local_date == record.start_date_local.date()
    if recording.distance_m is not None and record.distance is not None:
        agrees[DISTANCE] = _within_share(recording.distance_m, record.distance)
    for way, elapsed in ELAPSED_TIMES.items():
        hold(elapsed_line(way), elapsed(recording), record.elapsed_time, or_a_share=False)
    last = next((at for at in reversed(theirs.get("time", [])) if math.isfinite(at)), None)
    hold(OWN_ELAPSED, last, record.elapsed_time, or_a_share=False)
    for candidate, moving in seconds.items():
        hold(moving_line(candidate), moving, record.moving_time, or_a_share=True)
    for rule, counts_for in SPEED_RULES.items():
        by_rule = _time_by_speed(theirs, counts_for)
        hold(own_line(rule), by_rule, record.moving_time, or_a_share=True)

    agrees |= _channels_agree(ours, theirs)
    loads, a_fixed_threshold = _loads_agree(
        record, recording, seconds, ours, theirs, streams_read=streams is not None
    )
    from_heart_rate, fixed_heart_rates = _heart_rate_loads_agree(record, ours, theirs)
    agrees |= loads | from_heart_rate
    if intervals is not None and is_pool_swim(type_):
        laps, laps_apart = _laps_agree(recording, intervals.icu_intervals)
        agrees |= laps
        apart |= laps_apart

    both = streams is not None
    return Facts(
        agrees=agrees,
        apart=apart,
        candidates=tuple(name for name, moving in seconds.items() if moving is not None),
        streams_only=tuple(c for c in CHANNELS.values() if both and c in theirs and c not in ours),
        file_only=tuple(c for c in CHANNELS.values() if both and c in ours and c not in theirs),
        types=None if agrees[TYPE] else (plain_value(type_), _type_in_the_file(recording)),
        places=(
            None
            if agrees[INDOORS]
            else (_place(type_, bool(record.trainer)), _place(recording.type, recording.indoor))
        ),
        fixed=tuple(kind for kind in (a_fixed_threshold, fixed_heart_rates) if kind is not None),
    )


def _start(record: Activity) -> datetime | None:
    """When the activity started. Intervals.icu gives it in UTC."""
    start = record.start_date
    return start.replace(tzinfo=UTC) if start is not None and start.tzinfo is None else start


def _place(type_: str, indoor: bool) -> str:
    return f"{plain_value(type_)} {'indoors' if indoor else 'outdoors'}"


def _type_in_the_file(recording: Recording) -> str:
    sport, sub_sport = plain_value(recording.file_sport), plain_value(recording.file_sub_sport)
    return f"{plain_value(recording.type)} ({sport}, {sub_sport})"


def _size(ours: float, theirs: float) -> str:
    small = abs(ours - theirs) <= SMALL_MISS * abs(theirs)
    if ours < theirs:
        return SHORTER if small else MUCH_SHORTER
    return LONGER if small else MUCH_LONGER


def _within_share(ours: float, theirs: float) -> bool:
    """Within 1% of theirs; of a zero, only another zero."""
    return abs(ours - theirs) <= SHARE_WITHIN * abs(theirs)


# --- the samples ---------------------------------------------------------------------------


def _of_the_file(recording: Recording) -> _Channels:
    return {name: _with_nan(samples) for name, samples in recording.channels.items()}


def _of_intervals(streams: Sequence[ActivityStream]) -> _Channels:
    """By our names. A channel with no value at all is none, as the reader has it."""
    return {
        CHANNELS[stream.type]: _with_nan(stream.data)
        for stream in streams
        if stream.type in CHANNELS
        and stream.data is not None
        and any(sample is not None for sample in stream.data)
    }


def _with_nan(samples: Sequence[float | None]) -> list[float]:
    return [math.nan if sample is None else float(sample) for sample in samples]


def _channels_agree(ours: _Channels, theirs: _Channels) -> dict[str, bool]:
    agrees: dict[str, bool] = {}
    if "time" in ours and "time" in theirs:
        agrees[SAMPLES] = _within_share(len(ours["time"]), len(theirs["time"]))
    for channel in MEASURED_CHANNELS:
        our_mean, their_mean = _mean(ours.get(channel, [])), _mean(theirs.get(channel, []))
        if our_mean is None or their_mean is None:
            continue
        agrees[mean_line(channel)] = _within_share(our_mean, their_mean)
        if channel == "cadence":
            agrees[CADENCE_DOUBLED] = _within_share(our_mean * 2, their_mean)
            agrees[CADENCE_HALVED] = _within_share(our_mean / 2, their_mean)
    return agrees


def _mean(samples: Sequence[float]) -> float | None:
    known = [sample for sample in samples if math.isfinite(sample)]
    return math.fsum(known) / len(known) if known else None


# --- the loads -----------------------------------------------------------------------------


def _loads_agree(
    record: Activity,
    recording: Recording,
    seconds: Mapping[str, int | None],
    ours: _Channels,
    theirs: _Channels,
    *,
    streams_read: bool,
) -> tuple[dict[str, bool], str | None]:
    """A ride's load from power, or a run's or a swim's from pace, for each candidate.

    With them the kind of threshold, when they were worked out on a fixed one.
    """
    sport = sport_by_intervals(record)
    day = _day(record)
    our_load: Callable[[int | None], float | None]
    their_load: float | None
    if sport == "bike" and record.device_watts:
        held = load_ftp([], day, intervals=record.ftp)
        ftp, kind = (FIXED_FTP, FTP) if held is None else (held.ftp, None)
        our_watts, their_watts = _normalized_power(ours), _normalized_power(theirs)
        their_load = power_load(record.moving_time, their_watts, ftp)

        def our_load(moving: int | None) -> float | None:
            return power_load(moving, our_watts, ftp)

    elif sport in PACED:
        pace = load_pace(sport, [], day, intervals=record.threshold_pace)
        threshold, kind = (
            (FIXED_PACES[sport], _PACE_KINDS[sport]) if pace is None else (pace.pace, None)
        )
        formula = run_load if sport == "run" else swim_load
        our_metres, their_metres = recording.distance_m, record.distance
        if sport == "run":
            if not streams_read and not record.trainer:
                # Without Intervals.icu's altitude its side would have no hills and ours would.
                return {}, None
            our_metres = _on_the_flat(our_metres, ours, indoor=recording.indoor)
            their_metres = _on_the_flat(their_metres, theirs, indoor=bool(record.trainer))
        their_load = formula(record.moving_time, their_metres, threshold)

        def our_load(moving: int | None) -> float | None:
            return formula(moving, our_metres, threshold)

    else:
        return {}, None

    agrees: dict[str, bool] = {}
    for candidate, moving in seconds.items():
        our_own = our_load(moving)
        if our_own is not None and their_load is not None:
            agrees[load_line(candidate)] = load_within(our_own, their_load)
    return agrees, kind if agrees else None


def _day(record: Activity) -> date:
    """The activity's day, which the choice of a threshold asks for. No threshold of the
    athlete's is given to it here, so any day answers the same."""
    return date.min if record.start_date_local is None else record.start_date_local.date()


def _normalized_power(channels: _Channels) -> float | None:
    """None where a sample is not a second, which the formula counts on."""
    if "power" not in channels or not sampled_once_a_second(channels.get("time", [])):
        return None
    return normalized_power(channels["power"])


def _on_the_flat(metres: float | None, channels: _Channels, *, indoor: bool) -> float | None:
    """A run's distance times its grade factor, where it is outdoors and has one."""
    if metres is None or indoor:
        return metres
    if not all(channel in channels for channel in ("time", "distance", "altitude")):
        return metres
    factor = grade_factor(
        channels["time"],
        channels["distance"],
        channels["altitude"],
        descents=DESCENTS,
        window_m=WINDOW_M,
    )
    return metres if factor is None else metres * factor


def _heart_rate_loads_agree(
    record: Activity, ours: _Channels, theirs: _Channels
) -> tuple[dict[str, bool], str | None]:
    """The load from heart rate, which reads no moving time. Agrees only by both weightings:
    which one is the athlete's is not known here."""
    our_time, their_time = _time_at(ours), _time_at(theirs)
    if our_time is None or their_time is None:
        return {}, None
    held = load_heart_rates(
        [],
        [],
        _day(record),
        intervals_lthr=record.lthr,
        intervals_max_hr=record.max_hr,
        rest=record.resting_hr,
    )
    lthr, max_hr, rest = (
        (FIXED_LTHR, FIXED_MAX_HR, FIXED_REST)
        if held is None
        else (held.lthr, held.max_hr, held.rest)
    )
    if hr_load([], lthr=lthr, max_hr=max_hr, rest=rest, k=WEIGHTINGS[0]) is None:
        # The formula refuses the three together, such as a resting heart rate above LTHR.
        lthr, max_hr, rest = FIXED_LTHR, FIXED_MAX_HR, FIXED_REST
        held = None
    both = []
    for k in WEIGHTINGS:
        our_load = hr_load(our_time, lthr=lthr, max_hr=max_hr, rest=rest, k=k)
        their_load = hr_load(their_time, lthr=lthr, max_hr=max_hr, rest=rest, k=k)
        if our_load is None or their_load is None:
            return {}, None
        both.append(load_within(our_load, their_load))
    return {HEART_RATE_LOAD: all(both)}, HEART_RATES if held is None else None


def _time_at(channels: _Channels) -> list[float] | None:
    if "time" not in channels or "heart_rate" not in channels:
        return None
    return time_at_heart_rate(channels["time"], channels["heart_rate"], channels.get("distance"))


# --- a pool swim's laps ----------------------------------------------------------------------


def _laps_agree(
    recording: Recording, theirs: Sequence[ActivityInterval]
) -> tuple[dict[str, bool], dict[str, Counter[str]]]:
    """Nothing to compare when neither side has a lap, or a work lap has no distance or time.

    With what agrees, how many work laps miss by how much, by each way to time them.
    """
    ours = recording.laps
    if not ours and not theirs:
        return {}, {}
    our_work = _work(recording)
    their_work = [lap for lap in theirs if lap_kind(lap.type) == "work"]
    agrees = {LAPS: len(ours) == len(theirs), WORK_LAPS: len(our_work) == len(their_work)}
    if not agrees[WORK_LAPS]:
        return agrees, {}
    metres = _all_within(
        [lap.distance_m for lap in our_work],
        [lap.distance for lap in their_work],
        LAP_METRES_WITHIN,
    )
    if metres is not None:
        agrees[WORK_METRES] = metres
    swum: dict[int | None, list[Length]] = {}
    for length in _swum(recording):
        swum.setdefault(length.lap, []).append(length)
    lengths = [swum.get(place, []) for place, lap in enumerate(ours) if lap.kind == "work"]
    apart: dict[str, Counter[str]] = {}
    for way, (time_of, said) in LAP_TIMES.items():
        times = [time_of(lap, its) for lap, its in zip(our_work, lengths, strict=True)]
        pairs = _pairs(times, [said(lap) for lap in their_work])
        if pairs is not None:
            sizes = Counter(
                WITHIN if abs(own - their_own) <= LAP_SECONDS_WITHIN else _size(own, their_own)
                for own, their_own in pairs
            )
            apart[lap_line(way)] = sizes
            agrees[lap_line(way)] = set(sizes) == {WITHIN}
    return agrees, apart


def _all_within(
    ours: Sequence[float | None], theirs: Sequence[float | None], within: float
) -> bool | None:
    """Whether each agrees with the one in its place; None when one is missing, or none is there."""
    pairs = _pairs(ours, theirs)
    if pairs is None:
        return None
    return all(abs(our_own - their_own) <= within for our_own, their_own in pairs)


def _pairs(
    ours: Sequence[float | None], theirs: Sequence[float | None]
) -> list[tuple[float, float]] | None:
    """Each with the one in its place; None when one is missing, or none is there."""
    pairs = [
        (our_own, their_own)
        for our_own, their_own in zip(ours, theirs, strict=True)
        if our_own is not None and their_own is not None
    ]
    return pairs if pairs and len(pairs) == len(ours) else None
