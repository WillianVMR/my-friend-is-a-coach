"""The account's Intervals.icu key: read, saved and removed (spec 5.6, step D2 of stage 5).

Every key, secret and athlete here is made up, and Intervals.icu is a stand-in.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.api.intervals_key import MAX_KEY_LENGTH
from app.db.models import Account, Athlete
from app.main import create_app
from tests.accounts import SECOND, SECOND_ACCOUNT, TwoAccounts, logged_in
from tests.api.two_keys import (
    CREDENTIALS_KEY,
    KEY,
    OWNERS_ID,
    OWNERS_KEY,
    SECONDS_ID,
    SECONDS_KEY,
    TwoAtIntervals,
    type_a_key,
)
from tests.api.unbound import unbind
from tests.conftest import make_settings

pytestmark = pytest.mark.db

CONNECTION = "/api/v1/intervals/connection"
STATUS = "/api/v1/sync/status"
NOW = datetime(2026, 12, 20, 18, 4, 11, tzinfo=UTC)

NONE = {"connected": False, "source": None, "set_at": None, "can_store": True}
SERVER = {**NONE, "connected": True, "source": "server"}
TYPED = {
    "connected": True,
    "source": "typed",
    "set_at": "2026-12-20T18:04:11Z",
    "can_store": True,
}

BAD_LENGTH = {"detail": "The API key is empty or too long."}
CANNOT_STORE = {"detail": "This server cannot store keys: CREDENTIALS_KEY is not set."}
NOT_ACCEPTED = {"detail": "Intervals.icu did not accept this API key. Nothing was stored."}
ANOTHER_ATHLETES = {
    "detail": "This API key belongs to another Intervals.icu athlete than this account's. "
    "Nothing was stored."
}


@pytest.fixture
def there() -> TwoAtIntervals:
    return TwoAtIntervals()


@pytest.fixture
def make(make_two: Callable[..., TwoAccounts], there: TwoAtIntervals) -> Callable[..., TwoAccounts]:
    """Both accounts, the server able to store keys and holding the owner's; each athlete has
    its Intervals.icu id."""

    def made(**settings: object) -> TwoAccounts:
        values: dict[str, object] = {
            "credentials_key": CREDENTIALS_KEY,
            "intervals_api_key": OWNERS_KEY,
            **settings,
        }
        two = make_two(**values)
        two.app.state.clock = lambda: NOW
        there.behind(two.app)
        with Session(two.engine) as session, session.begin():
            session.get_one(Athlete, two.owner_id).intervals_athlete_id = OWNERS_ID
            session.get_one(Athlete, two.second_id).intervals_athlete_id = SECONDS_ID
        return two

    return made


@pytest.fixture
def two(make: Callable[..., TwoAccounts]) -> TwoAccounts:
    return make()


def stored(engine: Engine) -> dict[str, tuple[bytes | None, datetime | None]]:
    with Session(engine) as session:
        return {
            row.name: (row.intervals_key_sealed, row.intervals_key_set_at)
            for row in session.scalars(select(Account))
        }


def assert_nothing_stored(engine: Engine) -> None:
    assert set(stored(engine).values()) == {(None, None)}


# --- the connection ------------------------------------------------------------------------


@pytest.mark.parametrize(("method", "path"), [("GET", CONNECTION), ("PUT", KEY), ("DELETE", KEY)])
def test_the_three_routes_need_the_session(two: TwoAccounts, method: str, path: str) -> None:
    two.second.cookies.clear()
    refused = two.second.request(method, path, json={"api_key": SECONDS_KEY})

    assert refused.status_code == 401
    assert_nothing_stored(two.engine)


def test_the_servers_key_is_the_owners_alone(two: TwoAccounts, there: TwoAtIntervals) -> None:
    answer = two.owner.get(CONNECTION)

    assert (answer.status_code, answer.json()) == (200, SERVER)
    assert answer.headers["cache-control"] == "no-store"
    assert two.second.get(CONNECTION).json() == NONE
    assert there.asked == []


def test_an_account_saves_a_key_and_is_connected_with_it(
    two: TwoAccounts, there: TwoAtIntervals
) -> None:
    saved = two.second.put(KEY, json={"api_key": f"  {SECONDS_KEY}\n"})

    assert (saved.status_code, saved.json()) == (200, TYPED)
    assert saved.headers["cache-control"] == "no-store"
    # One read, of the profile, with the key as typed but for the spaces around it.
    assert there.asked == [(SECONDS_KEY, "/api/v1/athlete/0")]
    assert two.second.get(CONNECTION).json() == TYPED
    assert two.second.get(STATUS).json()["configured"] is True
    assert two.owner.get(CONNECTION).json() == SERVER


def test_an_account_with_no_athlete_yet_saves_its_key(two: TwoAccounts) -> None:
    unbind(two)
    with Session(two.engine) as session, session.begin():
        session.delete(session.get_one(Athlete, two.second_id))

    assert two.second.put(KEY, json={"api_key": SECONDS_KEY}).json() == TYPED


def test_an_athlete_with_no_intervals_id_takes_any_athletes_key(two: TwoAccounts) -> None:
    with Session(two.engine) as session, session.begin():
        session.get_one(Athlete, two.second_id).intervals_athlete_id = None

    assert two.second.put(KEY, json={"api_key": SECONDS_KEY}).json() == TYPED


def test_a_key_saved_twice_is_the_same_answer(two: TwoAccounts) -> None:
    first = two.second.put(KEY, json={"api_key": SECONDS_KEY})
    again = two.second.put(KEY, json={"api_key": SECONDS_KEY})

    assert (again.status_code, again.json()) == (200, first.json())


def test_a_removed_key_leaves_the_owner_the_servers_and_the_second_none(two: TwoAccounts) -> None:
    type_a_key(two, OWNERS_KEY, second=False)
    type_a_key(two, SECONDS_KEY)

    for _ in range(2):  # Removing when none is stored is the same answer.
        removed = two.owner.delete(KEY)
        assert (removed.status_code, removed.json()) == (200, SERVER)
        removed = two.second.delete(KEY)
        assert (removed.status_code, removed.json()) == (200, NONE)

    assert_nothing_stored(two.engine)
    assert two.second.get(STATUS).json()["configured"] is False
    # Its data stays, and so does its athlete.
    with Session(two.engine) as session:
        rows = {row.name: row.athlete_id for row in session.scalars(select(Account))}
    assert rows[SECOND] == two.second_id


def test_a_key_that_no_longer_opens_reads_as_none_and_the_owner_falls_back(
    two: TwoAccounts, migrated_database: str
) -> None:
    type_a_key(two, OWNERS_KEY, second=False)
    type_a_key(two, SECONDS_KEY)
    changed = create_app(
        make_settings(
            database_url=migrated_database,
            accounts=SECOND_ACCOUNT,
            credentials_key=CREDENTIALS_KEY + "-changed",
            intervals_api_key=OWNERS_KEY,
        )
    )

    assert logged_in(changed).get(CONNECTION).json() == SERVER
    second = logged_in(changed, second=True)
    assert second.get(CONNECTION).json() == NONE
    assert second.get(STATUS).json()["configured"] is False
    changed.state.engine.dispose()


# --- refusals, each storing nothing --------------------------------------------------------


@pytest.mark.parametrize("typed", ["", "   ", "k" * (MAX_KEY_LENGTH + 1)])
def test_a_key_that_is_empty_or_too_long_is_refused(
    two: TwoAccounts, there: TwoAtIntervals, typed: str
) -> None:
    refused = two.second.put(KEY, json={"api_key": typed})

    assert (refused.status_code, refused.json()) == (422, BAD_LENGTH)
    assert there.asked == []
    assert_nothing_stored(two.engine)


@pytest.mark.parametrize(
    "body",
    [
        {"key": SECONDS_KEY},
        {"api_key": [SECONDS_KEY]},
        {"api_key": {"typed": SECONDS_KEY}},
        [SECONDS_KEY],
        SECONDS_KEY,
    ],
)
def test_a_body_that_is_not_a_key_is_refused_without_being_shown(
    two: TwoAccounts, body: Any
) -> None:
    refused = two.second.put(KEY, json=body)

    assert (refused.status_code, refused.json()) == (422, BAD_LENGTH)
    assert_nothing_stored(two.engine)


def test_a_server_with_no_credentials_key_stores_none_and_asks_nothing(
    make: Callable[..., TwoAccounts], there: TwoAtIntervals
) -> None:
    two = make(credentials_key=None)

    assert two.owner.get(CONNECTION).json() == {**SERVER, "can_store": False}
    refused = two.second.put(KEY, json={"api_key": SECONDS_KEY})

    assert (refused.status_code, refused.json()) == (409, CANNOT_STORE)
    assert there.asked == []
    assert_nothing_stored(two.engine)


@pytest.mark.parametrize("status", [401, 403])
def test_a_key_intervals_does_not_accept_is_refused_and_the_one_before_stays(
    two: TwoAccounts, there: TwoAtIntervals, status: int
) -> None:
    type_a_key(two, SECONDS_KEY)
    before = stored(two.engine)
    there.instead["made-up-key-typed-wrong"] = httpx2.Response(status, text="made up")

    refused = two.second.put(KEY, json={"api_key": "made-up-key-typed-wrong"})

    assert (refused.status_code, refused.json()) == (409, NOT_ACCEPTED)
    assert stored(two.engine) == before


@pytest.mark.parametrize("bound", [True, False], ids=["with an athlete", "with none"])
def test_a_key_of_the_athlete_another_account_holds_is_refused(
    two: TwoAccounts, bound: bool
) -> None:
    if not bound:
        unbind(two)

    refused = two.second.put(KEY, json={"api_key": OWNERS_KEY})

    assert (refused.status_code, refused.json()) == (409, ANOTHER_ATHLETES)
    assert_nothing_stored(two.engine)


def test_a_key_of_an_athlete_nobody_has_is_refused_for_an_account_with_another(
    two: TwoAccounts, there: TwoAtIntervals
) -> None:
    there.athletes["made-up-key-of-a-third"] = "i0003"

    refused = two.second.put(KEY, json={"api_key": "made-up-key-of-a-third"})

    assert (refused.status_code, refused.json()) == (409, ANOTHER_ATHLETES)
    assert_nothing_stored(two.engine)


@pytest.mark.parametrize(
    ("instead", "status", "detail", "wait"),
    [
        (httpx2.Response(500, text="made up"), 502, "Intervals.icu could not be reached", None),
        (httpx2.ReadTimeout("made up"), 502, "Intervals.icu could not be reached", None),
        (
            httpx2.Response(429, headers={"Retry-After": "370"}),
            503,
            "Intervals.icu rate limit reached",
            "370",
        ),
    ],
    ids=["down", "slow", "rate limited"],
)
def test_intervals_failing_answers_as_it_does_for_any_route(
    two: TwoAccounts,
    there: TwoAtIntervals,
    instead: httpx2.Response | Exception,
    status: int,
    detail: str,
    wait: str | None,
) -> None:
    there.instead[SECONDS_KEY] = instead

    refused = two.second.put(KEY, json={"api_key": SECONDS_KEY})

    assert (refused.status_code, refused.json()) == (status, {"detail": detail})
    assert refused.headers.get("retry-after") == wait
    assert_nothing_stored(two.engine)


# --- the key is nowhere but in the seal ------------------------------------------------------


def test_no_answer_and_no_log_line_holds_the_key(
    two: TwoAccounts, there: TwoAtIntervals, caplog: pytest.LogCaptureFixture
) -> None:
    there.instead["made-up-key-refused"] = httpx2.Response(401, text="made up")
    there.instead["made-up-key-down"] = httpx2.ConnectError("made up")
    typed = [SECONDS_KEY, OWNERS_KEY, "made-up-key-refused", "made-up-key-down"]
    typed.append("made-up-key-too-long-" * MAX_KEY_LENGTH)
    answers = []
    with caplog.at_level(logging.DEBUG):
        for key in typed:
            answers.append(two.second.put(KEY, json={"api_key": key}).text)
        answers.append(two.second.get(CONNECTION).text)
        answers.append(two.second.get(STATUS).text)

    for said in (*answers, caplog.text):
        assert "made-up-key" not in said
    with two.engine.connect() as connection:
        rows = connection.execute(text("select account::text from account")).scalars().all()
    assert "made-up-key" not in "".join(rows)


def test_no_database_connection_is_held_while_intervals_is_asked(
    two: TwoAccounts, there: TwoAtIntervals
) -> None:
    held: list[int] = []
    app: FastAPI = two.app
    answer = there.handle

    def watched(request: httpx2.Request) -> httpx2.Response:
        held.append(app.state.engine.pool.checkedout())
        return answer(request)

    there.handle = watched  # type: ignore[method-assign]
    there.behind(app)
    type_a_key(two, SECONDS_KEY)

    assert held == [0]
