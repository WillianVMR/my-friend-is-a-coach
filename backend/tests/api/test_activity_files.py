"""Uploading a FIT file, and removing an upload (spec 7.7 and 16).

Every file is invented (`tests/ingestion/fit_files.py`) and so is everyone's data.
"""

import asyncio
import gzip
import hashlib
import io
import logging
import threading
import uuid
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import activity_files
from app.db.locks import wait_for_lock
from app.db.models import Activity, Athlete, DailyLoad, WellnessDay
from app.ingestion import fit
from tests.accounts import TwoAccounts
from tests.api.test_activities import NOT_FOUND, add
from tests.api.unbound import unbind
from tests.chat.tools.world import every_row
from tests.ingestion.fit_files import (
    FILE_TYPES,
    LATITUDE,
    LONGITUDE,
    SERIAL_NUMBER,
    START,
    activity,
    after,
    file_id,
    fit_file,
    pool_swim,
    record,
    ride,
    run,
    session,
    triathlon,
)

pytestmark = pytest.mark.db

FILES = "/api/v1/activities/files"
NOW = datetime(2026, 5, 12, 15, 0, tzinfo=UTC)
DAY = date(2026, 5, 10)


def trainer_ride() -> bytes:
    """Twenty minutes at a steady 200 W on a trainer, a sample a second."""
    return fit_file(
        [
            file_id(),
            *(record(second, power=200, heart_rate=140) for second in range(1201)),
            session(
                "cycling", "indoor_cycling", total_elapsed_time=1200.0, total_timer_time=1200.0
            ),
            activity(after(1200)),
        ]
    )


@pytest.fixture
def people(two: TwoAccounts) -> TwoAccounts:
    """Both accounts, on a fixed day; the owner with every threshold a load reads."""
    two.app.state.clock = lambda: NOW
    values: list[dict[str, Any]] = [
        {"sport": "bike", "kind": "ftp", "value": 250},
        {"sport": "run", "kind": "threshold_pace", "pace": "5:00"},
        {"sport": "swim", "kind": "css", "pace": "1:40"},
        *(
            {"sport": sport, "kind": kind, "value": value}
            for sport in ("bike", "run", "swim")
            for kind, value in (("lthr", 160), ("max_hr", 190))
        ),
    ]
    for value in values:
        said = {"source": "manual", "valid_from": "2026-01-01", **value}
        answer = two.owner.post("/api/v1/athlete/thresholds", json=said)
        assert answer.is_success, answer.text
    with Session(two.engine) as stored, stored.begin():
        stored.get_one(Athlete, two.owner_id).hr_weighting = 1.92
        stored.add(WellnessDay(athlete_id=two.owner_id, local_date=DAY, resting_hr=50))
    return two


def send(client: TestClient, data: bytes) -> dict[str, Any]:
    answer = client.post(FILES, content=data)
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def refused(client: TestClient, data: bytes) -> tuple[int, str]:
    answer = client.post(FILES, content=data)
    return answer.status_code, answer.json()["detail"]


def page(client: TestClient, activity_id: str) -> dict[str, Any]:
    answer = client.get(f"/api/v1/activities/{activity_id}")
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def load_of_the_day(people: TwoAccounts) -> float:
    with Session(people.engine) as stored:
        return (
            stored.scalars(
                select(DailyLoad.load).where(
                    DailyLoad.athlete_id == people.owner_id,
                    DailyLoad.sport == "all",
                    DailyLoad.local_date == DAY,
                )
            ).one_or_none()
            or 0.0
        )


def zipped(entries: dict[str, bytes]) -> bytes:
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return made.getvalue()


@contextmanager
def held(people: TwoAccounts, work: str) -> Iterator[None]:
    with people.engine.connect() as other:
        wait_for_lock(other, work, people.owner_id)
        yield


