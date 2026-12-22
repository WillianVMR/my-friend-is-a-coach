"""Rebuilding the stored daily series from the activities that count (spec 8.6 and 8.9)."""

import math
import threading
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.athlete import compute
from app.athlete.daily import DailyResult, rebuild_daily_load
from app.db.locks import wait_for_lock
from app.db.models import Activity, Athlete, DailyLoad
from tests.accounts import whose

pytestmark = pytest.mark.db

# Noon on 22 November in São Paulo.
NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)
FITNESS_STEP = 1 - math.exp(-1 / 42)
FATIGUE_STEP = 1 - math.exp(-1 / 7)


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
    return athlete


def add(
    engine: Engine,
    athlete: Athlete,
    day: int,
    *,
    theirs: int | None = 100,
    ours: float | None = None,
    sport: str = "bike",
    type: str = "VirtualRide",
    **values: Any,
) -> str:
    """An activity on a day of November 2026, with Intervals.icu's load and maybe ours."""
    name = f"i{uuid.uuid4().hex[:8]}"
    with Session(engine) as session, session.begin():
        session.add(
            Activity(
                athlete_id=athlete.id,
                intervals_id=name,
                sport=sport,
                type=type,
                start_time=datetime(2026, 11, day, 10, 0, tzinfo=UTC),
                local_date=date(2026, 11, day),
                raw={},
                intervals_load=theirs,
                load=ours,
                # A load of ours counts only when the current formulas made it.
                model_version=compute.MODEL_VERSION if ours is not None else None,
                **values,
            )
        )
    return name


def rows(engine: Engine, sport: str = "all") -> dict[date, DailyLoad]:
    with Session(engine) as session:
        return {
            row.local_date: row
            for row in session.scalars(select(DailyLoad).where(DailyLoad.sport == sport))
        }


def november(day: int) -> date:
    return date(2026, 11, day)


# --- what the series is built from ------------------------------------------------------------


def test_the_series_runs_from_the_first_activity_to_today(engine: Engine, athlete: Athlete) -> None:
    add(engine, athlete, 20)

    result = rebuild_daily_load(engine, whose(engine), now=NOW)

    # Three days, for all sports together and for the bike.
    assert result == DailyResult(days=3, written=6)
    combined = rows(engine)
    assert list(combined) == [november(20), november(21), november(22)]
    assert combined[november(20)].load == 100
    assert combined[november(20)].fitness == pytest.approx(100 * FITNESS_STEP)
    assert combined[november(20)].fatigue == pytest.approx(100 * FATIGUE_STEP)
    assert combined[november(21)].load == 0
    assert combined[november(22)].form == pytest.approx(
        combined[november(22)].fitness - combined[november(22)].fatigue
    )
    assert rows(engine, "bike")[november(20)].load == 100


def test_our_load_is_used_where_we_have_one_and_intervals_load_otherwise(
    engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, 22, theirs=62, ours=64.0)
    add(engine, athlete, 22, theirs=30, sport="swim", type="Swim")

    rebuild_daily_load(engine, whose(engine), now=NOW)

    assert rows(engine)[november(22)].load == pytest.approx(94.0)
    assert rows(engine, "bike")[november(22)].load == pytest.approx(64.0)
    assert rows(engine, "swim")[november(22)].load == pytest.approx(30.0)


def test_a_swim_on_intervals_icus_css_brings_intervals_icus_load(
    engine: Engine, athlete: Athlete
) -> None:
    # Our load on Intervals.icu's CSS is stored and compared, never counted
    # (the athlete's decision of 2026-12-07).
    add(
        engine,
        athlete,
        22,
        theirs=30,
        sport="swim",
        type="Swim",
        ours=72.9,
        load_pace=80.0,
        load_pace_source="intervals",
    )

    rebuild_daily_load(engine, whose(engine), now=NOW)

    assert rows(engine, "swim")[november(22)].load == pytest.approx(30.0)


