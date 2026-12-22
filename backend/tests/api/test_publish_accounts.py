"""Publishing is the session's athlete's, with the key of the session's account and no other
(spec 5.6, 14.2, steps D1 and D2 of stage 5). The calendar is the stand-in's."""

import uuid
from collections.abc import Callable
from datetime import date, time

import httpx2
import pytest
from pydantic import SecretStr

from app.ingestion.intervals import IntervalsClient
from tests.accounts import TwoAccounts
from tests.api import test_publish as publishing
from tests.api.made_up_plans import store_plan
from tests.api.plan_side import at, everything, ok, refused, with_no_athlete
from tests.api.test_publish import MADE_AT, NO_KEY, NOW, THIS_MONDAY, WRITES_OFF, Weeks, easy
from tests.api.test_publish_outside import NO_SUCH_SESSION
from tests.ingestion.fake import API_KEY
from tests.ingestion.fake_calendar import FIRST_EVENT_ID, FakeCalendar

pytestmark = pytest.mark.db

calendar = publishing.calendar

RUN = "/api/v1/publish/run"
CHECK = "/api/v1/publish/check"
STATUS = "/api/v1/publish/status"
OUTSIDE = "/api/v1/publish/outside"

Make = Callable[..., TwoAccounts]


class Asked:
    """How many clients of Intervals.icu the application was handed."""

    def __init__(self) -> None:
        self.clients = 0


@pytest.fixture
def asked() -> Asked:
    return Asked()


@pytest.fixture
def make(make_two: Make, calendar: FakeCalendar, asked: Asked) -> Make:
    def made(*, writes: bool = True) -> TwoAccounts:
        two = make_two(intervals_api_key=API_KEY, allow_intervals_writes=writes)

        def factory(key: SecretStr) -> IntervalsClient:
            asked.clients += 1
            return IntervalsClient(
                key.get_secret_value(),
                transport=httpx2.MockTransport(calendar.handle),
                sleep=calendar.sleep,
                allow_writes=writes,
            )

        two.app.state.intervals_client_factory = factory
        at(two, NOW)
        return two

    return made


def their_ride(two: TwoAccounts) -> None:
    """A ride of the second athlete's on the 14th, which a publish would send."""
    store_plan(
        two.engine,
        two.second_id,
        THIS_MONDAY,
        [easy(date(2027, 1, 14), time(18, 0), 45, "Made-up ride of the second's")],
        made_at=MADE_AT,
    )


def test_the_status_counts_the_sessions_athletes_own(make: Make, calendar: FakeCalendar) -> None:
    two = make()
    Weeks(two.engine, two.owner_id)
    ok(two.owner.post(RUN))
    calendar.edit_as_the_athlete(FIRST_EVENT_ID, description="- 50m 56-75%")
    ok(two.owner.post(CHECK))
    owners = ok(two.owner.get(STATUS))
    assert (owners["unchanged"], owners["edited_outside"]) == (4, 1)

    theirs = ok(two.second.get(STATUS))
    assert (theirs["to_create"], theirs["unchanged"], theirs["cannot"]) == (0, 0, 0)
    assert (theirs["last_published_at"], theirs["checked_at"]) == (None, None)
    assert (theirs["outside"], theirs["race_legs"]) == ([], [])

    their_ride(two)
    assert ok(two.second.get(STATUS))["to_create"] == 1
    assert ok(two.owner.get(STATUS)) == owners


@pytest.mark.parametrize("something_to_send", [False, True])
def test_the_second_account_never_acts_with_the_owners_key(
    make: Make, asked: Asked, something_to_send: bool
) -> None:
    two = make()
    Weeks(two.engine, two.owner_id)
    if something_to_send:
        their_ride(two)
    before = everything(two.engine)

    # The second account has no key: refused once there is something to ask, as the owner is.
    if something_to_send:
        refused(two.second.post(RUN), 409, NO_KEY)
    else:
        assert ok(two.second.post(RUN))["created"] == 0
    assert ok(two.second.post(CHECK))["looked"] is False
    assert everything(two.engine) == before
    assert asked.clients == 0

    assert ok(two.owner.post(RUN))["created"] == 4


def test_with_writes_off_every_account_is_told_so(make: Make) -> None:
    two = make(writes=False)
    refused(two.owner.post(RUN), 409, WRITES_OFF)
    refused(two.second.post(RUN), 409, WRITES_OFF)


def test_a_session_edited_outside_is_answered_by_its_own_account_alone(
    make: Make, calendar: FakeCalendar
) -> None:
    two = make()
    weeks = Weeks(two.engine, two.owner_id)
    ok(two.owner.post(RUN))
    calendar.edit_as_the_athlete(FIRST_EVENT_ID, description="- 50m 56-75%")
    ok(two.owner.post(CHECK))
    before = everything(two.engine)

    said = {"answer": "overwrite"}
    refused(two.second.post(f"{OUTSIDE}/{weeks.a}", json=said), 404, NO_SUCH_SESSION)
    refused(two.second.post(f"{OUTSIDE}/{uuid.uuid4()}", json=said), 404, NO_SUCH_SESSION)
    assert everything(two.engine) == before
    ok(two.owner.post(f"{OUTSIDE}/{weeks.a}", json=said))


def test_an_account_with_no_athlete_answers_as_before_the_first_sync(
    make: Make, asked: Asked
) -> None:
    two = make()
    weeks = Weeks(two.engine, two.owner_id)
    nobody = with_no_athlete(two)
    before = everything(two.engine)

    status = ok(nobody.get(STATUS))
    assert (status["today"], status["to_create"], status["pending"]) == (None, 0, False)
    done = ok(nobody.post(RUN))
    assert (done["created"], done["looked"], done["look_failed"]) == (0, False, False)
    assert ok(nobody.post(CHECK))["looked"] is False
    said = {"answer": "overwrite"}
    refused(nobody.post(f"{OUTSIDE}/{weeks.a}", json=said), 404, NO_SUCH_SESSION)
    assert everything(two.engine) == before
    assert asked.clients == 0
