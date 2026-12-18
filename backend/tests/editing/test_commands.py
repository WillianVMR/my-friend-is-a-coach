"""The commands that edit a generated week (spec 12.1, step 11 of stage 3).

A made-up week of the made-up file of three sports (`tests.methodology.documents`),
in its base phase, from Monday 23 to Sunday 29 November 2026, with today the
Wednesday. The thresholds are made up: an FTP of 250 W, an LTHR of 160 bpm, a
threshold pace of 270 s/km and a CSS of 100 s/100 m. Every expected session is
written out by hand from the template's numbers, with its load worked out beside it.
"""

import dataclasses
from datetime import UTC, date, datetime, time
from pathlib import Path
from uuid import UUID

import pytest

from app.athlete.availability import Limits, Window
from app.athlete.preferences import DEFAULTS
from app.athlete.week import Week, week_of
from app.editing.commands import (
    SENTENCES,
    AddSession,
    ApplyThreshold,
    Change,
    ChangeLevel,
    Command,
    DeleteSession,
    Editing,
    Held,
    LockSession,
    MoveSession,
    Refusal,
    ReplaceSession,
    ResizeSession,
    RevertChange,
    SkipSession,
    SwapSessions,
    UnlockSession,
    WriteSessions,
    apply,
    change_of,
    sentence_of,
)
from app.editing.options import options
from app.editing.preview import reading_of
from app.methodology.loader import LoadedMethodology, load_file
from app.methodology.schema import FillTemplate, KeyTemplate, NamedFormat
from app.planner.model import PlannedRepeat, PlannedSession, PlannedStep, Snapshot
from app.planner.outline import OutlineWeek
from app.planner.sessions import fill_session, key_session
from app.planner.week import WeekInputs
from app.planner.written import WrittenRefusal, WrittenSession, build, parse_session
from tests.methodology.documents import three_sports, write
from tests.strategies import distances_laid, family_id

SNAPSHOT = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=100.0)
SPORTS = ("bike", "run", "swim")

MONDAY = date(2026, 11, 23)
TUESDAY = date(2026, 11, 24)
TODAY = date(2026, 11, 25)
THURSDAY = date(2026, 11, 26)
FRIDAY = date(2026, 11, 27)
SATURDAY = date(2026, 11, 28)
SUNDAY = date(2026, 11, 29)
WEEK = week_of(MONDAY)

TOLERANCE = 1e-9  # as in the planner's tests: a load carries the float error of a sum


def an_id(number: int) -> UUID:
    return UUID(int=number)


EASY_RIDE = an_id(1)  # Thursday, easy ride indoors, an hour
REPEATS = an_id(2)  # Friday, run repeats at level 0
PAST = an_id(3)  # Monday, an easy swim
SKIPPED = an_id(4)  # Saturday, easy ride, skipped
DELETED = an_id(5)  # Sunday, easy ride, deleted
LONG_LEG = an_id(6)  # Sunday, the long ride, first leg of a brick
RUN_LEG = an_id(7)  # Sunday, easy run, second leg of the brick
LOCKED = an_id(8)  # Saturday, easy run, changed by hand already
SKIPPED_PAST = an_id(9)  # Tuesday, easy run, skipped
DELETED_PAST = an_id(10)  # Monday, easy run, deleted
NOWHERE = an_id(99)


@pytest.fixture(scope="module")
def three(tmp_path_factory: pytest.TempPathFactory) -> LoadedMethodology:
    return load_file(write(tmp_path_factory.mktemp("three_sports"), three_sports()))


def editing(
    methodology: LoadedMethodology,
    *,
    snapshot: Snapshot = SNAPSHOT,
    sports: tuple[str, ...] = SPORTS,
    changes: dict[UUID, Change] | None = None,
) -> Editing:
    if changes is not None:
        return Editing(
            week=WEEK,
            today=TODAY,
            methodology=methodology,
            phase="base",
            snapshot=snapshot,
            sports=sports,  # type: ignore[arg-type]
            changes=changes,
        )
    # Built without the field, as every Editing was before step 13 of stage 3.
    return Editing(
        week=WEEK,
        today=TODAY,
        methodology=methodology,
        phase="base",
        snapshot=snapshot,
        sports=sports,  # type: ignore[arg-type]
    )


def key_template(methodology: LoadedMethodology, template_id: str) -> KeyTemplate:
    (found,) = [
        one for one in methodology.methodology.key_sessions.templates if one.id == template_id
    ]
    return found


def fill_template(methodology: LoadedMethodology, template_id: str) -> FillTemplate:
    (found,) = [
        one for one in methodology.methodology.fill_sessions.templates if one.id == template_id
    ]
    return found


def easy(
    methodology: LoadedMethodology,
    template_id: str,
    seconds: int,
    day: date,
    start: time,
    *,
    long: bool = False,
    brick: int | None = None,
) -> PlannedSession:
    # The sessions given are made as the week builder makes them; what a command
    # makes is written out by hand in each test.
    return fill_session(
        fill_template(methodology, template_id),
        seconds,
        day=day,
        start=start,
        snapshot=SNAPSHOT,
        long=long,
        brick=brick,
    )


def held(
    number: int,
    session: PlannedSession,
    title: str,
    *,
    origin: str = "engine",
    locked: bool = False,
    status: str = "planned",
) -> Held:
    return Held(
        id=an_id(number),
        session=session,
        title=title,
        origin=origin,  # type: ignore[arg-type]
        locked=locked,
        status=status,  # type: ignore[arg-type]
    )


@pytest.fixture(scope="module")
def week(three: LoadedMethodology) -> tuple[Held, ...]:
    six = time(6, 0)
    return (
        held(
            1,
            easy(three, "bike_made_up_easy_trainer", 3_600, THURSDAY, time(18, 0)),
            "Made-up easy ride indoors",
        ),
        held(
            2,
            key_session(
                key_template(three, "run_made_up_repeats"),
                0,
                day=FRIDAY,
                start=time(7, 0),
                snapshot=SNAPSHOT,
            ),
            "Made-up run repeats",
        ),
        held(3, easy(three, "swim_made_up_easy", 1_800, MONDAY, six), "Made-up easy swim"),
        held(
            4,
            easy(three, "bike_made_up_easy_trainer", 3_600, SATURDAY, six),
            "Made-up easy ride indoors",
            status="skipped",
        ),
        held(
            5,
            easy(three, "bike_made_up_easy_trainer", 3_600, SUNDAY, time(18, 0)),
            "Made-up easy ride indoors",
            status="deleted",
        ),
        held(
            6,
            easy(three, "bike_made_up_easy_trainer", 7_200, SUNDAY, time(8, 0), long=True, brick=1),
            "Made-up easy ride indoors",
        ),
        held(
            7,
            easy(three, "run_made_up_easy", 1_800, SUNDAY, time(10, 0), brick=2),
            "Made-up easy run",
        ),
        held(
            8,
            easy(three, "run_made_up_easy", 1_800, SATURDAY, time(18, 0)),
            "Made-up easy run",
            origin="manual",
            locked=True,
        ),
        held(
            9,
            easy(three, "run_made_up_easy", 1_800, TUESDAY, six),
            "Made-up easy run",
            status="skipped",
        ),
        held(
            10,
            easy(three, "run_made_up_easy", 1_800, MONDAY, six),
            "Made-up easy run",
            status="deleted",
        ),
    )


def by_id(answer: tuple[Held, ...] | Refusal, number: int) -> Held:
    assert isinstance(answer, tuple), answer
    (found,) = [one for one in answer if one.id == an_id(number)]
    return found


def changed_only(
    answer: tuple[Held, ...] | Refusal, given: tuple[Held, ...], *numbers: int
) -> None:
    """Every session given but those numbered is answered as it was, in its place."""
    assert isinstance(answer, tuple), answer
    assert [one.id for one in answer[: len(given)]] == [one.id for one in given]
    for before, after in zip(given, answer, strict=False):
        if before.id not in {an_id(number) for number in numbers}:
            assert after == before


def same_but_load(made: PlannedSession, expected: PlannedSession, load: float) -> None:
    """The session is the one written out, its load within the float error of the hand's."""
    assert made == dataclasses.replace(expected, load=made.load)
    assert made.load == pytest.approx(load, rel=TOLERANCE)


def refused(answer: tuple[Held, ...] | Refusal, at: int, case: str) -> None:
    assert answer == Refusal(at=at, case=case)  # type: ignore[arg-type]


# The run repeats at their first and second level, written out from the template:
# warm-up 15 min at (0.7, 0.8), a repeat of 3 min at (1.0, 1.05) and 2 min at
# (0.6, 0.7), 4 times at level 0 and 5 at level 1, cool-down 10 min at (0.7, 0.8).
# Paces in s/km, 270 / fraction, the faster end first, a half going up:
# 270 / 0.8 = 337.5 -> 338, 270 / 0.7 = 385.71 -> 386; 270 / 1.05 = 257.14 -> 257,
# 270 / 1.0 = 270; 270 / 0.6 = 450.
WARM = PlannedStep("warmup", 900, "threshold_pace", (0.7, 0.8), None, (338, 386))
WORK = PlannedStep("work", 180, "threshold_pace", (1.0, 1.05), None, (257, 270))
REST = PlannedStep("recovery", 120, "threshold_pace", (0.6, 0.7), None, (386, 450))
COOL = PlannedStep("cooldown", 600, "threshold_pace", (0.7, 0.8), None, (338, 386))


