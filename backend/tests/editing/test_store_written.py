"""The coach's draft written into a stored week (`use_written`, step C4 of the coach).

On the made-up week of `tests.editing.stored_week` (bike only, FTP 250 W, LTHR 160,
Monday 18 January 2027, today Wednesday the 13th), on the test database.
"""

import uuid
from datetime import date, time
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.inputs import Refused
from app.db.models import Athlete, PlanChange
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.commands import Command, MoveSession, RegenerateWeek, RevertChange
from app.editing.preview import reading_of
from app.editing.store import (
    NOT_GENERATED,
    WEEK_CHANGED,
    CommandsRefused,
    apply_change,
    preview_change,
    read_week,
    use_written,
)
from app.editing.stored import violation_from_json
from app.methodology.loader import Installed
from app.planner.store import warnings_of
from app.planner.written import WrittenRefusal, WrittenSession, parse_session
from tests.editing.stored_week import (
    MONDAY,
    NOW,
    THURSDAY,
    StoredWeek,
    a_stored_week,
    polarized,
)
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db


@pytest.fixture
def week(engine: Engine) -> StoredWeek:
    return a_stored_week(engine)


def installed() -> Installed:
    return Installed([polarized()])


def tempo(day: date, start: str, *, title: str = "Coach's tempo ride") -> WrittenSession:
    """An hour indoors at 85 to 90% of FTP: 212.5 -> 213 and 225 W."""
    return parse_session(
        {
            "day": day.isoformat(),
            "start": start,
            "sport": "bike",
            "environment": "trainer",
            "title": title,
            "purpose": "Steady work below threshold.",
            "steps": [{"kind": "work", "seconds": 3_600, "anchor": "ftp", "range": [0.85, 0.9]}],
        }
    )


def reading(engine: Engine, week: StoredWeek) -> str:
    with Session(engine) as session:
        athlete = session.get_one(Athlete, week.athlete_id)
        found = read_week(session, athlete, installed(), shipped_threshold_tests(), NOW, MONDAY)
        return reading_of(found.held)


# The coach's made-up reason for its draft, stored with the change (step 8 of stage 4).
WHY = "Made up: a steadier week."


def written(
    engine: Engine,
    week: StoredWeek,
    *,
    remove: tuple[uuid.UUID, ...] = (),
    add: tuple[WrittenSession, ...] = (),
    remove_all: bool = False,
    read: str | None = None,
    monday: date = MONDAY,
) -> uuid.UUID:
    sent = reading(engine, week) if read is None else read
    with Session(engine) as session, session.begin():
        change = use_written(
            session,
            session.get_one(Athlete, week.athlete_id),
            installed(),
            shipped_threshold_tests(),
            NOW,
            monday,
            remove=remove,
            add=add,
            remove_all=remove_all,
            read=sent,
            why=WHY,
        )
        return change.id


def preview_and_apply(engine: Engine, week: StoredWeek, commands: list[Command]) -> uuid.UUID:
    with Session(engine) as session:
        athlete = session.get_one(Athlete, week.athlete_id)
        token = preview_change(
            session, athlete, installed(), shipped_threshold_tests(), NOW, MONDAY, commands
        ).token
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, week.athlete_id)
        return apply_change(
            session, athlete, installed(), shipped_threshold_tests(), NOW, MONDAY, commands, token
        ).id


def rows(engine: Engine) -> dict[uuid.UUID, PlannedSessionRow]:
    with Session(engine) as session:
        return {one.id: one for one in session.scalars(select(PlannedSessionRow))}


def change_of(engine: Engine, change_id: uuid.UUID) -> PlanChange:
    with Session(engine) as session:
        return session.get_one(PlanChange, change_id)


def everything(engine: Engine) -> tuple[list[Any], list[Any]]:
    with Session(engine) as session:
        return (
            [
                (one.id, one.status, one.origin, one.local_date, one.start_time)
                for one in session.scalars(select(PlannedSessionRow).order_by(PlannedSessionRow.id))
            ],
            [one.id for one in session.scalars(select(PlanChange))],
        )


def test_a_single_change_deletes_what_it_removes_and_stores_the_coachs_session(
    engine: Engine, week: StoredWeek
) -> None:
    change_id = written(
        engine, week, remove=(week.short_intervals,), add=(tempo(THURSDAY, "17:30"),)
    )

    found = rows(engine)
    assert found[week.short_intervals].status == "deleted"
    (added,) = [one for one in found.values() if one.id not in week.ids]
    assert (added.origin, added.locked, added.status) == ("coach", False, "planned")
    assert (added.template_id, added.level) == (None, None)
    assert (added.title, added.purpose) == ("Coach's tempo ride", "Steady work below threshold.")
    assert (added.local_date, added.start_time) == (THURSDAY, time(17, 30))
    for one in week.ids:
        if one != week.short_intervals:
            assert found[one].status == "planned"

    change = change_of(engine, change_id)
    # The athlete made the change; the coach drafted it.
    assert (change.actor, change.drafted_by, change.why) == ("athlete", "coach", WHY)
    assert change.commands[0]["type"] == "write_sessions"
    assert [one["id"] for one in change.before] == [str(week.short_intervals)]
    assert [one["id"] for one in change.after] == [str(week.short_intervals), str(added.id)]