# --- a file stored ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("data", "type_", "load"),
    [
        # 1200 s at 200 W on an FTP of 250: 1/3 h x 0.8^2 x 100.
        pytest.param(trainer_ride(), "Ride", 100 / 3 * 0.64, id="ride"),
        # 21 m in 6 s is 3.5 m/s, on a threshold of 1000 / 300 = 3.333: 6/3600 h x 1.05^2 x 100.
        pytest.param(run(), "Run", 6 / 36 * 1.05**2, id="run"),
        # 800 m in 760 s moving, on a CSS of 1 m/s: 760/3600 h x (800/760)^3 x 100.
        pytest.param(pool_swim(), "Swim", 760 / 36 * (800 / 760) ** 3, id="pool swim"),
    ],
)
def test_a_file_is_stored_with_its_load_on_the_athletes_thresholds(
    people: TwoAccounts, data: bytes, type_: str, load: float
) -> None:
    answer = send(people.owner, data)

    (stored,) = answer.pop("activities")
    assert answer == {"numbers_pending": 0}
    assert stored == {
        "id": stored["id"],
        "day": "2026-05-10",
        "type": type_,
        "created": True,
        "counts": True,
    }
    shown = page(people.owner, stored["id"])
    assert (shown["origin"], shown["intervals_id"]) == ("file", None)
    assert (shown["load_source"], shown["load"]) == ("ours", pytest.approx(load))
    assert load_of_the_day(people) == pytest.approx(load)
    with Session(people.engine) as session_:
        kept = session_.get_one(Activity, uuid.UUID(stored["id"]))
        assert kept.origin_id == f"{hashlib.sha256(data).hexdigest()}:1"


def test_a_triathlons_file_is_its_three_sports(people: TwoAccounts) -> None:
    stored = send(people.owner, triathlon())["activities"]

    assert [(one["type"], one["created"], one["counts"]) for one in stored] == [
        ("OpenWaterSwim", True, True),
        ("Ride", True, True),
        ("Run", True, True),
    ]
    swim, a_ride, a_run = (page(people.owner, one["id"]) for one in stored)
    # No distance, so the swim's and the run's are by heart rate. The ride holds power,
    # and ten seconds of it are too few for a load.
    assert (swim["hr_load_counts"], a_run["hr_load_counts"]) == (True, True)
    assert (swim["load"] > 0, a_ride["load"], a_run["load"] > 0) == (True, None, True)
    assert load_of_the_day(people) == pytest.approx(swim["load"] + a_run["load"])


def test_the_same_file_plain_and_packed_is_one_activity(people: TwoAccounts) -> None:
    plain = send(people.owner, run())["activities"]

    for packed in (gzip.compress(run()), zipped({"a made-up name.fit": run()})):
        assert send(people.owner, packed)["activities"] == [{**plain[0], "created": False}]


def test_the_same_file_twice_writes_nothing(people: TwoAccounts) -> None:
    first = send(people.owner, triathlon())
    before = every_row(people.engine)
    people.app.state.clock = lambda: NOW + timedelta(hours=1)

    second = send(people.owner, triathlon())

    assert every_row(people.engine) == before
    assert second == {
        "activities": [{**one, "created": False} for one in first["activities"]],
        "numbers_pending": 0,
    }


def test_a_recording_beside_a_better_one_is_stored_and_does_not_count(people: TwoAccounts) -> None:
    with Session(people.engine, expire_on_commit=False) as stored:
        athlete = stored.get_one(Athlete, people.owner_id)
    copy = add(people.engine, athlete, type="Run", sport="run")
    with Session(people.engine) as stored, stored.begin():
        theirs = stored.get_one(Activity, copy.id)
        theirs.start_time, theirs.local_date = START, DAY
        theirs.elapsed_seconds, theirs.average_heartrate = 6, 143

    (upload,) = send(people.owner, run())["activities"]

    assert (upload["created"], upload["counts"]) == (True, False)
    # And said again of the file already here.
    assert send(people.owner, run())["activities"] == [{**upload, "created": False}]


def test_numbers_that_another_batch_is_working_out_are_said_to_wait(people: TwoAccounts) -> None:
    with held(people, "athlete-model"):
        assert send(people.owner, run())["numbers_pending"] == 1


# --- a file refused ---------------------------------------------------------------------------


def a_workout() -> bytes:
    return fit_file([file_id(type=FILE_TYPES["workout"])])