def repeats(level: int, day: date, start: time, brick: int | None = None) -> PlannedSession:
    return PlannedSession(
        day=day,
        start=start,
        sport="run",
        environment="outdoor",
        template_id="run_made_up_repeats",
        level=level,
        key=True,
        reason="key",
        category="high",
        steps=(WARM, PlannedRepeat(count=4 + level, steps=(WORK, REST)), COOL),
        load=0.0,
        snapshot=SNAPSHOT,
        brick=brick,
    )


# Level 0: 2,700 s; seconds x middle 675 + 4 x 184.5 + 4 x 78 + 450 = 2,175;
# mean 29 / 36; load 0.75 x (29 / 36)^2 x 100 = 21,025 / 432 = 48.67.
REPEATS_0_LOAD = 21_025 / 432
# Level 1: 3,000 s; 675 + 5 x 184.5 + 5 x 78 + 450 = 2,437.5; mean 13 / 16;
# load 5 / 6 x (13 / 16)^2 x 100 = 55.01.
REPEATS_1_LOAD = 5 / 6 * 169 / 256 * 100


def easy_ride(
    seconds: int,
    day: date,
    start: time,
    *,
    reason: str = "fill",
    brick: int | None = None,
) -> PlannedSession:
    # One work step at FTP (0.5, 0.7): 0.5 x 250 = 125 W, 0.7 x 250 = 175 W.
    return PlannedSession(
        day=day,
        start=start,
        sport="bike",
        environment="trainer",
        template_id="bike_made_up_easy_trainer",
        level=None,
        key=False,
        reason=reason,  # type: ignore[arg-type]
        category="low",
        steps=(PlannedStep("work", seconds, "ftp", (0.5, 0.7), None, (125, 175)),),
        load=0.0,
        snapshot=SNAPSHOT,
        brick=brick,
    )


def easy_run(
    seconds: int,
    day: date,
    start: time,
    *,
    reason: str = "fill",
    brick: int | None = None,
) -> PlannedSession:
    # One work step at threshold pace (0.65, 0.75): 270 / 0.75 = 360,
    # 270 / 0.65 = 415.38 -> 415.
    return PlannedSession(
        day=day,
        start=start,
        sport="run",
        environment="treadmill",
        template_id="run_made_up_easy",
        level=None,
        key=False,
        reason=reason,  # type: ignore[arg-type]
        category="low",
        steps=(PlannedStep("work", seconds, "threshold_pace", (0.65, 0.75), None, (360, 415)),),
        load=0.0,
        snapshot=SNAPSHOT,
        brick=brick,
    )


# --- MoveSession ------------------------------------------------------------------------------


def test_a_move_takes_the_day_and_the_start_and_is_by_hand(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [MoveSession(EASY_RIDE, SATURDAY, time(7, 30))], editing(three))

    moved = by_id(answer, 1)
    # An hour at the middle 0.6 of FTP: 1 x 0.6^2 x 100 = 36, unchanged by a move.
    same_but_load(moved.session, easy_ride(3_600, SATURDAY, time(7, 30)), 36)
    assert (moved.origin, moved.locked, moved.status) == ("manual", True, "planned")
    assert moved.title == "Made-up easy ride indoors"
    changed_only(answer, week, 1)


def test_a_moved_leg_keeps_its_place_in_the_brick(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [MoveSession(LONG_LEG, SATURDAY, time(9, 0))], editing(three))

    moved = by_id(answer, 6).session
    # Two hours at 0.6: 2 x 0.36 x 100 = 72; still the long ride and the first leg.
    same_but_load(moved, easy_ride(7_200, SATURDAY, time(9, 0), reason="long", brick=1), 72)


