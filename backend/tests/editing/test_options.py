"""What an edit of a generated week may hold now (spec 12.1; step 12 of stage 3).

The made-up week of `tests.editing.test_commands`: the made-up file of three sports in
its base phase, from Monday 23 to Sunday 29 November 2026, today the Wednesday unless
a test says otherwise, with made-up thresholds. Every expected answer is written out by
hand from the sessions' flags and days and the templates' numbers.
"""

import dataclasses
from datetime import date, time, timedelta
from uuid import UUID

import pytest

from app.athlete.availability import Window
from app.editing.commands import Editing, Held
from app.editing.options import (
    SESSION_COMMANDS,
    DayOption,
    SessionCommand,
    SessionOption,
    TemplateOption,
    WeekOptions,
    lengths_of,
    options,
)
from app.methodology.loader import LoadedMethodology, load_file
from app.planner.model import Snapshot
from app.planner.sessions import key_session
from tests.editing.test_commands import (
    DELETED,
    DELETED_PAST,
    EASY_RIDE,
    FRIDAY,
    LOCKED,
    LONG_LEG,
    MONDAY,
    PAST,
    REPEATS,
    RUN_LEG,
    SATURDAY,
    SKIPPED,
    SKIPPED_PAST,
    SNAPSHOT,
    SUNDAY,
    THURSDAY,
    TODAY,
    TUESDAY,
    an_id,
    easy,
    fill_template,
    held,
    key_template,
)
from tests.editing.test_commands import (
    editing as editing_of,
)
from tests.methodology.documents import three_sports, write

DAYS = [MONDAY + timedelta(days=offset) for offset in range(7)]
EVENING = Window(start=time(17, 0), end=time(20, 0), sports=None)
MORNING = Window(start=time(6, 0), end=time(9, 0), sports=("run", "swim"))
WINDOWS = {DAYS[1]: (EVENING,), DAYS[5]: (MORNING, EVENING)}

# Each easy template's lengths, from its least to its most, five minutes apart: the
# indoor ride 45 min to 1 h 30, the outdoor ride 1 h to 3 h, the run 30 min to 1 h and
# the swim 20 min to 45 min, each already on a step of 300 s.
TRAINER = tuple(range(2_700, 5_401, 300))
OUTDOOR = tuple(range(3_600, 10_801, 300))
RUN = tuple(range(1_800, 3_601, 300))
SWIM = tuple(range(1_200, 2_701, 300))

ALL_BUT_LOCKS: tuple[SessionCommand, ...] = ("move_session", "swap_sessions", "replace_session")


@pytest.fixture(scope="module")
def three(tmp_path_factory: pytest.TempPathFactory) -> LoadedMethodology:
    return load_file(write(tmp_path_factory.mktemp("three_sports"), three_sports()))


def the_week(three: LoadedMethodology) -> tuple[Held, ...]:
    """The week of `tests.editing.test_commands`, written again here: its fixture is that
    module's own."""
    six = time(6, 0)
    trainer = "bike_made_up_easy_trainer"
    return (
        held(1, easy(three, trainer, 3_600, THURSDAY, time(18, 0)), "Made-up easy ride indoors"),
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
        held(4, easy(three, trainer, 3_600, SATURDAY, six), "Ride", status="skipped"),
        held(5, easy(three, trainer, 3_600, SUNDAY, time(18, 0)), "Ride", status="deleted"),
        held(
            6,
            easy(three, trainer, 7_200, SUNDAY, time(8, 0), long=True, brick=1),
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
        held(9, easy(three, "run_made_up_easy", 1_800, TUESDAY, six), "Run", status="skipped"),
        held(10, easy(three, "run_made_up_easy", 1_800, MONDAY, six), "Run", status="deleted"),
    )


@pytest.fixture(scope="module")
def week(three: LoadedMethodology) -> tuple[Held, ...]:
    return the_week(three)


def on(editing: Editing, today: date) -> Editing:
    return dataclasses.replace(editing, today=today)


def by_id(found: WeekOptions) -> dict[UUID, SessionOption]:
    return {one.id: one for one in found.sessions}


# --- the days -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("today", "opened"),
    [
        # A Monday: every day is open.
        (MONDAY, [True] * 7),
        # The Wednesday: Monday and Tuesday have passed, today is open.
        (TODAY, [False, False, True, True, True, True, True]),
        # The Monday after the week: every day has passed.
        (date(2026, 11, 30), [False] * 7),
    ],
)
def test_each_of_the_seven_days_is_open_from_today_on_with_its_windows(
    three: LoadedMethodology, week: tuple[Held, ...], today: date, opened: list[bool]
) -> None:
    found = options(week, on(editing_of(three), today), WINDOWS)

    assert found.days == tuple(
        DayOption(day=day, open=is_open, windows=WINDOWS.get(day, ()))
        for day, is_open in zip(DAYS, opened, strict=True)
    )


