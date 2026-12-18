"""A week made again and thresholds applied (`RegenerateWeek`, `ApplyThreshold`; spec 12.1,
step 14 of stage 3).

A week made again is the week builder's, so its weeks are the made-up athletes of the
builder's tests (`tests.planner.week_inputs`, `tests.planner.test_week_kept`): the
Polarized file's build phase, the week from Monday 23 to Sunday 29 November 2026, the
usual windows and preferences, an FTP of 250 W and an LTHR of 160 bpm. Its plain week
(`PLAIN`) is

    1  Monday     18:00  short intervals, level 1   70 min  key       82.276
    2  Tuesday    06:00  easy ride outdoors         105 min            75.079
    3  Wednesday  18:00  long intervals, level 0    65 min  key       76.794
    4  Saturday   08:00  easy ride outdoors         230 min  long     164.460
    5  Sunday     08:00  easy ride outdoors         110 min            78.655

of a target of 480; an easy ride outdoors carries 42.9025 of load an hour. Thresholds
applied are tried on the made-up file of three sports (`tests.methodology.documents`),
whose swim sets change length and load with the CSS. Every number is made up and every
expected value is worked out by hand beside it.
"""

import dataclasses
from datetime import date, time, timedelta
from pathlib import Path
from uuid import UUID

import pytest

from app.athlete.week import week_of as calendar_week
from app.editing.commands import (
    SENTENCES,
    ApplyThreshold,
    Change,
    Command,
    Editing,
    Held,
    Refusal,
    RegenerateWeek,
    RevertChange,
    SkipSession,
    apply,
    change_of,
    sentence_of,
)
from app.editing.history import applied_thresholds, week_thresholds
from app.editing.options import options
from app.methodology.loader import LoadedMethodology, load_file
from app.methodology.schema import FillTemplate, KeyTemplate
from app.planner.model import PlannedRepeat, PlannedSession, PlannedStep, Snapshot
from app.planner.outline import OutlineWeek
from app.planner.plan import title_of
from app.planner.sessions import fill_session, key_session
from app.planner.week import BuiltWeek, WeekInputs, build_week
from app.planner.week import Refusal as WeekRefusal
from app.planner.written import build, parse_session
from tests.methodology.documents import three_sports, write
from tests.planner.plans import SNAPSHOT
from tests.planner.templates import template_of
from tests.planner.test_week_kept import BIKE_RUN, SPORTS_WISHES, sports_inputs
from tests.planner.week_inputs import inputs, polarized
from tests.validation.weeks import (
    MONDAY,
    PACES,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    WEDNESDAY,
    WEEK,
)

FRIDAY = date(2026, 11, 27)
NEXT_MONDAY = date(2026, 11, 30)
MINUTE = 60
TOLERANCE = 1e-9

CHANGE = UUID(int=101)
REVERT = UUID(int=102)
# The ids the rows of added sessions are stored with: no session given has one.
ADDED_FROM = 11

Line = tuple[int | None, str, time, str, int, str, str, bool, str]


def an_id(number: int) -> UUID:
    return UUID(int=number)


def week_of(answer: object) -> BuiltWeek:
    assert isinstance(answer, BuiltWeek), answer
    return answer


def held_week(methodology: LoadedMethodology, given: WeekInputs) -> tuple[Held, ...]:
    """The week the builder makes of `given`, as stored: ids from 1, the engine's."""
    return tuple(
        Held(
            id=an_id(number),
            session=session,
            title=title_of(methodology, session),
            origin="engine",
            locked=False,
            status="planned",
        )
        for number, session in enumerate(week_of(build_week(given)).week.sessions, start=1)
    )


def regenerating(
    today: date,
    rebuild: WeekInputs | None = None,
    *,
    snapshot: Snapshot = SNAPSHOT,
    sports: tuple[str, ...] = ("bike",),
    changes: dict[UUID, Change] | None = None,
    trained: frozenset[UUID] = frozenset(),
) -> Editing:
    return Editing(
        week=WEEK,
        today=today,
        methodology=polarized(),
        phase="build",
        snapshot=snapshot,
        sports=sports,  # type: ignore[arg-type]
        changes=changes or {},
        rebuild=rebuild if rebuild is not None else inputs(),
        trained=trained,
    )


def plain() -> tuple[Held, ...]:
    return held_week(polarized(), inputs())


def as_set(
    week: tuple[Held, ...], number: int, *, locked: bool = False, status: str = "planned"
) -> tuple[Held, ...]:
    """The week with the session numbered locked by hand, or with another status."""
    return tuple(
        dataclasses.replace(
            one,
            origin="manual" if locked else one.origin,
            locked=locked or one.locked,
            status=status,  # type: ignore[arg-type]
        )
        if one.id == an_id(number)
        else one
        for one in week
    )


