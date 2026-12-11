"""A week made again and thresholds applied, read and stored (`RegenerateWeek`,
`ApplyThreshold`; spec 12.1, step 14 of stage 3).

On the made-up week of `tests.editing.stored_week`, on the test database: the week of
Monday 18 to Sunday 24 January 2027, generated on Wednesday the 13th, of the bike alone
in the build phase of the shipped Polarized file, aiming at a load of 300 on its seven
days, with no limits and no preferences stored. Which sessions the week builder makes
is the builder's, held by its own tests and by the commands' (`test_regenerate.py`);
here what is held is what the store reads for it and what it writes of the commands'
answer, and every value expected of that is worked out by hand beside its test.
"""

import dataclasses
import math
from datetime import UTC, date, datetime, time
from fractions import Fraction
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete import thresholds
from app.athlete.preferences import DEFAULTS, save_preferences
from app.db.models import Athlete, Plan, Threshold
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.commands import (
    AddSession,
    ApplyThreshold,
    DeleteSession,
    Held,
    LockSession,
    RegenerateWeek,
    RevertChange,
    SkipSession,
    apply,
    sentence_of,
)
from app.editing.options import options
from app.editing.store import (
    CommandsRefused,
    WeekToEdit,
    read_week,
    week_thresholds_of,
)
from app.planner.brief import WeekBrief
from app.planner.model import EventDay, Snapshot
from tests.api.made_up_plans import store_planned
from tests.editing.stored_week import (
    MADE_AT,
    MONDAY,
    NOW,
    PARAMETERS,
    WEDNESDAY,
    StoredWeek,
    a_series_day,
    a_stored_week,
    an_athlete,
    polarized,
    sessions,
)
from tests.editing.test_store import (
    an_event,
    applied,
    athlete_of,
    changes,
    every_table,
    installed,
    preview_and_apply,
    previewed,
    published,
    row,
    what_was_published,
    xmins,
)
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

# Wednesday the 20th at 12:00 in São Paulo: the week under way, Monday and Tuesday gone by.
WEDNESDAY_NOON = datetime(2027, 1, 20, 15, 0, tzinfo=UTC)
# The Sunday before the week, the last day of the series some tests store.
SUNDAY_BEFORE = date(2027, 1, 17)
FIRST_OF_DECEMBER = date(2026, 12, 1)


@pytest.fixture
def week(engine: Engine) -> StoredWeek:
    return a_stored_week(engine)


def read(engine: Engine, week: StoredWeek, now: datetime = NOW) -> WeekToEdit:
    with Session(engine, expire_on_commit=False) as session:
        return read_week(
            session, athlete_of(session, week), installed(), shipped_threshold_tests(), now, MONDAY
        )


def every_row(engine: Engine) -> list[PlannedSessionRow]:
    """Every stored session, by day, start and id."""
    with Session(engine, expire_on_commit=False) as session:
        return list(
            session.scalars(
                select(PlannedSessionRow).order_by(
                    PlannedSessionRow.local_date,
                    PlannedSessionRow.start_time,
                    PlannedSessionRow.id,
                )
            )
        )


def added_rows(engine: Engine, week: StoredWeek) -> list[PlannedSessionRow]:
    return [one for one in every_row(engine) if one.id not in week.ids]


def shape(found: PlannedSessionRow | Held) -> tuple[Any, ...]:
    """What a session is, whatever holds it: day, start, template, length, reason."""
    if isinstance(found, Held):
        one = found.session
        return (one.day, one.start, one.template_id, one.seconds, one.reason)
    return (found.local_date, found.start_time, found.template_id, found.seconds, found.reason)


def confirmed(
    engine: Engine,
    week: StoredWeek,
    kind: thresholds.Kind,
    value: float,
    valid_from: date | None,
    now: datetime = NOW,
) -> None:
    """A value confirmed as the athlete confirms it, through `thresholds.confirm`."""
    with Session(engine) as session, session.begin():
        thresholds.confirm(
            session,
            session.get_one(Athlete, week.athlete_id),
            sport="bike",
            kind=kind,
            value=value,
            valid_from=valid_from,
            source="manual",
            now=now,
        )


