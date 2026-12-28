"""The plan stored: its inputs read from the tables, generated, stored and read back.

Every row here is made up: the athlete, the thresholds, the windows, the
events, the loads, the plans. The athlete is the reference cyclist of
`tests.planner.reference` (spec 11.3) unless a test says otherwise, on the
Polarized file, in the time zone of São Paulo, three hours behind UTC all
year.
"""

import dataclasses
import math
import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, event, func, insert, select
from sqlalchemy.orm import Session

from app.athlete.availability import WEEKDAYS, Weekday, Window, to_stored
from app.athlete.inputs import Refused
from app.athlete.preferences import Preferences
from app.athlete.week import week_of
from app.db.models import (
    Athlete,
    AvailabilityOverride,
    AvailabilityWindow,
    DailyLoad,
    Goal,
    Plan,
    PlanChange,
    PlanningSetting,
    PlanPhase,
    PlanWeek,
    SyncState,
    Threshold,
)
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.commands import (
    Command,
    DeleteSession,
    LockSession,
    MoveSession,
    SkipSession,
    UnlockSession,
)
from app.editing.store import apply_change, preview_change
from app.editing.stored import violation_to_json
from app.methodology.loader import Installed, LoadedMethodology
from app.methodology.schema import Sport
from app.planner.brief import KeyChoice, WeekBrief
from app.planner.model import PlannedSession, PlannedWeek, Snapshot
from app.planner.plan import (
    Before,
    BriefBy,
    BriefRefusal,
    Event,
    MadePlan,
    PlanInputs,
    brief_reading,
    make_plan,
    title_of,
)
from app.planner.store import (
    ALREADY_BEGUN,
    ALREADY_PLANNED,
    HOLDS_LOCKED,
    NOT_THE_WEEK,
    BriefRefused,
    GenerateReading,
    PlannedTotal,
    PlannedZones,
    fatigue_before,
    fatigue_by_sport,
    fitness_before,
    fitness_by_sport,
    generate,
    generated_week,
    generated_weeks,
    last_sync_day,
    loads_by_sport,
    newest_plan,
    newest_plan_of_week,
    own_split,
    planned_loads,
    planned_mondays,
    planned_totals,
    planned_zones,
    series_last_day,
    session_values,
    sessions_to_publish,
    warnings_of,
    what_generate_reads,
)
from app.planner.stored import brief_filled, parameters, snapshot_to_json, steps_to_json
from app.planner.zones import TimeInZones
from app.validation.week import WeekContext, validate_week
from tests.planner import reference
from tests.planner.hr_ceilings import CEILINGED_ID
from tests.planner.hr_ceilings import ceilinged as hr_ceilinged_file
from tests.planner.plans import session as a_session_value
from tests.strategies import shipped_threshold_tests
from tests.validation.weeks import methodology as made_up_methodology

pytestmark = pytest.mark.db

SAO_PAULO = "America/Sao_Paulo"
POLARIZED = "polarized_80_20"
INSTALLED = Installed([reference.polarized()])

# Mondays of 2027: 4, 11, 18 and 25 January.
JAN_4 = date(2027, 1, 4)
THIS_MONDAY = date(2027, 1, 11)
MONDAY = date(2027, 1, 18)
NEXT_MONDAY = date(2027, 1, 25)

# Wednesday 13 January 2027, 12:00 in São Paulo: Generate makes the week of the 18th.
NOW = datetime(2027, 1, 13, 15, 0, tzinfo=UTC)
TODAY = date(2027, 1, 13)
SYNCED_AT = datetime(2027, 1, 13, 10, 0, tzinfo=UTC)

THRESHOLDS_FROM = date(2026, 12, 1)
EVENT_NAME = "A made-up race"
EVENT_DAY = reference.EVENT_DAY  # Sunday 28 March 2027

# A made-up SHA-256 in hex, for plans stored by hand.
HASH = "0123456789abcdef" * 4


# --- rows ---------------------------------------------------------------------------------


def an_athlete(session: Session) -> Athlete:
    athlete = Athlete(name="Test Athlete", timezone=SAO_PAULO)
    session.add(athlete)
    session.flush()
    return athlete


def a_threshold(
    session: Session,
    athlete: Athlete,
    kind: str,
    value: float,
    valid_from: date,
    *,
    sport: str = "bike",
) -> None:
    session.add(
        Threshold(
            athlete_id=athlete.id,
            sport=sport,
            kind=kind,
            value=value,
            source="manual",
            valid_from=valid_from,
            confirmed_at=datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
        )
    )
    session.flush()


def the_template(
    session: Session,
    athlete: Athlete,
    template: dict[Weekday, tuple[Window, ...]] = reference.TEMPLATE,
) -> None:
    for weekday, windows in template.items():
        for one in windows:
            session.add(
                AvailabilityWindow(
                    athlete_id=athlete.id,
                    weekday=weekday,
                    start_time=one.start,
                    end_time=one.end,
                    sports=None if one.sports is None else list(one.sports),
                )
            )
    session.flush()


def the_settings(
    session: Session,
    athlete: Athlete,
    *,
    methodology_id: str = POLARIZED,
    preferences: Preferences = reference.PREFERENCES,
) -> None:
    session.add(
        PlanningSetting(
            athlete_id=athlete.id,
            max_sessions_per_day=reference.LIMITS.max_sessions_per_day,
            weekly_minutes_max=reference.LIMITS.weekly_minutes_max,
            long_ride_day=preferences.long_ride_day,
            rest_day=preferences.rest_day,
            easy_rides=preferences.easy_rides,
            methodology_id=methodology_id,
        )
    )
    session.flush()


def synced(session: Session, athlete: Athlete, at: datetime = SYNCED_AT) -> None:
    state = session.get(SyncState, athlete.id)
    if state is None:
        session.add(SyncState(athlete_id=athlete.id, last_succeeded_at=at))
    else:
        state.last_succeeded_at = at
    session.flush()


def an_event(
    session: Session, athlete: Athlete, day: date, priority: str = "A", name: str = EVENT_NAME
) -> None:
    session.add(
        Goal(
            athlete_id=athlete.id,
            type="event",
            name=name,
            discipline="cycling",
            sports=["bike"],
            event_date=day,
            distance_m=100_000,
            priority=priority,
            status="active",
        )
    )
    session.flush()


def a_day(
    session: Session,
    athlete: Athlete,
    day: date,
    load: float,
    *,
    fitness: float = 30.0,
    sport: str = "bike",
) -> None:
    """A day of one sport's series, added to the day of the series of all sports too.

    The series of all sports holds every sport's days, as the stored series does
    (`app.athlete.fitness.daily_series`); its load and fitness are the sports'
    added up. `sport="all"` writes that series alone.
    """
    session.add(
        DailyLoad(
            athlete_id=athlete.id,
            local_date=day,
            sport=sport,
            load=load,
            fitness_load=load,
            fitness=fitness,
            fatigue=0.0,
            form=fitness,
        )
    )
    session.flush()
    if sport == "all":
        return
    every = session.scalars(
        select(DailyLoad).where(
            DailyLoad.athlete_id == athlete.id,
            DailyLoad.local_date == day,
            DailyLoad.sport == "all",
        )
    ).first()
    if every is None:
        a_day(session, athlete, day, load, fitness=fitness, sport="all")
        return
    every.load += load
    every.fitness_load += load
    every.fitness += fitness
    every.form += fitness
    session.flush()


def an_override(session: Session, athlete: Athlete, day: date, windows: list[Window]) -> None:
    session.add(
        AvailabilityOverride(athlete_id=athlete.id, local_date=day, windows=to_stored(windows))
    )
    session.flush()


def a_stored_week(
    session: Session,
    athlete: Athlete,
    monday: date,
    sessions: Sequence[PlannedSession],
    *,
    made_at: datetime,
    event: bool = False,
    first_position: int = 0,
    plan_id: uuid.UUID | None = None,
    kind: str = "build",
    set_by: str = "progression",
) -> Plan:
    """A plan stored by hand: one base phase and one week, the week from `monday`, of
    `kind` and with its target `set_by`, with the sessions given, and in its parameters
    only what is read back of them."""
    plan = Plan(
        athlete_id=athlete.id,
        made_at=made_at,
        week_start=monday,
        methodology_id=POLARIZED,
        methodology_hash=HASH,
        parameters={
            "version": 1,
            "event": {"name": EVENT_NAME, "day": EVENT_DAY.isoformat()} if event else None,
            "first_position": first_position,
        },
    )
    if plan_id is not None:
        plan.id = plan_id
    session.add(plan)
    session.flush()
    session.add(
        PlanPhase(
            plan_id=plan.id,
            name="base",
            first_day=monday,
            last_day=monday + timedelta(days=6),
        )
    )
    week = PlanWeek(
        plan_id=plan.id,
        week_start=monday,
        phase="base",
        kind=kind,
        planned_days=7,
        target_load=300.0,
        set_by=set_by,
        limited_by="target",
        above_target=False,
    )
    session.add(week)
    session.flush()
    for one in sessions:
        session.add(
            PlannedSessionRow(
                plan_week_id=week.id,
                local_date=one.day,
                start_time=one.start,
                sport=one.sport,
                environment=one.environment,
                template_id=one.template_id,
                level=one.level,
                title="Made-up easy ride",
                is_key=one.key,
                reason=one.reason,
                category=one.category,
                steps=steps_to_json(one.steps),
                seconds=one.seconds,
                planned_load=one.load,
                time_in_zones={"low": one.seconds, "moderate": 0, "high": 0},
                snapshot=snapshot_to_json(one.snapshot),
            )
        )
    session.flush()
    return plan


def ride(day: date, load: float, start: time = time(6, 0)) -> PlannedSession:
    """A made-up easy ride of ten minutes on a day, with a planned load."""
    return a_session_value(day=day, start=start, load=load)


def a_ready_athlete(session: Session) -> Athlete:
    """The reference cyclist with everything Generate needs and no event: thresholds, the
    weekly template, limits, preferences, the Polarized file chosen, and a fresh sync."""
    athlete = an_athlete(session)
    a_threshold(session, athlete, "ftp", 250.0, THRESHOLDS_FROM)
    a_threshold(session, athlete, "lthr", 160.0, THRESHOLDS_FROM)
    the_template(session, athlete)
    the_settings(session, athlete)
    synced(session, athlete)
    return athlete


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_ready_athlete(session).id


def reading(
    engine: Engine,
    athlete_id: uuid.UUID,
    now: datetime = NOW,
    *,
    installed: Installed = INSTALLED,
) -> GenerateReading:
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        return what_generate_reads(session, athlete, installed, shipped_threshold_tests(), now)


def inputs_of(
    engine: Engine,
    athlete_id: uuid.UUID,
    now: datetime = NOW,
    *,
    installed: Installed = INSTALLED,
) -> PlanInputs:
    found = reading(engine, athlete_id, now, installed=installed)
    assert found.inputs is not None, found.missing
    return found.inputs


def generated(
    engine: Engine,
    athlete_id: uuid.UUID,
    now: datetime = NOW,
    *,
    week_start: date = MONDAY,
    replace: bool = False,
    installed: Installed = INSTALLED,
    brief: WeekBrief | None = None,
    why: str | None = None,
    by: BriefBy = "athlete",
) -> uuid.UUID:
    """Generate the week from `week_start`; by default the 18th, the week Generate
    makes on Wednesday the 13th (`NOW`) and on Monday the 18th (`MONDAY_NOW`) while
    that week is not planned. `brief` and `why` are the week's brief and why, `by`
    who filled it."""
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, athlete_id)
        return generate(
            session,
            athlete,
            installed,
            shipped_threshold_tests(),
            now,
            week_start=week_start,
            replace=replace,
            brief=brief,
            why=why,
            by=by,
        ).id


def refusal_of(
    engine: Engine,
    athlete_id: uuid.UUID,
    now: datetime = NOW,
    *,
    week_start: date = MONDAY,
    replace: bool = False,
) -> str:
    with pytest.raises(Refused) as caught:
        generated(engine, athlete_id, now, week_start=week_start, replace=replace)
    return caught.value.sentence


def counts(engine: Engine) -> dict[str, int]:
    with Session(engine) as session:
        return {
            model.__tablename__: session.scalar(select(func.count()).select_from(model)) or 0
            for model in (Plan, PlanPhase, PlanWeek, PlannedSessionRow)
        }


def nothing_stored(engine: Engine) -> bool:
    return counts(engine) == {"plan": 0, "plan_phase": 0, "plan_week": 0, "planned_session": 0}


def made_from(inputs: PlanInputs) -> MadePlan:
    answer = make_plan(inputs)
    assert isinstance(answer, MadePlan), answer
    return answer


def week_read_back(
    engine: Engine, athlete_id: uuid.UUID, monday: date
) -> tuple[uuid.UUID, tuple[PlannedSession, ...]]:
    """The plan the week from `monday` reads from, and its sessions as values."""
    with Session(engine) as session:
        (week,) = generated_weeks(session, athlete_id, monday, monday)
        return week.plan.id, session_values(week.rows)


def every_row_of(engine: Engine, plan_id: uuid.UUID) -> list[tuple[Any, ...]]:
    """Every column of the plan, its phases, its weeks and their sessions."""
    with Session(engine) as session:
        found: list[tuple[Any, ...]] = []
        for model, where in (
            (Plan, Plan.id == plan_id),
            (PlanPhase, PlanPhase.plan_id == plan_id),
            (PlanWeek, PlanWeek.plan_id == plan_id),
            (
                PlannedSessionRow,
                PlannedSessionRow.plan_week_id.in_(
                    select(PlanWeek.id).where(PlanWeek.plan_id == plan_id)
                ),
            ),
        ):
            columns = [getattr(model, one.key) for one in model.__table__.columns]
            found.extend(tuple(row) for row in session.execute(select(*columns).where(where)))
        return sorted(found, key=repr)


# --- the plans stored ---------------------------------------------------------------------


def test_an_athlete_with_no_plan_has_no_newest_plan_and_no_planned_monday(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        assert newest_plan(session, athlete.id) is None
        assert newest_plan_of_week(session, athlete.id, MONDAY) is None
        assert planned_mondays(session, athlete.id) == []


def test_the_newest_plan_is_the_one_made_last_whatever_its_id(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        # Stored first, so its id is the smaller, and made later.
        later = a_stored_week(
            session, athlete, THIS_MONDAY, (), made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC)
        )
        a_stored_week(session, athlete, MONDAY, (), made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC))

        found = newest_plan(session, athlete.id)

        assert found is not None
        assert found.id == later.id


def test_of_two_plans_made_at_one_instant_the_newest_has_the_greater_id(engine: Engine) -> None:
    at = datetime(2027, 1, 12, 9, 0, tzinfo=UTC)
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        # The greater id stored first.
        a_stored_week(session, athlete, MONDAY, (), made_at=at, plan_id=uuid.UUID(int=2))
        a_stored_week(session, athlete, MONDAY, (), made_at=at, plan_id=uuid.UUID(int=1))

        found = newest_plan(session, athlete.id)
        of_week = newest_plan_of_week(session, athlete.id, MONDAY)

        assert found is not None
        assert found.id == uuid.UUID(int=2)
        assert of_week is not None
        assert of_week.id == uuid.UUID(int=2)


