"""A week that holds a marker goal's threshold test, edited (step 16 of stage 3, part 2).

On the made-up week of `tests.editing.stored_week`, on the test database: the week of
Monday 18 to Sunday 24 January 2027 of the bike alone, made with the shipped Polarized
file, its Thursday's short intervals in place of which stands the shipped FTP test
(`bike_ftp_test_20`, 81 minutes from 17:30), as Generate stores a test week. Its plan's
copy holds the marker goal it read: the FTP, its day Thursday the 21st, a block of 6
weeks, the shipped test and the shipped tests' hash, the week at the last place of a
cycle of four (`focus.place_of`: 4 - 1 - 0 = 3). Every value expected is worked out by
hand beside its test, and the ruling on a week made again is the checker's ruling 15.
"""

import dataclasses
import uuid
from datetime import UTC, date, datetime, time

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.inputs import Refused
from app.db.models import Athlete
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.commands import (
    ApplyThreshold,
    DeleteSession,
    LockSession,
    MoveSession,
    Refusal,
    RegenerateWeek,
    ReplaceSession,
    RevertChange,
    SkipSession,
    SwapSessions,
    UnlockSession,
    apply,
)
from app.editing.options import options
from app.editing.store import FILE_CHANGED, WeekToEdit, read_history, read_week
from app.methodology.threshold_tests import LoadedThresholdTests
from app.planner.sessions import test_session
from tests.api.made_up_plans import store_planned
from tests.editing.stored_week import (
    MADE_AT,
    MONDAY,
    NOW,
    PARAMETERS,
    SNAPSHOT,
    THURSDAY,
    StoredWeek,
    an_athlete,
    polarized,
    sessions,
)
from tests.editing.test_store import installed, preview_and_apply, row
from tests.editing.test_store_redo import confirmed
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

TEST_ID = "bike_ftp_test_20"
TEST_NAME = "FTP test, 20 minutes"
# Wednesday the 20th at 12:00 in São Paulo: Monday and Tuesday gone by.
WEDNESDAY_NOON = datetime(2027, 1, 20, 15, 0, tzinfo=UTC)


def marker_copy(tests: LoadedThresholdTests) -> dict[str, object]:
    """The copy's marker goal, as `parameters` writes it."""
    return {
        "marker": "ftp",
        "day": "2027-01-21",
        "focus_weeks": 6,
        "test": TEST_ID,
        "tests_sha256": tests.sha256,
        "place": 3,
    }


def a_test_week(engine: Engine, *, with_marker: bool = True) -> StoredWeek:
    """The athlete and the week with the FTP test on Thursday; `with_marker` False stores
    the same sessions under a copy that read no marker goal."""
    tests = shipped_threshold_tests()
    made = sessions()
    made[2] = test_session(
        tests.by_marker["ftp"], day=THURSDAY, start=time(17, 30), snapshot=SNAPSHOT
    )
    parameters: dict[str, object] = dict(PARAMETERS)
    if with_marker:
        parameters["marker"] = marker_copy(tests)
    ids = store_planned(
        engine,
        an_athlete(engine),
        MONDAY,
        made,
        polarized(),
        made_at=MADE_AT,
        parameters=parameters,
        tests=tests,
    )
    with Session(engine) as session:
        athlete_id = session.scalars(select(Athlete.id)).one()
    return StoredWeek(athlete_id, *ids)


def another_tests_file() -> LoadedThresholdTests:
    """The shipped tests under another hash, as if the file had changed since."""
    return dataclasses.replace(shipped_threshold_tests(), sha256="0" * 64)


def read(
    engine: Engine,
    week: StoredWeek,
    *,
    now: datetime = NOW,
    tests: LoadedThresholdTests | None = None,
) -> WeekToEdit:
    with Session(engine, expire_on_commit=False) as session:
        return read_week(
            session,
            session.get_one(Athlete, week.athlete_id),
            installed(),
            shipped_threshold_tests() if tests is None else tests,
            now,
            MONDAY,
        )


def set_status(engine: Engine, session_id: uuid.UUID, **values: object) -> None:
    with Session(engine) as session, session.begin():
        found = session.get_one(PlannedSessionRow, session_id)
        for name, value in values.items():
            setattr(found, name, value)


