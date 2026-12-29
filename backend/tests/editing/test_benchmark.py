"""The benchmark ride in the editor (step B2), on the made-up week of
`tests.editing.test_commands`: Monday 23 to Sunday 29 November 2026, today the Wednesday,
its thresholds an FTP of 250 W. The athlete's series is on 230 W, so its steady part is at
161 W (70%). The week made again is the plain week of `tests.editing.test_regenerate`.
"""

import dataclasses
from datetime import time

import pytest

from app.editing.commands import (
    AddSession,
    ApplyThreshold,
    ChangeLevel,
    DeleteSession,
    Editing,
    Held,
    LockSession,
    MoveSession,
    Refusal,
    RegenerateWeek,
    ReplaceSession,
    ResizeSession,
    SkipSession,
    SwapSessions,
    UnlockSession,
    apply,
)
from app.editing.options import TemplateOption, options
from app.methodology.benchmark_rides import shipped
from app.methodology.loader import LoadedMethodology
from app.planner.model import PlannedSession, Snapshot, flat_steps
from app.planner.sessions import benchmark_session
from tests.editing.test_commands import (
    EASY_RIDE,
    FRIDAY,
    MONDAY,
    REPEATS,
    SNAPSHOT,
    SUNDAY,
    THURSDAY,
    an_id,
    held,
)
from tests.editing.test_commands import editing as editing_of
from tests.editing.test_commands import three as three
from tests.editing.test_commands import week as week
from tests.editing.test_regenerate import held_week, plain, regenerating
from tests.planner.test_week_kept import BIKE_RUN, SPORTS_WISHES, sports_inputs
from tests.planner.week_inputs import polarized
from tests.validation.weeks import PACES, SATURDAY

RIDE = shipped().ride
SEVEN = time(7, 0)
SERIES_FTP = 230
ON_THE_SERIES = dataclasses.replace(SNAPSHOT, ftp=230.0)
STORED = an_id(11)
OFFER = TemplateOption(
    id="benchmark_ride",
    name="Benchmark ride",
    sport="bike",
    key=False,
    levels=None,
    lengths=None,
)


def the_ride(day: object = FRIDAY, start: time = SEVEN) -> PlannedSession:
    return benchmark_session(RIDE, ON_THE_SERIES, day=day, start=start)  # type: ignore[arg-type]


def offering(three: LoadedMethodology, **changed: object) -> Editing:
    return dataclasses.replace(
        editing_of(three),
        benchmark=(RIDE, SERIES_FTP),
        **changed,  # type: ignore[arg-type]
    )


def adding(level: int | None = None, seconds: int | None = None) -> AddSession:
    return AddSession(FRIDAY, SEVEN, "benchmark_ride", level, seconds)


def holding_one(week: tuple[Held, ...]) -> tuple[Held, ...]:
    """The week with an unlocked benchmark on Friday at 07:00."""
    return (*week, held(11, the_ride(), "Benchmark ride", origin="manual"))


def test_an_added_benchmark_is_on_the_series_ftp_and_locked(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [adding()], offering(three))

    assert isinstance(answer, tuple), answer
    assert answer[:-1] == week
    assert answer[-1] == Held(
        id=None,
        session=the_ride(),
        title="Benchmark ride",
        origin="manual",
        locked=True,
        status="planned",
    )
    (steady,) = [one for one in flat_steps(answer[-1].session.steps) if one.kind == "work"]
    assert steady.resolved == (161, 161)


