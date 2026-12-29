"""The stand-in for Garmin itself, read with the real client, and that no test goes past it."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import httpx2
import pytest
from pydantic import SecretStr

from app.ingestion.garmin import Answer, ErrorKind, GarminError, GarminReads, Outcome
from app.main import create_app
from tests.conftest import GarminGuard, make_settings
from tests.ingestion.fake_garmin import Call, FakeGarmin

NOW = datetime(2026, 5, 12, 15, 0, tzinfo=UTC)
FIRST, LAST = date(2026, 4, 29), date(2026, 5, 12)
KEY = SecretStr("made-up-garmin-key")
TOKEN = SecretStr("made-up-token")
FILE = b"PK, a made-up file of some length"


@pytest.fixture
def garmin() -> Iterator[FakeGarmin]:
    garmin = FakeGarmin(now=NOW)
    yield garmin
    assert garmin.violations == [], f"Garmin saw violations: {garmin.violations}"


@pytest.fixture
def reads(garmin: FakeGarmin) -> GarminReads:
    return garmin.open(TOKEN)


def test_a_test_cannot_reach_garmin(garmin_guard: GarminGuard) -> None:
    app = create_app(make_settings())

    with pytest.raises(AssertionError, match="a test reached Garmin"):
        app.state.ask_garmin(KEY)
    with pytest.raises(AssertionError, match="a test reached Garmin"):
        app.state.open_garmin(TOKEN)

    # Whoever catches those, the test fails when it ends.
    with pytest.raises(AssertionError, match="by ask_for_a_token, GarminReads"):
        garmin_guard.check()
    garmin_guard.reached.clear()


@pytest.mark.parametrize(
    ("method", "path", "token", "said"),
    [
        ("DELETE", "/download-service/files/activity/1", TOKEN, "only reads"),
        ("GET", "/another-service/anything", TOKEN, "not a call Garmin knows"),
        (
            "GET",
            "/download-service/files/activity/1",
            SecretStr("another-token"),
            "not with a token",
        ),
    ],
)
def test_a_call_that_must_never_be_made_is_kept_and_raised(
    garmin: FakeGarmin, method: str, path: str, token: SecretStr, said: str
) -> None:
    garmin.open(TOKEN)
    bearing = {"Authorization": f"Bearer {token.get_secret_value()}"}

    with pytest.raises(AssertionError, match=said):
        garmin.handle(httpx2.Request(method, f"https://garmin.test{path}", headers=bearing))

    (kept,) = garmin.violations
    assert said in kept
    assert token.get_secret_value() not in kept
    garmin.violations.clear()


def test_it_keeps_the_token_of_each_reads_it_opened(garmin: FakeGarmin) -> None:
    _, granted = garmin.ask(KEY)
    assert granted is not None

    garmin.open(TOKEN)
    garmin.open(granted.value)

    assert garmin.opened_with == [TOKEN, granted.value]


def test_the_list_comes_in_pages_of_20_and_ends_with_an_empty_one(
    garmin: FakeGarmin, reads: GarminReads
) -> None:
    for number in range(1, 41):
        garmin.add_workout(number, NOW - timedelta(hours=number), 1800, file=None)

    found = reads.activities(FIRST, LAST)

    assert [one.garmin_id for one in found] == list(range(1, 41))
    assert (found[0].start, found[0].elapsed_seconds) == (NOW - timedelta(hours=1), 1800)
    assert garmin.requests == ["list", "list", "list"]
    # The real client holds its second between two, on the stand-in's clock.
    assert garmin.clock() == 2.0


def test_the_list_holds_the_days_asked_for_by_the_local_start(
    garmin: FakeGarmin, reads: GarminReads
) -> None:
    midnight = datetime(2026, 4, 29, tzinfo=UTC)
    garmin.add_workout(1, midnight, 60, file=None)
    garmin.add_workout(2, midnight - timedelta(minutes=30), 60, file=None)
    garmin.add_workout(
        3, midnight - timedelta(minutes=30), 60, file=None, startTimeLocal="2026-04-29 00:30:00"
    )

    assert {one.garmin_id for one in reads.activities(FIRST, LAST)} == {1, 3}


def test_an_item_of_the_list_can_be_changed_by_garmins_names(
    garmin: FakeGarmin, reads: GarminReads
) -> None:
    garmin.add_workout(1, NOW, 60, file=None, parentId=7, manualActivity=True, elapsedDuration=None)

    (one,) = reads.activities(FIRST, LAST)

    assert (one.parent_id, one.manual, one.elapsed_seconds) == (7, True, None)


def test_a_file_comes_as_given_and_a_workout_without_one_is_a_404(
    garmin: FakeGarmin, reads: GarminReads
) -> None:
    garmin.add_workout(1, NOW, 60, file=FILE)
    garmin.add_workout(2, NOW, 60, file=None)

    assert reads.activity_file(1) == FILE
    assert reads.activity_file(2) is None
    assert reads.activity_file(3) is None
    assert garmin.requests == ["file 1", "file 2", "file 3"]


def test_the_nights_hold_what_was_given_and_nothing_for_what_was_not(
    garmin: FakeGarmin, reads: GarminReads
) -> None:
    whole, bare, outside = LAST, LAST - timedelta(days=1), FIRST - timedelta(days=1)
    garmin.add_night(whole, sleep_seconds=25_200, hrv=61, resting=44)
    garmin.add_night(bare, sleep_seconds=None, hrv=None, resting=None)
    garmin.add_night(outside, sleep_seconds=25_200, hrv=61, resting=44)

    sleep, hrv = reads.sleep(FIRST, LAST), reads.hrv(FIRST, LAST)

    assert {day: night.seconds for day, night in sleep.items()} == {whole: 25_200}
    assert {day: night.last_night_avg for day, night in hrv.items()} == {whole: 61}
    assert reads.summary_resting(FIRST, LAST) == {whole: 44}
    assert garmin.requests == ["sleep", "hrv", "summaries"]


def test_a_token_is_granted_and_lasts_a_day(garmin: FakeGarmin) -> None:
    answer, token = garmin.ask(KEY)

    assert answer == Answer("granted", 200)
    assert token is not None
    assert token.expires_at == NOW + timedelta(days=1)
    assert garmin.requests == ["token"]
    assert garmin.open(token.value).activities(FIRST, LAST) == []


@pytest.mark.parametrize(
    ("status", "outcome"),
    [(401, "wrong_key"), (429, "rate_limited"), (500, "refused"), (None, "unreachable")],
)
def test_the_token_can_be_refused(garmin: FakeGarmin, status: int | None, outcome: Outcome) -> None:
    garmin.fail("token", status)

    assert garmin.ask(KEY) == (Answer(outcome, status), None)


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (401, "unauthorized"),
        (403, "other"),
        (429, "rate_limited"),
        (500, "other"),
        (503, "unreachable"),
        (None, "unreachable"),
    ],
)
@pytest.mark.parametrize("call", ["list", "file", "sleep", "hrv", "summaries"])
def test_each_read_can_fail_by_its_status(
    garmin: FakeGarmin, reads: GarminReads, call: Call, status: int | None, kind: ErrorKind
) -> None:
    garmin.add_workout(1, NOW, 60, file=FILE)
    garmin.fail(call, status)

    with pytest.raises(GarminError) as raised:
        read(reads, call)

    assert (raised.value.kind, raised.value.status_code) == (kind, status)
    assert [one.split()[0] for one in garmin.requests] == [call]


def read(reads: GarminReads, call: Call) -> object:
    if call == "list":
        return reads.activities(FIRST, LAST)
    if call == "file":
        return reads.activity_file(1)
    if call == "sleep":
        return reads.sleep(FIRST, LAST)
    if call == "hrv":
        return reads.hrv(FIRST, LAST)
    return reads.summary_resting(FIRST, LAST)


def test_a_fault_can_be_of_one_file_and_last_a_number_of_times(
    garmin: FakeGarmin, reads: GarminReads
) -> None:
    garmin.add_workout(1, NOW, 60, file=FILE)
    garmin.add_workout(2, NOW, 60, file=FILE)
    garmin.fail("file", 503, garmin_id=1, times=2)

    assert reads.activity_file(2) == FILE
    for _ in range(2):
        with pytest.raises(GarminError):
            reads.activity_file(1)
    assert reads.activity_file(1) == FILE


@pytest.mark.parametrize(("seconds", "arrives"), [(29.0, True), (31.0, False)])
def test_a_slow_file_is_given_up_after_the_seconds_it_may_take(
    garmin: FakeGarmin, reads: GarminReads, seconds: float, arrives: bool
) -> None:
    garmin.add_workout(1, NOW, 60, file=FILE)
    garmin.slow(1, seconds)

    if arrives:
        assert reads.activity_file(1, within=30) == FILE
    else:
        with pytest.raises(GarminError) as raised:
            reads.activity_file(1, within=30)
        assert (raised.value.kind, raised.value.status_code) == ("unreachable", None)
    assert garmin.clock() == pytest.approx(seconds)
    # Unbounded, it takes as long as it takes.
    assert reads.activity_file(1) == FILE
