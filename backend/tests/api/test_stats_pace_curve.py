"""The runs' pace curve and its critical speed (spec 4.3, 8.3 and 16). Every run is made up,
laid as the tests of the threshold proposals lay theirs: today is 1 December 2026."""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.athlete import critical_speed
from app.athlete.compute import MODEL_VERSION
from app.db.models import Athlete
from tests.api import test_athlete
from tests.api.test_athlete import (
    FIRST_DAY,
    TODAY,
    on_a_line,
    run,
    run_proposal,
)
from tests.api.test_readiness import every_statement

pytestmark = pytest.mark.db

server = test_athlete.server
clock = test_athlete.clock
anonymous = test_athlete.anonymous
api = test_athlete.api
athlete = test_athlete.athlete

PACE_CURVE = "/api/v1/stats/pace-curve"


def pace_curve(api: TestClient) -> dict[str, Any]:
    response = api.get(PACE_CURVE)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_nobody_logged_in_is_refused(anonymous: TestClient) -> None:
    assert anonymous.get(PACE_CURVE).status_code == 401


def test_before_the_first_sync_there_is_no_curve(api: TestClient) -> None:
    assert pace_curve(api) == {"today": None, "curves": [], "critical_speed": None, "waiting": 0}


def test_with_no_run_there_are_three_empty_curves_and_why_there_is_no_reading(
    api: TestClient, athlete: Athlete
) -> None:
    empty = {"runs": 0, "flat": [], "recorded": []}

    assert pace_curve(api) == {
        "today": TODAY,
        "curves": [
            {"window": "last_90_days", "first_day": FIRST_DAY, "last_day": TODAY, **empty},
            {
                "window": "previous_90_days",
                "first_day": "2026-06-05",
                "last_day": "2026-09-02",
                **empty,
            },
            {"window": "all_time", "first_day": None, "last_day": None, **empty},
        ],
        "critical_speed": {
            "first_day": FIRST_DAY,
            "last_day": TODAY,
            "fit": None,
            "no_fit": "no_efforts",
            "why": (
                "No outdoor run of the last 90 days with an altitude profile lasts 3 minutes,"
                " so there is no pace to propose"
            ),
        },
        "waiting": 0,
    }