def lines(answer: tuple[Held, ...] | Refusal) -> list[Line]:
    """Each session as (id number or None, weekday, start, template, minutes, reason, origin,
    locked, status), in the answer's order."""
    assert isinstance(answer, tuple), answer
    return [
        (
            None if one.id is None else one.id.int,
            one.session.day.strftime("%a"),
            one.session.start,
            template_of(one.session),
            one.session.seconds // MINUTE,
            one.session.reason,
            one.origin,
            one.locked,
            one.status,
        )
        for one in answer
    ]


SHORT = "bike_short_intervals"
LONG = "bike_long_intervals"
OUTDOORS = "bike_endurance_outdoor"


def with_ids(given: int, answer: tuple[Held, ...] | Refusal) -> tuple[Held, ...]:
    """The answer as the store keeps it: each added session with the id of its new row."""
    assert isinstance(answer, tuple), answer
    added = tuple(
        dataclasses.replace(one, id=an_id(ADDED_FROM + at)) for at, one in enumerate(answer[given:])
    )
    return (*answer[:given], *added)


def standing_load(answer: tuple[Held, ...] | Refusal) -> float:
    assert isinstance(answer, tuple), answer
    return sum(one.session.load for one in answer if one.status == "planned")


# --- the week made again ------------------------------------------------------------------


def test_a_week_not_begun_is_made_again_around_its_locked_session() -> None:
    # The long ride locked on Saturday. With the long ride kept, the bike gets no
    # long slot (`test_week_kept.KEPT_LONG_RIDE`): the key sessions as before, which
    # are the stored ones, untouched; Tuesday 60 min and Sunday 155 min, which the
    # target leaves, are added as the engine's, not locked; Tuesday's 105 and
    # Sunday's 110 are deleted. The load is 477.264 as before:
    # 82.276 + 76.794 + 164.46 + 215 / 60 x 42.9025.
    week = as_set(plain(), 4, locked=True)

    answer = apply(week, [RegenerateWeek()], regenerating(MONDAY))

    assert lines(answer) == [
        (1, "Mon", time(18, 0), SHORT, 70, "key", "engine", False, "planned"),
        (2, "Tue", time(6, 0), OUTDOORS, 105, "fill", "engine", False, "deleted"),
        (3, "Wed", time(18, 0), LONG, 65, "key", "engine", False, "planned"),
        (4, "Sat", time(8, 0), OUTDOORS, 230, "long", "manual", True, "planned"),
        (5, "Sun", time(8, 0), OUTDOORS, 110, "fill", "engine", False, "deleted"),
        (None, "Tue", time(6, 0), OUTDOORS, 60, "fill", "engine", False, "planned"),
        (None, "Sun", time(8, 0), OUTDOORS, 155, "fill", "engine", False, "planned"),
    ]
    assert isinstance(answer, tuple)
    # Every session kept or untouched is the one given, and the deleted ones differ
    # in their status alone.
    assert answer[:5] == (
        week[0],
        dataclasses.replace(week[1], status="deleted"),
        week[2],
        week[3],
        dataclasses.replace(week[4], status="deleted"),
    )
    assert [one.title for one in answer[5:]] == ["Endurance ride outdoors"] * 2
    assert standing_load(answer) == pytest.approx(477.264, abs=1e-3)


def _written_in_place_of(week: tuple[Held, ...], number: int, *, locked: bool) -> tuple[Held, ...]:
    """The week with the session numbered replaced by one the coach wrote at its slot: an
    hour outdoors at 70 to 80% of LTHR, standing for 55 to 65% of FTP (step C4)."""
    given = week[number - 1].session
    written = build(
        parse_session(
            {
                "day": given.day.isoformat(),
                "start": given.start.strftime("%H:%M"),
                "sport": "bike",
                "environment": "outdoor",
                "title": "Coach's steady hour",
                "purpose": "Steady riding the athlete asked for.",
                "steps": [
                    {
                        "kind": "work",
                        "seconds": 3_600,
                        "anchor": "lthr",
                        "range": [0.7, 0.8],
                        "power_equivalent": [0.55, 0.65],
                    }
                ],
            }
        ),
        snapshot=SNAPSHOT,
    )
    return tuple(
        dataclasses.replace(
            one, session=written, title="Coach's steady hour", origin="coach", locked=locked
        )
        if one.id == an_id(number)
        else one
        for one in week
    )


def test_a_written_session_not_locked_is_replaced_when_the_week_is_made_again() -> None:
    # Make again treats a session the coach wrote as an engine one (step C4): not
    # locked, it is replaced, so the week is the builder's own again, its Tuesday
    # ride added anew and the coach's session deleted, every field as it was.
    week = _written_in_place_of(plain(), 2, locked=False)

    answer = apply(week, [RegenerateWeek()], regenerating(MONDAY))

    assert isinstance(answer, tuple)
    assert answer[:5] == (
        week[0],
        dataclasses.replace(week[1], status="deleted"),
        week[2],
        week[3],
        week[4],
    )
    assert [one.session for one in answer[5:]] == [plain()[1].session]
    assert answer[5].origin == "engine"


