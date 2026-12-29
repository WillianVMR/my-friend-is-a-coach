"""The weekly rules read from the tables (`app.adaptation.reads.adaptation`, spec 13.2;
step 5 of stage 4).

Every row is made up: the athlete, the plans, the sessions, the rides, their channels,
the loads and the FTP. The athlete is in São Paulo, three hours behind UTC. The week to be
made starts on Monday 18 January 2027, which is today; the three weeks before it are
generated, from Mondays 28 December, 4 January and 11 January.
"""

import itertools
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, event, update
from sqlalchemy.orm import Session

from app.adaptation.reads import adaptation
from app.adaptation.weekly import Adaptation, CssProposal, PaceProposal
from app.athlete.compute import MODEL_VERSION, POWER_CURVE, RUN_FLAT_CURVE
from app.athlete.week import week_of
from app.db.models import (
    Activity,
    ActivityCheckIn,
    ActivityCurve,
    ActivityLap,
    ActivityStream,
    Athlete,
    Plan,
    PlanWeek,
)
from app.ingestion.encoding import encode_samples
from app.methodology.loader import LoadedMethodology
from app.planner.store import levels_last_planned
from tests.api.made_up_plans import Made, edited, ftp_step, store_plan
from tests.planner import reference
from tests.planner.test_store import a_day, a_stored_week, a_threshold
from tests.planner.test_store_doubles import LAID, threshold

pytestmark = pytest.mark.db

WEEK = week_of(date(2027, 1, 18))
TODAY = WEEK.first_day
MONDAYS = (date(2026, 12, 28), date(2027, 1, 4), date(2027, 1, 11))
MADE_AT = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
POLARIZED = reference.polarized()
SHORT, LONG = "bike_short_intervals", "bike_long_intervals"

_numbers = itertools.count(1)


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(
            name="Made-up Athlete", intervals_athlete_id="i0001", timezone="America/Sao_Paulo"
        )
        session.add(athlete)
    return athlete


def key(day: date, *, level: int, at: str = "07:00", load: float = 50.0) -> Made:
    """A key ride of one work step of 600 s at 200 to 220 W (FTP 250, 0.8 to 0.88)."""
    return Made(
        day,
        time.fromisoformat(at),
        "A made-up key ride",
        load,
        ftp_step("work", 600, (0.8, 0.88), (200, 220)),
        reason="key",
        level=level,
    )


def fill(day: date) -> Made:
    return Made(
        day,
        time(18, 0),
        "A made-up easy ride",
        40.0,
        ftp_step("work", 3600, (0.56, 0.75), (140, 188)),
    )


def a_week(
    engine: Engine, athlete: Athlete, monday: date, *sessions: tuple[Made, str]
) -> list[uuid.UUID]:
    """The week of `monday` generated with `sessions`, each with its template."""
    ids = store_plan(engine, athlete.id, monday, [one for one, _ in sessions], made_at=MADE_AT)
    for session_id, (_, template_id) in zip(ids, sessions, strict=True):
        edited(engine, session_id, template_id=template_id)
    return ids


def ridden(
    engine: Engine,
    athlete: Athlete,
    day: date,
    *,
    seconds: int = 600,
    load: int = 50,
    power: float | None = None,
    fetched: bool = True,
    at: int = 7,
) -> uuid.UUID:
    """A ride on `day` at `at` o'clock on the athlete's clock; with `power`, its recording of
    one sample a second at that power."""
    with Session(engine, expire_on_commit=False) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            intervals_id=f"i{next(_numbers)}",
            sport="bike",
            type="VirtualRide",
            start_time=datetime.combine(day, time(at + 3, 0), tzinfo=UTC),
            local_date=day,
            moving_seconds=seconds,
            intervals_load=load,
            measured_power=True,
            streams_fetched_at=datetime(2027, 1, 17, tzinfo=UTC) if fetched else None,
            raw={},
        )
        session.add(activity)
        session.flush()
        if power is not None:
            for name, samples in (
                ("time", [float(one) for one in range(seconds)]),
                ("power", [power] * seconds),
            ):
                session.add(
                    ActivityStream(
                        activity_id=activity.id,
                        channel=name,
                        sample_count=seconds,
                        data=encode_samples(samples),
                    )
                )
    return activity.id


