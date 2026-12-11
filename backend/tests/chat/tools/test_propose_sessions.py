"""The tool `propose_sessions` (spec 15; step C4 of the coach). Every row, session, reason
and number here is made up.

The athlete is the one of the tools' world (`tests.chat.tools.world`): an FTP of 250 W,
an LTHR of 160, a threshold pace of 245 s/km and a CSS of 100.5 s/100 m, the Polarized
file, noon on Wednesday 13 January 2027, when Generate makes the week of Monday the
18th.
"""

import json
import math
import uuid
from typing import Any, get_args

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.plan import WHY_MOST, WHY_TOO_LONG
from app.chat.tools import propose_sessions as tool
from app.chat.tools.propose_sessions import (
    NO_REASON,
    PROPOSE_SESSIONS,
    REASON_HOLDS_A_NUMBER,
    UNMADE,
    RefusedCase,
)
from app.db.models import Athlete, Plan
from app.editing import store as editing
from app.editing.preview import reading_of
from app.methodology.loader import Installed
from app.planner import written
from tests.api.test_plan import a_ready_athlete, a_ready_triathlete
from tests.chat.tools.world import MONDAY, NOW, Rows, call, every_row, refusal
from tests.planner.test_store import lock_one
from tests.strategies import shipped_threshold_tests

WHY = "An easier week with one steady ride, as the athlete asked."


def a_step(**changes: Any) -> dict[str, Any]:
    return {
        "kind": "work",
        "seconds": 3600,
        "metres": None,
        "anchor": "ftp",
        "range": [0.6, 0.7],
        "power_equivalent": None,
        **changes,
    }


def a_session(**changes: Any) -> dict[str, Any]:
    return {
        "day": "2027-01-19",
        "start": "05:00",
        "sport": "bike",
        "environment": "trainer",
        "title": "Made-up steady ride",
        "purpose": "A made-up purpose: steady aerobic time.",
        "long": False,
        "steps": [a_step()],
        **changes,
    }


def arguments(**changes: Any) -> dict[str, Any]:
    return {"remove_all": False, "remove": [], "add": [a_session()], "why": WHY, **changes}


# A whole week of three sessions: a ride with intervals, a run, a swim by distance.
INTERVALS = a_session(
    day="2027-01-20",
    start="18:00",
    title="Made-up threshold intervals",
    purpose="A made-up purpose: time at threshold.",
    steps=[
        a_step(kind="warmup", seconds=900, range=[0.5, 0.6]),
        {
            "repeat": 4,
            "steps": [
                a_step(seconds=480, range=[0.95, 1.0]),
                a_step(kind="recovery", seconds=240, range=[0.5, 0.55]),
            ],
        },
        a_step(kind="cooldown", seconds=600, range=[0.5, 0.55]),
    ],
)
A_RUN = a_session(
    day="2027-01-22",
    start="07:00",
    sport="run",
    environment="outdoor",
    title="Made-up easy run",
    purpose="A made-up purpose: easy running.",
    steps=[a_step(seconds=2400, anchor="threshold_pace", range=[0.75, 0.8])],
)
A_SWIM = a_session(
    day="2027-01-23",
    start="08:00",
    sport="swim",
    environment="pool",
    title="Made-up swim",
    purpose="A made-up purpose: easy swimming.",
    steps=[a_step(seconds=None, metres=1500, anchor="css", range=[5.0, 10.0])],
)
A_WEEK = arguments(remove_all=True, add=[a_session(), INTERVALS, A_RUN, A_SWIM])


@pytest.fixture
def triathlete(engine: Engine) -> uuid.UUID:
    """The reference triathlete of the plan's route tests: an FTP of 250 W, a threshold pace
    of 270 s/km and a CSS of 105 s/100 m, planning the three sports."""
    with Session(engine) as session, session.begin():
        return a_ready_triathlete(session).id


def proposed(engine: Engine, installed: Installed, athlete_id: uuid.UUID, given: Any) -> Any:
    return call(engine, installed, athlete_id, PROPOSE_SESSIONS, given)


def generated(api: TestClient) -> None:
    """The week of the 18th as the methodology fills it, generated from Planning."""
    response = api.post("/api/v1/plan/generate", json={"week_start": MONDAY.isoformat()})
    assert response.status_code == 200, response.text