def the_plans_thresholds(engine: Engine, week: StoredWeek) -> None:
    """The FTP of 250 W and the LTHR of 160 of the plan's snapshot, confirmed from the 1st
    of December: the thresholds in force are those the week was made with."""
    confirmed(engine, week, "ftp", 250.0, FIRST_OF_DECEMBER)
    confirmed(engine, week, "lthr", 160.0, FIRST_OF_DECEMBER)


def week_thresholds(engine: Engine) -> Snapshot:
    with Session(engine) as session:
        return week_thresholds_of(session, session.scalars(select(Plan)).one())


# --- what the store reads -------------------------------------------------------------------


def test_the_week_is_read_with_the_week_to_make_again_and_the_thresholds_in_force(
    engine: Engine, week: StoredWeek
) -> None:
    found = read(engine, week)

    editing = found.editing
    rebuild = editing.rebuild
    assert rebuild is not None
    # From the plan's generated week's row: the build week aiming at 300 on seven days.
    assert rebuild.week.week == editing.week
    assert (rebuild.week.phase, rebuild.week.kind, rebuild.week.set_by) == (
        "build",
        "build",
        "progression",
    )
    assert (rebuild.week.planned_days, rebuild.week.target_load) == (7, 300.0)
    assert rebuild.methodology is editing.methodology
    assert rebuild.sports == ("bike",)
    # The week's thresholds: with no change, the snapshot of the plan's copy.
    assert rebuild.snapshot == editing.snapshot == Snapshot(ftp=250.0, lthr=160.0)
    # The copy names no level and no brief; nothing is kept until the command keeps it.
    assert dict(rebuild.levels) == {}
    assert rebuild.brief is None
    assert rebuild.kept == ()
    # The copy names no split of the athlete's own.
    assert rebuild.shares is None
    # As stored now and as the week is judged: the windows, the limits, no fitness and
    # nothing before, and the preferences' defaults, none being stored.
    context = found.checked.context
    assert rebuild.windows == context.windows
    assert rebuild.limits == context.limits
    assert (rebuild.fitness_before, tuple(rebuild.before)) == (0.0, ())
    assert rebuild.preferences == DEFAULTS
    # No threshold is confirmed: the thresholds in force today hold none.
    assert editing.thresholds == Snapshot(ftp=None, lthr=None)


def test_the_thresholds_in_force_are_those_of_today_for_the_plans_sports(
    engine: Engine, week: StoredWeek
) -> None:
    the_plans_thresholds(engine, week)
    # An FTP of 260 from today, the 13th, and one of 270 from Friday the 22nd, written by
    # hand as the application stores no value from a day to come: today 260 holds.
    confirmed(engine, week, "ftp", 260.0, None)
    with Session(engine) as session, session.begin():
        session.add(
            Threshold(
                athlete_id=week.athlete_id,
                sport="bike",
                kind="ftp",
                value=270.0,
                source="manual",
                valid_from=date(2027, 1, 22),
                confirmed_at=NOW,
            )
        )

    assert read(engine, week).editing.thresholds == Snapshot(ftp=260.0, lthr=160.0)


def test_the_levels_and_the_brief_of_the_copy_are_read(engine: Engine) -> None:
    athlete_id = an_athlete(engine)
    ids = store_planned(
        engine,
        athlete_id,
        MONDAY,
        sessions(),
        polarized(),
        made_at=MADE_AT,
        parameters={
            **PARAMETERS,
            "levels": {"bike_short_intervals": 2},
            "brief": {
                "long": {"bike": 6000},
                "keys": [{"template": "bike_long_intervals", "level": 1}],
            },
            "brief_by": "athlete",
            "brief_why": None,
        },
    )

    rebuild = read(engine, StoredWeek(athlete_id, *ids)).editing.rebuild

    assert rebuild is not None
    assert dict(rebuild.levels) == {"bike_short_intervals": 2}
    # The copy's brief, its bricks set to those the week was asked: none, since the
    # copy names no brick (`bricks_asked` falls back to the preferences' none).
    assert rebuild.brief is not None
    assert rebuild.brief.long == {"bike": 6000}
    assert [(one.template, one.level) for one in rebuild.brief.keys or ()] == [
        ("bike_long_intervals", 1)
    ]
    assert rebuild.brief.bricks == ()
    assert (rebuild.brief.load, rebuild.brief.split, rebuild.brief.days) == (None, None, None)


