"""A stored plan: the plan, its phases, its weeks and the sessions of its week (spec 6).

Every value here is made up: the dates, the loads, the hash, the steps.
"""

import math
from datetime import UTC, date, datetime, time
from typing import Any

import pytest
from psycopg.errors import CheckViolation, UniqueViolation
from sqlalchemy import CheckConstraint, Engine, delete, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Athlete, Plan, PlanChange, PlannedSession, PlanPhase, PlanWeek
from app.planner.model import Snapshot
from app.planner.stored import snapshot_to_json, steps_to_json, zones_to_json
from app.planner.zones import TimeInZones
from tests.planner.plans import step

pytestmark = pytest.mark.db

# 1 February 2027 is a Monday, and so are the 8th and the 15th; the 2nd is a Tuesday.
MONDAY = date(2027, 2, 1)
TUESDAY = date(2027, 2, 2)
NEXT_MONDAY = date(2027, 2, 8)
THIRD_MONDAY = date(2027, 2, 15)

# A made-up SHA-256 in hex: 64 characters.
HASH = "0123456789abcdef" * 4
MADE_AT = datetime(2027, 1, 30, 9, 15, tzinfo=UTC)


def an_athlete(session: Session) -> Athlete:
    athlete = Athlete(name="Test Athlete")
    session.add(athlete)
    session.flush()
    return athlete


def a_plan(athlete: Athlete, **values: Any) -> Plan:
    values.setdefault("made_at", MADE_AT)
    values.setdefault("week_start", MONDAY)
    values.setdefault("methodology_id", "made_up_polarized")
    values.setdefault("methodology_hash", HASH)
    values.setdefault("parameters", {"version": 1, "week_start": MONDAY.isoformat()})
    return Plan(athlete_id=athlete.id, **values)


def a_phase(plan: Plan, **values: Any) -> PlanPhase:
    values.setdefault("name", "base")
    values.setdefault("first_day", MONDAY)
    values.setdefault("last_day", date(2027, 2, 28))
    return PlanPhase(plan_id=plan.id, **values)


def a_week(plan: Plan, **values: Any) -> PlanWeek:
    values.setdefault("week_start", MONDAY)
    values.setdefault("phase", "base")
    values.setdefault("kind", "build")
    values.setdefault("planned_days", 7)
    values.setdefault("target_load", 420.0)
    values.setdefault("set_by", "progression")
    return PlanWeek(plan_id=plan.id, **values)


STEPS = steps_to_json(
    (
        step(600, kind="warmup", range=(0.5, 0.6), resolved=(125, 150)),
        step(1_800, range=(0.6, 0.7), resolved=(150, 175)),
        step(300, kind="cooldown", range=(0.5, 0.6), resolved=(125, 150)),
    )
)


def a_session(week: PlanWeek, **values: Any) -> PlannedSession:
    values.setdefault("local_date", date(2027, 2, 3))
    values.setdefault("start_time", time(6, 30))
    values.setdefault("sport", "bike")
    values.setdefault("environment", "trainer")
    values.setdefault("template_id", "made_up_endurance")
    values.setdefault("level", None)
    values.setdefault("title", "Made-up endurance ride")
    values.setdefault("is_key", False)
    values.setdefault("reason", "fill")
    values.setdefault("category", "low")
    values.setdefault("steps", STEPS)
    # 600 + 1,800 + 300 seconds of steps.
    values.setdefault("seconds", 2_700)
    values.setdefault("planned_load", 38.5)
    values.setdefault("time_in_zones", {"low": 2_700, "moderate": 0, "high": 0})
    values.setdefault("snapshot", {"ftp": 250.0, "lthr": None})
    return PlannedSession(plan_week_id=week.id, **values)


def refused(session: Session) -> IntegrityError:
    with pytest.raises(IntegrityError) as caught:
        session.commit()
    return caught.value


def assert_check(error: IntegrityError, constraint: str) -> None:
    assert isinstance(error.orig, CheckViolation)
    assert error.orig.diag.constraint_name == constraint