def stored_held(engine: Engine, installed: Installed, athlete_id: uuid.UUID) -> Any:
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        return editing.read_week(
            session, athlete, installed, shipped_threshold_tests(), NOW, MONDAY
        ).held


# --- one set of cases ----------------------------------------------------------------------


def test_the_wire_and_the_planner_refuse_with_the_same_nine_cases_and_sentences() -> None:
    assert get_args(RefusedCase) == get_args(written.RefusalCase)
    assert len(get_args(RefusedCase)) == 9
    assert set(written.SENTENCES) == set(get_args(RefusedCase))


def test_the_arguments_say_the_planners_limits() -> None:
    schema = json.dumps(PROPOSE_SESSIONS.spec.schema)
    for limit in (
        written.STEP_SECONDS_MAX,
        written.STEP_METRES_MIN,
        written.STEP_METRES_MAX,
        written.REPEAT_MIN,
        written.REPEAT_MAX,
        written.REPEAT_STEPS_MAX,
        written.STEPS_MAX,
        written.SESSION_SECONDS_MAX,
        WHY_MOST,
    ):
        assert str(limit) in schema, limit


# --- a week not planned yet ------------------------------------------------------------------


@pytest.mark.db
def test_a_whole_week_on_a_week_not_planned_is_the_coachs_sessions_with_the_engines_numbers(
    engine: Engine, installed: Installed, triathlete: uuid.UUID
) -> None:
    before = every_row(engine)

    result = proposed(engine, installed, triathlete, A_WEEK)

    assert every_row(engine) == before
    assert (result["week_start"], result["week_end"], result["why"]) == (
        "2027-01-18",
        "2027-01-24",
        WHY,
    )
    assert result["refused"] is None
    draft = result["draft"]
    # The methodology's week was made in memory and every session of it removed.
    assert draft["removed"] == []
    assert draft["read"].startswith(UNMADE)
    sessions = draft["sessions"]
    assert [(one["day"], one["start"], one["title"]) for one in sessions] == [
        ("2027-01-19", "05:00", "Made-up steady ride"),
        ("2027-01-20", "18:00", "Made-up threshold intervals"),
        ("2027-01-22", "07:00", "Made-up easy run"),
        ("2027-01-23", "08:00", "Made-up swim"),
    ]
    assert all(one["id"] is None and one["written"] for one in sessions)
    assert all(one["level"] is None for one in sessions)
    steady, intervals, run, swim = sessions
    assert steady["purpose"] == "A made-up purpose: steady aerobic time."
    # 60% and 70% of 250 W.
    assert steady["steps"] == [
        {
            "kind": "work",
            "seconds": 3600,
            "anchor": "ftp",
            "target": [150, 175],
            "percent": [60, 70],
            "metres": None,
            "hr_ceiling": None,
        }
    ]
    assert (steady["category"], steady["key"]) == ("low", False)
    # 900 + 4 x (480 + 240) + 600 seconds; the work, at 95-100% of FTP, is in the
    # moderate zone of the three (its middle below the high zone), so a key session.
    assert intervals["length_seconds"] == 900 + 4 * 720 + 600
    assert intervals["steps"][1]["count"] == 4
    assert intervals["steps"][1]["steps"][0]["target"] == [238, 250]
    assert (intervals["category"], intervals["key"]) == ("moderate", True)
    # A swim of 1,500 m at CSS plus 5 to 10 s/100 m: 15 x 112.5 = 1,687.5 seconds at the
    # middle pace, a half going up; the pace ends 105 + 5 and 105 + 10, the faster first.
    assert swim["steps"][0]["metres"] == 1500
    assert swim["length_seconds"] == 1688
    assert swim["steps"][0]["target"] == [110, 115]
    # 270 s/km at 75% and 80% of threshold speed: 360 and 337.5 s/km, the faster first.
    assert run["steps"][0]["target"] == [338, 360]
    # The week's sums are its sessions'.
    assert draft["load"] == math.fsum(one["load"] for one in sessions)
    assert draft["planned_seconds"] == sum(one["length_seconds"] for one in sessions)
    for one in draft["by_sport"]:
        own = [x for x in sessions if x["sport"] == one["sport"]]
        assert one["planned_seconds"] == sum(x["length_seconds"] for x in own)
        assert one["load"] == math.fsum(x["load"] for x in own)


