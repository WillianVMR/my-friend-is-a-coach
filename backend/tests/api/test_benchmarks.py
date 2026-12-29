"""The routes of the benchmark ride's series (step B2), with two accounts.

Every FTP and day here is made up. It is noon on Tuesday 1 December 2026 where the athletes
live, in São Paulo, three hours behind UTC. 70% of 250 W is 175, of 230 W is 161.
"""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.athlete.benchmark_series import FTP_MOVED_NOTE, RIDE_CHANGED_NOTE
from app.db.models import BenchmarkSeries, Threshold
from tests.accounts import TwoAccounts
from tests.api.unbound import NO_ATHLETE, unbind

pytestmark = pytest.mark.db

NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
LATER = datetime(2026, 12, 20, 15, 0, tzinfo=UTC)

SERIES = "/api/v1/benchmarks/series"
END = f"{SERIES}/end"
RIDE = {"id": "benchmark_ride", "name": "Benchmark ride"}
NO_FTP = {"detail": "Confirm your FTP before you start a series"}
NO_SERIES = {"detail": "No series is running"}


@pytest.fixture(autouse=True)
def noon(two: TwoAccounts) -> None:
    two.app.state.clock = lambda: NOW


def confirm_ftp(
    two: TwoAccounts, ftp: int, athlete_id: uuid.UUID, valid_from: date = date(2026, 12, 1)
) -> None:
    with Session(two.engine) as session, session.begin():
        session.add(
            Threshold(
                athlete_id=athlete_id,
                sport="bike",
                kind="ftp",
                value=ftp,
                source="manual",
                valid_from=valid_from,
                confirmed_at=NOW,
            )
        )


def said(answer: Any) -> dict[str, Any]:
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def stored(two: TwoAccounts) -> int:
    with Session(two.engine) as session:
        return session.scalar(select(func.count()).select_from(BenchmarkSeries)) or 0


def an_open_one(id_: str, **changed: Any) -> dict[str, Any]:
    return {
        "id": id_,
        "started_on": "2026-12-01",
        "ended_on": None,
        "ftp_w": 250,
        "steady_w": 175,
        "ftp_moved": False,
        "ride_changed": False,
        "takes_a_ride": True,
        "note": None,
    } | changed


def test_with_no_ftp_nothing_starts_and_the_reason_is_said(two: TwoAccounts) -> None:
    assert said(two.owner.get(SERIES)) == {
        "benchmark": RIDE,
        "open": None,
        "earlier": [],
        "can_start": False,
        "no_ftp": "Confirm your FTP before you start a series.",
    }

    refused = two.owner.post(SERIES)
    assert (refused.status_code, refused.json()) == (409, NO_FTP)
    assert stored(two) == 0


def test_a_series_is_started_once_read_and_ended(two: TwoAccounts) -> None:
    confirm_ftp(two, 250, two.owner_id)

    first = said(two.owner.post(SERIES))

    assert first == {
        "benchmark": RIDE,
        "open": an_open_one(first["open"]["id"]),
        "earlier": [],
        "can_start": True,
        "no_ftp": None,
    }
    assert said(two.owner.post(SERIES)) == first == said(two.owner.get(SERIES))
    assert stored(two) == 1

    two.app.state.clock = lambda: LATER
    last = said(two.owner.post(END))
    assert (last["open"], last["can_start"]) == (None, True)
    assert last["earlier"] == [
        an_open_one(first["open"]["id"], ended_on="2026-12-20", takes_a_ride=False)
    ]
    refused = two.owner.post(END)
    assert (refused.status_code, refused.json()) == (409, NO_SERIES)
    assert said(two.owner.get(SERIES)) == last


def test_a_moved_ftp_is_said_and_a_new_series_takes_it(two: TwoAccounts) -> None:
    confirm_ftp(two, 250, two.owner_id)
    first = said(two.owner.post(SERIES))["open"]
    confirm_ftp(two, 230, two.owner_id, date(2026, 12, 15))
    two.app.state.clock = lambda: LATER

    assert said(two.owner.get(SERIES))["open"] == an_open_one(
        first["id"], ftp_moved=True, note=FTP_MOVED_NOTE
    )

    after = said(two.owner.post(SERIES))
    assert after["open"] == an_open_one(
        after["open"]["id"], started_on="2026-12-20", ftp_w=230, steady_w=161
    )
    # An ended one has no note.
    assert after["earlier"] == [
        an_open_one(first["id"], ended_on="2026-12-20", ftp_moved=True, takes_a_ride=False)
    ]