# --- a whole plan -------------------------------------------------------------------------


def store_a_whole_plan(engine: Engine) -> None:
    """A plan of two phases and three weeks, the first of them with two sessions."""
    with Session(engine) as session, session.begin():
        plan = a_plan(an_athlete(session))
        session.add(plan)
        session.flush()
        session.add_all(
            [
                a_phase(plan, name="base", first_day=MONDAY, last_day=date(2027, 2, 14)),
                a_phase(
                    plan,
                    name="build",
                    first_day=THIRD_MONDAY,
                    last_day=date(2027, 2, 21),
                    no_week_case="nothing_fits",
                    no_week_broken=[],
                ),
            ]
        )
        first = a_week(plan, limited_by="target", above_target=False)
        session.add_all(
            [
                first,
                a_week(plan, week_start=NEXT_MONDAY, kind="recovery", target_load=250.5),
                a_week(
                    plan,
                    week_start=THIRD_MONDAY,
                    phase="build",
                    planned_days=0,
                    target_load=0.0,
                    set_by="ceiling",
                ),
            ]
        )
        session.flush()
        session.add_all(
            [
                a_session(
                    first,
                    local_date=date(2027, 2, 2),
                    start_time=time(18, 0),
                    template_id="made_up_vo2",
                    level=2,
                    title="Made-up VO2 intervals",
                    is_key=True,
                    reason="key",
                    category="high",
                    seconds=3_600,
                    planned_load=72.25,
                    time_in_zones=zones_to_json(TimeInZones(low=2_400, moderate=0, high=1_200)),
                    snapshot=snapshot_to_json(Snapshot(ftp=250.0, lthr=160.0)),
                ),
                a_session(first, environment="outdoor", reason="long", start_time=time(7, 0)),
            ]
        )