def test_each_period_has_its_best_in_both_forms(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    run(
        engine, athlete, "2026-11-20", {180: 840.04, 240: 1000.0}, recorded={180: 800.0, 240: 990.0}
    )
    run(engine, athlete, "2026-10-01", {180: 830.0, 240: 1080.0}, recorded={180: 820.0, 240: 980.0})
    run(engine, athlete, "2026-08-01", {180: 900.0}, recorded={180: 750.0})
    run(engine, athlete, "2025-03-01", {180: 700.0}, recorded={180: 910.0})

    last, previous, all_time = pace_curve(api)["curves"]

    # 180,000 / 840.04 = 214.27, 240,000 / 1080 = 222.2; as recorded 219.5 and 242.4.
    assert (last["runs"], previous["runs"], all_time["runs"]) == (2, 1, 4)
    assert last["flat"] == [
        {"seconds": 180, "metres": 840.0, "pace": 214, "day": "2026-11-20"},
        {"seconds": 240, "metres": 1080.0, "pace": 222, "day": "2026-10-01"},
    ]
    assert last["recorded"] == [
        {"seconds": 180, "metres": 820.0, "pace": 220, "day": "2026-10-01"},
        {"seconds": 240, "metres": 990.0, "pace": 242, "day": "2026-11-20"},
    ]
    assert previous["flat"] == [{"seconds": 180, "metres": 900.0, "pace": 200, "day": "2026-08-01"}]
    assert previous["recorded"] == [
        {"seconds": 180, "metres": 750.0, "pace": 240, "day": "2026-08-01"}
    ]
    # 180,000 / 910 = 197.8.
    assert [one["day"] for one in all_time["flat"]] == ["2026-08-01", "2026-10-01"]
    assert all_time["recorded"][0] == {
        "seconds": 180,
        "metres": 910.0,
        "pace": 198,
        "day": "2025-03-01",
    }


def test_a_run_the_proposal_does_not_read_is_in_neither_form(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    fast, slow = {180: 1200.0}, {180: 700.0}
    run(engine, athlete, "2026-11-20", slow, recorded=slow)
    run(engine, athlete, "2026-11-21", fast, recorded=fast, indoor=True)
    run(engine, athlete, "2026-11-22", fast, recorded=fast, model_version=MODEL_VERSION - 1)
    run(engine, athlete, "2026-11-23", fast, recorded=fast, deleted_at=test_athlete.NOW)
    # No altitude profile: no hill-corrected form, so its recorded one is not shown either.
    run(engine, athlete, "2026-11-25", recorded=fast)

    body = pace_curve(api)

    for curve in (body["curves"][0], body["curves"][2]):
        assert curve["runs"] == 1
        for form in ("flat", "recorded"):
            assert [one["day"] for one in curve[form]] == ["2026-11-20"]


def test_a_run_with_unknown_whereabouts_counts_as_outdoors(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    run(engine, athlete, "2026-11-20", {180: 800.0}, indoor=None)

    last = pace_curve(api)["curves"][0]

    assert (last["runs"], len(last["flat"]), last["recorded"]) == (1, 1, [])


def test_an_effort_that_covered_no_distance_is_left_out(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    run(engine, athlete, "2026-11-20", {180: 0.0, 240: 600.0}, recorded={180: 0.0, 240: 600.0})

    last = pace_curve(api)["curves"][0]

    assert [one["seconds"] for one in last["flat"]] == [240]
    assert [one["seconds"] for one in last["recorded"]] == [240]


def test_the_periods_end_today_on_the_athletes_own_calendar(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Half past one at night in UTC on 2 December: still the 1st in Sao Paulo.
    api.app.state.clock = lambda: datetime(2026, 12, 2, 1, 30, tzinfo=UTC)  # type: ignore[attr-defined]
    run(engine, athlete, FIRST_DAY, {180: 800.0})

    body = pace_curve(api)

    assert body["today"] == TODAY
    assert [one["runs"] for one in body["curves"]] == [1, 0, 1]


# --- the reading ------------------------------------------------------------------------------


def test_the_critical_speed_is_a_pace_with_the_distance_above_it_and_its_curve(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    run(engine, athlete, "2026-11-10", on_a_line(4.0, 120.0, (240, 600)))
    run(engine, athlete, "2026-11-20", on_a_line(4.0, 120.0, (900,)))

    # 1000 / 4 = 250 s per km. The curve's distances are 4 t + 120.
    assert pace_curve(api)["critical_speed"] == {
        "first_day": FIRST_DAY,
        "last_day": TODAY,
        "fit": {
            "pace": 250,
            "d_prime_metres": 120,
            "efforts": [
                {"seconds": 240, "metres": 1080.0, "pace": 222, "day": "2026-11-10"},
                {"seconds": 600, "metres": 2520.0, "pace": 238, "day": "2026-11-10"},
                {"seconds": 900, "metres": 3720.0, "pace": 242, "day": "2026-11-20"},
            ],
            "fitted": [
                {"seconds": 240, "metres": 1080.0, "pace": 222},
                {"seconds": 300, "metres": 1320.0, "pace": 227},
                {"seconds": 360, "metres": 1560.0, "pace": 231},
                {"seconds": 420, "metres": 1800.0, "pace": 233},
                {"seconds": 480, "metres": 2040.0, "pace": 235},
                {"seconds": 600, "metres": 2520.0, "pace": 238},
                {"seconds": 720, "metres": 3000.0, "pace": 240},
                {"seconds": 900, "metres": 3720.0, "pace": 242},
            ],
        },
        "no_fit": None,
        "why": None,
    }


def test_too_few_efforts_say_why_in_the_language_asked_for(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    run(engine, athlete, "2026-11-20", on_a_line(4.0, 200.0, (180, 240)))

    body = api.get(PACE_CURVE, headers={"Accept-Language": "pt-BR"}).json()

    assert body["critical_speed"]["fit"] is None
    assert body["critical_speed"]["no_fit"] == "too_few_durations"
    assert body["critical_speed"]["why"] == (
        "Suas corridas ao ar livre dos últimos 90 dias cobrem menos de 3 das durações entre 3 e"
        " 30 minutos, por isso não há ritmo para propor"
    )


# Off a line, best at different durations on different days.
FIRST_RUN = {180: 861.3, 240: 1102.9, 300: 1331.4, 600: 2488.2, 900: 3655.7}
SECOND_RUN = {180: 822.8, 300: 1340.2, 600: 2471.6, 900: 3689.9, 1200: 4820.5}


def two_runs_and_what_is_not_read(engine: Engine, athlete: Athlete) -> None:
    run(engine, athlete, "2026-11-10", FIRST_RUN, recorded=SECOND_RUN)
    run(engine, athlete, "2026-11-20", SECOND_RUN)
    run(engine, athlete, "2026-11-21", on_a_line(6.0, 0.0), indoor=True)
    run(engine, athlete, "2026-11-22", on_a_line(6.0, 0.0), model_version=MODEL_VERSION - 1)
    run(engine, athlete, "2026-11-24", streams_fetched_at=None, model_version=None)


def test_it_is_the_pace_the_proposals_show_and_counts_the_runs_waiting_as_they_do(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    two_runs_and_what_is_not_read(engine, athlete)

    body, held = pace_curve(api), run_proposal(api)

    shown = body["critical_speed"]["fit"]
    assert held["pace_s_per_km"] is not None
    assert shown["pace"] == held["pace_s_per_km"]
    assert [(one["seconds"], one["day"]) for one in shown["efforts"]] == [
        (one["duration_seconds"], one["day"]) for one in held["efforts"]
    ]
    assert body["waiting"] == held["waiting"] == 2
    assert body["curves"][0]["runs"] == held["runs"] == 2


def test_the_hill_corrected_points_of_the_last_90_days_are_the_efforts_the_proposal_fits(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    two_runs_and_what_is_not_read(engine, athlete)
    with Session(engine) as session:
        evidence = critical_speed.evidence(session, athlete.id, date.fromisoformat(TODAY))

    body = pace_curve(api)

    assert body["curves"][0]["flat"] == [
        {
            "seconds": one.seconds,
            "metres": one.metres,
            "pace": critical_speed.pace_over(one.metres, one.seconds),
            "day": one.day.isoformat(),
        }
        for one in evidence.efforts
    ]
    assert body["curves"][0]["flat"] == body["critical_speed"]["fit"]["efforts"]


def test_it_writes_nothing_and_asks_the_same_however_long_the_history(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    run(engine, athlete, "2026-11-20", on_a_line(4.0, 200.0))
    # The first request after a start brings the accounts in.
    pace_curve(api)
    with every_statement() as one_run:
        pace_curve(api)
    for year in range(2020, 2026):
        run(engine, athlete, f"{year}-05-01", on_a_line(3.5, 150.0), recorded=on_a_line(3.4, 1.0))

    with every_statement() as years:
        assert pace_curve(api)["curves"][2]["runs"] == 7

    assert years == one_run
    assert all(one.lstrip().upper().startswith("SELECT") for one in years)
