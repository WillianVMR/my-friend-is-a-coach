from collections.abc import Callable
from typing import Any

import httpx2
import pytest

from app.ingestion.intervals import IntervalsClient
from tests.ingestion.fake import API_KEY, FakeIntervals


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