def everything(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    """Every column of every row of the four tables but the keys and `created_at`, in order."""
    with Session(engine) as session:
        plans = session.scalars(select(Plan)).all()
        phases = session.scalars(select(PlanPhase).order_by(PlanPhase.first_day)).all()
        weeks = session.scalars(select(PlanWeek).order_by(PlanWeek.week_start)).all()
        sessions = session.scalars(select(PlannedSession).order_by(PlannedSession.local_date)).all()
        return {
            "plan": [
                (
                    one.made_at,
                    one.week_start,
                    one.methodology_id,
                    one.methodology_hash,
                    one.parameters,
                )
                for one in plans
            ],
            "plan_phase": [
                (one.name, one.first_day, one.last_day, one.no_week_case, one.no_week_broken)
                for one in phases
            ],
            "plan_week": [
                (
                    one.week_start,
                    one.phase,
                    one.kind,
                    one.planned_days,
                    one.target_load,
                    one.set_by,
                    one.limited_by,
                    one.above_target,
                )
                for one in weeks
            ],
            "planned_session": [
                (
                    one.local_date,
                    one.start_time,
                    one.sport,
                    one.environment,
                    one.template_id,
                    one.level,
                    one.title,
                    one.is_key,
                    one.reason,
                    one.category,
                    one.steps,
                    one.seconds,
                    one.planned_load,
                    one.time_in_zones,
                    one.snapshot,
                )
                for one in sessions
            ],
        }


def test_a_whole_plan_is_stored_and_read_back_as_it_was_written(engine: Engine) -> None:
    store_a_whole_plan(engine)

    assert everything(engine) == {
        "plan": [
            (MADE_AT, MONDAY, "made_up_polarized", HASH, {"version": 1, "week_start": "2027-02-01"})
        ],
        "plan_phase": [
            ("base", MONDAY, date(2027, 2, 14), None, None),
            ("build", THIRD_MONDAY, date(2027, 2, 21), "nothing_fits", []),
        ],
        "plan_week": [
            (MONDAY, "base", "build", 7, 420.0, "progression", "target", False),
            (NEXT_MONDAY, "base", "recovery", 7, 250.5, "progression", None, None),
            (THIRD_MONDAY, "build", "build", 0, 0.0, "ceiling", None, None),
        ],
        "planned_session": [
            (
                date(2027, 2, 2),
                time(18, 0),
                "bike",
                "trainer",
                "made_up_vo2",
                2,
                "Made-up VO2 intervals",
                True,
                "key",
                "high",
                STEPS,
                3_600,
                72.25,
                {"low": 2_400, "moderate": 0, "high": 1_200},
                {"ftp": 250.0, "lthr": 160.0},
            ),
            (
                date(2027, 2, 3),
                time(7, 0),
                "bike",
                "outdoor",
                "made_up_endurance",
                None,
                "Made-up endurance ride",
                False,
                "long",
                "low",
                STEPS,
                2_700,
                38.5,
                {"low": 2_700, "moderate": 0, "high": 0},
                {"ftp": 250.0, "lthr": None},
            ),
        ],
    }


def test_every_row_has_an_application_made_key_and_a_creation_time(engine: Engine) -> None:
    store_a_whole_plan(engine)

    with Session(engine) as session:
        rows: list[Plan | PlanPhase | PlanWeek | PlannedSession] = [
            *session.scalars(select(Plan)),
            *session.scalars(select(PlanPhase)),
            *session.scalars(select(PlanWeek)),
            *session.scalars(select(PlannedSession)),
        ]

    # One plan, two phases, three weeks and two sessions.
    assert len(rows) == 8
    for row in rows:
        assert row.id.version == 7
        assert row.created_at is not None


PLAN_TABLES = ("plan", "plan_phase", "plan_week", "planned_session", "plan_change")


def test_the_migrated_tables_hold_the_checks_the_models_name(engine: Engine) -> None:
    # The comparison of models and migrations does not look at checks.
    inspector = inspect(engine)
    for name in PLAN_TABLES:
        in_the_models = {
            str(one.name)
            for one in Base.metadata.tables[name].constraints
            if isinstance(one, CheckConstraint)
        }
        in_the_database = {one["name"] for one in inspector.get_check_constraints(name)}
        assert in_the_database == in_the_models, name


def test_no_table_of_a_stored_plan_has_a_time_of_change() -> None:
    # Generate never changes a stored plan; an edit of a session is recorded,
    # with its time, in `plan_change` (step 11 of stage 3).
    for name in PLAN_TABLES:
        assert "updated_at" not in Base.metadata.tables[name].columns


def test_removing_the_athlete_removes_their_plans_whole(engine: Engine) -> None:
    store_a_whole_plan(engine)

    with Session(engine) as session, session.begin():
        session.execute(delete(Athlete))

    with Session(engine) as session:
        for model in (Plan, PlanPhase, PlanWeek, PlannedSession):
            assert session.scalar(select(func.count()).select_from(model)) == 0


def test_two_plans_of_one_week_are_both_kept(engine: Engine) -> None:
    # Every Generate makes a new plan; earlier ones are kept.
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        session.add(a_plan(athlete))
        session.add(a_plan(athlete, made_at=datetime(2027, 1, 31, 8, 0, tzinfo=UTC)))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Plan)) == 2


# --- what each table holds ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"week_start": TUESDAY}, "ck_plan_week_start"),
        ({"week_start": date(2027, 2, 7)}, "ck_plan_week_start"),
        ({"methodology_hash": HASH[:63]}, "ck_plan_methodology_hash"),
        ({"methodology_hash": HASH + "0"}, "ck_plan_methodology_hash"),
        ({"methodology_hash": "g" * 64}, "ck_plan_methodology_hash"),
        ({"methodology_hash": HASH.upper()}, "ck_plan_methodology_hash"),
    ],
)
def test_what_is_not_a_plan_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(a_plan(an_athlete(session), **values))

        assert_check(refused(session), constraint)


