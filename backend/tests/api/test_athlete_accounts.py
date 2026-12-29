"""The profile and the thresholds are the session's athlete's (spec 5.6, step D1 of stage 5).
Every value here is made up."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Athlete, Threshold
from tests.accounts import TwoAccounts
from tests.api.test_athlete import NOTHING_HOLDS, ride
from tests.api.unbound import NO_ATHLETE, NO_KEY, connect, unbind
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY

pytestmark = pytest.mark.db

PROFILE = "/api/v1/athlete"
# The two numbers of the conditions, none set.
NO_LINES: dict[str, Any] = {"hot_from_c": None, "altitude_from_m": None}
THRESHOLDS = f"{PROFILE}/thresholds"
PROPOSALS = f"{PROFILE}/threshold-proposals"
AT_INTERVALS = f"{THRESHOLDS}/intervals"
NOW = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
AN_FTP = {"sport": "bike", "kind": "ftp", "value": 250, "source": "manual"}


def test_each_account_saves_and_reads_its_own_profile(two: TwoAccounts) -> None:
    theirs = two.second.get(PROFILE).json()
    saved = two.owner.put(
        PROFILE,
        json={"sports": ["run"], "hr_weighting": 1.92, "hot_from_c": 28, "altitude_from_m": 1800},
    )

    assert saved.status_code == 200
    assert two.second.get(PROFILE).json() == theirs

    changed = two.second.put(PROFILE, json={"sports": ["swim"], "hr_weighting": 1.67, **NO_LINES})
    assert changed.json()["sports"] == ["swim"]
    assert two.owner.get(PROFILE).json() == saved.json()


def test_each_account_confirms_and_reads_its_own_thresholds(two: TwoAccounts) -> None:
    two.app.state.clock = lambda: NOW
    assert two.owner.post(THRESHOLDS, json=AN_FTP).status_code == 200
    mine = two.owner.get(THRESHOLDS).json()
    assert mine["thresholds"][0]["in_force"]["value"] == 250

    assert two.second.get(THRESHOLDS).json() == {
        "today": "2026-11-30",
        "thresholds": NOTHING_HOLDS,
    }
    assert two.second.post(THRESHOLDS, json={**AN_FTP, "value": 180}).status_code == 200

    assert two.owner.get(THRESHOLDS).json() == mine
    with Session(two.engine) as session:
        held = {one.athlete_id: one.value for one in session.scalars(select(Threshold))}
    assert held == {two.owner_id: 250, two.second_id: 180}


def test_the_proposals_come_from_the_accounts_own_rides(two: TwoAccounts) -> None:
    two.app.state.clock = lambda: NOW
    with Session(two.engine, expire_on_commit=False) as session:
        mine = session.get_one(Athlete, two.owner_id)
    ride(two.engine, mine, "2026-11-28", {1200: 250.0})

    assert two.owner.get(PROPOSALS).json()["proposals"][0]["rides"] == 1
    theirs = two.second.get(PROPOSALS).json()["proposals"][0]
    assert (theirs["rides"], theirs["waiting"], theirs["estimate"]) == (0, 0, None)


def test_only_the_owners_account_asks_what_intervals_icu_holds(
    make_two: Callable[..., TwoAccounts],
) -> None:
    two = make_two(intervals_api_key=API_KEY)
    server = connect(two)

    refused = two.second.get(AT_INTERVALS)
    assert (refused.status_code, refused.json()) == (409, NO_KEY)
    unbind(two)
    refused = two.second.get(AT_INTERVALS)
    assert (refused.status_code, refused.json()) == (409, NO_KEY)
    assert server.requests == []

    server.reply(payloads.SPORT_SETTINGS)
    assert two.owner.get(AT_INTERVALS).status_code == 200
    assert len(server.requests) == 1


def test_an_account_with_no_athlete_gets_what_there_is_before_the_first_sync(
    two: TwoAccounts,
) -> None:
    assert two.owner.post(THRESHOLDS, json=AN_FTP).status_code == 200
    unbind(two)

    empty: dict[str, Any] = {"timezone": None, "sports": [], "hr_weighting": None, **NO_LINES}
    assert two.second.get(PROFILE).json() == empty
    assert two.second.get(THRESHOLDS).json() == {"today": None, "thresholds": NOTHING_HOLDS}
    assert two.second.get(PROPOSALS).json() == {"today": None, "proposals": []}
    for refused in (
        two.second.put(PROFILE, json={"sports": ["run"], "hr_weighting": None, **NO_LINES}),
        two.second.post(THRESHOLDS, json=AN_FTP),
    ):
        assert (refused.status_code, refused.json()) == (409, NO_ATHLETE)
    with Session(two.engine) as session:
        assert session.scalar(select(func.count()).select_from(Threshold)) == 1
