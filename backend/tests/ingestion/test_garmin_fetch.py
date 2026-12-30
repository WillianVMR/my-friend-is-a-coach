"""One run of the fetch from Garmin (spec 7.8), against a stand-in and the real database.

Every workout, id, night and file is invented (`fake_garmin.py`, `fit_files.py`).
"""

import io
import logging
import re
import uuid
import zipfile
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any, get_args

import httpx2
import pytest
from pydantic import SecretStr
from sqlalchemy import CheckConstraint, Engine, select, update
from sqlalchemy.orm import Session
from sqlalchemy.pool import QueuePool

from app.athlete.compute import MODEL_VERSION
from app.db.base import Base
from app.db.locks import try_lock, wait_for_lock
from app.db.models import Account, Activity, Athlete, GarminFetch, GarminUnread, WellnessDay
from app.ingestion import garmin_fetch, garmin_take, reading
from app.ingestion.garmin import GarminReads
from app.ingestion.garmin_fetch import Ended, fetch_once, last_fetch
from app.ingestion.garmin_take import Unread, after_taking, remember_unread
from app.ingestion.origin import GARMIN, INTERVALS
from app.ingestion.recordings import store_recording
from tests.chat.tools.world import every_row
from tests.ingestion.fake_garmin import Call, FakeGarmin
from tests.ingestion.fit_files import START, activity, after, file_id, fit_file, record, session

pytestmark = pytest.mark.db

NOW = datetime(2026, 5, 12, 15, 0, tzinfo=UTC)
TODAY = date(2026, 5, 12)
TOKEN = SecretStr("made-up-token")
DAY, HOUR = timedelta(days=1), timedelta(hours=1)
LASTS = 600
DAILY = ["sleep", "hrv", "summaries"]


# --- what a test arranges -------------------------------------------------------------------------


@pytest.fixture
def account_id(engine: Engine) -> uuid.UUID:
    return an_account(engine)


def an_account(engine: Engine, name: str = "owner") -> uuid.UUID:
    with Session(engine) as stored, stored.begin():
        account = Account(name=name, password_hash="made-up", owner=name == "owner")
        stored.add(account)
        stored.flush()
        return account.id


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    with Session(engine) as stored, stored.begin():
        athlete = Athlete(name="Test Athlete", timezone="America/Sao_Paulo")
        stored.add(athlete)
        stored.flush()
        return athlete.id


@pytest.fixture
def garmin() -> Iterator[FakeGarmin]:
    garmin = FakeGarmin(now=NOW)
    yield garmin
    assert garmin.violations == [], f"Garmin saw violations: {garmin.violations}"


type Run = Callable[..., Ended | None]


@pytest.fixture
def refusals() -> list[str]:
    """What a run says when Garmin limits it or refuses its token, and what a test adds to it."""
    return []


@pytest.fixture
def run(
    engine: Engine,
    account_id: uuid.UUID,
    athlete_id: uuid.UUID,
    garmin: FakeGarmin,
    refusals: list[str],
) -> Run:
    """One run at `now`, `already` seconds after its caller began, on the stand-in's clock."""

    def refused() -> None:
        # The row of the run is not ended yet.
        assert runs(engine)[-1].ended is None
        refusals.append("refused")

    def once(now: datetime = NOW, *, already: float = 0.0) -> Ended | None:
        began = garmin.clock()
        said = refusals.count("refused")
        with garmin.open(TOKEN) as reads:
            ended = fetch_once(
                engine,
                account_id,
                athlete_id,
                reads,
                now=now,
                elapsed=lambda: already + garmin.clock() - began,
                refused=refused,
            )
        # Once for a limit or a refused token, and never for any other ending, in every test.
        assert refusals.count("refused") - said == (ended in ("rate_limited", "unauthorized"))
        return ended

    return once


def a_ride(starts: datetime) -> bytes:
    """Ten minutes of riding, zipped as Garmin sends it."""
    late = (starts - START).total_seconds()
    data = fit_file(
        [
            file_id(),
            *(record(late + second, heart_rate=140) for second in range(0, LASTS + 1, 5)),
            session(
                "cycling",
                "road",
                start_time=starts,
                total_elapsed_time=float(LASTS),
                total_timer_time=float(LASTS),
            ),
            activity(after(late + LASTS)),
        ]
    )
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("made_up_ACTIVITY.fit", data)
    return made.getvalue()


def rides(garmin: FakeGarmin, *garmin_ids: int, newest: datetime = NOW - DAY) -> None:
    """A ride for each id, the first the newest and each other a day before."""
    for days, garmin_id in enumerate(garmin_ids):
        start = newest - days * DAY
        garmin.add_workout(garmin_id, start, LASTS, file=a_ride(start))


def nights(garmin: FakeGarmin, *days: date) -> None:
    for day in days:
        garmin.add_night(day, sleep_seconds=25_200, hrv=61, resting=44)