def a_stored_plan(session: Session) -> Plan:
    plan = a_plan(an_athlete(session))
    session.add(plan)
    session.flush()
    return plan


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"name": "recovery"}, "ck_plan_phase_name"),
        ({"first_day": MONDAY, "last_day": date(2027, 1, 31)}, "ck_plan_phase_span"),
        ({"no_week_case": None, "no_week_broken": ["W-HOURS"]}, "ck_plan_phase_no_week_broken"),
    ],
)
def test_what_is_not_a_phase_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(a_phase(a_stored_plan(session), **values))

        assert_check(refused(session), constraint)


def test_a_phase_of_one_day_is_stored(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_phase(a_stored_plan(session), first_day=MONDAY, last_day=MONDAY))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(PlanPhase)) == 1


def test_a_plan_has_one_phase_for_each_first_day(engine: Engine) -> None:
    with Session(engine) as session:
        plan = a_stored_plan(session)
        session.add(a_phase(plan))
        session.add(a_phase(plan, name="build"))
        error = refused(session)

    assert isinstance(error.orig, UniqueViolation)
    assert error.orig.diag.constraint_name == "uq_plan_phase_plan_id_first_day"


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"week_start": TUESDAY}, "ck_plan_week_week_start"),
        ({"phase": "recovery"}, "ck_plan_week_phase"),
        ({"kind": "base"}, "ck_plan_week_kind"),
        ({"planned_days": -1}, "ck_plan_week_planned_days"),
        ({"planned_days": 8}, "ck_plan_week_planned_days"),
        ({"target_load": -0.5}, "ck_plan_week_target_load"),
        ({"target_load": math.nan}, "ck_plan_week_target_load"),
        ({"target_load": math.inf}, "ck_plan_week_target_load"),
        ({"set_by": "athlete"}, "ck_plan_week_set_by"),
        ({"limited_by": "time", "above_target": False}, "ck_plan_week_limited_by"),
        (
            {"limited_by": "target", "above_target": None},
            "ck_plan_week_limited_by_with_above_target",
        ),
        ({"limited_by": None, "above_target": True}, "ck_plan_week_limited_by_with_above_target"),
    ],
)
def test_what_is_not_a_week_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(a_week(a_stored_plan(session), **values))

        assert_check(refused(session), constraint)


@pytest.mark.parametrize("limited_by", ["target", "hours", "windows", "distribution", "ramp"])
def test_the_generated_week_says_what_limited_it(engine: Engine, limited_by: str) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_week(a_stored_plan(session), limited_by=limited_by, above_target=True))

    with Session(engine) as session:
        stored = session.scalars(select(PlanWeek)).one()

    assert (stored.limited_by, stored.above_target) == (limited_by, True)


def test_a_plan_has_one_week_for_each_monday(engine: Engine) -> None:
    with Session(engine) as session:
        plan = a_stored_plan(session)
        session.add(a_week(plan))
        session.add(a_week(plan, kind="recovery"))
        error = refused(session)

    assert isinstance(error.orig, UniqueViolation)
    assert error.orig.diag.constraint_name == "uq_plan_week_plan_id_week_start"


def a_stored_week(session: Session) -> PlanWeek:
    week = a_week(a_stored_plan(session))
    session.add(week)
    session.flush()
    return week


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"sport": "ski"}, "ck_planned_session_sport"),
        ({"environment": "track"}, "ck_planned_session_environment"),
        ({"level": -1}, "ck_planned_session_level"),
        ({"reason": "rest"}, "ck_planned_session_reason"),
        ({"is_key": True, "reason": "fill"}, "ck_planned_session_key_reason"),
        ({"is_key": True, "reason": "long"}, "ck_planned_session_key_reason"),
        ({"is_key": False, "reason": "key"}, "ck_planned_session_key_reason"),
        ({"category": "extreme"}, "ck_planned_session_category"),
        ({"seconds": 0}, "ck_planned_session_seconds"),
        ({"planned_load": -1.0}, "ck_planned_session_planned_load"),
        ({"planned_load": math.nan}, "ck_planned_session_planned_load"),
        ({"planned_load": math.inf}, "ck_planned_session_planned_load"),
    ],
)
def test_what_is_not_a_planned_session_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(a_session(a_stored_week(session), **values))

        assert_check(refused(session), constraint)