def test_a_written_session_locked_is_kept_when_the_week_is_made_again() -> None:
    week = _written_in_place_of(plain(), 2, locked=True)

    answer = apply(week, [RegenerateWeek()], regenerating(MONDAY))

    assert isinstance(answer, tuple)
    assert answer[1] == week[1]
    assert all(one.session.written is None for one in answer[len(week) :])


def _monday_closed() -> WeekInputs:
    """The plain week's inputs with Monday's window gone: the builder plans nothing there."""
    given = inputs()
    return dataclasses.replace(given, windows={**given.windows, MONDAY: ()})


def test_a_session_trained_today_is_kept_when_the_week_is_made_again() -> None:
    # Pick 3a of step 8 of stage 4. Today the Monday, its short intervals already
    # trained (paired with an activity), and Monday's window gone since. Kept as
    # given, as a locked session is: standing, it is the builder's kept, so the week
    # built around it is the plain week again, and nothing changes. Without it trained,
    # the session is deleted (the test below).
    assert apply(
        plain(),
        [RegenerateWeek()],
        regenerating(MONDAY, _monday_closed(), trained=frozenset({an_id(1)})),
    ) == Refusal(at=0, case="changes_nothing")


def test_a_session_not_trained_is_replaced_where_its_day_has_no_window_left() -> None:
    # The same week, nothing trained: Monday's short intervals are not kept, the
    # builder cannot plan anything on Monday, so the stored session is deleted.
    week = plain()

    answer = apply(week, [RegenerateWeek()], regenerating(MONDAY, _monday_closed()))

    assert isinstance(answer, tuple)
    assert answer[0] == dataclasses.replace(week[0], status="deleted")
    assert all(one.session.day != MONDAY for one in answer[len(week) :])


def test_a_trained_session_of_a_day_gone_by_is_kept_as_every_session_there_is() -> None:
    # Today the Wednesday: Monday's session, trained, was kept already for its day.
    assert apply(
        plain(), [RegenerateWeek()], regenerating(WEDNESDAY, trained=frozenset({an_id(1)}))
    ) == Refusal(at=0, case="changes_nothing")


def test_the_same_week_made_again_twice_changes_nothing_the_second_time() -> None:
    week = as_set(plain(), 4, locked=True)
    first = with_ids(len(week), apply(week, [RegenerateWeek()], regenerating(MONDAY)))

    second = apply(first, [RegenerateWeek()], regenerating(MONDAY))

    assert second == Refusal(at=0, case="changes_nothing")


def test_a_week_under_way_made_again_as_it_was_changes_nothing() -> None:
    # Today the Wednesday: Monday's and Tuesday's sessions are kept, the days have no
    # window, and the week built around them is the plain week again.
    assert apply(plain(), [RegenerateWeek()], regenerating(WEDNESDAY)) == Refusal(
        at=0, case="changes_nothing"
    )


def test_a_skipped_session_of_a_day_gone_by_lowers_the_target_by_its_load() -> None:
    # Tuesday's ride skipped, today the Wednesday. Nothing of the days gone by is
    # made up: the target is 480 - 75.079 = 404.921. Kept and standing: Monday's
    # short intervals (82.276); the long intervals go back to Wednesday 18:00, 48 h
    # after them, the stored session untouched (76.794). Easy riding left:
    # 404.921 - 159.07 = 245.851, 5.73 h at 42.9025 an hour, a top of 340 min:
    # the long ride as long as W-LONG allows, 40% of 70 + 65 + 340 = 190 min, and
    # Sunday 150 min. 345 min would be 405.76, over the target. Nothing is added
    # before today, and Monday and Tuesday are as given.
    week = as_set(plain(), 2, status="skipped")

    answer = apply(week, [RegenerateWeek()], regenerating(WEDNESDAY))

    assert lines(answer) == [
        (1, "Mon", time(18, 0), SHORT, 70, "key", "engine", False, "planned"),
        (2, "Tue", time(6, 0), OUTDOORS, 105, "fill", "engine", False, "skipped"),
        (3, "Wed", time(18, 0), LONG, 65, "key", "engine", False, "planned"),
        (4, "Sat", time(8, 0), OUTDOORS, 230, "long", "engine", False, "deleted"),
        (5, "Sun", time(8, 0), OUTDOORS, 110, "fill", "engine", False, "deleted"),
        (None, "Sat", time(8, 0), OUTDOORS, 190, "long", "engine", False, "planned"),
        (None, "Sun", time(8, 0), OUTDOORS, 150, "fill", "engine", False, "planned"),
    ]
    assert isinstance(answer, tuple)
    assert answer[:3] == week[:3]
    assert standing_load(answer) == pytest.approx(402.184, abs=1e-3)