@pytest.fixture
def week(engine: Engine) -> StoredWeek:
    return a_test_week(engine)


def test_the_test_is_stored_with_its_name_as_its_title(engine: Engine, week: StoredWeek) -> None:
    stored = row(engine, week.short_intervals)

    assert (stored.template_id, stored.title, stored.is_key) == (TEST_ID, TEST_NAME, True)


# --- the tests' file held like the methodology's ------------------------------------------


def test_a_changed_tests_file_refuses_every_edit_of_a_week_whose_plan_read_a_goal(
    engine: Engine, week: StoredWeek
) -> None:
    with pytest.raises(Refused) as refused:
        read(engine, week, tests=another_tests_file())

    assert refused.value.sentence == FILE_CHANGED


def test_a_changed_tests_file_still_has_the_weeks_history_read(
    engine: Engine, week: StoredWeek
) -> None:
    with Session(engine) as session:
        found = read_history(
            session,
            session.get_one(Athlete, week.athlete_id),
            installed(),
            another_tests_file(),
            NOW,
            MONDAY,
        )

    assert found.file_changed is True


def test_a_plan_that_read_no_goal_never_looks_at_the_tests_hash(engine: Engine) -> None:
    week = a_test_week(engine, with_marker=False)

    found = read(engine, week, tests=another_tests_file())

    assert found.editing.rebuild is not None
    assert (found.editing.rebuild.focus, found.editing.rebuild.test) == (None, None)


# --- "Make again": the week as the plan was made (the checker's ruling 15) -----------------


def test_make_again_reads_the_focus_and_the_test_from_the_copy(
    engine: Engine, week: StoredWeek
) -> None:
    rebuild = read(engine, week).editing.rebuild

    assert rebuild is not None
    # The block of 6 weeks ending with the week of the 18th began on 14 December.
    assert rebuild.focus == "bike"
    assert rebuild.test == shipped_threshold_tests().by_marker["ftp"]


def test_a_skipped_test_is_not_planned_again(engine: Engine, week: StoredWeek) -> None:
    set_status(engine, week.short_intervals, status="skipped")

    rebuild = read(engine, week).editing.rebuild

    assert rebuild is not None
    assert (rebuild.focus, rebuild.test) == ("bike", None)


def test_a_deleted_test_is_planned_again(engine: Engine, week: StoredWeek) -> None:
    set_status(engine, week.short_intervals, status="deleted")

    rebuild = read(engine, week).editing.rebuild

    assert rebuild is not None
    assert rebuild.test == shipped_threshold_tests().by_marker["ftp"]


def test_a_test_replaced_by_hand_is_planned_again(engine: Engine, week: StoredWeek) -> None:
    preview_and_apply(
        engine, week, [ReplaceSession(week.short_intervals, "bike_short_intervals", 0)]
    )
    assert row(engine, week.short_intervals).template_id == "bike_short_intervals"

    rebuild = read(engine, week).editing.rebuild

    assert rebuild is not None
    assert rebuild.test == shipped_threshold_tests().by_marker["ftp"]


def test_a_locked_test_is_kept_and_no_second_is_added(engine: Engine, week: StoredWeek) -> None:
    set_status(engine, week.short_intervals, locked=True)
    found = read(engine, week)
    assert found.editing.rebuild is not None
    assert found.editing.rebuild.test is not None

    after = apply(found.held, [RegenerateWeek()], found.editing)

    assert not isinstance(after, Refusal), after
    standing = [one for one in after if one.status == "planned"]
    tests = [one for one in standing if one.session.template_id == TEST_ID]
    assert [one.id for one in tests] == [week.short_intervals]


def test_a_deleted_test_comes_back_titled_with_its_name(engine: Engine, week: StoredWeek) -> None:
    set_status(engine, week.short_intervals, status="deleted")
    found = read(engine, week)

    after = apply(found.held, [RegenerateWeek()], found.editing)

    assert not isinstance(after, Refusal), after
    made = [
        one
        for one in after
        if one.id is None and one.status == "planned" and one.session.template_id == TEST_ID
    ]
    assert [one.title for one in made] == [TEST_NAME]