def test_a_week_generated_by_two_plans_reads_from_the_newer(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        newer = a_stored_week(
            session,
            athlete,
            MONDAY,
            # Stored out of order: read back by day, then start.
            (
                ride(date(2027, 1, 21), 45.0),
                ride(date(2027, 1, 19), 25.0, time(18, 0)),
                ride(date(2027, 1, 19), 30.0, time(6, 0)),
            ),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )
        a_stored_week(
            session,
            athlete,
            MONDAY,
            (ride(date(2027, 1, 19), 50.0),),
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
        )
        # The newest plan of all, of another week.
        other = a_stored_week(
            session, athlete, THIS_MONDAY, (), made_at=datetime(2027, 1, 13, 9, 0, tzinfo=UTC)
        )

        of_week = newest_plan_of_week(session, athlete.id, MONDAY)
        weeks = generated_weeks(session, athlete.id, THIS_MONDAY, NEXT_MONDAY)

        assert of_week is not None
        assert of_week.id == newer.id
        assert newest_plan_of_week(session, athlete.id, NEXT_MONDAY) is None
        assert planned_mondays(session, athlete.id) == [THIS_MONDAY, MONDAY]
        assert [(one.plan.id, one.week.week_start, one.phase.name) for one in weeks] == [
            (other.id, THIS_MONDAY, "base"),
            (newer.id, MONDAY, "base"),
        ]
        assert session_values(weeks[1].rows) == (
            ride(date(2027, 1, 19), 30.0, time(6, 0)),
            ride(date(2027, 1, 19), 25.0, time(18, 0)),
            ride(date(2027, 1, 21), 45.0),
        )


def ids_of(session: Session, plan: Plan) -> list[uuid.UUID]:
    """The ids of a plan's stored sessions, by day, start and id."""
    return list(
        session.scalars(
            select(PlannedSessionRow.id)
            .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
            .where(PlanWeek.plan_id == plan.id)
            .order_by(
                PlannedSessionRow.local_date, PlannedSessionRow.start_time, PlannedSessionRow.id
            )
        )
    )


def published_as(session: Session, session_id: uuid.UUID, event_id: int) -> None:
    """Mark a stored session as published under a made-up event id and hash."""
    row = session.get_one(PlannedSessionRow, session_id)
    row.remote_event_id = event_id
    row.published_hash = HASH
    row.published_at = datetime(2027, 1, 12, 9, 30, tzinfo=UTC)
    session.flush()


def test_a_publish_reads_the_newest_plans_sessions_and_every_published_one(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        # The week of the 18th, generated twice: the older plan has one session
        # published and one not; the newer has two, neither published.
        older = a_stored_week(
            session,
            athlete,
            MONDAY,
            (ride(date(2027, 1, 19), 50.0), ride(date(2027, 1, 20), 40.0)),
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
        )
        newer = a_stored_week(
            session,
            athlete,
            MONDAY,
            (ride(date(2027, 1, 19), 30.0), ride(date(2027, 1, 21), 45.0)),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )
        # The week of the 11th, generated once, one session published.
        this_week = a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            (ride(date(2027, 1, 12), 70.0),),
            made_at=datetime(2027, 1, 9, 9, 0, tzinfo=UTC),
        )
        # The week of the 25th, generated again with no session at all: the
        # older plan's published session is not of the newest plan.
        emptied = a_stored_week(
            session,
            athlete,
            NEXT_MONDAY,
            (ride(date(2027, 1, 26), 20.0),),
            made_at=datetime(2027, 1, 11, 9, 0, tzinfo=UTC),
        )
        a_stored_week(
            session, athlete, NEXT_MONDAY, (), made_at=datetime(2027, 1, 12, 10, 0, tzinfo=UTC)
        )
        # Another athlete's plan is never read.
        other = Athlete(name="Another Test Athlete", timezone=SAO_PAULO)
        session.add(other)
        session.flush()
        not_ours = a_stored_week(
            session,
            other,
            MONDAY,
            (ride(date(2027, 1, 19), 10.0),),
            made_at=datetime(2027, 1, 12, 11, 0, tzinfo=UTC),
        )
        old_published, old_not_published = ids_of(session, older)
        new_first, new_second = ids_of(session, newer)
        (this_one,) = ids_of(session, this_week)
        (emptied_one,) = ids_of(session, emptied)
        (not_ours_one,) = ids_of(session, not_ours)
        published_as(session, old_published, 7001)
        published_as(session, this_one, 7002)
        published_as(session, emptied_one, 7003)
        published_as(session, not_ours_one, 7004)

        found = sessions_to_publish(session, athlete.id)

        # By day, start and id: the 12th, the 19th (the older plan's and the
        # newer's, both at 06:00, the older stored first), the 21st and the 26th.
        # The older plan's session of the 20th, never published, is not read.
        assert [(row.id, newest) for row, newest in found] == [
            (this_one, True),
            (old_published, False),
            (new_first, True),
            (new_second, True),
            (emptied_one, False),
        ]
        assert old_not_published not in [row.id for row, _ in found]


def test_a_publish_reads_the_newest_plans_skipped_and_deleted_sessions_too(
    engine: Engine,
) -> None:
    # Step 11 of stage 3: so that their events can be removed, whatever the status.
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        plan = a_stored_week(
            session,
            athlete,
            MONDAY,
            (
                ride(date(2027, 1, 19), 50.0),
                ride(date(2027, 1, 20), 40.0),
                ride(date(2027, 1, 21), 30.0),
            ),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )
        skipped, deleted, planned = ids_of(session, plan)
        session.get_one(PlannedSessionRow, skipped).status = "skipped"
        session.get_one(PlannedSessionRow, deleted).status = "deleted"
        published_as(session, deleted, 7005)

        found = sessions_to_publish(session, athlete.id)

        assert [(row.id, newest, row.stands) for row, newest in found] == [
            (skipped, True, False),
            (deleted, True, False),
            (planned, True, True),
        ]


def test_an_athlete_with_no_plan_has_no_session_to_publish(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        assert sessions_to_publish(session, athlete.id) == []


def test_planned_loads_are_summed_by_day_from_the_newest_plan_of_each_week(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        a_stored_week(
            session,
            athlete,
            MONDAY,
            (ride(date(2027, 1, 19), 50.0), ride(date(2027, 1, 20), 40.0)),
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
        )
        a_stored_week(
            session,
            athlete,
            MONDAY,
            (
                ride(date(2027, 1, 19), 30.0, time(6, 0)),
                ride(date(2027, 1, 19), 25.0, time(18, 0)),
                ride(date(2027, 1, 21), 45.0),
            ),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )
        a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            (ride(date(2027, 1, 12), 70.0), ride(date(2027, 1, 16), 60.0)),
            made_at=datetime(2027, 1, 9, 9, 0, tzinfo=UTC),
        )

        found = planned_loads(session, athlete.id, date(2027, 1, 16), date(2027, 1, 21))

    # Saturday the 16th: 60, the plan of its week. Tuesday the 19th: 30 + 25 = 55
    # from the newer plan, not the older one's 50. Thursday the 21st: 45. The
    # older plan's 40 on Wednesday the 20th is not read, and the 12th is before
    # the period.
    assert found == {date(2027, 1, 16): 60.0, date(2027, 1, 19): 55.0, date(2027, 1, 21): 45.0}


def test_the_series_are_read_by_sport_and_end_where_all_sports_end(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        assert series_last_day(session, athlete.id) is None
        # Rows written one by one, so each series is exactly what is written.
        for day, sport, load, fitness in (
            (date(2027, 1, 10), "bike", 50.0, 30.0),
            (date(2027, 1, 11), "bike", 0.0, 29.25),
            (date(2027, 1, 11), "swim", 20.0, 5.0),
            (date(2027, 1, 12), "run", 30.0, 12.0),
            (date(2027, 1, 13), "all", 0.0, 46.0),
        ):
            session.add(
                DailyLoad(
                    athlete_id=athlete.id,
                    local_date=day,
                    sport=sport,
                    load=load,
                    fitness_load=load,
                    fitness=fitness,
                    fatigue=0.0,
                    form=fitness,
                )
            )
        session.flush()

        assert series_last_day(session, athlete.id) == date(2027, 1, 13)
        between = (date(2027, 1, 10), date(2027, 1, 12))
        assert loads_by_sport(session, athlete.id, ("bike",), *between) == {
            "bike": {date(2027, 1, 10): 50.0, date(2027, 1, 11): 0.0}
        }
        # The run is not asked for, and the series of all sports is never read.
        assert loads_by_sport(session, athlete.id, ("bike", "swim"), *between) == {
            "bike": {date(2027, 1, 10): 50.0, date(2027, 1, 11): 0.0},
            "swim": {date(2027, 1, 11): 20.0},
        }
        assert (
            loads_by_sport(session, athlete.id, ("run",), date(2027, 1, 10), date(2027, 1, 11))
            == {}
        )
        assert fitness_by_sport(
            session, athlete.id, ("bike", "run", "swim"), date(2027, 1, 11)
        ) == {
            "bike": 29.25,
            "swim": 5.0,
        }
        assert fitness_by_sport(session, athlete.id, ("bike",), date(2027, 1, 12)) == {}


def test_fatigue_is_read_and_carried_as_fitness_is(engine: Engine) -> None:
    # Step 11 of stage 3: the fatigue of the day before a week, for what an edited
    # week is checked against, read by the same rules as the fitness.
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        sunday = date(2027, 1, 10)
        for sport, fitness, fatigue in (
            ("bike", 30.0, 40.0),
            ("swim", 5.0, 9.0),
            ("run", 12.0, 20.0),
            ("all", 47.0, 69.0),
        ):
            session.add(
                DailyLoad(
                    athlete_id=athlete.id,
                    local_date=sunday,
                    sport=sport,
                    load=0.0,
                    fitness_load=0.0,
                    fitness=fitness,
                    fatigue=fatigue,
                    form=fitness - fatigue,
                )
            )
        session.flush()
        sports: tuple[Sport, ...] = ("bike", "swim")
        last_day = series_last_day(session, athlete.id)

        assert fatigue_by_sport(session, athlete.id, ("bike", "run", "swim"), sunday) == {
            "bike": 40.0,
            "run": 20.0,
            "swim": 9.0,
        }
        assert fatigue_by_sport(session, athlete.id, ("bike",), date(2027, 1, 11)) == {}
        # The week from Monday the 11th: its Sunday is the series' last day. The bike
        # and the swim: fitness 30 + 5 = 35, fatigue 40 + 9 = 49; the run is not read.
        this_week = week_of(date(2027, 1, 11))
        assert fitness_before(session, athlete.id, this_week, sports, last_day) == 35.0
        assert fatigue_before(session, athlete.id, this_week, sports, last_day) == 49.0
        # The week from Monday the 18th: seven days of no planned load after the
        # series ends, 35 e^(-7/42) = 29.6268603712 and 49 e^(-7/7) = 18.0260926175.
        next_week = week_of(date(2027, 1, 18))
        assert fitness_before(session, athlete.id, next_week, sports, last_day) == pytest.approx(
            29.6268603712, abs=1e-9
        )
        assert fatigue_before(session, athlete.id, next_week, sports, last_day) == pytest.approx(
            18.0260926175, abs=1e-9
        )
        # No series: 0.0 for both.
        assert fatigue_before(session, athlete.id, this_week, sports, None) == 0.0


def test_the_last_syncs_day_is_on_the_athletes_calendar(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        assert last_sync_day(session, athlete) is None
        # 01:00 UTC on the 14th is 22:00 on the 13th in São Paulo, three hours behind.
        synced(session, athlete, datetime(2027, 1, 14, 1, 0, tzinfo=UTC))

        assert last_sync_day(session, athlete) == date(2027, 1, 13)


def test_a_sync_state_with_no_success_has_no_last_sync_day(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        session.add(SyncState(athlete_id=athlete.id, last_failed_at=SYNCED_AT))
        session.flush()

        assert last_sync_day(session, athlete) is None


# --- each input ---------------------------------------------------------------------------


def test_a_ready_athlete_reads_the_stored_inputs(engine: Engine, athlete_id: uuid.UUID) -> None:
    found = reading(engine, athlete_id)

    assert (found.today, found.week, found.planned, found.missing) == (
        TODAY,
        week_of(MONDAY),
        False,
        (),
    )
    inputs = found.inputs
    assert inputs is not None
    assert inputs.methodology is INSTALLED[POLARIZED]
    assert inputs.event is None
    assert {day: tuple(windows) for day, windows in inputs.template.items()} == reference.TEMPLATE
    assert inputs.windows == {
        day: reference.TEMPLATE[WEEKDAYS[day.weekday()]] for day in week_of(MONDAY).days
    }
    assert inputs.limits == reference.LIMITS
    assert inputs.preferences == reference.PREFERENCES
    assert inputs.snapshot == Snapshot(ftp=250.0, lthr=160.0)
    # Every template at its first level until stage 3 (decided, R33).
    assert inputs.levels == {}
    # No series and nothing planned: no load and no fitness.
    assert (inputs.reference_load, inputs.fitness, inputs.series_last_day) == (0.0, 0.0, None)
    assert inputs.before is None


def test_a_methodology_no_longer_installed_counts_as_none(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        a_threshold(session, athlete, "ftp", 250.0, THRESHOLDS_FROM)
        the_template(session, athlete)
        the_settings(session, athlete, methodology_id="a_file_since_removed")
        synced(session, athlete)
        athlete_id = athlete.id

    found = reading(engine, athlete_id)

    assert found.missing == ("no_methodology",)
    assert found.inputs is None


def test_the_thresholds_are_those_in_force_on_the_weeks_monday(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        # Two FTPs from days to come, written here by hand (the application never
        # stores one): from Saturday the 16th, after today and before the Monday,
        # which holds on the Monday; and from the week's Wednesday, which does not.
        a_threshold(session, athlete, "ftp", 255.0, date(2027, 1, 16))
        a_threshold(session, athlete, "ftp", 300.0, date(2027, 1, 20))
        # An LTHR from a day before the Monday holds on it.
        a_threshold(session, athlete, "lthr", 165.0, date(2027, 1, 10))
        athlete_id = athlete.id

    assert inputs_of(engine, athlete_id).snapshot == Snapshot(ftp=255.0, lthr=165.0)


def test_the_runs_heart_rates_are_not_the_lthr_a_week_misses(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        a_threshold(session, athlete, "ftp", 250.0, THRESHOLDS_FROM)
        # The run's LTHR and maximum heart rate, and no LTHR for the bike.
        a_threshold(session, athlete, "lthr", 170.0, THRESHOLDS_FROM, sport="run")
        a_threshold(session, athlete, "max_hr", 190.0, THRESHOLDS_FROM, sport="run")
        the_template(session, athlete)
        the_settings(session, athlete)
        synced(session, athlete)
        athlete_id = athlete.id

    found = reading(engine, athlete_id)

    assert found.missing == ("no_lthr",)
    assert found.inputs is None


def test_the_runs_lthr_is_not_in_the_plans_snapshot(engine: Engine) -> None:
    # A plan of the bike alone: the run's LTHR is read only for a plan with the run on
    # a file whose run key templates have a heart rate ceiling (the Norwegian step of
    # stage 3, `test_a_file_with_a_runs_ceiling_reads_the_runs_lthr` below).
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        a_threshold(session, athlete, "ftp", 250.0, THRESHOLDS_FROM)
        a_threshold(session, athlete, "lthr", 170.0, THRESHOLDS_FROM, sport="run")
        a_threshold(session, athlete, "max_hr", 190.0, THRESHOLDS_FROM, sport="run")
        the_template(session, athlete)
        # Easy rides on the trainer: the week needs no LTHR, so it is read without one.
        the_settings(
            session,
            athlete,
            preferences=Preferences(long_ride_day="sat", rest_day="mon", easy_rides="trainer"),
        )
        synced(session, athlete)
        athlete_id = athlete.id

    assert inputs_of(engine, athlete_id).snapshot == Snapshot(ftp=250.0, lthr=None)


def test_with_the_bikes_and_the_runs_lthr_the_snapshot_holds_the_bikes(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        # The bike's LTHR of 160, and the run's of 170 with its maximum.
        athlete = a_ready_athlete(session)
        a_threshold(session, athlete, "lthr", 170.0, THRESHOLDS_FROM, sport="run")
        a_threshold(session, athlete, "max_hr", 190.0, THRESHOLDS_FROM, sport="run")
        athlete_id = athlete.id

    assert inputs_of(engine, athlete_id).snapshot == Snapshot(ftp=250.0, lthr=160.0)


@pytest.mark.parametrize(
    ("day", "priority", "event", "closed"),
    [
        # An A event after the week, and in it: the plan's event, no day closed.
        (EVENT_DAY, "A", Event(name=EVENT_NAME, day=EVENT_DAY), None),
        (date(2027, 1, 23), "A", Event(name=EVENT_NAME, day=date(2027, 1, 23)), None),
        # An A event whose day is before the week's Monday, in force today: none.
        (date(2027, 1, 15), "A", None, None),
        # A B or a C event in the week closes its day, and is no event of the plan.
        (date(2027, 1, 21), "B", None, date(2027, 1, 21)),
        (date(2027, 1, 21), "C", None, date(2027, 1, 21)),
        # One after the week closes nothing.
        (date(2027, 1, 28), "B", None, None),
    ],
)
def test_an_event_read_by_its_day_gives_the_plans_event_or_a_closed_day(
    engine: Engine, day: date, priority: str, event: Event | None, closed: date | None
) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, day, priority)
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id)

    assert inputs.event == event
    assert inputs.windows == {
        one: () if one == closed else reference.TEMPLATE[WEEKDAYS[one.weekday()]]
        for one in week_of(MONDAY).days
    }


def test_a_single_day_in_the_week_has_its_own_windows(engine: Engine) -> None:
    evening = Window(start=time(17, 0), end=time(18, 30), sports=("bike",))
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_override(session, athlete, date(2027, 1, 19), [evening])
        an_override(session, athlete, date(2027, 1, 23), [])
        athlete_id = athlete.id

    windows = inputs_of(engine, athlete_id).windows

    assert windows[date(2027, 1, 19)] == (evening,)
    assert windows[date(2027, 1, 23)] == ()
    assert windows[date(2027, 1, 20)] == reference.TEMPLATE["wed"]


def step_of_fitness(fitness: float, load: float) -> float:
    """One day of fitness by the formula of spec 8.6, written out from the definition."""
    return fitness + (load - fitness) * (1 - math.exp(-1 / 42))


def test_with_no_series_the_fitness_is_zero(engine: Engine, athlete_id: uuid.UUID) -> None:
    assert inputs_of(engine, athlete_id).fitness == 0.0


# Monday 18 January 2027, 09:00 in São Paulo: Generate makes this week.
MONDAY_NOW = datetime(2027, 1, 18, 12, 0, tzinfo=UTC)


def test_a_series_that_reaches_the_sunday_gives_the_fitness_stored_on_it(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        synced(session, athlete, MONDAY_NOW)
        a_day(session, athlete, date(2027, 1, 16), 80.0, fitness=41.0)
        a_day(session, athlete, date(2027, 1, 17), 100.0, fitness=42.5)
        a_day(session, athlete, MONDAY, 0.0, fitness=41.5)
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id, MONDAY_NOW)

    assert inputs.week == week_of(MONDAY)
    assert inputs.fitness == 42.5
    assert inputs.series_last_day == MONDAY


def test_a_series_past_the_sunday_with_no_row_for_it_gives_zero(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        synced(session, athlete, MONDAY_NOW)
        a_day(session, athlete, date(2027, 1, 16), 80.0, fitness=41.0)
        a_day(session, athlete, MONDAY, 0.0, fitness=41.5)
        athlete_id = athlete.id

    assert inputs_of(engine, athlete_id, MONDAY_NOW).fitness == 0.0


# Thursday 14 January 2027, 12:00 in São Paulo: Generate makes the week of the 18th.
THURSDAY_NOW = datetime(2027, 1, 14, 15, 0, tzinfo=UTC)
THURSDAY = date(2027, 1, 14)


def test_a_series_that_ends_before_the_sunday_is_carried_over_the_planned_loads(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        synced(session, athlete, THURSDAY_NOW)
        a_day(session, athlete, THURSDAY, 70.0, fitness=40.0)
        a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            # Tuesday is in the series and is not carried over.
            (
                ride(date(2027, 1, 12), 99.0),
                ride(date(2027, 1, 15), 60.0),
                ride(date(2027, 1, 17), 30.0),
            ),
            made_at=datetime(2027, 1, 11, 9, 0, tzinfo=UTC),
        )
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id, THURSDAY_NOW)

    # From 40.0 on Thursday, with k = 1 - e^(-1/42) = 0.0235283:
    # Friday   40.0      + (60 - 40.0)      x k = 40.470566
    # Saturday 40.470566 + (0  - 40.470566) x k = 39.518362
    # Sunday   39.518362 + (30 - 39.518362) x k = 39.294411
    expected = step_of_fitness(step_of_fitness(step_of_fitness(40.0, 60.0), 0.0), 30.0)
    assert expected == pytest.approx(39.294411, abs=1e-6)
    assert inputs.fitness == pytest.approx(expected, rel=1e-12)
    assert inputs.series_last_day == THURSDAY


def test_the_reference_load_is_the_heaviest_of_the_cycles_weeks_done_then_planned(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        synced(session, athlete, THURSDAY_NOW)
        for day, load in (
            (date(2026, 12, 22), 100.0),
            (date(2026, 12, 26), 150.0),
            (date(2026, 12, 29), 120.0),
            (date(2027, 1, 2), 200.0),
            (date(2027, 1, 5), 90.0),
            (date(2027, 1, 9), 180.0),
            (date(2027, 1, 12), 80.0),
            (THURSDAY, 0.0),
        ):
            a_day(session, athlete, day, load)
        # A sport not planned is not read, nor the series of all sports that holds it.
        a_day(session, athlete, date(2027, 1, 2), 900.0, sport="run")
        # A day the series holds counts with what was done, not what was planned.
        a_stored_week(
            session,
            athlete,
            JAN_4,
            (ride(date(2027, 1, 9), 500.0),),
            made_at=datetime(2027, 1, 3, 9, 0, tzinfo=UTC),
        )
        a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            (
                ride(date(2027, 1, 12), 99.0),
                ride(date(2027, 1, 15), 60.0),
                ride(date(2027, 1, 16), 150.0),
                ride(date(2027, 1, 17), 120.0),
            ),
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
        )
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id, THURSDAY_NOW)

    # The Polarized cycle is 3 build weeks and 1 recovery week: the 4 weeks before
    # the 18th, the series ending on Thursday the 14th.
    # 21 to 27 December: 100 + 150 = 250.
    # 28 December to 3 January: 120 + 200 = 320.
    # 4 to 10 January: 90 + 180 = 270 (done, not the 500 planned on the 9th).
    # 11 to 17 January: 80 + 0 done to Thursday, then 60 + 150 + 120 planned = 410.
    assert inputs.reference_load == 410.0


# A load set in a brief carries the progression on (decided by the athlete on
# 2026-12-08). The four weeks before the 18th, the series ending on Thursday the
# 14th: 21 December 500, 28 December 120, 4 January 90, and 11 January 80 done to
# Thursday then 60 planned on Saturday, 140. With nothing set in a brief the
# heaviest is 500.
DECEMBER_28 = date(2026, 12, 28)


def reference_with(engine: Engine, *plans_of_december_28: tuple[str, str]) -> float:
    """The reference load with the plans of the week of 28 December given, oldest first,
    each as its week's kind and set_by."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        synced(session, athlete, THURSDAY_NOW)
        for day, load in (
            (date(2026, 12, 22), 500.0),
            (date(2026, 12, 29), 120.0),
            (date(2027, 1, 5), 90.0),
            (date(2027, 1, 12), 80.0),
            (THURSDAY, 0.0),
        ):
            a_day(session, athlete, day, load)
        for hour, (kind, set_by) in enumerate(plans_of_december_28, start=9):
            a_stored_week(
                session,
                athlete,
                DECEMBER_28,
                (),
                made_at=datetime(2026, 12, 27, hour, 0, tzinfo=UTC),
                kind=kind,
                set_by=set_by,
            )
        a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            (ride(date(2027, 1, 16), 60.0),),
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
        )
        athlete_id = athlete.id
    return inputs_of(engine, athlete_id, THURSDAY_NOW).reference_load


def test_with_nothing_set_in_a_brief_the_reference_is_the_heaviest_of_the_cycle(
    engine: Engine,
) -> None:
    assert reference_with(engine, ("build", "progression")) == 500.0


def test_a_build_week_set_in_a_brief_limits_the_reference_to_the_weeks_from_it_on(
    engine: Engine,
) -> None:
    # 28 December, 4 January and 11 January: 120, 90 and 140.
    assert reference_with(engine, ("build", "brief")) == 140.0


def test_a_recovery_week_set_in_a_brief_does_not_stop_the_look_back(engine: Engine) -> None:
    assert reference_with(engine, ("recovery", "brief")) == 500.0


def test_an_earlier_plan_set_in_a_brief_does_not_stop_the_look_back(engine: Engine) -> None:
    # The newest plan of 28 December is the progression's.
    assert reference_with(engine, ("build", "brief"), ("build", "progression")) == 500.0


def test_without_a_plan_of_the_week_before_there_is_no_week_before(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    assert inputs_of(engine, athlete_id).before is None


@pytest.mark.parametrize(("event", "position"), [(False, 1), (True, None)])
def test_the_week_before_is_the_newest_plan_of_it_with_its_place_without_an_event(
    engine: Engine, event: bool, position: int | None
) -> None:
    sessions = (ride(date(2027, 1, 12), 40.0), ride(date(2027, 1, 16), 90.0, time(7, 0)))
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            (ride(date(2027, 1, 13), 55.0),),
            made_at=datetime(2027, 1, 9, 9, 0, tzinfo=UTC),
            first_position=3,
        )
        newer = a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            sessions,
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
            event=event,
            first_position=1,
        )
        athlete_id, plan_id = athlete.id, newer.id

    assert inputs_of(engine, athlete_id).before == Before(
        plan=str(plan_id), position=position, sessions=sessions
    )


# --- generate -----------------------------------------------------------------------------


def test_what_is_missing_refuses_with_its_sentences_joined_and_stores_nothing(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id

    sentence = refusal_of(engine, athlete_id)

    assert sentence == (
        "The last sync with Intervals.icu is too old to plan from. Sync first."
        " A week cannot be planned without an FTP."
        " No window of the weekly template allows the bike."
        " No methodology is chosen."
    )
    assert nothing_stored(engine)


def test_a_refused_week_refuses_with_its_text_and_stores_nothing(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        # Every day of the week the athlete cannot train: no window for a key session.
        for day in week_of(MONDAY).days:
            an_override(session, athlete, day, [])
        athlete_id = athlete.id

    sentence = refusal_of(engine, athlete_id)

    assert sentence == "No window of the week is long enough for a key session."
    assert nothing_stored(engine)


@pytest.fixture
def with_an_event_and_a_series(engine: Engine) -> uuid.UUID:
    """The reference cyclist with the A event of 28 March and a bike series to Wednesday."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, EVENT_DAY)
        for day, load in (
            (date(2026, 12, 22), 100.0),
            (date(2026, 12, 26), 200.0),
            (date(2026, 12, 29), 110.0),
            (date(2027, 1, 2), 240.0),
            (date(2027, 1, 5), 100.0),
            (date(2027, 1, 9), 230.0),
            (date(2027, 1, 12), 90.0),
        ):
            a_day(session, athlete, day, load)
        a_day(session, athlete, TODAY, 60.0, fitness=45.0)
        return athlete.id


def test_a_plan_is_stored_whole(engine: Engine, with_an_event_and_a_series: uuid.UUID) -> None:
    athlete_id = with_an_event_and_a_series
    made = made_from(inputs_of(engine, athlete_id))

    plan_id = generated(engine, athlete_id)

    assert counts(engine) == {
        "plan": 1,
        "plan_phase": len(made.outline.phases),
        "plan_week": len(made.outline.weeks),
        "planned_session": len(made.built.week.sessions),
    }
    with Session(engine) as session:
        plan = session.get_one(Plan, plan_id)
        assert (plan.made_at, plan.week_start, plan.methodology_id, plan.methodology_hash) == (
            NOW,
            MONDAY,
            POLARIZED,
            INSTALLED[POLARIZED].sha256,
        )
        # Beside the copy, what the weekly rules changed: nothing (step 7 of stage 4).
        assert plan.parameters == parameters(made) | {"rules_changed": []}
        phases = session.scalars(
            select(PlanPhase).where(PlanPhase.plan_id == plan_id).order_by(PlanPhase.first_day)
        ).all()
        assert [(one.name, one.first_day, one.last_day) for one in phases] == [
            (one.name, one.first_day, one.last_day) for one in made.outline.phases
        ]
        assert all(one.no_week_case is None and one.no_week_broken is None for one in phases)
        weeks = session.scalars(
            select(PlanWeek).where(PlanWeek.plan_id == plan_id).order_by(PlanWeek.week_start)
        ).all()
        assert [
            (one.week_start, one.phase, one.kind, one.planned_days, one.target_load, one.set_by)
            for one in weeks
        ] == [
            (
                one.week.first_day,
                one.phase,
                one.kind,
                one.planned_days,
                one.target_load,
                one.set_by,
            )
            for one in made.outline.weeks
        ]
        # The first week, the generated one, alone says what limited it.
        assert (weeks[0].limited_by, weeks[0].above_target) == (
            made.built.limited_by,
            made.built.above_target,
        )
        assert all(one.limited_by is None and one.above_target is None for one in weeks[1:])
        rows = session.scalars(
            select(PlannedSessionRow).order_by(
                PlannedSessionRow.local_date, PlannedSessionRow.start_time
            )
        ).all()
        assert {one.plan_week_id for one in rows} == {weeks[0].id}
        assert [one.title for one in rows] == [
            title_of(made.inputs.methodology, one) for one in made.built.week.sessions
        ]


def test_the_sessions_read_back_are_the_week_built_and_pass_every_check(
    engine: Engine, with_an_event_and_a_series: uuid.UUID
) -> None:
    athlete_id = with_an_event_and_a_series
    made = made_from(inputs_of(engine, athlete_id))

    plan_id = generated(engine, athlete_id)
    read_from, sessions = week_read_back(engine, athlete_id, MONDAY)

    assert read_from == plan_id
    assert sessions == made.built.week.sessions
    week = made.outline.weeks[0]
    context = WeekContext(
        methodology=made.inputs.methodology,
        windows={day: made.inputs.windows[day] for day in week.week.days[: week.planned_days]},
        limits=made.inputs.limits,
        fitness_before=made.inputs.fitness,
        before=(),
        planned_days=week.planned_days,
    )
    assert (
        validate_week(PlannedWeek(week=week.week, phase=week.phase, sessions=sessions), context)
        == []
    )


def test_the_same_generate_again_on_a_week_not_edited_writes_nothing_and_answers_the_same_plan(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    first = generated(engine, athlete_id)
    stored = counts(engine)

    # An hour later, the same day: the same inputs.
    again = generated(engine, athlete_id, NOW + timedelta(hours=1))

    assert again == first
    assert counts(engine) == stored


@pytest.fixture
def an_input_changed(engine: Engine, athlete_id: uuid.UUID) -> uuid.UUID:
    """The week of the 18th generated, then a new FTP from today: the plan would differ."""
    first = generated(engine, athlete_id)
    with Session(engine) as session, session.begin():
        a_threshold(session, session.get_one(Athlete, athlete_id), "ftp", 260.0, TODAY)
    return first


def test_an_input_changed_refuses_to_replace_unless_asked_and_stores_nothing(
    engine: Engine, athlete_id: uuid.UUID, an_input_changed: uuid.UUID
) -> None:
    stored = counts(engine)
    rows = every_row_of(engine, an_input_changed)

    sentence = refusal_of(engine, athlete_id, NOW + timedelta(hours=1))

    assert sentence == ALREADY_PLANNED
    assert counts(engine) == stored
    assert every_row_of(engine, an_input_changed) == rows


def test_replacing_stores_a_second_plan_and_the_week_reads_from_it(
    engine: Engine, athlete_id: uuid.UUID, an_input_changed: uuid.UUID
) -> None:
    rows = every_row_of(engine, an_input_changed)

    second = generated(engine, athlete_id, NOW + timedelta(hours=1), replace=True)

    assert second != an_input_changed
    assert counts(engine)["plan"] == 2
    assert every_row_of(engine, an_input_changed) == rows
    read_from, sessions = week_read_back(engine, athlete_id, MONDAY)
    assert read_from == second
    assert {one.snapshot for one in sessions} == {Snapshot(ftp=260.0, lthr=160.0)}
    with Session(engine) as session:
        assert planned_mondays(session, athlete_id) == [MONDAY]


def stored_as(engine: Engine, plan_id: uuid.UUID, **columns: str) -> None:
    """Set columns of a stored plan by hand, as if it had been made otherwise. The
    application never changes a stored plan; a test does, to stand for one made
    with another methodology file."""
    with Session(engine) as session, session.begin():
        plan = session.get_one(Plan, plan_id)
        for name, value in columns.items():
            setattr(plan, name, value)


# A made-up SHA-256 that is not the installed Polarized file's.
ANOTHER_HASH = "fedcba9876543210" * 4


@pytest.mark.parametrize(
    "columns",
    [
        # The file of the same id has changed since the plan was made: the copy of
        # the inputs holds nothing of the file's content, so the hash alone tells.
        {"methodology_hash": ANOTHER_HASH},
        # A plan made with another file, set up by naming another id on the plan:
        # no second file is installed.
        {"methodology_id": "a_file_since_removed"},
    ],
)
def test_a_plan_of_another_file_is_not_the_same_plan(
    engine: Engine, athlete_id: uuid.UUID, columns: dict[str, str]
) -> None:
    assert INSTALLED[POLARIZED].sha256 != ANOTHER_HASH
    first = generated(engine, athlete_id)
    stored_as(engine, first, **columns)
    stored = counts(engine)
    rows = every_row_of(engine, first)

    sentence = refusal_of(engine, athlete_id, NOW + timedelta(hours=1))

    assert sentence == ALREADY_PLANNED
    assert counts(engine) == stored
    assert every_row_of(engine, first) == rows

    second = generated(engine, athlete_id, NOW + timedelta(hours=1), replace=True)

    assert second != first
    assert counts(engine)["plan"] == 2
    assert every_row_of(engine, first) == rows
    with Session(engine) as session:
        plan = session.get_one(Plan, second)
        assert (plan.methodology_id, plan.methodology_hash) == (
            POLARIZED,
            INSTALLED[POLARIZED].sha256,
        )
    assert week_read_back(engine, athlete_id, MONDAY)[0] == second


def counts_of(engine: Engine, plan_id: uuid.UUID) -> dict[str, int]:
    """How many rows of each table but `plan` belong to one plan."""
    with Session(engine) as session:
        weeks = select(PlanWeek.id).where(PlanWeek.plan_id == plan_id)
        return {
            "plan_phase": session.scalar(
                select(func.count()).select_from(PlanPhase).where(PlanPhase.plan_id == plan_id)
            )
            or 0,
            "plan_week": session.scalar(
                select(func.count()).select_from(PlanWeek).where(PlanWeek.plan_id == plan_id)
            )
            or 0,
            "planned_session": session.scalar(
                select(func.count())
                .select_from(PlannedSessionRow)
                .where(PlannedSessionRow.plan_week_id.in_(weeks))
            )
            or 0,
        }


def test_replace_for_a_week_not_planned_stores_the_plan_as_without_it(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        without = a_ready_athlete(session).id
        with_replace = a_ready_athlete(session).id

    one = generated(engine, without)
    other = generated(engine, with_replace, replace=True)

    assert counts(engine)["plan"] == 2
    assert counts_of(engine, other) == counts_of(engine, one)
    with Session(engine) as session:
        first, second = session.get_one(Plan, one), session.get_one(Plan, other)
        assert (second.made_at, second.week_start, second.methodology_hash) == (
            first.made_at,
            first.week_start,
            first.methodology_hash,
        )
        assert second.parameters == first.parameters
    assert week_read_back(engine, with_replace, MONDAY) == (
        other,
        week_read_back(engine, without, MONDAY)[1],
    )


def test_replace_with_nothing_changed_on_a_week_not_edited_answers_the_stored_plan(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    first = generated(engine, athlete_id)
    stored = counts(engine)
    rows = every_row_of(engine, first)

    again = generated(engine, athlete_id, NOW + timedelta(hours=1), replace=True)

    assert again == first
    assert counts(engine) == stored
    assert every_row_of(engine, first) == rows


@pytest.fixture
def on_a_monday(engine: Engine) -> uuid.UUID:
    """The ready athlete on Monday the 18th, synced that day, nothing planned."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        synced(session, athlete, MONDAY_NOW)
        return athlete.id


def test_on_a_monday_the_same_request_twice_stores_one_plan_and_answers_it_both_times(
    engine: Engine, on_a_monday: uuid.UUID
) -> None:
    athlete_id = on_a_monday

    this_week = generated(engine, athlete_id, MONDAY_NOW, week_start=MONDAY)
    stored = counts(engine)
    # Sent again, as a request with no answer is: it still means this week.
    again = generated(engine, athlete_id, MONDAY_NOW, week_start=MONDAY)

    assert again == this_week
    assert counts(engine) == stored
    with Session(engine) as session:
        assert session.get_one(Plan, this_week).week_start == MONDAY
        assert planned_mondays(session, athlete_id) == [MONDAY]


def test_on_a_monday_with_this_week_planned_a_request_naming_next_monday_stores_it(
    engine: Engine, on_a_monday: uuid.UUID
) -> None:
    athlete_id = on_a_monday
    this_week = generated(engine, athlete_id, MONDAY_NOW, week_start=MONDAY)

    next_one = generated(engine, athlete_id, MONDAY_NOW, week_start=NEXT_MONDAY)

    assert next_one != this_week
    assert counts(engine)["plan"] == 2
    with Session(engine) as session:
        assert session.get_one(Plan, next_one).week_start == NEXT_MONDAY
        assert planned_mondays(session, athlete_id) == [MONDAY, NEXT_MONDAY]


def test_a_request_naming_a_week_generate_does_not_make_now_is_refused(
    engine: Engine, athlete_id: uuid.UUID, on_a_monday: uuid.UUID
) -> None:
    # Wednesday the 13th: this week's Monday, a week under way.
    assert refusal_of(engine, athlete_id, NOW, week_start=THIS_MONDAY) == NOT_THE_WEEK
    # Wednesday the 13th: the Monday after the coming one.
    assert refusal_of(engine, athlete_id, NOW, week_start=NEXT_MONDAY) == NOT_THE_WEEK
    # A day that is not a Monday: Tuesday the 19th.
    assert refusal_of(engine, athlete_id, NOW, week_start=MONDAY + timedelta(days=1)) == (
        NOT_THE_WEEK
    )
    # Monday the 18th, nothing planned: next Monday is not made yet.
    assert refusal_of(engine, on_a_monday, MONDAY_NOW, week_start=NEXT_MONDAY) == NOT_THE_WEEK
    assert nothing_stored(engine)


def test_on_a_monday_with_this_week_planned_the_monday_after_next_is_refused(
    engine: Engine, on_a_monday: uuid.UUID
) -> None:
    generated(engine, on_a_monday, MONDAY_NOW, week_start=MONDAY)
    stored = counts(engine)

    sentence = refusal_of(
        engine, on_a_monday, MONDAY_NOW, week_start=NEXT_MONDAY + timedelta(days=7)
    )

    assert sentence == NOT_THE_WEEK
    assert counts(engine) == stored


@pytest.mark.parametrize("replace", [False, True])
def test_a_week_begun_is_not_generated_again_whatever_replace_says(
    engine: Engine, on_a_monday: uuid.UUID, replace: bool
) -> None:
    athlete_id = on_a_monday
    first = generated(engine, athlete_id, MONDAY_NOW, week_start=MONDAY)
    # A new FTP from Wednesday the 13th holds on the 18th: the plan would differ.
    with Session(engine) as session, session.begin():
        a_threshold(session, session.get_one(Athlete, athlete_id), "ftp", 260.0, TODAY)
    stored = counts(engine)
    rows = every_row_of(engine, first)

    sentence = refusal_of(
        engine, athlete_id, MONDAY_NOW + timedelta(hours=1), week_start=MONDAY, replace=replace
    )

    assert sentence == ALREADY_BEGUN
    assert counts(engine) == stored
    assert every_row_of(engine, first) == rows


def test_without_an_event_two_weeks_in_a_row_take_places_0_and_1(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    first = generated(engine, athlete_id)
    # A week later, on Wednesday the 20th, after a sync that day.
    later = NOW + timedelta(days=7)
    with Session(engine) as session, session.begin():
        synced(session, session.get_one(Athlete, athlete_id), later)
    second = generated(engine, athlete_id, later, week_start=NEXT_MONDAY)

    with Session(engine) as session:
        one, two = session.get_one(Plan, first), session.get_one(Plan, second)
        assert (one.week_start, two.week_start) == (MONDAY, NEXT_MONDAY)
        assert (one.parameters["first_position"], two.parameters["first_position"]) == (0, 1)
        assert two.parameters["before"] == {"plan": str(first), "position": 0}


def test_the_plan_stored_through_the_tables_is_make_plan_of_the_inputs_by_hand(
    engine: Engine, with_an_event_and_a_series: uuid.UUID
) -> None:
    athlete_id = with_an_event_and_a_series
    # Fitness on Wednesday the 13th is 45.0, then four days with nothing planned,
    # Thursday to Sunday, each 45.0 x e^(-1/42) of the day before: 40.912 on Sunday.
    fitness = 45.0
    for _ in range(4):
        fitness = step_of_fitness(fitness, 0.0)
    assert fitness == pytest.approx(40.912, abs=1e-3)
    week = week_of(MONDAY)
    by_hand = PlanInputs(
        today=TODAY,
        week=week,
        methodology=reference.polarized(),
        event=Event(name=EVENT_NAME, day=EVENT_DAY),
        template=reference.TEMPLATE,
        windows={day: reference.TEMPLATE[WEEKDAYS[day.weekday()]] for day in week.days},
        limits=reference.LIMITS,
        preferences=reference.PREFERENCES,
        snapshot=Snapshot(ftp=250.0, lthr=160.0),
        levels={},
        # The 4 weeks before the 18th, the series ending on the 13th, nothing planned:
        # 100 + 200 = 300; 110 + 240 = 350; 100 + 230 = 330; 90 + 60 = 150. The heaviest: 350.
        reference_load=350.0,
        fitness=fitness,
        series_last_day=TODAY,
        before=None,
    )
    made = made_from(by_hand)

    plan_id = generated(engine, athlete_id)

    with Session(engine) as session:
        plan = session.get_one(Plan, plan_id)
        # Beside the copy, what the weekly rules changed: nothing (step 7 of stage 4).
        assert plan.parameters == parameters(made) | {"rules_changed": []}
        phases = session.scalars(
            select(PlanPhase).where(PlanPhase.plan_id == plan_id).order_by(PlanPhase.first_day)
        ).all()
        weeks = session.scalars(
            select(PlanWeek).where(PlanWeek.plan_id == plan_id).order_by(PlanWeek.week_start)
        ).all()
    assert [(one.name, one.first_day, one.last_day) for one in phases] == [
        (one.name, one.first_day, one.last_day) for one in made.outline.phases
    ]
    assert [(one.week_start, one.phase, one.kind, one.target_load) for one in weeks] == [
        (one.week.first_day, one.phase, one.kind, one.target_load) for one in made.outline.weeks
    ]
    assert week_read_back(engine, athlete_id, MONDAY) == (plan_id, made.built.week.sessions)


# A made-up athlete on the made-up file of `tests.methodology.documents`, as in
# `tests.planner.test_plan`: windows of 30 minutes, 18:00 to 18:30, every day,
# an A event on Sunday 20 December 2026, Generate on Wednesday 18 November, so
# the outline is two weeks of base (23 and 30 November) and the build of two
# weeks (7 and 14 December).
HALF_HOURS: dict[Weekday, tuple[Window, ...]] = {
    name: (Window(start=time(18, 0), end=time(18, 30), sports=None),) for name in WEEKDAYS
}
MADE_UP_NOW = datetime(2026, 11, 18, 15, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("build_keys", "case"),
    [
        # Two key sessions, and the tempo fits no window of 30 minutes.
        (
            {"per_week": {"min": 2, "max": 2}, "per_sport_max": {"bike": 2}},
            "key_sessions_cannot_be_placed",
        ),
        # No key session, and no easy ride fits a window: only empty weeks.
        ({"per_week": {"min": 0, "max": 0}, "per_sport_max": {"bike": 0}}, "nothing_fits"),
    ],
)
def test_a_phase_with_no_week_is_stored_with_why(
    engine: Engine, tmp_path: Path, build_keys: dict[str, Any], case: str
) -> None:
    def with_a_build(data: dict[str, Any]) -> None:
        data["phases"]["build"] = {"weeks": 2, "key_sessions": build_keys}

    loaded: LoadedMethodology = made_up_methodology(tmp_path, with_a_build)
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        a_threshold(session, athlete, "ftp", 250.0, date(2026, 11, 1))
        the_template(session, athlete, HALF_HOURS)
        the_settings(
            session,
            athlete,
            methodology_id=loaded.methodology.id,
            preferences=Preferences(long_ride_day=None, rest_day=None, easy_rides="trainer"),
        )
        synced(session, athlete, MADE_UP_NOW)
        an_event(session, athlete, date(2026, 12, 20))
        athlete_id = athlete.id

    plan_id = generated(
        engine,
        athlete_id,
        MADE_UP_NOW,
        week_start=date(2026, 11, 23),
        installed=Installed([loaded]),
    )

    with Session(engine) as session:
        phases = session.scalars(
            select(PlanPhase).where(PlanPhase.plan_id == plan_id).order_by(PlanPhase.first_day)
        ).all()
    assert [(one.name, one.no_week_case, one.no_week_broken) for one in phases] == [
        ("base", None, None),
        ("build", case, []),
    ]


def test_an_athletes_plans_are_their_own(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        one = a_ready_athlete(session).id
        other = a_ready_athlete(session).id

    generated(engine, one)

    with Session(engine) as session:
        assert planned_mondays(session, one) == [MONDAY]
        assert planned_mondays(session, other) == []
        assert newest_plan(session, other) is None


# --- the sports of the profile (step 10 of stage 3) ----------------------------------------


def a_ready_triathlete(
    session: Session,
    *,
    sports: Sequence[str] = ("bike", "run", "swim"),
    paces: bool = True,
    template: dict[Weekday, tuple[Window, ...]] = reference.TRIATHLON_TEMPLATE,
    methodology_id: str = POLARIZED,
) -> Athlete:
    """The reference triathlete of `tests.planner.reference` with everything Generate needs
    and no event: the profile's sports, the bike's FTP and LTHR, the run's threshold pace
    and the swim's CSS (unless `paces` is false), the triathlete's weekly template, limits
    and preferences, the Polarized file chosen, and a fresh sync."""
    athlete = an_athlete(session)
    athlete.sports = list(sports)
    a_threshold(session, athlete, "ftp", 250.0, THRESHOLDS_FROM)
    a_threshold(session, athlete, "lthr", 160.0, THRESHOLDS_FROM)
    if paces:
        a_threshold(session, athlete, "threshold_pace", 270.0, THRESHOLDS_FROM, sport="run")
        a_threshold(session, athlete, "css", 105.0, THRESHOLDS_FROM, sport="swim")
    the_template(session, athlete, template)
    preferences = reference.TRIATHLON_PREFERENCES
    session.add(
        PlanningSetting(
            athlete_id=athlete.id,
            max_sessions_per_day=reference.TRIATHLON_LIMITS.max_sessions_per_day,
            weekly_minutes_max=reference.TRIATHLON_LIMITS.weekly_minutes_max,
            long_ride_day=preferences.long_ride_day,
            rest_day=preferences.rest_day,
            easy_rides=preferences.easy_rides,
            long_run_day=preferences.long_run_day,
            methodology_id=methodology_id,
        )
    )
    synced(session, athlete)
    return athlete


@pytest.fixture
def triathlete_id(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_ready_triathlete(session).id


@pytest.fixture
def triathlete_with_a_series(engine: Engine) -> uuid.UUID:
    """The ready triathlete with a series of the three sports to today, Wednesday the
    13th: 450 a week over the four weeks before the 18th (250 of the bike, 130 of the
    run, 70 of the swim), and a fitness of 35 + 17 + 8 = 60 today, as the reference
    triathlete's (all made up)."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_triathlete(session)
        for monday in (date(2026, 12, 21), date(2026, 12, 28), JAN_4):
            a_day(session, athlete, monday + timedelta(days=1), 250.0, sport="bike")
            a_day(session, athlete, monday + timedelta(days=2), 130.0, sport="run")
            a_day(session, athlete, monday + timedelta(days=3), 70.0, sport="swim")
        a_day(session, athlete, date(2027, 1, 12), 250.0, sport="bike")
        a_day(session, athlete, TODAY, 130.0, fitness=17.0, sport="run")
        a_day(session, athlete, TODAY, 0.0, fitness=35.0, sport="bike")
        a_day(session, athlete, TODAY, 0.0, fitness=8.0, sport="swim")
        return athlete.id


def test_generate_reads_the_profiles_sports_and_their_thresholds(
    engine: Engine, triathlete_id: uuid.UUID
) -> None:
    inputs = inputs_of(engine, triathlete_id)

    assert inputs.sports == ("bike", "run", "swim")
    assert inputs.snapshot == reference.TRIATHLON_SNAPSHOT
    assert inputs.preferences == reference.TRIATHLON_PREFERENCES
    assert inputs.limits == reference.TRIATHLON_LIMITS


def test_the_swims_heart_rates_are_not_in_the_plans_snapshot(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        # The swim's LTHR and maximum heart rate (step 4 of stage 3), which no plan
        # reads: a swim is planned by its CSS.
        athlete = a_ready_triathlete(session)
        a_threshold(session, athlete, "lthr", 150.0, THRESHOLDS_FROM, sport="swim")
        a_threshold(session, athlete, "max_hr", 180.0, THRESHOLDS_FROM, sport="swim")
        athlete_id = athlete.id

    assert inputs_of(engine, athlete_id).snapshot == reference.TRIATHLON_SNAPSHOT


def test_the_paces_are_those_in_force_on_the_weeks_monday(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_triathlete(session)
        # Written by hand from days to come: from Saturday the 16th, which holds on
        # the Monday, and from the week's Wednesday, which does not.
        a_threshold(session, athlete, "threshold_pace", 265.0, date(2027, 1, 16), sport="run")
        a_threshold(session, athlete, "threshold_pace", 250.0, date(2027, 1, 20), sport="run")
        a_threshold(session, athlete, "css", 102.5, date(2027, 1, 16), sport="swim")
        a_threshold(session, athlete, "css", 95.0, date(2027, 1, 20), sport="swim")
        athlete_id = athlete.id

    snapshot = inputs_of(engine, athlete_id).snapshot

    assert (snapshot.threshold_pace, snapshot.css) == (265.0, 102.5)


def test_a_sport_not_planned_puts_no_threshold_in_the_snapshot(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        # The bike alone in the profile, with a threshold pace and a CSS confirmed.
        athlete = a_ready_triathlete(session, sports=("bike",))
        bike_alone = athlete.id
        # The run and the swim, with the bike's FTP and LTHR confirmed.
        athlete = a_ready_triathlete(session, sports=("run", "swim"))
        no_bike = athlete.id

    assert inputs_of(engine, bike_alone).snapshot == Snapshot(ftp=250.0, lthr=160.0)
    assert inputs_of(engine, bike_alone).sports == ("bike",)
    assert inputs_of(engine, no_bike).snapshot == Snapshot(
        ftp=None, lthr=None, threshold_pace=270.0, css=105.0
    )


def test_a_triathletes_week_is_stored_with_runs_and_swims_and_read_back(
    engine: Engine, triathlete_with_a_series: uuid.UUID
) -> None:
    athlete_id = triathlete_with_a_series
    inputs = inputs_of(engine, athlete_id)
    # 450 in each of the four weeks: 250 + 130 + 70, the last 250 + 130 done to today.
    assert inputs.reference_load == 450.0
    made = made_from(inputs)

    plan_id = generated(engine, athlete_id)

    _, read_back = week_read_back(engine, athlete_id, MONDAY)
    assert read_back == made.built.week.sessions
    assert {one.sport for one in read_back} == {"bike", "run", "swim"}
    with Session(engine) as session:
        plan = session.get_one(Plan, plan_id)
        # Beside the copy, what the weekly rules changed: nothing (step 7 of stage 4).
        assert plan.parameters == parameters(made) | {"rules_changed": []}
        assert plan.parameters["sports"] == ["bike", "run", "swim"]
        rows = session.scalars(
            select(PlannedSessionRow)
            .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
            .where(PlanWeek.plan_id == plan_id)
        ).all()
    environments = {(row.sport, row.environment) for row in rows}
    assert {sport for sport, _ in environments} == {"bike", "run", "swim"}
    # A swim goes to the pool alone (spec R51).
    assert {environment for sport, environment in environments if sport == "swim"} == {"pool"}
    for row in rows:
        assert row.steps == steps_to_json(
            next(
                one
                for one in read_back
                if one.start == row.start_time and one.day == row.local_date
            ).steps
        )
        assert row.snapshot == snapshot_to_json(reference.TRIATHLON_SNAPSHOT)
        flat = [
            step for item in row.steps for step in (item["steps"] if "repeat" in item else [item])
        ]
        if row.sport == "swim":
            # Against the CSS: an offset, never a fraction.
            assert all(step["anchor"] == "css" and "offset" in step for step in flat)
            assert not any("fraction" in step for step in flat)
        if row.sport == "run":
            assert all(step["anchor"] == "threshold_pace" for step in flat)


def test_missing_paces_and_windows_of_planned_sports_refuse_generate(engine: Engine) -> None:
    bike_only = {
        weekday: tuple(Window(start=one.start, end=one.end, sports=("bike",)) for one in windows)
        for weekday, windows in reference.TEMPLATE.items()
    }
    with Session(engine) as session, session.begin():
        athlete_id = a_ready_triathlete(session, paces=False, template=bike_only).id

    sentence = refusal_of(engine, athlete_id)

    assert sentence == (
        "A week with runs cannot be planned without a threshold pace."
        " A week with swims cannot be planned without a CSS."
        " No window of the weekly template allows the run."
        " No window of the weekly template allows the swim."
    )
    assert nothing_stored(engine)


def test_the_load_and_fitness_are_of_the_planned_sports_series_added_up(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        # The bike and the run planned; the swim is not, and its series is not read.
        athlete = a_ready_triathlete(session, sports=("bike", "run"))
        synced(session, athlete, THURSDAY_NOW)
        for day, sport, load in (
            (date(2026, 12, 22), "bike", 100.0),
            (date(2026, 12, 26), "run", 50.0),
            (date(2026, 12, 29), "bike", 120.0),
            (date(2027, 1, 2), "run", 80.0),
            (date(2027, 1, 2), "swim", 500.0),
            (date(2027, 1, 5), "bike", 90.0),
            (date(2027, 1, 9), "run", 100.0),
            (date(2027, 1, 12), "bike", 80.0),
        ):
            a_day(session, athlete, day, load, sport=sport)
        # Thursday the 14th, the series' last day.
        a_day(session, athlete, THURSDAY, 0.0, fitness=30.0, sport="bike")
        a_day(session, athlete, THURSDAY, 30.0, fitness=10.0, sport="run")
        a_day(session, athlete, THURSDAY, 0.0, fitness=20.0, sport="swim")
        a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            # Tuesday is in the series and is not counted.
            (
                ride(date(2027, 1, 12), 99.0),
                ride(date(2027, 1, 15), 60.0),
                ride(date(2027, 1, 16), 70.0),
            ),
            made_at=datetime(2027, 1, 11, 9, 0, tzinfo=UTC),
        )
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id, THURSDAY_NOW)

    assert inputs.series_last_day == THURSDAY
    # The 4 weeks before the 18th, the bike's and the run's loads added up:
    # 21 to 27 December: 100 + 50 = 150.
    # 28 December to 3 January: 120 + 80 = 200 (the swim's 500 is not read).
    # 4 to 10 January: 90 + 100 = 190.
    # 11 to 17 January: 80 + 0 + 30 done to Thursday, then 60 + 70 planned = 240.
    assert inputs.reference_load == 240.0
    # Fitness on Thursday 30 + 10 = 40 (the swim's 20 is not read), carried over
    # Friday's 60, Saturday's 70 and nothing on Sunday:
    # Friday   40.0      + (60 - 40.0)      x k = 40.470566
    # Saturday 40.470566 + (70 - 40.470566) x k = 41.165340
    # Sunday   41.165340 + (0  - 41.165340) x k = 40.196793
    expected = step_of_fitness(step_of_fitness(step_of_fitness(40.0, 60.0), 70.0), 0.0)
    assert expected == pytest.approx(40.196793, abs=1e-6)
    assert inputs.fitness == pytest.approx(expected, rel=1e-12)


def test_a_series_that_reaches_the_sunday_adds_the_planned_sports_fitness(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_triathlete(session)
        synced(session, athlete, MONDAY_NOW)
        a_day(session, athlete, date(2027, 1, 17), 100.0, fitness=42.5, sport="bike")
        a_day(session, athlete, date(2027, 1, 17), 20.0, fitness=12.0, sport="run")
        a_day(session, athlete, date(2027, 1, 17), 10.0, fitness=4.5, sport="swim")
        a_day(session, athlete, MONDAY, 0.0, fitness=41.5, sport="bike")
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id, MONDAY_NOW)

    # 42.5 + 12.0 + 4.5 on Sunday the 17th.
    assert inputs.fitness == 59.0
    assert inputs.series_last_day == MONDAY


def test_a_bike_plan_with_only_another_sports_series_counts_the_bike_as_zero_to_its_end(
    engine: Engine,
) -> None:
    # The bike alone is planned and only the run has a series, to Thursday. The bike
    # adds nothing up to the series' last day, and what is planned after it is counted.
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        synced(session, athlete, THURSDAY_NOW)
        a_day(session, athlete, date(2027, 1, 12), 300.0, fitness=40.0, sport="run")
        a_day(session, athlete, THURSDAY, 0.0, fitness=38.0, sport="run")
        a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            (ride(date(2027, 1, 12), 99.0), ride(date(2027, 1, 15), 60.0)),
            made_at=datetime(2027, 1, 11, 9, 0, tzinfo=UTC),
        )
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id, THURSDAY_NOW)

    assert inputs.series_last_day == THURSDAY
    # 11 to 17 January: nothing of the bike done to Thursday, then 60 planned on Friday.
    assert inputs.reference_load == 60.0
    # From 0 on Thursday, over Friday's 60: 60 x k, then two days of nothing.
    expected = step_of_fitness(step_of_fitness(step_of_fitness(0.0, 60.0), 0.0), 0.0)
    assert inputs.fitness == pytest.approx(expected, rel=1e-12)


# --- bricks (the brick step of stage 3) ------------------------------------------------------


def test_a_bricks_legs_are_stored_with_their_places_and_read_back_as_legs(
    engine: Engine, triathlete_with_a_series: uuid.UUID
) -> None:
    athlete_id = triathlete_with_a_series
    with Session(engine) as session, session.begin():
        setting = session.scalars(
            select(PlanningSetting).where(PlanningSetting.athlete_id == athlete_id)
        ).one()
        # Sunday 07:00 to 10:00 allows every sport: a ride and then a run.
        setting.bricks = {"sun": "bike_run"}
        # A week before with no leg: with no brief the week holds its bricks
        # every second week, and none with no generated week before it.
        a_stored_week(
            session,
            session.get_one(Athlete, athlete_id),
            THIS_MONDAY,
            (ride(date(2027, 1, 12), 40.0),),
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
        )
    made = made_from(inputs_of(engine, athlete_id))
    built_legs = [one for one in made.built.week.sessions if one.brick is not None]
    assert [(one.day, one.sport, one.brick) for one in built_legs] == [
        (date(2027, 1, 24), "bike", 1),
        (date(2027, 1, 24), "run", 2),
    ]

    plan_id = generated(engine, athlete_id)

    _, read_back = week_read_back(engine, athlete_id, MONDAY)
    assert read_back == made.built.week.sessions
    with Session(engine) as session:
        plan = session.get_one(Plan, plan_id)
        assert plan.parameters["preferences"]["bricks"] == [["sun", "bike_run"]]
        rows = session.scalars(
            select(PlannedSessionRow)
            .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
            .where(PlanWeek.plan_id == plan_id)
            .order_by(PlannedSessionRow.local_date, PlannedSessionRow.start_time)
        ).all()
    assert [(row.local_date, row.sport, row.brick_leg) for row in rows if row.brick_leg] == [
        (date(2027, 1, 24), "bike", 1),
        (date(2027, 1, 24), "run", 2),
    ]
    assert all(row.brick_leg is None for row in rows if row.local_date != date(2027, 1, 24))


# --- sessions edited (step 11 of stage 3) ----------------------------------------------------
#
# Nothing writes `origin`, `locked` or `status` but their defaults yet: these
# tests set them on the rows directly, as the commands will.


def mark(session: Session, plan: Plan, load: float, **columns: Any) -> None:
    """Set columns of the session of `plan` whose planned load is `load`, as an edit would."""
    row = session.scalars(
        select(PlannedSessionRow)
        .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
        .where(PlanWeek.plan_id == plan.id, PlannedSessionRow.planned_load == load)
    ).one()
    for name, value in columns.items():
        setattr(row, name, value)
    session.flush()


def test_a_generated_week_lists_a_skipped_session_and_not_a_deleted_one(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        plan = a_stored_week(
            session,
            athlete,
            MONDAY,
            (
                ride(date(2027, 1, 19), 30.0),
                ride(date(2027, 1, 20), 40.0),
                ride(date(2027, 1, 21), 45.0),
            ),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )
        mark(session, plan, 40.0, status="skipped")
        mark(session, plan, 45.0, status="deleted")

        (week,) = generated_weeks(session, athlete.id, MONDAY, MONDAY)

        assert [row.planned_load for row in week.rows] == [30.0, 40.0]
        assert [row.planned_load for row in week.standing] == [30.0]
        assert week.edited


@pytest.mark.parametrize(
    ("columns", "edited"),
    [
        ({}, False),
        # Locked alone is no edit: the commands lock what they change.
        ({"locked": True}, False),
        ({"origin": "manual"}, True),
        ({"status": "skipped"}, True),
        ({"status": "deleted"}, True),
    ],
)
def test_a_week_is_edited_when_a_session_is_manual_or_not_planned(
    engine: Engine, columns: dict[str, Any], edited: bool
) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        plan = a_stored_week(
            session,
            athlete,
            MONDAY,
            (ride(date(2027, 1, 19), 30.0), ride(date(2027, 1, 20), 40.0)),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )
        mark(session, plan, 40.0, **columns)

        (week,) = generated_weeks(session, athlete.id, MONDAY, MONDAY)

        assert week.edited == edited


def test_planned_loads_sum_only_the_sessions_that_stand(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        plan = a_stored_week(
            session,
            athlete,
            MONDAY,
            (
                ride(date(2027, 1, 19), 30.0, time(6, 0)),
                ride(date(2027, 1, 19), 25.0, time(18, 0)),
                ride(date(2027, 1, 20), 40.0),
                ride(date(2027, 1, 21), 45.0),
                ride(date(2027, 1, 22), 35.0),
            ),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )
        mark(session, plan, 25.0, status="skipped")
        mark(session, plan, 40.0, status="deleted")
        mark(session, plan, 35.0, origin="manual", locked=True)

        found = planned_loads(session, athlete.id, MONDAY, date(2027, 1, 24))

    # Tuesday the 19th: 30 alone, the skipped 25 left out. Wednesday the 20th
    # holds only a deleted session: no day. Thursday 45. Friday's 35 was changed
    # by hand and stands: it counts.
    assert found == {date(2027, 1, 19): 30.0, date(2027, 1, 21): 45.0, date(2027, 1, 22): 35.0}


def test_planned_totals_add_up_what_stands_of_each_generated_week(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        # An earlier plan of the 18th, which the next one replaced.
        a_stored_week(
            session,
            athlete,
            MONDAY,
            (ride(date(2027, 1, 19), 90.0),),
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
        )
        plan = a_stored_week(
            session,
            athlete,
            MONDAY,
            (
                ride(date(2027, 1, 19), 30.0, time(6, 0)),
                ride(date(2027, 1, 19), 25.5, time(18, 0)),
                ride(date(2027, 1, 20), 40.0),
                ride(date(2027, 1, 21), 45.0),
                ride(date(2027, 1, 22), 35.0),
            ),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )
        mark(session, plan, 40.0, status="skipped")
        mark(session, plan, 45.0, status="deleted")
        mark(session, plan, 35.0, origin="manual", locked=True)
        # Every session of the 25th was deleted.
        emptied = a_stored_week(
            session,
            athlete,
            NEXT_MONDAY,
            (ride(date(2027, 1, 26), 60.0),),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )
        mark(session, emptied, 60.0, status="deleted")
        # The week of the 4th is outside the period asked for; no plan made that of the 11th.
        a_stored_week(
            session,
            athlete,
            JAN_4,
            (ride(date(2027, 1, 5), 70.0),),
            made_at=datetime(2027, 1, 3, 9, 0, tzinfo=UTC),
        )

        found = planned_totals(session, athlete.id, THIS_MONDAY, NEXT_MONDAY)

    # Of the 18th's newest plan: three rides of 600 s, 30 + 25.5 + 35.
    assert found == {
        MONDAY: PlannedTotal(sessions=3, seconds=1800, load=90.5),
        NEXT_MONDAY: PlannedTotal(sessions=0, seconds=0, load=0.0),
    }


def test_planned_totals_take_two_queries_whatever_the_period(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        for monday in (JAN_4, THIS_MONDAY, MONDAY, NEXT_MONDAY):
            a_stored_week(
                session,
                athlete,
                monday,
                (ride(monday, 30.0),),
                made_at=datetime(2027, 1, 3, 9, 0, tzinfo=UTC),
            )
        athlete_id = athlete.id
        asked: list[str] = []

        def counted(_connection: Any, _cursor: Any, statement: str, *_rest: Any) -> None:
            asked.append(statement)

        event.listen(engine, "before_cursor_execute", counted)
        try:
            assert len(planned_totals(session, athlete_id, JAN_4, NEXT_MONDAY)) == 4
        finally:
            event.remove(engine, "before_cursor_execute", counted)

    assert len(asked) == 2


def test_planned_zones_add_up_what_stands_of_each_generated_week(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        # An earlier plan of the 18th, which the next one replaced.
        a_stored_week(
            session,
            athlete,
            MONDAY,
            (ride(date(2027, 1, 19), 90.0),),
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
        )
        plan = a_stored_week(
            session,
            athlete,
            MONDAY,
            tuple(ride(date(2027, 1, day), float(day)) for day in (19, 20, 21, 22, 23)),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )
        mark(session, plan, 19.0, time_in_zones={"low": 1000, "moderate": 200, "high": 30})
        mark(session, plan, 20.0, time_in_zones={"low": 500, "moderate": 0, "high": 7})
        mark(session, plan, 21.0, sport="run", environment="outdoor")
        mark(session, plan, 21.0, time_in_zones={"low": 0, "moderate": 60, "high": 0})
        mark(session, plan, 22.0, status="skipped")
        mark(session, plan, 23.0, status="deleted")
        # Every session of the 25th was deleted: a generated week still.
        emptied = a_stored_week(
            session,
            athlete,
            NEXT_MONDAY,
            (ride(date(2027, 1, 26), 60.0),),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )
        mark(session, emptied, 60.0, status="deleted")
        athlete_id = athlete.id
        asked: list[str] = []

        def counted(_connection: Any, _cursor: Any, statement: str, *_rest: Any) -> None:
            asked.append(statement)

        event.listen(engine, "before_cursor_execute", counted)
        try:
            found = planned_zones(session, athlete_id, THIS_MONDAY, NEXT_MONDAY)
        finally:
            event.remove(engine, "before_cursor_execute", counted)

        assert planned_zones(session, athlete_id, THIS_MONDAY, THIS_MONDAY) == {}

    assert found == {
        MONDAY: PlannedZones(
            methodology_id=POLARIZED,
            methodology_hash=HASH,
            phase="base",
            by_sport={"bike": TimeInZones(1500, 200, 37), "run": TimeInZones(0, 60, 0)},
        ),
        NEXT_MONDAY: PlannedZones(
            methodology_id=POLARIZED, methodology_hash=HASH, phase="base", by_sport={}
        ),
    }
    assert len(asked) == 2


def test_planned_totals_count_only_the_week_the_plan_generated(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        plan = a_stored_week(
            session,
            athlete,
            MONDAY,
            (ride(date(2027, 1, 19), 30.0),),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )
        # The outline's next week, which this plan did not generate, holding a session by hand.
        outlined = PlanWeek(
            plan_id=plan.id,
            week_start=NEXT_MONDAY,
            phase="base",
            kind="build",
            planned_days=7,
            target_load=300.0,
            set_by="progression",
            limited_by="target",
            above_target=False,
        )
        session.add(outlined)
        session.flush()
        row = session.scalars(select(PlannedSessionRow)).one()
        session.execute(
            insert(PlannedSessionRow).values(
                **{
                    column.key: getattr(row, column.key)
                    for column in PlannedSessionRow.__table__.columns
                    if column.key not in ("id", "plan_week_id", "local_date", "created_at")
                },
                id=uuid.uuid4(),
                plan_week_id=outlined.id,
                local_date=date(2027, 1, 26),
            )
        )

        found = planned_totals(session, athlete.id, MONDAY, NEXT_MONDAY)
        zones = planned_zones(session, athlete.id, MONDAY, NEXT_MONDAY)

    assert {monday: total.sessions for monday, total in found.items()} == {MONDAY: 1}
    assert list(zones) == [MONDAY]


def test_planned_totals_are_the_athletes_own(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete, another = an_athlete(session), an_athlete(session)
        a_stored_week(
            session,
            athlete,
            MONDAY,
            (ride(date(2027, 1, 19), 30.0),),
            made_at=datetime(2027, 1, 12, 9, 0, tzinfo=UTC),
        )

        assert planned_totals(session, another.id, MONDAY, MONDAY) == {}


def test_the_week_before_is_read_with_only_its_sessions_that_stand(engine: Engine) -> None:
    standing = (ride(date(2027, 1, 12), 40.0), ride(date(2027, 1, 16), 90.0, time(7, 0)))
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        plan = a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            (*standing, ride(date(2027, 1, 13), 55.0), ride(date(2027, 1, 14), 65.0)),
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
            first_position=1,
        )
        mark(session, plan, 55.0, status="skipped")
        mark(session, plan, 65.0, status="deleted")
        athlete_id, plan_id = athlete.id, plan.id

    assert inputs_of(engine, athlete_id).before == Before(
        plan=str(plan_id), position=1, sessions=standing
    )


def lock_one(engine: Engine, plan_id: uuid.UUID, **columns: Any) -> None:
    """Lock the first session of the plan's week, with any other columns given."""
    with Session(engine) as session, session.begin():
        row = session.scalars(
            select(PlannedSessionRow)
            .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
            .where(PlanWeek.plan_id == plan_id)
            .order_by(PlannedSessionRow.local_date, PlannedSessionRow.start_time)
            .limit(1)
        ).one()
        row.origin = "manual"
        row.locked = True
        for name, value in columns.items():
            setattr(row, name, value)


@pytest.mark.parametrize("replace", [False, True])
def test_a_week_that_holds_a_locked_session_is_not_generated_again_whatever_replace_says(
    engine: Engine, athlete_id: uuid.UUID, an_input_changed: uuid.UUID, replace: bool
) -> None:
    lock_one(engine, an_input_changed)
    stored = counts(engine)
    rows = every_row_of(engine, an_input_changed)

    sentence = refusal_of(engine, athlete_id, NOW + timedelta(hours=1), replace=replace)

    assert sentence == HOLDS_LOCKED
    assert counts(engine) == stored
    assert every_row_of(engine, an_input_changed) == rows


@pytest.mark.parametrize("replace", [False, True])
def test_a_locked_session_that_was_deleted_holds_nothing_back(
    engine: Engine, athlete_id: uuid.UUID, an_input_changed: uuid.UUID, replace: bool
) -> None:
    lock_one(engine, an_input_changed, status="deleted")

    if replace:
        second = generated(engine, athlete_id, NOW + timedelta(hours=1), replace=True)
        assert second != an_input_changed
        assert counts(engine)["plan"] == 2
    else:
        assert refusal_of(engine, athlete_id, NOW + timedelta(hours=1)) == ALREADY_PLANNED


def test_a_skipped_locked_session_still_holds_its_week_back(
    engine: Engine, athlete_id: uuid.UUID, an_input_changed: uuid.UUID
) -> None:
    # Skipped is listed: it still holds the week.
    lock_one(engine, an_input_changed, status="skipped")

    assert refusal_of(engine, athlete_id, NOW + timedelta(hours=1), replace=True) == HOLDS_LOCKED


@pytest.mark.parametrize("replace", [False, True])
def test_the_same_inputs_on_a_week_changed_by_hand_and_locked_say_it_holds_a_lock(
    engine: Engine, athlete_id: uuid.UUID, replace: bool
) -> None:
    # Until step 12 of stage 3 the same inputs answered the holding plan, edited or
    # not. A session changed by hand makes the week edited, and an edited week goes
    # on to the refusals (decided by the athlete on 2026-12-08, step 12 of stage 3):
    # not begun on Wednesday the 13th, then a locked session listed.
    first = generated(engine, athlete_id)
    lock_one(engine, first)
    stored = counts(engine)
    rows = every_row_of(engine, first)

    sentence = refusal_of(engine, athlete_id, NOW + timedelta(hours=1), replace=replace)

    assert sentence == HOLDS_LOCKED
    assert counts(engine) == stored
    assert every_row_of(engine, first) == rows


@pytest.mark.parametrize("replace", [False, True])
def test_a_week_begun_with_a_locked_session_says_it_has_begun(
    engine: Engine, on_a_monday: uuid.UUID, replace: bool
) -> None:
    athlete_id = on_a_monday
    first = generated(engine, athlete_id, MONDAY_NOW, week_start=MONDAY)
    lock_one(engine, first)
    with Session(engine) as session, session.begin():
        a_threshold(session, session.get_one(Athlete, athlete_id), "ftp", 260.0, TODAY)

    sentence = refusal_of(
        engine, athlete_id, MONDAY_NOW + timedelta(hours=1), week_start=MONDAY, replace=replace
    )

    # ALREADY_BEGUN comes first.
    assert sentence == ALREADY_BEGUN


# --- Generate again of an edited week (step 12 of stage 3) ------------------------------------
#
# Decided by the athlete on 2026-12-08, step 12 of stage 3: Generate again of a week
# that was edited makes it anew even from the same inputs, after the same refusals;
# a week not edited still answers the stored plan; a week that has begun stays
# refused. Each change goes through the editing store, as the screen's does.

# Half an hour after the week was generated on Wednesday the 13th, and before the
# Generate again an hour after it.
EDITED_AT = NOW + timedelta(minutes=30)


def listed_rows(
    engine: Engine, athlete_id: uuid.UUID, monday: date = MONDAY
) -> tuple[PlannedSessionRow, ...]:
    """The listed sessions of the week from `monday`, as its newest plan holds them."""
    with Session(engine, expire_on_commit=False) as session:
        (week,) = generated_weeks(session, athlete_id, monday, monday)
        return week.rows


def changed_by_hand(
    engine: Engine,
    athlete_id: uuid.UUID,
    commands: Sequence[Command],
    *,
    now: datetime = EDITED_AT,
    monday: date = MONDAY,
) -> None:
    """Preview the commands on the week from `monday`, then apply them with the token."""
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        token = preview_change(
            session, athlete, INSTALLED, shipped_threshold_tests(), now, monday, commands
        ).token
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, athlete_id)
        apply_change(
            session, athlete, INSTALLED, shipped_threshold_tests(), now, monday, commands, token
        )


def changes_of(engine: Engine, plan_id: uuid.UUID) -> list[tuple[Any, ...]]:
    """Every column of every `plan_change` row of the plan."""
    with Session(engine) as session:
        columns = [getattr(PlanChange, one.key) for one in PlanChange.__table__.columns]
        return sorted(
            (
                tuple(row)
                for row in session.execute(select(*columns).where(PlanChange.plan_id == plan_id))
            ),
            key=repr,
        )


def is_edited(engine: Engine, athlete_id: uuid.UUID, monday: date = MONDAY) -> bool:
    with Session(engine) as session:
        (week,) = generated_weeks(session, athlete_id, monday, monday)
        return week.edited


@pytest.fixture
def a_week_skipped(engine: Engine, athlete_id: uuid.UUID) -> uuid.UUID:
    """The week of the 18th generated, then its first session skipped by hand."""
    first = generated(engine, athlete_id)
    changed_by_hand(engine, athlete_id, [SkipSession(listed_rows(engine, athlete_id)[0].id)])
    assert is_edited(engine, athlete_id)
    return first


def test_an_edited_week_is_made_anew_from_the_same_inputs_when_asked_to_replace(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    first = generated(engine, athlete_id)
    _, as_generated = week_read_back(engine, athlete_id, MONDAY)
    skipped = listed_rows(engine, athlete_id)[0].id
    changed_by_hand(engine, athlete_id, [SkipSession(skipped)])
    rows = every_row_of(engine, first)
    changes = changes_of(engine, first)
    assert len(changes) == 1

    second = generated(engine, athlete_id, NOW + timedelta(hours=1), replace=True)

    assert second != first
    assert counts(engine)["plan"] == 2
    # The earlier plan, its sessions, the skipped one included, and its change are
    # as they were.
    assert every_row_of(engine, first) == rows
    assert changes_of(engine, first) == changes
    assert row_status(engine, skipped) == "skipped"
    # The week reads from the new plan, the session skipped before planned again.
    read_from, sessions = week_read_back(engine, athlete_id, MONDAY)
    assert read_from == second
    assert sessions == as_generated
    again = listed_rows(engine, athlete_id)
    assert {(one.status, one.origin, one.locked) for one in again} == {("planned", "engine", False)}
    assert not is_edited(engine, athlete_id)
    assert changes_of(engine, second) == []


def row_status(engine: Engine, session_id: uuid.UUID) -> str:
    with Session(engine) as session:
        return session.get_one(PlannedSessionRow, session_id).status


def test_the_same_replace_sent_again_answers_the_plan_it_stored(
    engine: Engine, athlete_id: uuid.UUID, a_week_skipped: uuid.UUID
) -> None:
    second = generated(engine, athlete_id, NOW + timedelta(hours=1), replace=True)
    stored = counts(engine)
    rows = every_row_of(engine, second)

    # Sent again, as a request with no answer is: the plan just stored was made from
    # the same inputs and its week is not edited.
    again = generated(engine, athlete_id, NOW + timedelta(hours=2), replace=True)

    assert again == second
    assert stored["plan"] == 2
    assert counts(engine) == stored
    assert every_row_of(engine, second) == rows


def test_a_week_whose_every_session_was_deleted_is_made_anew_with_its_sessions(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    first = generated(engine, athlete_id)
    _, as_generated = week_read_back(engine, athlete_id, MONDAY)
    assert as_generated
    # The removed week: every session deleted, in one change.
    every = listed_rows(engine, athlete_id)
    changed_by_hand(engine, athlete_id, [DeleteSession(one.id) for one in every])
    assert listed_rows(engine, athlete_id) == ()
    rows = every_row_of(engine, first)

    second = generated(engine, athlete_id, NOW + timedelta(hours=1), replace=True)

    assert second != first
    assert every_row_of(engine, first) == rows
    read_from, sessions = week_read_back(engine, athlete_id, MONDAY)
    assert read_from == second
    assert sessions == as_generated
    assert len(listed_rows(engine, athlete_id)) == len(every)


def test_an_edited_week_is_not_made_anew_unless_asked_to_replace(
    engine: Engine, athlete_id: uuid.UUID, a_week_skipped: uuid.UUID
) -> None:
    stored = counts(engine)
    rows = every_row_of(engine, a_week_skipped)
    changes = changes_of(engine, a_week_skipped)

    sentence = refusal_of(engine, athlete_id, NOW + timedelta(hours=1))

    assert sentence == ALREADY_PLANNED
    assert counts(engine) == stored
    assert every_row_of(engine, a_week_skipped) == rows
    assert changes_of(engine, a_week_skipped) == changes


@pytest.mark.parametrize("replace", [False, True])
def test_an_edited_week_that_has_begun_is_not_made_anew_whatever_replace_says(
    engine: Engine, on_a_monday: uuid.UUID, replace: bool
) -> None:
    athlete_id = on_a_monday
    first = generated(engine, athlete_id, MONDAY_NOW, week_start=MONDAY)
    # The week's last session, of a day still to come, skipped on Monday the 18th.
    last = listed_rows(engine, athlete_id)[-1]
    assert last.local_date > MONDAY
    changed_by_hand(engine, athlete_id, [SkipSession(last.id)], now=MONDAY_NOW)
    assert is_edited(engine, athlete_id)
    stored = counts(engine)
    rows = every_row_of(engine, first)

    sentence = refusal_of(
        engine, athlete_id, MONDAY_NOW + timedelta(hours=1), week_start=MONDAY, replace=replace
    )

    assert sentence == ALREADY_BEGUN
    assert counts(engine) == stored
    assert every_row_of(engine, first) == rows


@pytest.mark.parametrize("replace", [False, True])
def test_an_edited_week_with_a_session_moved_says_it_holds_a_lock(
    engine: Engine, athlete_id: uuid.UUID, replace: bool
) -> None:
    first = generated(engine, athlete_id)
    one = listed_rows(engine, athlete_id)[0]
    # Moved a quarter of an hour later on its own day: changed by hand and locked.
    later = (datetime.combine(one.local_date, one.start_time) + timedelta(minutes=15)).time()
    changed_by_hand(engine, athlete_id, [MoveSession(one.id, one.local_date, later)])
    stored = counts(engine)
    rows = every_row_of(engine, first)

    sentence = refusal_of(engine, athlete_id, NOW + timedelta(hours=1), replace=replace)

    # Before ALREADY_PLANNED when `replace` is false.
    assert sentence == HOLDS_LOCKED
    assert counts(engine) == stored
    assert every_row_of(engine, first) == rows


@pytest.mark.parametrize(
    "locks",
    [
        # Locked, then unlocked: the session is as Generate made it.
        [LockSession, UnlockSession],
        # Locked alone, on a week not begun.
        [LockSession],
    ],
)
@pytest.mark.parametrize("replace", [False, True])
def test_a_week_only_locked_is_not_edited_and_the_same_inputs_answer_its_plan(
    engine: Engine,
    athlete_id: uuid.UUID,
    locks: list[type[LockSession] | type[UnlockSession]],
    replace: bool,
) -> None:
    first = generated(engine, athlete_id)
    target = listed_rows(engine, athlete_id)[0].id
    for at, command in enumerate(locks):
        changed_by_hand(
            engine, athlete_id, [command(target)], now=EDITED_AT + timedelta(minutes=at)
        )
    # A lock alone is no edit (a ruling of step 11 of stage 3).
    assert is_edited(engine, athlete_id) is False
    stored = counts(engine)
    rows = every_row_of(engine, first)

    # The same file and the same inputs, the week not edited: the stored plan is the
    # answer before any refusal, so a lock alone holds nothing back and nothing is
    # written.
    again = generated(engine, athlete_id, NOW + timedelta(hours=1), replace=replace)

    assert again == first
    assert counts(engine) == stored
    assert every_row_of(engine, first) == rows


# --- the week brief (stage 3) ------------------------------------------------------------------

WHY = "A made-up reason"
# A brief of the cyclist's week, planned for the bike alone: a load of 200, the
# whole split on the bike, and a long ride of three hours.
A_BRIEF = WeekBrief(load=200.0, split={"bike": 100}, long={"bike": 10_800})
# A split of two sports for a plan of the bike alone: refused by its check.
A_BRIEF_REFUSED = WeekBrief(split={"bike": 50, "run": 50})


def brief_refusal_of(engine: Engine, athlete_id: uuid.UUID, brief: WeekBrief) -> BriefRefused:
    with pytest.raises(BriefRefused) as caught:
        generated(engine, athlete_id, brief=brief)
    return caught.value


def test_the_cyclists_week_may_carry_the_load_of_the_brief(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    # What the brief below is held against: a build week with no event and no
    # series, whose most, the ramp's, is above 200 (and the ceiling's above that).
    reading = brief_reading(inputs_of(engine, athlete_id))
    assert reading.first.kind == "build"
    assert reading.first.most is not None
    assert reading.first.most >= 200.0


def test_generate_with_a_brief_stores_it_and_a_target_set_by_it(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    plan_id = generated(engine, athlete_id, brief=A_BRIEF, why=WHY)

    with Session(engine) as session:
        plan = session.get_one(Plan, plan_id)
        assert plan.parameters["brief"] == {
            "load": 200.0,
            "split": {"bike": 100},
            "long": {"bike": 10_800},
        }
        assert (plan.parameters["brief_by"], plan.parameters["brief_why"]) == ("athlete", WHY)
        first = session.scalars(
            select(PlanWeek).where(PlanWeek.plan_id == plan_id, PlanWeek.week_start == MONDAY)
        ).one()
        assert (first.set_by, first.target_load) == ("brief", 200.0)
    # One key session and one easy ride, on Saturday, the long ride's day: the
    # first easy slot of the bike, which lasts the three hours asked.
    _, sessions = week_read_back(engine, athlete_id, MONDAY)
    assert [(one.day, one.seconds) for one in sessions if not one.key] == [
        (date(2027, 1, 23), 10_800)
    ]


def test_a_brief_refused_raises_its_case_and_sentence_and_stores_nothing(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    refused = brief_refusal_of(engine, athlete_id, A_BRIEF_REFUSED)

    assert refused.case == "split_not_the_sports"
    assert refused.sentence == "The split names every sport of this week's plan, and no other"
    assert str(refused) == refused.sentence
    assert nothing_stored(engine)
    inputs = dataclasses.replace(inputs_of(engine, athlete_id), brief=A_BRIEF_REFUSED)
    assert make_plan(inputs) == BriefRefusal("split_not_the_sports")


def test_what_is_missing_is_refused_before_the_brief(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id

    with pytest.raises(Refused) as caught:
        generated(engine, athlete_id, brief=A_BRIEF_REFUSED)

    assert caught.value.sentence.endswith("No methodology is chosen.")
    assert nothing_stored(engine)


def test_the_brief_is_refused_before_the_week(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        # Every day of the week the athlete cannot train: no window for a key session.
        for day in week_of(MONDAY).days:
            an_override(session, athlete, day, [])
        athlete_id = athlete.id

    assert brief_refusal_of(engine, athlete_id, A_BRIEF_REFUSED).case == "split_not_the_sports"
    # A brief that passes reaches the week, which is refused.
    with pytest.raises(Refused) as caught:
        generated(engine, athlete_id, brief=WeekBrief(split={"bike": 100}))
    assert caught.value.sentence == "No window of the week is long enough for a key session."
    assert nothing_stored(engine)


def test_the_same_brief_twice_stores_one_plan_whatever_why(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    first = generated(engine, athlete_id, brief=A_BRIEF, why=WHY)
    stored = counts(engine)

    again = generated(engine, athlete_id, NOW + timedelta(hours=1), brief=A_BRIEF, why=WHY)
    other_why = generated(engine, athlete_id, NOW + timedelta(hours=2), brief=A_BRIEF, why=None)

    assert again == first
    assert other_why == first
    assert counts(engine) == stored


def filled(engine: Engine, plan_id: uuid.UUID) -> tuple[BriefBy, str | None] | None:
    """Who filled the brief of the stored plan and why, as its copy reads back."""
    with Session(engine) as session:
        return brief_filled(session.get_one(Plan, plan_id).parameters)


def test_a_brief_the_coach_filled_is_stored_and_read_back_as_the_coachs(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    plan_id = generated(engine, athlete_id, brief=A_BRIEF, why=WHY, by="coach")

    with Session(engine) as session:
        plan = session.get_one(Plan, plan_id)
        assert (plan.parameters["brief_by"], plan.parameters["brief_why"]) == ("coach", WHY)
    assert filled(engine, plan_id) == ("coach", WHY)


@pytest.mark.parametrize(("first", "then"), [("athlete", "coach"), ("coach", "athlete")])
def test_the_same_brief_filled_by_the_other_stores_nothing_and_stays_whose_it_was(
    engine: Engine, athlete_id: uuid.UUID, first: BriefBy, then: BriefBy
) -> None:
    # Who filled a brief and why are not compared (`NOT_COMPARED`), so the same brief
    # filled by the other answers the plan stored, which keeps who filled it first.
    plan_id = generated(engine, athlete_id, brief=A_BRIEF, why=WHY, by=first)
    stored = counts(engine)

    again = generated(
        engine,
        athlete_id,
        NOW + timedelta(hours=1),
        brief=A_BRIEF,
        why="Another made-up reason",
        by=then,
    )

    assert again == plan_id
    assert counts(engine) == stored
    assert filled(engine, plan_id) == (first, WHY)


# --- a load taken as typed (decided by the athlete on 2026-12-11; the coach's brief too since
# step C4 of the coach) ---------------------------------------------------------------------


def typed_load(engine: Engine, athlete_id: uuid.UUID) -> float:
    """A tenth above the most of the cyclist's week: with no series its fitness is 0, and the
    ramp of the Polarized file sets that most, under the ceiling, the progression's target
    under both."""
    reading = brief_reading(inputs_of(engine, athlete_id))
    first = reading.first
    assert first.kind == "build"
    assert first.most is not None
    assert first.most < reading.ceilings[reading.outline.weeks[0].phase]
    return 1.1 * first.most


def test_the_athletes_load_above_the_most_is_stored_with_the_ramps_warning(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    typed = typed_load(engine, athlete_id)
    brief = WeekBrief(load=typed)
    made = made_from(dataclasses.replace(inputs_of(engine, athlete_id), brief=brief))
    assert made.load_as_typed
    assert [one.invariant for one in made.built.warnings] == ["W-RAMP"]

    plan_id = generated(engine, athlete_id, brief=brief)

    with Session(engine) as session:
        plan = session.get_one(Plan, plan_id)
        # The copy, and beside it the warning the week brought, as a change stores one.
        assert plan.parameters["load_as_typed"] is True
        assert plan.parameters["warnings"] == [
            violation_to_json(one, True) for one in made.built.warnings
        ]
        assert {key: one for key, one in plan.parameters.items() if key != "warnings"} == (
            parameters(made) | {"rules_changed": []}
        )
        first = session.scalars(
            select(PlanWeek).where(PlanWeek.plan_id == plan_id, PlanWeek.week_start == MONDAY)
        ).one()
        assert (first.set_by, first.target_load) == ("brief", typed)
        # The week with no change reads back with it, where a week's warnings are read.
        (found,) = generated_week(session, plan).warnings
        assert (found.invariant, found.case, found.where.week_first_day, found.new) == (
            "W-RAMP",
            "above_max",
            MONDAY,
            True,
        )
        assert warnings_of(session, [plan_id]) == {plan_id: (found,)}


def test_the_same_load_taken_as_typed_twice_stores_one_plan(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    brief = WeekBrief(load=typed_load(engine, athlete_id))
    first = generated(engine, athlete_id, brief=brief)
    stored = counts(engine)

    again = generated(engine, athlete_id, NOW + timedelta(hours=1), brief=brief)

    assert again == first
    assert counts(engine) == stored


def test_the_coachs_load_above_the_most_is_stored_with_the_ramps_warning(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    # Once refused with load_above_most and nothing stored; since step C4 of the coach
    # (contract section 7, closing R240) the coach's brief is taken as the athlete's.
    typed = typed_load(engine, athlete_id)
    brief = WeekBrief(load=typed)
    made = made_from(
        dataclasses.replace(inputs_of(engine, athlete_id), brief=brief, brief_by="coach")
    )
    assert made.load_as_typed

    plan_id = generated(engine, athlete_id, brief=brief, why=WHY, by="coach")

    with Session(engine) as session:
        plan = session.get_one(Plan, plan_id)
        assert plan.parameters["load_as_typed"] is True
        assert plan.parameters["brief_by"] == "coach"
        assert plan.parameters["warnings"] == [
            violation_to_json(one, True) for one in made.built.warnings
        ]
        (found,) = generated_week(session, plan).warnings
        assert (found.invariant, found.case, found.new) == ("W-RAMP", "above_max", True)
        assert warnings_of(session, [plan_id]) == {plan_id: (found,)}


def test_a_load_within_the_most_stores_no_warning(engine: Engine, athlete_id: uuid.UUID) -> None:
    plan_id = generated(engine, athlete_id, brief=A_BRIEF, why=WHY)

    with Session(engine) as session:
        plan = session.get_one(Plan, plan_id)
        assert "warnings" not in plan.parameters
        assert "load_as_typed" not in plan.parameters
        assert generated_week(session, plan).warnings == ()
        assert warnings_of(session, [plan_id]) == {}


def test_after_a_change_the_warnings_are_the_changes(engine: Engine, athlete_id: uuid.UUID) -> None:
    # A lock changes no load. The change judges the whole week again: W-RAMP is still
    # there, found before the change too, so not new, and it is the change's warning
    # that is read now, not the one stored with the plan.
    plan_id = generated(engine, athlete_id, brief=WeekBrief(load=typed_load(engine, athlete_id)))
    first = listed_rows(engine, athlete_id)[0]

    changed_by_hand(engine, athlete_id, [LockSession(session=first.id)])

    with Session(engine) as session:
        warnings = generated_week(session, session.get_one(Plan, plan_id)).warnings
    assert [(one.invariant, one.new) for one in warnings] == [("W-RAMP", False)]


def test_another_brief_stores_a_second_plan_when_asked_to_replace(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    first = generated(engine, athlete_id, brief=A_BRIEF, why=WHY)
    other = WeekBrief(load=150.0, keys=(KeyChoice("bike_long_intervals"),))

    with pytest.raises(Refused) as caught:
        generated(engine, athlete_id, NOW + timedelta(hours=1), brief=other)
    assert caught.value.sentence == ALREADY_PLANNED
    second = generated(engine, athlete_id, NOW + timedelta(hours=1), brief=other, replace=True)

    assert second != first
    assert counts(engine)["plan"] == 2
    with Session(engine) as session:
        plan = session.get_one(Plan, second)
        assert plan.parameters["brief"] == {
            "load": 150.0,
            "keys": [{"template": "bike_long_intervals", "level": None}],
        }
        assert plan.parameters["brief_why"] is None
    _, sessions = week_read_back(engine, athlete_id, MONDAY)
    assert [one.template_id for one in sessions if one.key] == ["bike_long_intervals"]


def legs_of(engine: Engine, athlete_id: uuid.UUID, monday: date) -> list[tuple[date, str, int]]:
    _, sessions = week_read_back(engine, athlete_id, monday)
    return [(one.day, one.sport, one.brick) for one in sessions if one.brick is not None]


def test_with_no_brief_the_bricks_come_every_second_week_from_the_second(
    engine: Engine, triathlete_with_a_series: uuid.UUID
) -> None:
    athlete_id = triathlete_with_a_series
    with Session(engine) as session, session.begin():
        setting = session.scalars(
            select(PlanningSetting).where(PlanningSetting.athlete_id == athlete_id)
        ).one()
        # Sunday 07:00 to 10:00 allows every sport: a ride and then a run.
        setting.bricks = {"sun": "bike_run"}

    plans = [generated(engine, athlete_id)]
    for weeks, monday in ((1, NEXT_MONDAY), (2, NEXT_MONDAY + timedelta(days=7))):
        # A week later, after a sync that day, Generate makes the next week.
        later = NOW + timedelta(days=7 * weeks)
        with Session(engine) as session, session.begin():
            synced(session, session.get_one(Athlete, athlete_id), later)
        plans.append(generated(engine, athlete_id, later, week_start=monday))

    # The first week has no generated week before it: no brick.
    assert legs_of(engine, athlete_id, MONDAY) == []
    # Sunday 31 January: a ride and then a run.
    assert legs_of(engine, athlete_id, NEXT_MONDAY) == [
        (date(2027, 1, 31), "bike", 1),
        (date(2027, 1, 31), "run", 2),
    ]
    assert legs_of(engine, athlete_id, NEXT_MONDAY + timedelta(days=7)) == []
    with Session(engine) as session:
        copies = [session.get_one(Plan, one).parameters for one in plans]
    assert [one["bricks_asked"] for one in copies] == [[], [["sun", "bike_run"]], []]
    assert all(one["preferences"]["bricks"] == [["sun", "bike_run"]] for one in copies)
    assert all("brief" not in one for one in copies)


# --- the levels last planned (the week brief, stage 3) ---------------------------------------
#
# A key session's level, when the brief does not set it, is the level that template
# was last planned at, else its first (decided by the athlete on 2026-12-08). The
# sessions below are stored by hand; their numbers are made up and nothing reads them
# but their template, level, day, start and status.

SHORT = "bike_short_intervals"
LONG = "bike_long_intervals"


def a_key(
    day: date, template: str, level: int | None, load: float, start: time = time(18, 0)
) -> PlannedSession:
    """A made-up key session of `template` at `level`, told apart by its planned load."""
    return dataclasses.replace(
        a_session_value(day=day, start=start, key=True, level=level, load=load),
        template_id=template,
    )


def levels_read(engine: Engine, athlete_id: uuid.UUID) -> dict[str, int]:
    """The levels the inputs of the week of the 18th hold, read on the 13th."""
    return dict(inputs_of(engine, athlete_id).levels)


def stored_weeks(engine: Engine, *weeks: tuple[date, Sequence[PlannedSession]]) -> uuid.UUID:
    """A ready athlete with a plan stored by hand for each week given, made the Sunday
    before its Monday."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        for monday, sessions in weeks:
            a_stored_week(
                session,
                athlete,
                monday,
                sessions,
                made_at=datetime.combine(monday - timedelta(days=1), time(9, 0), UTC),
            )
        return athlete.id


def test_with_no_generated_week_no_level_is_read(engine: Engine, athlete_id: uuid.UUID) -> None:
    assert levels_read(engine, athlete_id) == {}


def test_a_template_last_planned_at_its_first_level_is_left_out(engine: Engine) -> None:
    athlete_id = stored_weeks(engine, (THIS_MONDAY, [a_key(date(2027, 1, 12), SHORT, 0, 70.0)]))

    assert levels_read(engine, athlete_id) == {}


def test_a_level_planned_two_weeks_ago_and_not_since_is_read(engine: Engine) -> None:
    athlete_id = stored_weeks(
        engine,
        (JAN_4, [a_key(date(2027, 1, 5), SHORT, 2, 70.0)]),
        # The week just before plans only the other template, at its first level.
        (THIS_MONDAY, [a_key(date(2027, 1, 12), LONG, 0, 75.0)]),
    )

    assert levels_read(engine, athlete_id) == {SHORT: 2}


@pytest.mark.parametrize(("later", "read"), [(1, {SHORT: 1}), (0, {})])
def test_the_latest_level_of_a_template_is_read(
    engine: Engine, later: int, read: dict[str, int]
) -> None:
    athlete_id = stored_weeks(
        engine,
        (JAN_4, [a_key(date(2027, 1, 5), SHORT, 2, 70.0)]),
        (THIS_MONDAY, [a_key(date(2027, 1, 12), SHORT, later, 72.0)]),
    )

    assert levels_read(engine, athlete_id) == read


def test_the_latest_is_by_day_and_then_by_start(engine: Engine) -> None:
    athlete_id = stored_weeks(
        engine,
        (
            THIS_MONDAY,
            [
                # Tuesday at 18:00 at the second level, Thursday at 06:00 at the
                # third and at 18:00 at the fourth: Thursday's evening is the latest.
                a_key(date(2027, 1, 12), SHORT, 1, 70.0),
                a_key(date(2027, 1, 14), SHORT, 2, 71.0, time(6, 0)),
                a_key(date(2027, 1, 14), SHORT, 3, 72.0),
                # Of the other template, Wednesday's is the only one.
                a_key(date(2027, 1, 13), LONG, 1, 73.0),
            ],
        ),
    )

    assert levels_read(engine, athlete_id) == {LONG: 1, SHORT: 3}


@pytest.mark.parametrize("status", ["skipped", "deleted"])
def test_a_session_that_does_not_stand_is_not_read(engine: Engine, status: str) -> None:
    athlete_id = stored_weeks(
        engine,
        (JAN_4, [a_key(date(2027, 1, 5), SHORT, 2, 70.0)]),
        (THIS_MONDAY, [a_key(date(2027, 1, 12), SHORT, 1, 72.0)]),
    )
    with Session(engine) as session, session.begin():
        plan = newest_plan_of_week(session, athlete_id, THIS_MONDAY)
        assert plan is not None
        mark(session, plan, 72.0, status=status)

    assert levels_read(engine, athlete_id) == {SHORT: 2}


def test_an_older_plan_of_a_week_is_not_read(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            [a_key(date(2027, 1, 12), SHORT, 3, 70.0)],
            made_at=datetime(2027, 1, 9, 9, 0, tzinfo=UTC),
        )
        # The newest plan of the same week holds the template at another level.
        a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            [a_key(date(2027, 1, 12), SHORT, 1, 72.0)],
            made_at=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
        )
        athlete_id = athlete.id

    assert levels_read(engine, athlete_id) == {SHORT: 1}


def test_a_level_an_edit_changed_is_read(engine: Engine) -> None:
    athlete_id = stored_weeks(engine, (THIS_MONDAY, [a_key(date(2027, 1, 12), SHORT, 0, 70.0)]))
    with Session(engine) as session, session.begin():
        plan = newest_plan_of_week(session, athlete_id, THIS_MONDAY)
        assert plan is not None
        mark(session, plan, 70.0, level=2, origin="manual", locked=True)

    assert levels_read(engine, athlete_id) == {SHORT: 2}


def test_the_week_made_and_the_weeks_after_it_are_not_read(engine: Engine) -> None:
    athlete_id = stored_weeks(
        engine,
        (THIS_MONDAY, [a_key(date(2027, 1, 12), SHORT, 1, 70.0)]),
        # A plan of the week of the 18th itself, and of the week after.
        (MONDAY, [a_key(date(2027, 1, 19), SHORT, 3, 72.0)]),
        (NEXT_MONDAY, [a_key(date(2027, 1, 26), LONG, 2, 74.0)]),
    )

    assert levels_read(engine, athlete_id) == {SHORT: 1}


def test_an_easy_session_is_not_read(engine: Engine) -> None:
    # A session that is not key carries no level of a key template.
    easy = dataclasses.replace(ride(date(2027, 1, 12), 40.0), template_id=SHORT, level=2)
    athlete_id = stored_weeks(engine, (THIS_MONDAY, [easy]))

    assert levels_read(engine, athlete_id) == {}


def test_a_level_a_brief_set_is_the_level_of_that_template_in_later_weeks_with_no_brief(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    generated(engine, athlete_id, brief=WeekBrief(keys=(KeyChoice(SHORT, 2),)))
    _, first = week_read_back(engine, athlete_id, MONDAY)
    assert [(one.template_id, one.level) for one in first if one.key] == [(SHORT, 2)]
    plans = []
    for weeks, monday in ((1, NEXT_MONDAY), (2, NEXT_MONDAY + timedelta(days=7))):
        # A week later, after a sync that day, Generate makes the next week with no brief.
        later = NOW + timedelta(days=7 * weeks)
        with Session(engine) as session, session.begin():
            synced(session, session.get_one(Athlete, athlete_id), later)
        assert inputs_of(engine, athlete_id, later).levels == {SHORT: 2}
        plans.append(generated(engine, athlete_id, later, week_start=monday))

    # The week of the 25th takes the other template, at its first level; the week
    # after takes the short intervals again, at the level the brief set.
    _, second = week_read_back(engine, athlete_id, NEXT_MONDAY)
    assert [(one.template_id, one.level) for one in second if one.key] == [(LONG, 0)]
    _, third = week_read_back(engine, athlete_id, NEXT_MONDAY + timedelta(days=7))
    assert [(one.template_id, one.level) for one in third if one.key] == [(SHORT, 2)]
    with Session(engine) as session:
        copies = [session.get_one(Plan, one).parameters for one in plans]
    assert [one["levels"] for one in copies] == [{SHORT: 2}, {SHORT: 2}]
    assert all("brief" not in one for one in copies)


# --- the athlete's own split (events, stage 3) ----------------------------------------


def preferences_with(split: tuple[tuple[Sport, float], ...] | None) -> Preferences:
    return dataclasses.replace(reference.TRIATHLON_PREFERENCES, split=split)


def test_with_no_split_stored_a_plan_reads_none() -> None:
    assert own_split(preferences_with(None), ("bike", "run", "swim")) is None


def test_a_split_of_the_plans_sports_is_read_as_whole_numbers_in_their_order() -> None:
    # Stored and read back as floats; whole, as the rule held them when saved.
    split = own_split(
        preferences_with((("bike", 30.0), ("run", 50.0), ("swim", 20.0))), ("bike", "run", "swim")
    )

    assert split == (("bike", 30), ("run", 50), ("swim", 20))
    assert all(type(percent) is int for _, percent in split or ())


def test_a_split_read_whatever_the_order_it_was_held_in() -> None:
    split = own_split(preferences_with((("run", 40.0), ("bike", 60.0))), ("bike", "run"))

    assert split == (("bike", 60), ("run", 40))


@pytest.mark.parametrize(
    ("split", "sports"),
    [
        # Of fewer sports than the plan's.
        ((("bike", 60.0), ("run", 40.0)), ("bike", "run", "swim")),
        # Of more sports than the plan's.
        ((("bike", 50.0), ("run", 30.0), ("swim", 20.0)), ("bike", "run")),
        # Of other sports.
        ((("run", 60.0), ("swim", 40.0)), ("bike", "swim")),
        # Of one sport a plan of the bike alone does not plan.
        ((("run", 100.0),), ("bike",)),
    ],
)
def test_a_split_that_does_not_name_exactly_the_plans_sports_is_not_read(
    split: tuple[tuple[Sport, float], ...], sports: tuple[Sport, ...]
) -> None:
    assert own_split(preferences_with(split), sports) is None


# --- the heart rate ceiling (the Norwegian step of stage 3) ----------------------------------

# The Polarized file with a heart rate ceiling 5 below LTHR on its key templates of the
# bike and the run, under an id of its own, installed beside the shipped file.
CEILINGED = hr_ceilinged_file(methodology_id=CEILINGED_ID)
WITH_CEILINGS = Installed([reference.polarized(), CEILINGED])


# The first week of the made-up triathlete has one key session, of the bike: a brief asks
# for a run's too, so that the week has a key session of each sport with a ceiling.
BOTH_KEYS = WeekBrief(keys=(KeyChoice("bike_short_intervals"), KeyChoice("run_short_intervals")))


def a_triathlete_on_ceilings(session: Session, run_lthr: float | None) -> Athlete:
    """The ready triathlete planned with the file with ceilings, with the run's LTHR
    confirmed or not."""
    athlete = a_ready_triathlete(session, methodology_id=CEILINGED_ID)
    if run_lthr is not None:
        a_threshold(session, athlete, "lthr", run_lthr, THRESHOLDS_FROM, sport="run")
    return athlete


def stored_steps(engine: Engine, plan_id: uuid.UUID) -> list[tuple[str, str | None, list[Any]]]:
    """Each stored key session of the plan as (sport, template, flat steps as stored)."""
    with Session(engine) as session:
        rows = session.scalars(
            select(PlannedSessionRow)
            .join(PlanWeek, PlannedSessionRow.plan_week_id == PlanWeek.id)
            .where(PlanWeek.plan_id == plan_id, PlannedSessionRow.is_key.is_(True))
        ).all()
        return [
            (
                row.sport,
                row.template_id,
                [
                    one
                    for item in row.steps
                    for one in (item["steps"] if "repeat" in item else [item])
                ],
            )
            for row in rows
        ]


def the_copy(engine: Engine, plan_id: uuid.UUID) -> dict[str, Any]:
    with Session(engine) as session:
        copy: dict[str, Any] = session.get_one(Plan, plan_id).parameters
        return copy


def test_a_file_with_a_runs_ceiling_reads_the_runs_lthr(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = a_triathlete_on_ceilings(session, 170.0).id

    inputs = inputs_of(engine, athlete_id, installed=WITH_CEILINGS)
    assert inputs.snapshot == dataclasses.replace(reference.TRIATHLON_SNAPSHOT, run_lthr=170.0)

    plan_id = generated(engine, athlete_id, installed=WITH_CEILINGS, brief=BOTH_KEYS)

    copy = the_copy(engine, plan_id)
    assert copy["reads_run_lthr"] is True
    assert copy["snapshot"]["run_lthr"] == 170.0
    keys = stored_steps(engine, plan_id)
    # A ride's ceiling: 160 - 5 = 155 bpm; a run's: 170 - 5 = 165 bpm.
    beats = {"bike": 155, "run": 165}
    assert {sport for sport, _, _ in keys} >= {"bike", "run"}
    for sport, _, steps in keys:
        for one in steps:
            if sport in beats and one["kind"] == "work":
                assert one["hr_ceiling"] == {"below_lthr": 5, "beats": beats[sport]}
            else:
                assert "hr_ceiling" not in one
    # Read back as stored.
    _, sessions = week_read_back(engine, athlete_id, MONDAY)
    runs = [one for one in sessions if one.key and one.sport == "run"]
    assert runs
    assert all(one.snapshot.run_lthr == 170.0 for one in sessions)


def test_without_the_runs_lthr_the_week_is_made_with_no_beats(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = a_triathlete_on_ceilings(session, None).id

    found = reading(engine, athlete_id, installed=WITH_CEILINGS)
    assert found.missing == ()
    assert found.inputs is not None
    assert found.inputs.snapshot == reference.TRIATHLON_SNAPSHOT

    plan_id = generated(engine, athlete_id, installed=WITH_CEILINGS, brief=BOTH_KEYS)

    copy = the_copy(engine, plan_id)
    # The plan read the run's LTHR, and there was none.
    assert copy["reads_run_lthr"] is True
    assert "run_lthr" not in copy["snapshot"]
    works = [
        one
        for sport, _, steps in stored_steps(engine, plan_id)
        if sport == "run"
        for one in steps
        if one["kind"] == "work"
    ]
    assert works
    assert {(one["hr_ceiling"]["below_lthr"], one["hr_ceiling"]["beats"]) for one in works} == {
        (5, None)
    }


def test_on_a_shipped_file_the_runs_lthr_is_never_read(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        # The triathlete on the Polarized file, which has no ceiling, with the run's LTHR.
        athlete = a_ready_triathlete(session)
        a_threshold(session, athlete, "lthr", 170.0, THRESHOLDS_FROM, sport="run")
        athlete_id = athlete.id

    assert inputs_of(engine, athlete_id).snapshot == reference.TRIATHLON_SNAPSHOT

    plan_id = generated(engine, athlete_id)

    copy = the_copy(engine, plan_id)
    assert "reads_run_lthr" not in copy
    assert "run_lthr" not in copy["snapshot"]
    assert all(
        "hr_ceiling" not in one for _, _, steps in stored_steps(engine, plan_id) for one in steps
    )
