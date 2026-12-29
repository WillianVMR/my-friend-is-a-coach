"""How the limits of a steady ride's decoupling fall on real rides, as counts (spec 8).

    docker compose exec backend python -m app.athlete.decoupling_check

The measurement behind the limits of `app.athlete.decoupling`: how many rides on the trainer
are measured, why the others are not, how many each limit changed alone would let through,
and how far ours lies from Intervals.icu's own value. Real training is health data, so it
prints counts only: never a date, a name, an id, a watt, a heart rate, or the decoupling of
one ride. It prints no median either, so there is none of too few rides.

It prints which database it reads first, host and name, never a password. It opens a
read-only transaction and writes nothing.

The database it reads may be many migrations behind, so it relies only on columns that every
revision since 0006 has, and names each one: of `activity`, `id`, `athlete_id`, `sport`,
`indoor`, `measured_power`, `raw`, `deleted_at` and `is_canonical` (the last two are what
`Activity.counts` reads); of `activity_stream`, `activity_id`, `channel` and `data`. The
table of the flags is younger than that, so the gaps and the heart-rate dropouts are found
here from the stored streams, by the stream checks' own functions (`app.athlete.quality`).
The distance is read for the gaps alone.

Intervals.icu's value is read from the stored payload (`raw`), under `decoupling` and only
where it is a JSON number. The name was a guess until the command's first run, which found it
on nearly every record; the command still says how many hold it. It is taken as a percent,
above zero where the heart rate rose against the power.

A ride has streams when its time channel holds a sample and its power channel is as long.
Ours is held against theirs twice: under the default limits, and over the whole recording
with no limit at all, no warm-up left out and no flag looked at. A difference on the edge of a
band is in the nearer one.

The whole recording was the first guess at how theirs is made, and the first run did not bear
it out, which is what parts 5 and 6 are for. Intervals.icu may leave out a warm-up and a
cool-down of its own, so ours is held against theirs over the recording less each pair of a
grid of lengths, and then less the two lengths each record names for itself, where it names
them. Those are read from `raw` as theirs is, under `icu_warmup_time` and
`icu_cooldown_time`. Both names were guesses until the second run, which found them on every
record; the command says how many records hold both, and no value of either.

The second run did not bear that out either: with the same seconds left out the two numbers are
still apart. With no other limit most of the rides held together are not steady by ours, and
there a small difference of method moves the number by points. So part 7 holds ours against
theirs on the rides that are steady by the default limits, with the two lengths each record
names in place of our own warm-up and cool-down.
"""

import sys
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from itertools import pairwise
from math import inf
from typing import TextIO

from sqlalchemy import ColumnElement, Engine, Float, and_, case, cast, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.athlete.decoupling import DEFAULTS, Limits, NotMeasured, Steady, assess
from app.athlete.quality import HEART_RATE_FLOOR, gaps, heart_rate_dropouts
from app.auth.accounts import owner_athlete_id
from app.db.models import Activity, ActivityStream
from app.db.session import create_db_engine
from app.ingestion.encoding import decode_samples
from app.settings import Settings, get_settings

# Where Intervals.icu's own value is in the stored record. The name was a guess until the
# command's first run, which found it on nearly every record.
THEIRS = "decoupling"

# Where the seconds Intervals.icu left out of one activity may be in the stored record: its
# warm-up and its cool-down. Both names were guesses until the command's second run, which found
# them on every record.
THEIR_WARM_UP = "icu_warmup_time"
THEIR_COOL_DOWN = "icu_cooldown_time"

# The whole recording, with nothing asked of it.
NO_LIMITS = Limits(
    warm_up_seconds=0,
    kept_seconds_min=0,
    missing_share_max=1.0,
    halves_apart_max=inf,
    variability_max=inf,
)

