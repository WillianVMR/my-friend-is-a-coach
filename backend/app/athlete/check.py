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

from sqlalchemy import ColumnElement, Engine, and_, exists, func, or_, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION, POWER_CURVE
from app.athlete.fitness import ALL_SPORTS
from app.db.models import (
    Activity,
    ActivityCurve,
    ActivityFlag,
    Athlete,
    DailyLoad,
    WellnessDay,
)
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


@dataclass(frozen=True)
class RideComparison:
    """Our normalized power and load of one ride next to Intervals.icu's."""

    day: date
    name: str | None
    intervals_id: str
    normalized_watts: float
    intervals_normalized_watts: int
    load: float
    intervals_load: int

    @property
    def normalized_watts_difference(self) -> int:
        """Ours minus theirs, in whole watts.

        Intervals.icu gives whole watts, so ours is rounded the same way first.
        This is the difference that is judged, and the one to show.
        """
        return round(self.normalized_watts) - self.intervals_normalized_watts

    @property
    def normalized_watts_agrees(self) -> bool:
        return abs(self.normalized_watts_difference) <= NORMALIZED_POWER_WATTS

    @property
    def load_difference(self) -> float:
        return self.load - self.intervals_load

    @property
    def load_agrees(self) -> bool:
        return abs(self.load_difference) <= max(LOAD_POINTS, LOAD_SHARE * self.intervals_load)


@dataclass(frozen=True)
class CurveValue:
    """The best power at one duration: ours next to Intervals.icu's."""

    seconds: int
    ours: float
    theirs: int

    @property
    def difference(self) -> float:
        """Ours minus theirs."""
        return self.ours - self.theirs

    @property
    def agrees(self) -> bool:
        return abs(self.difference) <= CURVE_SHARE * self.theirs


@dataclass(frozen=True)
class RideCurves:
    """One ride's power curve next to Intervals.icu's, at the checked durations both have."""

    day: date
    name: str | None
    intervals_id: str
    values: tuple[CurveValue, ...]
    # Part of the ride's power is flagged (spec 7.4). In our curve that part
    # counts as no power and Intervals.icu keeps it, so the two differ on
    # purpose: the ride is shown and counted neither way.
    set_aside: bool = False


def ride_comparisons(session: Session) -> list[RideComparison]:
    """Every ride that counts and has both sides' normalized power and load, newest first."""
    return [
        RideComparison(
            day=day,
            name=name,
            intervals_id=intervals_id,
            normalized_watts=watts,
            intervals_normalized_watts=their_watts,
            load=load,
            intervals_load=their_load,
        )
        for day, name, intervals_id, watts, their_watts, load, their_load in session.execute(
            select(
                Activity.local_date,
                Activity.name,
                Activity.intervals_id,
                Activity.normalized_watts,
                Activity.intervals_weighted_watts,
                Activity.load,
                Activity.intervals_load,
            )
            .where(_compared())
            .order_by(Activity.start_time.desc(), Activity.id.desc())
        )
        # The query already leaves these out; said again for the type checker.
        if watts is not None
        and their_watts is not None
        and load is not None
        and their_load is not None
    ]


def compare_numbers(session: Session) -> tuple[Agreement, Agreement]:
    """How many rides agree on normalized power, and how many on load."""
    return count_agreeing_rides(ride_comparisons(session))


def count_agreeing_rides(rides: list[RideComparison]) -> tuple[Agreement, Agreement]:
    return (
        Agreement(len(rides), sum(ride.normalized_watts_agrees for ride in rides)),
        Agreement(len(rides), sum(ride.load_agrees for ride in rides)),
    )


def enough_rides_agree(load: Agreement) -> bool:
    """The row of spec 8.8 for load on rides with power: 95% of the rides."""
    return (load.share or 0) >= LOAD_RIDES_REQUIRED


