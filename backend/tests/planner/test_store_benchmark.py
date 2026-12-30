"""Generate reads the athlete's running benchmark series (`app.planner.store`; step B4, part
2): `own_benchmark`, the one place that decides it, the installed rides handed or the file
that ships (`benchmarks_read`), a recovery week stored with the ride, a build week stored
as before, and a ride left out (`benchmark_left_out_of`).

The cyclist is `tests.planner.benchmark_plans`'s: her series on an FTP of 230 W, her plans
on 250 W, the week Generate makes on Wednesday 13 January 2027, Monday 18 to Sunday 24,
the recovery week of her base phase. Every row is made up.
"""

import uuid
from dataclasses import replace
from datetime import date, datetime

import pytest
from sqlalchemy import Engine, event, select
from sqlalchemy.orm import Session

from app.athlete.inputs import Refused
from app.db.models import Athlete, BenchmarkSeries, Plan
from app.db.models import PlannedSession as PlannedSessionRow
from app.methodology.benchmark_rides import LoadedBenchmarks, shipped
from app.planner import benchmarks
from app.planner.model import PlannedStep
from app.planner.plan import MadePlan, PlanInputs, benchmark_asked, make_plan
from app.planner.store import (
    ALREADY_PLANNED,
    benchmark_left_out_of,
    benchmarks_read,
    draft_week,
    generate,
    generated_week,
    own_benchmark,
    what_generate_reads,
)
from app.planner.stored import parameters
from tests.planner.benchmark_plans import (
    A_WEEK_LATER,
    RIDE_DAY,
    RIDE_START,
    SERIES_FTP,
    a_cyclist,
    a_series,
    another_ride,
    copy_of,
    end_the_series,
    with_a_series,
    without_a_series,
)
from tests.planner.test_store import (
    INSTALLED,
    MONDAY,
    NOW,
    TODAY,
    a_ready_triathlete,
    counts,
    generated,
    synced,
    week_read_back,
)
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

RIDE = shipped().ride


def inputs_of(
    engine: Engine, athlete_id: uuid.UUID, *, loaded: LoadedBenchmarks | None = None
) -> PlanInputs:
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        found = what_generate_reads(
            session, athlete, INSTALLED, shipped_threshold_tests(), NOW, benchmarks=loaded
        )
    assert found.inputs is not None, found.missing
    return found.inputs


def made_of(inputs: PlanInputs) -> MadePlan:
    answer = make_plan(inputs)
    assert isinstance(answer, MadePlan), answer
    return answer


def the_copy(engine: Engine, plan_id: uuid.UUID) -> dict[str, object]:
    with Session(engine) as session:
        return dict(session.get_one(Plan, plan_id).parameters)


def as_made(copy: dict[str, object]) -> dict[str, object]:
    """A stored copy without what the store writes beside it: what the weekly rules
    changed, none here."""
    assert copy["rules_changed"] == []
    return {key: value for key, value in copy.items() if key != "rules_changed"}


def left_out(engine: Engine, plan_id: uuid.UUID) -> bool:
    with Session(engine) as session:
        return benchmark_left_out_of(generated_week(session, session.get_one(Plan, plan_id)))


# --- the installed rides a reader works with ------------------------------------------------


def test_with_none_handed_the_file_that_ships_is_read() -> None:
    assert benchmarks_read(None) is shipped()
    assert benchmarks_read(another_ride()) == another_ride()


# --- the series a plan reads ----------------------------------------------------------------


def test_a_running_series_is_read_with_its_own_ftp(engine: Engine) -> None:
    inputs = inputs_of(engine, with_a_series(engine))

    assert inputs.benchmark == (RIDE, SERIES_FTP)
    # The plan's own FTP is the one in force on the week's Monday.
    assert inputs.snapshot.ftp == 250.0


def test_with_no_series_the_plan_reads_none(engine: Engine) -> None:
    assert inputs_of(engine, without_a_series(engine)).benchmark is None