def test_a_changed_ride_is_said_and_takes_no_ride(two: TwoAccounts) -> None:
    confirm_ftp(two, 250, two.owner_id)
    first = said(two.owner.post(SERIES))["open"]
    with Session(two.engine) as session, session.begin():
        session.execute(update(BenchmarkSeries).values(ride_sha256="ab" * 32))

    assert said(two.owner.get(SERIES))["open"] == an_open_one(
        first["id"], ride_changed=True, takes_a_ride=False, note=RIDE_CHANGED_NOTE
    )
    assert said(two.owner.post(SERIES))["open"]["id"] != first["id"]


def test_the_watts_said_are_the_stored_ones(two: TwoAccounts) -> None:
    """Open and ended alike: 172 W, which 70% of 250 W is not."""
    confirm_ftp(two, 250, two.owner_id)
    said(two.owner.post(SERIES))
    with Session(two.engine) as session, session.begin():
        session.execute(update(BenchmarkSeries).values(steady_w=172))

    assert said(two.owner.get(SERIES))["open"]["steady_w"] == 172
    (earlier,) = said(two.owner.post(END))["earlier"]
    assert (earlier["ftp_w"], earlier["steady_w"]) == (250, 172)


def test_the_day_is_the_athletes_and_not_the_servers(two: TwoAccounts) -> None:
    """At 01:00 UTC on the 2nd it is still the 1st in São Paulo."""
    two.app.state.clock = lambda: datetime(2026, 12, 2, 1, 0, tzinfo=UTC)
    confirm_ftp(two, 250, two.owner_id)

    assert said(two.owner.post(SERIES))["open"]["started_on"] == "2026-12-01"


def test_two_starts_at_once_store_one(two: TwoAccounts) -> None:
    confirm_ftp(two, 250, two.owner_id)

    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(lambda _: said(two.owner.post(SERIES)), range(2)))

    assert answers[0] == answers[1]
    assert stored(two) == 1


def test_another_athletes_series_is_never_listed_started_over_or_ended(two: TwoAccounts) -> None:
    confirm_ftp(two, 250, two.owner_id)
    mine = said(two.owner.post(SERIES))

    def untouched() -> bool:
        return said(two.owner.get(SERIES)) == mine

    theirs = said(two.second.get(SERIES))
    assert (theirs["open"], theirs["earlier"], theirs["can_start"]) == (None, [], False)
    assert two.second.post(END).json() == NO_SERIES
    assert untouched()

    confirm_ftp(two, 230, two.second_id)
    assert said(two.second.post(SERIES))["open"]["steady_w"] == 161
    assert untouched()
    assert said(two.second.post(END))["open"] is None
    assert untouched()


def test_an_account_with_no_athlete_reads_none_and_writes_nothing(two: TwoAccounts) -> None:
    unbind(two)

    read = said(two.second.get(SERIES))
    assert (read["open"], read["earlier"], read["can_start"]) == (None, [], False)
    for path in (SERIES, END):
        refused = two.second.post(path)
        assert (refused.status_code, refused.json()) == (409, NO_ATHLETE)


@pytest.mark.parametrize(
    ("language", "name", "beside", "refusal"),
    [
        (
            "pt",
            "Pedal de referência",
            "Confirme seu FTP antes de iniciar uma série de referência.",
            "Nenhuma série de referência está em andamento",
        ),
        (
            "es",
            "Sesión de referencia en bici",
            "Confirma tu FTP antes de empezar una serie de referencia.",
            "No hay ninguna serie de referencia en curso",
        ),
    ],
)
def test_the_sentences_are_in_the_language_asked_for(
    two: TwoAccounts, language: str, name: str, beside: str, refusal: str
) -> None:
    asked = {"Accept-Language": language}

    read = said(two.owner.get(SERIES, headers=asked))
    assert (read["benchmark"]["name"], read["no_ftp"]) == (name, beside)
    assert two.owner.post(SERIES, headers=asked).json() == {"detail": beside.removesuffix(".")}
    assert two.owner.post(END, headers=asked).json() == {"detail": refusal}


@pytest.mark.parametrize("path", [SERIES, END])
def test_no_session_no_series(two: TwoAccounts, path: str) -> None:
    stranger = TestClient(two.app)

    assert stranger.get(SERIES).status_code == 401
    assert stranger.post(path).status_code == 401