def test_the_athletes_own_split_of_the_copy_binds_the_week_made_again(engine: Engine) -> None:
    # A copy of a plan of the bike and the run made with the athlete's own split of 70
    # and 30 percent (events, stage 3): the week is made again on 7/10 and 3/10, as
    # Generate made it, whatever the preferences hold now (a ruling of step 14 of
    # stage 3).
    athlete_id = an_athlete(engine)
    ids = store_planned(
        engine,
        athlete_id,
        MONDAY,
        sessions(),
        polarized(),
        made_at=MADE_AT,
        parameters={**PARAMETERS, "sports": ["bike", "run"], "split": {"bike": 70, "run": 30}},
    )

    rebuild = read(engine, StoredWeek(athlete_id, *ids)).editing.rebuild

    assert rebuild is not None
    assert rebuild.sports == ("bike", "run")
    assert dict(rebuild.shares or {}) == {"bike": Fraction(7, 10), "run": Fraction(3, 10)}
    assert rebuild.brief is None


@pytest.mark.parametrize(
    ("copy", "brick_in_preferences", "brief"),
    [
        # No brief, no brick asked and none in the preferences now: no brief.
        ({}, False, None),
        # No brief and no brick asked, the preferences now holding one: a brief that
        # asks no brick, so that the builder does not ask the preferences' (a ruling of
        # step 14 of stage 3).
        ({"bricks_asked": []}, True, WeekBrief(bricks=())),
        # No brief, the week asked Saturday's brick: a brief that asks it again.
        (
            {"bricks_asked": [["sat", "bike_run"]]},
            False,
            WeekBrief(bricks=(("sat", "bike_run"),)),
        ),
        # A brief whose bricks are set, the week asked them: the brief as stored.
        (
            {
                "brief": {"bricks": [["sat", "bike_run"]], "split": {"bike": 60, "run": 40}},
                "brief_by": "athlete",
                "brief_why": None,
                "bricks_asked": [["sat", "bike_run"]],
            },
            False,
            WeekBrief(split={"bike": 60, "run": 40}, bricks=(("sat", "bike_run"),)),
        ),
    ],
)
def test_the_bricks_of_the_week_made_again_are_those_the_week_was_asked(
    engine: Engine,
    copy: dict[str, Any],
    brick_in_preferences: bool,
    brief: WeekBrief | None,
) -> None:
    athlete_id = an_athlete(engine)
    if brick_in_preferences:
        with Session(engine) as session, session.begin():
            save_preferences(
                session,
                session.get_one(Athlete, athlete_id),
                dataclasses.replace(DEFAULTS, bricks=(("sat", "bike_run"),)),
            )
    ids = store_planned(
        engine,
        athlete_id,
        MONDAY,
        sessions(),
        polarized(),
        made_at=MADE_AT,
        parameters={**PARAMETERS, "sports": ["bike", "run"], **copy},
    )

    rebuild = read(engine, StoredWeek(athlete_id, *ids)).editing.rebuild

    assert rebuild is not None
    assert rebuild.sports == ("bike", "run")
    assert rebuild.brief == brief


# --- a week made again, stored ----------------------------------------------------------------