# Step C4 of the coach, migration 0033: a session the coach wrote has no template, its
# origin is the coach's and it holds its purpose.
WRITTEN = {
    "template_id": None,
    "origin": "coach",
    "title": "Coach's steady ride",
    "purpose": "Steady riding the athlete asked for.",
}


def test_a_session_the_coach_wrote_is_stored_with_no_template_and_its_purpose(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_session(a_stored_week(session), **WRITTEN))

    with Session(engine) as session:
        stored = session.scalars(select(PlannedSession)).one()

    assert (stored.template_id, stored.origin, stored.title, stored.purpose) == (
        None,
        "coach",
        "Coach's steady ride",
        "Steady riding the athlete asked for.",
    )


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"origin": "chat"}, "ck_planned_session_origin"),
        # The coach's origin with a template, and no template with another origin.
        (
            # No purpose, so that only this check is broken.
            {**WRITTEN, "template_id": "made_up_endurance", "purpose": None},
            "ck_planned_session_template_when_not_coach",
        ),
        ({**WRITTEN, "origin": "manual"}, "ck_planned_session_template_when_not_coach"),
        # A purpose only for a session the coach wrote, and always for one.
        ({**WRITTEN, "purpose": None}, "ck_planned_session_purpose_when_written"),
        ({"purpose": "A purpose."}, "ck_planned_session_purpose_when_written"),
    ],
)
def test_what_is_not_a_session_the_coach_wrote_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(a_session(a_stored_week(session), **values))

        assert_check(refused(session), constraint)


def test_a_session_at_level_zero_with_no_load_is_stored(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_session(a_stored_week(session), level=0, planned_load=0.0))

    with Session(engine) as session:
        stored = session.scalars(select(PlannedSession)).one()

    assert (stored.level, stored.planned_load) == (0, 0.0)


# --- what was published of a session (spec 14.2, migration 0015) ---------------------------

# A made-up event id of Intervals.icu's, a made-up hash and a made-up time it was sent.
EVENT_ID = 90_000_000_001
SENT_HASH = "abcdef0123456789" * 4
SENT_AT = datetime(2027, 2, 1, 7, 45, tzinfo=UTC)
PUBLISHED = {"remote_event_id": EVENT_ID, "published_hash": SENT_HASH, "published_at": SENT_AT}


def test_a_session_never_published_has_none_of_the_five(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_session(a_stored_week(session)))

    with Session(engine) as session:
        stored = session.scalars(select(PlannedSession)).one()

    assert (
        stored.remote_event_id,
        stored.published_hash,
        stored.published_at,
        stored.remote_seconds,
        stored.remote_load,
    ) == (None, None, None, None, None)


@pytest.mark.parametrize(
    "remote", [{}, {"remote_seconds": 2_700, "remote_load": 39}, {"remote_seconds": 0}]
)
def test_a_published_session_is_stored(engine: Engine, remote: dict[str, int]) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_session(a_stored_week(session), **PUBLISHED, **remote))

    with Session(engine) as session:
        stored = session.scalars(select(PlannedSession)).one()

    assert (
        stored.remote_event_id,
        stored.published_hash,
        stored.published_at,
        stored.remote_seconds,
        stored.remote_load,
    ) == (
        EVENT_ID,
        SENT_HASH,
        SENT_AT,
        remote.get("remote_seconds"),
        remote.get("remote_load"),
    )


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({**PUBLISHED, "remote_event_id": 0}, "ck_planned_session_remote_event_id"),
        ({**PUBLISHED, "remote_event_id": -7}, "ck_planned_session_remote_event_id"),
        ({"published_hash": SENT_HASH}, "ck_planned_session_published_together"),
        ({"remote_event_id": EVENT_ID}, "ck_planned_session_published_together"),
        ({"published_at": SENT_AT}, "ck_planned_session_published_together"),
        (
            {"remote_event_id": EVENT_ID, "published_hash": SENT_HASH},
            "ck_planned_session_published_together",
        ),
        ({"remote_seconds": 2_700}, "ck_planned_session_remote_when_published"),
        ({"remote_load": 39}, "ck_planned_session_remote_when_published"),
        ({**PUBLISHED, "remote_seconds": -1}, "ck_planned_session_remote_seconds"),
        ({**PUBLISHED, "remote_load": -1}, "ck_planned_session_remote_load"),
    ],
)
def test_what_was_not_published_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(a_session(a_stored_week(session), **values))

        assert_check(refused(session), constraint)


