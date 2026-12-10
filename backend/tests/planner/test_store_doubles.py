"""Generate, the levels last planned, "Make again" and the days left out read the athlete's
double threshold days (double-threshold days, stage 3, piece 4b), on the test database.

The made-up cyclist of `tests.planner.test_plan_doubles`: an FTP of 250 W and an LTHR of
160 bpm from 1 December 2026, the weekly template with a second window on Tuesday and
Thursday (`TEMPLATE`), the reference limits and preferences, no event, a fresh sync, in
the time zone of São Paulo. Generate runs on Wednesday 13 January 2027 and makes the
week of Monday the 18th, the first of a plan with no event and no week before: place 0
of the cycle, a build week. The methodology installed is the shipped Norwegian file
with a `double_days` block laid on (2 a week, 6 hours apart; `WITH_THE_BLOCK`), which is
the block the file carries since its version 2, or the same file with the block taken
off (`WITHOUT_THE_BLOCK`), both under the id `norwegian` and its hash. Every row is made
up.
"""

import uuid
from dataclasses import replace
from datetime import date, time
from typing import cast

import pytest
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.athlete.availability import Weekday
from app.athlete.week import week_of
from app.db.models import Athlete, Plan, PlanningSetting, PlanWeek
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.commands import Command, DeleteSession, LockSession, RegenerateWeek
from app.editing.store import apply_change, preview_change, read_week
from app.methodology.loader import Installed
from app.methodology.schema import PhaseName
from app.planner.doubles import double_days
from app.planner.model import PlannedSession
from app.planner.store import (
    doubles_left_out_of,
    generated_week,
    levels_last_planned,
    session_values,
)
from app.planner.stored import doubles_planned
from tests.planner.plans import session as a_session_value
from tests.planner.test_plan_doubles import TEMPLATE
from tests.planner.test_store import (
    MONDAY,
    NOW,
    THIS_MONDAY,
    THRESHOLDS_FROM,
    a_day,
    a_stored_week,
    a_threshold,
    an_athlete,
    counts,
    generated,
    synced,
    the_settings,
    the_template,
)
from tests.strategies import (
    double_days_laid,
    shipped_threshold_tests,
    shown_norwegian,
    without_double_days,
)

pytestmark = pytest.mark.db

NORWEGIAN = "norwegian"
LAID = double_days_laid(shown_norwegian(), 2, 6)
WITH_THE_BLOCK = Installed([LAID])
WITHOUT_THE_BLOCK = Installed([without_double_days(shown_norwegian())])

# The week Generate makes on the 13th: Tuesday the 19th, Thursday the 21st, Saturday the
# 23rd. With the block and Tuesday and Thursday wished, it holds a double day on each and
# the long ride on Saturday, alone that day.
TUESDAY = date(2027, 1, 19)
THURSDAY = date(2027, 1, 21)
SATURDAY = date(2027, 1, 23)


SERIES = (
    (date(2026, 12, 22), 100.0),
    (date(2026, 12, 26), 200.0),
    (date(2026, 12, 29), 110.0),
    (date(2027, 1, 2), 240.0),
    (date(2027, 1, 5), 130.0),
    (date(2027, 1, 9), 300.0),
    (date(2027, 1, 12), 90.0),
)


def the_double_days(engine: Engine, athlete_id: uuid.UUID, days: list[Weekday]) -> None:
    """The athlete's double days as `Preferences.doubles` stores them."""
    with Session(engine) as session, session.begin():
        session.execute(
            update(PlanningSetting)
            .where(PlanningSetting.athlete_id == athlete_id)
            .values(double_days=days)
        )


def a_cyclist(engine: Engine, days: list[Weekday]) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        a_threshold(session, athlete, "ftp", 250.0, THRESHOLDS_FROM)
        a_threshold(session, athlete, "lthr", 160.0, THRESHOLDS_FROM)
        the_template(session, athlete, TEMPLATE)
        the_settings(session, athlete, methodology_id=NORWEGIAN)
        synced(session, athlete)
        # A bike series to Wednesday the 13th, the reference cyclist's of
        # `tests.planner.test_store`, so that the week aims at a load of a real week,
        # but for the week of the 4th, which carries 430 (130 + 300) in place of 330:
        # a double day is held only in a week within its target (the checker's ruling
        # of piece 6), and the week of the 18th aims high enough for two.
        for day, load in SERIES:
            a_day(session, athlete, day, load)
        a_day(session, athlete, date(2027, 1, 13), 60.0, fitness=45.0)
        athlete_id = athlete.id
    the_double_days(engine, athlete_id, days)
    return athlete_id


