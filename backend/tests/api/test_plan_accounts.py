"""Generate, the generated weeks and a planned session are the session's athlete's
(spec 5.6, step D1 of stage 5). Everything is made up, as in `tests/api/test_plan.py`."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.plan import NO_SUCH_SESSION
from app.db.models import Athlete
from app.methodology.loader import Installed
from app.planner.store import NOT_THE_REPORT
from tests.accounts import TwoAccounts
from tests.api.plan_side import at, everything, ok, refused, the_athlete_of, with_no_athlete
from tests.api.test_plan import (
    NOW,
    THRESHOLDS_FROM,
    a_threshold,
    synced,
    the_settings,
    the_template,
)
from tests.api.test_plan_adapted import NOW as ADAPTED_NOW
from tests.api.test_plan_adapted import the_history
from tests.planner import reference

pytestmark = pytest.mark.db

PLAN = "/api/v1/plan"
GENERATE = "/api/v1/plan/generate"
BRIEF = "/api/v1/plan/brief"
WEEKS = "/api/v1/plan/weeks"
SESSIONS = "/api/v1/plan/sessions"
RUN = "/api/v1/adaptation/run"
THE_WEEK = {"from": "2027-01-18", "to": "2027-01-24"}
SENT = {"week_start": "2027-01-18"}


@pytest.fixture(autouse=True)
def installed(two: TwoAccounts) -> None:
    at(two, NOW)
    two.app.state.methodologies = Installed([reference.polarized()])


def ready(
    two: TwoAccounts,
    athlete_id: uuid.UUID,
    synced_at: datetime = datetime(2027, 1, 13, 10, 0, tzinfo=UTC),
) -> None:
    """Give the athlete everything Generate needs, as `a_ready_athlete` does."""
    with Session(two.engine) as session, session.begin():
        athlete = session.get_one(Athlete, athlete_id)
        a_threshold(session, athlete.id, "ftp", 250.0, THRESHOLDS_FROM)
        a_threshold(session, athlete.id, "lthr", 160.0, THRESHOLDS_FROM)
        the_template(session, athlete)
        the_settings(session, athlete)
        synced(session, athlete.id, synced_at)


def ids(weeks: dict[str, Any]) -> set[str]:
    return {session["id"] for week in weeks["weeks"] for session in week["sessions"]}


def test_each_account_generates_and_reads_its_own_week(two: TwoAccounts) -> None:
    ready(two, two.owner_id)
    owners = ok(two.owner.post(GENERATE, json=SENT))
    owners_week = ok(two.owner.get(WEEKS, params=THE_WEEK))
    assert owners["plan"] is not None

    theirs = ok(two.second.get(PLAN))
    assert (theirs["plan"], theirs["next"]["planned"]) == (None, False)
    assert ok(two.second.get(WEEKS, params=THE_WEEK)) == {"weeks": []}

    # The week the owner has planned is still the second's to make, with nothing to replace.
    ready(two, two.second_id)
    ok(two.second.get(BRIEF, params=SENT))
    assert ok(two.second.post(GENERATE, json=SENT))["plan"] is not None
    their_week = ok(two.second.get(WEEKS, params=THE_WEEK))
    assert ids(their_week)
    assert not ids(their_week) & ids(owners_week)
    assert ok(two.owner.get(PLAN)) == owners
    assert ok(two.owner.get(WEEKS, params=THE_WEEK)) == owners_week


def test_what_the_owner_has_is_missing_for_the_second(two: TwoAccounts) -> None:
    ready(two, two.owner_id)
    ok(two.owner.get(BRIEF, params=SENT))
    before = everything(two.engine)

    missing = [one["sentence"] for one in ok(two.second.get(PLAN))["missing"]]
    assert "No methodology is chosen." in missing
    for response in (
        two.second.get(BRIEF, params=SENT),
        two.second.post(GENERATE, json=SENT),
    ):
        refused(response, 409, " ".join(missing).removesuffix("."))
    assert everything(two.engine) == before


def test_a_session_of_the_other_account_is_not_found(two: TwoAccounts) -> None:
    ready(two, two.owner_id)
    ok(two.owner.post(GENERATE, json=SENT))
    made = ids(ok(two.owner.get(WEEKS, params=THE_WEEK)))
    assert made

    for one in made:
        ok(two.owner.get(f"{SESSIONS}/{one}"))
        refused(two.second.get(f"{SESSIONS}/{one}"), 404, NO_SUCH_SESSION)
    refused(two.second.get(f"{SESSIONS}/{uuid.uuid4()}"), 404, NO_SUCH_SESSION)


def test_the_other_accounts_report_is_not_confirmed(two: TwoAccounts) -> None:
    at(two, ADAPTED_NOW)
    for athlete_id in (two.owner_id, two.second_id):
        ready(two, athlete_id, datetime(2027, 1, 18, 11, 0, tzinfo=UTC))
        the_history(two.engine, the_athlete_of(two, athlete_id))
    owners = ok(two.owner.post(RUN))["report"]["id"]
    before = everything(two.engine)

    sentence = NOT_THE_REPORT.removesuffix(".")
    for report in (owners, str(uuid.uuid4())):
        refused(two.second.post(GENERATE, json={**SENT, "report": report}), 409, sentence)
    assert everything(two.engine) == before
    ok(two.owner.post(GENERATE, json={**SENT, "report": owners}))


def test_an_account_with_no_athlete_reads_as_before_the_first_sync(two: TwoAccounts) -> None:
    ready(two, two.owner_id)
    ok(two.owner.post(GENERATE, json=SENT))
    one = min(ids(ok(two.owner.get(WEEKS, params=THE_WEEK))))
    nobody = with_no_athlete(two)
    before = everything(two.engine)

    answer = ok(nobody.get(PLAN))
    assert (answer["athlete"], answer["next"], answer["plan"]) == (False, None, None)
    assert ok(nobody.get(WEEKS, params=THE_WEEK)) == {"weeks": []}
    refused(nobody.get(f"{SESSIONS}/{one}"), 404, NO_SUCH_SESSION)
    refused(nobody.get(BRIEF, params=SENT), 409, NO_ATHLETE)
    refused(nobody.post(GENERATE, json=SENT), 409, NO_ATHLETE)
    assert everything(two.engine) == before