def test_after_the_week_nothing_is_taken_and_nothing_can_be_added(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    found = options(week, on(editing_of(three), date(2026, 11, 30)), {})

    assert all(one.takes == () for one in found.sessions)
    assert found.adds is False
    # The templates are listed still: what the plan can make does not hang on a day.
    assert len(found.templates) == 8


# --- the sessions -------------------------------------------------------------------------------


def test_each_listed_session_with_what_it_takes_on_the_wednesday(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    found = options(week, editing_of(three), {})

    # The deleted sessions are not listed; the others in the order given.
    assert [one.id for one in found.sessions] == [
        EASY_RIDE,
        REPEATS,
        PAST,
        SKIPPED,
        LONG_LEG,
        RUN_LEG,
        LOCKED,
        SKIPPED_PAST,
    ]
    assert DELETED not in by_id(found)
    assert DELETED_PAST not in by_id(found)
    assert found.sessions == (
        # Thursday's easy ride, the engine's and not locked.
        SessionOption(
            id=EASY_RIDE,
            takes=(
                *ALL_BUT_LOCKS,
                "resize_session",
                "skip_session",
                "delete_session",
                "lock_session",
            ),
            lengths=TRAINER,
            levels=None,
        ),
        # Friday's run repeats, a key session of a template with two levels.
        SessionOption(
            id=REPEATS,
            takes=(
                *ALL_BUT_LOCKS,
                "change_level",
                "skip_session",
                "delete_session",
                "lock_session",
            ),
            lengths=None,
            levels=2,
        ),
        # Monday's swim has passed: nothing, a delete neither.
        SessionOption(id=PAST, takes=(), lengths=None, levels=None),
        # Saturday's skipped ride: only a delete.
        SessionOption(id=SKIPPED, takes=("delete_session",), lengths=None, levels=None),
        # Sunday's long ride, first leg of a brick.
        SessionOption(
            id=LONG_LEG,
            takes=(
                *ALL_BUT_LOCKS,
                "resize_session",
                "skip_session",
                "delete_session",
                "lock_session",
            ),
            lengths=TRAINER,
            levels=None,
        ),
        # Sunday's easy run, the brick's second leg.
        SessionOption(
            id=RUN_LEG,
            takes=(
                *ALL_BUT_LOCKS,
                "resize_session",
                "skip_session",
                "delete_session",
                "lock_session",
            ),
            lengths=RUN,
            levels=None,
        ),
        # Saturday's run, changed by hand and locked: an unlock in place of a lock.
        SessionOption(
            id=LOCKED,
            takes=(
                *ALL_BUT_LOCKS,
                "resize_session",
                "skip_session",
                "delete_session",
                "unlock_session",
            ),
            lengths=RUN,
            levels=None,
        ),
        # Tuesday's skipped run has passed: nothing.
        SessionOption(id=SKIPPED_PAST, takes=(), lengths=None, levels=None),
    )
    assert found.adds is True


def test_a_session_of_today_is_taken_and_one_of_the_day_before_is_not(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    # On the Monday, Monday's swim takes everything an easy session takes.
    found = by_id(options(week, on(editing_of(three), MONDAY), {}))
    assert found[PAST].takes == (
        *ALL_BUT_LOCKS,
        "resize_session",
        "skip_session",
        "delete_session",
        "lock_session",
    )
    assert found[PAST].lengths == SWIM
    # On the Tuesday it has passed.
    assert (
        by_id(options(week, on(editing_of(three), MONDAY + timedelta(days=1)), {}))[PAST].takes
        == ()
    )


def test_the_last_session_that_can_change_has_no_swap(three: LoadedMethodology) -> None:
    ride = held(1, easy(three, "bike_made_up_easy_trainer", 3_600, THURSDAY, time(18, 0)), "Ride")
    skipped = held(
        4,
        easy(three, "bike_made_up_easy_trainer", 3_600, SATURDAY, time(6, 0)),
        "Ride",
        status="skipped",
    )
    past = held(3, easy(three, "swim_made_up_easy", 1_800, MONDAY, time(6, 0)), "Swim")

    found = by_id(options((ride, skipped, past), editing_of(three), {}))

    assert "swap_sessions" not in found[EASY_RIDE].takes
    assert found[EASY_RIDE].takes == (
        "move_session",
        "replace_session",
        "resize_session",
        "skip_session",
        "delete_session",
        "lock_session",
    )


def test_a_session_whose_template_left_the_phase_is_not_resized_or_set_to_a_level(
    three: LoadedMethodology,
) -> None:
    ride = easy(three, "bike_made_up_easy_trainer", 3_600, THURSDAY, time(18, 0))
    repeats = dataclasses.replace(the_week(three)[1].session, template_id="run_gone_repeats")
    gone = (
        held(1, dataclasses.replace(ride, template_id="bike_gone_easy"), "Ride"),
        held(2, repeats, "Repeats"),
    )

    found = by_id(options(gone, editing_of(three), {}))

    assert found[EASY_RIDE].takes == (
        *ALL_BUT_LOCKS,
        "skip_session",
        "delete_session",
        "lock_session",
    )
    assert found[EASY_RIDE].lengths is None
    assert found[REPEATS].takes == found[EASY_RIDE].takes
    assert found[REPEATS].levels is None


def test_a_key_template_without_levels_takes_no_change_of_level(
    three: LoadedMethodology,
) -> None:
    tempo = key_session(
        key_template(three, "bike_made_up_tempo"),
        None,
        day=THURSDAY,
        start=time(18, 0),
        snapshot=SNAPSHOT,
    )

    found = by_id(options((held(2, tempo, "Tempo"),), editing_of(three), {}))

    assert found[REPEATS].takes == (
        "move_session",
        "replace_session",
        "skip_session",
        "delete_session",
        "lock_session",
    )


def test_a_threshold_the_snapshot_lacks_takes_away_the_resize_and_the_level(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    # No threshold pace: the run's templates cannot be made.
    lacking = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=None, css=100.0)

    found = by_id(options(week, editing_of(three, snapshot=lacking), {}))

    assert found[REPEATS].takes == (
        *ALL_BUT_LOCKS,
        "skip_session",
        "delete_session",
        "lock_session",
    )
    assert found[REPEATS].levels is None
    assert "resize_session" not in found[RUN_LEG].takes
    assert "resize_session" not in found[LOCKED].takes
    # A ride still is.
    assert found[EASY_RIDE].lengths == TRAINER


def test_a_lock_for_a_session_not_locked_and_an_unlock_for_one_locked(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    found = by_id(options(week, editing_of(three), {}))

    assert (
        "lock_session" in found[EASY_RIDE].takes,
        "unlock_session" in found[EASY_RIDE].takes,
    ) == (
        True,
        False,
    )
    assert ("lock_session" in found[LOCKED].takes, "unlock_session" in found[LOCKED].takes) == (
        False,
        True,
    )


# --- the templates ------------------------------------------------------------------------------


def test_the_templates_of_a_plan_of_three_sports_keys_first_in_the_files_order(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    found = options(week, editing_of(three), {})

    assert found.templates == (
        TemplateOption(
            id="bike_made_up_intervals",
            name="Made-up intervals",
            sport="bike",
            key=True,
            levels=2,
            lengths=None,
        ),
        TemplateOption(
            id="bike_made_up_tempo",
            name="Made-up tempo",
            sport="bike",
            key=True,
            levels=None,
            lengths=None,
        ),
        TemplateOption(
            id="run_made_up_repeats",
            name="Made-up run repeats",
            sport="run",
            key=True,
            levels=2,
            lengths=None,
        ),
        TemplateOption(
            id="swim_made_up_sets",
            name="Made-up swim sets",
            sport="swim",
            key=True,
            levels=None,
            lengths=None,
        ),
        TemplateOption(
            id="bike_made_up_easy_trainer",
            name="Made-up easy ride indoors",
            sport="bike",
            key=False,
            levels=None,
            lengths=TRAINER,
        ),
        TemplateOption(
            id="bike_made_up_easy_outdoor",
            name="Made-up easy ride outdoors",
            sport="bike",
            key=False,
            levels=None,
            lengths=OUTDOOR,
        ),
        TemplateOption(
            id="run_made_up_easy",
            name="Made-up easy run",
            sport="run",
            key=False,
            levels=None,
            lengths=RUN,
        ),
        TemplateOption(
            id="swim_made_up_easy",
            name="Made-up easy swim",
            sport="swim",
            key=False,
            levels=None,
            lengths=SWIM,
        ),
    )


def test_the_templates_of_a_bike_plan_are_the_bikes_alone(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    found = options(week, editing_of(three, sports=("bike",)), {})

    assert [one.id for one in found.templates] == [
        "bike_made_up_intervals",
        "bike_made_up_tempo",
        "bike_made_up_easy_trainer",
        "bike_made_up_easy_outdoor",
    ]


def test_a_template_the_snapshot_cannot_make_is_not_offered(
    three: LoadedMethodology, week: tuple[Held, ...]
) -> None:
    # No CSS: neither swim template.
    lacking = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=None)

    found = options(week, editing_of(three, snapshot=lacking), {})

    assert "swim" not in {one.sport for one in found.templates}
    assert len(found.templates) == 6


def test_with_no_template_nothing_can_be_added(three: LoadedMethodology) -> None:
    # A plan of the swim alone with no CSS can make no template; today is open still.
    nothing = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=None)

    found = options((), editing_of(three, snapshot=nothing, sports=("swim",)), {})

    assert found.templates == ()
    assert found.days[2].open is True
    assert found.adds is False


def test_the_lengths_of_a_template_whose_bounds_are_not_on_a_step(
    three: LoadedMethodology,
) -> None:
    ride = fill_template(three, "bike_made_up_easy_trainer")
    # 1,000 s rounds up to 1,200 and 4,000 s down to 3,900.
    odd = ride.model_copy(
        update={"duration": ride.duration.model_copy(update={"min": 1_000, "max": 4_000})}
    )
    assert lengths_of(odd) == (1_200, 1_500, 1_800, 2_100, 2_400, 2_700, 3_000, 3_300, 3_600, 3_900)
    # No step between 1,000 s and 1,100 s.
    none = ride.model_copy(
        update={"duration": ride.duration.model_copy(update={"min": 1_000, "max": 1_100})}
    )
    assert lengths_of(none) == ()
    # Bounds on a step are kept: 45 min to 1 h 30.
    assert lengths_of(ride) == TRAINER


# --- what the constructors refuse ---------------------------------------------------------------


def test_a_day_option_refuses_what_cannot_be() -> None:
    good = DayOption(day=MONDAY, open=True, windows=(EVENING,))
    with pytest.raises(ValueError, match="a day is a date"):
        dataclasses.replace(good, day="2026-11-23")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="open or not"):
        dataclasses.replace(good, open=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="windows"):
        dataclasses.replace(good, windows=[EVENING])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="windows"):
        dataclasses.replace(good, windows=("17:00",))  # type: ignore[arg-type]


def test_a_session_option_refuses_what_cannot_be() -> None:
    good = SessionOption(
        id=an_id(1), takes=("resize_session", "change_level"), lengths=(300,), levels=2
    )
    with pytest.raises(ValueError, match="by its id"):
        dataclasses.replace(good, id=1)  # type: ignore[arg-type]
    for takes in (
        ("change_level", "resize_session"),
        ("resize_session", "resize_session", "change_level"),
        ("resize_session", "change_level", "add_session"),
        ["resize_session", "change_level"],
    ):
        with pytest.raises(ValueError, match="kinds of command"):
            dataclasses.replace(good, takes=takes)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="lengths exactly"):
        dataclasses.replace(good, lengths=None)
    with pytest.raises(ValueError, match="lengths exactly"):
        dataclasses.replace(good, takes=("change_level",))
    for lengths in ((0,), (300.0,), (True,), [300]):
        with pytest.raises(ValueError, match="lengths are whole"):
            dataclasses.replace(good, lengths=lengths)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="levels exactly"):
        dataclasses.replace(good, levels=None)
    with pytest.raises(ValueError, match="levels exactly"):
        dataclasses.replace(good, takes=("resize_session",))
    for levels in (0, 1.0, True):
        with pytest.raises(ValueError, match="number of levels"):
            dataclasses.replace(good, levels=levels)  # type: ignore[arg-type]


