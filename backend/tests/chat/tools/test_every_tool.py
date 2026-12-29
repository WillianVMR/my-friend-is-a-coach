"""What holds for every tool of the coach (spec 15). Every row and number here is made up."""

import json
import types
import typing
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError
from sqlalchemy import Engine

from app.api.check_in import CheckIn, FuelAnswer, FuelGroup, RatingAnswer, RatingGroup
from app.api.plan import FuelSaid
from app.api.stats import CriticalPowerFit, CriticalPowerReading, PowerCurve, WindowCurve
from app.api.stats_pace_curve import (
    CriticalSpeedFit,
    CriticalSpeedReading,
    PaceCurve,
    PacePoint,
    WindowPaceCurve,
)
from app.api.stats_wellness import BandedDay, SleepDay, WellnessTrend
from app.api.steady import SteadyHalf, SteadyWork
from app.chat.contract import closed_schema
from app.chat.tools import TOOLS
from app.methodology.loader import Installed
from tests.chat.tools.test_adaptation_report import a_report
from tests.chat.tools.test_plan import BRIEF
from tests.chat.tools.world import (
    MONDAY,
    TODAY,
    Rows,
    a_long_series,
    assert_nothing_never_returned,
    call,
    every_row,
)

# Arguments each tool takes, for the tests of their shape.
SOME_ARGUMENTS: dict[str, dict[str, Any]] = {
    "get_athlete_state": {},
    "get_week": {"day": "2027-01-13"},
    "get_planned_session": {"session_id": "01940000-0000-7000-8000-000000000000"},
    "get_plan": {},
    "get_activity": {"activity_id": "01940000-0000-7000-8000-000000000000"},
    "get_adaptation_report": {"week": None},
    "get_load_history": {"first_day": "2027-01-01", "last_day": "2027-01-13", "series": "all"},
    "get_methodology": {},
    "get_brief_options": {},
    "get_race_day": {"day": None},
    "propose_brief": {
        "load": None,
        "split": None,
        "bricks": None,
        "days": None,
        "keys": [{"template": "bike_long_intervals", "level": 1}],
        "long": None,
        "why": "A made-up reason in plain words.",
    },
    "propose_sessions": {
        "week": "generate",
        "remove_all": True,
        "remove": [],
        "add": [
            {
                "day": "2027-01-19",
                "start": "18:00",
                "sport": "bike",
                "environment": "trainer",
                "title": "Made-up endurance ride",
                "purpose": "A made-up purpose in plain words.",
                "long": False,
                "steps": [
                    {
                        "kind": "work",
                        "seconds": 3600,
                        "metres": None,
                        "anchor": "ftp",
                        "range": [0.6, 0.7],
                        "power_equivalent": None,
                    }
                ],
            }
        ],
        "why": "A made-up reason in plain words.",
    },
    "propose_changes": {
        "week_start": "2027-01-18",
        "why": "A made-up reason in plain words.",
        "commands": [
            {
                "type": "add_session",
                "day": "2027-01-23",
                "start": "06:00",
                "template": "bike_endurance_trainer",
                "level": None,
                "seconds": 3600,
            }
        ],
    },
}


def test_the_registry_holds_the_tools_in_their_order() -> None:
    assert [(name, tool.label) for name, tool in TOOLS.items()] == [
        ("get_athlete_state", "Reading where you stand"),
        ("get_week", "Reading your week"),
        ("get_planned_session", "Reading a planned session"),
        ("get_plan", "Reading your plan"),
        ("get_activity", "Reading an activity"),
        ("get_adaptation_report", "Reading the weekly report"),
        ("get_load_history", "Reading your training load"),
        ("get_methodology", "Reading the methodology"),
        ("get_brief_options", "Reading what the week's brief may set"),
        ("get_race_day", "Reading the race day"),
        ("propose_brief", "Drafting the week's brief"),
        ("propose_sessions", "Writing the week's sessions"),
        ("propose_changes", "Proposed a change"),
    ]
    assert [spec.name for spec in TOOLS.specs] == list(TOOLS)
    assert len(set(TOOLS)) == 13
    # Only the drafts run at most once in one answer of the model, counted together.
    assert [name for name, tool in TOOLS.items() if tool.once_an_answer] == [
        "propose_brief",
        "propose_sessions",
        "propose_changes",
    ]


