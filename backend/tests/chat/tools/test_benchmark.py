"""No tool of the coach says anything of the benchmark ride or of its series, and no draft of
the coach's puts one in a week (step B2), nor says that a generated week left the ride out
(step B4, part 2). Every row, session and number here is made up.

The athlete is the one of the tools' world (`tests.chat.tools.world`), with an FTP of 250 W,
on which the series is started: its steady part is at 175 W.
"""

import json
import typing
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError
from sqlalchemy import Engine

from app.api.benchmarks import BenchmarkNamed, BenchmarkSeriesAnswer, Series
from app.api.coach import sent_to_provider
from app.api.plan import MadeWeek, PlannedWeek, SessionBenchmark
from app.chat.tools import TOOLS
from app.editing.commands import SENTENCES
from app.methodology.benchmark_rides import shipped
from app.methodology.loader import Installed
from app.planner.benchmarks import LEFT_OUT
from tests.chat.tools.test_every_tool import SOME_ARGUMENTS, every_field, models_below
from tests.chat.tools.world import MONDAY, Rows, call, every_row, keys_and_values

RIDE = shipped().ride.id
THEIRS: set[type[BaseModel]] = {SessionBenchmark, BenchmarkSeriesAnswer, BenchmarkNamed, Series}
# Every field of theirs but those whose names say nothing of a benchmark, and the one a
# generated week answers when its recovery week had no room for the ride (step B4, part 2).
FIELDS = {"benchmark", "benchmark_left_out"} | {
    name for model in THEIRS for name in model.model_fields if name not in {"id", "name"}
}
SERIES = "benchmarks/series"
ADDING = {
    "type": "add_session",
    "day": "2027-01-23",
    "start": "05:00",
    "template": RIDE,
    "level": None,
    "seconds": None,
}
WHY = "A made-up reason in plain words."


def test_no_tool_has_a_model_or_a_field_of_the_benchmark() -> None:
    """The page of a planned session says that it is a benchmark ride, and Settings its
    series. Neither reaches the coach: naming one in a tool is the athlete's decision."""
    assert set(models_below(SessionBenchmark)) == {SessionBenchmark}
    assert set(models_below(BenchmarkSeriesAnswer)) == THEIRS - {SessionBenchmark}
    assert {"benchmark", "steady_w", "why_its_ftp", "ftp_moved"} <= FIELDS

    for name, tool in TOOLS.items():
        assert not THEIRS & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    named = {path.rsplit(".", 1)[-1] for path in every_field()}
    assert not named & FIELDS


def test_what_is_sent_to_the_provider_names_no_benchmark() -> None:
    assert not [one for one in sent_to_provider() if "benchmark" in str(one).lower()]


def test_no_tool_tells_the_coach_of_one() -> None:
    for spec in TOOLS.specs:
        assert "benchmark" not in str(spec).lower(), spec.name


def test_no_tool_says_that_a_week_left_the_ride_out() -> None:
    """Planning says of a generated recovery week that it had no room for the ride (step B4,
    part 2). No tool has the field, in a model or in a draft's, and none says the sentence:
    naming it in a tool is the athlete's decision."""
    assert "benchmark_left_out" in PlannedWeek.model_fields
    assert "benchmark_left_out" in MadeWeek.model_fields
    assert "benchmark_left_out" in FIELDS

    named = {path.rsplit(".", 1)[-1] for path in every_field()}
    assert "benchmark_left_out" not in named
    for name, tool in TOOLS.items():
        below = set(models_below(typing.get_type_hints(tool.run)["return"]))
        assert not {PlannedWeek, MadeWeek} & below, name
    for spec in TOOLS.specs:
        assert LEFT_OUT not in str(spec), spec.name
    assert not [one for one in sent_to_provider() if LEFT_OUT in str(one)]


def test_a_session_the_coach_writes_names_no_template() -> None:
    given: dict[str, Any] = SOME_ARGUMENTS["propose_sessions"]
    (session,) = given["add"]
    arguments = TOOLS["propose_sessions"].arguments
    arguments.model_validate_json(_json(given), strict=True)

    with pytest.raises(ValidationError, match="template"):
        arguments.model_validate_json(
            _json({**given, "add": [{**session, "template": RIDE}]}), strict=True
        )


def _json(given: dict[str, Any]) -> str:
    return json.dumps(given)


@pytest.fixture
def offered(api: TestClient, rows: Rows) -> dict[str, Any]:
    """The week of the 18th generated, and a series running: what the athlete's own editor
    offers, the benchmark ride among it."""
    for path, body in (("plan/generate", {"week_start": MONDAY.isoformat()}), (SERIES, None)):
        response = api.post(f"/api/v1/{path}", json=body)
        assert response.status_code == 200, response.text
    found = api.get("/api/v1/commands/options", params={"week_start": MONDAY.isoformat()})
    answer: dict[str, Any] = found.json()
    assert answer["templates"][-1]["id"] == RIDE
    return answer


@pytest.mark.db
def test_a_change_the_coach_drafts_takes_no_benchmark_where_the_athletes_does(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient, offered: dict[str, Any]
) -> None:
    replaceable = next(
        one["id"] for one in offered["sessions"] if "replace_session" in one["takes"]
    )
    replacing = {
        "type": "replace_session",
        "session": replaceable,
        "template": RIDE,
        "level": None,
    }
    before = every_row(engine)

    for command in (ADDING, replacing):
        week = {"week_start": MONDAY.isoformat(), "commands": [command]}
        by_hand = api.post("/api/v1/commands/preview", json=week)
        assert by_hand.status_code == 200, by_hand.text

        drafted = call(
            engine, installed, rows.athlete_id, TOOLS["propose_changes"], {**week, "why": WHY}
        )

        assert (drafted["refused"], drafted["draft"]) == (SENTENCES["no_such_template"], None)
    assert every_row(engine) == before


@pytest.mark.db
def test_the_coach_reads_one_in_the_week_as_an_easy_ride(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient, offered: dict[str, Any]
) -> None:
    body = {"week_start": MONDAY.isoformat(), "commands": [ADDING]}
    shown = api.post("/api/v1/commands/preview", json=body).json()
    applied = api.post("/api/v1/commands/apply", json={**body, "token": shown["token"]})
    assert applied.status_code == 200, applied.text
    (ride,) = [
        one["id"] for one in applied.json()["week"]["sessions"] if one["title"] == "Benchmark ride"
    ]
    page = api.get(f"/api/v1/plan/sessions/{ride}").json()
    assert page["benchmark"]["steady_w"] == 175

    results = [
        call(engine, installed, rows.athlete_id, TOOLS[name], arguments)
        for name, arguments in (
            ("get_athlete_state", {}),
            ("get_week", {"day": "2027-01-20"}),
            ("get_planned_session", {"session_id": ride}),
            ("get_plan", {}),
            ("get_methodology", {}),
            ("get_brief_options", {}),
        )
    ]

    for result in results:
        assert not {key for key, _ in keys_and_values(result)} & FIELDS
    assert results[2]["title"] == "Benchmark ride"
    for sentence in (page["benchmark"]["about"], page["benchmark"]["why_its_ftp"], RIDE):
        assert sentence not in str(results)