def test_a_week_with_a_locked_session_made_again_is_stored_as_the_commands_answer_it(
    engine: Engine, week: StoredWeek
) -> None:
    preview_and_apply(engine, week, [LockSession(session=week.long_ride)])
    # Two sessions published by hand: the locked long ride and Sunday's ride.
    published(engine, week.long_ride)
    published(engine, week.easy_outdoors)
    kept = {one: what_was_published(row(engine, one)) for one in week.ids}
    before = xmins(engine)
    answer = apply(read(engine, week).held, [RegenerateWeek()], read(engine, week).editing)
    assert isinstance(answer, tuple)

    found, change_id = preview_and_apply(engine, week, [RegenerateWeek()])

    # The locked long ride is kept: its row is not written at all.
    assert xmins(engine)[week.long_ride] == before[week.long_ride]
    long_ride = row(engine, week.long_ride)
    assert (long_ride.origin, long_ride.locked, long_ride.status) == ("engine", True, "planned")
    # Every other session stood and is replaced: deleted, its origin and lock as they were.
    for replaced in (
        week.long_intervals,
        week.easy_indoors,
        week.short_intervals,
        week.easy_outdoors,
    ):
        stored = row(engine, replaced)
        assert (stored.origin, stored.locked, stored.status) == ("engine", False, "deleted")
    # The five published columns of every row are as they were, to the byte.
    assert {key: what_was_published(row(engine, key)) for key in week.ids} == kept
    # The sessions added are those the commands answered, in their order, each a new row
    # of the plan's generated week, the engine's, not locked, standing, never published.
    added = added_rows(engine, week)
    assert [shape(one) for one in added] == [shape(one) for one in answer[len(week.ids) :]]
    assert len(added) >= 1
    week_id = row(engine, week.long_ride).plan_week_id
    for new in added:
        assert new.plan_week_id == week_id
        assert (new.origin, new.locked, new.status) == ("engine", False, "planned")
        assert what_was_published(new) == (None, None, None, None, None)
    # One change, of the one command, after the lock.
    (_, change) = changes(engine)
    assert change.id == change_id
    assert change.commands == [{"type": "regenerate_week"}]
    assert change.token == found.token
    # Touched: the four replaced sessions before; them deleted and the added after.
    assert len(change.before) == 4
    assert len(change.after) == 4 + len(added)


def test_the_same_week_made_again_twice_stores_one_change(engine: Engine, week: StoredWeek) -> None:
    found, first = preview_and_apply(engine, week, [RegenerateWeek()])
    rows = len(every_row(engine))

    again = applied(engine, week, [RegenerateWeek()], found.token)

    assert again == first
    assert len(changes(engine)) == 1
    assert len(every_row(engine)) == rows


def test_a_week_made_again_as_it_stands_changes_nothing(engine: Engine, week: StoredWeek) -> None:
    # Made again once, the week is the builder's; made again from the same inputs, the
    # builder makes every session as one that stands, so nothing changes (R3).
    preview_and_apply(engine, week, [RegenerateWeek()])

    with pytest.raises(CommandsRefused) as refused:
        previewed(engine, week, [RegenerateWeek()])

    assert refused.value.refusal.case == "changes_nothing"


def test_a_week_under_way_made_again_leaves_the_days_gone_by_untouched(
    engine: Engine, week: StoredWeek
) -> None:
    before = xmins(engine)

    preview_and_apply(engine, week, [RegenerateWeek()], now=WEDNESDAY_NOON)

    # Tuesday's long intervals, of a day gone by, are not written.
    assert xmins(engine)[week.long_intervals] == before[week.long_intervals]
    assert row(engine, week.long_intervals).status == "planned"
    # Nothing is added on Monday or Tuesday: the sessions added are from today on.
    added = added_rows(engine, week)
    assert added
    assert all(one.local_date >= WEDNESDAY for one in added)
    # Every session from today on stood and is replaced.
    for one in (week.easy_indoors, week.short_intervals, week.long_ride, week.easy_outdoors):
        assert row(engine, one).status == "deleted"