def test_an_ended_series_is_not_read(engine: Engine) -> None:
    athlete_id = with_a_series(engine)
    with Session(engine) as session, session.begin():
        end_the_series(session, session.get_one(Athlete, athlete_id))

    assert inputs_of(engine, athlete_id).benchmark is None


def test_a_series_of_a_ride_whose_numbers_changed_since_is_not_read(engine: Engine) -> None:
    athlete_id = with_a_series(engine)

    # The file installed now makes another ride under the same id.
    assert inputs_of(engine, athlete_id, loaded=another_ride()).benchmark is None
    assert inputs_of(engine, athlete_id, loaded=shipped()).benchmark == (RIDE, SERIES_FTP)


def test_a_series_started_on_the_installed_ride_is_read_only_with_that_file(
    engine: Engine,
) -> None:
    # The one case in which a reader handed no file reads another plan than one handed the
    # installed file: another benchmarks' file installed, which only a test does.
    other = another_ride()
    with Session(engine) as session, session.begin():
        athlete = a_cyclist(session)
        a_series(session, athlete, loaded=other)
        athlete_id = athlete.id

    assert inputs_of(engine, athlete_id, loaded=other).benchmark == (other.ride, SERIES_FTP)
    assert inputs_of(engine, athlete_id).benchmark is None


