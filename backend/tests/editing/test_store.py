"""A change to a generated week, previewed and stored (spec 12.2, step 11 of stage 3).

On the made-up week of `tests.editing.stored_week`, on the test database. Every
number expected of an edit is worked out by hand beside its test.
"""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, Text, delete, func, literal_column, select
from sqlalchemy.orm import Session

from app.athlete.availability import Window, to_stored
from app.athlete.inputs import Refused
from app.athlete.week import week_of
from app.db.base import Base
from app.db.models import Athlete, AvailabilityOverride, AvailabilityWindow, Plan, PlanChange
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.commands import (
    AddSession,
    Command,
    LockSession,
    MoveSession,
    ResizeSession,
    SkipSession,
)
from app.editing.store import (
    FILE_CHANGED,
    NOT_AS_PREVIEWED,
    NOT_GENERATED,
    CommandsRefused,
    Previewed,
    apply_change,
    preview_change,
    read_week,
)
from app.editing.stored import held_to_json, violation_to_json
from app.methodology.loader import Installed
from app.planner.store import week_before
from app.validation.violation import Where
from tests.api.made_up_plans import ANOTHER_HASH, store_planned
from tests.editing.stored_week import (
    FRIDAY,
    MADE_AT,
    MONDAY,
    NOW,
    PARAMETERS,
    SATURDAY,
    TODAY,
    StoredWeek,
    a_series_day,
    a_stored_week,
    polarized,
    sessions,
)

pytestmark = pytest.mark.db

TOLERANCE = 1e-9


@pytest.fixture
def week(engine: Engine) -> StoredWeek:
    return a_stored_week(engine)


def installed() -> Installed:
    return Installed([polarized()])


def athlete_of(session: Session, week: StoredWeek) -> Athlete:
    return session.get_one(Athlete, week.athlete_id)


def previewed(
    engine: Engine,
    week: StoredWeek,
    commands: list[Command],
    *,
    now: datetime = NOW,
    monday: date = MONDAY,
    methodologies: Installed | None = None,
) -> Previewed:
    with Session(engine) as session:
        return preview_change(
            session,
            athlete_of(session, week),
            installed() if methodologies is None else methodologies,
            now,
            monday,
            commands,
        )


def applied(
    engine: Engine,
    week: StoredWeek,
    commands: list[Command],
    token: str,
    *,
    now: datetime = NOW,
    monday: date = MONDAY,
    methodologies: Installed | None = None,
) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        change = apply_change(
            session,
            athlete_of(session, week),
            installed() if methodologies is None else methodologies,
            now,
            monday,
            commands,
            token,
        )
        return change.id


def preview_and_apply(
    engine: Engine, week: StoredWeek, commands: list[Command], *, now: datetime = NOW
) -> tuple[Previewed, uuid.UUID]:
    found = previewed(engine, week, commands, now=now)
    return found, applied(engine, week, commands, found.token, now=now)


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


def row(engine: Engine, session_id: uuid.UUID) -> PlannedSessionRow:
    with Session(engine, expire_on_commit=False) as session:
        return session.get_one(PlannedSessionRow, session_id)


def xmins(engine: Engine) -> dict[uuid.UUID, str]:
    """The transaction that last wrote each stored session (PostgreSQL's `xmin`)."""
    with Session(engine) as session:
        found = session.execute(
            select(PlannedSessionRow.id, literal_column("planned_session.xmin::text", Text))
        )
        return {row.id: str(row[1]) for row in found}


def changes(engine: Engine) -> list[PlanChange]:
    with Session(engine, expire_on_commit=False) as session:
        return list(session.scalars(select(PlanChange).order_by(PlanChange.made_at)))


def published(engine: Engine, session_id: uuid.UUID) -> None:
    """Mark a session as the publisher would have, by hand: made-up values."""
    with Session(engine) as session, session.begin():
        found = session.get_one(PlannedSessionRow, session_id)
        found.remote_event_id = 4_242
        found.published_hash = "ab" * 32
        found.published_at = datetime(2027, 1, 12, 9, 30, tzinfo=UTC)
        found.remote_seconds = 3_600
        found.remote_load = 43