def test_the_rest_of_a_week_under_way_that_was_removed_is_made_again(
    engine: Engine, week: StoredWeek
) -> None:
    # "Remove this week" on Wednesday: every session from today on deleted, Tuesday's
    # kept (R81). The week cannot be generated again, but it can be made again.
    ahead = [week.easy_indoors, week.short_intervals, week.long_ride, week.easy_outdoors]
    preview_and_apply(
        engine, week, [DeleteSession(session=one) for one in ahead], now=WEDNESDAY_NOON
    )
    before = xmins(engine)

    preview_and_apply(engine, week, [RegenerateWeek()], now=WEDNESDAY_NOON)

    # The deleted rows and Tuesday's are kept as they are: not written.
    for one in week.ids:
        assert xmins(engine)[one] == before[one]
    added = added_rows(engine, week)
    assert added
    assert all(one.local_date >= WEDNESDAY for one in added)
    assert all(
        (one.origin, one.locked, one.status) == ("engine", False, "planned") for one in added
    )


def test_the_brief_of_the_plans_copy_binds_the_week_made_again(engine: Engine) -> None:
    # The week was made with a brief that asks a long ride of 6,000 s. The series gives a
    # fitness of 60 the day before the week, so the ramp lets the week carry its load.
    athlete_id = an_athlete(engine)
    ids = store_planned(
        engine,
        athlete_id,
        MONDAY,
        sessions(),
        polarized(),
        made_at=MADE_AT,
        parameters={
            **PARAMETERS,
            "brief": {"long": {"bike": 6000}},
            "brief_by": "athlete",
            "brief_why": None,
        },
    )
    week = StoredWeek(athlete_id, *ids)
    a_series_day(engine, athlete_id, SUNDAY_BEFORE, 60.0)

    preview_and_apply(engine, week, [RegenerateWeek()])

    # The one long ride added lasts the 6,000 s the brief asked.
    (long_ride,) = [one for one in added_rows(engine, week) if one.reason == "long"]
    assert long_ride.seconds == 6_000


# The copy of a week made with a load the athlete typed above the most (decided by the
# athlete on 2026-12-11): its brief's load, the week's 300, and `"load_as_typed"`.
TYPED = {
    **PARAMETERS,
    "brief": {"load": 300.0},
    "brief_by": "athlete",
    "brief_why": None,
    "load_as_typed": True,
}


def typed_week(engine: Engine, parameters: dict[str, Any]) -> StoredWeek:
    athlete_id = an_athlete(engine)
    ids = store_planned(
        engine, athlete_id, MONDAY, sessions(), polarized(), made_at=MADE_AT, parameters=parameters
    )
    return StoredWeek(athlete_id, *ids)


def standing_load(engine: Engine) -> float:
    return sum(one.planned_load for one in every_row(engine) if one.stands)


def test_whether_the_load_is_taken_as_typed_is_read_from_the_copy(engine: Engine) -> None:
    typed = typed_week(engine, dict(TYPED))
    rebuild = read(engine, typed).editing.rebuild
    assert rebuild is not None
    assert rebuild.load_as_typed


def test_a_copy_without_a_load_taken_as_typed_reads_as_none(
    engine: Engine, week: StoredWeek
) -> None:
    rebuild = read(engine, week).editing.rebuild
    assert rebuild is not None
    assert not rebuild.load_as_typed


@pytest.mark.parametrize("as_typed", [True, False])
def test_a_week_made_again_keeps_a_load_taken_as_typed_and_its_warning(
    engine: Engine, as_typed: bool
) -> None:
    # No series: a fitness of 0 before the week, whose ramp of 5 lets it carry about
    # 7 x 5 / c = 228 spread evenly, under the week's 300. Made again with the load
    # taken as typed, the week is built toward its 300 and W-RAMP stays a warning of
    # the change; with the same copy not taken as typed, W-RAMP holds the week.
    parameters = dict(TYPED)
    if not as_typed:
        del parameters["load_as_typed"]
    week = typed_week(engine, parameters)

    preview_and_apply(engine, week, [RegenerateWeek()])

    after = [one["invariant"] for one in changes(engine)[-1].violations]
    load = standing_load(engine)
    if as_typed:
        assert "W-RAMP" in after
        assert load > 7 * 5 / (1 - math.exp(-1 / 6))
    else:
        # The ramp is judged on the fitness stepped day by day, so the week may carry a
        # little more or less than an even week would: it is the rule that holds.
        assert "W-RAMP" not in after
        assert load < 300.0