@pytest.mark.db
def test_a_single_change_on_a_week_not_planned_keeps_the_methodologys_sessions(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    result = proposed(engine, installed, rows.athlete_id, arguments())

    draft = result["draft"]
    sessions = draft["sessions"]
    added = [one for one in sessions if one["written"]]
    kept = [one for one in sessions if not one["written"]]
    assert [one["title"] for one in added] == ["Made-up steady ride"]
    # The engine's sessions stay, with no id: nothing is stored yet.
    assert kept
    assert all(one["id"] is None and one["purpose"] is None for one in kept)
    assert all(one["level"] is not None or not one["key"] for one in kept)
    assert draft["removed"] == []
    assert [(one["day"], one["start"]) for one in sessions] == sorted(
        (one["day"], one["start"]) for one in sessions
    )


@pytest.mark.db
def test_a_session_to_remove_on_a_week_not_planned_is_no_such_session(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    result = proposed(engine, installed, rows.athlete_id, arguments(remove=[str(uuid.uuid7())]))

    assert result["refused"] == {
        "case": "no_such_session",
        "sentence": "A session to remove is not in the week.",
        "where": "remove[0]",
    }
    assert result["draft"] is None


# --- a planned week ---------------------------------------------------------------------------


@pytest.mark.db
def test_a_single_change_on_a_planned_week_removes_by_id_and_keeps_the_others_ids(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    generated(api)
    held = stored_held(engine, installed, rows.athlete_id)
    gone = held[0]
    before = every_row(engine)

    result = proposed(engine, installed, rows.athlete_id, arguments(remove=[str(gone.id)]))

    assert every_row(engine) == before
    draft = result["draft"]
    assert draft["removed"] == [
        {"id": str(gone.id), "day": gone.session.day.isoformat(), "title": gone.title}
    ]
    assert draft["read"] == reading_of(held)
    ids = [one["id"] for one in draft["sessions"]]
    assert str(gone.id) not in ids
    assert sorted(one for one in ids if one is not None) == sorted(
        str(one.id) for one in held[1:] if one.status == "planned"
    )
    (added,) = [one for one in draft["sessions"] if one["id"] is None]
    assert added["written"] is True
    with Session(engine) as session:
        plan = session.query(Plan).one()
        week = editing.read_week(
            session,
            session.get_one(Athlete, rows.athlete_id),
            installed,
            shipped_threshold_tests(),
            NOW,
            MONDAY,
        ).week
        assert plan.id == week.plan_id
    assert draft["target_load"] == week.target_load


@pytest.mark.db
def test_a_locked_session_cannot_be_removed_and_remove_all_leaves_it(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    generated(api)
    with Session(engine) as session:
        plan_id = session.query(Plan).one().id
    lock_one(engine, plan_id)
    held = stored_held(engine, installed, rows.athlete_id)
    (locked,) = [one for one in held if one.locked]

    refused = proposed(engine, installed, rows.athlete_id, arguments(remove=[str(locked.id)]))
    whole = proposed(
        engine,
        installed,
        rows.athlete_id,
        # Away from the locked session's day, so nothing overlaps it.
        arguments(remove_all=True, add=[a_session(day="2027-01-24", start="04:00")]),
    )

    assert refused["refused"] == {
        "case": "locked_session",
        "sentence": "A session to remove is locked.",
        "where": "remove[0]",
    }
    kept = [one for one in whole["draft"]["sessions"] if one["id"] is not None]
    assert [one["id"] for one in kept] == [str(locked.id)]
    assert len(whole["draft"]["removed"]) == len([one for one in held if not one.locked])


# --- refusals reach the answer ----------------------------------------------------------------


@pytest.mark.db
@pytest.mark.parametrize(
    ("given", "case", "where"),
    [
        (
            arguments(add=[a_session(steps=[a_step(seconds=0)])]),
            "not_a_shape",
            "add[0].steps[0].seconds",
        ),
        (
            # A repeat done once; a repeat in a repeat is refused by the arguments' schema.
            arguments(add=[a_session(steps=[{"repeat": 1, "steps": [a_step()]}])]),
            "not_a_shape",
            "add[0].steps[0].repeat",
        ),
        (
            arguments(add=[a_session(steps=[a_step(range=[0.6, 0.65, 0.7])])]),
            "not_a_shape",
            "add[0].steps[0].range",
        ),
        (arguments(add=[a_session(title="")]), "not_a_shape", "add[0].title"),
        (
            arguments(
                add=[
                    a_session(steps=[a_step(), a_step(anchor="lthr", power_equivalent=[0.6, 0.7])])
                ]
            ),
            "not_a_shape",
            "add[0].steps[1].anchor",
        ),
        (
            arguments(add=[a_session(steps=[a_step(range=[9.0, 10.0])])]),
            "target_out_of_bounds",
            "add[0].steps[0].range",
        ),
        (arguments(add=[a_session(day="2027-01-25")]), "outside_the_week", "add[0].day"),
        (arguments(add=[a_session(), a_session(start="05:30")]), "overlap", "add[1]"),
        (arguments(remove=[str(uuid.uuid7())], add=[]), "no_such_session", "remove[0]"),
        (arguments(add=[]), "changes_nothing", None),
    ],
)
def test_a_draft_that_cannot_be_is_refused_in_the_answer_with_its_case_sentence_and_place(
    engine: Engine,
    installed: Installed,
    rows: Rows,
    given: dict[str, Any],
    case: str,
    where: str | None,
) -> None:
    result = proposed(engine, installed, rows.athlete_id, given)

    assert result["refused"] == {
        "case": case,
        "sentence": written.SENTENCES[case],  # type: ignore[index]
        "where": where,
    }
    assert result["draft"] is None
    assert (result["week_start"], result["week_end"]) == ("2027-01-18", "2027-01-24")


@pytest.mark.db
def test_a_threshold_that_is_not_set_is_refused(engine: Engine, installed: Installed) -> None:
    with Session(engine) as session, session.begin():
        # The reference cyclist, who has no threshold pace.
        cyclist = a_ready_athlete(session).id
    run = a_session(sport="run", environment="outdoor", steps=[a_step(anchor="threshold_pace")])

    result = proposed(engine, installed, cyclist, arguments(add=[run]))

    assert result["refused"] == {
        "case": "no_threshold",
        "sentence": written.SENTENCES["no_threshold"],
        "where": "add[0].steps[0].anchor",
    }


@pytest.mark.db
def test_a_week_that_breaks_rules_is_drafted_with_the_rules_as_warnings(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    hard = [
        a_session(
            day=f"2027-01-{day}",
            start="18:00",
            title="Made-up hard intervals",
            steps=[a_step(seconds=3600, range=[1.05, 1.1])],
        )
        for day in (19, 20, 21, 22)
    ]

    result = proposed(engine, installed, rows.athlete_id, arguments(remove_all=True, add=hard))

    draft = result["draft"]
    assert result["refused"] is None
    assert draft["warnings"]
    assert all(set(one) == {"day", "start", "sentence"} for one in draft["warnings"])
    assert len(draft["sessions"]) == 4


# --- before the draft is read -----------------------------------------------------------------


@pytest.mark.db
@pytest.mark.parametrize(
    ("why", "sentence"),
    [
        ("", NO_REASON),
        ("   ", NO_REASON),
        ("a" * (WHY_MOST + 1), WHY_TOO_LONG),
        ("Keep it to 3 rides.", REASON_HOLDS_A_NUMBER),
    ],
)
def test_the_reason_is_judged_first(
    engine: Engine, installed: Installed, rows: Rows, why: str, sentence: str
) -> None:
    assert (
        refusal(engine, installed, rows.athlete_id, PROPOSE_SESSIONS, arguments(why=why))
        == sentence
    )


@pytest.mark.db
def test_before_the_first_sync_it_refuses(engine: Engine, installed: Installed) -> None:
    assert refusal(engine, installed, uuid.uuid7(), PROPOSE_SESSIONS, arguments()) == NO_ATHLETE


def test_the_tool_is_registered_after_propose_brief_and_runs_once_an_answer() -> None:
    from app.chat.tools import TOOLS

    names = list(TOOLS)
    assert names[-2:] == ["propose_brief", "propose_sessions"]
    assert TOOLS["propose_sessions"] is tool.PROPOSE_SESSIONS
    assert tool.PROPOSE_SESSIONS.once_an_answer