@pytest.mark.parametrize("name", list(SOME_ARGUMENTS))
def test_each_tools_arguments_are_closed(name: str) -> None:
    tool = TOOLS[name]
    schema = closed_schema(tool.arguments)

    assert tool.spec.schema == schema
    assert schema["additionalProperties"] is False
    assert sorted(schema["required"]) == sorted(schema["properties"])
    assert sorted(schema["properties"]) == sorted(SOME_ARGUMENTS[name])
    tool.arguments.model_validate_json(json.dumps(SOME_ARGUMENTS[name]), strict=True)
    with pytest.raises(ValidationError):
        tool.arguments.model_validate_json(
            json.dumps({**SOME_ARGUMENTS[name], "more": 1}), strict=True
        )


def described(schema: Any, name: str) -> Iterator[str]:
    """The description of every property of that name, wherever the schema holds it."""
    if isinstance(schema, dict):
        for key, one in schema.get("properties", {}).items():
            if key == name:
                yield one["description"]
        for value in schema.values():
            yield from described(value, name)
    elif isinstance(schema, list):
        for value in schema:
            yield from described(value, name)


@pytest.mark.parametrize(
    ("tool", "field"),
    [
        ("propose_brief", "why"),
        ("propose_sessions", "why"),
        ("propose_sessions", "title"),
        ("propose_sessions", "purpose"),
        ("propose_changes", "why"),
    ],
)
def test_a_text_the_athlete_reads_is_asked_for_in_their_language(tool: str, field: str) -> None:
    # Step 12 of the languages: read from the schema a provider is told about.
    (text,) = described(TOOLS[tool].spec.schema, field)

    assert "in the language the athlete writes in" in text


# The arguments a call stored before they were added lacks, each read with its default
# (R141): the schema sent requires them all the same.
DEFAULTED = {("propose_sessions", "week"): "generate"}


@pytest.mark.parametrize("name", [name for name, given in SOME_ARGUMENTS.items() if given])
def test_each_tool_with_arguments_needs_all_of_them(name: str) -> None:
    for left_out in SOME_ARGUMENTS[name]:
        given = {key: value for key, value in SOME_ARGUMENTS[name].items() if key != left_out}
        if (name, left_out) in DEFAULTED:
            read = TOOLS[name].arguments.model_validate_json(json.dumps(given), strict=True)
            assert getattr(read, left_out) == DEFAULTED[name, left_out]
            continue
        with pytest.raises(ValidationError):
            TOOLS[name].arguments.model_validate_json(json.dumps(given), strict=True)


# --- the units in the field names -------------------------------------------------------------


def models_in(annotation: Any) -> Iterator[type[BaseModel]]:
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        yield annotation
    for inner in typing.get_args(annotation):
        yield from models_in(inner)


def field_paths(model: type[BaseModel], prefix: str) -> Iterator[str]:
    for name, field in model.model_fields.items():
        path = f"{prefix}.{name}"
        yield path
        for inner in models_in(field.annotation):
            yield from field_paths(inner, path)


def models_below(model: type[BaseModel]) -> Iterator[type[BaseModel]]:
    """The model and every model its fields hold."""
    yield model
    for field in model.model_fields.values():
        for inner in models_in(field.annotation):
            yield from models_below(inner)


def every_field() -> list[str]:
    paths: list[str] = []
    for name, tool in TOOLS.items():
        result = typing.get_type_hints(tool.run)["return"]
        assert not isinstance(result, types.UnionType)
        paths.extend(field_paths(result, name))
    return paths


def test_no_tool_says_where_an_activity_came_from() -> None:
    """Neither whose recording it is nor its id at Intervals.icu leaves the machine (G4). The
    origin of a planned session, whom it was made by, is another thing and is sent."""
    named = [path for path in every_field() if path.endswith((".origin", ".intervals_id"))]

    assert named == [
        "get_week.days.planned.origin",
        "get_planned_session.origin",
        "propose_changes.draft.before.sessions.origin",
        "propose_changes.draft.after.sessions.origin",
    ]