# --- a session's origin, lock and status (migration 0023, step 11 of stage 3) ----------------


def test_a_session_stored_without_them_is_the_engines_not_locked_and_planned(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_session(a_stored_week(session)))

    with Session(engine) as session:
        stored = session.scalars(select(PlannedSession)).one()

    assert (stored.origin, stored.locked, stored.status) == ("engine", False, "planned")


@pytest.mark.parametrize(
    ("origin", "locked", "status"),
    [("manual", True, "planned"), ("manual", False, "skipped"), ("engine", True, "deleted")],
)
def test_every_origin_and_status_is_stored(
    engine: Engine, origin: str, locked: bool, status: str
) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_session(a_stored_week(session), origin=origin, locked=locked, status=status))

    with Session(engine) as session:
        stored = session.scalars(select(PlannedSession)).one()

    assert (stored.origin, stored.locked, stored.status) == (origin, locked, status)


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"origin": "chat"}, "ck_planned_session_origin"),
        ({"origin": "Engine"}, "ck_planned_session_origin"),
        ({"status": "done"}, "ck_planned_session_status"),
        ({"status": "Planned"}, "ck_planned_session_status"),
    ],
)
def test_what_is_not_an_origin_or_a_status_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(a_session(a_stored_week(session), **values))

        assert_check(refused(session), constraint)


@pytest.mark.parametrize(
    ("status", "stands", "listed"),
    [("planned", True, True), ("skipped", False, True), ("deleted", False, False)],
)
def test_a_session_stands_when_planned_and_is_listed_unless_deleted(
    engine: Engine, status: str, stands: bool, listed: bool
) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_session(a_stored_week(session), status=status))

    with Session(engine) as session:
        stored = session.scalars(select(PlannedSession)).one()

        # On the row, and in a query.
        assert (stored.stands, stored.listed) == (stands, listed)
        assert session.scalar(
            select(func.count()).select_from(PlannedSession).where(PlannedSession.stands)
        ) == int(stands)
        assert session.scalar(
            select(func.count()).select_from(PlannedSession).where(PlannedSession.listed)
        ) == int(listed)