def test_a_skipped_session_from_today_on_stays_skipped_and_is_not_counted() -> None:
    # Sunday's ride skipped, today the Monday. It stays skipped, on record, and its
    # load is not counted. Nor is it brought back: Sunday's one window, 08:00 to
    # 11:00, which its time overlaps, is not handed to the builder. The key sessions
    # and the long ride stay as stored, untouched. The easy riding the target asks is
    # the plain week's, 445 min: the long ride's 230 and 215 more, now laid in
    # Tuesday's and Thursday's windows of 2 h each, the larger first and the earlier
    # day among equals: Tuesday 110 min and Thursday 105. Tuesday's 105 is deleted,
    # and the load is the plain week's, 159.07 + 445 / 60 x 42.9025 = 477.264.
    week = as_set(plain(), 5, status="skipped")

    answer = apply(week, [RegenerateWeek()], regenerating(MONDAY))

    assert lines(answer) == [
        (1, "Mon", time(18, 0), SHORT, 70, "key", "engine", False, "planned"),
        (2, "Tue", time(6, 0), OUTDOORS, 105, "fill", "engine", False, "deleted"),
        (3, "Wed", time(18, 0), LONG, 65, "key", "engine", False, "planned"),
        (4, "Sat", time(8, 0), OUTDOORS, 230, "long", "engine", False, "planned"),
        (5, "Sun", time(8, 0), OUTDOORS, 110, "fill", "engine", False, "skipped"),
        (None, "Tue", time(6, 0), OUTDOORS, 110, "fill", "engine", False, "planned"),
        (None, "Thu", time(6, 0), OUTDOORS, 105, "fill", "engine", False, "planned"),
    ]
    assert isinstance(answer, tuple)
    assert not any(one.session.day == SUNDAY for one in answer[len(week) :])
    assert standing_load(answer) == pytest.approx(477.264, abs=1e-3)


def test_a_deleted_session_is_kept_as_it_is() -> None:
    # Tuesday's ride deleted, today the Monday: it stays deleted, and the week is
    # built as with nothing locked, the plain week: Tuesday's ride is added again.
    week = as_set(plain(), 2, status="deleted")

    answer = apply(week, [RegenerateWeek()], regenerating(MONDAY))

    assert lines(answer) == [
        *lines(week),
        (None, "Tue", time(6, 0), OUTDOORS, 105, "fill", "engine", False, "planned"),
    ]


def test_a_brick_with_one_locked_leg_is_kept_whole() -> None:
    # A rider and runner with a ride then run brick on Sunday (`test_week_kept`): the
    # week the builder makes of it, below. The run leg locked by hand, today the
    # Monday: both legs are kept, the ride leg as given though not locked. The long
    # run of Wednesday deleted. Around the legs the week is built again as it was:
    # every session given is untouched, Saturday's ride still the long ride (the
    # kept ride leg is a second easy ride of the week), and the long run is added
    # again, a new session of the engine's.
    rebuild = sports_inputs(
        sports=BIKE_RUN,
        preferences=dataclasses.replace(SPORTS_WISHES, bricks=(("sun", "bike_run"),)),
    )
    stored = held_week(polarized(), rebuild)
    assert [(one.session.day, one.session.brick) for one in stored][-2:] == [
        (SUNDAY, 1),
        (SUNDAY, 2),
    ]
    week = as_set(as_set(stored, 7, locked=True), 2, status="deleted")

    answer = apply(
        week,
        [RegenerateWeek()],
        regenerating(MONDAY, rebuild, snapshot=PACES, sports=BIKE_RUN),
    )

    run_easy = "run_endurance_outdoor"
    assert lines(answer) == [
        (1, "Tue", time(6, 0), SHORT, 63, "key", "engine", False, "planned"),
        (2, "Wed", time(6, 0), run_easy, 60, "long", "engine", False, "deleted"),
        (3, "Thu", time(6, 0), "run_short_intervals", 53, "key", "engine", False, "planned"),
        (4, "Fri", time(6, 0), run_easy, 60, "fill", "engine", False, "planned"),
        (5, "Sat", time(8, 0), OUTDOORS, 125, "long", "engine", False, "planned"),
        (6, "Sun", time(8, 0), OUTDOORS, 125, "fill", "engine", False, "planned"),
        (7, "Sun", time(10, 5), run_easy, 30, "fill", "manual", True, "planned"),
        (None, "Wed", time(6, 0), run_easy, 60, "long", "engine", False, "planned"),
    ]
    assert isinstance(answer, tuple)
    assert answer[: len(week)] == week
    # With nothing deleted, the week built is the week stored.
    assert apply(
        as_set(stored, 7, locked=True),
        [RegenerateWeek()],
        regenerating(MONDAY, rebuild, snapshot=PACES, sports=BIKE_RUN),
    ) == Refusal(at=0, case="changes_nothing")