def what_was_published(found: PlannedSessionRow) -> tuple[Any, ...]:
    return (
        found.remote_event_id,
        found.published_hash,
        found.published_at,
        found.remote_seconds,
        found.remote_load,
    )


def refusal_of_preview(engine: Engine, week: StoredWeek, commands: list[Command], **kw: Any) -> str:
    with pytest.raises(Refused) as refused:
        previewed(engine, week, commands, **kw)
    return refused.value.sentence


def refusal_of_apply(
    engine: Engine, week: StoredWeek, commands: list[Command], token: str, **kw: Any
) -> str:
    with pytest.raises(Refused) as refused:
        applied(engine, week, commands, token, **kw)
    return refused.value.sentence


# --- reading a week -------------------------------------------------------------------------


def test_the_week_is_read_with_every_row_its_plan_and_what_it_is_checked_against(
    engine: Engine, week: StoredWeek
) -> None:
    with Session(engine) as session:
        found = read_week(session, athlete_of(session, week), installed(), NOW, MONDAY)

        assert [one.id for one in found.rows] == week.ids
        assert [one.id for one in found.held] == week.ids
        assert all(one.origin == "engine" and not one.locked for one in found.held)
        assert found.editing.today == TODAY
        assert found.editing.phase == "build"
        assert found.editing.sports == ("bike",)
        assert (found.editing.snapshot.ftp, found.editing.snapshot.lthr) == (250.0, 160.0)
        assert found.last_change is None
        context = found.checked.context
        # Monday has no window; Tuesday to Friday 17:00 to 20:00.
        assert context.windows[MONDAY] == ()
        assert [(one.start, one.end) for one in context.windows[FRIDAY]] == [
            (time(17, 0), time(20, 0))
        ]
        # No series and no week before: 0 fitness, 0 fatigue, nothing before.
        assert context.fitness_before == 0.0
        assert found.checked.fatigue_before == 0.0
        assert tuple(context.before) == ()
        assert context.planned_days == 7
        assert found.checked.sports == ("bike",)


# --- preview --------------------------------------------------------------------------------


def test_a_preview_writes_nothing(engine: Engine, week: StoredWeek) -> None:
    before = every_table(engine)

    found = previewed(
        engine,
        week,
        [
            MoveSession(session=week.easy_indoors, day=FRIDAY, start=time(18, 0)),
            SkipSession(session=week.long_ride),
            AddSession(
                day=FRIDAY,
                start=time(19, 0),
                template="bike_endurance_trainer",
                level=None,
                seconds=1_800,
            ),
        ],
    )

    assert every_table(engine) == before
    assert len(found.token) == 64
    assert len(found.after) == 6


# --- apply ------------------------------------------------------------------------------------


def test_a_resize_changes_its_row_in_place_and_leaves_the_others_untouched(
    engine: Engine, week: StoredWeek
) -> None:
    published(engine, week.easy_indoors)
    kept = what_was_published(row(engine, week.easy_indoors))
    before = xmins(engine)

    preview_and_apply(engine, week, [ResizeSession(session=week.easy_indoors, seconds=5_400)])

    found = row(engine, week.easy_indoors)
    # One step of 5,400 s at 0.56 to 0.75 of FTP, its middle 0.655 the whole time, so
    # its normalized power is 0.655 of FTP: 1.5 h x 0.655^2 x 100 = 1.5 x 42.9025 =
    # 64.35375. Its targets 250 x 0.56 = 140 and 250 x 0.75 = 187.5 -> 188 W; 0.655
    # is up to 0.75 of FTP: low.
    assert found.seconds == 5_400
    assert found.planned_load == pytest.approx(64.35375, abs=TOLERANCE)
    assert found.steps == [
        {
            "kind": "work",
            "seconds": 5400,
            "anchor": "ftp",
            "fraction": [0.56, 0.75],
            "power_equivalent": None,
            "resolved": [140, 188],
        }
    ]
    assert found.time_in_zones == {"low": 5400, "moderate": 0, "high": 0}
    assert (found.local_date, found.start_time) == (date(2027, 1, 20), time(17, 30))
    assert (found.template_id, found.title) == ("bike_endurance_trainer", "Endurance ride indoors")
    assert (found.reason, found.is_key, found.level) == ("fill", False, None)
    assert (found.origin, found.locked, found.status) == ("manual", True, "planned")
    # Published, it keeps the five columns of what was published to the byte.
    assert what_was_published(found) == kept
    after = xmins(engine)
    assert after[week.easy_indoors] != before[week.easy_indoors]
    # No row the command did not touch was written.
    assert {key: value for key, value in after.items() if key != week.easy_indoors} == {
        key: value for key, value in before.items() if key != week.easy_indoors
    }


