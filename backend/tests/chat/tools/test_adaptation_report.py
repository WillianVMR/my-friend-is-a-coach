"""The tool `get_adaptation_report` (spec 13.3, 15.3; step 10 of stage 4).

Every report here is made up: the pure report of `tests.adaptation.test_report`, of the week
of Monday 11 January 2027 (a target of 300, 360 done, so 120% and above; the short
intervals at level 1 advance to 2), stored for the made-up athlete of `world`.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.adaptation.report import report_to_json
from app.adaptation.weekly import (
    BASIS_SENTENCES,
    CSS_PROPOSAL_SENTENCE,
    LEVEL_SENTENCES,
    PACE_PROPOSAL_SENTENCE,
    CssProposal,
    PaceProposal,
    Proposal,
)
from app.api.adaptation import NO_REPORT, NOT_A_MONDAY
from app.api.athlete import NO_ATHLETE
from app.chat.tools.adaptation_report import GET_ADAPTATION_REPORT
from app.db.models import AdaptationReport, Athlete
from app.methodology.loader import Installed
from tests.adaptation.test_report import EARLIER, RIDE_A, RIDE_MONDAY, SHORT, A, report
from tests.chat.tools.world import LAST_MONDAY, Rows, assert_nothing_never_returned, call, refusal

pytestmark = pytest.mark.db

HASH = "a" * 64
MADE_AT = datetime(2027, 1, 12, 3, 27, tzinfo=UTC)


def a_report(
    engine: Engine,
    athlete_id: uuid.UUID,
    monday: date = LAST_MONDAY,
    *,
    made_at: datetime = MADE_AT,
    methodology: tuple[str, str] = ("polarized", HASH),
    **kwargs: Any,
) -> uuid.UUID:
    """The made-up report stored for `athlete_id` as the week of `monday`, its week and the
    week after named so (its sessions stay those of 11 January); its id."""
    content = report_to_json(report(**kwargs))
    content["week"] = monday.isoformat()
    content["next_week"] = (monday + timedelta(days=7)).isoformat()
    with Session(engine) as session, session.begin():
        row = AdaptationReport(
            athlete_id=athlete_id,
            week_start=monday,
            made_at=made_at,
            methodology_id=methodology[0],
            methodology_hash=methodology[1],
            content=content,
        )
        session.add(row)
        session.flush()
        return row.id


def as_the_tool(answer: dict[str, Any]) -> dict[str, Any]:
    """The route's answer, its fields selected and renamed as the tool's."""
    return {
        "made_at": answer["made_at"],
        "methodology_id": answer["methodology_id"],
        "week_start": answer["week_start"],
        "week_end": answer["week_end"],
        "next_week": answer["next_week"],
        "load": answer["load"],
        "sessions": [
            {
                **{key: value for key, value in one.items() if key != "done"},
                "done": None
                if one["done"] is None
                else {
                    "activity_id": one["done"]["id"],
                    **{key: value for key, value in one["done"].items() if key != "id"},
                },
            }
            for one in answer["sessions"]
        ],
        "unplanned": [
            {"activity_id": one["id"], **{key: value for key, value in one.items() if key != "id"}}
            for one in answer["unplanned"]
        ],
        "changes": [
            {
                **{
                    key: value
                    for key, value in one.items()
                    if key not in ("run", "value", "in_force")
                },
                **(
                    {
                        "run": [
                            {
                                "session_id": entry["id"],
                                "day": entry["day"],
                                "outcome": entry["outcome"],
                            }
                            for entry in one["run"]
                        ]
                    }
                    if "run" in one
                    else {}
                ),
                **(
                    {"value_watts": one["value"], "in_force_watts": one["in_force"]}
                    if one["part"] == "proposal"
                    else {}
                ),
                **(
                    {"pace_s_per_km": one["value"], "in_force_s_per_km": one["in_force"]}
                    if one["part"] == "run_proposal"
                    else {}
                ),
                **(
                    {"css_s_per_100m": one["value"], "in_force_s_per_100m": one["in_force"]}
                    if one["part"] == "swim_proposal"
                    else {}
                ),
            }
            for one in answer["changes"]
        ],
        "levels": [{"template_id": key, "level": value} for key, value in answer["levels"].items()],
    }


def test_the_newest_report_is_the_routes_with_its_fields_renamed(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    a_report(engine, rows.athlete_id)
    route = api.get("/api/v1/adaptation/report")
    assert route.status_code == 200, route.text

    found = call(engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": None})

    assert found == as_the_tool(route.json())
    assert_nothing_never_returned(found)
    # The report's own id and the file's hash are not given.
    assert "id" not in found
    assert HASH not in str(found)


def test_the_report_gives_the_week_its_sessions_and_its_changes_with_their_rules(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    a_report(engine, rows.athlete_id)

    found = call(engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": None})

    assert (found["week_start"], found["week_end"], found["next_week"]) == (
        "2027-01-11",
        "2027-01-17",
        "2027-01-18",
    )
    # 360 done of 300: 1.2, above.
    assert found["load"] == {
        "target": 300.0,
        "done": 360.0,
        "ratio": 1.2,
        "verdict": "above",
        "unjudged": None,
    }
    tuesday = found["sessions"][0]
    assert (tuesday["id"], tuesday["template_id"], tuesday["key"], tuesday["kind"]) == (
        str(A),
        SHORT,
        True,
        "done_as_planned",
    )
    assert tuesday["done"]["activity_id"] == str(RIDE_A)
    assert [one["kind"] for one in found["sessions"]] == [
        "done_as_planned",
        "partial",
        "exceeded",
        "done_as_planned",
        "missed",
        None,
    ]
    assert [one["activity_id"] for one in found["unplanned"]] == [str(RIDE_MONDAY)]
    basis, template = found["changes"]
    assert basis == {
        "part": "basis",
        "rule": "raise_held",
        "sentence": BASIS_SENTENCES["raise_held"],
        "reference_load": 360.0,
        "reference_monday": "2027-01-11",
        "raise_held": True,
    }
    assert template == {
        "part": "template",
        "rule": "advances",
        "sentence": LEVEL_SENTENCES["advances"],
        "template_id": SHORT,
        # The file the report names is not installed (a made-up hash).
        "name": None,
        "level": 1,
        "after": 2,
        "counted": 2,
        "needed": 2,
        "run": [
            {"session_id": str(EARLIER), "day": "2027-01-05", "outcome": "done"},
            {"session_id": str(A), "day": "2027-01-12", "outcome": "done"},
        ],
    }
    # As stored, in the order of their ids.
    assert found["levels"] == [
        {"template_id": "bike_long_intervals", "level": 1},
        {"template_id": SHORT, "level": 2},
    ]


def test_a_proposal_that_stands_is_given_in_watts(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    a_report(
        engine,
        rows.athlete_id,
        proposal=Proposal(value=262, in_force=250.0, basis="twenty_minutes"),
    )
    route = api.get("/api/v1/adaptation/report").json()

    found = call(engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": None})

    assert found == as_the_tool(route)
    proposal = found["changes"][-1]
    assert (proposal["part"], proposal["value_watts"], proposal["in_force_watts"]) == (
        "proposal",
        262,
        250.0,
    )


def test_the_run_and_swim_proposals_are_given_with_their_units_after_the_bikes(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    # Step A6 of stage 5: each in fields that name its unit, as the contract names them.
    a_report(
        engine,
        rows.athlete_id,
        proposal=Proposal(value=262, in_force=250.0, basis="twenty_minutes"),
        run_proposal=PaceProposal(value=278, in_force=285),
        swim_proposal=CssProposal(value=99.5, in_force=104.5),
    )
    route = api.get("/api/v1/adaptation/report").json()

    found = call(engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": None})

    assert found == as_the_tool(route)
    assert [one["part"] for one in found["changes"][-3:]] == [
        "proposal",
        "run_proposal",
        "swim_proposal",
    ]
    assert found["changes"][-2:] == [
        {
            "part": "run_proposal",
            "rule": "pace_proposal_stands",
            "sentence": PACE_PROPOSAL_SENTENCE,
            "pace_s_per_km": 278,
            "in_force_s_per_km": 285,
        },
        {
            "part": "swim_proposal",
            "rule": "css_proposal_stands",
            "sentence": CSS_PROPOSAL_SENTENCE,
            "css_s_per_100m": 99.5,
            "in_force_s_per_100m": 104.5,
        },
    ]


def test_with_none_standing_no_run_or_swim_proposal_is_given(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    a_report(engine, rows.athlete_id)

    found = call(engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": None})

    assert [one["part"] for one in found["changes"]] == ["basis", "template"]


def test_the_newest_report_is_of_the_latest_week_judged_and_a_week_can_be_named(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    a_report(engine, rows.athlete_id)
    a_report(engine, rows.athlete_id, made_at=MADE_AT + timedelta(hours=1), done=290.0)
    earlier = LAST_MONDAY - timedelta(days=7)
    a_report(engine, rows.athlete_id, earlier, made_at=MADE_AT + timedelta(days=1), done=200.0)

    newest = call(engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": None})
    named = call(
        engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": earlier.isoformat()}
    )

    # The latest week judged, and of it the newest report: 290 of 300, within.
    assert (newest["week_start"], newest["load"]["verdict"]) == ("2027-01-11", "within")
    assert (named["week_start"], named["load"]["done"]) == ("2027-01-04", 200.0)


def test_with_no_report_the_tool_refuses_with_the_routes_sentence(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    assert (
        refusal(engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": None})
        == NO_REPORT
    )
    a_report(engine, rows.athlete_id)
    assert (
        refusal(engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": "2027-01-04"})
        == NO_REPORT
    )


@pytest.mark.parametrize("week", ["2027-01-12", "2027-01-17"])
def test_a_week_named_by_another_day_than_its_monday_is_refused(
    engine: Engine, installed: Installed, rows: Rows, week: str
) -> None:
    a_report(engine, rows.athlete_id)
    assert (
        refusal(engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": week})
        == NOT_A_MONDAY
    )


def test_another_athletes_report_is_not_read(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    a_report(engine, rows.athlete_id)
    with Session(engine, expire_on_commit=False) as session, session.begin():
        other = Athlete(name="Another Made-up Athlete", intervals_athlete_id="i0002")
        session.add(other)
    later = LAST_MONDAY + timedelta(days=7)
    a_report(engine, other.id, later, made_at=MADE_AT + timedelta(days=7), done=200.0)

    found = call(engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": None})

    assert (found["week_start"], found["load"]["done"]) == ("2027-01-11", 360.0)
    assert (
        refusal(
            engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": later.isoformat()}
        )
        == NO_REPORT
    )


def test_before_the_first_sync_the_tool_refuses(engine: Engine, installed: Installed) -> None:
    assert (
        refusal(engine, installed, uuid.uuid7(), GET_ADAPTATION_REPORT, {"week": None})
        == NO_ATHLETE
    )


def test_a_templates_name_is_copied_from_the_file_the_report_names_when_installed(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    # Since step 7 of stage 4 a template's change carries its name, as Planning shows it.
    polarized = installed["polarized_80_20"]
    a_report(engine, rows.athlete_id, methodology=("polarized_80_20", polarized.sha256))

    found = call(engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": None})

    (template,) = [one for one in found["changes"] if one["part"] == "template"]
    assert (template["template_id"], template["name"]) == (SHORT, "Short intervals")
    route = api.get("/api/v1/adaptation/report").json()
    assert found == as_the_tool(route)