def test_no_tool_has_a_field_of_the_recovery_signals_over_time() -> None:
    """Statistics answers the values of HRV, resting heart rate and sleep with their lines
    (`GET /stats/wellness`). None of it leaves the machine: the coach is given readiness's
    states and sentence alone (the athlete's pick 1a of step 10 of stage 4)."""
    theirs = set(models_below(WellnessTrend))
    assert theirs >= {BandedDay, SleepDay}

    for name, tool in TOOLS.items():
        assert not theirs & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    named = {path.rsplit(".", 1)[-1] for path in every_field()}
    assert not named & {
        "hrv",
        "resting_hr",
        "sleep",
        "sleep_seconds",
        "sleep_score",
        "recent",
        "usual",
        "short_under",
    }


def test_no_tool_has_a_field_of_the_power_and_pace_curves() -> None:
    """Neither curve of Statistics, nor the critical power and the critical speed read from it
    (`GET /stats/power-curve`, `GET /stats/pace-curve`), leaves the machine."""
    theirs = set(models_below(PowerCurve)) | set(models_below(PaceCurve))
    assert theirs >= {
        *(WindowCurve, CriticalPowerReading, CriticalPowerFit),
        *(WindowPaceCurve, PacePoint, CriticalSpeedReading, CriticalSpeedFit),
    }

    for name, tool in TOOLS.items():
        assert not theirs & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    named = {path.rsplit(".", 1)[-1] for path in every_field()}
    assert not named & {
        "curves",
        "points",
        "flat",
        "recorded",
        "critical_power",
        "critical_speed",
        "w_prime_joules",
        "d_prime_metres",
        "fit",
        "no_fit",
        "efforts",
        "fitted",
    }


def test_no_tool_has_a_field_of_a_rides_steady_work() -> None:
    """The page of an activity answers a ride's decoupling (`GET /activities/{id}/steady`).
    The coach is not given it: naming it in a tool is the athlete's decision."""
    theirs = set(models_below(SteadyWork))
    assert theirs == {SteadyWork, SteadyHalf}

    for name, tool in TOOLS.items():
        assert not theirs & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    named = {path.rsplit(".", 1)[-1] for path in every_field()}
    assert not named & {"decoupling_percent", "change_percent"}


def test_no_tool_says_what_a_session_takes() -> None:
    """The page of a planned session says how much carbohydrate it takes (step F1), and
    `get_planned_session` reads the page's own read: none of it reaches the coach."""
    for name, tool in TOOLS.items():
        assert FuelSaid not in set(models_below(typing.get_type_hints(tool.run)["return"])), name
    named = {path.rsplit(".", 1)[-1] for path in every_field()}
    assert not named & {"fuel", *FuelSaid.model_fields} - {"kind"}


def test_no_tool_has_a_field_of_the_check_in() -> None:
    """No tool returns a field or a value of what the athlete said of a workout, nor the
    Calendar's word that it was answered. A stored weekly report may say, by the outcome
    `rated_hard`, that a session was rated 9 or 10: `test_check_in_rule.py` holds that."""
    theirs = set(models_below(CheckIn))
    assert theirs == {CheckIn, RatingGroup, RatingAnswer, FuelGroup, FuelAnswer, FuelSaid}

    for name, tool in TOOLS.items():
        assert not theirs & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    named = {path.rsplit(".", 1)[-1] for path in every_field()}
    assert not named & {"check_in", "effort", "feel", "reasons"}


def unit_of(path: str) -> str | None:
    """The unit the number check reads from a field's name (`app.chat.numbers`)."""
    key = path.rsplit(".", 1)[-1]
    if key.endswith(("_s_per_km", "_s_per_100m")):
        return "pace"
    if key == "seconds" or key.endswith(("_s", "_seconds")):
        return "duration"
    if key == "meters" or key.endswith(("_m", "_meters")):
        return "distance"
    if key == "ratio" or key.endswith("_ratio"):
        return "ratio"
    return None