def test_an_added_session_is_a_new_row_of_the_plans_generated_week(
    engine: Engine, week: StoredWeek
) -> None:
    _, change_id = preview_and_apply(
        engine,
        week,
        [
            AddSession(
                day=FRIDAY,
                start=time(17, 15),
                template="bike_endurance_trainer",
                level=None,
                seconds=2_700,
            )
        ],
    )

    with Session(engine) as session:
        stored = session.scalars(
            select(PlannedSessionRow).where(PlannedSessionRow.id.not_in(week.ids))
        ).all()
        (added,) = stored
        easy = session.get_one(PlannedSessionRow, week.easy_indoors)
        # In the plan's generated week, like the sessions Generate stored.
        assert added.plan_week_id == easy.plan_week_id
        # 0.75 h x 0.655^2 x 100 = 0.75 x 42.9025 = 32.176875.
        assert added.planned_load == pytest.approx(32.176875, abs=TOLERANCE)
        assert (added.local_date, added.start_time, added.seconds) == (
            FRIDAY,
            time(17, 15),
            2_700,
        )
        assert (added.origin, added.locked, added.status) == ("manual", True, "planned")
        assert added.title == "Endurance ride indoors"
        assert added.remote_event_id is None
        (change,) = session.scalars(select(PlanChange)).all()
        assert change.id == change_id
        # Nothing stood before it: `before` is empty and `after` holds it with its new id.
        assert change.before == []
        assert [one["id"] for one in change.after] == [str(added.id)]
        assert added.id.version == 7


def test_the_change_keeps_its_commands_sessions_violations_token_actor_and_time(
    engine: Engine, week: StoredWeek
) -> None:
    held_before = {one.id: one for one in read_held(engine, week)}
    commands: list[Command] = [
        # Friday 20:30: past the end of the evening window at 20:00.
        MoveSession(session=week.easy_indoors, day=FRIDAY, start=time(20, 30)),
        SkipSession(session=week.short_intervals),
    ]
    found, change_id = preview_and_apply(engine, week, commands)

    (change,) = changes(engine)
    assert change.id == change_id
    assert change.commands == [
        {
            "type": "move_session",
            "session": str(week.easy_indoors),
            "day": "2027-01-22",
            "start": "20:30:00",
        },
        {"type": "skip_session", "session": str(week.short_intervals)},
    ]
    # The touched sessions in the week's order: Wednesday's ride, Thursday's intervals.
    assert change.before == [
        held_to_json(held_before[week.easy_indoors]),
        held_to_json(held_before[week.short_intervals]),
    ]
    moved, skipped = change.after
    assert (moved["id"], moved["day"], moved["start"]) == (
        str(week.easy_indoors),
        "2027-01-22",
        "20:30:00",
    )
    assert (moved["origin"], moved["locked"], moved["status"]) == ("manual", True, "planned")
    assert moved["session"] == held_to_json(held_before[week.easy_indoors])["session"]
    # Skipping changes only the status.
    assert (skipped["origin"], skipped["locked"], skipped["status"]) == ("engine", False, "skipped")
    assert change.token == found.token
    assert change.actor == "athlete"
    assert change.made_at == NOW
    assert change.violations == [
        violation_to_json(one, new)
        for one, new in zip(found.preview.after.violations, found.preview.new, strict=True)
    ]
    outside = {
        "invariant": "S-WINDOW",
        "case": "outside_window",
        "where": {"week": "2027-01-18", "day": "2027-01-22", "start": "20:30:00", "step": None},
        "new": True,
    }
    assert outside in change.violations
    # No measured number and no sentence.
    assert all(set(one) == {"invariant", "case", "where", "new"} for one in change.violations)