def test_a_week_with_no_day_left_is_not_made_again() -> None:
    assert apply(plain(), [RegenerateWeek()], regenerating(NEXT_MONDAY)) == Refusal(
        at=0, case="no_day_left"
    )
    # Its Sunday is still a day to plan.
    assert apply(plain(), [RegenerateWeek()], regenerating(SUNDAY)) == Refusal(
        at=0, case="changes_nothing"
    )


def test_a_week_the_builder_cannot_make_is_refused_in_the_builders_own_sentence() -> None:
    # No window in the whole week: no key session has one, as Generate says it.
    rebuild = dataclasses.replace(inputs(), windows={})

    answer = apply(plain(), [RegenerateWeek()], regenerating(MONDAY, rebuild))

    assert answer == Refusal(
        at=0,
        case="week_not_made",
        builder=WeekRefusal(
            case="no_window_for_a_key_session",
            sentence="No window of the week is long enough for a key session.",
            broken=(),
        ),
    )
    assert isinstance(answer, Refusal)
    assert sentence_of(answer) == "No window of the week is long enough for a key session"


def test_the_sentence_of_a_refusal_says_what_stood_in_the_builders_way() -> None:
    builder = WeekRefusal(
        case="no_week_passes",
        sentence="No week that the windows can hold passes the methodology's rules.",
        broken=("W-DIST", "W-SPACING"),
    )

    assert sentence_of(Refusal(at=0, case="week_not_made", builder=builder)) == (
        "No week that the windows can hold passes the methodology's rules. In the way: "
        "Share of planned time in each zone is within the methodology's min and max; "
        "Hours between key sessions at least the minimum"
    )
    # Without a builder's refusal, the case's own sentence.
    assert sentence_of(Refusal(at=0, case="week_not_made")) == (
        "No week can be made around the sessions kept"
    )
    assert sentence_of(Refusal(at=2, case="no_such_session")) == SENTENCES["no_such_session"]


def test_an_editing_without_its_rebuild_cannot_make_the_week_again() -> None:
    editing = dataclasses.replace(regenerating(MONDAY), rebuild=None)

    with pytest.raises(ValueError, match="rebuild"):
        apply(plain(), [RegenerateWeek()], editing)


# --- what stands alone ---------------------------------------------------------------------


def test_a_week_made_again_and_thresholds_applied_stand_alone_in_their_list() -> None:
    week = plain()
    editing = dataclasses.replace(regenerating(MONDAY), thresholds=SNAPSHOT)
    skip = SkipSession(an_id(5))

    def refused(commands: list[Command]) -> Refusal | tuple[Held, ...]:
        return apply(week, commands, editing)

    assert refused([skip, RegenerateWeek()]) == Refusal(at=1, case="regenerate_not_alone")
    assert refused([RegenerateWeek(), RegenerateWeek()]) == Refusal(
        at=0, case="regenerate_not_alone"
    )
    assert refused([skip, ApplyThreshold()]) == Refusal(at=1, case="apply_not_alone")
    assert refused([ApplyThreshold(), skip]) == Refusal(at=0, case="apply_not_alone")
    # In the order revert, regenerate, apply, `at` the first command of the kind.
    assert refused([ApplyThreshold(), RegenerateWeek(), RevertChange(CHANGE)]) == Refusal(
        at=2, case="revert_not_alone"
    )
    assert refused([ApplyThreshold(), skip, RegenerateWeek()]) == Refusal(
        at=2, case="regenerate_not_alone"
    )


def test_the_refusals_of_the_two_commands_are_in_their_place_and_words() -> None:
    order = list(SENTENCES)
    assert order[order.index("past_change") :] == [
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
    assert SENTENCES["regenerate_not_alone"] == "A week is made again in a change of its own"
    assert SENTENCES["no_day_left"] == "That week has no day left to plan"
    assert SENTENCES["week_not_made"] == "No week can be made around the sessions kept"
    assert SENTENCES["apply_not_alone"] == "Thresholds are applied in a change of their own"
    assert SENTENCES["thresholds_cannot_make"] == (
        "The thresholds in force cannot make a session of this week"
    )
    assert SENTENCES["thresholds_already"] == "This week is already on the thresholds in force"


# --- thresholds applied ---------------------------------------------------------------------

BEFORE = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=100.0)
AFTER = Snapshot(ftp=300.0, lthr=150.0, threshold_pace=240.0, css=90.0)


@pytest.fixture(scope="module")
def three(tmp_path_factory: pytest.TempPathFactory) -> LoadedMethodology:
    return load_file(write(tmp_path_factory.mktemp("three_sports"), three_sports()))


def key_of(methodology: LoadedMethodology, template_id: str) -> KeyTemplate:
    (found,) = [
        one for one in methodology.methodology.key_sessions.templates if one.id == template_id
    ]
    return found


def fill_of(methodology: LoadedMethodology, template_id: str) -> FillTemplate:
    (found,) = [
        one for one in methodology.methodology.fill_sessions.templates if one.id == template_id
    ]
    return found