def test_a_query_finds_the_sessions_that_stand_and_those_listed(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        week = a_stored_week(session)
        session.add_all(
            [
                a_session(week, title="Planned", status="planned"),
                a_session(week, title="Skipped", status="skipped"),
                a_session(week, title="Deleted", status="deleted"),
            ]
        )

    with Session(engine) as session:
        standing = session.scalars(select(PlannedSession.title).where(PlannedSession.stands))
        listed = session.scalars(select(PlannedSession.title).where(PlannedSession.listed))

        assert set(standing) == {"Planned"}
        assert set(listed) == {"Planned", "Skipped"}


# --- the history of changes (`plan_change`, migration 0023, step 11 of stage 3) --------------

TOKEN = "fedcba9876543210" * 4
CHANGED_AT = datetime(2027, 2, 2, 7, 0, tzinfo=UTC)


def a_change(plan: Plan, **values: Any) -> PlanChange:
    values.setdefault("made_at", CHANGED_AT)
    values.setdefault("actor", "athlete")
    values.setdefault("commands", [{"command": "made_up"}])
    values.setdefault("before", [])
    values.setdefault("after", [])
    values.setdefault("violations", [])
    values.setdefault("token", TOKEN)
    return PlanChange(athlete_id=plan.athlete_id, plan_id=plan.id, **values)


def test_a_change_is_stored_and_read_back_as_it_was_written(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        plan = a_stored_plan(session)
        session.add(
            a_change(
                plan,
                commands=[{"command": "made_up", "session": "a"}],
                before=[{"id": "a", "day": "2027-02-03"}],
                after=[{"id": "a", "day": "2027-02-04"}],
                violations=[{"id": "W-MADE-UP"}],
            )
        )

    with Session(engine) as session:
        stored = session.scalars(select(PlanChange)).one()

    assert stored.id.version == 7
    assert stored.created_at is not None
    assert (
        stored.made_at,
        stored.actor,
        stored.commands,
        stored.before,
        stored.after,
        stored.violations,
        stored.token,
    ) == (
        CHANGED_AT,
        "athlete",
        [{"command": "made_up", "session": "a"}],
        [{"id": "a", "day": "2027-02-03"}],
        [{"id": "a", "day": "2027-02-04"}],
        [{"id": "W-MADE-UP"}],
        TOKEN,
    )


def test_a_change_drafted_by_the_coach_says_so_and_one_of_the_athletes_does_not(
    engine: Engine,
) -> None:
    # Migration 0033: the athlete accepted the coach's draft; the actor is the athlete.
    with Session(engine) as session, session.begin():
        plan = a_stored_plan(session)
        session.add(a_change(plan, drafted_by="coach"))
        session.add(a_change(plan, token="0" * 64))

    with Session(engine) as session:
        stored = session.execute(
            select(PlanChange.token, PlanChange.actor, PlanChange.drafted_by)
        ).all()

    assert sorted(stored) == [("0" * 64, "athlete", None), (TOKEN, "athlete", "coach")]


def test_a_change_drafted_by_the_engine_or_the_coach_keeps_its_reason(engine: Engine) -> None:
    # Migration 0036 (step 8 of stage 4): the engine drafts a change the athlete confirms,
    # with its rule's sentence; the coach's reason may be stored, or not for an older one.
    with Session(engine) as session, session.begin():
        plan = a_stored_plan(session)
        session.add(a_change(plan, drafted_by="engine", why="Made-up rule's sentence."))
        session.add(a_change(plan, drafted_by="coach", why="Made-up reason.", token="1" * 64))
        session.add(a_change(plan, drafted_by="coach", token="2" * 64))

    with Session(engine) as session:
        stored = session.execute(
            select(PlanChange.token, PlanChange.actor, PlanChange.drafted_by, PlanChange.why)
        ).all()

    assert sorted(stored) == [
        ("1" * 64, "athlete", "coach", "Made-up reason."),
        ("2" * 64, "athlete", "coach", None),
        (TOKEN, "athlete", "engine", "Made-up rule's sentence."),
    ]


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"actor": "engine"}, "ck_plan_change_actor"),
        ({"actor": "chat"}, "ck_plan_change_actor"),
        ({"token": TOKEN[:63]}, "ck_plan_change_token"),
        ({"token": TOKEN + "0"}, "ck_plan_change_token"),
        ({"token": "g" * 64}, "ck_plan_change_token"),
        ({"token": TOKEN.upper()}, "ck_plan_change_token"),
        ({"drafted_by": "athlete"}, "ck_plan_change_drafted_by"),
        # Migration 0036: a reason only with a draft, and the engine's always with one.
        ({"why": "Made up."}, "ck_plan_change_why"),
        ({"drafted_by": "engine"}, "ck_plan_change_why"),
    ],
)
def test_what_is_not_a_change_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(a_change(a_stored_plan(session), **values))

        assert_check(refused(session), constraint)


@pytest.mark.parametrize("model", [Athlete, Plan])
def test_removing_the_athlete_or_the_plan_removes_its_changes(
    engine: Engine, model: type[Athlete] | type[Plan]
) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_change(a_stored_plan(session)))

    with Session(engine) as session, session.begin():
        session.execute(delete(model))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(PlanChange)) == 0