# The recording less a warm-up and a cool-down, by their minutes, in the order printed.
GRID: dict[tuple[int, int], Limits] = {
    (warm_up, cool_down): replace(
        NO_LIMITS, warm_up_seconds=60 * warm_up, cool_down_seconds=60 * cool_down
    )
    for warm_up in (0, 5, 10, 15, 20)
    for cool_down in (0, 5, 10)
}

# Each limit changed alone, the others at their defaults: its name, and each value in words.
VARIANTS: dict[str, dict[str, Limits]] = {
    "the warm-up left out": {
        f"{minutes} min": replace(DEFAULTS, warm_up_seconds=60 * minutes)
        for minutes in (0, 5, 10, 15, 20)
    },
    "the least time kept": {
        f"{minutes} min": replace(DEFAULTS, kept_seconds_min=60 * minutes)
        for minutes in (30, 40, 60)
    },
    "how far apart the halves' power may be": {
        f"{percent}%": replace(DEFAULTS, halves_apart_max=percent / 100) for percent in (3, 5, 10)
    },
    "the highest variability": {
        f"{highest:.2f}": replace(DEFAULTS, variability_max=highest)
        for highest in (1.03, 1.05, 1.10)
    },
}

# What a ride with streams comes to under the default limits, in the order it is printed.
OUTCOMES = {
    "measured": "measured",
    "holes": "holes",
    "too_short": "too short",
    "not_steady": "not steady",
    "no_heart_rate": "no heart rate",
}

# The bands of a difference, in points whatever its sign. Each holds its upper edge.
BAND_EDGES = (1, 2, 5)
BAND_NAMES = (
    f"within {BAND_EDGES[0]} point",
    *(f"over {a} to {b}" for a, b in pairwise(BAND_EDGES)),
    f"over {BAND_EDGES[-1]}",
)

_CHANNELS = ("time", "power", "heart_rate", "distance")

Channels = dict[str, list[float]]


@dataclass
class Against:
    """Ours held against Intervals.icu's: counts, and no value of either."""

    compared: int = 0
    bands: Counter[int] = field(default_factory=Counter)
    opposite: int = 0

    def add(self, ours: float, theirs: float) -> None:
        self.compared += 1
        # Rounded so that a difference on an edge on paper is on it here too.
        apart = round(abs(ours - theirs), 9)
        self.bands[sum(apart > edge for edge in BAND_EDGES)] += 1
        # Zero has no sign, so it is opposite to nothing.
        self.opposite += ours < 0 < theirs or theirs < 0 < ours

    def within(self, points: int) -> int:
        """How many are no further apart than one of the bands' edges."""
        return sum(self.bands[n] for n in range(BAND_EDGES.index(points) + 1))


@dataclass
class DecouplingReport:
    rides: int = 0
    with_streams: int = 0
    # Of all the rides, streams or not.
    with_theirs: int = 0
    outcomes: Counter[str] = field(default_factory=Counter)
    # How many are measured, by the limit changed and its value.
    measured_with: dict[str, Counter[str]] = field(
        default_factory=lambda: {limit: Counter() for limit in VARIANTS}
    )
    under_defaults: Against = field(default_factory=Against)
    whole_recording: Against = field(default_factory=Against)
    # By the minutes of warm-up and of cool-down left out.
    on_the_grid: dict[tuple[int, int], Against] = field(
        default_factory=lambda: {lengths: Against() for lengths in GRID}
    )
    # Whose record names both lengths, of all the rides, streams or not.
    with_lengths: int = 0
    over_lengths: Against = field(default_factory=Against)
    # Whose record names both and whose recording can be assessed; how many of those are steady
    # by the default limits over those lengths; and ours against theirs on the steady ones.
    steady_asked: int = 0
    steady_measured: int = 0
    steady_over_lengths: Against = field(default_factory=Against)