# --- what a test session takes ---------------------------------------------------------------


def test_a_test_takes_what_a_key_session_of_no_template_of_the_phase_takes(
    engine: Engine, week: StoredWeek
) -> None:
    found = read(engine, week)

    answer = options(found.held, found.editing, found.checked.context.windows)

    (test,) = [one for one in answer.sessions if one.id == week.short_intervals]
    # A key session: no resize; no template of the phase: no change of level.
    assert test.takes == (
        "move_session",
        "swap_sessions",
        "replace_session",
        "skip_session",
        "delete_session",
        "lock_session",
    )
    assert (test.lengths, test.levels) == (None, None)
    assert TEST_ID not in {one.id for one in answer.templates}


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(
            lambda week: MoveSession(week.short_intervals, THURSDAY, time(18, 0)), id="move"
        ),
        pytest.param(
            lambda week: SwapSessions(week.short_intervals, week.long_intervals), id="swap"
        ),
        pytest.param(
            lambda week: ReplaceSession(week.short_intervals, "bike_short_intervals", 0),
            id="replace",
        ),
        pytest.param(lambda week: SkipSession(week.short_intervals), id="skip"),
        pytest.param(lambda week: DeleteSession(week.short_intervals), id="delete"),
        pytest.param(lambda week: LockSession(week.short_intervals), id="lock"),
    ],
)
def test_each_command_a_test_takes_is_applied(
    engine: Engine, week: StoredWeek, command: object
) -> None:
    found = read(engine, week)

    after = apply(found.held, [command(week)], found.editing)  # type: ignore[operator]

    assert not isinstance(after, Refusal), after


def test_a_locked_test_takes_an_unlock(engine: Engine, week: StoredWeek) -> None:
    set_status(engine, week.short_intervals, locked=True)
    found = read(engine, week)

    answer = options(found.held, found.editing, found.checked.context.windows)

    (test,) = [one for one in answer.sessions if one.id == week.short_intervals]
    assert "unlock_session" in test.takes
    after = apply(found.held, [UnlockSession(week.short_intervals)], found.editing)
    assert not isinstance(after, Refusal), after


# --- a revert, an apply of thresholds and the history -----------------------------------------


def test_a_move_of_the_test_is_reverted_as_any_change(engine: Engine, week: StoredWeek) -> None:
    _, change = preview_and_apply(
        engine, week, [MoveSession(week.short_intervals, THURSDAY, time(18, 0))]
    )
    assert row(engine, week.short_intervals).start_time == time(18, 0)

    preview_and_apply(engine, week, [RevertChange(change)])

    stored = row(engine, week.short_intervals)
    assert (stored.start_time, stored.title, stored.template_id) == (
        time(17, 30),
        TEST_NAME,
        TEST_ID,
    )


def test_thresholds_applied_set_the_test_on_them(engine: Engine, week: StoredWeek) -> None:
    # An FTP of 300 W and the LTHR of 160 confirmed from 1 December, before the week.
    confirmed(engine, week, "ftp", 300.0, date(2026, 12, 1))
    confirmed(engine, week, "lthr", 160.0, date(2026, 12, 1))

    preview_and_apply(engine, week, [ApplyThreshold()])

    stored = row(engine, week.short_intervals)
    # The time trial of 20 minutes at 1.05 to 1.10 of an FTP of 300 W: 315 to 330 W.
    trial = stored.steps[-2]
    assert (trial["seconds"], trial["resolved"]) == (1_200, [315, 330])
    assert (stored.title, stored.template_id) == (TEST_NAME, TEST_ID)


def test_the_history_of_a_week_that_holds_a_test_is_read(engine: Engine, week: StoredWeek) -> None:
    preview_and_apply(engine, week, [SkipSession(week.short_intervals)])

    with Session(engine) as session:
        found = read_history(
            session,
            session.get_one(Athlete, week.athlete_id),
            installed(),
            shipped_threshold_tests(),
            WEDNESDAY_NOON,
            MONDAY,
        )

    assert found.file_changed is False
    ((change,),) = [plan.changes for plan in found.plans]
    assert change.takes_revert is True
    assert [one.title for one in change.change.after] == [TEST_NAME]