def test_the_preferences_as_stored_now_are_read(engine: Engine, week: StoredWeek) -> None:
    # Wednesday made the rest day after the plan was made: the week made again holds no
    # session on Wednesday, the old one there being replaced and none added.
    a_series_day(engine, week.athlete_id, SUNDAY_BEFORE, 60.0)
    with Session(engine) as session, session.begin():
        save_preferences(
            session,
            session.get_one(Athlete, week.athlete_id),
            dataclasses.replace(DEFAULTS, rest_day="wed"),
        )

    preview_and_apply(engine, week, [RegenerateWeek()])

    added = added_rows(engine, week)
    assert added
    assert all(one.local_date != WEDNESDAY for one in added)
    assert row(engine, week.easy_indoors).status == "deleted"


def test_a_week_made_again_reverted_is_as_it_was_and_the_revert_reverted_is_made_again(
    engine: Engine, week: StoredWeek
) -> None:
    preview_and_apply(engine, week, [LockSession(session=week.long_ride)])
    held_before = read(engine, week).held
    _, made = preview_and_apply(engine, week, [RegenerateWeek()])
    held_made = read(engine, week).held
    added = [one.id for one in added_rows(engine, week)]

    _, revert = preview_and_apply(engine, week, [RevertChange(change=made)])

    # Every session given is back as it was, origin, lock and status included; each
    # session added is deleted. Sessions are read by day and start, so by their ids here.
    reverted = {one.id: one for one in read(engine, week).held}
    assert {one.id: reverted[one.id] for one in held_before} == {one.id: one for one in held_before}
    assert [reverted[one].status for one in added] == ["deleted"] * len(added)

    preview_and_apply(engine, week, [RevertChange(change=revert)])

    # The revert reverted: the week as it was made again.
    assert {one.id: one for one in read(engine, week).held} == {one.id: one for one in held_made}


# --- thresholds applied, stored ---------------------------------------------------------------


def test_thresholds_applied_set_every_standing_session_from_today_on_and_nothing_else(
    engine: Engine, week: StoredWeek
) -> None:
    the_plans_thresholds(engine, week)
    # An FTP of 260 confirmed on Wednesday the 20th, from that day.
    confirmed(engine, week, "ftp", 260.0, None, now=WEDNESDAY_NOON)
    preview_and_apply(engine, week, [SkipSession(session=week.easy_outdoors)], now=WEDNESDAY_NOON)
    published(engine, week.short_intervals)
    kept = what_was_published(row(engine, week.short_intervals))
    before = xmins(engine)

    found, _ = preview_and_apply(engine, week, [ApplyThreshold()], now=WEDNESDAY_NOON)

    assert found.read.editing.snapshot == Snapshot(ftp=250.0, lthr=160.0)
    assert found.read.editing.thresholds == Snapshot(ftp=260.0, lthr=160.0)
    new = {"ftp": 260.0, "lthr": 160.0}
    old = {"ftp": 250.0, "lthr": 160.0}
    # Wednesday's ride indoors, Thursday's intervals and Saturday's long ride stand from
    # today on: set on the FTP of 260, their origin and lock as they were.
    for one in (week.easy_indoors, week.short_intervals, week.long_ride):
        stored = row(engine, one)
        assert stored.snapshot == new
        assert (stored.origin, stored.locked, stored.status) == ("engine", False, "planned")
    # Wednesday's ride indoors, 3,600 s at 0.56 to 0.75 of an FTP of 260: 145.6 -> 146 W
    # and 195 W; its load does not follow the FTP's value.
    indoors = row(engine, week.easy_indoors)
    assert indoors.steps[0]["resolved"] == [146, 195]
    assert indoors.planned_load == pytest.approx(42.9025, abs=1e-9)
    # Tuesday's of a day gone by and Sunday's skipped ride are not written.
    for one in (week.long_intervals, week.easy_outdoors):
        assert xmins(engine)[one] == before[one]
        assert row(engine, one).snapshot == old
    # A published session keeps its five published columns.
    assert what_was_published(row(engine, week.short_intervals)) == kept
    # The week's thresholds are now those applied.
    assert week_thresholds(engine) == Snapshot(ftp=260.0, lthr=160.0)