def test_a_swim_on_the_athletes_css_brings_ours(engine: Engine, athlete: Athlete) -> None:
    # Stored as ours on the athlete's own CSS, held on the swim's day.
    add(
        engine,
        athlete,
        22,
        theirs=30,
        sport="swim",
        type="Swim",
        ours=72.9,
        load_pace=100.0,
        load_pace_source="ours",
    )

    rebuild_daily_load(engine, whose(engine), now=NOW)

    assert rows(engine, "swim")[november(22)].load == pytest.approx(72.9)
    assert rows(engine)[november(22)].load == pytest.approx(72.9)


def test_a_load_of_ours_from_older_formulas_is_not_used(engine: Engine, athlete: Athlete) -> None:
    add(engine, athlete, 22, theirs=62, ours=64.0)
    with engine.begin() as connection:
        # Due again: the number that is still there came from something older.
        connection.execute(update(Activity).values(model_version=None))

    rebuild_daily_load(engine, whose(engine), now=NOW)

    assert rows(engine)[november(22)].load == 62


def test_activities_that_do_not_count_are_left_out(engine: Engine, athlete: Athlete) -> None:
    add(engine, athlete, 22, theirs=50)
    add(engine, athlete, 22, theirs=70, deleted_at=NOW)
    add(engine, athlete, 22, theirs=90, is_canonical=False, dedup_group_id=uuid.uuid7())

    rebuild_daily_load(engine, whose(engine), now=NOW)

    assert rows(engine)[november(22)].load == 50


def test_an_activity_with_no_load_from_either_side_is_left_out(
    engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, 20, theirs=None)

    assert rebuild_daily_load(engine, whose(engine), now=NOW) == DailyResult()
    assert rows(engine) == {}


def test_weight_training_is_stored_as_load_that_does_not_count_toward_fitness(
    engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, 22, theirs=80)
    add(engine, athlete, 22, theirs=30, sport="other", type="WeightTraining")

    rebuild_daily_load(engine, whose(engine), now=NOW)

    day = rows(engine)[november(22)]
    assert (day.load, day.fitness_load) == (110, 80)
    assert day.fitness == pytest.approx(80 * FITNESS_STEP)
    assert day.fatigue == pytest.approx(110 * FATIGUE_STEP)


def test_today_is_the_day_on_the_athletes_calendar(engine: Engine, athlete: Athlete) -> None:
    add(engine, athlete, 21)

    # 01:30 UTC on the 23rd is still 22:30 on the 22nd in São Paulo.
    rebuild_daily_load(engine, whose(engine), now=datetime(2026, 11, 23, 1, 30, tzinfo=UTC))

    assert list(rows(engine)) == [november(21), november(22)]


def test_each_athlete_has_their_own_series(engine: Engine, athlete: Athlete) -> None:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        other = Athlete(name="Someone Else", timezone="Europe/Lisbon")
        session.add(other)
    add(engine, athlete, 22, theirs=100)
    add(engine, other, 21, theirs=40)

    first = rebuild_daily_load(engine, athlete.id, now=NOW)

    # One athlete's rebuild leaves the other's series alone.
    assert list(rows(engine)) == [november(22)]

    second = rebuild_daily_load(engine, other.id, now=NOW)

    with Session(engine) as session:
        loads = {
            (row.athlete_id, row.local_date): row.load
            for row in session.scalars(select(DailyLoad).where(DailyLoad.sport == "all"))
        }
    assert loads == {
        (athlete.id, november(22)): 100,
        (other.id, november(21)): 40,
        (other.id, november(22)): 0,
    }
    assert (first.days, second.days) == (1, 2)


# --- rebuilt again and again --------------------------------------------------------------------


def test_a_second_rebuild_writes_nothing(engine: Engine, athlete: Athlete) -> None:
    add(engine, athlete, 20)
    rebuild_daily_load(engine, whose(engine), now=NOW)
    before = {day: row.updated_at for day, row in rows(engine).items()}

    result = rebuild_daily_load(engine, whose(engine), now=NOW + timedelta(hours=3))

    assert result == DailyResult(days=3, written=0)
    assert {day: row.updated_at for day, row in rows(engine).items()} == before


