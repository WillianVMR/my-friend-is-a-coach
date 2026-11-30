"""Our numbers next to Intervals.icu's (spec 8.8).

    docker compose exec backend python -m app.athlete.check

Stage 1 is accepted only when our numbers match Intervals.icu's. Real rides
are health data and cannot be committed, so this comparison does not live in a
test fixture. It runs against a database, and it reports agreement as counts
only: how many rides are within tolerance, never a watt or a load. The tests of
the formulas themselves use made-up rides (`tests/athlete`).

It first prints which database it reads. It makes one read-only call to
Intervals.icu, for the power curves, and writes nothing anywhere.
"""

import sys
from dataclasses import dataclass
from datetime import date
from typing import TextIO

from sqlalchemy import ColumnElement, Engine, and_, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.athlete.compute import POWER_CURVE
from app.db.models import Activity, ActivityCurve, Athlete
from app.db.session import create_db_engine
from app.ingestion import schemas
from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.settings import Settings, get_settings

# The tolerances of spec 8.8.
NORMALIZED_POWER_WATTS = 1
LOAD_SHARE = 0.03
LOAD_POINTS = 2.0
LOAD_RIDES_REQUIRED = 0.95
CURVE_SHARE = 0.01

# The durations at which the power curve is compared, and how they are named.
CHECK_DURATIONS = {5: "5 s", 60: "1 min", 300: "5 min", 1200: "20 min", 3600: "60 min"}


@dataclass(frozen=True)
class Agreement:
    compared: int
    agreeing: int

    @property
    def share(self) -> float | None:
        return self.agreeing / self.compared if self.compared else None

    def __str__(self) -> str:
        if not self.compared:
            return "nothing to compare"
        return f"{self.agreeing} of {self.compared} ({100 * self.agreeing // self.compared}%)"


def compare_numbers(session: Session) -> tuple[Agreement, Agreement]:
    """Normalized power and load of every ride that counts and has both sides' numbers."""
    rides = [
        (watts, their_watts, load, their_load)
        for watts, their_watts, load, their_load in session.execute(
            select(
                Activity.normalized_watts,
                Activity.intervals_weighted_watts,
                Activity.load,
                Activity.intervals_load,
            ).where(_compared())
        )
        # The query already leaves these out; said again for the type checker.
        if watts is not None
        and their_watts is not None
        and load is not None
        and their_load is not None
    ]
    power = sum(
        # Intervals.icu gives whole watts, so ours is rounded the same way first.
        abs(round(watts) - their_watts) <= NORMALIZED_POWER_WATTS
        for watts, their_watts, _, _ in rides
    )
    load_agreeing = sum(
        abs(load - their_load) <= max(LOAD_POINTS, LOAD_SHARE * their_load)
        for _, _, load, their_load in rides
    )
    return Agreement(len(rides), power), Agreement(len(rides), load_agreeing)


def compare_curves(
    session: Session, theirs: schemas.ActivityPowerCurves
) -> tuple[dict[int, Agreement], dict[int, bool | None]]:
    """The power curve at each checked duration: ride by ride, and the best over all rides.

    For the best, None means that neither side has a value at that duration.
    """
    ours = {
        intervals_id: dict(zip(durations, best_values, strict=True))
        for intervals_id, durations, best_values in session.execute(
            select(Activity.intervals_id, ActivityCurve.durations, ActivityCurve.best_values)
            .join(ActivityCurve, ActivityCurve.activity_id == Activity.id)
            .where(_compared(), ActivityCurve.kind == POWER_CURVE)
        )
    }
    by_ride: dict[int, Agreement] = {}
    best: dict[int, bool | None] = {}
    for duration in CHECK_DURATIONS:
        pairs = [
            (ours[curve.id][duration], watts)
            for curve in theirs.curves
            if curve.id in ours
            and duration in ours[curve.id]
            and (watts := _at(theirs, curve, duration)) is not None
        ]
        by_ride[duration] = Agreement(
            len(pairs), sum(_curves_agree(mine, watts) for mine, watts in pairs)
        )
        best[duration] = (
            _curves_agree(max(mine for mine, _ in pairs), max(watts for _, watts in pairs))
            if pairs
            else None
        )
    return by_ride, best