def the_plan(engine: Engine, plan_id: uuid.UUID) -> tuple[dict[str, object], list[date], str]:
    """The plan's copy of its inputs, the double days its week holds (`double_days` on the
    week's phase of the file with the block) and the week's kind."""
    with Session(engine) as session:
        week = generated_week(session, session.get_one(Plan, plan_id))
        held = double_days(
            session_values(week.standing), LAID.phase(cast(PhaseName, week.week.phase))
        )
        return dict(week.plan.parameters), sorted(held), week.week.kind


# --- Generate -------------------------------------------------------------------------------


def test_generate_on_a_file_with_the_block_stores_a_week_with_double_days_and_says_so(
    engine: Engine,
) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])

    plan_id = generated(engine, athlete_id, installed=WITH_THE_BLOCK)

    copy, held, kind = the_plan(engine, plan_id)
    assert kind == "build"
    assert held == [TUESDAY, THURSDAY]
    assert copy["preferences"] == {
        "long_ride_day": "sat",
        "rest_day": "mon",
        "easy_rides": "outdoor",
        "doubles": ["tue", "thu"],
    }
    assert doubles_planned(copy) == ("tue", "thu")


def test_the_same_request_twice_stores_one_plan_and_a_changed_preference_a_new_one(
    engine: Engine,
) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    first = generated(engine, athlete_id, installed=WITH_THE_BLOCK)
    stored = counts(engine)

    again = generated(engine, athlete_id, installed=WITH_THE_BLOCK)

    assert again == first
    assert counts(engine) == stored

    the_double_days(engine, athlete_id, ["tue"])
    changed = generated(engine, athlete_id, installed=WITH_THE_BLOCK, replace=True)

    assert changed != first
    assert counts(engine)["plan"] == 2
    copy, held, _ = the_plan(engine, changed)
    assert doubles_planned(copy) == ("tue",)
    assert held == [TUESDAY]


def test_on_a_file_without_the_block_the_double_days_are_not_read(engine: Engine) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])

    plan_id = generated(engine, athlete_id, installed=WITHOUT_THE_BLOCK)

    copy, _, _ = the_plan(engine, plan_id)
    assert copy["preferences"] == {
        "long_ride_day": "sat",
        "rest_day": "mon",
        "easy_rides": "outdoor",
    }
    with Session(engine) as session:
        week = generated_week(session, session.get_one(Plan, plan_id))
        # No phase of that file has the block: no day of its week is a double day.
        assert double_days(session_values(week.standing), LAID.phase(week.week.phase)) == {}  # type: ignore[arg-type]
    # The plan stored with the preference is the plan of no preference: with none, the
    # same Generate answers it and writes nothing.
    stored = counts(engine)
    the_double_days(engine, athlete_id, [])

    assert generated(engine, athlete_id, installed=WITHOUT_THE_BLOCK) == plan_id
    assert counts(engine) == stored


# --- the levels last planned --------------------------------------------------------------


def threshold(day: date, start: time, template_id: str, level: int) -> PlannedSession:
    """A made-up key session of category moderate: a threshold session."""
    return replace(
        a_session_value(day=day, start=start, key=True, level=level),
        template_id=template_id,
        category="moderate",
    )


def test_the_levels_last_planned_leave_out_a_double_days_sessions_on_a_file_with_the_block(
    engine: Engine,
) -> None:
    # The week of the 11th, stored by hand: Tuesday the 12th a single threshold ride of
    # the 8-minute template at level 2; Thursday the 14th a double day, the 8-minute and
    # the 12-minute templates at level 0.
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        athlete_id = athlete.id
        a_stored_week(
            session,
            athlete,
            THIS_MONDAY,
            [
                threshold(date(2027, 1, 12), time(6, 0), "bike_threshold_8min", 2),
                threshold(date(2027, 1, 14), time(6, 0), "bike_threshold_8min", 0),
                threshold(date(2027, 1, 14), time(17, 30), "bike_threshold_12min", 0),
            ],
            made_at=NOW,
        )

    with Session(engine) as session:
        monday = generated_week(session, session.scalars(select(Plan)).one()).week.week_start
        with_block = levels_last_planned(session, athlete_id, week_of(MONDAY), LAID)
        without = levels_last_planned(
            session, athlete_id, week_of(MONDAY), without_double_days(shown_norwegian())
        )

    assert monday == THIS_MONDAY
    # With the block: Thursday is a double day and is not read, so the 8-minute template's
    # latest level is Tuesday's 2, and the 12-minute one has none.
    assert with_block == {"bike_threshold_8min": 2}
    # Without it, as before: Thursday's level 0 is the latest of both, and a level of 0 is
    # left out.
    assert without == {}


# --- "Make again" -------------------------------------------------------------------------