def read(
    engine: Engine, athlete: Athlete, methodology: LoadedMethodology = POLARIZED
) -> Adaptation:
    return counted(engine, athlete, methodology)[0]


def counted(
    engine: Engine, athlete: Athlete, methodology: LoadedMethodology = POLARIZED
) -> tuple[Adaptation, list[str]]:
    """The read, and the statements it sent: the athlete's row is read before."""
    with Session(engine) as session:
        found = session.get_one(Athlete, athlete.id)
        with statements(engine) as heard:
            answer = adaptation(session, found, WEEK, methodology, today=TODAY)
    return answer, heard


def last_planned(
    engine: Engine, athlete: Athlete, methodology: LoadedMethodology
) -> dict[str, int]:
    with Session(engine) as session:
        return levels_last_planned(session, athlete.id, WEEK, methodology)


@contextmanager
def statements(engine: Engine) -> Iterator[list[str]]:
    heard: list[str] = []

    def one_more(*args: Any) -> None:
        heard.append(args[2])

    event.listen(engine, "before_cursor_execute", one_more)
    try:
        yield heard
    finally:
        event.remove(engine, "before_cursor_execute", one_more)


def three_weeks(engine: Engine, athlete: Athlete) -> dict[str, list[uuid.UUID]]:
    """Three made-up weeks of two key templates, by template, oldest first:

    - the short intervals at level 1 each Tuesday: on 29 December done at 210 W, in its
      range; on 5 January done at 150 W, all of it below; on 12 January done at 210 W;
    - the long intervals at level 0 each Thursday: on 31 December missed; on 7 January
      ridden 30% longer, its recording not fetched yet (exceeded); on 14 January skipped,
      and beside it at noon a key ride the coach wrote, ridden.

    A fill ride each Saturday, ridden; the FTP of 250 W in force from 1 December, and two
    rides of November that hold a proposal of 266 W.
    """
    found: dict[str, list[uuid.UUID]] = {SHORT: [], LONG: []}
    for monday in MONDAYS:
        tuesday, thursday = monday + timedelta(days=1), monday + timedelta(days=3)
        saturday = monday + timedelta(days=5)
        sessions = [
            (key(tuesday, level=1), SHORT),
            (key(thursday, level=0), LONG),
            (fill(saturday), "easy_ride"),
        ]
        if monday == MONDAYS[2]:
            sessions.append((key(thursday, level=0, at="12:00"), "written"))
        ids = a_week(engine, athlete, monday, *sessions)
        found[SHORT].append(ids[0])
        found[LONG].append(ids[1])
        ridden(engine, athlete, saturday, seconds=3600, load=40)
    # The session the coach wrote has no template, and is ridden.
    edited(engine, ids[3], template_id=None, origin="coach", purpose="A made-up purpose.")
    ridden(engine, athlete, date(2027, 1, 14), at=12)
    edited(engine, found[LONG][2], status="skipped")
    ridden(engine, athlete, date(2026, 12, 29), power=210.0)
    ridden(engine, athlete, date(2027, 1, 5), power=150.0)
    ridden(engine, athlete, date(2027, 1, 12), power=210.0)
    ridden(engine, athlete, date(2027, 1, 7), seconds=780, load=65, fetched=False)
    with Session(engine) as session, session.begin():
        held = session.get_one(Athlete, athlete.id)
        a_threshold(session, held, "ftp", 250.0, date(2026, 12, 1))
        # The loads done: the week judged 200 + 160.
        for day, load in (
            (date(2026, 12, 29), 300.0),
            (date(2027, 1, 5), 280.0),
            (date(2027, 1, 12), 200.0),
            (date(2027, 1, 14), 160.0),
            (date(2027, 1, 17), 0.0),
        ):
            a_day(session, held, day, load)
    # Two rides of November: the best 20 minutes and the cross-check's efforts.
    for day, curve in (
        (date(2026, 11, 14), {1200: 280.0}),
        (date(2026, 11, 20), {300: 330.0, 600: 300.0}),
    ):
        with Session(engine) as session, session.begin():
            activity = Activity(
                athlete_id=athlete.id,
                intervals_id=f"i{next(_numbers)}",
                sport="bike",
                type="VirtualRide",
                start_time=datetime.combine(day, time(13, 0), tzinfo=UTC),
                local_date=day,
                streams_fetched_at=datetime(2026, 12, 1, tzinfo=UTC),
                model_version=MODEL_VERSION,
                raw={},
            )
            session.add(activity)
            session.flush()
            session.add(
                ActivityCurve(
                    activity_id=activity.id,
                    kind=POWER_CURVE,
                    durations=list(curve),
                    best_values=list(curve.values()),
                )
            )
    return found