def read_held(engine: Engine, week: StoredWeek) -> tuple[Any, ...]:
    with Session(engine) as session:
        return read_week(session, athlete_of(session, week), installed(), NOW, MONDAY).held


def test_the_same_apply_twice_stores_one_change_and_answers_it(
    engine: Engine, week: StoredWeek
) -> None:
    commands: list[Command] = [SkipSession(session=week.long_ride)]
    found, first = preview_and_apply(engine, week, commands)
    tables = every_table(engine)

    second = applied(engine, week, commands, found.token)

    assert second == first
    assert every_table(engine) == tables
    assert len(changes(engine)) == 1


def test_an_apply_after_another_change_is_not_as_previewed(
    engine: Engine, week: StoredWeek
) -> None:
    commands: list[Command] = [SkipSession(session=week.long_ride)]
    first = previewed(engine, week, commands)
    preview_and_apply(engine, week, [LockSession(session=week.easy_outdoors)])
    tables = every_table(engine)

    assert refusal_of_apply(engine, week, commands, first.token) == NOT_AS_PREVIEWED
    assert every_table(engine) == tables


def test_a_window_removed_between_preview_and_apply_is_not_as_previewed(
    engine: Engine, week: StoredWeek
) -> None:
    commands: list[Command] = [
        MoveSession(session=week.easy_indoors, day=FRIDAY, start=time(18, 0))
    ]
    found = previewed(engine, week, commands)
    # Inside Friday's window when previewed: no violation on Friday.
    assert not any(one.where.day == FRIDAY for one in found.preview.after.violations)
    with Session(engine) as session, session.begin():
        session.execute(
            delete(AvailabilityWindow).where(
                AvailabilityWindow.athlete_id == week.athlete_id,
                AvailabilityWindow.weekday == "fri",
            )
        )
    tables = every_table(engine)

    assert refusal_of_apply(engine, week, commands, found.token) == NOT_AS_PREVIEWED
    assert every_table(engine) == tables
    # Previewed again, Friday has no window: a new violation, and another token.
    again = previewed(engine, week, commands)
    assert ("S-WINDOW", "no_window_that_day", FRIDAY) in {
        (one.invariant, one.case, one.where.day) for one in again.preview.after.violations
    }
    assert again.token != found.token


def test_new_fitness_that_changes_no_violation_does_not_refuse_the_apply(
    engine: Engine, week: StoredWeek
) -> None:
    a_series_day(engine, week.athlete_id, TODAY, 80.0)
    commands: list[Command] = [SkipSession(session=week.easy_outdoors)]
    found = previewed(engine, week, commands)
    # A sync rebuilds the series: today's fitness is 78 now.
    a_series_day(engine, week.athlete_id, TODAY, 78.0)

    applied(engine, week, commands, found.token)

    assert len(changes(engine)) == 1


def test_new_fitness_that_brings_a_ramp_refuses_the_apply(engine: Engine, week: StoredWeek) -> None:
    # From a fitness of 80 on Wednesday, carried over four days of nothing planned
    # to 80 e^(-4/42) = 72.7 on the Sunday before the week, the week's loads (about
    # 300 over seven days, 43 a day) bring fitness down: no W-RAMP. From 0, the
    # same loads raise it by more than the file's 5 a week.
    a_series_day(engine, week.athlete_id, TODAY, 80.0)
    commands: list[Command] = [SkipSession(session=week.easy_outdoors)]
    found = previewed(engine, week, commands)
    assert "W-RAMP" not in {one.invariant for one in found.preview.after.violations}
    a_series_day(engine, week.athlete_id, TODAY, 0.0)
    tables = every_table(engine)

    assert refusal_of_apply(engine, week, commands, found.token) == NOT_AS_PREVIEWED
    assert every_table(engine) == tables
    again = previewed(engine, week, commands)
    assert "W-RAMP" in {one.invariant for one in again.preview.after.violations}