def test_the_fields_the_number_check_reads_a_unit_from_are_these() -> None:
    by_unit: dict[str, list[str]] = {"duration": [], "distance": [], "pace": [], "ratio": []}
    for path in every_field():
        unit = unit_of(path)
        if unit is not None:
            by_unit[unit].append(path)

    assert by_unit == {
        "duration": [
            "get_week.done.seconds",
            "get_week.planned.seconds",
            "get_week.planned.zones.seconds",
            "get_week.days.planned.seconds",
            "get_week.days.done.seconds",
            "get_planned_session.seconds",
            "get_planned_session.steps.seconds",
            "get_planned_session.steps.steps.seconds",
            "get_planned_session.done.seconds",
            "get_planned_session.done.work.seconds",
            "get_planned_session.done.work.found_seconds",
            "get_planned_session.done.work.in_range_seconds",
            "get_planned_session.done.work.below_seconds",
            "get_planned_session.done.work.above_seconds",
            "get_planned_session.done.work.missing_seconds",
            "get_planned_session.done.ceiling.seconds",
            "get_planned_session.done.ceiling.above_seconds",
            "get_plan.plan.brief.long.seconds",
            "get_activity.moving_seconds",
            "get_activity.elapsed_seconds",
            "get_activity.flags.start_seconds",
            "get_activity.flags.end_seconds",
            "get_activity.planned.seconds",
            "get_adaptation_report.sessions.seconds",
            "get_adaptation_report.sessions.done.seconds",
            "get_adaptation_report.unplanned.seconds",
            "get_methodology.distribution.short_week_under_seconds",
            "get_methodology.distribution.short_week_tolerance_seconds",
            "get_methodology.templates.steps.seconds",
            "get_methodology.templates.steps.steps.seconds",
            "get_methodology.templates.first_level.seconds",
            "get_methodology.templates.last_level.seconds",
            "get_methodology.templates.fill.shortest_seconds",
            "get_methodology.templates.fill.longest_seconds",
            "get_methodology.phases.key_templates.steps.seconds",
            "get_methodology.phases.key_templates.steps.steps.seconds",
            "get_methodology.phases.key_templates.first_level.seconds",
            "get_methodology.phases.key_templates.last_level.seconds",
            "get_methodology.phases.key_templates.fill.shortest_seconds",
            "get_methodology.phases.key_templates.fill.longest_seconds",
            "get_brief_options.long.least_seconds",
            "get_brief_options.long.most_seconds",
            "get_brief_options.long.lengths_seconds",
            "get_brief_options.long.methodology_seconds",
            "get_race_day.legs.duration_seconds",
            "get_race_day.legs.time_seconds",
            "get_race_day.warmups.seconds",
            "get_race_day.warmups.steps.seconds",
            "get_race_day.warmups.steps.steps.seconds",
            "propose_brief.brief.long.length_seconds",
            "propose_brief.week.planned_seconds",
            "propose_brief.week.by_sport.planned_seconds",
            "propose_brief.week.sessions.length_seconds",
            "propose_sessions.draft.sessions.length_seconds",
            "propose_sessions.draft.sessions.steps.seconds",
            "propose_sessions.draft.sessions.steps.steps.seconds",
            "propose_sessions.draft.planned_seconds",
            "propose_sessions.draft.by_sport.planned_seconds",
            "propose_changes.draft.before.sessions.seconds",
            "propose_changes.draft.before.seconds",
            "propose_changes.draft.before.by_sport.seconds",
            "propose_changes.draft.before.intensity.zones.seconds",
            "propose_changes.draft.after.sessions.seconds",
            "propose_changes.draft.after.seconds",
            "propose_changes.draft.after.by_sport.seconds",
            "propose_changes.draft.after.intensity.zones.seconds",
        ],
        "distance": [
            "get_week.days.done.distance_m",
            "get_planned_session.steps.distance_m",
            "get_planned_session.steps.steps.distance_m",
            "get_activity.distance_m",
            "get_race_day.legs.distance_m",
        ],
        "pace": [
            "get_athlete_state.thresholds.value_s_per_km",
            "get_athlete_state.thresholds.value_s_per_100m",
            "get_athlete_state.marker_goal.target_s_per_km",
            "get_athlete_state.marker_goal.target_s_per_100m",
            "get_athlete_state.marker_goals.target_s_per_km",
            "get_athlete_state.marker_goals.target_s_per_100m",
            "get_planned_session.made_with.threshold_pace_s_per_km",
            "get_planned_session.made_with.css_s_per_100m",
            "get_planned_session.steps.target_s_per_km",
            "get_planned_session.steps.target_s_per_100m",
            "get_planned_session.steps.steps.target_s_per_km",
            "get_planned_session.steps.steps.target_s_per_100m",
            "get_plan.plan.made_from.threshold_pace_s_per_km",
            "get_plan.plan.made_from.css_s_per_100m",
            "get_activity.pace_s_per_km",
            "get_activity.grade_adjusted_pace_s_per_km",
            "get_activity.threshold_pace_s_per_km",
            "get_activity.css_s_per_100m",
            # Step A6 of stage 5: the run's and the swim's proposals of the weekly report.
            "get_adaptation_report.changes.pace_s_per_km",
            "get_adaptation_report.changes.in_force_s_per_km",
            "get_adaptation_report.changes.css_s_per_100m",
            "get_adaptation_report.changes.in_force_s_per_100m",
            "get_race_day.legs.target.css_offset_s_per_100m",
            "get_race_day.legs.target.target_s_per_km",
            "get_race_day.legs.target.target_s_per_100m",
            "get_race_day.warmups.steps.target.css_offset_s_per_100m",
            "get_race_day.warmups.steps.target.target_s_per_km",
            "get_race_day.warmups.steps.target.target_s_per_100m",
            "get_race_day.warmups.steps.steps.target.css_offset_s_per_100m",
            "get_race_day.warmups.steps.steps.target.target_s_per_km",
            "get_race_day.warmups.steps.steps.target.target_s_per_100m",
        ],
        # A ratio supports its percent whatever its size (step 10 of stage 4).
        "ratio": [
            "get_planned_session.done.time_ratio",
            "get_planned_session.done.load_ratio",
            "get_activity.planned.time_ratio",
            "get_activity.planned.load_ratio",
            "get_adaptation_report.load.ratio",
            "get_adaptation_report.sessions.done.time_ratio",
            "get_adaptation_report.sessions.done.load_ratio",
            "get_race_day.legs.target.range_ratio",
            "get_race_day.legs.target.power_ftp_ratio",
            "get_race_day.legs.hr_ceiling_run_lthr_ratio",
            "get_race_day.warmups.steps.target.range_ratio",
            "get_race_day.warmups.steps.target.power_ftp_ratio",
            "get_race_day.warmups.steps.steps.target.range_ratio",
            "get_race_day.warmups.steps.steps.target.power_ftp_ratio",
        ],
    }