def run_check(engine: Engine, client: IntervalsClient, *, today: date, out: TextIO) -> bool:
    """Print the comparison. True when the tolerances of spec 8.8 for rides are met."""
    with Session(engine) as session:
        power, load = compare_numbers(session)
        print(f"Rides with our numbers and Intervals.icu's: {power.compared}", file=out)
        if not power.compared:
            print("Nothing to compare yet.", file=out)
            return False
        first_day, intervals_athlete_id = session.execute(
            select(Activity.local_date, Athlete.intervals_athlete_id)
            .join(Athlete, Athlete.id == Activity.athlete_id)
            .where(_compared())
            .order_by(Activity.local_date)
            .limit(1)
        ).one()
        curves = client.list_activity_power_curves(
            # Stored by the first sync; asked for only if it somehow is not there.
            intervals_athlete_id or client.get_athlete().id,
            oldest=first_day,
            newest=today,
            secs=list(CHECK_DURATIONS),
        )
        by_ride, best = compare_curves(session, curves)

    load_met = (load.share or 0) >= LOAD_RIDES_REQUIRED
    curve_met = any(best.values()) and all(agrees is not False for agrees in best.values())
    print(f"Normalized power within {NORMALIZED_POWER_WATTS} W: {power}", file=out)
    print(
        f"Load within {LOAD_SHARE:.0%} or {LOAD_POINTS:.0f} points: {load}; "
        f"spec 8.8 asks for {LOAD_RIDES_REQUIRED:.0%}: {_met(load_met)}",
        file=out,
    )
    print(f"Power curve, rides within {CURVE_SHARE:.0%} at each duration:", file=out)
    for duration, name in CHECK_DURATIONS.items():
        print(f"  {name}: {by_ride[duration]}", file=out)
    verdicts = ", ".join(
        f"{name} {'-' if best[duration] is None else 'yes' if best[duration] else 'no'}"
        for duration, name in CHECK_DURATIONS.items()
    )
    print(
        f"Best power over all rides within {CURVE_SHARE:.0%}: {verdicts}; "
        f"spec 8.8: {_met(curve_met)}",
        file=out,
    )
    return load_met and curve_met


def main(*, settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    # Host and database name only: the URL also holds a password.
    target = make_url(settings.database_url.get_secret_value())
    print(f"Database: {target.database} on {target.host}", flush=True)

    engine = create_db_engine(settings)
    try:
        with IntervalsClient.from_settings(settings) as client:
            met = run_check(engine, client, today=date.today(), out=sys.stdout)
    except IntervalsError as error:
        print(f"Check stopped: {error}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0 if met else 1


def _compared() -> ColumnElement[bool]:
    """Rides that count and carry both our numbers and Intervals.icu's."""
    return and_(
        Activity.counts,
        Activity.normalized_watts.is_not(None),
        Activity.load.is_not(None),
        Activity.intervals_weighted_watts.is_not(None),
        Activity.intervals_load.is_not(None),
    )


def _at(
    curves: schemas.ActivityPowerCurves, curve: schemas.ActivityPowerCurve, duration: int
) -> int | None:
    """Intervals.icu's value for one ride at one duration, if it gave one."""
    if duration not in curves.secs:
        return None
    index = curves.secs.index(duration)
    return curve.watts[index] if index < len(curve.watts) else None


def _curves_agree(ours: float, theirs: float) -> bool:
    return abs(ours - theirs) <= CURVE_SHARE * theirs


def _met(met: bool) -> str:
    return "met" if met else "not met"


if __name__ == "__main__":
    raise SystemExit(main())