def test_a_commands_refusal_writes_nothing_even_after_a_command_that_applies(
    engine: Engine, week: StoredWeek
) -> None:
    # The first skip applies; the second finds the session skipped.
    commands: list[Command] = [
        SkipSession(session=week.long_ride),
        SkipSession(session=week.long_ride),
    ]
    tables = every_table(engine)

    with pytest.raises(CommandsRefused) as refused:
        previewed(engine, week, commands)
    assert (refused.value.refusal.at, refused.value.refusal.case) == (1, "skipped_session")
    with pytest.raises(CommandsRefused):
        applied(engine, week, commands, "0" * 64)
    assert every_table(engine) == tables


# --- the refusals of the store --------------------------------------------------------------


@pytest.mark.parametrize(
    "monday",
    [
        date(2027, 1, 25),  # a Monday never generated
        date(2027, 1, 19),  # the Tuesday of the week generated
        date(2027, 1, 11),  # the Monday before
    ],
)
def test_a_week_not_generated_is_refused(engine: Engine, week: StoredWeek, monday: date) -> None:
    commands: list[Command] = [SkipSession(session=week.long_ride)]
    tables = every_table(engine)

    assert refusal_of_preview(engine, week, commands, monday=monday) == NOT_GENERATED
    assert refusal_of_apply(engine, week, commands, "0" * 64, monday=monday) == NOT_GENERATED
    assert every_table(engine) == tables


def test_a_methodology_no_longer_installed_is_refused(engine: Engine, week: StoredWeek) -> None:
    commands: list[Command] = [SkipSession(session=week.long_ride)]
    tables = every_table(engine)

    assert refusal_of_preview(engine, week, commands, methodologies=Installed([])) == FILE_CHANGED
    assert (
        refusal_of_apply(engine, week, commands, "0" * 64, methodologies=Installed([]))
        == FILE_CHANGED
    )
    assert every_table(engine) == tables


def test_a_methodology_file_with_another_hash_is_refused(engine: Engine, week: StoredWeek) -> None:
    with Session(engine) as session, session.begin():
        plan = session.scalars(select(Plan)).one()
        plan.methodology_hash = ANOTHER_HASH
    commands: list[Command] = [SkipSession(session=week.long_ride)]
    tables = every_table(engine)

    assert refusal_of_preview(engine, week, commands) == FILE_CHANGED
    assert refusal_of_apply(engine, week, commands, "0" * 64) == FILE_CHANGED
    assert every_table(engine) == tables


def test_the_sentences_are_fixed() -> None:
    assert NOT_GENERATED == "That week has not been generated."
    assert FILE_CHANGED == (
        "This week was made with a methodology file that is no longer installed."
        " It cannot be edited."
    )
    assert NOT_AS_PREVIEWED == (
        "The week is no longer as it was previewed. Preview the change again."
    )


# --- what an edit reaches ---------------------------------------------------------------------


def test_a_week_generated_again_is_edited_in_its_newest_plan_alone(
    engine: Engine, week: StoredWeek
) -> None:
    newer = store_planned(
        engine,
        week.athlete_id,
        MONDAY,
        sessions(),
        polarized(),
        made_at=MADE_AT + timedelta(hours=1),
        parameters=dict(PARAMETERS),
    )
    with Session(engine) as session:
        earlier = {
            one.id: tuple(getattr(one, column.key) for column in PlannedSessionRow.__table__.c)
            for one in session.scalars(
                select(PlannedSessionRow).where(PlannedSessionRow.id.in_(week.ids))
            )
        }
    xmin_before = xmins(engine)
    newer_long_ride = newer[3]

    preview_and_apply(engine, week, [SkipSession(session=newer_long_ride)])

    with Session(engine) as session:
        assert {
            one.id: tuple(getattr(one, column.key) for column in PlannedSessionRow.__table__.c)
            for one in session.scalars(
                select(PlannedSessionRow).where(PlannedSessionRow.id.in_(week.ids))
            )
        } == earlier
        assert session.get_one(PlannedSessionRow, newer_long_ride).status == "skipped"
        (change,) = session.scalars(select(PlanChange)).all()
        newest = session.scalars(select(Plan).order_by(Plan.made_at.desc()).limit(1)).one()
        assert change.plan_id == newest.id
    assert all(xmins(engine)[one] == xmin_before[one] for one in week.ids)
    # A session of the earlier plan is not in the newest plan's week.
    commands: list[Command] = [SkipSession(session=week.long_ride)]
    with pytest.raises(CommandsRefused) as refused:
        previewed(engine, week, commands)
    assert refused.value.refusal.case == "no_such_session"


