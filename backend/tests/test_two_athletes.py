"""Below the routes, work is for the athlete it is handed and leaves any other alone (step D1).

Two athletes: the owner's, whose key the environment's is, and a second one. Each test
gives both something to do, does it for one, and looks at the other. Everything is made up.
"""

import io
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.adaptation.store import Nothing, write_report
from app.api.activities import NOT_FOUND
from app.api.plan import NO_SUCH_SESSION
from app.athlete import climbs_check, css_check, ftp_check, grade_check, speed_check
from app.athlete.activity_load import rebuild_activity_loads
from app.athlete.check import (
    count_load_sources,
    day_comparisons,
    grade_adjusted_comparisons,
    heart_rate_comparisons,
    hr_weighting_set,
    paced_comparisons,
    ride_comparisons,
)
from app.athlete.check import run_check as run_athlete_check
from app.athlete.compute import (
    MODEL_VERSION,
    ModelAlreadyRunning,
    ModelResult,
    compute_missing,
    count_to_compute,
)
from app.athlete.daily import DailyResult, count_days, rebuild_daily_load
from app.auth.accounts import owner_athlete
from app.chat.tool import ToolContext, ToolRefusal
from app.chat.tools.activity import ActivityArguments, get_activity
from app.chat.tools.athlete_state import get_athlete_state
from app.chat.tools.common import NoArguments
from app.chat.tools.load_history import LoadHistoryArguments, get_load_history
from app.chat.tools.planned_session import SessionArguments, get_planned_session
from app.chat.tools.week import WeekArguments, get_week
from app.db.locks import wait_for_lock
from app.db.models import Account, Activity, Athlete, DailyLoad, SyncState, Threshold
from app.db.models import PlannedSession as PlannedSessionRow
from app.ingestion import laps, streams
from app.ingestion.dedup import count_duplicates
from app.ingestion.intervals import IntervalsClient
from app.ingestion.laps import LapsAlreadyRunning, LapsResult, fetch_missing_laps
from app.ingestion.streams import StreamsAlreadyRunning, StreamsResult, fetch_missing_streams
from app.ingestion.sync import (
    AnotherAthletesKey,
    SyncAlreadyRunning,
    SyncResult,
    run_backfill,
    run_sync,
)
from app.publishing.check import Checked, check
from app.publishing.publish import publish
from app.publishing.runs import PublishAlreadyRunning
from tests.accounts import SECOND, TwoAccounts, an_athlete, second_athlete, whose
from tests.api.made_up_plans import store_plan
from tests.api.test_publish import easy
from tests.athlete.test_check import add_ride
from tests.athlete.test_climbs_check import store_rides as store_climbing_rides
from tests.athlete.test_css_check import store_swims
from tests.athlete.test_grade_check import store_runs as store_graded_runs
from tests.athlete.test_speed_check import store_runs as store_paced_runs
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY, FakeIntervals
from tests.ingestion.fake_calendar import FakeCalendar
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)
OWNERS_PROFILE = payloads.ATHLETE
THEIR_PROFILE = {**payloads.ATHLETE, "id": "i0002", "name": "Second Test Athlete"}


@dataclass(frozen=True)
class Two:
    owner: uuid.UUID
    second: uuid.UUID


@pytest.fixture
def pair(engine: Engine) -> Two:
    owner = an_athlete(engine, "Test Athlete")
    ids = Two(owner=owner, second=second_athlete(engine, owner))
    with Session(engine) as session, session.begin():
        session.get_one(Athlete, ids.owner).intervals_athlete_id = OWNERS_PROFILE["id"]
        session.get_one(Athlete, ids.second).intervals_athlete_id = THEIR_PROFILE["id"]
    return ids


@pytest.fixture
def server() -> FakeIntervals:
    return FakeIntervals()


@pytest.fixture
def client(server: FakeIntervals) -> IntervalsClient:
    return IntervalsClient(
        API_KEY, transport=httpx2.MockTransport(server.handle), sleep=server.sleep
    )


def an_activity(engine: Engine, athlete_id: uuid.UUID, name: str, **values: Any) -> uuid.UUID:
    made: dict[str, Any] = {
        "sport": "bike",
        "type": "VirtualRide",
        "start_time": datetime(2026, 11, 21, 10, 0, tzinfo=UTC),
        "local_date": date(2026, 11, 21),
        "raw": {},
        **values,
    }
    with Session(engine) as session, session.begin():
        activity = Activity(athlete_id=athlete_id, intervals_id=name, **made)
        session.add(activity)
        session.flush()
        return activity.id