def test_a_replaced_session_keeps_its_place_and_takes_the_series_ftp(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    # The easy ride of Thursday at 18:00, an hour long: 75 minutes now.
    answer = apply(week, [ReplaceSession(EASY_RIDE, "benchmark_ride", None)], offering(three))

    assert isinstance(answer, tuple), answer
    assert answer[0] == Held(
        id=EASY_RIDE,
        session=the_ride(THURSDAY, time(18, 0)),
        title="Benchmark ride",
        origin="manual",
        locked=True,
        status="planned",
    )
    assert answer[1:] == week[1:]


@pytest.mark.parametrize(
    ("command", "case"),
    [
        (adding(level=0), "no_levels"),
        (adding(seconds=4_500), "key_length"),
        (ReplaceSession(EASY_RIDE, "benchmark_ride", 0), "no_levels"),
    ],
)
def test_a_level_or_a_length_is_refused(
    three: LoadedMethodology,
    week: tuple[Held, ...],
    command: AddSession | ReplaceSession,
    case: str,
) -> None:
    assert apply(week, [command], offering(three)) == Refusal(at=0, case=case)  # type: ignore[arg-type]


def test_with_none_offered_its_id_is_no_template(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    refused = Refusal(at=0, case="no_such_template")

    assert apply(week, [adding()], editing_of(three)) == refused
    replacing = ReplaceSession(EASY_RIDE, "benchmark_ride", None)
    assert apply(week, [replacing], editing_of(three)) == refused


def test_a_plan_without_the_bike_takes_none(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    editing = offering(three, sports=("run",))

    assert apply(week, [adding()], editing) == Refusal(at=0, case="sport_not_planned")
    assert OFFER not in options(week, editing, {}).templates


def test_the_options_list_it_last_and_only_when_offered(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    without = options(week, editing_of(three), {})

    found = options(week, offering(three), {})

    assert found == dataclasses.replace(without, templates=(*without.templates, OFFER))


def test_a_stored_one_takes_what_a_session_of_no_template_takes(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    # Whether one is offered now or not.
    for editing in (editing_of(three), offering(three)):
        found = options(holding_one(week), editing, {}).sessions[-1]

        assert found.takes == (
            "move_session",
            "swap_sessions",
            "replace_session",
            "skip_session",
            "delete_session",
            "lock_session",
        )
        assert (found.lengths, found.levels) == (None, None)


def test_a_stored_one_keeps_its_steps_and_its_ftp_whatever_is_done_to_it(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    stored, editing = holding_one(week), editing_of(three)

    moved = apply(stored, [MoveSession(STORED, SUNDAY, time(6, 0))], editing)
    swapped = apply(stored, [SwapSessions(STORED, EASY_RIDE)], editing)

    assert isinstance(moved, tuple)
    assert isinstance(swapped, tuple)
    assert moved[-1].session == the_ride(SUNDAY, time(6, 0))
    assert swapped[-1].session == the_ride(THURSDAY, time(18, 0))
    for command in (SkipSession(STORED), DeleteSession(STORED), LockSession(STORED)):
        answer = apply(stored, [command], editing)
        assert isinstance(answer, tuple)
        assert answer[-1].session == the_ride()
    locked = (*week, dataclasses.replace(stored[-1], locked=True))
    unlocked = apply(locked, [UnlockSession(STORED)], editing)
    assert unlocked == stored
    assert apply(stored, [ResizeSession(STORED, 3_600)], editing) == Refusal(0, "no_such_template")
    assert apply(stored, [ChangeLevel(STORED, 0)], editing) == Refusal(0, "no_levels")


# --- "Apply thresholds" --------------------------------------------------------------------

IN_FORCE = Snapshot(ftp=300.0, lthr=150.0, threshold_pace=240.0, css=90.0)


def test_thresholds_applied_pass_it_over(three: LoadedMethodology, week: tuple[Held, ...]) -> None:
    editing = dataclasses.replace(editing_of(three), thresholds=IN_FORCE)
    stored = holding_one(week)

    answer = apply(stored, [ApplyThreshold()], editing)

    assert isinstance(answer, tuple), answer
    assert answer[:-1] == apply(week, [ApplyThreshold()], editing)
    assert answer[-1] == stored[-1]
    # An FTP missing now stands in the way of no benchmark: the run beside it is set.
    no_ftp = dataclasses.replace(editing, thresholds=dataclasses.replace(IN_FORCE, ftp=None))
    alone = (stored[1], stored[-1])
    assert alone[0].id == REPEATS
    only_the_run = apply(alone, [ApplyThreshold()], no_ftp)
    assert isinstance(only_the_run, tuple), only_the_run
    assert only_the_run[-1] == stored[-1]


def test_a_week_whose_only_standing_session_is_one_is_on_the_thresholds(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    editing = dataclasses.replace(editing_of(three), thresholds=IN_FORCE)
    alone = (holding_one(week)[-1],)

    assert apply(alone, [ApplyThreshold()], editing) == Refusal(at=0, case="thresholds_already")
    assert options(alone, editing, {}).applies_thresholds is False


# --- "Make again" --------------------------------------------------------------------------


@pytest.mark.parametrize("locked", [False, True])
def test_a_week_made_again_keeps_it_locked_or_not(locked: bool) -> None:
    # The easy ride of Saturday made the benchmark, not begun: the builder plans around it.
    week = plain()
    (at,) = [index for index, one in enumerate(week) if one.session.day == SATURDAY]
    benchmark = dataclasses.replace(
        week[at], session=the_ride(SATURDAY, time(8, 0)), title="Benchmark ride", locked=locked
    )
    stored = (*week[:at], benchmark, *week[at + 1 :])

    answer = apply(stored, [RegenerateWeek()], regenerating(MONDAY))

    assert isinstance(answer, tuple), answer
    assert answer[at] == benchmark
    # And no other is added in its likeness: the builder plans none.
    assert [one.session.template_id for one in answer].count("benchmark_ride") == 1


def test_a_brick_it_is_a_leg_of_is_kept_whole() -> None:
    # The week of `test_regenerate`'s brick, a ride then a run on Sunday at 08:00. The
    # athlete put the benchmark in the ride's place and unlocked it: the week made again
    # keeps both legs, neither of them locked.
    rebuild = sports_inputs(
        sports=BIKE_RUN,
        preferences=dataclasses.replace(SPORTS_WISHES, bricks=(("sun", "bike_run"),)),
    )
    *others, ride, run = held_week(polarized(), rebuild)
    assert (ride.session.brick, run.session.brick) == (1, 2)
    leg = dataclasses.replace(
        ride, session=dataclasses.replace(the_ride(SUNDAY, time(8, 0)), brick=1)
    )
    editing = regenerating(MONDAY, rebuild, snapshot=PACES, sports=BIKE_RUN)

    answer = apply((*others, leg, run), [RegenerateWeek()], editing)

    assert isinstance(answer, tuple), answer
    assert answer[len(others) : len(others) + 2] == (leg, run)


# --- what an editing refuses ---------------------------------------------------------------


@pytest.mark.parametrize("ftp", [0, -1, 230.0, True])
def test_an_editing_refuses_an_ftp_that_is_no_number_of_watts(
    three: LoadedMethodology, ftp: object
) -> None:
    with pytest.raises(ValueError, match="whole number of watts"):
        dataclasses.replace(editing_of(three), benchmark=(RIDE, ftp))  # type: ignore[arg-type]


def test_an_editing_refuses_a_benchmark_no_stored_session_could_be_known_by(
    three: LoadedMethodology,
) -> None:
    another = RIDE.model_copy(update={"id": "made_up_benchmark"})
    with pytest.raises(ValueError, match="a shipped one"):
        dataclasses.replace(editing_of(three), benchmark=(another, SERIES_FTP))
