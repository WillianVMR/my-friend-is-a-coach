"""What the rule of the climbs finds on the athlete's outdoor rides and runs, as counts.

    docker compose exec backend python -m app.athlete.climbs_check

The rule (`app.adaptation.ascents`) rests on three numbers no source gives: how much of its
gain a climb may give back, how long it may go with no new high, and how flat an end is cut
off. The athlete runs this to see what the rule finds on their own roads before accepting
them. Real training is health data, so it prints counts only: never a date, a name, an id,
an altitude, or the length, gradient or time of one climb.

It prints which database it reads first, host and name, never a password. It opens a
read-only transaction and writes nothing.

The database it reads may be many migrations behind, so it relies only on columns that
every revision since 0006 has, and names each one: of `activity`, `id`, `athlete_id`,
`sport`, `indoor`, `deleted_at` and `is_canonical` (the last two are what
`Activity.counts` reads); of `activity_stream`, `activity_id`, `channel` and `data`.

It reads a recording as the activity's page does (`app.api.recording`): a channel that is
not as long as the time channel is as one not stored. A band holds its lower edge.
"""

import sys
import uuid
from dataclasses import dataclass, field
from typing import TextIO

from sqlalchemy import Engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.adaptation.ascents import DIP_SHARE, Ascent, ascents
from app.auth.accounts import owner_athlete_id
from app.db.models import Activity, ActivityStream
from app.db.session import create_db_engine
from app.ingestion.encoding import decode_samples
from app.settings import Settings, get_settings
from app.validation.violation import ON_THE_BOUND

SPORTS = {"bike": "Outdoor rides", "run": "Outdoor runs"}

# The bands of a climb's length, in metres, and of its gradient: from each edge to the next,
# and from the last. The first edges are the rule's own two least numbers.
LENGTH_EDGES = (500, 1000, 2000, 5000)
LENGTH_NAMES = ("500 m to 1 km", "1 to 2 km", "2 to 5 km", "5 km and over")
GRADIENT_EDGES = (0.03, 0.05, 0.08, 0.12)
GRADIENT_NAMES = ("3 to 5%", "5 to 8%", "8 to 12%", "12% and over")

# A climb steeper than this, or over sooner, looks like a fault of the altitude. Only to be
# counted: the rule reads neither, and no source gives them.
STEEP_GRADIENT = 0.25
SHORT_SECONDS = 60

# The shares of its gain a climb may give back that are compared, the rest as built.
DIP_SHARES = (0.1, 0.2, 0.3)

_CHANNELS = ("time", "distance", "altitude")


@dataclass
class SportCounts:
    looked_at: int = 0
    with_profile: int = 0
    with_climb: int = 0
    climbs: int = 0
    lengths: list[int] = field(default_factory=lambda: [0] * len(LENGTH_EDGES))
    gradients: list[int] = field(default_factory=lambda: [0] * len(GRADIENT_EDGES))
    steep: int = 0
    short: int = 0
    by_dip: dict[float, int] = field(default_factory=lambda: dict.fromkeys(DIP_SHARES, 0))


Report = dict[str, SportCounts]


def measure(session: Session, athlete_id: uuid.UUID | None) -> Report:
    """Count, over the athlete's outdoor rides and runs that count, what the report prints."""
    report = {sport: SportCounts() for sport in SPORTS}
    rows = session.execute(
        select(Activity.id, Activity.sport).where(
            Activity.athlete_id == athlete_id,
            Activity.counts,
            Activity.sport.in_(sorted(SPORTS)),
            Activity.indoor.is_not(True),
        )
    ).all()
    for activity_id, sport in rows:
        channels = _channels(session, activity_id)
        if channels.get("time"):
            _count(report[sport], channels)
    return report


def _count(counts: SportCounts, channels: dict[str, list[float]]) -> None:
    """Add one recording's climbs."""
    counts.looked_at += 1
    time = channels["time"]
    distance, altitude = channels.get("distance", []), channels.get("altitude", [])
    if not len(distance) == len(altitude) == len(time):
        return
    found = ascents(time, distance, altitude)
    if found is None:
        return
    counts.with_profile += 1
    counts.with_climb += bool(found)
    counts.climbs += len(found)
    for climb in found:
        _place(counts, climb)
    for share in DIP_SHARES:
        climbs = found if share == DIP_SHARE else ascents(time, distance, altitude, dip_share=share)
        counts.by_dip[share] += len(climbs or ())


def _place(counts: SportCounts, climb: Ascent) -> None:
    counts.lengths[_band(climb.length, LENGTH_EDGES)] += 1
    counts.gradients[_band(climb.gradient, GRADIENT_EDGES)] += 1
    counts.steep += climb.gradient > STEEP_GRADIENT + ON_THE_BOUND
    counts.short += climb.seconds < SHORT_SECONDS


def _band(value: float, edges: tuple[float, ...]) -> int:
    """The band a value is in: the last whose lower edge it reaches."""
    return max(sum(value >= edge - ON_THE_BOUND for edge in edges) - 1, 0)


def run_check(engine: Engine, *, out: TextIO) -> Report:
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


def print_report(report: Report, out: TextIO) -> None:
    for sport, counts in report.items():
        print(f"{SPORTS[sport]} that count and have a recording: {counts.looked_at}", file=out)
        print(f"  with a road and its altitude: {counts.with_profile}", file=out)
        print(f"  with at least one climb: {counts.with_climb}", file=out)
        print(f"  climbs: {counts.climbs}", file=out)
        print(f"    by length: {_bands(LENGTH_NAMES, counts.lengths)}", file=out)
        print(f"    by gradient: {_bands(GRADIENT_NAMES, counts.gradients)}", file=out)
        print(f"    steeper than {STEEP_GRADIENT:.0%}: {counts.steep}", file=out)
        print(f"    under a minute on the clock: {counts.short}", file=out)
        for share, climbs in counts.by_dip.items():
            built = " (as built)" if share == DIP_SHARE else ""
            print(
                f"  climbs with a dip of up to {share:.0%} of the gain{built}: {climbs}", file=out
            )


def _bands(names: tuple[str, ...], counts: list[int]) -> str:
    return ", ".join(f"{name}: {count}" for name, count in zip(names, counts, strict=True))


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


def _channels(session: Session, activity_id: uuid.UUID) -> dict[str, list[float]]:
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