def named(engine: Engine, name: str) -> Activity:
    with Session(engine) as session:
        return session.scalars(select(Activity).where(Activity.intervals_id == name)).one()


@contextmanager
def running(engine: Engine, work: str, athlete_id: uuid.UUID) -> Iterator[None]:
    """That work runs for the athlete for the length of the block."""
    with engine.connect() as other:
        wait_for_lock(other, work, athlete_id)
        yield


# --- the owner's athlete ------------------------------------------------------------------


def test_what_has_no_session_finds_the_owners_athlete_among_two(engine: Engine, pair: Two) -> None:
    with Session(engine) as session:
        found = owner_athlete(session)
        assert found is not None
        assert found.id == pair.owner


def test_the_owners_athlete_is_the_only_one_before_the_accounts_came_in(engine: Engine) -> None:
    with Session(engine) as session:
        assert owner_athlete(session) is None
    only = an_athlete(engine, "Test Athlete")
    with Session(engine) as session:
        found = owner_athlete(session)
        assert found is not None
        assert found.id == only
    an_athlete(engine, "Another Test Athlete")
    # Of two, and with no account to say, neither is taken for the owner's.
    with Session(engine) as session:
        assert owner_athlete(session) is None


# --- the sync ------------------------------------------------------------------------------


def test_a_sync_writes_its_own_athletes_data_alone(
    engine: Engine, pair: Two, client: IntervalsClient, server: FakeIntervals
) -> None:
    # In the window and missing from the reply: gone if it were the owner's.
    an_activity(engine, pair.second, "i900001")
    server.reply(OWNERS_PROFILE)
    server.reply([payloads.TRAINER_RIDE])
    server.reply([payloads.WELLNESS_DAY])

    done = run_sync(engine, client, pair.owner, now=NOW)

    assert done.athlete_id == pair.owner
    assert done.result == SyncResult(activities_created=1, wellness_created=1)
    assert named(engine, "i100001").athlete_id == pair.owner
    assert named(engine, "i900001").deleted_at is None
    with Session(engine) as session:
        assert session.scalars(select(SyncState.athlete_id)).all() == [pair.owner]