@pytest.mark.parametrize(
    ("data", "sentence"),
    [
        (
            zipped({"a.fit": run(), "b.fit": ride()}),
            "This holds no FIT file, or more than one. Choose one FIT file",
        ),
        (b"a made-up line of text\n" * 9, "This is not a FIT file"),
        (b"", "This is not a FIT file"),
        (run()[:-9], "This file is damaged and could not be read"),
        (a_workout(), "This FIT file is not a recorded activity"),
        (fit_file([file_id(), record(0), activity()]), "This file holds no recording"),
    ],
    ids=["two files", "text", "nothing", "cut short", "a workout", "no session"],
)
def test_a_file_that_cannot_be_read_is_refused_and_writes_nothing(
    people: TwoAccounts, data: bytes, sentence: str
) -> None:
    before = every_row(people.engine)

    assert refused(people.owner, data) == (422, sentence)

    assert every_row(people.engine) == before


@pytest.mark.parametrize("packed", [False, True], ids=["as sent", "once unpacked"])
def test_a_file_too_large_is_refused_and_writes_nothing(
    people: TwoAccounts, monkeypatch: pytest.MonkeyPatch, packed: bool
) -> None:
    assert activity_files.LARGEST_FILE_BYTES == 10 * 1024 * 1024
    data = trainer_ride()
    given = gzip.compress(data) if packed else data
    before = every_row(people.engine)

    monkeypatch.setattr(activity_files, "LARGEST_FILE_BYTES", len(data) - 1)
    assert len(given) < len(data) or not packed
    assert refused(people.owner, given) == (422, "This file is too large")
    assert every_row(people.engine) == before

    monkeypatch.setattr(activity_files, "LARGEST_FILE_BYTES", len(data))
    send(people.owner, given)


@pytest.mark.parametrize("length", [None, "4096"], ids=["no length said", "a length too small"])
def test_a_body_past_the_limit_is_not_read_to_its_end(
    people: TwoAccounts, monkeypatch: pytest.MonkeyPatch, length: str | None
) -> None:
    monkeypatch.setattr(activity_files, "LARGEST_FILE_BYTES", 10_000)
    pieces, status = _pieces_taken(people, length)

    # Three pieces of 4,096 are past 10,000; a thousand were on their way.
    assert (pieces, status) == (3, 422)


def test_a_body_that_says_it_is_past_the_limit_is_not_read_at_all(
    people: TwoAccounts, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(activity_files, "LARGEST_FILE_BYTES", 10_000)

    assert _pieces_taken(people, "10001") == (0, 422)


def test_before_there_is_an_athlete_nothing_is_read(people: TwoAccounts) -> None:
    unbind(people)
    before = every_row(people.engine)

    assert refused(people.second, run()) == (
        409,
        "Sync with Intervals.icu once before you add a file",
    )
    assert _pieces_taken(people, None, client=people.second) == (0, 409)
    assert every_row(people.engine) == before


def _pieces_taken(
    people: TwoAccounts, length: str | None, *, client: TestClient | None = None
) -> tuple[int, int]:
    """How many pieces of 4,096 bytes of an endless body are taken, and the status answered.

    Asked of the application itself, since a test's client puts a body together first.
    """
    cookies = (client or people.owner).cookies
    headers = [(b"cookie", "; ".join(f"{name}={cookies[name]}" for name in cookies).encode())]
    if length is not None:
        headers.append((b"content-length", length.encode()))
    taken = 0
    answered: list[int] = []

    async def receive() -> dict[str, Any]:
        nonlocal taken
        taken += 1
        assert taken < 1000, "it read on"
        return {"type": "http.request", "body": bytes(4096), "more_body": True}

    async def answer(message: Any) -> None:
        if message["type"] == "http.response.start":
            answered.append(message["status"])

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": FILES,
        "raw_path": FILES.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": headers,
        "client": ("testclient", 1),
        "server": ("testserver", 80),
    }
    asyncio.run(people.app(scope, receive, answer))
    (status,) = answered
    return taken, status


def test_a_recording_of_the_future_is_refused_with_the_whole_file(people: TwoAccounts) -> None:
    before = every_row(people.engine)
    # The triathlon's run starts 30 seconds after the swim: the run alone is past the bound.
    people.app.state.clock = lambda: START - timedelta(hours=24) + timedelta(seconds=20)

    assert refused(people.owner, triathlon()) == (
        422,
        "This recording starts in the future. Check the clock of the device",
    )
    assert every_row(people.engine) == before

    people.app.state.clock = lambda: START - timedelta(hours=24) + timedelta(seconds=30)
    assert len(send(people.owner, triathlon())["activities"]) == 3