def held(
    number: int,
    session: PlannedSession,
    *,
    origin: str = "engine",
    locked: bool = False,
    status: str = "planned",
) -> Held:
    return Held(
        id=an_id(number),
        session=session,
        title="A made-up title",
        origin=origin,  # type: ignore[arg-type]
        locked=locked,
        status=status,  # type: ignore[arg-type]
    )


@pytest.fixture(scope="module")
def sessions(three: LoadedMethodology) -> tuple[Held, ...]:
    """A week of the made-up file on `BEFORE`, today the Wednesday: an easy swim on Monday
    (gone by), the swim sets on Thursday, an easy ride on Friday changed by hand and
    locked, the run repeats on Saturday skipped and an easy ride on Sunday deleted."""
    six = time(6, 0)
    trainer = fill_of(three, "bike_made_up_easy_trainer")
    return (
        held(
            1,
            fill_session(
                fill_of(three, "swim_made_up_easy"), 1_800, day=MONDAY, start=six, snapshot=BEFORE
            ),
        ),
        held(
            2,
            key_session(
                key_of(three, "swim_made_up_sets"), None, day=THURSDAY, start=six, snapshot=BEFORE
            ),
        ),
        held(
            3,
            fill_session(trainer, 3_600, day=FRIDAY, start=six, snapshot=BEFORE),
            origin="manual",
            locked=True,
        ),
        held(
            4,
            key_session(
                key_of(three, "run_made_up_repeats"), 0, day=SATURDAY, start=six, snapshot=BEFORE
            ),
            status="skipped",
        ),
        held(
            5,
            fill_session(trainer, 3_600, day=SUNDAY, start=six, snapshot=BEFORE),
            status="deleted",
        ),
    )


def applying(three: LoadedMethodology, thresholds: Snapshot | None = AFTER) -> Editing:
    return Editing(
        week=WEEK,
        today=WEDNESDAY,
        methodology=three,
        phase="base",
        snapshot=BEFORE,
        sports=("bike", "run", "swim"),
        thresholds=thresholds,
    )


def test_thresholds_applied_set_every_standing_session_from_today_on(
    three: LoadedMethodology, sessions: tuple[Held, ...]
) -> None:
    answer = apply(sessions, [ApplyThreshold()], applying(three))

    assert isinstance(answer, tuple), answer
    # The swim sets at CSS 90: 400 m in 392 s, 200 m in 180 s; paces 96-100, 88-92,
    # 100-105 and 98-102 (`tests.planner.test_on_thresholds`), 1,532 s in all.
    warm = PlannedStep("warmup", 392, "css", (6, 10), None, (96, 100), metres=400)
    work = PlannedStep("work", 180, "css", (-2, 2), None, (88, 92), metres=200)
    rest = PlannedStep("recovery", 30, "css", (10, 15), None, (100, 105))
    cool = PlannedStep("cooldown", 300, "css", (8, 12), None, (98, 102))
    swim = answer[1].session
    assert swim == dataclasses.replace(
        sessions[1].session,
        steps=(warm, PlannedRepeat(count=4, steps=(work, rest)), cool),
        load=swim.load,
        snapshot=AFTER,
    )
    load = 1_532 / 3_600 * (66_300 / 41 / 1_532 * 90 / 100) ** 3 * 100
    assert swim.load == pytest.approx(load, rel=TOLERANCE)
    assert answer[1] == dataclasses.replace(sessions[1], session=swim)
    # The locked ride, at 300 W: (0.5, 0.7) is 150-210 W, its load as before; it
    # stays the athlete's and locked.
    ride = answer[2]
    step = PlannedStep("work", 3_600, "ftp", (0.5, 0.7), None, (150, 210))
    assert ride == dataclasses.replace(
        sessions[2], session=dataclasses.replace(sessions[2].session, steps=(step,), snapshot=AFTER)
    )
    # The swim of the Monday gone by, the skipped run and the deleted ride are not touched.
    assert (answer[0], answer[3], answer[4]) == (sessions[0], sessions[3], sessions[4])
    assert len(answer) == len(sessions)


def test_thresholds_applied_twice_are_already_in_force(
    three: LoadedMethodology, sessions: tuple[Held, ...]
) -> None:
    once = apply(sessions, [ApplyThreshold()], applying(three))
    assert isinstance(once, tuple)

    assert apply(once, [ApplyThreshold()], applying(three)) == Refusal(
        at=0, case="thresholds_already"
    )
    # The week's own thresholds are already in force.
    assert apply(sessions, [ApplyThreshold()], applying(three, BEFORE)) == Refusal(
        at=0, case="thresholds_already"
    )


def test_a_week_with_nothing_standing_from_today_on_is_already_on_them(
    three: LoadedMethodology, sessions: tuple[Held, ...]
) -> None:
    editing = dataclasses.replace(applying(three), today=NEXT_MONDAY)

    assert apply(sessions, [ApplyThreshold()], editing) == Refusal(at=0, case="thresholds_already")