def test_a_new_day_is_added_without_touching_the_days_before(
    engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, 20)
    rebuild_daily_load(engine, whose(engine), now=NOW)
    before = {day: row.updated_at for day, row in rows(engine).items()}

    result = rebuild_daily_load(engine, whose(engine), now=NOW + timedelta(days=1))

    assert result == DailyResult(days=4, written=2)  # the 23rd, combined and bike
    after = rows(engine)
    assert list(after) == [november(20), november(21), november(22), november(23)]
    assert {day: after[day].updated_at for day in before} == before


def test_a_changed_load_rewrites_its_day_and_the_days_after_it_only(
    engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, 18)
    changed = add(engine, athlete, 20)
    rebuild_daily_load(engine, whose(engine), now=NOW)
    before = {day: row.updated_at for day, row in rows(engine).items()}

    with engine.begin() as connection:
        connection.execute(
            update(Activity).where(Activity.intervals_id == changed).values(intervals_load=140)
        )
    result = rebuild_daily_load(engine, whose(engine), now=NOW)

    after = rows(engine)
    assert after[november(20)].load == 140
    rewritten = {day for day in after if after[day].updated_at != before[day]}
    assert rewritten == {november(20), november(21), november(22)}
    assert result == DailyResult(days=5, written=6)  # three days, combined and bike


def test_a_sport_whose_last_activity_is_gone_loses_its_series(
    engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, 21)
    swim = add(engine, athlete, 22, theirs=30, sport="swim", type="Swim")
    rebuild_daily_load(engine, whose(engine), now=NOW)
    assert len(rows(engine, "swim")) == 2

    with engine.begin() as connection:
        connection.execute(
            update(Activity).where(Activity.intervals_id == swim).values(deleted_at=NOW)
        )
    rebuild_daily_load(engine, whose(engine), now=NOW)

    assert rows(engine, "swim") == {}
    assert rows(engine)[november(22)].load == 0


def test_with_no_activity_left_the_series_is_removed(engine: Engine, athlete: Athlete) -> None:
    add(engine, athlete, 21)
    rebuild_daily_load(engine, whose(engine), now=NOW)

    with engine.begin() as connection:
        connection.execute(update(Activity).values(deleted_at=NOW))
    result = rebuild_daily_load(engine, whose(engine), now=NOW)

    assert result == DailyResult(days=0, written=4)
    assert rows(engine) == {}


def test_a_rebuild_already_running_elsewhere_is_left_to_finish(
    engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, 21)
    with engine.connect() as other:
        wait_for_lock(other, "athlete-daily", whose(engine))

        result = rebuild_daily_load(engine, whose(engine), now=NOW)

    # It does the same work from the same activities: nothing to add here.
    assert result == DailyResult()
    assert rows(engine) == {}


def test_a_rebuild_told_to_wait_waits_for_one_running_and_then_reads_what_it_left(
    engine: Engine, athlete: Athlete
) -> None:
    # As after a confirmed FTP: the one running may have read the loads before
    # they were rewritten, so this one has to come after it, not skip.
    changed = add(engine, athlete, 21, theirs=100)
    answers: list[DailyResult] = []
    waiting = threading.Thread(
        target=lambda: answers.append(rebuild_daily_load(engine, whose(engine), now=NOW, wait=True))
    )

    with engine.connect() as other:
        with other.begin():
            wait_for_lock(other, "athlete-daily", whose(engine))
            waiting.start()
            waiting.join(timeout=1.0)
            assert waiting.is_alive()
            # Rewritten, and committed with the lock released, while the
            # waiting rebuild has read nothing yet.
            other.execute(
                update(Activity).where(Activity.intervals_id == changed).values(intervals_load=140)
            )
        waiting.join(timeout=10.0)

    assert not waiting.is_alive()
    # Two days, the 21st and the 22nd, for all sports together and for the bike.
    assert answers == [DailyResult(days=2, written=4)]
    assert rows(engine)[november(21)].load == 140