def measure(session: Session, athlete_id: uuid.UUID | None) -> DecouplingReport:
    """Count, over the athlete's rides on the trainer with measured power, what is printed."""
    report = DecouplingReport()
    rows = session.execute(
        select(
            Activity.id,
            _a_json_number(THEIRS),
            _a_json_number(THEIR_WARM_UP),
            _a_json_number(THEIR_COOL_DOWN),
        ).where(
            and_(
                Activity.athlete_id == athlete_id,
                Activity.counts,
                Activity.sport == "bike",
                Activity.indoor.is_(True),
                Activity.measured_power.is_(True),
            )
        )
    ).all()
    for activity_id, theirs, warm_up, cool_down in rows:
        named = lengths_named(warm_up, cool_down)
        report.rides += 1
        report.with_theirs += theirs is not None
        report.with_lengths += named is not None
        _count(report, _channels(session, activity_id), theirs, named)
    return report


def lengths_named(warm_up: float | None, cool_down: float | None) -> Limits | None:
    """The recording less the seconds a record names, each rounded to the nearest second, or
    None unless it names both and neither is negative."""
    if warm_up is None or cool_down is None or warm_up < 0 or cool_down < 0:
        return None
    return replace(NO_LIMITS, warm_up_seconds=round(warm_up), cool_down_seconds=round(cool_down))


def _count(
    report: DecouplingReport, channels: Channels, theirs: float | None, named: Limits | None
) -> None:
    """One ride added to the report."""
    time, power = channels.get("time"), channels.get("power")
    if not time or power is None or len(power) != len(time):
        return
    report.with_streams += 1
    heart_rate = channels.get("heart_rate")
    if (
        heart_rate is None
        or len(heart_rate) != len(time)
        or not any(beats >= HEART_RATE_FLOOR for beats in heart_rate)
    ):
        report.outcomes["no_heart_rate"] += 1
        return
    flagged = _flagged(time, heart_rate, channels.get("distance"))

    found = assess(time, power, heart_rate, flagged=flagged)
    report.outcomes[found.case if isinstance(found, NotMeasured) else "measured"] += 1
    for limit, values in VARIANTS.items():
        for value, limits in values.items():
            changed = assess(time, power, heart_rate, flagged=flagged, limits=limits)
            report.measured_with[limit][value] += isinstance(changed, Steady)
    if named is not None:
        limits = replace(
            DEFAULTS,
            warm_up_seconds=named.warm_up_seconds,
            cool_down_seconds=named.cool_down_seconds,
        )
        steady = assess(time, power, heart_rate, flagged=flagged, limits=limits)
        report.steady_asked += 1
        if isinstance(steady, Steady):
            report.steady_measured += 1
            if theirs is not None:
                report.steady_over_lengths.add(steady.decoupling_percent, theirs)
    if theirs is None:
        return
    if isinstance(found, Steady):
        report.under_defaults.add(found.decoupling_percent, theirs)
    unlimited = [
        (NO_LIMITS, report.whole_recording),
        *((limits, report.on_the_grid[lengths]) for lengths, limits in GRID.items()),
    ]
    if named is not None:
        unlimited.append((named, report.over_lengths))
    for limits, against in unlimited:
        ours = assess(time, power, heart_rate, limits=limits)
        if isinstance(ours, Steady):
            against.add(ours.decoupling_percent, theirs)


def _flagged(
    time: Sequence[float], heart_rate: Sequence[float], distance: Sequence[float] | None
) -> list[tuple[float, float]]:
    """The gaps and the heart-rate dropouts of one recording, as the pass flags them."""
    flags = heart_rate_dropouts(time, heart_rate)
    if distance is not None and len(distance) == len(time):
        flags += gaps(time, distance)
    return [(flag.start, flag.end) for flag in flags]


def run_check(engine: Engine, *, out: TextIO) -> DecouplingReport:
    """Measure the owner's athlete inside a read-only transaction, print the report, and write
    nothing."""
    with Session(engine) as session:
        session.execute(text("set transaction read only"))
        try:
            report = measure(session, owner_athlete_id(session))
        finally:
            session.rollback()
    print_report(report, out)
    return report