def test_thresholds_that_cannot_make_a_session_are_refused(
    three: LoadedMethodology, sessions: tuple[Held, ...]
) -> None:
    # No CSS: the swim sets of Thursday cannot be set. The skipped run needs a
    # threshold pace, but a skipped session is not set.
    no_css = dataclasses.replace(AFTER, css=None, threshold_pace=None)

    assert apply(sessions, [ApplyThreshold()], applying(three, no_css)) == Refusal(
        at=0, case="thresholds_cannot_make"
    )


def test_an_editing_without_thresholds_cannot_apply_them(
    three: LoadedMethodology, sessions: tuple[Held, ...]
) -> None:
    with pytest.raises(ValueError, match="thresholds"):
        apply(sessions, [ApplyThreshold()], applying(three, None))


# --- reverted -------------------------------------------------------------------------------


def test_a_week_made_again_and_reverted_is_as_it_was() -> None:
    week = as_set(plain(), 4, locked=True)
    after = with_ids(len(week), apply(week, [RegenerateWeek()], regenerating(MONDAY)))
    change = change_of(week, after)
    # Tuesday's and Sunday's rides deleted, and the two rides added.
    assert [one.id for one in change.before] == [an_id(2), an_id(5)]
    assert [one.id for one in change.added] == [an_id(11), an_id(12)]

    reverted = apply(after, [RevertChange(CHANGE)], regenerating(MONDAY, changes={CHANGE: change}))

    assert isinstance(reverted, tuple), reverted
    assert reverted[: len(week)] == week
    assert reverted[len(week) :] == tuple(
        dataclasses.replace(one, status="deleted") for one in after[len(week) :]
    )


def test_thresholds_applied_and_reverted_are_as_they_were(
    three: LoadedMethodology, sessions: tuple[Held, ...]
) -> None:
    after = apply(sessions, [ApplyThreshold()], applying(three))
    assert isinstance(after, tuple)
    change = change_of(sessions, after)
    assert [one.id for one in change.before] == [an_id(2), an_id(3)]

    reverted = apply(
        after,
        [RevertChange(CHANGE)],
        dataclasses.replace(applying(three), changes={CHANGE: change}),
    )

    assert reverted == sessions


# --- the week's thresholds (R12) -------------------------------------------------------------


def with_snapshot(snapshot: Snapshot) -> Held:
    """A made-up easy ride of an hour on the snapshot's FTP, as a stored change holds it."""
    assert snapshot.ftp is not None
    ftp = snapshot.ftp
    step = PlannedStep("work", 3_600, "ftp", (0.5, 0.7), None, (round(ftp / 2), round(ftp * 0.7)))
    session = PlannedSession(
        day=THURSDAY,
        start=time(6, 0),
        sport="bike",
        environment="trainer",
        template_id="a_made_up_ride",
        level=None,
        key=False,
        reason="fill",
        category="low",
        steps=(step,),
        load=36.0,
        snapshot=snapshot,
    )
    return held(1, session)


PLAN = Snapshot(ftp=250.0, lthr=160.0)
FIRST = Snapshot(ftp=260.0, lthr=160.0)
SECOND = Snapshot(ftp=270.0, lthr=165.0)


def applied(number: int, snapshot: Snapshot) -> tuple[UUID, list[Command], Change]:
    return (
        an_id(number),
        [ApplyThreshold()],
        Change(before=(with_snapshot(PLAN),), after=(with_snapshot(snapshot),)),
    )


def a_revert(number: int, of: int) -> tuple[UUID, list[Command], Change]:
    return (
        an_id(number),
        [RevertChange(an_id(of))],
        Change(before=(with_snapshot(FIRST),), after=(with_snapshot(PLAN),)),
    )


def test_with_no_thresholds_applied_the_weeks_are_the_plans() -> None:
    skipped = (
        an_id(201),
        [SkipSession(an_id(1))],
        Change(before=(with_snapshot(PLAN),), after=(with_snapshot(PLAN),)),
    )

    assert week_thresholds(PLAN, []) == PLAN
    assert week_thresholds(PLAN, [skipped]) == PLAN


def test_thresholds_applied_are_the_weeks() -> None:
    assert week_thresholds(PLAN, [applied(201, FIRST)]) == FIRST


def test_thresholds_applied_and_reverted_leave_the_plans() -> None:
    assert week_thresholds(PLAN, [applied(201, FIRST), a_revert(202, 201)]) == PLAN


def test_a_revert_of_the_revert_brings_the_thresholds_applied_back() -> None:
    changes = [applied(201, FIRST), a_revert(202, 201), a_revert(203, 202)]

    assert week_thresholds(PLAN, changes) == FIRST