def test_the_next_weeks_generate_reads_the_week_as_edited(engine: Engine, week: StoredWeek) -> None:
    preview_and_apply(
        engine,
        week,
        [
            MoveSession(session=week.easy_indoors, day=FRIDAY, start=time(18, 0)),
            SkipSession(session=week.long_ride),
        ],
    )

    with Session(engine) as session:
        before = week_before(session, week.athlete_id, week_of(date(2027, 1, 25)))
    assert before is not None
    # The four that stand, the moved one on Friday at 18:00; the skipped long ride
    # is not handed on.
    assert [(one.day, one.start, one.template_id) for one in before.sessions] == [
        (date(2027, 1, 19), time(17, 30), "bike_long_intervals"),
        (date(2027, 1, 21), time(17, 30), "bike_short_intervals"),
        (FRIDAY, time(18, 0), "bike_endurance_trainer"),
        (date(2027, 1, 24), time(7, 30), "bike_endurance_outdoor"),
    ]
    assert SATURDAY not in {one.day for one in before.sessions}


def test_the_single_day_of_a_day_that_has_passed_holds_its_windows(
    engine: Engine, week: StoredWeek
) -> None:
    # On Monday the 18th, a single day gives Monday a window from 17:00 to 20:00 and a
    # ride is added at 17:30, inside it.
    monday_noon = datetime(2027, 1, 18, 15, 0, tzinfo=UTC)
    with Session(engine) as session, session.begin():
        session.add(
            AvailabilityOverride(
                athlete_id=week.athlete_id,
                local_date=MONDAY,
                windows=to_stored([Window(start=time(17, 0), end=time(20, 0), sports=None)]),
            )
        )
    preview_and_apply(
        engine,
        week,
        [
            AddSession(
                day=MONDAY,
                start=time(17, 30),
                template="bike_endurance_trainer",
                level=None,
                seconds=2_700,
            )
        ],
        now=monday_noon,
    )
    tuesday_noon = datetime(2027, 1, 19, 15, 0, tzinfo=UTC)
    on_monday = Where(week_first_day=MONDAY, day=MONDAY, start=time(17, 30))

    # On Tuesday, Monday has passed; its single day is still read.
    found = previewed(engine, week, [SkipSession(session=week.long_ride)], now=tuesday_noon)
    assert not any(
        one.invariant == "S-WINDOW" and one.where == on_monday
        for one in found.preview.after.violations
    )
    # Without it, Monday has no window and the ride breaks S-WINDOW.
    with Session(engine) as session, session.begin():
        session.execute(delete(AvailabilityOverride))
    found = previewed(engine, week, [SkipSession(session=week.long_ride)], now=tuesday_noon)
    assert ("S-WINDOW", "no_window_that_day", on_monday) in {
        (one.invariant, one.case, one.where) for one in found.preview.after.violations
    }


def test_no_change_is_stored_by_a_preview_and_one_by_an_apply(
    engine: Engine, week: StoredWeek
) -> None:
    previewed(engine, week, [SkipSession(session=week.long_ride)])
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(PlanChange)) == 0
    preview_and_apply(engine, week, [SkipSession(session=week.long_ride)])
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(PlanChange)) == 1
