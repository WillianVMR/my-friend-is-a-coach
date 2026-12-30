"""No tool of the coach has a field of the benchmark ride or of its series, and no draft of
the coach's puts one in a week (step B2), nor says that a generated week left the ride out
(step B4, part 2). Every row, session and number here is made up.

One thing of the ride does reach the coach, in a field every session always had: why it is
in its week. Since the follow-up to step B4 that sentence is the ride's own, where it was
the easy rides'; no tool, model or description changed for it.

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
from app.api.planned import SessionReason
from app.chat.contract import Message, Text, ToolResult
from app.chat.numbers import holds_a_number, unsupported_numbers
from app.chat.tools import TOOLS
from app.editing.commands import SENTENCES
from app.methodology.benchmark_rides import shipped
from app.methodology.loader import Installed
from app.planner.benchmarks import LEFT_OUT, REASON
from app.planner.model import Reason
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
def test_the_coach_reads_one_in_the_week_as_a_session_with_the_rides_own_reason(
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
    # Why it is in its week is its own sentence, as the page's route says it, in the two
    # tools that say a session's reason; no other tool says it, and no other session.
    assert page["reason"] == {"case": "fill", "sentence": REASON}
    in_the_week = [one for day in results[1]["days"] for one in day["planned"]]
    assert [one["reason"] for one in in_the_week if one["id"] == ride] == [REASON]
    assert [one["reason"] for one in in_the_week].count(REASON) == 1
    assert results[2]["reason"] == REASON
    assert [REASON in json.dumps(result) for result in results] == [
        False,
        True,
        True,
        False,
        False,
        False,
    ]
    # Each result is its tool's current model's, strictly: nothing of a tool changed.
    for name, result in zip(
        ("get_week", "get_planned_session"), (results[1], results[2]), strict=True
    ):
        model = typing.get_type_hints(TOOLS[name].run)["return"]
        again = model.model_validate_json(json.dumps(result), strict=True)
        assert json.loads(again.model_dump_json()) == result


@pytest.mark.db
def test_a_change_the_coach_drafts_of_a_week_that_holds_one_says_its_own_reason_on_both_sides(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient, offered: dict[str, Any]
) -> None:
    """The coach's change takes no benchmark ride, but the week it changes may hold one the
    athlete added: the draft's two sides are the routes' own (`preview_sides`), and say
    the ride as the editor's preview does."""
    body = {"week_start": MONDAY.isoformat(), "commands": [ADDING]}
    shown = api.post("/api/v1/commands/preview", json=body).json()
    applied = api.post("/api/v1/commands/apply", json={**body, "token": shown["token"]})
    assert applied.status_code == 200, applied.text
    week = applied.json()["week"]["sessions"]
    (ride,) = [one["id"] for one in week if one["title"] == "Benchmark ride"]
    another = next(one["id"] for one in week if one["id"] != ride and not one["key"])
    skipping = {
        "week_start": MONDAY.isoformat(),
        "commands": [{"type": "skip_session", "session": another}],
        "why": WHY,
    }

    drafted = call(engine, installed, rows.athlete_id, TOOLS["propose_changes"], skipping)

    assert drafted["refused"] is None
    for side in ("before", "after"):
        sessions = drafted["draft"][side]["sessions"]
        its_own = {"case": "fill", "sentence": REASON}
        assert [one["reason"] for one in sessions if one["id"] == ride] == [its_own], side
        assert [one["reason"]["sentence"] for one in sessions].count(REASON) == 1, side
    model = typing.get_type_hints(TOOLS["propose_changes"].run)["return"]
    again = model.model_validate_json(json.dumps(drafted), strict=True)
    assert json.loads(again.model_dump_json()) == drafted


def test_a_sessions_reason_is_a_sentence_to_every_tool_that_says_one() -> None:
    """A session's reason reaches the coach as a sentence: text in the four tools that copy
    it, and in a drafted change the routes' own pair, whose case is one of the planner's
    three and stays `fill` for the ride. So another sentence needs no tool changed
    (follow-up to step B4)."""
    field = "reason"
    said = {
        (name, model.__name__): model.model_fields[field].annotation
        for name, tool in TOOLS.items()
        for model in models_below(typing.get_type_hints(tool.run)["return"])
        if field in model.model_fields
    }

    assert {name: kind for (name, _), kind in said.items()} == {
        "get_week": str,
        "get_planned_session": str,
        "propose_brief": str,
        "propose_sessions": str,
        "propose_changes": SessionReason,
    }
    cases: object = SessionReason.model_fields["case"].annotation
    assert typing.get_args(cases) == typing.get_args(Reason) == ("key", "long", "fill")


def test_the_number_check_finds_no_number_in_the_rides_reason() -> None:
    """The sentence is in a tool's result, so it supports what a reply repeats of it. It
    holds no number: it adds nothing a reply could lean on, and a reply that says it is
    not warned for it."""
    assert not holds_a_number(REASON)
    shown = [
        Message(role="user", parts=(Text("Why is that ride in my week?"),)),
        Message(
            role="tool",
            parts=(ToolResult("a", json.dumps({"reason": REASON}), is_error=False),),
        ),
    ]
    assert unsupported_numbers(REASON, instructions="", shown=shown) == ()
    # It supports no number either: one a reply adds beside it is still warned.
    assert unsupported_numbers(f"{REASON} At 175 W.", instructions="", shown=shown) == ("175",)