def test_of_thresholds_applied_twice_the_newest_are_the_weeks() -> None:
    assert week_thresholds(PLAN, [applied(201, FIRST), applied(202, SECOND)]) == SECOND
    # The newest reverted, the one before it.
    changes = [applied(201, FIRST), applied(202, SECOND), a_revert(203, 202)]
    assert week_thresholds(PLAN, changes) == FIRST


def test_whether_thresholds_were_applied_is_read_from_the_changes_alone() -> None:
    skipped = (
        an_id(201),
        [SkipSession(an_id(1))],
        Change(before=(with_snapshot(PLAN),), after=(with_snapshot(PLAN),)),
    )

    assert applied_thresholds([]) is None
    assert applied_thresholds([skipped]) is None
    assert applied_thresholds([applied(201, FIRST)]) == FIRST
    assert applied_thresholds([applied(201, FIRST), a_revert(202, 201)]) is None
    assert applied_thresholds([applied(201, FIRST), a_revert(202, 201), a_revert(203, 202)]) == (
        FIRST
    )
    changes = [applied(201, FIRST), applied(202, SECOND), a_revert(203, 202)]
    assert applied_thresholds(changes) == FIRST


def test_an_apply_that_stands_is_said_even_on_the_plans_own_values() -> None:
    # Said from the changes, never by comparing values: an apply whose thresholds are
    # the plan's is still an apply that stands.
    assert applied_thresholds([applied(201, PLAN)]) == PLAN


def test_an_apply_holding_no_session_is_a_fault_of_the_caller() -> None:
    empty = (an_id(201), [ApplyThreshold()], Change(before=(), after=()))

    with pytest.raises(ValueError, match="holds the sessions it set"):
        applied_thresholds([empty])


# --- the options ----------------------------------------------------------------------------


def test_the_options_say_whether_the_week_is_made_again() -> None:
    locked = as_set(plain(), 4, locked=True)

    assert options(locked, regenerating(MONDAY), {}).regenerates is True
    # The same week again: nothing would change.
    assert options(plain(), regenerating(WEDNESDAY), {}).regenerates is False
    # No day left, and no rebuild.
    assert options(locked, regenerating(NEXT_MONDAY), {}).regenerates is False
    no_rebuild = dataclasses.replace(regenerating(MONDAY), rebuild=None)
    assert options(locked, no_rebuild, {}).regenerates is False


def test_the_options_say_whether_thresholds_are_applied(
    three: LoadedMethodology, sessions: tuple[Held, ...]
) -> None:
    assert options(sessions, applying(three), {}).applies_thresholds is True
    assert options(sessions, applying(three, BEFORE), {}).applies_thresholds is False
    assert options(sessions, applying(three, None), {}).applies_thresholds is False
    # Neither is offered by default.
    assert options(sessions, applying(three), {}).regenerates is False


# --- what the constructors refuse ------------------------------------------------------------


def test_an_editing_refuses_a_rebuild_that_is_not_its_own_week(tmp_path: Path) -> None:
    good = regenerating(MONDAY)
    rebuild = inputs()
    other_file = load_file(write(tmp_path, three_sports()))
    with pytest.raises(ValueError, match="builder's inputs"):
        dataclasses.replace(good, rebuild="a week")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="methodology"):
        dataclasses.replace(good, rebuild=dataclasses.replace(rebuild, methodology=other_file))
    with pytest.raises(ValueError, match="phase"):
        dataclasses.replace(good, phase="base")
    with pytest.raises(ValueError, match="as itself"):
        dataclasses.replace(
            good, rebuild=dataclasses.replace(rebuild, week=_moved(rebuild, timedelta(days=7)))
        )
    with pytest.raises(ValueError, match="sports"):
        dataclasses.replace(good, sports=("bike", "run"))
    with pytest.raises(ValueError, match="thresholds"):
        dataclasses.replace(good, snapshot=PACES)
    with pytest.raises(ValueError, match="thresholds in force are a snapshot"):
        dataclasses.replace(good, thresholds={"ftp": 250.0})  # type: ignore[arg-type]


def _moved(given: WeekInputs, by: timedelta) -> OutlineWeek:
    return dataclasses.replace(given.week, week=calendar_week(given.week.week.first_day + by))


def test_an_editing_holds_neither_by_default() -> None:
    editing = Editing(
        week=WEEK,
        today=MONDAY,
        methodology=polarized(),
        phase="build",
        snapshot=SNAPSHOT,
        sports=("bike",),
    )

    assert (editing.rebuild, editing.thresholds) == (None, None)


def test_a_session_added_by_a_week_made_again_has_no_id_and_is_the_engines() -> None:
    one = plain()[0]

    assert dataclasses.replace(one, id=None).id is None
    with pytest.raises(ValueError, match="no id"):
        dataclasses.replace(one, id=None, locked=True)
    with pytest.raises(ValueError, match="no id"):
        dataclasses.replace(one, id=None, status="skipped")