def test_a_file_waits_for_no_sync(people: TwoAccounts) -> None:
    before = every_row(people.engine)

    with held(people, "intervals-sync"):
        assert refused(people.owner, run()) == (409, "A sync is already running")
        # Another athlete's sync is not in the way.
        send(people.second, run())

    kept = every_row(people.engine)
    assert [one for one in kept["activity"] if people.owner_id in one] == []
    assert before["activity"] == []


def test_one_file_is_read_at_a_time(people: TwoAccounts, monkeypatch: pytest.MonkeyPatch) -> None:
    reading = threading.Event()
    both_reading = threading.Event()
    go_on = threading.Event()
    at_once: list[int] = []
    inside = 0

    def slow(data: bytes, timezone: str) -> tuple[fit.Recording, ...]:
        nonlocal inside
        inside += 1
        at_once.append(inside)
        (reading if inside == 1 else both_reading).set()
        go_on.wait(10)
        inside -= 1
        return fit.read_fit(data, timezone)

    monkeypatch.setattr(activity_files, "read_fit", slow)
    answers: list[int] = []
    threads = [
        threading.Thread(
            target=lambda client=client: answers.append(
                client.post(FILES, content=run()).status_code
            )
        )
        for client in (people.owner, people.second)
    ]
    for one in threads:
        one.start()
    assert reading.wait(10)
    # The rest of the application answers while a file is read.
    assert people.owner.get("/health").status_code == 200
    # Time enough for the other file to have come in and to be waiting.
    assert not both_reading.wait(1)
    go_on.set()
    for one in threads:
        one.join(20)

    assert (answers, at_once) == ([200, 200], [1, 1])


# --- an upload removed -------------------------------------------------------------------------


def test_a_removed_upload_leaves_nothing(people: TwoAccounts) -> None:
    before = every_row(people.engine)
    (stored,) = send(people.owner, pool_swim())["activities"]
    said = people.owner.post(f"/api/v1/activities/{stored['id']}/dedup", json={"choice": "counts"})
    assert said.is_success
    with_it = every_row(people.engine)
    for table in ("activity", "activity_stream", "activity_lap", "dedup_choice", "daily_load"):
        assert with_it[table], table

    removed = people.owner.delete(f"/api/v1/activities/{stored['id']}")

    assert (removed.status_code, removed.content) == (204, b"")
    assert every_row(people.engine) == before
    # Again, it is not there.
    again = people.owner.delete(f"/api/v1/activities/{stored['id']}")
    assert (again.status_code, again.json()) == (404, NOT_FOUND)
    assert send(people.owner, pool_swim())["activities"][0]["created"]


def test_the_total_of_the_day_is_what_it_was(people: TwoAccounts) -> None:
    send(people.owner, run())
    before = load_of_the_day(people)
    (stored,) = send(people.owner, trainer_ride())["activities"]
    assert load_of_the_day(people) > before

    assert people.owner.delete(f"/api/v1/activities/{stored['id']}").status_code == 204

    assert load_of_the_day(people) == before


def test_a_removed_upload_leaves_its_place_to_the_other_recording(people: TwoAccounts) -> None:
    kept, better = (
        send(people.owner, data)["activities"][0]["id"]
        for data in (run(), fit_file(_the_run_a_second_longer()))
    )
    assert [page(people.owner, one)["counts"] for one in (kept, better)] == [False, True]

    assert people.owner.delete(f"/api/v1/activities/{better}").status_code == 204

    left = page(people.owner, kept)
    assert (left["counts"], left["copies"], left["duplicate_group"]) == (True, [], None)


def _the_run_a_second_longer() -> list[Any]:
    return [
        file_id(),
        *(record(s, heart_rate=140, enhanced_speed=3.5, distance=3.5 * s) for s in range(8)),
        session("running", total_elapsed_time=7.0, total_timer_time=7.0, total_distance=24.5),
        activity(after(7)),
    ]


def test_the_part_of_a_triathlon_that_was_removed_comes_back_alone(people: TwoAccounts) -> None:
    swim, a_ride, a_run = send(people.owner, triathlon())["activities"]
    assert people.owner.delete(f"/api/v1/activities/{a_run['id']}").status_code == 204

    again = send(people.owner, triathlon())["activities"]

    assert again[:2] == [{**swim, "created": False}, {**a_ride, "created": False}]
    assert again[2] == {**a_run, "id": again[2]["id"], "created": True}
    assert again[2]["id"] != a_run["id"]