def ride_curves(session: Session, theirs: schemas.ActivityPowerCurves) -> list[RideCurves]:
    """The curve of every ride both sides have, newest first.

    A ride has a value at a checked duration when our stored curve reaches it
    and Intervals.icu gave one for it. A ride with flagged power is among
    them, and says that it is set aside.
    """
    their_curves = {curve.id: curve for curve in theirs.curves}
    flagged_power = exists().where(
        ActivityFlag.activity_id == Activity.id, ActivityFlag.kind == "power_spike"
    )
    rides = []
    for day, name, intervals_id, durations, best_values, set_aside in session.execute(
        select(
            Activity.local_date,
            Activity.name,
            Activity.intervals_id,
            ActivityCurve.durations,
            ActivityCurve.best_values,
            flagged_power,
        )
        .join(ActivityCurve, ActivityCurve.activity_id == Activity.id)
        .where(_compared(), ActivityCurve.kind == POWER_CURVE)
        .order_by(Activity.start_time.desc(), Activity.id.desc())
    ):
        their_curve = their_curves.get(intervals_id)
        if their_curve is None:
            continue
        ours = dict(zip(durations, best_values, strict=True))
        rides.append(
            RideCurves(
                day=day,
                name=name,
                intervals_id=intervals_id,
                values=tuple(
                    CurveValue(seconds=duration, ours=ours[duration], theirs=watts)
                    for duration in CHECK_DURATIONS
                    if duration in ours
                    and (watts := _at(theirs, their_curve, duration)) is not None
                ),
                set_aside=set_aside,
            )
        )
    return rides


def not_set_aside(rides: list[RideCurves]) -> list[RideCurves]:
    """The rides whose curve is held against Intervals.icu's: those not set aside."""
    return [ride for ride in rides if not ride.set_aside]


def count_agreeing_curves(rides: list[RideCurves]) -> dict[int, Agreement]:
    """At each checked duration: how many rides have a value on both sides, and how many agree.

    A ride that is set aside is counted neither way.
    """
    by_ride = {}
    for duration in CHECK_DURATIONS:
        values = [
            value
            for ride in not_set_aside(rides)
            for value in ride.values
            if value.seconds == duration
        ]
        by_ride[duration] = Agreement(len(values), sum(value.agrees for value in values))
    return by_ride


def best_of_each_side(rides: list[RideCurves]) -> dict[int, CurveValue | None]:
    """Each side's best over all the rides, at each checked duration.

    The two bests need not come from the same ride. None where no ride has a
    value on both sides. A ride that is set aside gives neither side its best:
    Intervals.icu's would be the very spike that set it aside.
    """
    best: dict[int, CurveValue | None] = {}
    for duration in CHECK_DURATIONS:
        values = [
            value
            for ride in not_set_aside(rides)
            for value in ride.values
            if value.seconds == duration
        ]
        best[duration] = (
            CurveValue(
                seconds=duration,
                ours=max(value.ours for value in values),
                theirs=max(value.theirs for value in values),
            )
            if values
            else None
        )
    return best


def curve_is_met(best: dict[int, CurveValue | None]) -> bool:
    """The power curve row of spec 8.8: every best there is agrees, and there is one."""
    compared = [value for value in best.values() if value is not None]
    return bool(compared) and all(value.agrees for value in compared)


def compare_curves(
    session: Session, theirs: schemas.ActivityPowerCurves
) -> tuple[dict[int, Agreement], dict[int, bool | None]]:
    """The power curve at each checked duration: ride by ride, and the best over all rides.

    For the best, None means that neither side has a value at that duration.
    """
    rides = ride_curves(session, theirs)
    best = best_of_each_side(rides)
    return count_agreeing_curves(rides), {
        duration: value.agrees if value is not None else None for duration, value in best.items()
    }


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
    rides = ride_curves(session, curves)
    by_ride = count_agreeing_curves(rides)
    best_values = best_of_each_side(rides)
    best = {
        duration: value.agrees if value is not None else None
        for duration, value in best_values.items()
    }

    load_met = enough_rides_agree(load)
    curve_met = curve_is_met(best_values)
    print(f"Normalized power within {NORMALIZED_POWER_WATTS} W: {power}", file=out)
    print(
        f"Load within {LOAD_SHARE:.0%} or {LOAD_POINTS:.0f} points: {load}; "
        f"spec 8.8 asks for {LOAD_RIDES_REQUIRED:.0%}: {_met(load_met)}",
        file=out,
    )
    set_aside = len(rides) - len(not_set_aside(rides))
    print(f"Rides set aside from the power curve, with flagged power: {set_aside}", file=out)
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


def _met(met: bool) -> str:
    return "met" if met else "not met"


if __name__ == "__main__":
    raise SystemExit(main())