def rows_of(engine: Engine, plan_id: uuid.UUID) -> list[PlannedSessionRow]:
    with Session(engine, expire_on_commit=False) as session:
        return list(generated_week(session, session.get_one(Plan, plan_id)).rows)


def changed(engine: Engine, athlete_id: uuid.UUID, commands: list[Command]) -> None:
    """Preview the commands on the week of the 18th, then apply them with the token."""
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        token = preview_change(
            session, athlete, WITH_THE_BLOCK, shipped_threshold_tests(), NOW, MONDAY, commands
        ).token
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, athlete_id)
        apply_change(
            session,
            athlete,
            WITH_THE_BLOCK,
            shipped_threshold_tests(),
            NOW,
            MONDAY,
            commands,
            token,
        )


def single(rows: list[PlannedSessionRow], day: date) -> PlannedSessionRow:
    (found,) = [row for row in rows if row.local_date == day]
    return found


def test_make_again_keeps_a_locked_session_and_holds_the_double_days_again(
    engine: Engine,
) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    plan_id = generated(engine, athlete_id, installed=WITH_THE_BLOCK)
    rows = rows_of(engine, plan_id)
    # Saturday's single session locked; one of Tuesday's double day deleted, so the week
    # no longer holds that double day.
    locked = single(rows, SATURDAY)
    morning = min(
        (row for row in rows if row.local_date == TUESDAY), key=lambda row: row.start_time
    )
    changed(engine, athlete_id, [LockSession(locked.id)])
    changed(engine, athlete_id, [DeleteSession(morning.id)])
    assert the_plan(engine, plan_id)[1] == [THURSDAY]

    changed(engine, athlete_id, [RegenerateWeek()])

    after = rows_of(engine, plan_id)
    kept = single(after, SATURDAY)
    assert (kept.id, kept.locked, kept.template_id, kept.start_time) == (
        locked.id,
        True,
        locked.template_id,
        locked.start_time,
    )
    assert the_plan(engine, plan_id)[1] == [TUESDAY, THURSDAY]


def rebuild_doubles(engine: Engine, athlete_id: uuid.UUID) -> tuple[Weekday, ...]:
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        rebuild = read_week(
            session, athlete, WITH_THE_BLOCK, shipped_threshold_tests(), NOW, MONDAY
        ).editing.rebuild
        assert rebuild is not None
        return rebuild.doubles


def test_make_again_asks_the_plans_double_days_by_the_weeks_kind(engine: Engine) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    plan_id = generated(engine, athlete_id, installed=WITH_THE_BLOCK)

    assert rebuild_doubles(engine, athlete_id) == ("tue", "thu")
    # The plan's days as made, not the preference as it stands now.
    the_double_days(engine, athlete_id, ["wed"])
    assert rebuild_doubles(engine, athlete_id) == ("tue", "thu")
    # A week whose stored kind is recovery asks for none.
    with Session(engine) as session, session.begin():
        session.execute(update(PlanWeek).where(PlanWeek.plan_id == plan_id).values(kind="recovery"))
    assert rebuild_doubles(engine, athlete_id) == ()


# --- the double days left out -------------------------------------------------------------


def left_out(engine: Engine, plan_id: uuid.UUID, installed: Installed) -> tuple[Weekday, ...]:
    with Session(engine) as session:
        return doubles_left_out_of(
            generated_week(session, session.get_one(Plan, plan_id)), installed
        )


def test_a_week_that_holds_one_of_two_wished_days_names_the_other(engine: Engine) -> None:
    # Wednesday has one window, and holds no double day.
    athlete_id = a_cyclist(engine, ["tue", "wed"])
    plan_id = generated(engine, athlete_id, installed=WITH_THE_BLOCK)

    assert the_plan(engine, plan_id)[1] == [TUESDAY]
    assert left_out(engine, plan_id, WITH_THE_BLOCK) == ("wed",)
    # The plan's file installed with another hash: what a double day is is not judged
    # against another file.
    assert left_out(engine, plan_id, Installed([])) == ()


def test_an_edited_week_names_no_double_day_left_out(engine: Engine) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    plan_id = generated(engine, athlete_id, installed=WITH_THE_BLOCK)
    assert left_out(engine, plan_id, WITH_THE_BLOCK) == ()
    morning = min(
        (row for row in rows_of(engine, plan_id) if row.local_date == TUESDAY),
        key=lambda row: row.start_time,
    )

    changed(engine, athlete_id, [DeleteSession(morning.id)])

    # Tuesday holds one threshold session now, and the week is the athlete's.
    assert the_plan(engine, plan_id)[1] == [THURSDAY]
    assert left_out(engine, plan_id, WITH_THE_BLOCK) == ()