def test_the_read_answers_the_rules_of_three_made_up_weeks(
    engine: Engine, athlete: Athlete
) -> None:
    sessions = three_weeks(engine, athlete)
    found, heard = counted(engine, athlete)

    # By template id.
    long, short = found.templates
    assert (short.template_id, short.level, short.counted, short.after, short.rule) == (
        SHORT,
        1,
        2,
        2,
        "advances",
    )
    assert [(one.id, one.outcome) for one in short.run] == list(
        zip(sessions[SHORT], ["done", "below_range", "done"], strict=True)
    )
    # The skipped session and the coach's are not in the run.
    assert (long.template_id, long.level, long.counted, long.after, long.rule) == (
        LONG,
        0,
        1,
        0,
        "holds",
    )
    assert [(one.id, one.outcome) for one in long.run] == list(
        zip(sessions[LONG][:2], ["missed", "exceeded"], strict=True)
    )
    assert found.last_planned == last_planned(engine, athlete, POLARIZED) == {SHORT: 1}
    assert found.levels() == {SHORT: 2}

    # The week judged: 200 + 160 done of a target of 300 is 120%: above.
    assert (found.load.week, found.load.target, found.load.done) == (
        week_of(MONDAYS[2]),
        300.0,
        360.0,
    )
    assert (found.load.verdict, found.basis.rule, found.basis.raise_held) == (
        "above",
        "raise_held",
        True,
    )
    # The four weeks before: 0, 300, 280 and 360; the heaviest is the week judged.
    assert (found.basis.reference_load, found.basis.reference_monday) == (360.0, MONDAYS[2])

    # 280 * 19 / 20 = 266 against 250 in force, supported by a critical power of 270.
    assert found.proposal is not None
    assert (found.proposal.value, found.proposal.in_force) == (266, 250.0)

    assert all(one.lstrip().upper().startswith("SELECT") for one in heard)
    assert len(heard) == QUERIES


# The statements of the read of three weeks, counted on the test database:
# - 21 for what `reference_load` takes, as Generate reads it (`reference_inputs`): the loads
#   done 1; the planned loads 13 (the newest plans 1, their warnings 2, the outside edits 1,
#   and 3 for each of the three weeks generated); the weeks set in a brief 7 (for each of
#   the four weeks looked back on, its newest plan 1, and its stored week 1 when it has one);
# - the series' last day 1; the target of the week judged 2;
# - the key sessions `levels_last_planned` reads 2;
# - the matching of the runs 3; the rows of the sessions measured 1, their activities 1,
#   the answers of how they went 1, and the channels of each of the three whose recording
#   is fetched 3;
# - the FTP proposal 3, as the route reads it;
# - the run's threshold pace proposal 3 (the pace in force 1, the runs' curves 1, the runs
#   waiting 1) and the swim's CSS proposal 4 (the CSS in force 1, the laps 1, the swims 1,
#   the swims waiting 1), as the route reads them (step A6 of stage 5).
QUERIES = 45


def test_a_week_not_generated_has_no_target_and_no_run_costs_no_matching(
    engine: Engine, athlete: Athlete
) -> None:
    found, heard = counted(engine, athlete)
    assert (found.load.target, found.load.unjudged, found.load.verdict) == (
        None,
        "not_generated",
        None,
    )
    assert (found.templates, found.levels(), found.proposal) == ((), {}, None)
    # No run and no swim: neither the run's nor the swim's proposal (no fit) is named.
    assert (found.run_proposal, found.swim_proposal) == (None, None)
    assert found.basis.rule == "load_not_judged"
    assert len(heard) == NO_RUN_QUERIES


# With nothing generated: what `reference_load` takes 6 (the loads done 1, the planned loads
# 1, the four weeks looked back on 4), the series' last day 1, the newest plan of the week
# judged 1, the key sessions 1, the FTP proposal 3, the run's pace proposal 3 and the swim's
# CSS proposal 4. No run: no matching, no channel.
NO_RUN_QUERIES = 19


