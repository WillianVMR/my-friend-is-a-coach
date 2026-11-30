"""Our numbers next to Intervals.icu's (spec 8.8).

    docker compose exec backend python -m app.athlete.check

Stage 1 is accepted only when our numbers match Intervals.icu's. Real rides
are health data and cannot be committed, so this comparison does not live in a
test fixture. It runs against a database, and it reports agreement as counts
only: how many rides are within tolerance, never a watt or a load. The tests of
the formulas themselves use made-up rides (`tests/athlete`).

It first prints which database it reads. It makes one read-only call to
Intervals.icu, for the power curves, and writes nothing anywhere. Fitness and
fatigue are compared with the daily values the sync already stored.
"""

import sys
from dataclasses import dataclass
from datetime import date, timedelta
from typing import TextIO

from sqlalchemy import ColumnElement, Engine, and_, func, or_, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION, POWER_CURVE
from app.athlete.fitness import ALL_SPORTS
from app.db.models import Activity, ActivityCurve, Athlete, DailyLoad, WellnessDay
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
DAILY_POINTS = 1.0
WARM_UP_DAYS = 90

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


@dataclass(frozen=True)
class DayComparison:
    """Our fitness and fatigue of one day next to Intervals.icu's."""

    day: date
    # Both series start from nothing, so the first days say little. They are
    # shown and not counted (spec 8.8).
    in_warm_up: bool
    fitness: float
    intervals_fitness: float
    fatigue: float
    intervals_fatigue: float

    @property
    def fitness_difference(self) -> float:
        """Ours minus theirs."""
        return self.fitness - self.intervals_fitness

    @property
    def fatigue_difference(self) -> float:
        return self.fatigue - self.intervals_fatigue

    @property
    def fitness_agrees(self) -> bool:
        return abs(self.fitness_difference) <= DAILY_POINTS

    @property
    def fatigue_agrees(self) -> bool:
        return abs(self.fatigue_difference) <= DAILY_POINTS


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


def day_comparisons(session: Session) -> list[DayComparison]:
    """Fitness and fatigue of all sports together next to Intervals.icu's, oldest day first.

    Days for which Intervals.icu gave no value are left out. The first
    WARM_UP_DAYS days of the series are marked: spec 8.8 does not count them.
    """
    first_day = session.scalars(
        select(func.min(DailyLoad.local_date)).where(DailyLoad.sport == ALL_SPORTS)
    ).one()
    if first_day is None:
        return []
    compared_from = first_day + timedelta(days=WARM_UP_DAYS)
    return [
        DayComparison(
            day=day,
            in_warm_up=day < compared_from,
            fitness=fitness,
            intervals_fitness=their_fitness,
            fatigue=fatigue,
            intervals_fatigue=their_fatigue,
        )
        for day, fitness, their_fitness, fatigue, their_fatigue in session.execute(
            select(
                DailyLoad.local_date,
                DailyLoad.fitness,
                WellnessDay.intervals_fitness,
                DailyLoad.fatigue,
                WellnessDay.intervals_fatigue,
            )
            .join(
                WellnessDay,
                and_(
                    WellnessDay.athlete_id == DailyLoad.athlete_id,
                    WellnessDay.local_date == DailyLoad.local_date,
                ),
            )
            .where(DailyLoad.sport == ALL_SPORTS)
            .order_by(DailyLoad.local_date)
        )
        if their_fitness is not None and their_fatigue is not None
    ]


def compare_days(session: Session) -> tuple[Agreement, Agreement]:
    """How many days agree on fitness and on fatigue, after the warm-up."""
    return count_agreeing_days(day_comparisons(session))


def count_agreeing_days(days: list[DayComparison]) -> tuple[Agreement, Agreement]:
    compared = [day for day in days if not day.in_warm_up]
    return (
        Agreement(len(compared), sum(day.fitness_agrees for day in compared)),
        Agreement(len(compared), sum(day.fatigue_agrees for day in compared)),
    )


def every_day_agrees(agreement: Agreement) -> bool:
    """The fitness and fatigue row of spec 8.8: every day, and at least one."""
    return agreement.compared > 0 and agreement.agreeing == agreement.compared


def count_load_sources(session: Session) -> tuple[int, int]:
    """Of the activities that count and bring a load: how many bring ours, and how many there are.

    The rest of the load behind the daily series is Intervals.icu's own (spec 8.9).
    """
    ours, either = session.execute(
        select(
            func.count().filter(
                Activity.load.is_not(None), Activity.model_version == MODEL_VERSION
            ),
            func.count(),
        ).where(
            Activity.counts, or_(Activity.load.is_not(None), Activity.intervals_load.is_not(None))
        )
    ).one()
    return ours, either


def run_check(engine: Engine, client: IntervalsClient, *, today: date, out: TextIO) -> bool:
    """Print the comparison. True when every tolerance of spec 8.8 that is built is met."""
    with Session(engine) as session:
        rides_met = _check_rides(session, client, today, out)
        days_met = _check_days(session, out)
    return rides_met and days_met


def _check_days(session: Session, out: TextIO) -> bool:
    ours, either = count_load_sources(session)
    print(f"Activities whose load is our own: {ours} of {either}", file=out)

    met = True
    for name, agreement in zip(("Fitness", "Fatigue"), compare_days(session), strict=True):
        this_met = every_day_agrees(agreement)
        print(
            f"{name} within {DAILY_POINTS} after {WARM_UP_DAYS} days: {agreement}; "
            f"spec 8.8: {_met(this_met)}",
            file=out,
        )
        met = met and this_met
    return met


def _check_rides(session: Session, client: IntervalsClient, today: date, out: TextIO) -> bool:
    power, load = compare_numbers(session)
    print(f"Rides with our numbers and Intervals.icu's: {power.compared}", file=out)
    if not power.compared:
        print("No ride to compare yet.", file=out)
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