def test_a_failed_sync_is_remembered_for_its_own_athlete(
    engine: Engine, pair: Two, client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply({"error": "nope"}, status=401)

    with pytest.raises(Exception, match="athlete"):
        run_sync(engine, client, pair.second, now=NOW)

    with Session(engine) as session:
        assert session.scalars(select(SyncState.athlete_id)).all() == [pair.second]


def test_another_athletes_sync_that_runs_is_not_in_the_way(
    engine: Engine, pair: Two, client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(OWNERS_PROFILE)
    server.reply([])
    server.reply([])

    with running(engine, "intervals-sync", pair.second):
        run_sync(engine, client, pair.owner, now=NOW)
        with pytest.raises(SyncAlreadyRunning):
            run_backfill(engine, client, pair.second, now=NOW)


@pytest.mark.parametrize("handed", ["the second", "none"])
def test_a_key_of_another_athlete_writes_nothing(
    engine: Engine, pair: Two, client: IntervalsClient, server: FakeIntervals, handed: str
) -> None:
    server.reply(OWNERS_PROFILE)
    athlete_id: uuid.UUID | None = pair.second
    with Session(engine) as session, session.begin():
        account = session.scalars(select(Account).where(Account.name == SECOND)).one()
        account_id = account.id
        if handed == "none":
            # As before the second account's first sync.
            athlete_id = account.athlete_id = None

    with pytest.raises(AnotherAthletesKey):
        run_sync(engine, client, athlete_id, now=NOW, account_id=account_id)

    # The profile alone was read: no activity was asked for.
    assert len(server.requests) == 1
    with Session(engine) as session:
        assert len(session.scalars(select(Athlete)).all()) == 2
        assert session.get_one(Athlete, pair.second).name == "Second Test Athlete"
        errors = session.scalars(select(SyncState.last_error)).all()
    assert errors == ([AnotherAthletesKey.sentence] if handed == "the second" else [])


def test_a_key_of_nobody_stored_does_not_make_a_second_athlete_for_one_handed(
    engine: Engine, pair: Two, client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply({**payloads.ATHLETE, "id": "i0003"})

    with pytest.raises(AnotherAthletesKey):
        run_sync(engine, client, pair.owner, now=NOW)

    with Session(engine) as session:
        assert len(session.scalars(select(Athlete)).all()) == 2


def test_an_athlete_stored_without_an_intervals_id_takes_the_profiles(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    athlete_id = an_athlete(engine, "Test Athlete")
    server.reply(OWNERS_PROFILE)
    server.reply([])
    server.reply([])

    assert run_sync(engine, client, athlete_id, now=NOW).athlete_id == athlete_id

    with Session(engine) as session:
        assert session.scalars(select(Athlete)).one().intervals_athlete_id == "i0001"


# --- the passes and the counts --------------------------------------------------------------


def test_streams_are_fetched_and_counted_for_one_athlete(
    engine: Engine, pair: Two, client: IntervalsClient, server: FakeIntervals
) -> None:
    an_activity(engine, pair.owner, "i100001")
    # The newer of the two, so a pass over everybody's would take it first.
    later = datetime(2026, 11, 22, 10, 0, tzinfo=UTC)
    an_activity(engine, pair.second, "i900001", start_time=later)
    an_activity(engine, pair.second, "i900002", streams_error="HTTP 404")
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    with running(engine, "intervals-streams", pair.second):
        done = fetch_missing_streams(engine, client, pair.owner, now=NOW)
        with pytest.raises(StreamsAlreadyRunning):
            fetch_missing_streams(engine, client, pair.second, now=NOW)

    assert done == StreamsResult(fetched=1, failed=0, pending=0)
    assert named(engine, "i900001").streams_fetched_at is None
    with Session(engine) as session:
        assert (
            streams.count_pending(session, pair.owner),
            streams.count_refused(session, pair.owner),
        ) == (0, 0)
        assert (
            streams.count_pending(session, pair.second),
            streams.count_refused(session, pair.second),
        ) == (1, 1)


def test_laps_are_fetched_and_counted_for_one_athlete(
    engine: Engine, pair: Two, client: IntervalsClient, server: FakeIntervals
) -> None:
    swim = {"sport": "swim", "type": "Swim"}
    an_activity(engine, pair.owner, "i700001", **swim)
    later = datetime(2026, 11, 22, 10, 0, tzinfo=UTC)
    an_activity(engine, pair.second, "i900001", start_time=later, **swim)
    an_activity(engine, pair.second, "i900002", laps_error="HTTP 404", **swim)
    server.reply({"id": "i700001", "icu_intervals": []})

    with running(engine, "intervals-laps", pair.second):
        done = fetch_missing_laps(engine, client, pair.owner, now=NOW)
        with pytest.raises(LapsAlreadyRunning):
            fetch_missing_laps(engine, client, pair.second, now=NOW)

    assert done == LapsResult(fetched=1, failed=0, pending=0)
    assert named(engine, "i900001").laps_fetched_at is None
    with Session(engine) as session:
        assert (
            laps.count_pending(session, pair.owner),
            laps.count_refused(session, pair.owner),
        ) == (
            0,
            0,
        )
        assert (
            laps.count_pending(session, pair.second),
            laps.count_refused(session, pair.second),
        ) == (1, 1)


def test_numbers_are_computed_and_counted_for_one_athlete(engine: Engine, pair: Two) -> None:
    an_activity(engine, pair.owner, "i100001", streams_fetched_at=NOW)
    an_activity(engine, pair.second, "i900001", streams_fetched_at=NOW)

    with running(engine, "athlete-model", pair.second):
        assert compute_missing(engine, pair.owner) == ModelResult(computed=1, pending=0)
        with pytest.raises(ModelAlreadyRunning):
            compute_missing(engine, pair.second)

    assert named(engine, "i100001").model_version == MODEL_VERSION
    assert named(engine, "i900001").model_version is None
    with Session(engine) as session:
        assert count_to_compute(session, pair.owner) == 0
        assert count_to_compute(session, pair.second) == 1


def test_copies_are_counted_for_one_athlete(engine: Engine, pair: Two) -> None:
    group = uuid.uuid7()
    an_activity(engine, pair.second, "i900001", dedup_group_id=group)
    an_activity(engine, pair.second, "i900002", dedup_group_id=group, is_canonical=False)

    with Session(engine) as session:
        assert count_duplicates(session, pair.owner) == 0
        assert count_duplicates(session, pair.second) == 1


# --- the rebuilds ----------------------------------------------------------------------------


def test_loads_are_rebuilt_for_one_athlete_and_wait_for_no_other(engine: Engine, pair: Two) -> None:
    ride = {
        "measured_power": True,
        "normalized_watts": 200.0,
        "moving_seconds": 3600,
        "intervals_ftp": 250,
        "model_version": MODEL_VERSION,
    }
    an_activity(engine, pair.owner, "i100001", **ride)
    an_activity(engine, pair.second, "i900001", **ride)

    with running(engine, "athlete-activity-load", pair.second):
        assert rebuild_activity_loads(engine, pair.owner) == 1

    # 1 h x (200 / 250)^2 x 100
    assert named(engine, "i100001").load == pytest.approx(64)
    assert named(engine, "i900001").load is None


@pytest.mark.parametrize("wait", [False, True])
def test_the_series_is_rebuilt_for_one_athlete_whoever_else_rebuilds(
    engine: Engine, pair: Two, wait: bool
) -> None:
    an_activity(engine, pair.owner, "i100001", intervals_load=50)
    an_activity(engine, pair.second, "i900001", intervals_load=90)

    with running(engine, "athlete-daily", pair.second):
        done = rebuild_daily_load(engine, pair.owner, now=NOW, wait=wait)
        assert rebuild_daily_load(engine, pair.second, now=NOW) == DailyResult()

    assert done.days == 2
    with Session(engine) as session:
        assert set(session.scalars(select(DailyLoad.athlete_id))) == {pair.owner}
        assert (count_days(session, pair.owner), count_days(session, pair.second)) == (2, 0)


# --- before there is an athlete ----------------------------------------------------------


def test_with_no_athlete_there_is_nothing_to_do(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    assert whose(engine) is None
    assert fetch_missing_streams(engine, client, None, now=NOW) == StreamsResult()
    assert fetch_missing_laps(engine, client, None, now=NOW) == LapsResult()
    assert compute_missing(engine, None) == ModelResult()
    assert rebuild_activity_loads(engine, None) == 0
    assert rebuild_daily_load(engine, None, now=NOW) == DailyResult()
    assert server.requests == []


# --- publishing ------------------------------------------------------------------------------


def planned(engine: Engine, athlete_id: uuid.UUID, title: str) -> uuid.UUID:
    """A ride planned the day after NOW, in the week of Monday 23 November."""
    (session_id,) = store_plan(
        engine,
        athlete_id,
        date(2026, 11, 23),
        [easy(date(2026, 11, 23), time(18, 0), 45, title)],
        made_at=NOW,
    )
    return session_id


def test_a_publish_and_its_check_send_and_read_one_athletes_sessions(
    engine: Engine, pair: Two
) -> None:
    calendar = FakeCalendar()

    @contextmanager
    def connect() -> Iterator[IntervalsClient]:
        client = calendar.connect(allow_writes=True)
        try:
            yield client
        finally:
            client.close()

    ours = planned(engine, pair.owner, "Made-up ride")
    theirs = planned(engine, pair.second, "Another made-up ride")

    with running(engine, "intervals-publish", pair.second):
        assert publish(engine, connect, pair.owner, now=NOW).created == 1
        assert check(engine, connect, pair.owner, now=NOW) == Checked(looked=True, sessions=1)
        with pytest.raises(PublishAlreadyRunning):
            publish(engine, connect, pair.second, now=NOW)
        with pytest.raises(PublishAlreadyRunning):
            check(engine, connect, pair.second, now=NOW)

    assert [event["external_id"] for event in calendar.events] == [str(ours)]
    with Session(engine) as session:
        assert session.get_one(PlannedSessionRow, theirs).published_at is None
    # Nothing of the second's was published, so there is nothing of theirs to look at.
    assert check(engine, connect, pair.second, now=NOW) == Checked()
    assert calendar.violations == []


# --- the weekly report -----------------------------------------------------------------------


def test_a_weekly_report_is_of_the_athlete_handed(engine: Engine, pair: Two) -> None:
    planned(engine, pair.owner, "Made-up ride")

    with Session(engine) as session, session.begin():
        assert write_report(session, None, {}, NOW) == Nothing("no_athlete")
        second = session.get_one(Athlete, pair.second)
        assert write_report(session, second, {}, NOW) == Nothing("no_methodology")


# --- the commands and the comparisons --------------------------------------------------------


@pytest.mark.parametrize(
    ("store", "run"),
    [
        (store_swims, css_check.run_check),
        (store_graded_runs, grade_check.run_check),
        (store_paced_runs, speed_check.run_check),
        (store_climbing_rides, climbs_check.run_check),
    ],
    ids=["css", "grade", "speed", "climbs"],
)
def test_a_measuring_command_measures_the_owners_athlete(
    engine: Engine, store: Callable[[Engine], None], run: Callable[..., Any]
) -> None:
    store(engine)
    owner = whose(engine)
    assert owner is not None
    alone, among_others = io.StringIO(), io.StringIO()
    run(engine, out=alone)

    second_athlete(engine, owner)
    store(engine)  # the same again, for a new athlete
    run(engine, out=among_others)

    assert among_others.getvalue() == alone.getvalue()


def rides_of(engine: Engine, athlete_id: uuid.UUID, *names: str) -> None:
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, athlete_id)
        for name in names:
            add_ride(session, athlete, name, curve={1200: 250.0}, indoor=True)


def test_the_ftp_check_measures_the_owners_athlete(engine: Engine, pair: Two) -> None:
    rides_of(engine, pair.owner, "i100001")
    rides_of(engine, pair.second, "i900001", "i900002")
    out = io.StringIO()

    ftp_check.run_measure(engine, today=date(2026, 11, 22), out=out)

    assert "Rides with a power curve: 1\n" in out.getvalue()


def test_the_comparisons_are_of_one_athlete(engine: Engine, pair: Two) -> None:
    rides_of(engine, pair.second, "i900001", "i900002")
    rebuild_daily_load(engine, pair.second, now=NOW)
    an_activity(
        engine,
        pair.second,
        "i900003",
        sport="run",
        type="Run",
        moving_seconds=1800,
        distance_m=6000.0,
        intervals_threshold_pace=4.0,
        intervals_pace_load=40.0,
        intervals_gap=3.4,
        grade_factor=1.02,
        model_version=MODEL_VERSION,
    )
    with Session(engine) as session, session.begin():
        session.get_one(Athlete, pair.second).hr_weighting = 1.67

    with Session(engine) as session:
        assert len(ride_comparisons(session, pair.second)) == 2
        assert len(paced_comparisons(session, pair.second)) == 1
        assert len(grade_adjusted_comparisons(session, pair.second)) == 1
        assert hr_weighting_set(session, pair.second)
        assert count_load_sources(session, pair.second) == (2, 2)
        for whom in (pair.owner, None):
            assert ride_comparisons(session, whom) == []
            assert paced_comparisons(session, whom) == []
            assert grade_adjusted_comparisons(session, whom) == []
            assert heart_rate_comparisons(session, whom) == []
            assert day_comparisons(session, whom) == []
            assert not hr_weighting_set(session, whom)
            assert count_load_sources(session, whom) == (0, 0)


def test_the_check_against_intervals_is_of_the_owners_athlete(
    engine: Engine, pair: Two, client: IntervalsClient, server: FakeIntervals
) -> None:
    rides_of(engine, pair.second, "i900001")
    out = io.StringIO()

    assert not run_athlete_check(engine, client, today=date(2026, 11, 22), out=out)

    assert "Rides with our numbers and Intervals.icu's: 0" in out.getvalue()
    assert server.requests == []


# --- the jobs and the routes ----------------------------------------------------------------


JOB_SECRET = "a-job-secret-made-up-for-the-tests-0123456789"


def test_the_jobs_ask_intervals_for_the_owner_alone_when_only_the_owner_has_a_key(
    engine: Engine, make_two: Callable[..., TwoAccounts]
) -> None:
    # Older than the owner's, so taking the oldest athlete would take this one.
    older = an_athlete(engine, "An Older Test Athlete")
    an_activity(engine, older, "i900001")
    two = make_two(job_secret=JOB_SECRET, intervals_api_key=API_KEY, allow_intervals_writes=True)
    an_activity(engine, two.second_id, "i900002")
    calendar = FakeCalendar()
    server = FakeIntervals()
    server.reply(OWNERS_PROFILE)
    server.reply([])
    server.reply([])
    two.app.state.clock = lambda: NOW
    two.app.state.intervals_client_factory = lambda key: IntervalsClient(
        key.get_secret_value(), transport=httpx2.MockTransport(server.handle), sleep=server.sleep
    )

    def call(job: str) -> int:
        with TestClient(two.app) as caller:
            answer = caller.post(
                f"/api/internal/jobs/{job}", headers={"Authorization": f"Bearer {JOB_SECRET}"}
            )
        assert answer.content == b""
        return answer.status_code

    assert call("sync") == 204

    with Session(engine) as session:
        assert session.scalars(select(SyncState.athlete_id)).all() == [two.owner_id]
        assert session.get_one(Athlete, two.owner_id).intervals_athlete_id == OWNERS_PROFILE["id"]
        assert set(session.scalars(select(DailyLoad.athlete_id))) <= {two.owner_id}
    # Neither other athlete's activity was asked about.
    assert len(server.requests) == 3
    assert named(engine, "i900001").streams_fetched_at is None
    assert named(engine, "i900002").streams_fetched_at is None

    ours = planned(engine, two.owner_id, "Made-up ride")
    planned(engine, older, "Another made-up ride")
    planned(engine, two.second_id, "A third made-up ride")
    two.app.state.intervals_client_factory = lambda _key: calendar.connect(allow_writes=True)

    assert call("publish") == 204
    assert [event["external_id"] for event in calendar.events] == [str(ours)]
    assert call("adapt") == 204


def test_what_waits_is_counted_for_one_athlete_on_the_settings_screen(two: TwoAccounts) -> None:
    an_activity(two.engine, two.owner_id, "i100001")
    before = two.owner.get("/api/v1/sync/status").json()

    an_activity(two.engine, two.second_id, "i900001")

    assert before["streams_pending"] == 1
    assert two.owner.get("/api/v1/sync/status").json() == before


def test_a_choice_about_copies_waits_for_its_own_athletes_sync_alone(two: TwoAccounts) -> None:
    activity = an_activity(two.engine, two.owner_id, "i100001")
    say = f"/api/v1/activities/{activity}/dedup"

    with running(two.engine, "intervals-sync", two.second_id):
        assert two.owner.post(say, json={"choice": "alone"}).status_code == 200
    with running(two.engine, "intervals-sync", two.owner_id):
        assert two.owner.post(say, json={"choice": "rules"}).status_code == 409


def test_each_client_is_logged_in_to_its_own_account(two: TwoAccounts) -> None:
    assert two.owner.get("/api/v1/auth/me").json()["name"] == "owner"
    assert two.second.get("/api/v1/auth/me").json()["name"] == "second"


# --- the coach's tools ------------------------------------------------------------------------


def test_the_coachs_tools_read_the_athlete_of_the_conversation(engine: Engine, pair: Two) -> None:
    ours = an_activity(engine, pair.owner, "i100001", intervals_load=50)
    session_id = planned(engine, pair.owner, "Made-up ride")
    rebuild_daily_load(engine, pair.owner, now=NOW)
    with Session(engine) as session, session.begin():
        session.add(
            Threshold(
                athlete_id=pair.owner,
                sport="bike",
                kind="ftp",
                value=250,
                source="manual",
                valid_from=date(2026, 1, 1),
                confirmed_at=NOW,
            )
        )
        session.execute(
            update(Athlete).where(Athlete.id == pair.owner).values(timezone="Pacific/Auckland")
        )

    day = date(2026, 11, 21)
    history = LoadHistoryArguments(series="all", first_day=day, last_day=day)
    with Session(engine) as session:
        mine, theirs = (
            ToolContext(
                session=session,
                athlete_id=whom,
                now=NOW,
                methodologies={},
                threshold_tests=shipped_threshold_tests(),
            )
            for whom in (pair.owner, pair.second)
        )

        assert get_activity(mine, ActivityArguments(activity_id=ours)).day == day
        assert len(get_week(mine, WeekArguments(day=day)).days[5].done) == 1
        assert get_athlete_state(mine, NoArguments()).thresholds != []
        assert get_load_history(mine, history).days != []
        get_planned_session(mine, SessionArguments(session_id=session_id))

        with pytest.raises(ToolRefusal, match=NOT_FOUND):
            get_activity(theirs, ActivityArguments(activity_id=ours))
        with pytest.raises(ToolRefusal, match=NO_SUCH_SESSION):
            get_planned_session(theirs, SessionArguments(session_id=session_id))
        week = get_week(theirs, WeekArguments(day=day))
        assert [one.done for one in week.days] == [[]] * 7
        # Their own calendar day: the owner's is a day ahead of São Paulo's here.
        assert week.today == date(2026, 11, 22)
        assert get_athlete_state(theirs, NoArguments()).thresholds == []
        assert get_load_history(theirs, history).days == []