def test_a_template_option_refuses_what_cannot_be() -> None:
    key = TemplateOption(id="k", name="Key", sport="run", key=True, levels=2, lengths=None)
    easy_one = TemplateOption(id="e", name="Easy", sport="swim", key=False, levels=None, lengths=())
    with pytest.raises(ValueError, match="by its id"):
        dataclasses.replace(key, id="")
    with pytest.raises(ValueError, match="has a name"):
        dataclasses.replace(key, name=" ")
    with pytest.raises(ValueError, match="sport"):
        dataclasses.replace(key, sport="rowing")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="key or not"):
        dataclasses.replace(key, key=None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="follows its level"):
        dataclasses.replace(key, lengths=(300,))
    with pytest.raises(ValueError, match="easy template"):
        dataclasses.replace(easy_one, levels=2)
    with pytest.raises(ValueError, match="easy template"):
        dataclasses.replace(easy_one, lengths=None)
    # The benchmark ride has neither, and is known by its id (step B2).
    ride = TemplateOption(
        id="benchmark_ride", name="Ride", sport="bike", key=False, levels=None, lengths=None
    )
    with pytest.raises(ValueError, match="a benchmark has none"):
        dataclasses.replace(ride, lengths=(4_500,))
    with pytest.raises(ValueError, match="have no levels"):
        dataclasses.replace(ride, levels=1)
    with pytest.raises(ValueError, match="number of levels"):
        dataclasses.replace(key, levels=0)
    with pytest.raises(ValueError, match="lengths are whole"):
        dataclasses.replace(easy_one, lengths=(-300,))