# --- how the athlete rated the effort (pick 8 of the check-in) -------------------------------


def said(
    engine: Engine,
    activity_id: uuid.UUID,
    effort: int | None,
    *,
    at: datetime = datetime(2027, 1, 17, 12, 0, tzinfo=UTC),
) -> None:
    with Session(engine) as session, session.begin():
        session.add(
            ActivityCheckIn(activity_id=activity_id, effort=effort, feel="weak", answered_at=at)
        )


def two_intervals(engine: Engine, athlete: Athlete) -> list[uuid.UUID]:
    """The short intervals at level 1 on two Tuesdays, each ridden as planned; the rides."""
    rides = []
    for monday in MONDAYS[1:]:
        tuesday = monday + timedelta(days=1)
        a_week(engine, athlete, monday, (key(tuesday, level=1), SHORT))
        rides.append(ridden(engine, athlete, tuesday, power=210.0))
    return rides


@pytest.mark.parametrize(
    ("effort", "outcome", "after"),
    [(10, "rated_hard", 1), (9, "rated_hard", 1), (8, "done", 2), (None, "done", 2)],
)
def test_the_effort_of_the_ride_that_carried_a_session_out_is_read(
    engine: Engine, athlete: Athlete, effort: int | None, outcome: str, after: int
) -> None:
    _, second = two_intervals(engine, athlete)
    said(engine, second, effort)

    (short,) = read(engine, athlete).templates

    assert [one.outcome for one in short.run] == ["done", outcome]
    assert (short.after, read(engine, athlete).levels()) == (after, {SHORT: after})


def test_an_answer_given_on_a_copy_set_aside_is_the_workouts(
    engine: Engine, athlete: Athlete
) -> None:
    first, second = two_intervals(engine, athlete)
    copies = [ridden(engine, athlete, date(2027, 1, 12)) for _ in range(2)]
    group = uuid.uuid7()
    with Session(engine) as session, session.begin():
        session.get_one(Activity, second).dedup_group_id = group
        for one in copies:
            copy = session.get_one(Activity, one)
            copy.dedup_group_id, copy.is_canonical = group, False
    said(engine, copies[0], 9)
    # An older answer on another copy, and one on a ride of another day.
    said(engine, copies[1], 3, at=datetime(2027, 1, 16, 12, 0, tzinfo=UTC))
    said(engine, first, 8)

    (short,) = read(engine, athlete).templates
    assert [one.outcome for one in short.run] == ["done", "rated_hard"]

    # The recording that counts holds its own before any copy's.
    said(engine, second, 5)
    (short,) = read(engine, athlete).templates
    assert [one.outcome for one in short.run] == ["done", "done"]


def took(engine: Engine, activity_id: uuid.UUID) -> None:
    """A row of what was taken alone, with no word on how it went."""
    with Session(engine) as session, session.begin():
        session.add(
            ActivityCheckIn(
                activity_id=activity_id,
                carbs_g=80,
                gut=9,
                answered_at=datetime(2027, 1, 18, 12, 0, tzinfo=UTC),
            )
        )


def test_what_was_taken_alone_changes_nothing_of_the_rules(
    engine: Engine, athlete: Athlete
) -> None:
    _, second = two_intervals(engine, athlete)
    before = read(engine, athlete)

    took(engine, second)

    assert read(engine, athlete) == before
    (short,) = before.templates
    assert ([one.outcome for one in short.run], short.after) == (["done", "done"], 2)


def test_what_was_taken_alone_hides_no_effort_given_on_a_copy(
    engine: Engine, athlete: Athlete
) -> None:
    _, second = two_intervals(engine, athlete)
    rated, another = (ridden(engine, athlete, date(2027, 1, 12)) for _ in range(2))
    group = uuid.uuid7()
    with Session(engine) as session, session.begin():
        session.get_one(Activity, second).dedup_group_id = group
        for one in (rated, another):
            copy = session.get_one(Activity, one)
            copy.dedup_group_id, copy.is_canonical = group, False
    said(engine, rated, 9)
    before = read(engine, athlete)

    # On another copy, logged later than the effort, and then on the one that counts.
    for one in (another, second):
        took(engine, one)
        assert read(engine, athlete) == before
    (short,) = before.templates
    assert [one.outcome for one in short.run] == ["done", "rated_hard"]