def test_a_plan_without_the_bike_reads_no_series_and_asks_the_table_nothing(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_triathlete(session, sports=("run", "swim"))
        a_series(session, athlete, day=TODAY)
        athlete_id = athlete.id

    assert inputs_of(engine, athlete_id).benchmark is None
    asked: list[str] = []
    with Session(engine) as session:
        event.listen(engine, "before_cursor_execute", lambda *said: asked.append(said[2]))
        assert own_benchmark(session, athlete_id, ("run", "swim"), shipped()) is None
        assert asked == []
        assert own_benchmark(session, athlete_id, ("bike", "run"), shipped()) == (RIDE, 250)
        assert len(asked) == 1


def test_one_athletes_series_never_reaches_anothers_plan(engine: Engine) -> None:
    hers = with_a_series(engine)
    with Session(engine) as session, session.begin():
        other = a_cyclist(session)
        other.name = "Another made-up athlete"
        theirs = other.id

    assert inputs_of(engine, hers).benchmark == (RIDE, SERIES_FTP)
    assert inputs_of(engine, theirs).benchmark is None
    plan_id = generated(engine, theirs)
    assert "benchmark" not in the_copy(engine, plan_id)
    _, sessions = week_read_back(engine, theirs, MONDAY)
    assert not benchmarks.rides(sessions)
    with Session(engine) as session:
        assert session.scalars(select(BenchmarkSeries.athlete_id)).all() == [hers]


# --- Generate -------------------------------------------------------------------------------


def test_generate_stores_a_recovery_week_with_the_ride_on_the_series_ftp(engine: Engine) -> None:
    athlete_id = with_a_series(engine)

    plan_id = generated(engine, athlete_id)

    _, sessions = week_read_back(engine, athlete_id, MONDAY)
    [ride] = benchmarks.rides(sessions)
    assert (ride.day, ride.start, ride.seconds, ride.key) == (RIDE_DAY, RIDE_START, 4_500, False)
    # 50% to 60%, 70% and 45% to 55% of 230 W; every other ride of the week on her 250 W.
    assert ride.steps == (
        PlannedStep("warmup", 600, "ftp", (0.50, 0.60), None, (115, 138)),
        PlannedStep("work", 3_600, "ftp", (0.70, 0.70), None, (161, 161)),
        PlannedStep("cooldown", 300, "ftp", (0.45, 0.55), None, (104, 127)),
    )
    assert ride.snapshot.ftp == 230.0
    assert {one.snapshot.ftp for one in sessions if one is not ride} == {250.0}
    assert benchmarks.held(sessions)
    with Session(engine) as session:
        plan = session.get_one(Plan, plan_id)
        week = generated_week(session, plan)
        assert (week.week.phase, week.week.kind) == ("base", "recovery")
        [row] = [one for one in week.rows if one.template_id == "benchmark_ride"]
        # Stored as any session the engine plans: its title the ride's name, not locked.
        assert (row.title, row.origin, row.locked, row.status) == (
            "Benchmark ride",
            "engine",
            False,
            "planned",
        )
        assert plan.parameters["benchmark"] == copy_of()
        assert plan.parameters["snapshot"] == {"ftp": 250.0, "lthr": 160.0}
        assert not benchmark_left_out_of(week)


def test_the_plan_stored_is_the_plan_made_of_what_generate_reads(engine: Engine) -> None:
    athlete_id = with_a_series(engine)
    made = made_of(inputs_of(engine, athlete_id))

    plan_id = generated(engine, athlete_id)

    assert benchmark_asked(made.inputs, made.outline) == (RIDE, SERIES_FTP)
    assert as_made(the_copy(engine, plan_id)) == parameters(made)
    _, sessions = week_read_back(engine, athlete_id, MONDAY)
    assert sorted(sessions, key=lambda one: (one.day, one.start)) == sorted(
        made.built.week.sessions, key=lambda one: (one.day, one.start)
    )


def test_the_same_generate_twice_stores_one_plan_with_the_ride(engine: Engine) -> None:
    athlete_id = with_a_series(engine)

    first = generated(engine, athlete_id)
    stored = counts(engine)
    again = generated(engine, athlete_id)

    assert again == first
    assert counts(engine) == stored
    assert stored["plan"] == 1


def test_a_build_week_is_the_plan_of_before_with_its_copy_unchanged(engine: Engine) -> None:
    # Her event a week later: the week of the 18th is the second build week of her base.
    athlete_id = with_a_series(engine, event_day=A_WEEK_LATER)
    with_series = inputs_of(engine, athlete_id)
    assert with_series.benchmark == (RIDE, SERIES_FTP)
    without = made_of(replace(with_series, benchmark=None))

    plan_id = generated(engine, athlete_id)

    with Session(engine) as session:
        week = generated_week(session, session.get_one(Plan, plan_id))
        assert (week.week.phase, week.week.kind) == ("base", "build")
        assert not benchmark_left_out_of(week)
    copy = the_copy(engine, plan_id)
    assert "benchmark" not in copy
    assert as_made(copy) == parameters(without)
    _, sessions = week_read_back(engine, athlete_id, MONDAY)
    assert not benchmarks.rides(sessions)
    assert sorted(sessions, key=lambda one: (one.day, one.start)) == sorted(
        without.built.week.sessions, key=lambda one: (one.day, one.start)
    )

    # The series ended: Generate again finds the same plan and writes nothing.
    stored = counts(engine)
    with Session(engine) as session, session.begin():
        end_the_series(session, session.get_one(Athlete, athlete_id))
    assert generated(engine, athlete_id) == plan_id
    assert counts(engine) == stored


def test_with_no_series_a_recovery_week_is_stored_without_the_ride(engine: Engine) -> None:
    athlete_id = without_a_series(engine)

    plan_id = generated(engine, athlete_id)

    assert "benchmark" not in the_copy(engine, plan_id)
    _, sessions = week_read_back(engine, athlete_id, MONDAY)
    assert not benchmarks.rides(sessions)
    assert not left_out(engine, plan_id)


def test_a_series_started_after_the_plan_makes_another_plan_only_when_asked(
    engine: Engine,
) -> None:
    athlete_id = without_a_series(engine)
    first = generated(engine, athlete_id)
    with Session(engine) as session, session.begin():
        a_series(session, session.get_one(Athlete, athlete_id))

    # The copies differ, so the week is planned already and nothing is written.
    with pytest.raises(Refused) as caught:
        generated(engine, athlete_id)
    assert caught.value.sentence == ALREADY_PLANNED
    assert counts(engine)["plan"] == 1

    second = generated(engine, athlete_id, replace=True)

    assert second != first
    assert the_copy(engine, second)["benchmark"] == copy_of()
    _, sessions = week_read_back(engine, athlete_id, MONDAY)
    assert [(one.day, one.start) for one in benchmarks.rides(sessions)] == [(RIDE_DAY, RIDE_START)]


def test_generate_with_the_installed_file_handed_is_generate_with_none(engine: Engine) -> None:
    athlete_id = with_a_series(engine)
    first = generated(engine, athlete_id)

    with Session(engine) as session, session.begin():
        again = generate(
            session,
            session.get_one(Athlete, athlete_id),
            INSTALLED,
            shipped_threshold_tests(),
            NOW,
            week_start=MONDAY,
            replace=False,
            benchmarks=shipped(),
        ).id

    assert again == first


def test_a_draft_holds_the_ride_generate_then_stores(engine: Engine) -> None:
    athlete_id = with_a_series(engine)
    with Session(engine) as session:
        draft = draft_week(
            session,
            session.get_one(Athlete, athlete_id),
            INSTALLED,
            shipped_threshold_tests(),
            NOW,
            brief=None,
            why=None,
            by="coach",
        )
    assert isinstance(draft.made, MadePlan), draft.made
    [drafted] = benchmarks.rides(draft.made.built.week.sessions)

    generated(engine, athlete_id)

    _, sessions = week_read_back(engine, athlete_id, MONDAY)
    assert benchmarks.rides(sessions) == (drafted,)


# --- a ride left out ------------------------------------------------------------------------


def test_a_recovery_week_with_no_room_is_stored_without_the_ride_and_says_so(
    engine: Engine,
) -> None:
    athlete_id = with_a_series(engine, room=False)

    plan_id = generated(engine, athlete_id)

    _, sessions = week_read_back(engine, athlete_id, MONDAY)
    assert sessions
    assert not benchmarks.rides(sessions)
    assert the_copy(engine, plan_id)["benchmark"] == copy_of()
    assert left_out(engine, plan_id)
    # Twice: one plan.
    assert generated(engine, athlete_id) == plan_id
    assert counts(engine)["plan"] == 1


def set_on(engine: Engine, session_id: uuid.UUID, **values: object) -> None:
    with Session(engine) as session, session.begin():
        found = session.get_one(PlannedSessionRow, session_id)
        for name, value in values.items():
            setattr(found, name, value)


def test_an_edited_week_says_nothing_of_a_ride_left_out(engine: Engine) -> None:
    athlete_id = with_a_series(engine, room=False)
    plan_id = generated(engine, athlete_id)
    with Session(engine) as session:
        week = generated_week(session, session.get_one(Plan, plan_id))
        one = week.rows[0].id

    # A lock alone is no edit.
    set_on(engine, one, locked=True)
    assert left_out(engine, plan_id)
    set_on(engine, one, status="skipped")
    assert not left_out(engine, plan_id)


def test_a_week_whose_ride_was_deleted_is_edited_and_says_nothing(engine: Engine) -> None:
    athlete_id = with_a_series(engine)
    plan_id = generated(engine, athlete_id)
    assert not left_out(engine, plan_id)
    with Session(engine) as session:
        week = generated_week(session, session.get_one(Plan, plan_id))
        [ride] = [one.id for one in week.rows if one.template_id == "benchmark_ride"]

    set_on(engine, ride, status="deleted")

    assert not left_out(engine, plan_id)


def test_the_week_made_next_reads_the_ride_as_the_week_before(engine: Engine) -> None:
    """The ride stored is read back as a session of the week before by the plan of the
    week after, a build week, which is made and asks for none."""
    athlete_id = with_a_series(engine)
    generated(engine, athlete_id)
    monday_now = datetime(2027, 1, 18, 15, 0, tzinfo=NOW.tzinfo)
    with Session(engine) as session, session.begin():
        synced(session, session.get_one(Athlete, athlete_id), monday_now)

    plan_id = generated(engine, athlete_id, monday_now, week_start=date(2027, 1, 25))

    assert "benchmark" not in the_copy(engine, plan_id)
    _, sessions = week_read_back(engine, athlete_id, date(2027, 1, 25))
    assert sessions
    assert not benchmarks.rides(sessions)
