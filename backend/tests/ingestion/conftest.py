from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest

from app.ingestion.intervals import IntervalsClient
from tests.ingestion.fake import API_KEY, FakeIntervals
from tests.ingestion.fake_calendar import FakeCalendar


@pytest.fixture
def server() -> FakeIntervals:
    return FakeIntervals()


@pytest.fixture
def make_client(server: FakeIntervals) -> Callable[..., IntervalsClient]:
    def make(**options: Any) -> IntervalsClient:
        return IntervalsClient(
            API_KEY,
            transport=httpx2.MockTransport(server.handle),
            sleep=server.sleep,
            **options,
        )

    return make


@pytest.fixture
def client(make_client: Callable[..., IntervalsClient]) -> IntervalsClient:
    return make_client()


@pytest.fixture
def make_calendar() -> Iterator[Callable[..., FakeCalendar]]:
    """Makes stand-in calendars (FakeCalendar's arguments); at the end, none saw a violation.

    The calendar raises AssertionError for a call the application must never make,
    but the code under test may catch a broad exception and carry on, and then the
    raise alone goes unseen. The calendar also keeps each violation in its
    `violations` list, and this fixture fails the test in its teardown when any
    calendar it made has one. A test that makes a violation on purpose clears the
    list once it has checked it.
    """
    made: list[FakeCalendar] = []

    def make(**options: Any) -> FakeCalendar:
        calendar = FakeCalendar(**options)
        made.append(calendar)
        return calendar

    yield make
    for calendar in made:
        assert calendar.violations == [], f"the calendar saw violations: {calendar.violations}"