def test_week_options_refuse_what_cannot_be() -> None:
    days = tuple(DayOption(day=day, open=True, windows=()) for day in DAYS)
    session = SessionOption(id=an_id(1), takes=(), lengths=None, levels=None)
    good = WeekOptions(days=days, sessions=(session,), templates=(), adds=False)
    with pytest.raises(ValueError, match="seven days"):
        dataclasses.replace(good, days=days[:6])
    with pytest.raises(ValueError, match="seven days"):
        dataclasses.replace(good, days=list(days))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="follow one another"):
        dataclasses.replace(good, days=(*days[:6], days[0]))
    with pytest.raises(ValueError, match="session options"):
        dataclasses.replace(good, sessions=(an_id(1),))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="listed once"):
        dataclasses.replace(good, sessions=(session, session))
    with pytest.raises(ValueError, match="template options"):
        dataclasses.replace(good, templates=("k",))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="added or not"):
        dataclasses.replace(good, adds=None)  # type: ignore[arg-type]


def test_a_listed_session_has_an_id(three: LoadedMethodology) -> None:
    added = Held(
        id=None,
        session=easy(three, "bike_made_up_easy_trainer", 3_600, SUNDAY, time(18, 0)),
        title="Ride",
        origin="manual",
        locked=True,
        status="planned",
    )
    with pytest.raises(ValueError, match="stored one"):
        options((added,), editing_of(three), {})


def test_the_kinds_are_the_commands_names_in_the_order_of_the_table() -> None:
    assert SESSION_COMMANDS == (
        "move_session",
        "swap_sessions",
        "replace_session",
        "resize_session",
        "change_level",
        "skip_session",
        "delete_session",
        "lock_session",
        "unlock_session",
    )