def test_no_answer_is_read_when_no_session_is_measured(engine: Engine, athlete: Athlete) -> None:
    # One missed, one done in part, rated 10: neither counts whatever was said of it.
    a_week(
        engine,
        athlete,
        MONDAYS[2],
        (key(date(2027, 1, 12), level=1), SHORT),
        (key(date(2027, 1, 14), level=1), LONG),
    )
    said(engine, ridden(engine, athlete, date(2027, 1, 14), seconds=300, load=25), 10)

    found, heard = counted(engine, athlete)

    assert [one.run[0].outcome for one in found.templates] == ["partial", "missed"]
    assert not [one for one in heard if "activity_check_in" in one]


def test_with_no_advance_the_levels_are_those_last_planned(
    engine: Engine, athlete: Athlete
) -> None:
    # Level 2 of the short intervals and 1 of the long, each planned once and missed.
    a_week(
        engine,
        athlete,
        MONDAYS[2],
        (key(date(2027, 1, 12), level=2), SHORT),
        (key(date(2027, 1, 14), level=1), LONG),
    )
    found = read(engine, athlete)
    assert [one.rule for one in found.templates] == ["holds", "holds"]
    assert found.levels() == last_planned(engine, athlete, POLARIZED) == {SHORT: 2, LONG: 1}


def test_a_double_day_is_left_out_on_a_file_with_the_block(
    engine: Engine, athlete: Athlete
) -> None:
    # The 8-minute template at level 2 on Tuesdays 5 and 12 January; Thursday 14 January a
    # double day of the 8-minute and the 12-minute at level 0, left out.
    with Session(engine) as session, session.begin():
        held = session.get_one(Athlete, athlete.id)
        a_stored_week(
            session,
            held,
            MONDAYS[1],
            [threshold(date(2027, 1, 5), time(6, 0), "bike_threshold_8min", 2)],
            made_at=MADE_AT,
        )
        a_stored_week(
            session,
            held,
            MONDAYS[2],
            [
                threshold(date(2027, 1, 12), time(6, 0), "bike_threshold_8min", 2),
                threshold(date(2027, 1, 14), time(6, 0), "bike_threshold_8min", 0),
                threshold(date(2027, 1, 14), time(17, 30), "bike_threshold_12min", 0),
            ],
            made_at=MADE_AT,
        )
    found = read(engine, athlete, LAID)
    (eight,) = found.templates
    assert (eight.template_id, eight.level, [one.day for one in eight.run]) == (
        "bike_threshold_8min",
        2,
        [date(2027, 1, 5), date(2027, 1, 12)],
    )
    assert [one.outcome for one in eight.run] == ["missed", "missed"]
    assert found.levels() == last_planned(engine, athlete, LAID) == {"bike_threshold_8min": 2}


def test_the_target_is_the_newest_plans_stored_target(engine: Engine, athlete: Athlete) -> None:
    a_week(engine, athlete, MONDAYS[2], (fill(date(2027, 1, 16)), "easy_ride"))
    store_plan(
        engine,
        athlete.id,
        MONDAYS[2],
        [fill(date(2027, 1, 16))],
        made_at=MADE_AT + timedelta(hours=1),
    )
    with Session(engine) as session, session.begin():
        session.execute(
            update(PlanWeek)
            .where(PlanWeek.plan_id == Plan.id, Plan.made_at == MADE_AT + timedelta(hours=1))
            .values(target_load=0.0)
        )
    found = read(engine, athlete)
    assert (found.load.target, found.load.unjudged) == (0.0, "no_target")


# --- the run's and the swim's proposals (step A6 of stage 5) -------------------------------

# The durations the run's fit reads (`app.athlete.critical_speed.FIT_SECONDS`).
_FIT_SECONDS = (180, 240, 300, 360, 420, 480, 600, 720, 900, 1200, 1500, 1800)