def files(garmin: FakeGarmin) -> list[int]:
    """The ids whose file was asked for, in order."""
    return [int(one.split()[1]) for one in garmin.requests if one.startswith("file ")]


@pytest.fixture
def numbers(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    """When the numbers were brought up to date; they are, too."""
    ran: list[datetime] = []

    def counted(engine: Engine, athlete_id: uuid.UUID, *, now: datetime) -> None:
        ran.append(now)
        after_taking(engine, athlete_id, now=now)

    monkeypatch.setattr(garmin_fetch, "after_taking", counted)
    return ran


# --- what is stored after -------------------------------------------------------------------------


def runs(engine: Engine) -> list[GarminFetch]:
    with Session(engine) as stored:
        return list(stored.scalars(select(GarminFetch).order_by(GarminFetch.began_at)))


def counts(row: GarminFetch) -> dict[str, int]:
    """The counts of a run that are not 0."""
    names = ["listed", "here_already", "from_garmin", "unread", "waiting", "added", "days_filled"]
    return {name: count for name in names if (count := getattr(row, name))}


def taken(engine: Engine) -> set[int]:
    """Garmin's ids of the workouts stored from it."""
    with Session(engine) as stored:
        found = stored.scalars(select(Activity.origin_id).where(Activity.origin == GARMIN))
        return {int(str(one).split(":")[0]) for one in found}


def unread(engine: Engine) -> dict[int, str]:
    with Session(engine) as stored:
        return {one.garmin_id: one.reason for one in stored.scalars(select(GarminUnread))}


def filled(engine: Engine) -> dict[date, int | None]:
    """The resting heart rate of the days that hold a value of Garmin's."""
    with Session(engine) as stored:
        return {
            one.local_date: one.resting_hr
            for one in stored.scalars(select(WellnessDay))
            if one.from_garmin
        }


def all_but_the_runs(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    return {name: rows for name, rows in every_row(engine).items() if name != "garmin_fetch"}


# --- a run ----------------------------------------------------------------------------------------


def test_a_run_lists_fills_the_days_takes_the_files_and_writes_its_counts(
    engine: Engine, account_id: uuid.UUID, athlete_id: uuid.UUID, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 5, 4, 3, 2, 1)
    nights(garmin, TODAY, TODAY - DAY)
    with Session(engine) as stored, stored.begin():
        remember_unread(stored, athlete_id, 1, "damaged", now=NOW)
        stored.add(
            Activity(
                athlete_id=athlete_id,
                origin=INTERVALS,
                intervals_id="i2",
                sport="bike",
                type="Ride",
                start_time=NOW - 4 * DAY,
                local_date=TODAY - 4 * DAY,
                elapsed_seconds=LASTS,
                raw={},
            )
        )

    assert run() == "done"

    assert garmin.requests == ["list", "list", *DAILY, "file 5", "file 4", "file 3"]
    assert taken(engine) == {5, 4, 3}
    assert filled(engine) == {TODAY: 44, TODAY - DAY: 44}
    (row,) = runs(engine)
    assert (row.account_id, row.began_at, row.ended, row.stopped_at) == (
        account_id,
        NOW,
        "done",
        None,
    )
    # The stand-in's clock: seven gaps of a second between eight requests.
    assert row.ended_at == NOW + timedelta(seconds=7)
    assert counts(row) == {
        "listed": 5,
        "here_already": 1,
        "from_garmin": 3,
        "unread": 1,
        "added": 3,
        "days_filled": 2,
    }


def test_a_workout_here_without_its_recording_is_fetched_and_garmins_copy_counts(
    engine: Engine, athlete_id: uuid.UUID, garmin: FakeGarmin, run: Run
) -> None:
    start = NOW - DAY
    rides(garmin, 1, newest=start)
    with Session(engine) as stored, stored.begin():
        stored.add(
            Activity(
                athlete_id=athlete_id,
                origin=INTERVALS,
                intervals_id="i1",
                sport="bike",
                type="Ride",
                start_time=start,
                local_date=TODAY - DAY,
                elapsed_seconds=LASTS,
                average_heartrate=140,
                streams_error="HTTP 404",
                raw={},
            )
        )

    assert run() == "done"

    assert files(garmin) == [1]
    (row,) = runs(engine)
    assert counts(row) == {"listed": 1, "from_garmin": 1, "added": 1}
    with Session(engine) as stored:
        both = {one.origin: one for one in stored.scalars(select(Activity))}
    assert {origin: one.counts for origin, one in both.items()} == {GARMIN: True, INTERVALS: False}
    assert both[GARMIN].dedup_group_id == both[INTERVALS].dedup_group_id is not None


def test_the_14_days_end_today_on_the_athletes_calendar(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    # 22:00 of the 11th in Sao Paulo.
    now = datetime(2026, 5, 12, 1, 0, tzinfo=UTC)
    first = datetime(2026, 4, 28, 12, 0, tzinfo=UTC)
    rides(garmin, 2, 1, newest=first)
    nights(garmin, date(2026, 5, 12), date(2026, 5, 11), date(2026, 4, 28), date(2026, 4, 27))

    assert run(now) == "done"

    assert taken(engine) == {2}
    assert set(filled(engine)) == {date(2026, 5, 11), date(2026, 4, 28)}


def test_no_connection_is_checked_out_while_garmin_is_asked(
    engine: Engine, account_id: uuid.UUID, athlete_id: uuid.UUID
) -> None:
    seen: list[tuple[int, int, str | None]] = []

    class Watching(FakeGarmin):
        def handle(self, request: httpx2.Request) -> httpx2.Response:
            assert isinstance(engine.pool, QueuePool)
            held = engine.pool.checkedout()
            with engine.connect() as other:
                assert try_lock(other, "garmin-fetch", account_id)
                assert try_lock(other, "intervals-sync", athlete_id)
            # Written down before Garmin is asked.
            (row,) = runs(engine)
            seen.append((held, row.listed, row.ended))
            return super().handle(request)

    garmin = Watching(now=NOW)
    rides(garmin, 2, 1)
    nights(garmin, TODAY)

    ended = fetch_once(
        engine,
        account_id,
        athlete_id,
        garmin.open(TOKEN),
        now=NOW,
        elapsed=garmin.clock,
        refused=lambda: pytest.fail("nothing was refused"),
    )

    assert ended == "done"
    assert garmin.requests == ["list", "list", *DAILY, "file 2", "file 1"]
    assert seen == [(0, 0, None)] * 2 + [(0, 2, None)] * 5
    assert garmin.violations == []


def test_the_same_state_twice_writes_nothing_but_its_row(
    engine: Engine, garmin: FakeGarmin, run: Run, numbers: list[datetime]
) -> None:
    rides(garmin, 2, 1)
    nights(garmin, TODAY)
    assert run() == "done"
    before = all_but_the_runs(engine)

    assert run(NOW + timedelta(minutes=10)) == "done"

    assert all_but_the_runs(engine) == before
    assert numbers == [NOW]
    assert files(garmin) == [2, 1]
    _, second = runs(engine)
    assert counts(second) == {"listed": 2, "from_garmin": 2}


def test_the_daily_values_are_asked_from_the_first_to_the_last_day_that_lacks_one(
    engine: Engine, athlete_id: uuid.UUID, garmin: FakeGarmin, run: Run
) -> None:
    with Session(engine) as stored, stored.begin():
        for days in range(14):
            # Two days are Garmin's to fill, and the reads go from the first to the last.
            hrv = None if days in (3, 5) else 50
            stored.add(
                WellnessDay(
                    athlete_id=athlete_id,
                    local_date=TODAY - days * DAY,
                    resting_hr=50,
                    hrv=hrv,
                    sleep_seconds=25_000,
                    sleep_score=70,
                )
            )
    asked: list[str] = []
    handle = garmin.handle

    def keep(request: httpx2.Request) -> httpx2.Response:
        asked.append(request.url.path)
        return handle(request)

    garmin.handle = keep  # type: ignore[method-assign]
    assert run() == "done"
    assert garmin.requests == ["list", *DAILY]
    assert "/hrv-service/hrv/daily/2026-05-07/2026-05-09" in asked

    with Session(engine) as stored, stored.begin():
        stored.execute(update(WellnessDay).values(hrv=50))
    garmin.requests.clear()
    assert run(NOW + HOUR) == "done"
    assert garmin.requests == ["list"]


# --- beginning ------------------------------------------------------------------------------------


def begun(engine: Engine, account_id: uuid.UUID, at: datetime, ended: Ended | None = None) -> None:
    with Session(engine) as stored, stored.begin():
        stored.add(
            GarminFetch(account_id=account_id, began_at=at, ended=ended, ended_at=ended and at)
        )


def test_a_second_run_inside_five_minutes_answers_none(
    engine: Engine, account_id: uuid.UUID, garmin: FakeGarmin, run: Run
) -> None:
    begun(engine, account_id, NOW)

    assert run(NOW + timedelta(minutes=4, seconds=59)) is None
    assert garmin.requests == []
    assert len(runs(engine)) == 1

    assert run(NOW + timedelta(minutes=5)) == "done"
    assert [one.ended for one in runs(engine)] == [None, "done"]


def test_a_run_that_ended_or_is_of_another_account_holds_none_back(
    engine: Engine, account_id: uuid.UUID, run: Run
) -> None:
    begun(engine, account_id, NOW - timedelta(minutes=1), "done")
    begun(engine, an_account(engine, "second"), NOW)

    assert run() == "done"


def test_two_at_the_same_moment_are_one(
    engine: Engine, account_id: uuid.UUID, garmin: FakeGarmin, run: Run
) -> None:
    with engine.connect() as other:
        wait_for_lock(other, "garmin-fetch", account_id)
        assert run() is None

    assert garmin.requests == []
    assert runs(engine) == []


class Stopped(BaseException):
    """The server stopping in the middle of a run."""


def test_when_the_caller_gives_up_the_row_has_no_end_and_the_next_run_begins(
    engine: Engine, garmin: FakeGarmin, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    rides(garmin, 2, 1)
    real = GarminReads.activity_file

    def cut(self: GarminReads, garmin_id: int, *, within: float | None = None) -> bytes | None:
        if garmin_id == 1:
            raise Stopped
        return real(self, garmin_id, within=within)

    with monkeypatch.context() as patched:
        patched.setattr(GarminReads, "activity_file", cut)
        with pytest.raises(Stopped):
            run()

    (row,) = runs(engine)
    assert (row.ended, row.ended_at, row.listed) == (None, None, 2)
    assert taken(engine) == {2}

    assert run(NOW + 3 * HOUR) == "done"
    assert taken(engine) == {2, 1}


def test_the_last_fetch_is_the_accounts_newest_row(engine: Engine, account_id: uuid.UUID) -> None:
    second = an_account(engine, "second")
    begun(engine, account_id, NOW, "busy")
    begun(engine, account_id, NOW - DAY, "done")

    with Session(engine) as stored:
        newest = last_fetch(stored, account_id)
        assert newest is not None
        assert (newest.began_at, newest.ended) == (NOW, "busy")
        assert last_fetch(stored, second) is None


# --- the list -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "ended"),
    [
        (401, "unauthorized"),
        (429, "rate_limited"),
        (403, "other"),
        (500, "other"),
        (503, "unreachable"),
        (None, "unreachable"),
        pytest.param(200, "done", id="empty"),
    ],
)
def test_a_list_that_fails_or_is_empty_removes_hides_and_marks_nothing(
    engine: Engine, garmin: FakeGarmin, run: Run, status: int | None, ended: Ended
) -> None:
    rides(garmin, 2, 1)
    nights(garmin, TODAY)
    assert run() == "done"
    before = all_but_the_runs(engine)
    garmin.requests.clear()

    if status == 200:
        garmin._listed.clear()
    else:
        garmin.fail("list", status)
        rides(garmin, 3, newest=NOW - 5 * DAY)
    assert run(NOW + HOUR) == ended

    assert all_but_the_runs(engine) == before
    assert garmin.requests == (["list", *DAILY] if status == 200 else ["list"])
    row = runs(engine)[-1]
    assert (row.ended, row.ended_at is not None, counts(row)) == (ended, True, {})


def test_a_list_too_large_ends_the_run_as_other(
    engine: Engine, garmin: FakeGarmin, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    rides(garmin, 1)
    monkeypatch.setattr(GarminReads, "LARGEST_ANSWER_BYTES", 100)

    assert run() == "other"

    assert garmin.requests == ["list"]
    assert unread(engine) == {}


# --- a limit, or a token refused ------------------------------------------------------------------


@pytest.mark.parametrize("call", ["list", "sleep", "hrv", "summaries", "file"])
@pytest.mark.parametrize(("status", "ended"), [(401, "unauthorized"), (429, "rate_limited")])
def test_a_limit_or_a_refusal_is_said_at_once_before_anything_of_ours(
    garmin: FakeGarmin,
    run: Run,
    refusals: list[str],
    monkeypatch: pytest.MonkeyPatch,
    call: Call,
    status: int,
    ended: Ended,
) -> None:
    rides(garmin, 2, 1)
    nights(garmin, TODAY)
    # At a file, the second: the first was stored and has its numbers to come.
    garmin.fail(call, status, garmin_id=1 if call == "file" else None)
    monkeypatch.setattr(garmin_fetch, "after_taking", lambda *_, **__: refusals.append("numbers"))

    assert run() == ended

    assert refusals == (["refused", "numbers"] if call == "file" else ["refused"])


@pytest.mark.parametrize("call", ["list", "sleep", "file"])
@pytest.mark.parametrize("status", [400, 403, 404, 500, 503, None])
def test_any_other_failure_says_no_refusal(
    garmin: FakeGarmin, run: Run, refusals: list[str], call: Call, status: int | None
) -> None:
    rides(garmin, 1)
    garmin.fail(call, status)

    run()

    assert refusals == []


# --- the daily values -----------------------------------------------------------------------------


@pytest.mark.parametrize("call", ["sleep", "hrv", "summaries"])
@pytest.mark.parametrize(("status", "ended"), [(401, "unauthorized"), (429, "rate_limited")])
def test_a_refusal_or_a_limit_at_a_daily_value_ends_the_run(
    engine: Engine, garmin: FakeGarmin, run: Run, call: Call, status: int, ended: Ended
) -> None:
    rides(garmin, 1)
    nights(garmin, TODAY)
    garmin.fail(call, status)

    assert run() == ended

    assert garmin.requests == ["list", "list", *DAILY[: DAILY.index(call) + 1]]
    assert (taken(engine), filled(engine)) == (set(), {})
    assert counts(runs(engine)[0]) == {"listed": 1, "waiting": 1}


@pytest.mark.parametrize("call", ["sleep", "hrv", "summaries"])
@pytest.mark.parametrize("status", [403, 500, None])
def test_another_fault_at_a_daily_value_skips_the_days_and_goes_on(
    engine: Engine, garmin: FakeGarmin, run: Run, call: Call, status: int | None
) -> None:
    rides(garmin, 1)
    nights(garmin, TODAY)
    garmin.fail(call, status)

    assert run() == "done"

    assert filled(engine) == {}
    assert taken(engine) == {1}


def test_days_are_filled_when_every_file_fails(
    engine: Engine, garmin: FakeGarmin, run: Run, numbers: list[datetime]
) -> None:
    rides(garmin, 2, 1)
    nights(garmin, TODAY)
    garmin.fail("file", 500)

    assert run() == "unreachable"

    assert filled(engine) == {TODAY: 44}
    assert counts(runs(engine)[0]) == {"listed": 2, "waiting": 2, "days_filled": 1}
    # The resting heart rate is behind the heart-rate loads.
    assert numbers == [NOW]


def test_a_day_filled_with_no_resting_heart_rate_moves_no_number(
    engine: Engine, garmin: FakeGarmin, run: Run, numbers: list[datetime]
) -> None:
    garmin.add_night(TODAY, sleep_seconds=25_200, hrv=61, resting=None)

    assert run() == "done"

    assert filled(engine) == {TODAY: None}
    assert numbers == []


# --- the files ------------------------------------------------------------------------------------


def test_a_workout_that_ended_two_hours_ago_waits_and_is_counted_as_waiting(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    lasts = timedelta(seconds=LASTS)
    rides(garmin, 2, newest=NOW - 2 * HOUR - lasts)
    rides(garmin, 1, newest=NOW - 3 * HOUR - lasts)

    assert run() == "done"

    # The other ended three hours ago to the second.
    assert files(garmin) == [1]
    assert counts(runs(engine)[0]) == {"listed": 2, "from_garmin": 1, "waiting": 1, "added": 1}

    assert run(NOW + HOUR) == "done"
    assert files(garmin) == [1, 2]


def test_the_numbers_run_once_for_three_files(
    engine: Engine, garmin: FakeGarmin, run: Run, numbers: list[datetime]
) -> None:
    rides(garmin, 4, 3, 2, 1)
    nights(garmin, TODAY)

    assert run() == "done"

    assert files(garmin) == [4, 3, 2]
    assert numbers == [NOW]
    with Session(engine) as stored:
        versions = stored.scalars(select(Activity.model_version)).all()
    assert versions == [MODEL_VERSION] * 3
    assert counts(runs(engine)[0])["waiting"] == 1


def test_after_five_days_without_a_run_the_list_of_14_days_brings_every_workout(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 2, 1)
    nights(garmin, TODAY)
    assert run() == "done"
    before = every_row(engine)["activity"]

    # Garmin refuses the token for five days, and no run begins.
    sixth = NOW + 5 * DAY
    rides(garmin, 7, 6, 5, 4, 3, newest=sixth - DAY)
    nights(garmin, *(TODAY + n * DAY for n in range(1, 6)))
    assert run(sixth) == "done"
    assert taken(engine) == {2, 1, 7, 6, 5}
    assert run(sixth + 3 * HOUR) == "done"

    assert taken(engine) == {1, 2, 3, 4, 5, 6, 7}
    assert len(filled(engine)) == 6
    assert files(garmin) == [2, 1, 7, 6, 5, 4, 3]
    after_them = every_row(engine)["activity"]
    assert all(row in after_them for row in before)


@pytest.mark.parametrize(("status", "ended"), [(429, "rate_limited"), (401, "unauthorized")])
def test_too_many_requests_in_the_middle_of_a_run_ends_it_and_what_was_stored_stays(
    engine: Engine,
    garmin: FakeGarmin,
    run: Run,
    numbers: list[datetime],
    status: int,
    ended: Ended,
) -> None:
    rides(garmin, 3, 2, 1)
    garmin.fail("file", status, garmin_id=2)

    assert run() == ended

    assert garmin.requests[-2:] == ["file 3", "file 2"]
    assert taken(engine) == {3}
    assert unread(engine) == {}
    # What was stored still has its numbers.
    assert numbers == [NOW]
    (row,) = runs(engine)
    assert (row.ended, row.stopped_at) == (ended, None)
    assert counts(row) == {"listed": 3, "from_garmin": 1, "waiting": 2, "added": 1}


def test_a_sync_running_when_a_file_is_ready_ends_the_run_as_busy(
    engine: Engine, athlete_id: uuid.UUID, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 2, 1)
    nights(garmin, TODAY)

    with engine.connect() as other:
        wait_for_lock(other, "intervals-sync", athlete_id)
        assert run() == "busy"

    assert files(garmin) == [2]
    assert (taken(engine), unread(engine), filled(engine)) == (set(), {}, {})
    (row,) = runs(engine)
    assert (row.ended, row.stopped_at, counts(row)) == ("busy", None, {"listed": 2, "waiting": 2})

    assert run(NOW + HOUR) == "done"
    assert (taken(engine), filled(engine)) == ({2, 1}, {TODAY: 44})


def test_a_sync_that_begins_after_the_first_file_ends_the_run_and_the_first_stays(
    engine: Engine,
    athlete_id: uuid.UUID,
    garmin: FakeGarmin,
    run: Run,
    numbers: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rides(garmin, 3, 2, 1)
    real = GarminReads.activity_file

    with engine.connect() as other:

        def begins(
            self: GarminReads, garmin_id: int, *, within: float | None = None
        ) -> bytes | None:
            if garmin_id == 2:
                wait_for_lock(other, "intervals-sync", athlete_id)
            return real(self, garmin_id, within=within)

        monkeypatch.setattr(GarminReads, "activity_file", begins)
        assert run() == "busy"

    assert files(garmin) == [3, 2]
    assert (taken(engine), unread(engine), numbers) == ({3}, {}, [NOW])
    (row,) = runs(engine)
    assert (row.ended, row.stopped_at) == ("busy", None)
    assert counts(row) == {"listed": 3, "from_garmin": 1, "waiting": 2, "added": 1}


def test_a_good_file_waits_one_run_for_each_bad_one_ahead_of_it_and_each_bad_one_three_days(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 30, 20, 10)
    for bad in (30, 10):
        garmin.fail("file", 500, garmin_id=bad)

    def asked(now: datetime) -> list[int]:
        garmin.requests.clear()
        assert run(now) == "unreachable"
        return files(garmin)

    assert asked(NOW) == [30]
    assert runs(engine)[-1].stopped_at == 30
    assert asked(NOW + 3 * HOUR) == [20, 10]
    assert taken(engine) == {20}
    # The one stopped at longest ago first, so that they take turns.
    assert asked(NOW + DAY) == [30]
    assert asked(NOW + DAY + 3 * HOUR) == [10]
    assert unread(engine) == {}
    assert asked(NOW + 2 * DAY) == [30]
    assert unread(engine) == {30: "not_answered"}
    assert asked(NOW + 2 * DAY + 3 * HOUR) == [10]
    assert unread(engine) == {30: "not_answered", 10: "not_answered"}
    assert counts(runs(engine)[-1]) == {"listed": 3, "from_garmin": 1, "unread": 2}

    garmin.requests.clear()
    assert run(NOW + 3 * DAY) == "done"
    assert files(garmin) == []


def test_a_good_file_with_two_bad_ones_ahead_of_it_waits_two_runs(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 3, 2, 1)
    for bad in (3, 2):
        garmin.fail("file", 500, garmin_id=bad)

    for hours in (0, 3):
        assert run(NOW + hours * HOUR) == "unreachable"
        assert taken(engine) == set()
    assert run(NOW + 6 * HOUR) == "unreachable"

    assert files(garmin) == [3, 2, 1, 3]
    assert taken(engine) == {1}


def test_three_failures_on_two_days_give_up_nothing(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 1)
    garmin.fail("file", None, times=3)

    # 22:30 of the 12th, then 01:30 and 23:30 of the 13th, in UTC.
    for hours in (7.5, 10.5, 32.5):
        assert run(NOW + hours * HOUR) == "unreachable"
    assert unread(engine) == {}

    assert run(NOW + 36 * HOUR) == "done"
    assert taken(engine) == {1}


@pytest.mark.parametrize("status", [400, 403, 404, 500, 503, 302, None])
def test_a_file_that_garmin_fails_on_ends_the_files(
    engine: Engine, garmin: FakeGarmin, run: Run, status: int | None
) -> None:
    rides(garmin, 2, 1)
    garmin.fail("file", status, garmin_id=2)

    assert run() == "unreachable"

    assert files(garmin) == [2]
    assert unread(engine) == {}
    assert runs(engine)[0].stopped_at == 2


@pytest.mark.parametrize(("status", "reason"), [(403, "not_answered"), (404, "no_file")])
def test_a_file_refused_or_not_there_is_given_up_on_the_third_day_and_not_before(
    engine: Engine, garmin: FakeGarmin, run: Run, status: int, reason: Unread
) -> None:
    rides(garmin, 2, 1)
    garmin.fail("file", status, garmin_id=2)

    assert run() == "unreachable"
    assert (files(garmin), unread(engine), runs(engine)[0].stopped_at) == ([2], {}, 2)
    assert run(NOW + DAY) == "unreachable"
    assert (taken(engine), unread(engine)) == ({1}, {})
    assert run(NOW + 2 * DAY) == "unreachable"
    assert unread(engine) == {2: reason}


def test_three_dates_within_48_hours_give_up_nothing(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 1)
    garmin.fail("file", 500)
    first = datetime(2026, 5, 12, 21, 25, tzinfo=UTC)

    # 21:25 of the 12th, 12:25 of the 13th and 00:25 of the 14th, in UTC: 27 hours. Then a
    # minute short of 48 hours.
    for hours in (0, 15, 27, 48 - 1 / 60):
        assert run(first + hours * HOUR) == "unreachable"
        assert unread(engine) == {}

    # With the reason of the last answer.
    garmin.fail("file", 404)
    assert run(first + 48 * HOUR) == "unreachable"
    assert unread(engine) == {1: "no_file"}


def test_48_hours_on_two_dates_give_up_nothing(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 1)
    garmin.fail("file", 500)

    for days in (0, 3):
        assert run(NOW + days * DAY) == "unreachable"
        assert unread(engine) == {}


@pytest.mark.parametrize("status", [403, 404])
def test_the_same_answer_to_every_file_on_one_day_gives_up_nothing(
    engine: Engine, garmin: FakeGarmin, run: Run, status: int
) -> None:
    rides(garmin, 3, 2, 1)
    garmin.fail("file", status)

    # 15:00, 18:00 and 21:00 of one day, in UTC.
    for hours in (0, 3, 6):
        assert run(NOW + hours * HOUR) == "unreachable"
    assert files(garmin) == [3, 2, 1]
    assert (taken(engine), unread(engine)) == (set(), {})

    garmin.fail("file", status, times=0)
    assert run(NOW + DAY) == "done"
    assert taken(engine) == {3, 2, 1}


def test_the_reason_for_giving_a_file_up_is_the_last_answer(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 2, 1)
    for days, (of_2, of_1) in enumerate([(404, 500), (404, 500), (500, 404)]):
        garmin.fail("file", of_2, garmin_id=2)
        garmin.fail("file", of_1, garmin_id=1)
        assert run(NOW + days * DAY) == "unreachable"
        assert run(NOW + days * DAY + 3 * HOUR) == "unreachable"

    assert unread(engine) == {2: "not_answered", 1: "no_file"}


def test_a_file_over_12_mb_is_remembered_as_too_large_and_asked_for_once(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 1, newest=NOW - 2 * DAY)
    garmin.add_workout(2, NOW - DAY, LASTS, file=bytes(12 * 1024 * 1024 + 1))

    assert run() == "done"
    assert run(NOW + HOUR) == "done"

    assert files(garmin) == [2, 1]
    assert (taken(engine), unread(engine)) == ({1}, {2: "too_large"})


def test_a_fault_of_our_reader_is_remembered_logged_by_its_class_and_the_run_goes_on(
    engine: Engine,
    garmin: FakeGarmin,
    run: Run,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    rides(garmin, 1, newest=NOW - 2 * DAY)
    garmin.add_workout(2, NOW - DAY, LASTS, file=b"a made-up file")
    real = reading.read_file

    def read(data: bytes, timezone: str) -> Any:
        if data == b"a made-up file":
            raise IndexError("heart rate 141")
        return real(data, timezone)

    monkeypatch.setattr(reading, "read_file", read)

    with caplog.at_level(logging.DEBUG, logger="app"):
        assert run() == "done"

    assert (taken(engine), unread(engine)) == ({1}, {2: "reader_fault"})
    assert [one.getMessage() for one in caplog.records] == [
        "The file of a Garmin workout could not be read: IndexError"
    ]
    assert "141" not in caplog.text


@pytest.fixture
def storing_fails(monkeypatch: pytest.MonkeyPatch) -> set[int]:
    """The ids whose storing raises, for a test to fill and empty."""
    ids: set[int] = set()
    real = store_recording

    def store(*args: Any, origin_id: str, **kwargs: Any) -> Any:
        if int(origin_id.split(":")[0]) in ids:
            raise ValueError("made up")
        return real(*args, origin_id=origin_id, **kwargs)

    monkeypatch.setattr(garmin_take, "store_recording", store)
    return ids


def test_a_file_our_storing_fails_on_goes_last_and_is_never_given_up(
    engine: Engine, garmin: FakeGarmin, run: Run, storing_fails: set[int]
) -> None:
    rides(garmin, 2, 1)
    storing_fails.add(2)

    with pytest.raises(ValueError, match="made up"):
        run()

    assert files(garmin) == [2]
    (row,) = runs(engine)
    assert (row.ended, row.ended_at, row.stopped_at) == (None, None, 2)
    assert (taken(engine), unread(engine)) == (set(), {})

    # A newer file and an older one are both asked for before it.
    rides(garmin, 3, newest=NOW - 12 * HOUR)
    garmin.requests.clear()
    with pytest.raises(ValueError, match="made up"):
        run(NOW + DAY)
    assert files(garmin) == [3, 1, 2]
    assert taken(engine) == {3, 1}

    for days in (2, 3):
        with pytest.raises(ValueError, match="made up"):
            run(NOW + days * DAY)
    assert [one.stopped_at for one in runs(engine)] == [2] * 4
    assert unread(engine) == {}

    storing_fails.clear()
    assert run(NOW + 4 * DAY) == "done"
    assert taken(engine) == {3, 2, 1}


@pytest.mark.parametrize("day_of_ours", [0, 1, 2])
def test_a_fault_of_our_storing_does_not_count_toward_giving_a_file_up(
    engine: Engine, garmin: FakeGarmin, run: Run, storing_fails: set[int], day_of_ours: int
) -> None:
    rides(garmin, 1)
    for days in range(3):
        if days == day_of_ours:
            garmin.fail("file", 500, times=0)
            storing_fails.add(1)
            with pytest.raises(ValueError, match="made up"):
                run(NOW + days * DAY)
            storing_fails.clear()
        else:
            garmin.fail("file", 500)
            assert run(NOW + days * DAY) == "unreachable"
    assert [one.stopped_at for one in runs(engine)] == [1] * 3
    assert unread(engine) == {}

    # The third day on which Garmin itself does not give it.
    garmin.fail("file", 500)
    assert run(NOW + 3 * DAY) == "unreachable"
    assert unread(engine) == {1: "not_answered"}


def test_a_lack_of_memory_is_held_against_no_file(
    engine: Engine, garmin: FakeGarmin, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    rides(garmin, 1)

    def out_of_memory(*_: object, **__: object) -> None:
        raise MemoryError

    monkeypatch.setattr(garmin_take, "store_recording", out_of_memory)

    with pytest.raises(MemoryError):
        run()

    assert [(one.ended, one.stopped_at) for one in runs(engine)] == [(None, None)]


def test_out_of_time_with_files_still_due_says_so(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 2, 1)
    garmin.slow(2, 20)

    # The list, the daily values and the first file bring it to 75 seconds and past it.
    assert run(already=60) == "out_of_time"

    assert files(garmin) == [2]
    assert taken(engine) == {2}
    assert counts(runs(engine)[0]) == {"listed": 2, "from_garmin": 1, "waiting": 1, "added": 1}


def test_three_files_with_the_time_out_too_is_done(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 4, 3, 2, 1)
    garmin.slow(2, 20)

    # The third begins before 75 seconds and ends after them, and a fourth is due.
    assert run(already=60) == "done"

    assert garmin.clock() > 15
    assert files(garmin) == [4, 3, 2]
    assert counts(runs(engine)[0]) == {"listed": 4, "from_garmin": 3, "waiting": 1, "added": 3}


def test_out_of_time_with_no_file_due_is_done(garmin: FakeGarmin, run: Run) -> None:
    rides(garmin, 1, newest=NOW - HOUR)

    assert run(already=75) == "done"


def test_a_file_is_not_begun_at_75_seconds(garmin: FakeGarmin, run: Run) -> None:
    rides(garmin, 1)

    # Four gaps of a second before it.
    assert run(already=71) == "out_of_time"

    assert files(garmin) == []


def test_a_file_slower_than_30_seconds_stops_the_run_though_time_ran_out_too(
    engine: Engine, garmin: FakeGarmin, run: Run
) -> None:
    rides(garmin, 2, 1)
    garmin.slow(2, 31)

    assert run(already=60) == "unreachable"

    assert files(garmin) == [2]
    assert runs(engine)[0].stopped_at == 2


# --- the codes ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("table", "column", "codes"),
    [("garmin_fetch", "ended", Ended), ("garmin_unread", "reason", Unread)],
)
def test_the_codes_and_the_check_of_the_table_are_the_same(
    table: str, column: str, codes: Any
) -> None:
    (check,) = [
        str(one.sqltext)
        for one in Base.metadata.tables[table].constraints
        if isinstance(one, CheckConstraint) and str(one.sqltext).startswith(f"{column} in ")
    ]
    assert re.findall(r"'(\w+)'", check) == list(get_args(codes.__value__))