def test_an_activity_of_intervals_is_never_removed(people: TwoAccounts) -> None:
    with Session(people.engine, expire_on_commit=False) as stored:
        athlete = stored.get_one(Athlete, people.owner_id)
    theirs = add(people.engine, athlete)
    gone = add(people.engine, athlete, at="19:00:00", deleted_at=NOW)
    before = every_row(people.engine)

    said = people.owner.delete(f"/api/v1/activities/{theirs.id}")
    assert (said.status_code, said.json()["detail"]) == (
        409,
        "This activity comes from Intervals.icu. Delete it there",
    )
    # One gone from there is shown nowhere, and is not found.
    said = people.owner.delete(f"/api/v1/activities/{gone.id}")
    assert (said.status_code, said.json()) == (404, NOT_FOUND)
    assert every_row(people.engine) == before


def test_nothing_is_removed_while_a_sync_runs(people: TwoAccounts) -> None:
    (stored,) = send(people.owner, run())["activities"]

    with held(people, "intervals-sync"):
        said = people.owner.delete(f"/api/v1/activities/{stored['id']}")

    assert (said.status_code, said.json()["detail"]) == (409, "A sync is already running")
    assert page(people.owner, stored["id"])["counts"]


@pytest.mark.parametrize("work", ["athlete-model", "athlete-activity-load"])
def test_a_removal_waits_for_the_numbers_and_the_loads(people: TwoAccounts, work: str) -> None:
    """Both read an activity and then write it: gone in between, theirs would fail."""
    (stored,) = send(people.owner, run())["activities"]
    answers: list[int] = []
    removing = threading.Thread(
        target=lambda: answers.append(
            people.owner.delete(f"/api/v1/activities/{stored['id']}").status_code
        )
    )

    with held(people, work):
        removing.start()
        removing.join(0.5)
        assert removing.is_alive()
    removing.join(10)

    assert answers == [204]


# --- whose it is ------------------------------------------------------------------------------


def test_each_account_has_its_own_uploads(people: TwoAccounts) -> None:
    (mine,) = send(people.owner, run())["activities"]
    # The same file of another athlete is another activity.
    (theirs,) = send(people.second, run())["activities"]
    assert (theirs["created"], theirs["id"] != mine["id"]) == (True, True)
    before = every_row(people.engine)

    # The same while the owner's sync runs: a refusal for it would tell the run is there.
    with held(people, "intervals-sync"):
        answers = [
            ask(f"/api/v1/activities/{mine['id']}")
            for ask in (people.second.get, people.second.delete)
        ]

    assert [(one.status_code, one.json()) for one in answers] == [(404, NOT_FOUND)] * 2
    assert every_row(people.engine) == before


def test_an_account_with_no_athlete_removes_nothing(people: TwoAccounts) -> None:
    (mine,) = send(people.owner, run())["activities"]
    unbind(people)

    said = people.second.delete(f"/api/v1/activities/{mine['id']}")

    assert (said.status_code, said.json()) == (404, NOT_FOUND)


def test_both_routes_need_a_login(people: TwoAccounts) -> None:
    anonymous = TestClient(people.app)

    assert anonymous.post(FILES, content=run()).status_code == 401
    assert anonymous.delete(f"/api/v1/activities/{uuid.uuid7()}").status_code == 401


# --- what is said of a file --------------------------------------------------------------------


def test_nothing_of_a_file_is_logged(people: TwoAccounts, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    name = "a made-up name of a file"
    data = ride()

    (stored,) = send(people.owner, zipped({f"{name}.fit": data}))["activities"]
    refused(people.owner, zipped({f"{name}.fit": data[:-9]}))
    refused(people.owner, zipped({f"{name}.fit": data, "b.fit": data}))
    assert people.owner.delete(f"/api/v1/activities/{stored['id']}").status_code == 204

    for told in (
        name,
        hashlib.sha256(data).hexdigest(),
        str(LATITUDE),
        str(LONGITUDE),
        str(SERIAL_NUMBER),
        START.isoformat(),
        str(START.date()),
        "40.75",
        "FIT",
    ):
        assert told not in caplog.text
    assert datetime.combine(DAY, time(6, 30), tzinfo=UTC) == START
