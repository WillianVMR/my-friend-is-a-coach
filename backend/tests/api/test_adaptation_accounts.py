"""The weekly report is written for and read by the session's athlete (5.6, step D1)."""

import uuid

import pytest
from sqlalchemy.orm import Session

from app.api.adaptation import NO_METHODOLOGY, NO_REPORT
from app.api.athlete import NO_ATHLETE
from app.athlete.inputs import set_planning
from tests.accounts import TwoAccounts
from tests.adaptation.test_report_store import MONDAY, NOW, POLARIZED, the_week
from tests.api.plan_side import at, everything, ok, refused, the_athlete_of, with_no_athlete

pytestmark = pytest.mark.db

REPORT = "/api/v1/adaptation/report"
RUN = "/api/v1/adaptation/run"
PLANNING = "/api/v1/adaptation/planning"
WEEK = {"week": MONDAY.isoformat()}


@pytest.fixture(autouse=True)
def now(two: TwoAccounts) -> None:
    at(two, NOW)


def judged(two: TwoAccounts, athlete_id: uuid.UUID) -> None:
    """The athlete's methodology chosen, and the week judged generated and ridden."""
    with Session(two.engine) as session, session.begin():
        set_planning(session, athlete_id, {"methodology_id": POLARIZED.methodology.id})
    the_week(two.engine, the_athlete_of(two, athlete_id))


def test_each_account_runs_and_reads_its_own_report(two: TwoAccounts) -> None:
    judged(two, two.owner_id)
    owners = ok(two.owner.post(RUN))["report"]
    before = everything(two.engine)

    refused(two.second.get(REPORT), 404, NO_REPORT)
    refused(two.second.get(REPORT, params=WEEK), 404, NO_REPORT)
    planning = ok(two.second.get(PLANNING))
    assert (planning["report"], planning["nothing"]["case"]) == (None, "no_methodology")
    refused(two.second.post(RUN), 409, NO_METHODOLOGY)
    assert everything(two.engine) == before

    judged(two, two.second_id)
    theirs = ok(two.second.post(RUN))
    assert theirs["stored"] is True
    assert theirs["report"]["id"] != owners["id"]
    assert ok(two.second.get(REPORT)) == theirs["report"]
    assert ok(two.owner.get(REPORT)) == owners
    assert ok(two.owner.get(PLANNING))["report"] == owners


def test_an_account_with_no_athlete_is_refused_as_before_the_first_sync(two: TwoAccounts) -> None:
    judged(two, two.owner_id)
    ok(two.owner.post(RUN))
    nobody = with_no_athlete(two)
    before = everything(two.engine)

    refused(nobody.get(REPORT), 404, NO_REPORT)
    refused(nobody.get(REPORT, params=WEEK), 404, NO_REPORT)
    refused(nobody.get(PLANNING), 409, NO_ATHLETE)
    refused(nobody.post(RUN), 409, NO_ATHLETE)
    assert everything(two.engine) == before