# --- on stored rows ---------------------------------------------------------------------------


@pytest.mark.db
def test_no_tool_returns_what_is_stored_and_never_returned(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    """On rows that hold a stream, a raw payload with a position, ids of Intervals.icu, the
    athlete's name, a heart-rate weighting and a resting heart rate, a week generated with a
    brief, and a weekly report."""
    a_report(engine, rows.athlete_id)
    generated = api.post(
        "/api/v1/plan/generate", json={"week_start": MONDAY.isoformat(), "brief": BRIEF}
    )
    assert generated.status_code == 200, generated.text
    planned = call(engine, installed, rows.athlete_id, TOOLS["get_week"], {"day": "2027-01-20"})
    (session_id, *_) = [one["id"] for day in planned["days"] for one in day["planned"]]

    results = [
        call(engine, installed, rows.athlete_id, TOOLS[name], arguments)
        for name, arguments in (
            ("get_athlete_state", {}),
            ("get_week", {"day": "2027-01-12"}),
            ("get_week", {"day": "2027-01-20"}),
            ("get_planned_session", {"session_id": session_id}),
            ("get_plan", {}),
            *(
                ("get_activity", {"activity_id": str(one)})
                for one in (rows.ride_id, rows.run_id, rows.swim_id, rows.hr_run_id)
            ),
            ("get_adaptation_report", {"week": None}),
            ("get_load_history", SOME_ARGUMENTS["get_load_history"]),
            ("get_methodology", {}),
            ("get_brief_options", {}),
            ("get_race_day", {"day": None}),
            ("propose_brief", SOME_ARGUMENTS["propose_brief"]),
            ("propose_sessions", SOME_ARGUMENTS["propose_sessions"]),
            ("propose_changes", SOME_ARGUMENTS["propose_changes"]),
        )
    ]

    # The plan's result holds the brief, its reason too.
    assert results[4]["plan"]["brief"]["why"] == BRIEF["why"]
    for result in results:
        assert_nothing_never_returned(result)


@pytest.mark.db
def test_the_load_history_of_180_days_stays_under_30000_characters_and_the_rest_under_20000(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    """With 180 days of series written as stored series are, at full precision, a week
    generated with a brief and a week of three activities. Nothing is rounded in a tool: the
    model reads the numbers the Statistics screen reads."""
    first = TODAY - timedelta(days=179)
    a_long_series(engine, rows.athlete_id, TODAY, 180)
    a_report(engine, rows.athlete_id)
    generated = api.post(
        "/api/v1/plan/generate", json={"week_start": MONDAY.isoformat(), "brief": BRIEF}
    )
    assert generated.status_code == 200, generated.text
    planned = call(engine, installed, rows.athlete_id, TOOLS["get_week"], {"day": "2027-01-20"})
    (session_id, *_) = [one["id"] for day in planned["days"] for one in day["planned"]]

    sizes = {
        # Written compact, as `model_dump_json` writes what the model reads.
        label: len(
            json.dumps(
                call(engine, installed, rows.athlete_id, TOOLS[name], arguments),
                separators=(",", ":"),
            )
        )
        for label, name, arguments in (
            ("get_athlete_state", "get_athlete_state", {}),
            ("get_week done", "get_week", {"day": "2027-01-12"}),
            ("get_week planned", "get_week", {"day": "2027-01-20"}),
            ("get_planned_session", "get_planned_session", {"session_id": session_id}),
            ("get_plan", "get_plan", {}),
            ("get_activity", "get_activity", {"activity_id": str(rows.ride_id)}),
            ("get_adaptation_report", "get_adaptation_report", {"week": None}),
            (
                "get_load_history 180 days",
                "get_load_history",
                {
                    "first_day": first.isoformat(),
                    "last_day": TODAY.isoformat(),
                    "series": "all",
                },
            ),
            ("get_methodology", "get_methodology", {}),
            ("get_brief_options", "get_brief_options", {}),
            ("get_race_day", "get_race_day", {"day": None}),
            ("propose_brief", "propose_brief", SOME_ARGUMENTS["propose_brief"]),
            ("propose_sessions", "propose_sessions", SOME_ARGUMENTS["propose_sessions"]),
            ("propose_changes", "propose_changes", SOME_ARGUMENTS["propose_changes"]),
        )
    }

    load_history = sizes.pop("get_load_history 180 days")
    assert load_history < 30_000, load_history
    assert all(size < 20_000 for size in sizes.values()), sizes


@pytest.mark.db
@pytest.mark.parametrize("name", list(SOME_ARGUMENTS))
def test_no_tool_stores_anything(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient, name: str
) -> None:
    """Every table's rows are the same before and after the tool ran, on rows that hold a
    week generated with a brief and a weekly report."""
    a_report(engine, rows.athlete_id)
    generated = api.post(
        "/api/v1/plan/generate", json={"week_start": MONDAY.isoformat(), "brief": BRIEF}
    )
    assert generated.status_code == 200, generated.text
    planned = call(engine, installed, rows.athlete_id, TOOLS["get_week"], {"day": "2027-01-20"})
    (session_id, *_) = [one["id"] for day in planned["days"] for one in day["planned"]]
    arguments = {
        **SOME_ARGUMENTS[name],
        **({"session_id": session_id} if name == "get_planned_session" else {}),
        **({"activity_id": str(rows.ride_id)} if name == "get_activity" else {}),
    }
    before = every_row(engine)

    call(engine, installed, rows.athlete_id, TOOLS[name], arguments)

    assert every_row(engine) == before