def test_a_move_stays_in_the_week_and_off_the_days_that_passed(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    after = date(2026, 11, 30)
    before = date(2026, 11, 22)
    refused(
        apply(week, [MoveSession(EASY_RIDE, after, time(6))], editing(three)), 0, "outside_the_week"
    )
    refused(apply(week, [MoveSession(EASY_RIDE, TUESDAY, time(6))], editing(three)), 0, "past_day")
    # A day before the week has passed too: outside the week is checked first.
    refused(
        apply(week, [MoveSession(EASY_RIDE, before, time(6))], editing(three)),
        0,
        "outside_the_week",
    )
    # Today itself is not a day that has passed.
    assert isinstance(apply(week, [MoveSession(EASY_RIDE, TODAY, time(6))], editing(three)), tuple)


# --- what every command naming a session checks first ----------------------------------------


def test_a_session_named_must_be_one_of_the_week_and_not_deleted(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    refused(apply(week, [SkipSession(NOWHERE)], editing(three)), 0, "no_such_session")
    refused(apply(week, [LockSession(DELETED)], editing(three)), 0, "no_such_session")
    refused(apply(week, [DeleteSession(DELETED)], editing(three)), 0, "no_such_session")


def test_a_skipped_session_is_not_changed_but_may_be_deleted(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    refused(
        apply(week, [MoveSession(SKIPPED, SUNDAY, time(6))], editing(three)), 0, "skipped_session"
    )
    refused(apply(week, [SkipSession(SKIPPED)], editing(three)), 0, "skipped_session")
    refused(apply(week, [UnlockSession(SKIPPED)], editing(three)), 0, "skipped_session")

    answer = apply(week, [DeleteSession(SKIPPED)], editing(three))
    assert by_id(answer, 4) == dataclasses.replace(week[3], status="deleted")
    changed_only(answer, week, 4)


def test_a_session_of_a_day_that_has_passed_is_not_changed(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    refused(apply(week, [DeleteSession(PAST)], editing(three)), 0, "past_session")
    refused(apply(week, [LockSession(PAST)], editing(three)), 0, "past_session")


def test_a_session_of_a_day_that_has_passed_is_not_skipped_by_hand(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    # The editing by hand holds no session not done (step 8 of stage 4).
    assert editing(three).not_done == frozenset()
    refused(apply(week, [SkipSession(PAST)], editing(three)), 0, "past_session")


def test_only_a_skip_may_name_a_session_not_done_of_a_day_gone_by(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    # The checker's ruling of step 8 of stage 4: the adaptation's read fills `not_done`,
    # and a skip may name one of its sessions; no other command may.
    adapting = dataclasses.replace(editing(three), not_done=frozenset({PAST}))

    answer = apply(week, [SkipSession(PAST)], adapting)

    assert by_id(answer, PAST.int) == dataclasses.replace(
        week[[one.id for one in week].index(PAST)], status="skipped"
    )
    changed_only(answer, week, PAST.int)
    refused(apply(week, [DeleteSession(PAST)], adapting), 0, "past_session")
    refused(apply(week, [LockSession(PAST)], adapting), 0, "past_session")
    refused(apply(week, [MoveSession(PAST, SUNDAY, time(6))], adapting), 0, "past_session")


def test_a_session_trained_is_never_a_session_not_done(three: LoadedMethodology) -> None:
    with pytest.raises(ValueError, match="not trained"):
        dataclasses.replace(editing(three), trained=frozenset({PAST}), not_done=frozenset({PAST}))


def test_the_first_checks_go_in_their_order(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    # Deleted and past: no such session. Skipped and past: skipped.
    refused(apply(week, [SkipSession(DELETED_PAST)], editing(three)), 0, "no_such_session")
    refused(apply(week, [SkipSession(SKIPPED_PAST)], editing(three)), 0, "skipped_session")
    # A skipped session of a day that passed is not deleted either.
    refused(apply(week, [DeleteSession(SKIPPED_PAST)], editing(three)), 0, "past_session")
    # A past session moved outside the week: the session's own checks come first.
    move = MoveSession(PAST, date(2026, 12, 1), time(6))
    refused(apply(week, [move], editing(three)), 0, "past_session")
    # A skipped session replaced by a template that does not exist.
    replace = ReplaceSession(SKIPPED, "no_such_template", None)
    refused(apply(week, [replace], editing(three)), 0, "skipped_session")


# --- SwapSessions -----------------------------------------------------------------------------


def test_a_swap_exchanges_the_slots_and_the_places_in_a_brick(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [SwapSessions(EASY_RIDE, RUN_LEG)], editing(three))

    ride, run = by_id(answer, 1), by_id(answer, 7)
    # The ride takes Sunday 10:00 and the second leg; the run Thursday 18:00 and none.
    same_but_load(ride.session, easy_ride(3_600, SUNDAY, time(10, 0), brick=2), 36)
    # Half an hour at 0.70 of threshold speed: 0.5 x 0.49 x 100 = 24.5.
    same_but_load(run.session, easy_run(1_800, THURSDAY, time(18, 0)), 24.5)
    assert (ride.origin, ride.locked, run.origin, run.locked) == ("manual", True, "manual", True)
    changed_only(answer, week, 1, 7)


def test_a_swap_checks_one_then_the_other_then_that_they_differ(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    refused(apply(week, [SwapSessions(NOWHERE, PAST)], editing(three)), 0, "no_such_session")
    refused(apply(week, [SwapSessions(EASY_RIDE, PAST)], editing(three)), 0, "past_session")
    refused(apply(week, [SwapSessions(PAST, SKIPPED)], editing(three)), 0, "past_session")
    refused(apply(week, [SwapSessions(EASY_RIDE, SKIPPED)], editing(three)), 0, "skipped_session")
    refused(apply(week, [SwapSessions(EASY_RIDE, EASY_RIDE)], editing(three)), 0, "same_session")
    refused(apply(week, [SwapSessions(PAST, PAST)], editing(three)), 0, "past_session")


# --- ReplaceSession ---------------------------------------------------------------------------


def test_a_replace_by_a_key_template_takes_its_first_level(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [ReplaceSession(EASY_RIDE, "run_made_up_repeats", None)], editing(three))

    replaced = by_id(answer, 1)
    same_but_load(replaced.session, repeats(0, THURSDAY, time(18, 0)), REPEATS_0_LOAD)
    assert (replaced.title, replaced.origin, replaced.locked) == (
        "Made-up run repeats",
        "manual",
        True,
    )
    changed_only(answer, week, 1)


def test_a_replace_by_a_key_template_at_a_level_keeps_the_place_in_the_brick(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [ReplaceSession(RUN_LEG, "run_made_up_repeats", 1)], editing(three))

    same_but_load(
        by_id(answer, 7).session, repeats(1, SUNDAY, time(10, 0), brick=2), REPEATS_1_LOAD
    )


def test_a_replace_by_a_key_template_without_levels(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [ReplaceSession(EASY_RIDE, "swim_made_up_sets", None)], editing(three))

    swim = by_id(answer, 1)
    # The sets of the template at CSS 100: 400 m at (6, 10), 4 x (200 m at (-2, 2),
    # 30 s at (10, 15)), 5 min at (8, 12). A step by distance lasts its metres at the
    # middle of its pace: 400 x 108 / 100 = 432 s, 200 x 100 / 100 = 200 s.
    # Paces CSS + offsets: 106-110, 98-102, 110-115, 108-112.
    warm = PlannedStep("warmup", 432, "css", (6, 10), None, (106, 110), metres=400)
    work = PlannedStep("work", 200, "css", (-2, 2), None, (98, 102), metres=200)
    rest = PlannedStep("recovery", 30, "css", (10, 15), None, (110, 115))
    cool = PlannedStep("cooldown", 300, "css", (8, 12), None, (108, 112))
    expected = PlannedSession(
        day=THURSDAY,
        start=time(18, 0),
        sport="swim",
        environment="pool",
        template_id="swim_made_up_sets",
        level=None,
        key=True,
        reason="key",
        category="moderate",
        steps=(warm, PlannedRepeat(count=4, steps=(work, rest)), cool),
        load=0.0,
        snapshot=SNAPSHOT,
    )
    # 432 + 4 x 230 + 300 = 1,652 s. Metres 400 + 800 + 4 x 100 x 30 / 112.5
    # + 100 x 300 / 110 = 52,120 / 33. Load = hours x (speed / CSS speed)^3 x 100.
    load = 1_652 / 3_600 * (52_120 / 33 / 1_652) ** 3 * 100
    same_but_load(swim.session, expected, load)
    assert swim.title == "Made-up swim sets"


def test_a_replace_by_a_fill_template_keeps_the_length(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [ReplaceSession(REPEATS, "run_made_up_easy", None)], editing(three))

    replaced = by_id(answer, 2)
    # The repeats lasted 2,700 s: 0.75 h x 0.70^2 x 100 = 36.75.
    same_but_load(replaced.session, easy_run(2_700, FRIDAY, time(7, 0)), 36.75)
    assert replaced.title == "Made-up easy run"


def test_a_replace_of_the_long_ride_by_a_ride_is_the_long_ride(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(
        week, [ReplaceSession(LONG_LEG, "bike_made_up_easy_outdoor", None)], editing(three)
    )

    replaced = by_id(answer, 6)
    # At LTHR (0.7, 0.8): 0.7 x 160 = 112, 0.8 x 160 = 128 bpm; its power equivalent
    # (0.55, 0.7), middle 0.625: 2 h x 0.625^2 x 100 = 78.125.
    expected = PlannedSession(
        day=SUNDAY,
        start=time(8, 0),
        sport="bike",
        environment="outdoor",
        template_id="bike_made_up_easy_outdoor",
        level=None,
        key=False,
        reason="long",
        category="low",
        steps=(PlannedStep("work", 7_200, "lthr", (0.7, 0.8), (0.55, 0.7), (112, 128)),),
        load=0.0,
        snapshot=SNAPSHOT,
        brick=1,
    )
    same_but_load(replaced.session, expected, 78.125)
    assert replaced.title == "Made-up easy ride outdoors"


def test_a_replace_of_the_long_ride_by_a_run_is_easy_running(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [ReplaceSession(LONG_LEG, "run_made_up_easy", None)], editing(three))

    # Two hours at 0.70: 2 x 0.49 x 100 = 98; fill, since the sport changed.
    same_but_load(by_id(answer, 6).session, easy_run(7_200, SUNDAY, time(8, 0), brick=1), 98)


def test_a_replace_refuses_in_its_order(three: LoadedMethodology, week: tuple[Held, ...]) -> None:
    def replacing(template: str, level: int | None, **kwargs: object) -> tuple[Held, ...] | Refusal:
        return apply(week, [ReplaceSession(EASY_RIDE, template, level)], editing(three, **kwargs))  # type: ignore[arg-type]

    refused(replacing("no_such_template", None), 0, "no_such_template")
    refused(replacing("swim_made_up_sets", None, sports=("bike", "run")), 0, "sport_not_planned")
    no_pace = Snapshot(ftp=250.0, lthr=160.0, css=100.0)
    refused(replacing("run_made_up_easy", None, snapshot=no_pace), 0, "no_threshold")
    refused(replacing("run_made_up_repeats", 0, snapshot=no_pace), 0, "no_threshold")
    refused(replacing("swim_made_up_sets", 0), 0, "no_levels")
    refused(replacing("run_made_up_easy", 0), 0, "no_levels")
    refused(replacing("run_made_up_repeats", 2), 0, "no_such_level")
    refused(replacing("run_made_up_repeats", -1), 0, "no_such_level")
    # A sport not planned, which the snapshot could not make either: the sport first.
    no_css = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0)
    refused(
        replacing("swim_made_up_sets", None, sports=("bike", "run"), snapshot=no_css),
        0,
        "sport_not_planned",
    )
    # The snapshot cannot make it, and a level it has not: the thresholds first.
    refused(replacing("run_made_up_repeats", 7, snapshot=no_pace), 0, "no_threshold")


# --- ResizeSession ----------------------------------------------------------------------------


def test_a_resize_gives_the_easy_session_its_length(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [ResizeSession(EASY_RIDE, 5_400)], editing(three))

    resized = by_id(answer, 1)
    # An hour and a half at 0.6: 1.5 x 0.36 x 100 = 54.
    same_but_load(resized.session, easy_ride(5_400, THURSDAY, time(18, 0)), 54)
    assert (resized.origin, resized.locked, resized.title) == (
        "manual",
        True,
        "Made-up easy ride indoors",
    )
    changed_only(answer, week, 1)


def test_a_resized_long_ride_stays_the_long_ride_and_a_leg(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [ResizeSession(LONG_LEG, 3_600)], editing(three))

    same_but_load(
        by_id(answer, 6).session, easy_ride(3_600, SUNDAY, time(8, 0), reason="long", brick=1), 36
    )


def test_a_length_is_whole_minutes_from_one_minute_to_a_day(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    for seconds in (0, 59, 61, 3_630, 86_460, -60):
        refused(apply(week, [ResizeSession(EASY_RIDE, seconds)], editing(three)), 0, "not_a_length")
    for seconds in (60, 86_400):
        answer = apply(week, [ResizeSession(EASY_RIDE, seconds)], editing(three))
        assert by_id(answer, 1).session.seconds == seconds


def test_a_key_session_is_not_resized(three: LoadedMethodology, week: tuple[Held, ...]) -> None:
    refused(apply(week, [ResizeSession(REPEATS, 3_600)], editing(three)), 0, "key_length")
    # Both broken: the key session's rule first.
    refused(apply(week, [ResizeSession(REPEATS, 59)], editing(three)), 0, "key_length")


def test_a_resize_needs_its_template_and_its_thresholds(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    gone = dataclasses.replace(week[0].session, template_id="not_in_the_file")
    made_up = (dataclasses.replace(week[0], session=gone), *week[1:])
    refused(
        apply(made_up, [ResizeSession(EASY_RIDE, 5_400)], editing(three)), 0, "no_such_template"
    )
    # A length that cannot be is refused before the template is looked for.
    refused(apply(made_up, [ResizeSession(EASY_RIDE, 59)], editing(three)), 0, "not_a_length")
    no_ftp = Snapshot(ftp=None, lthr=160.0, threshold_pace=270.0, css=100.0)
    refused(
        apply(week, [ResizeSession(EASY_RIDE, 5_400)], editing(three, snapshot=no_ftp)),
        0,
        "no_threshold",
    )


# --- ChangeLevel ------------------------------------------------------------------------------


def test_a_change_of_level_makes_the_key_session_at_that_level(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [ChangeLevel(REPEATS, 1)], editing(three))

    changed = by_id(answer, 2)
    same_but_load(changed.session, repeats(1, FRIDAY, time(7, 0)), REPEATS_1_LOAD)
    assert (changed.origin, changed.locked, changed.title) == (
        "manual",
        True,
        "Made-up run repeats",
    )
    changed_only(answer, week, 2)


def test_a_change_of_level_refuses_in_its_order(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    refused(apply(week, [ChangeLevel(EASY_RIDE, 0)], editing(three)), 0, "no_levels")
    refused(apply(week, [ChangeLevel(REPEATS, 2)], editing(three)), 0, "no_such_level")
    refused(apply(week, [ChangeLevel(REPEATS, -1)], editing(three)), 0, "no_such_level")
    # A key session of a template without levels.
    tempo = key_session(
        key_template(three, "bike_made_up_tempo"),
        None,
        day=FRIDAY,
        start=time(18),
        snapshot=SNAPSHOT,
    )
    with_tempo = (*week, held(11, tempo, "Made-up tempo"))
    refused(apply(with_tempo, [ChangeLevel(an_id(11), 0)], editing(three)), 0, "no_levels")
    # A key session whose template is not in the file (a made-up week).
    gone = dataclasses.replace(week[1].session, template_id="not_in_the_file")
    made_up = (week[0], dataclasses.replace(week[1], session=gone), *week[2:])
    refused(apply(made_up, [ChangeLevel(REPEATS, 1)], editing(three)), 0, "no_such_template")
    no_pace = Snapshot(ftp=250.0, lthr=160.0, css=100.0)
    refused(
        apply(week, [ChangeLevel(REPEATS, 1)], editing(three, snapshot=no_pace)), 0, "no_threshold"
    )
    # A level it has not, and no threshold: the level first.
    refused(
        apply(week, [ChangeLevel(REPEATS, 5)], editing(three, snapshot=no_pace)), 0, "no_such_level"
    )


# --- SkipSession, DeleteSession, LockSession, UnlockSession -----------------------------------


def test_a_skip_and_a_delete_change_the_status_alone(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    skipped = apply(week, [SkipSession(LOCKED)], editing(three))
    assert by_id(skipped, 8) == dataclasses.replace(week[7], status="skipped")
    assert (by_id(skipped, 8).origin, by_id(skipped, 8).locked) == ("manual", True)
    changed_only(skipped, week, 8)

    deleted = apply(week, [DeleteSession(EASY_RIDE)], editing(three))
    assert by_id(deleted, 1) == dataclasses.replace(week[0], status="deleted")
    assert (by_id(deleted, 1).origin, by_id(deleted, 1).locked) == ("engine", False)
    changed_only(deleted, week, 1)


def test_a_lock_and_an_unlock_change_the_lock_alone(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    locked = apply(week, [LockSession(EASY_RIDE)], editing(three))
    assert by_id(locked, 1) == dataclasses.replace(week[0], locked=True)
    assert by_id(locked, 1).origin == "engine"

    unlocked = apply(week, [UnlockSession(LOCKED)], editing(three))
    assert by_id(unlocked, 8) == dataclasses.replace(week[7], locked=False)
    assert by_id(unlocked, 8).origin == "manual"

    # One that changes nothing is not refused by itself.
    both = apply(week, [LockSession(LOCKED), LockSession(EASY_RIDE)], editing(three))
    assert by_id(both, 8) == week[7]
    assert by_id(both, 1).locked


# --- AddSession -------------------------------------------------------------------------------


def test_an_easy_session_added_comes_last_by_hand(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(
        week, [AddSession(SATURDAY, time(6, 0), "run_made_up_easy", None, 1_800)], editing(three)
    )

    assert isinstance(answer, tuple)
    assert answer[: len(week)] == week
    (added,) = answer[len(week) :]
    assert (added.id, added.origin, added.locked, added.status, added.title) == (
        None,
        "manual",
        True,
        "planned",
        "Made-up easy run",
    )
    # Half an hour at 0.70: 24.5. Its reason is fill and it is no leg.
    same_but_load(added.session, easy_run(1_800, SATURDAY, time(6, 0)), 24.5)


def test_a_key_session_added_takes_its_level(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    first = AddSession(THURSDAY, time(6, 0), "run_made_up_repeats", None, None)
    second = AddSession(SATURDAY, time(7, 0), "run_made_up_repeats", 1, None)
    answer = apply(week, [first, second], editing(three))

    assert isinstance(answer, tuple)
    one, other = answer[len(week) :]
    same_but_load(one.session, repeats(0, THURSDAY, time(6, 0)), REPEATS_0_LOAD)
    same_but_load(other.session, repeats(1, SATURDAY, time(7, 0)), REPEATS_1_LOAD)
    assert one.title == other.title == "Made-up run repeats"


def test_an_add_refuses_in_its_order(three: LoadedMethodology, week: tuple[Held, ...]) -> None:
    def adding(
        day: date, template: str, level: int | None, seconds: int | None, **kwargs: object
    ) -> tuple[Held, ...] | Refusal:
        command = AddSession(day, time(6, 0), template, level, seconds)
        return apply(week, [command], editing(three, **kwargs))  # type: ignore[arg-type]

    refused(adding(date(2026, 11, 30), "run_made_up_easy", None, 1_800), 0, "outside_the_week")
    refused(adding(TUESDAY, "run_made_up_easy", None, 1_800), 0, "past_day")
    refused(adding(TUESDAY, "no_such_template", None, None), 0, "past_day")
    refused(adding(SATURDAY, "no_such_template", None, None), 0, "no_such_template")
    refused(
        adding(SATURDAY, "swim_made_up_easy", None, 1_800, sports=("bike",)), 0, "sport_not_planned"
    )
    no_css = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0)
    refused(adding(SATURDAY, "swim_made_up_easy", None, 1_800, snapshot=no_css), 0, "no_threshold")
    # A key template: its length follows its level, and then the level.
    refused(adding(SATURDAY, "run_made_up_repeats", 9, 1_800), 0, "key_length")
    refused(adding(SATURDAY, "run_made_up_repeats", 9, None), 0, "no_such_level")
    refused(adding(SATURDAY, "swim_made_up_sets", 0, None), 0, "no_levels")
    # A fill template: no level, and then a length.
    refused(adding(SATURDAY, "run_made_up_easy", 0, None), 0, "no_levels")
    refused(adding(SATURDAY, "run_made_up_easy", None, None), 0, "not_a_length")
    refused(adding(SATURDAY, "run_made_up_easy", None, 90), 0, "not_a_length")


# --- a list of commands -----------------------------------------------------------------------


def test_each_command_works_on_what_the_ones_before_it_left(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    commands: list[Command] = [
        MoveSession(EASY_RIDE, SATURDAY, time(7, 30)),
        ResizeSession(EASY_RIDE, 5_400),
    ]
    answer = apply(week, commands, editing(three))

    # Moved to Saturday, then an hour and a half: 54.
    same_but_load(by_id(answer, 1).session, easy_ride(5_400, SATURDAY, time(7, 30)), 54)
    changed_only(answer, week, 1)


def test_a_session_skipped_by_one_command_is_not_changed_by_the_next(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    commands: list[Command] = [SkipSession(EASY_RIDE), ResizeSession(EASY_RIDE, 5_400)]
    refused(apply(week, commands, editing(three)), 1, "skipped_session")


def test_a_second_command_refused_refuses_the_whole_list(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    commands: list[Command] = [SkipSession(EASY_RIDE), MoveSession(NOWHERE, SATURDAY, time(6))]
    answer = apply(week, commands, editing(three))

    # A refusal and nothing else: nothing of the first command is answered.
    refused(answer, 1, "no_such_session")


def test_the_answer_keeps_the_order_given_then_the_sessions_added(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    commands: list[Command] = [
        AddSession(SATURDAY, time(5, 0), "run_made_up_easy", None, 1_800),
        SwapSessions(RUN_LEG, EASY_RIDE),
        AddSession(THURSDAY, time(5, 0), "bike_made_up_easy_trainer", None, 3_600),
        DeleteSession(REPEATS),
    ]
    answer = apply(week, commands, editing(three))

    assert isinstance(answer, tuple)
    assert [one.id for one in answer] == [*(one.id for one in week), None, None]
    assert [one.session.template_id for one in answer[len(week) :]] == [
        "run_made_up_easy",
        "bike_made_up_easy_trainer",
    ]
    changed_only(answer, week, 1, 2, 7)


def test_a_list_that_changes_nothing_is_refused(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    refused(apply(week, [], editing(three)), 0, "changes_nothing")
    refused(apply(week, [LockSession(LOCKED)], editing(three)), 0, "changes_nothing")
    refused(
        apply(week, [LockSession(EASY_RIDE), UnlockSession(EASY_RIDE)], editing(three)),
        1,
        "changes_nothing",
    )
    # Moved where it already is, by hand already: nothing changes.
    refused(
        apply(week, [MoveSession(LOCKED, SATURDAY, time(18, 0))], editing(three)),
        0,
        "changes_nothing",
    )
    # Moved where it already is, by the engine: it becomes the athlete's, which is a change.
    assert isinstance(
        apply(week, [MoveSession(EASY_RIDE, THURSDAY, time(18, 0))], editing(three)), tuple
    )


def test_every_case_has_a_fixed_sentence_with_no_number_and_no_full_stop() -> None:
    assert len(SENTENCES) == 27
    for sentence in SENTENCES.values():
        assert sentence.strip()
        assert not sentence.endswith(".")
        assert not any(character.isdigit() for character in sentence)


# --- what the constructors refuse -------------------------------------------------------------


def test_a_held_session_refuses_what_cannot_be(week: tuple[Held, ...]) -> None:
    one = week[0]
    with pytest.raises(ValueError, match="by its id"):
        dataclasses.replace(one, id="not-an-id")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="planned session"):
        dataclasses.replace(one, session="a ride")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="title"):
        dataclasses.replace(one, title="  ")
    with pytest.raises(ValueError, match="origin"):
        dataclasses.replace(one, origin="robot")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="locked"):
        dataclasses.replace(one, locked=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="status"):
        dataclasses.replace(one, status="done")  # type: ignore[arg-type]
    # Since step 14 of stage 3 a session with no id is added by hand (manual, locked,
    # planned) or by a week made again (the engine's, not locked, planned).
    with pytest.raises(ValueError, match="no id"):
        dataclasses.replace(one, id=None, locked=True)
    with pytest.raises(ValueError, match="no id"):
        dataclasses.replace(one, id=None, origin="manual", locked=False)
    with pytest.raises(ValueError, match="no id"):
        dataclasses.replace(one, id=None, origin="manual", locked=True, status="skipped")
    with pytest.raises(ValueError, match="no id"):
        dataclasses.replace(one, id=None, status="deleted")
    assert dataclasses.replace(one, id=None, origin="manual", locked=True).id is None
    assert dataclasses.replace(one, id=None).id is None


def test_the_commands_refuse_what_cannot_be() -> None:
    zoned = time(6, 0, tzinfo=UTC)
    with pytest.raises(ValueError, match="by its id"):
        SkipSession("1")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="by its id"):
        SwapSessions(EASY_RIDE, 2)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="no zone"):
        MoveSession(EASY_RIDE, SATURDAY, zoned)
    with pytest.raises(ValueError, match="no zone"):
        MoveSession(EASY_RIDE, SATURDAY, time(6, 0, 0, 500))
    with pytest.raises(ValueError, match="a day is a date"):
        MoveSession(EASY_RIDE, datetime(2026, 11, 28, 6), time(6))
    with pytest.raises(ValueError, match="level"):
        ReplaceSession(EASY_RIDE, "run_made_up_repeats", True)
    with pytest.raises(ValueError, match="template"):
        ReplaceSession(EASY_RIDE, 3, None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="level"):
        ChangeLevel(REPEATS, None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="seconds"):
        ResizeSession(EASY_RIDE, 60.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="seconds"):
        AddSession(SATURDAY, time(6), "run_made_up_easy", None, False)
    with pytest.raises(ValueError, match="no zone"):
        AddSession(SATURDAY, zoned, "run_made_up_easy", None, 1_800)


def test_an_editing_refuses_what_cannot_be(three: LoadedMethodology) -> None:
    good = editing(three)
    with pytest.raises(ValueError, match="Monday"):
        dataclasses.replace(good, week=Week(TUESDAY, date(2026, 11, 30)))
    with pytest.raises(ValueError, match="a day is a date"):
        dataclasses.replace(good, today=datetime(2026, 11, 25, 6))
    with pytest.raises(ValueError, match="phase"):
        dataclasses.replace(good, phase="race")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="snapshot"):
        dataclasses.replace(good, snapshot=None)  # type: ignore[arg-type]
    for sports in ((), ("run", "bike"), ("bike", "bike"), ("rowing",), ["bike"]):
        with pytest.raises(ValueError, match="sport"):
            dataclasses.replace(good, sports=sports)  # type: ignore[arg-type]


def test_the_made_up_file_is_where_the_tests_say(tmp_path: Path) -> None:
    # The base phase of the made-up file holds the templates the tests name.
    loaded = load_file(write(tmp_path, three_sports()))
    phase = loaded.phase("base")
    assert [one.id for one in phase.key_sessions.templates] == [
        "bike_made_up_intervals",
        "bike_made_up_tempo",
        "run_made_up_repeats",
        "swim_made_up_sets",
    ]
    assert [one.id for one in phase.fill_sessions.templates] == [
        "bike_made_up_easy_trainer",
        "bike_made_up_easy_outdoor",
        "run_made_up_easy",
        "swim_made_up_easy",
    ]


# --- RevertChange (step 13 of stage 3) --------------------------------------------------------

CHANGE = an_id(101)
LATER = an_id(102)
ADDED = an_id(11)


def now_as(week: tuple[Held, ...], *sessions: Held) -> tuple[Held, ...]:
    """The week as stored now: each session given in place of the one of its id, and those
    no session of the week has the id of added at the end, in the order given."""
    by_number = {one.id: one for one in sessions}
    kept = tuple(by_number.pop(one.id, one) for one in week)
    return (*kept, *by_number.values())


def reverting(
    three: LoadedMethodology,
    sessions: tuple[Held, ...],
    changes: dict[UUID, Change],
    change: UUID = CHANGE,
) -> tuple[Held, ...] | Refusal:
    return apply(sessions, [RevertChange(change)], editing(three, changes=changes))


def test_the_refusals_of_a_revert_are_in_their_place_in_the_order() -> None:
    assert list(SENTENCES) == [
        "no_such_session",
        "skipped_session",
        "past_session",
        "outside_the_week",
        "past_day",
        "same_session",
        "no_such_template",
        "sport_not_planned",
        "no_threshold",
        "no_levels",
        "no_such_level",
        "key_length",
        "not_a_length",
        "written_session",
        "revert_not_alone",
        "no_such_change",
        "already_as_before",
        "past_change",
        "regenerate_not_alone",
        "no_day_left",
        "week_not_made",
        "apply_not_alone",
        "thresholds_cannot_make",
        "thresholds_already",
        "write_not_alone",
        "draft_not_written",
        "changes_nothing",
    ]
    assert SENTENCES["revert_not_alone"] == "A change is reverted on its own"
    assert SENTENCES["no_such_change"] == "There is no such change of this week"
    assert SENTENCES["already_as_before"] == (
        "The sessions of that change are already as they were before it"
    )
    assert SENTENCES["past_change"] == (
        "A change that reaches a day that has passed is not reverted"
    )


def test_a_moved_session_reverted_is_exactly_as_it_was(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    moved = dataclasses.replace(
        week[0],
        session=dataclasses.replace(week[0].session, day=SATURDAY, start=time(7, 30)),
        origin="manual",
        locked=True,
    )
    now = now_as(week, moved)
    change = Change(before=(week[0],), after=(moved,))

    answer = reverting(three, now, {CHANGE: change})

    back = by_id(answer, 1)
    assert back == week[0]
    assert (back.session.day, back.session.start, back.origin, back.locked) == (
        THURSDAY,
        time(18, 0),
        "engine",
        False,
    )
    changed_only(answer, now, 1)


def test_a_skip_and_a_delete_reverted_stand_again(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    skipped = dataclasses.replace(week[0], status="skipped")
    now = now_as(week, skipped)
    answer = reverting(three, now, {CHANGE: Change(before=(week[0],), after=(skipped,))})
    assert by_id(answer, 1).status == "planned"
    assert by_id(answer, 1) == week[0]
    changed_only(answer, now, 1)

    deleted = dataclasses.replace(week[1], status="deleted")
    now = now_as(week, deleted)
    answer = reverting(three, now, {CHANGE: Change(before=(week[1],), after=(deleted,))})
    assert by_id(answer, 2).status == "planned"
    assert by_id(answer, 2) == week[1]
    changed_only(answer, now, 2)


def test_an_added_session_reverted_is_deleted_and_the_revert_reverted_brings_it_back(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    added = Held(
        id=ADDED,
        session=easy_run(1_800, SATURDAY, time(6, 0)),
        title="Made-up easy run",
        origin="manual",
        locked=True,
        status="planned",
    )
    now = now_as(week, added)
    change = Change(before=(), after=(added,))

    answer = reverting(three, now, {CHANGE: change})

    # Deleted, every other field as it is now: manual, locked, Saturday at six.
    gone = by_id(answer, 11)
    assert gone == Held(
        id=ADDED,
        session=easy_run(1_800, SATURDAY, time(6, 0)),
        title="Made-up easy run",
        origin="manual",
        locked=True,
        status="deleted",
    )
    changed_only(answer, now, 11)

    # The revert, stored as a change of its own, reverted in its turn.
    assert isinstance(answer, tuple)
    revert = Change(before=(added,), after=(gone,))
    again = reverting(three, answer, {CHANGE: change, LATER: revert}, LATER)
    assert by_id(again, 11) == added
    assert again == now


def test_a_revert_undoes_what_a_later_change_did_to_the_same_session(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    moved = dataclasses.replace(
        week[0],
        session=dataclasses.replace(week[0].session, day=SATURDAY, start=time(7, 30)),
        origin="manual",
        locked=True,
    )
    first = Change(before=(week[0],), after=(moved,))
    # A later change moved it again and skipped the run repeats.
    moved_again = dataclasses.replace(
        moved, session=dataclasses.replace(moved.session, day=FRIDAY, start=time(17, 0))
    )
    skipped = dataclasses.replace(week[1], status="skipped")
    later = Change(before=(moved, week[1]), after=(moved_again, skipped))
    now = now_as(week, moved_again, skipped)

    answer = reverting(three, now, {CHANGE: first, LATER: later})

    # Back to before the first change: the later move is gone with it; the skip stays.
    assert by_id(answer, 1) == week[0]
    assert by_id(answer, 2) == skipped
    changed_only(answer, now, 1)


def test_only_the_sessions_not_already_as_before_are_set(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    locked = dataclasses.replace(week[0], locked=True)
    unlocked = dataclasses.replace(week[7], locked=False)
    change = Change(before=(week[0], week[7]), after=(locked, unlocked))
    # Since then the easy ride was unlocked again by hand; the easy run is still unlocked.
    now = now_as(week, unlocked)

    answer = reverting(three, now, {CHANGE: change})

    assert by_id(answer, 1) == week[0]
    assert by_id(answer, 8) == week[7]
    assert by_id(answer, 8).locked
    changed_only(answer, now, 8)


def test_a_revert_is_alone_in_its_list(three: LoadedMethodology, week: tuple[Held, ...]) -> None:
    skipped = dataclasses.replace(week[0], status="skipped")
    now = now_as(week, skipped)
    changes = {CHANGE: Change(before=(week[0],), after=(skipped,))}

    def listing(commands: list[Command]) -> tuple[Held, ...] | Refusal:
        return apply(now, commands, editing(three, changes=changes))

    refused(listing([LockSession(REPEATS), RevertChange(CHANGE)]), 1, "revert_not_alone")
    refused(listing([RevertChange(CHANGE), RevertChange(CHANGE)]), 0, "revert_not_alone")
    refused(listing([RevertChange(NOWHERE), LockSession(REPEATS)]), 0, "revert_not_alone")
    # Checked before any command of the list is applied: the first is not refused first.
    refused(
        listing([MoveSession(NOWHERE, SATURDAY, time(6)), RevertChange(CHANGE)]),
        1,
        "revert_not_alone",
    )


def test_a_revert_names_a_change_of_this_week(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    skipped = dataclasses.replace(week[0], status="skipped")
    now = now_as(week, skipped)
    refused(reverting(three, now, {}), 0, "no_such_change")
    refused(
        reverting(three, now, {CHANGE: Change(before=(week[0],), after=(skipped,))}, LATER),
        0,
        "no_such_change",
    )


def test_a_change_whose_sessions_are_as_before_is_not_reverted(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    skipped = dataclasses.replace(week[0], status="skipped")
    change = Change(before=(week[0],), after=(skipped,))
    # The week as before the change: a revert would set nothing, which is not
    # `changes_nothing` (a revert alone never reaches it).
    refused(reverting(three, week, {CHANGE: change}), 0, "already_as_before")
    # An added session already deleted is as the revert would leave it.
    added = Held(
        id=ADDED,
        session=easy_run(1_800, SATURDAY, time(6, 0)),
        title="Made-up easy run",
        origin="manual",
        locked=True,
        status="planned",
    )
    now = now_as(week, dataclasses.replace(added, status="deleted"))
    refused(
        reverting(three, now, {CHANGE: Change(before=(), after=(added,))}),
        0,
        "already_as_before",
    )


def test_a_change_that_reaches_a_day_that_has_passed_is_not_reverted(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    # The easy swim of Monday was skipped while Monday was ahead; today is Wednesday.
    swim_skipped = dataclasses.replace(week[2], status="skipped")
    now = now_as(week, swim_skipped)
    change = Change(before=(week[2],), after=(swim_skipped,))
    refused(reverting(three, now, {CHANGE: change}), 0, "past_change")

    # The easy ride was moved from Tuesday to Thursday: the revert would put it back on
    # Tuesday, which has passed.
    on_tuesday = dataclasses.replace(
        week[0], session=dataclasses.replace(week[0].session, day=TUESDAY)
    )
    change = Change(before=(on_tuesday,), after=(week[0],))
    refused(reverting(three, week, {CHANGE: change}), 0, "past_change")

    # Whole: a change with a session still ahead and one on Monday sets neither.
    ride_skipped = dataclasses.replace(week[0], status="skipped")
    now = now_as(week, ride_skipped, swim_skipped)
    change = Change(before=(week[0], week[2]), after=(ride_skipped, swim_skipped))
    refused(reverting(three, now, {CHANGE: change}), 0, "past_change")


def test_a_revert_refuses_in_its_order(three: LoadedMethodology, week: tuple[Held, ...]) -> None:
    # Not alone comes before no such change.
    refused(
        apply(week, [RevertChange(NOWHERE), RevertChange(LATER)], editing(three, changes={})),
        0,
        "revert_not_alone",
    )
    # Already as before comes before a day that has passed: the Monday swim of the
    # change is as it was before it, so nothing is set and nothing is looked at.
    swim_skipped = dataclasses.replace(week[2], status="skipped")
    change = Change(before=(week[2],), after=(swim_skipped,))
    refused(reverting(three, week, {CHANGE: change}), 0, "already_as_before")
    # A session as before on a passed day is not looked at; one ahead is set.
    ride_skipped = dataclasses.replace(week[0], status="skipped")
    change = Change(before=(week[0], week[2]), after=(ride_skipped, swim_skipped))
    answer = reverting(three, now_as(week, ride_skipped), {CHANGE: change})
    assert by_id(answer, 1) == week[0]
    assert by_id(answer, 3) == week[2]


def test_a_session_of_a_change_the_week_does_not_hold_is_a_fault(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    stranger = dataclasses.replace(week[0], id=NOWHERE)
    change = Change(before=(stranger,), after=(dataclasses.replace(stranger, locked=True),))
    with pytest.raises(LookupError, match="not among the week's sessions"):
        reverting(three, week, {CHANGE: change})


def test_a_change_is_made_from_the_week_before_and_after_it(week: tuple[Held, ...]) -> None:
    moved = dataclasses.replace(week[0], locked=True)
    skipped = dataclasses.replace(week[7], status="skipped")
    added = Held(
        id=ADDED,
        session=easy_run(1_800, SATURDAY, time(6, 0)),
        title="Made-up easy run",
        origin="manual",
        locked=True,
        status="planned",
    )
    after = (moved, *week[1:7], skipped, *week[8:], added)

    assert change_of(week, after) == Change(
        before=(week[0], week[7]), after=(moved, skipped, added)
    )
    assert change_of(week, after).added == (added,)
    with pytest.raises(ValueError, match="sessions before it first"):
        change_of(week, after[1:])
    with pytest.raises(ValueError, match="sessions before it first"):
        change_of(week, week[:3])
    # An added session must carry the id of its row.
    with pytest.raises(ValueError, match="has its id"):
        change_of(week, (*week, dataclasses.replace(added, id=None)))


def test_a_change_refuses_what_cannot_be(week: tuple[Held, ...]) -> None:
    skipped = dataclasses.replace(week[0], status="skipped")
    no_id = dataclasses.replace(week[0], id=None, origin="manual", locked=True)
    with pytest.raises(ValueError, match="has its id"):
        Change(before=(no_id,), after=(no_id,))
    with pytest.raises(ValueError, match="has its id"):
        Change(before=(), after=(no_id,))
    with pytest.raises(ValueError, match="once in"):
        Change(before=(week[0], week[0]), after=(skipped, skipped))
    with pytest.raises(ValueError, match="once in"):
        Change(before=(week[0],), after=(skipped, skipped))
    with pytest.raises(ValueError, match="every session of its before"):
        Change(before=(week[0], week[1]), after=(skipped,))
    with pytest.raises(ValueError, match="first, in order"):
        Change(before=(week[0], week[1]), after=(week[1], skipped))
    with pytest.raises(ValueError, match="tuples of held sessions"):
        Change(before=[week[0]], after=(skipped,))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="tuples of held sessions"):
        Change(before=(), after=("a session",))  # type: ignore[arg-type]


def test_a_revert_refuses_what_is_no_id() -> None:
    with pytest.raises(ValueError, match="a change is named by its id"):
        RevertChange("00000000-0000-0000-0000-000000000065")  # type: ignore[arg-type]
    assert RevertChange(CHANGE).change == CHANGE


def test_an_editing_holds_the_changes_in_a_copy_that_cannot_change(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    assert dict(editing(three).changes) == {}
    change = Change(before=(week[0],), after=(dataclasses.replace(week[0], locked=True),))
    given = {CHANGE: change}
    held = editing(three, changes=given)
    given[LATER] = change
    assert dict(held.changes) == {CHANGE: change}
    with pytest.raises(TypeError):
        held.changes[LATER] = change  # type: ignore[index]
    assert held == editing(three, changes={CHANGE: change})
    with pytest.raises(ValueError, match="changes by their ids"):
        editing(three, changes={"101": change})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match="changes by their ids"):
        editing(three, changes={CHANGE: "a change"})  # type: ignore[dict-item]


# --- the plan's distance (long distance, stage 3, piece 2) --------------------------------------
#
# The same week on the same file with a family of key templates for the half distance laid
# on (`distances_laid`: right after each key template, a copy for the half distance, its id
# given `half_` before it). A replace or an add may name only the key templates of the plan's
# group; a session's own key template is found in the phase's whole list, so a stored session
# made from a template of another group is still changed by a change of level.

HALF: NamedFormat = "half"


@pytest.fixture(scope="module")
def laid(three: LoadedMethodology) -> LoadedMethodology:
    return distances_laid(three)


def of_distance(laid: LoadedMethodology, distance: NamedFormat | None) -> Editing:
    return dataclasses.replace(editing(laid), distance=distance)


def key_ids_offered(week: tuple[Held, ...], edit: Editing, laid: LoadedMethodology) -> list[str]:
    windows: dict[date, tuple[Window, ...]] = dict.fromkeys(edit.week.days, ())
    found = options(week, edit, windows)
    keys = {one.id for one in laid.phase("base").key_sessions.templates}
    return [one.id for one in found.templates if one.id in keys]


def test_with_no_distance_the_templates_offered_are_those_with_none(
    week: tuple[Held, ...], laid: LoadedMethodology, three: LoadedMethodology
) -> None:
    own = [one.id for one in three.phase("base").key_sessions.templates]

    offered = key_ids_offered(week, of_distance(laid, None), laid)

    assert offered
    assert set(offered) <= set(own)
    assert key_ids_offered(week, editing(three), three) == offered


def test_with_a_distance_the_templates_offered_are_its_family_alone(
    week: tuple[Held, ...], laid: LoadedMethodology, three: LoadedMethodology
) -> None:
    offered_alone = key_ids_offered(week, editing(three), three)

    offered = key_ids_offered(week, of_distance(laid, HALF), laid)

    assert offered == [family_id(HALF, one) for one in offered_alone]


def test_a_distance_with_no_family_offers_the_templates_with_none(
    week: tuple[Held, ...], laid: LoadedMethodology, three: LoadedMethodology
) -> None:
    assert key_ids_offered(week, of_distance(laid, "full"), laid) == key_ids_offered(
        week, editing(three), three
    )


def test_a_replace_or_an_add_naming_a_template_of_another_group_is_refused(
    week: tuple[Held, ...], laid: LoadedMethodology
) -> None:
    half = of_distance(laid, HALF)
    plain = of_distance(laid, None)
    other = "run_made_up_repeats"

    refused(apply(week, [ReplaceSession(REPEATS, other, None)], half), 0, "no_such_template")
    refused(
        apply(week, [ReplaceSession(REPEATS, family_id(HALF, other), None)], plain),
        0,
        "no_such_template",
    )
    refused(
        apply(week, [AddSession(SATURDAY, time(9, 0), other, None, None)], half),
        0,
        "no_such_template",
    )
    replaced = apply(week, [ReplaceSession(REPEATS, family_id(HALF, other), None)], half)
    assert by_id(replaced, 2).session.template_id == family_id(HALF, other)


def test_a_stored_session_of_another_group_keeps_its_template_for_a_change_of_level(
    week: tuple[Held, ...], laid: LoadedMethodology, three: LoadedMethodology
) -> None:
    # The run repeats were made from the template with no distance; the plan's group is
    # the half family's. The template is found by its id in the phase's whole list.
    alone = apply(week, [ChangeLevel(REPEATS, 1)], editing(three))

    answer = apply(week, [ChangeLevel(REPEATS, 1)], of_distance(laid, HALF))

    assert by_id(answer, 2).session == by_id(alone, 2).session
    assert by_id(answer, 2).session.day == FRIDAY


@pytest.mark.parametrize("distance", ["custom", "", "Half", 1, True])
def test_an_editing_refuses_a_distance_that_is_not_a_named_format(
    laid: LoadedMethodology, distance: object
) -> None:
    with pytest.raises(ValueError, match="a plan's distance"):
        dataclasses.replace(editing(laid), distance=distance)  # type: ignore[arg-type]


def test_an_editing_refuses_a_week_to_build_again_of_another_distance(
    laid: LoadedMethodology, rebuild_of: WeekInputs
) -> None:
    other = dataclasses.replace(rebuild_of, methodology=laid, distance=HALF)
    with pytest.raises(ValueError, match="the plan's distance"):
        dataclasses.replace(editing(laid), rebuild=other)


@pytest.fixture
def rebuild_of(three: LoadedMethodology) -> WeekInputs:
    return WeekInputs(
        methodology=three,
        week=OutlineWeek(
            week=WEEK,
            phase="base",
            kind="build",
            planned_days=7,
            target_load=300.0,
            set_by="progression",
        ),
        windows={},
        limits=Limits(max_sessions_per_day=2, weekly_minutes_max=None),
        preferences=DEFAULTS,
        snapshot=SNAPSHOT,
        levels={},
        fitness_before=0.0,
        sports=SPORTS,  # type: ignore[arg-type]
    )


# --- a session the coach wrote (step C4 of the coach) -------------------------------------

WRITTEN = an_id(11)  # Thursday 07:00, an easy run the coach wrote, not locked
# 30 min at 80 to 90% of threshold speed: 270 / 0.9 = 300 and 270 / 0.8 = 337.5 -> 338 s/km.
WRITTEN_RUN = build(
    parse_session(
        {
            "day": THURSDAY.isoformat(),
            "start": "07:00",
            "sport": "run",
            "environment": "outdoor",
            "title": "Coach's easy run",
            "purpose": "Loose legs the day before the repeats.",
            "steps": [
                {"kind": "work", "seconds": 1_800, "anchor": "threshold_pace", "range": [0.8, 0.9]}
            ],
        }
    ),
    snapshot=SNAPSHOT,
)


@pytest.fixture(scope="module")
def with_written(week: tuple[Held, ...]) -> tuple[Held, ...]:
    return (*week, held(11, WRITTEN_RUN, "Coach's easy run", origin="coach"))


def test_a_written_session_is_not_resized_nor_set_at_another_level(
    three: LoadedMethodology, with_written: tuple[Held, ...]
) -> None:
    refused(
        apply(with_written, [ResizeSession(WRITTEN, 2_400)], editing(three)), 0, "written_session"
    )
    refused(apply(with_written, [ChangeLevel(WRITTEN, 1)], editing(three)), 0, "written_session")
    assert SENTENCES["written_session"] == "Ask the coach to change this session"
    # The session named is checked first, as for any command.
    refused(
        apply(with_written, [ResizeSession(NOWHERE, 2_400)], editing(three)), 0, "no_such_session"
    )


def test_a_written_session_moved_is_locked_and_stays_the_coachs(
    three: LoadedMethodology, with_written: tuple[Held, ...]
) -> None:
    answer = apply(with_written, [MoveSession(WRITTEN, SATURDAY, time(7, 0))], editing(three))
    moved = by_id(answer, 11)
    assert moved.session == dataclasses.replace(WRITTEN_RUN, day=SATURDAY)
    assert (moved.origin, moved.locked, moved.title) == ("coach", True, "Coach's easy run")
    changed_only(answer, with_written, 11)


def test_a_written_session_swapped_takes_the_others_slot(
    three: LoadedMethodology, with_written: tuple[Held, ...]
) -> None:
    answer = apply(with_written, [SwapSessions(WRITTEN, EASY_RIDE)], editing(three))
    written, ride = by_id(answer, 11), by_id(answer, 1)
    assert (written.session.day, written.session.start) == (THURSDAY, time(18, 0))
    assert (written.origin, written.locked) == ("coach", True)
    assert written.session.written == WRITTEN_RUN.written
    assert (ride.session.start, ride.origin, ride.locked) == (time(7, 0), "manual", True)


def test_a_written_session_replaced_takes_the_templates_session(
    three: LoadedMethodology, with_written: tuple[Held, ...]
) -> None:
    answer = apply(
        with_written, [ReplaceSession(WRITTEN, "run_made_up_easy", None)], editing(three)
    )
    replaced = by_id(answer, 11)
    assert replaced.session == easy(three, "run_made_up_easy", 1_800, THURSDAY, time(7, 0))
    assert replaced.session.written is None
    assert (replaced.origin, replaced.locked, replaced.title) == (
        "manual",
        True,
        "Made-up easy run",
    )


@pytest.mark.parametrize(
    ("command", "status", "locked"),
    [
        (SkipSession(WRITTEN), "skipped", False),
        (DeleteSession(WRITTEN), "deleted", False),
        (LockSession(WRITTEN), "planned", True),
    ],
)
def test_a_written_session_is_skipped_deleted_and_locked_like_any(
    three: LoadedMethodology,
    with_written: tuple[Held, ...],
    command: Command,
    status: str,
    locked: bool,
) -> None:
    answer = apply(with_written, [command], editing(three))
    one = by_id(answer, 11)
    assert (one.session, one.origin, one.status, one.locked) == (
        WRITTEN_RUN,
        "coach",
        status,
        locked,
    )


def test_a_written_session_unlocked_stays_the_coachs(
    three: LoadedMethodology, with_written: tuple[Held, ...]
) -> None:
    locked = (*with_written[:-1], dataclasses.replace(with_written[-1], locked=True))
    one = by_id(apply(locked, [UnlockSession(WRITTEN)], editing(three)), 11)
    assert (one.origin, one.locked, one.session) == ("coach", False, WRITTEN_RUN)


def test_a_written_session_moved_and_reverted_is_as_it_was(
    three: LoadedMethodology, with_written: tuple[Held, ...]
) -> None:
    moved = apply(with_written, [MoveSession(WRITTEN, SATURDAY, time(7, 0))], editing(three))
    assert isinstance(moved, tuple)
    change = change_of(with_written, moved)
    back = apply(moved, [RevertChange(an_id(201))], editing(three, changes={an_id(201): change}))
    assert by_id(back, 11) == with_written[-1]


def test_a_written_session_is_set_on_new_thresholds_and_keeps_its_text(
    three: LoadedMethodology, with_written: tuple[Held, ...]
) -> None:
    thresholds = dataclasses.replace(SNAPSHOT, threshold_pace=260.0)
    applying = dataclasses.replace(editing(three), thresholds=thresholds)
    one = by_id(apply(with_written, [ApplyThreshold()], applying), 11)
    (step,) = one.session.steps
    assert isinstance(step, PlannedStep)
    # 260 / 0.9 = 288.9 -> 289 and 260 / 0.8 = 325 s/km.
    assert step.resolved == (289, 325)
    assert one.session.written == WRITTEN_RUN.written
    assert (one.origin, one.locked, one.title) == ("coach", False, "Coach's easy run")


def test_a_written_session_is_offered_neither_a_resize_nor_a_change_of_level(
    three: LoadedMethodology, with_written: tuple[Held, ...]
) -> None:
    found = options(with_written, editing(three), {})
    (written,) = [one for one in found.sessions if one.id == WRITTEN]
    assert written.takes == (
        "move_session",
        "swap_sessions",
        "replace_session",
        "skip_session",
        "delete_session",
        "lock_session",
    )
    assert (written.lengths, written.levels) == (None, None)


# --- the coach's sessions written into the week (`WriteSessions`, step C4 of the coach) ----


def written_run(day: date, start: str, *, title: str = "Coach's steady run") -> WrittenSession:
    """A run of 40 min at 80 to 90% of threshold speed: 270 / 0.9 = 300 and
    270 / 0.8 = 337.5 -> 338 s/km."""
    return parse_session(
        {
            "day": day.isoformat(),
            "start": start,
            "sport": "run",
            "environment": "outdoor",
            "title": title,
            "purpose": "Aerobic volume.",
            "steps": [
                {"kind": "work", "seconds": 2_400, "anchor": "threshold_pace", "range": [0.8, 0.9]}
            ],
        }
    )


def test_a_single_written_change_deletes_what_it_removes_and_appends_the_coachs_session(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(
        week,
        [WriteSessions(remove=(EASY_RIDE,), add=(written_run(THURSDAY, "18:00"),))],
        editing(three),
    )
    assert isinstance(answer, tuple), answer
    changed_only(answer, week, 1)
    assert by_id(answer, 1) == dataclasses.replace(week[0], status="deleted")
    (added,) = answer[len(week) :]
    assert added == Held(
        id=None,
        session=build(written_run(THURSDAY, "18:00"), snapshot=SNAPSHOT),
        title="Coach's steady run",
        origin="coach",
        locked=False,
        status="planned",
    )
    step = added.session.steps[0]
    assert isinstance(step, PlannedStep)
    assert step.resolved == (300, 338)


def test_a_whole_week_written_removes_every_session_unlocked_from_today(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(
        week,
        [
            WriteSessions(
                remove=(),
                add=(written_run(THURSDAY, "07:00"), written_run(SUNDAY, "08:00")),
                remove_all=True,
            )
        ],
        editing(three),
    )
    assert isinstance(answer, tuple), answer
    # From today (Wednesday) on and not locked: the ride of Thursday, the repeats of
    # Friday, the skipped ride of Saturday and the brick of Sunday. Monday's swim and
    # Tuesday's skipped run are of days gone by, the run of Saturday is locked, and the
    # two deleted stay as they were.
    changed_only(answer, week, 1, 2, 4, 6, 7)
    for number in (1, 2, 4, 6, 7):
        assert by_id(answer, number).status == "deleted"
    assert [(one.session.day, one.origin) for one in answer[len(week) :]] == [
        (THURSDAY, "coach"),
        (SUNDAY, "coach"),
    ]


def written_refused(answer: tuple[Held, ...] | Refusal, case: str, where: str | None) -> None:
    assert answer == Refusal(
        at=0,
        case="draft_not_written",
        written=WrittenRefusal(case, where),  # type: ignore[arg-type]
    )
    # The sentence said is the written refusal's, its full stop dropped.
    assert sentence_of(answer) == WrittenRefusal(case, where).sentence.removesuffix(".")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("command", "case", "where"),
    [
        (WriteSessions(remove=(NOWHERE,), add=()), "no_such_session", "remove[0]"),
        (WriteSessions(remove=(DELETED,), add=()), "no_such_session", "remove[0]"),
        (WriteSessions(remove=(LOCKED,), add=()), "locked_session", "remove[0]"),
        (WriteSessions(remove=(PAST,), add=()), "past_day", "remove[0]"),
        (
            WriteSessions(remove=(), add=(written_run(date(2026, 11, 30), "07:00"),)),
            "outside_the_week",
            "add[0].day",
        ),
        (WriteSessions(remove=(), add=(written_run(TUESDAY, "07:00"),)), "past_day", "add[0].day"),
        # Friday's repeats start at 07:00.
        (WriteSessions(remove=(), add=(written_run(FRIDAY, "06:30"),)), "overlap", "add[0]"),
        (WriteSessions(remove=(), add=()), "changes_nothing", None),
    ],
)
def test_a_draft_that_cannot_be_written_is_refused_with_its_own_case_and_sentence(
    three: LoadedMethodology,
    week: tuple[Held, ...],
    command: WriteSessions,
    case: str,
    where: str | None,
) -> None:
    written_refused(apply(week, [command], editing(three)), case, where)


def test_a_draft_on_thresholds_the_week_does_not_hold_is_refused(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(
        week,
        [WriteSessions(remove=(), add=(written_run(THURSDAY, "07:00"),))],
        editing(three, snapshot=Snapshot(ftp=250.0, lthr=160.0)),
    )
    written_refused(answer, "no_threshold", "add[0].steps[0].anchor")


def test_a_draft_is_written_in_a_change_of_its_own(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(
        week,
        [
            LockSession(EASY_RIDE),
            WriteSessions(remove=(), add=(written_run(THURSDAY, "07:00"),)),
        ],
        editing(three),
    )
    refused(answer, 1, "write_not_alone")
    assert sentence_of(answer) == "The coach's sessions are written in a change of their own"  # type: ignore[arg-type]


# A session already trained (step 2 of stage 4, R265): the week's sessions paired with an
# activity are given to the editing (`Editing.trained`). Which ones is the matching's; here
# the Thursday ride is said to be trained, the rule being only that the draft keeps it.


def trained(methodology: LoadedMethodology, *ids: UUID) -> Editing:
    return dataclasses.replace(editing(methodology), trained=frozenset(ids))


def test_a_draft_that_removes_a_trained_session_is_refused(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(week, [WriteSessions(remove=(EASY_RIDE,), add=())], trained(three, EASY_RIDE))
    written_refused(answer, "trained_session", "remove[0]")
    assert sentence_of(answer) == "A session to remove was already trained"  # type: ignore[arg-type]


def test_a_whole_week_written_keeps_a_trained_session(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    answer = apply(
        week,
        [WriteSessions(remove=(), add=(written_run(SUNDAY, "08:00"),), remove_all=True)],
        trained(three, EASY_RIDE),
    )
    assert isinstance(answer, tuple), answer
    # As the whole week above, but the Thursday ride stays as it was.
    changed_only(answer, week, 2, 4, 6, 7)
    assert by_id(answer, 1) == week[0]


def test_another_command_is_as_it_was_on_a_trained_session(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    """Only the coach's draft reads the trained sessions: the editor by hand may still
    change one (step 2 of stage 4, left out of it)."""
    for command in (
        MoveSession(EASY_RIDE, SATURDAY, time(17)),
        DeleteSession(EASY_RIDE),
    ):
        answer = apply(week, [command], trained(three, EASY_RIDE))
        assert isinstance(answer, tuple), answer
        assert answer == apply(week, [command], editing(three))


def test_an_editing_holds_its_trained_sessions_as_ids(three: LoadedMethodology) -> None:
    assert editing(three).trained == frozenset()
    with pytest.raises(ValueError, match="trained sessions"):
        dataclasses.replace(editing(three), trained={EASY_RIDE})  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="trained sessions"):
        dataclasses.replace(editing(three), trained=frozenset({"x"}))  # type: ignore[arg-type]


def test_a_write_sessions_command_refuses_what_cannot_be() -> None:
    with pytest.raises(ValueError, match="tuple of ids"):
        WriteSessions(remove=[EASY_RIDE], add=())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="by its id"):
        WriteSessions(remove=("x",), add=())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="written sessions"):
        WriteSessions(remove=(), add=("a run",))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="all or not"):
        WriteSessions(remove=(), add=(), remove_all=1)  # type: ignore[arg-type]


# --- what a draft read of the week (`reading_of`, step C4 of the coach) ----------------------


def test_the_reading_of_a_week_is_a_hash_of_its_listed_sessions_in_the_stores_order(
    week: tuple[Held, ...],
) -> None:
    found = reading_of(week)
    assert len(found) == 64
    assert set(found) <= set("0123456789abcdef")
    # The order given does not matter: the store's order is day, start, id.
    assert reading_of(tuple(reversed(week))) == found
    # A deleted session is not read, whatever it holds.
    deleted = dataclasses.replace(week[4], title="Another title")
    assert reading_of((*week[:4], deleted, *week[5:])) == found
    assert reading_of(week[:4] + week[5:]) == found


@pytest.mark.parametrize(
    "change",
    [
        lambda one: dataclasses.replace(
            one, session=dataclasses.replace(one.session, start=time(18, 30))
        ),
        lambda one: dataclasses.replace(one, status="skipped"),
        lambda one: dataclasses.replace(one, locked=True, origin="manual"),
        lambda one: dataclasses.replace(one, title="Another title"),
    ],
)
def test_a_session_moved_skipped_locked_or_renamed_changes_the_reading(
    week: tuple[Held, ...], change: object
) -> None:
    changed = change(week[0])  # type: ignore[operator]
    assert reading_of((changed, *week[1:])) != reading_of(week)


def test_a_session_resized_changes_the_reading(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    resized = apply(week, [ResizeSession(EASY_RIDE, 2_700)], editing(three))
    assert isinstance(resized, tuple), resized
    assert reading_of(resized) != reading_of(week)


# --- the sessions a command names (step 9 of stage 4, ruling 4) --------------------------------


def test_the_sessions_a_command_names_and_whether_one_was_trained() -> None:
    from uuid import uuid7

    from app.editing.commands import (
        AddSession,
        DeleteSession,
        LockSession,
        MoveSession,
        RevertChange,
        SkipSession,
        SwapSessions,
        names_trained,
        sessions_named,
    )

    one, other, third = uuid7(), uuid7(), uuid7()
    swap = SwapSessions(one=one, other=other)
    move = MoveSession(session=third, day=date(2027, 1, 20), start=time(6))
    add = AddSession(
        day=date(2027, 1, 20), start=time(6), template="made_up", level=None, seconds=3600
    )

    assert sessions_named(swap) == (one, other)
    assert sessions_named(move) == (third,)
    assert [sessions_named(kind(session=one)) for kind in (SkipSession, DeleteSession)] == [
        (one,),
        (one,),
    ]
    assert sessions_named(LockSession(session=other)) == (other,)
    assert sessions_named(add) == ()
    assert sessions_named(RevertChange(change=one)) == ()
    assert names_trained([add, move], frozenset({third}))
    assert names_trained([swap], frozenset({other}))
    assert not names_trained([add, move], frozenset({one, other}))
    assert not names_trained([], frozenset({one}))