def test_a_session_added_after_an_apply_takes_the_applied_thresholds_until_it_is_reverted(
    engine: Engine, week: StoredWeek
) -> None:
    the_plans_thresholds(engine, week)
    confirmed(engine, week, "ftp", 260.0, None)
    _, applied_change = preview_and_apply(engine, week, [ApplyThreshold()])
    add = AddSession(
        day=date(2027, 1, 22),
        start=time(17, 0),
        template="bike_endurance_trainer",
        level=None,
        seconds=1_800,
    )

    preview_and_apply(engine, week, [add])

    (first,) = added_rows(engine, week)
    assert first.snapshot == {"ftp": 260.0, "lthr": 160.0}

    preview_and_apply(engine, week, [RevertChange(change=applied_change)])

    assert week_thresholds(engine) == Snapshot(ftp=250.0, lthr=160.0)
    assert read(engine, week).editing.snapshot == Snapshot(ftp=250.0, lthr=160.0)
    preview_and_apply(engine, week, [dataclasses.replace(add, start=time(19, 0))])
    second = [one for one in added_rows(engine, week) if one.id != first.id]
    assert [one.snapshot for one in second] == [{"ftp": 250.0, "lthr": 160.0}]


def test_the_weeks_thresholds_of_a_plan_with_no_change_are_its_copys(
    engine: Engine, week: StoredWeek
) -> None:
    assert week_thresholds(engine) == Snapshot(ftp=250.0, lthr=160.0)


# --- a week made again with events near it (step 15 of stage 3, part 2) ---------------------

# The least of an easy ride of the build phase of the shipped Polarized file, its
# duration's min rounded up to 5 minutes: 45 minutes on the trainer, an hour outdoors.
LEAST = {"bike_endurance_trainer": 2_700, "bike_endurance_outdoor": 3_600}
LIGHTER = (WEDNESDAY, date(2027, 1, 21), date(2027, 1, 22))
SATURDAY = date(2027, 1, 23)


def test_an_event_added_after_the_plan_is_read_by_the_week_made_again(
    engine: Engine, week: StoredWeek
) -> None:
    # A B event on Saturday 23 January with three lighter days, stored after the plan
    # was made: the copy names no event, and the rebuild reads it as the week is judged
    # (ruling 19), its day closed in the windows it is built with.
    an_event(engine, week, SATURDAY, "B", light_days=3)

    found = read(engine, week)

    rebuild = found.editing.rebuild
    assert rebuild is not None
    assert rebuild.events == (EventDay(day=SATURDAY, priority="B", light_days=3),)
    assert rebuild.events == found.checked.context.events
    assert rebuild.windows[SATURDAY] == ()
    # The outline's week keeps its stored target.
    assert rebuild.week.target_load == 300.0


def test_a_week_with_a_b_event_made_again_holds_only_least_easy_sessions_on_its_lighter_days(
    engine: Engine, week: StoredWeek
) -> None:
    a_series_day(engine, week.athlete_id, SUNDAY_BEFORE, 60.0)
    an_event(engine, week, SATURDAY, "B", light_days=3)

    preview_and_apply(engine, week, [RegenerateWeek()])

    added = added_rows(engine, week)
    assert added
    # Nothing on the event's day, the day closed.
    assert all(one.local_date != SATURDAY for one in added)
    for one in added:
        if one.local_date in LIGHTER:
            # No key session and no leg of a brick on a lighter day, and an easy ride
            # there lasts exactly its template's least.
            assert one.reason != "key"
            assert one.brick_leg is None
            assert one.seconds == LEAST[str(one.template_id)]
    # The B event stands for one of the week's two key sessions at the most.
    assert sum(1 for one in added if one.reason == "key") <= 1
    # Every session that stood is replaced.
    assert all(row(engine, one).status == "deleted" for one in week.ids)