def a_run(engine: Engine, athlete: Athlete, day: date) -> None:
    """An outdoor run on `day` whose flat-equivalent best distances lie on 4 m/s and 200 m
    exactly: 1000 / 4 = 250 s per km."""
    with Session(engine) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            intervals_id=f"i{next(_numbers)}",
            sport="run",
            type="Run",
            start_time=datetime.combine(day, time(13, 0), tzinfo=UTC),
            local_date=day,
            indoor=False,
            streams_fetched_at=datetime(2027, 1, 17, tzinfo=UTC),
            model_version=MODEL_VERSION,
            raw={},
        )
        session.add(activity)
        session.flush()
        session.add(
            ActivityCurve(
                activity_id=activity.id,
                kind=RUN_FLAT_CURVE,
                durations=list(_FIT_SECONDS),
                best_values=[4.0 * one + 200.0 for one in _FIT_SECONDS],
            )
        )


def a_swim(engine: Engine, athlete: Athlete, day: date) -> None:
    """A pool swim of 25 m on `day`, a 400 m in 360 s and a 200 m in 171 s:
    (360 - 171) / 2 = 94.5 s per 100 m."""
    with Session(engine) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            intervals_id=f"i{next(_numbers)}",
            sport="swim",
            type="Swim",
            start_time=datetime.combine(day, time(10, 0), tzinfo=UTC),
            local_date=day,
            pool_length_m=25.0,
            laps_fetched_at=datetime(2027, 1, 17, tzinfo=UTC),
            raw={},
        )
        session.add(activity)
        session.flush()
        for position, (kind, distance, moving) in enumerate(
            [("work", 400.0, 360.0), ("recovery", None, 30.0), ("work", 200.0, 171.0)]
        ):
            session.add(
                ActivityLap(
                    activity_id=activity.id,
                    position=position,
                    kind=kind,
                    distance_m=distance,
                    moving_seconds=moving,
                    elapsed_seconds=moving,
                )
            )


def in_force(engine: Engine, athlete: Athlete, sport: str, kind: str, value: float) -> None:
    with Session(engine) as session, session.begin():
        a_threshold(
            session,
            session.get_one(Athlete, athlete.id),
            kind,
            value,
            date(2026, 11, 1),
            sport=sport,
        )


@pytest.mark.parametrize(
    ("held", "named"),
    [
        # None in force: a candidate, not named (pick A of the athlete, 2026-12-21).
        (None, None),
        # 250 against 256: more than 2% faster, the proposal stands.
        (256, PaceProposal(value=250, in_force=256)),
        # 250 against 255: within 2%, in line; against 245, slower.
        (255, None),
        (245, None),
    ],
)
def test_the_runs_threshold_pace_proposal_is_named_only_when_faster_than_the_one_in_force(
    engine: Engine, athlete: Athlete, held: int | None, named: PaceProposal | None
) -> None:
    if held is not None:
        in_force(engine, athlete, "run", "threshold_pace", held)
    a_run(engine, athlete, date(2027, 1, 10))

    found = read(engine, athlete)

    assert found.run_proposal == named
    assert (found.proposal, found.swim_proposal) == (None, None)


@pytest.mark.parametrize(
    ("held", "named"),
    [
        (None, None),
        # 94.5 against 97: 2.6% faster, the proposal stands.
        (97.0, CssProposal(value=94.5, in_force=97.0)),
        # 94.5 against 96: 1.6% faster, in line; against 92, slower.
        (96.0, None),
        (92.0, None),
    ],
)
def test_the_swims_css_proposal_is_named_only_when_faster_than_the_one_in_force(
    engine: Engine, athlete: Athlete, held: float | None, named: CssProposal | None
) -> None:
    if held is not None:
        in_force(engine, athlete, "swim", "css", held)
    a_swim(engine, athlete, date(2027, 1, 10))

    found = read(engine, athlete)

    assert found.swim_proposal == named
    assert (found.proposal, found.run_proposal) == (None, None)


def test_the_run_and_swim_proposals_stand_together(engine: Engine, athlete: Athlete) -> None:
    # Both stand together, read on the read's `today` as the bike's is.
    in_force(engine, athlete, "run", "threshold_pace", 256)
    in_force(engine, athlete, "swim", "css", 97.0)
    a_run(engine, athlete, date(2027, 1, 10))
    a_swim(engine, athlete, date(2027, 1, 10))

    found = read(engine, athlete)

    assert found.run_proposal == PaceProposal(value=250, in_force=256)
    assert found.swim_proposal == CssProposal(value=94.5, in_force=97.0)