def test_a_whole_week_written_replaces_every_session_from_today(
    engine: Engine, week: StoredWeek
) -> None:
    change_id = written(
        engine,
        week,
        remove_all=True,
        add=(tempo(THURSDAY, "17:30"), tempo(date(2027, 1, 23), "08:00", title="Coach's long")),
    )

    found = rows(engine)
    # Every session of the week is from today on and none is locked.
    assert {found[one].status for one in week.ids} == {"deleted"}
    added = sorted(
        (one for one in found.values() if one.id not in week.ids), key=lambda one: one.local_date
    )
    assert [(one.title, one.origin) for one in added] == [
        ("Coach's tempo ride", "coach"),
        ("Coach's long", "coach"),
    ]
    # The violations after it are the week's warnings, read back as a manual edit's.
    change = change_of(engine, change_id)
    with Session(engine) as session:
        warned = warnings_of(session, [change.plan_id])[change.plan_id]
    assert warned == tuple(violation_from_json(one) for one in change.violations)
    assert warned, "two sessions in a week planned for five break a rule"


def test_the_same_draft_used_twice_stores_one_change(engine: Engine, week: StoredWeek) -> None:
    read = reading(engine, week)
    first = written(
        engine, week, remove=(week.short_intervals,), add=(tempo(THURSDAY, "17:30"),), read=read
    )
    stored = everything(engine)
    second = written(
        engine, week, remove=(week.short_intervals,), add=(tempo(THURSDAY, "17:30"),), read=read
    )
    assert second == first
    assert everything(engine) == stored


def test_a_week_changed_since_the_draft_is_refused_and_nothing_is_written(
    engine: Engine, week: StoredWeek
) -> None:
    read = reading(engine, week)
    # The athlete moves a session after the draft was made.
    preview_and_apply(engine, week, [MoveSession(week.easy_indoors, THURSDAY, time(6, 0))])
    stored = everything(engine)
    with pytest.raises(Refused) as refused:
        written(engine, week, add=(tempo(date(2027, 1, 22), "17:30"),), read=read)
    assert refused.value.sentence == WEEK_CHANGED
    assert WEEK_CHANGED == "The week changed since this draft. Ask the coach for a new one."
    assert everything(engine) == stored


def test_a_draft_that_cannot_be_written_is_refused_and_nothing_is_written(
    engine: Engine, week: StoredWeek
) -> None:
    stored = everything(engine)
    # Thursday's short intervals stand from 17:30.
    with pytest.raises(CommandsRefused) as refused:
        written(engine, week, add=(tempo(THURSDAY, "17:00"),))
    assert refused.value.refusal.case == "draft_not_written"
    assert refused.value.refusal.written == WrittenRefusal("overlap", "add[0]")
    assert everything(engine) == stored


def test_a_week_not_generated_is_refused(engine: Engine, week: StoredWeek) -> None:
    with pytest.raises(Refused) as refused:
        written(
            engine, week, add=(tempo(THURSDAY, "06:00"),), read="0" * 64, monday=date(2027, 1, 25)
        )
    assert refused.value.sentence == NOT_GENERATED


def test_a_written_change_reverted_and_the_revert_reverted(
    engine: Engine, week: StoredWeek
) -> None:
    change_id = written(
        engine, week, remove=(week.short_intervals,), add=(tempo(THURSDAY, "17:30"),)
    )
    (added_id,) = [one for one in rows(engine) if one not in week.ids]

    undo = preview_and_apply(engine, week, [RevertChange(change=change_id)])
    found = rows(engine)
    assert found[week.short_intervals].status == "planned"
    # The coach's session stays, deleted, and still the coach's.
    assert (found[added_id].status, found[added_id].origin) == ("deleted", "coach")

    preview_and_apply(engine, week, [RevertChange(change=undo)])
    found = rows(engine)
    assert found[week.short_intervals].status == "deleted"
    assert (found[added_id].status, found[added_id].origin) == ("planned", "coach")


def test_a_week_written_and_made_again_replaces_the_coachs_sessions_not_locked(
    engine: Engine, week: StoredWeek
) -> None:
    written(engine, week, remove_all=True, add=(tempo(THURSDAY, "17:30"),))
    (coach_id,) = [one for one in rows(engine) if one not in week.ids]

    preview_and_apply(engine, week, [RegenerateWeek()])

    found = rows(engine)
    assert found[coach_id].status == "deleted"
    made = [one for one in found.values() if one.id not in (*week.ids, coach_id)]
    assert made
    assert {(one.origin, one.status) for one in made} == {("engine", "planned")}
    assert all(one.template_id is not None for one in made)


def test_the_reading_is_the_same_as_the_tool_will_compute_it(
    engine: Engine, week: StoredWeek
) -> None:
    before = reading(engine, week)
    assert before == reading(engine, week)
    written(engine, week, remove=(week.short_intervals,), add=(tempo(THURSDAY, "17:30"),))
    assert reading(engine, week) != before