def test_a_locked_key_session_on_a_lighter_day_is_kept_by_the_week_made_again(
    engine: Engine, week: StoredWeek
) -> None:
    # Thursday's short intervals, locked, stand on a lighter day of the B event of
    # Saturday: the athlete's, so the rebuild is not refused and does not move them.
    # The week's most of two key sessions, less one for the event and one for the kept
    # key session, leaves none to add.
    a_series_day(engine, week.athlete_id, SUNDAY_BEFORE, 60.0)
    an_event(engine, week, SATURDAY, "B", light_days=3)
    preview_and_apply(engine, week, [LockSession(session=week.short_intervals)])
    before = xmins(engine)

    preview_and_apply(engine, week, [RegenerateWeek()])

    assert xmins(engine)[week.short_intervals] == before[week.short_intervals]
    kept = row(engine, week.short_intervals)
    assert (kept.local_date, kept.locked, kept.status) == (date(2027, 1, 21), True, "planned")
    added = added_rows(engine, week)
    assert added
    assert not [one for one in added if one.reason == "key"]
    assert all(one.local_date != SATURDAY for one in added)
    for one in added:
        if one.local_date in LIGHTER:
            assert one.seconds == LEAST[str(one.template_id)]


def test_a_week_whose_brief_asks_the_most_key_sessions_is_not_made_again_beside_a_c_event(
    engine: Engine,
) -> None:
    # The week was made with a brief that asks two key sessions, the most of a week of
    # the build phase of the shipped Polarized file (key_sessions.per_week, max 2). A C
    # event on Saturday 23 January is stored after the plan was made: it stands for one
    # of the week's key sessions, so the week may hold one at the most, and the brief's
    # two cannot pass. The brief binds the week made again and is not judged again
    # (step 14), and the builder gives up no key session the athlete's own brief asked:
    # the rebuild is refused with the builder's own sentence, nothing is written, and
    # the week is not offered to be made again (ruling 20 of the checker, 2026-12-09).
    athlete_id = an_athlete(engine)
    ids = store_planned(
        engine,
        athlete_id,
        MONDAY,
        sessions(),
        polarized(),
        made_at=MADE_AT,
        parameters={
            **PARAMETERS,
            "brief": {
                "keys": [
                    {"template": "bike_short_intervals", "level": None},
                    {"template": "bike_long_intervals", "level": None},
                ]
            },
            "brief_by": "athlete",
            "brief_why": None,
        },
    )
    week = StoredWeek(athlete_id, *ids)
    a_series_day(engine, athlete_id, SUNDAY_BEFORE, 60.0)
    # Without the event, the week is offered to be made again.
    found = read(engine, week)
    assert options(found.held, found.editing, found.checked.context.windows).regenerates
    an_event(engine, week, SATURDAY, "C")
    before = every_table(engine)

    with pytest.raises(CommandsRefused) as refused:
        previewed(engine, week, [RegenerateWeek()])

    refusal = refused.value.refusal
    assert refusal.builder is not None
    assert refusal.builder.case == "no_week_passes"
    # What stood in the way is the count of key sessions, W-KEYS, which the routes
    # name after the builder's sentence, its last full stop dropped (`sentence_of`).
    assert refusal.builder.broken == ("W-KEYS",)
    assert sentence_of(refusal) == (
        "No week that the windows can hold passes the methodology's rules. In the way:"
        " Number of key sessions within bounds, overall and per sport"
    )
    with pytest.raises(CommandsRefused):
        applied(engine, week, [RegenerateWeek()], "a made-up token")
    assert every_table(engine) == before
    found = read(engine, week)
    assert found.editing.rebuild is not None
    assert not options(found.held, found.editing, found.checked.context.windows).regenerates