def print_report(report: DecouplingReport, out: TextIO) -> None:
    """The report as plain text, each line readable without the code."""

    def say(line: str) -> None:
        print(line, file=out)

    say("1. The rides on the trainer with measured power that count.")
    say(f"  Rides: {report.rides}")
    say(f"  Of those, with a time and a power stream: {report.with_streams}")
    say(f"  Of those rides, whose record holds {THEIRS} as a number: {report.with_theirs}")

    say("2. The rides with streams under the default limits, each under the first that applies.")
    say(
        "  "
        + ", ".join(f"{name}: {report.outcomes[outcome]}" for outcome, name in OUTCOMES.items())
    )

    say("3. How many are measured with one limit changed and the others at their defaults.")
    for limit, counts in report.measured_with.items():
        values = ", ".join(f"{value}: {counts[value]}" for value in VARIANTS[limit])
        say(f"  By {limit}: {values}")

    say("4. Ours against Intervals.icu's, in points whatever the sign of the difference.")
    _say_against(out, "Under the default limits", report.under_defaults)
    _say_against(out, "Over the whole recording, with no limit", report.whole_recording)

    say(
        "5. Ours over the recording with a warm-up and a cool-down left out and no other limit, "
        "against Intervals.icu's: rides compared, and how many within 1 point and within 2."
    )
    for (warm_up, cool_down), against in report.on_the_grid.items():
        say(
            f"  warm-up {warm_up} min, cool-down {cool_down} min: compared {against.compared}; "
            f"within 1 point: {against.within(1)}; within 2: {against.within(2)}"
        )

    say(
        f"6. With the warm-up and the cool-down each record names ({THEIR_WARM_UP}, "
        f"{THEIR_COOL_DOWN}): rides whose record holds both as numbers: "
        f"{report.with_lengths}. Ours over those lengths, with no other limit, against "
        "Intervals.icu's:"
    )
    _say_against(out, "Over the lengths each record names", report.over_lengths)

    say(
        "7. Ours on the rides that are steady by our own limits, the default ones, with the "
        "warm-up and the cool-down each record names in place of ours, against Intervals.icu's:"
    )
    say(
        "  Rides asked, those with a time, a power and a heart-rate stream whose record names both "
        f"lengths: {report.steady_asked}; measured: {report.steady_measured}"
    )
    _say_against(
        out,
        "On the steady rides, over the lengths each record names",
        report.steady_over_lengths,
    )
    say("Finished: every line above was printed, and nothing was written to the database.")


def _say_against(out: TextIO, way: str, against: Against) -> None:
    bands = ", ".join(f"{name}: {against.bands[n]}" for n, name in enumerate(BAND_NAMES))
    print(
        f"  {way}, rides compared: {against.compared}; {bands}; "
        f"of opposite signs: {against.opposite}",
        file=out,
    )


def main(*, settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    # Host and database name only: the URL also holds a password.
    target = make_url(settings.database_url.get_secret_value())
    print(f"Database: {target.database} on {target.host}", flush=True)
    engine = create_db_engine(settings)
    try:
        run_check(engine, out=sys.stdout)
    finally:
        engine.dispose()
    return 0


def _a_json_number(name: str) -> ColumnElement[float | None]:
    """A field of the stored payload as a number, or null where it is no JSON number."""
    return case(
        (func.jsonb_typeof(Activity.raw[name]) == "number", cast(Activity.raw[name].astext, Float)),
        else_=None,
    )


def _channels(session: Session, activity_id: uuid.UUID) -> Channels:
    return {
        channel: decode_samples(data)
        for channel, data in session.execute(
            select(ActivityStream.channel, ActivityStream.data).where(
                ActivityStream.activity_id == activity_id,
                ActivityStream.channel.in_(_CHANNELS),
            )
        )
    }


if __name__ == "__main__":
    sys.exit(main())
