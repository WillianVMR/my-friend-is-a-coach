"""The made-up answers the frontend is tested against are answers this API can give.

Nothing generates the frontend's types from the OpenAPI document (spec 16): they
are written by hand. What keeps the two sides together is a handful of made-up
answers in `frontend/src/test/examples`. The frontend's tests and its type check
run against them, and this test says each one is exactly what its route's
response model would send: no field missing, none added, every value of the
right kind.
"""

import json
import math
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time, timedelta
from fractions import Fraction
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from fastapi.routing import APIRoute
from pydantic import BaseModel

from app.adaptation import benchmarks as benchmark_rules
from app.adaptation.inweek import (
    AGAIN,
    CHANGE_RULE,
    CHANGE_SENTENCES,
    NOTE_RULE,
    NOTE_SENTENCES,
    NOTHING,
    RULES,
)
from app.adaptation.measured import measure
from app.adaptation.repeats import HR_END_SECONDS, HR_RISE_MIN_SECONDS, repeats
from app.adaptation.route_shape import route_shape
from app.adaptation.weekly import (
    BASIS_SENTENCES,
    COUNTS_SENTENCE,
    CSS_PROPOSAL_SENTENCE,
    LEVEL_SENTENCES,
    PACE_PROPOSAL_SENTENCE,
)
from app.api import (
    activities,
    activity_files,
    adapt_week,
    adaptation,
    athlete,
    availability,
    benchmarks,
    calendar,
    changes,
    check_in,
    coach,
    commands,
    goals,
    intervals_key,
    language,
    methodologies,
    plan,
    planned,
    preferences,
    publish,
    race_day,
    recording,
    route,
    stats,
    stats_benchmarks,
    stats_conditions,
    stats_pace_curve,
    stats_weeks,
    stats_wellness,
    steady,
    sync,
)
from app.api.coach_stream import Interrupted, Outcome
from app.api.matched import PACE_READ, touches
from app.athlete import availability as rules
from app.athlete import critical_speed, css_laps, ftp
from app.athlete.availability import WEEKDAYS
from app.athlete.benchmark_series import FTP_MOVED_NOTE, watts
from app.athlete.conditions import NO_LINES, Lines, Said, Stored, conditions_of
from app.athlete.critical_speed import RunEffort
from app.athlete.curve import BestEffort
from app.athlete.ftp import (
    ESTIMATE_SECONDS,
    FIT_SECONDS,
    MARGIN_SHARE,
    SHORTER_ASSUMES,
    SHORTER_SHARE,
    assess,
)
from app.athlete.recovery import LABEL
from app.athlete.split import fault
from app.athlete.week import week_of
from app.chat.contract import Usage
from app.chat.loop import Done, Failed, Reading, Stopped, TextOut
from app.chat.numbers import holds_a_number
from app.chat.sentences import FAILED, STOPPED
from app.chat.tools import TOOLS
from app.chat.tools.propose_brief import PROPOSE_BRIEF, ProposeResult
from app.editing.commands import SENTENCES
from app.editing.options import SESSION_COMMANDS, lengths_of
from app.editing.stored import COMMAND_TYPES
from app.ingestion.sync import TooManyDeletions
from app.methodology.benchmark_rides import shipped as shipped_benchmarks
from app.methodology.loader import INSTALLED_DIR, load_file
from app.methodology.schema import FillTemplate, KeyTemplate, Sport
from app.planner import bricks, fuel, race
from app.planner.benchmarks import REASON as BENCHMARK_REASON
from app.planner.benchmarks import session_reason_sentence
from app.planner.brief import LEAST_PERCENT, STEP_PERCENT, on_the_steps
from app.planner.fill import STEP, planned_shares
from app.planner.model import (
    REASONS,
    Item,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    Snapshot,
    flat_steps,
    reason_sentence,
)
from app.planner.plan import NOTHING_FITS, empty_phase_text, template_name
from app.planner.sessions import benchmark_session
from app.planner.shares import shares_against
from app.planner.targets import nearest_whole
from app.planner.week import LIMITED_BY, limited_by_sentence
from app.planner.zones import TimeInZones
from app.publishing import decide_race
from app.publishing.decide_race import CANNOT_LEG, PUBLISHED_SENTENCES, StoredLeg
from app.publishing.events import sent_hash
from app.publishing.race import CannotSend, leg_event, leg_external_id, leg_name
from app.publishing.text import percents, workout_text
from app.validation.violation import case_of

EXAMPLES = Path(__file__).resolve().parents[3] / "frontend" / "src" / "test" / "examples"

MODELS: dict[str, type[BaseModel]] = {
    "stats-load.json": stats.LoadSeries,
    "stats-power-curve.json": stats.PowerCurve,
    "stats-pace-curve.json": stats_pace_curve.PaceCurve,
    "stats-data-check.json": stats.DataCheck,
    "stats-data-check-power-curve.json": stats.PowerCurveCheck,
    "stats-volume.json": stats_weeks.Volume,
    "stats-compliance.json": stats_weeks.Compliance,
    "stats-distribution.json": stats_weeks.Distribution,
    "stats-wellness.json": stats_wellness.WellnessTrend,
    "stats-benchmarks.json": stats_benchmarks.BenchmarkPoints,
    "stats-conditions.json": stats_conditions.ConditionsLog,
    # The sync routes the frontend calls, the history import among them.
    "sync-status.json": sync.SyncStatus,
    # The account's API key, saved and removed (step D2 of stage 5).
    "intervals-connection.json": intervals_key.IntervalsConnection,
    # The language the account chose (step 1 of the languages).
    "language.json": language.AccountLanguage,
    "sync-run.json": sync.SyncRun,
    "sync-backfill.json": sync.Backfill,
    "sync-streams.json": sync.StreamsBatch,
    # The 409 of the history import and of a sync that would mark much as deleted.
    "sync-refused.json": sync.DeletionsRefused,
    "calendar.json": calendar.Calendar,
    "activity.json": activities.ActivityDetail,
    # A run outdoors, with its pace and its grade-adjusted pace (step A1 of stage 5).
    "activity-run.json": activities.ActivityDetail,
    # A ride read from a file the athlete uploaded, which Intervals.icu has not.
    "activity-file.json": activities.ActivityDetail,
    # The recording of a ride outdoors, as its page draws it (step 1 of the activity page).
    "activity-recording.json": recording.Recording,
    # The line of that ride's route, on the points of its recording.
    "activity-route.json": route.ActivityRoute,
    # The steady work of a ride on the trainer, on its page (decoupling).
    "activity-steady.json": steady.SteadyWork,
    # What the athlete said of a workout, as its page reads it and each write answers it.
    "activity-check-in.json": check_in.CheckIn,
    # A workout's conditions, as a write of what the athlete says of them answers them.
    "activity-conditions.json": activities.ActivityConditions,
    # A ride fetched from Garmin, which Intervals.icu has not.
    "activity-garmin.json": activities.ActivityDetail,
    "athlete.json": athlete.Profile,
    "athlete-thresholds.json": athlete.Thresholds,
    "athlete-thresholds-confirmed.json": athlete.ThresholdsConfirmed,
    "athlete-thresholds-intervals.json": athlete.IntervalsThresholds,
    "athlete-thresholds-css-from-test.json": athlete.CssFromTest,
    "athlete-threshold-proposals.json": athlete.ThresholdProposals,
    # A file of a ride and a run, whose run is another recording of one already here.
    "file-stored.json": activity_files.FileStored,
    "goals.json": goals.Goals,
    # The benchmark ride's series, as the read and each of its two writes answer them.
    "benchmark-series.json": benchmarks.BenchmarkSeriesAnswer,
    "availability.json": availability.Availability,
    "availability-overrides.json": availability.Overrides,
    "preferences.json": preferences.Preferences,
    "methodologies.json": methodologies.Methodologies,
    "methodology.json": methodologies.MethodologyDetail,
    "plan.json": plan.Plan,
    "plan-weeks.json": plan.PlanWeeks,
    "plan-session.json": plan.PlannedSessionDetail,
    # A week and a session's page with a session the coach wrote (step C4 of the coach).
    "plan-weeks-written.json": plan.PlanWeeks,
    "plan-session-written.json": plan.PlannedSessionDetail,
    # A benchmark ride, in watts (step B2).
    "plan-session-benchmark.json": plan.PlannedSessionDetail,
    # A key run whose work was read by grade-adjusted pace (step A1 of stage 5).
    "plan-session-run.json": plan.PlannedSessionDetail,
    # What a brief of the week may hold (the week brief, stage 3), read by Planning's brief.
    "plan-brief.json": plan.WeekBriefOptions,
    "publish-status.json": publish.PublishStatus,
    "publish-run.json": publish.PublishRun,
    # The check for outside edits and the athlete's answer (step 21 of stage 3).
    "publish-check.json": publish.PublishChecked,
    "publish-outside.json": planned.SessionOutside,
    # The commands that edit a week (step 11 of stage 3), read by Planning's editor since step 12.
    "commands-preview.json": commands.CommandsPreview,
    "commands-apply.json": commands.CommandsApplied,
    # What an edit of a week may hold now (step 12 of stage 3).
    "commands-options.json": commands.EditOptions,
    # The history of a week (step 13 of stage 3), read by Planning's History.
    "changes.json": changes.WeekHistory,
    # Adapt the rest of this week (step 8 of stage 4): a preview that proposes a change,
    # and one with nothing to adapt. Its apply answers as the commands' apply does.
    "adaptation-week-preview.json": adapt_week.WeekAdaptation,
    "adaptation-week-preview-nothing.json": adapt_week.WeekAdaptation,
    # The coach (step C1 of the coach), read by its panel and Settings since step C2.
    # Each event of a turn's stream has its own, checked against the model of its data.
    "coach.json": coach.CoachStatus,
    "coach-conversations.json": coach.Conversations,
    "coach-conversation.json": coach.ConversationDetail,
    # A conversation whose draft of a brief builds a week that breaks a rule.
    "coach-conversation-brief-warned.json": coach.ConversationDetail,
    # Conversations whose last message holds a draft of sessions: a whole week, and a
    # single change (step C4 of the coach).
    "coach-conversation-sessions.json": coach.ConversationDetail,
    "coach-conversation-sessions-change.json": coach.ConversationDetail,
    # A conversation whose last message holds a draft of a change through the editor's
    # commands (step 9 of stage 4).
    "coach-conversation-changes.json": coach.ConversationDetail,
    "coach-event-text.json": coach.TextEvent,
    "coach-event-tool.json": coach.ToolEvent,
    "coach-event-done.json": coach.DoneEvent,
    "coach-event-stopped.json": coach.StoppedEvent,
    "coach-event-error.json": coach.ErrorEvent,
    # The weekly report (step 6 of stage 4), and Planning's read of it (step 7).
    "adaptation-report.json": adaptation.AdaptationReportAnswer,
    "adaptation-run.json": adaptation.AdaptationRun,
    "adaptation-planning.json": adaptation.AdaptationPlanning,
    # An event's race day (step B2 of stage 5): a half triathlon with every threshold, and
    # a 10 km run without the run's threshold pace.
    "race-day-half.json": race_day.RaceDay,
    "race-day-10k.json": race_day.RaceDay,
}


def _examples() -> Path:
    if not EXAMPLES.is_dir():
        # A container that mounts only the backend has no frontend to read.
        # CI checks out the whole repository, so there it is an error.
        if os.environ.get("CI"):
            pytest.fail(f"The frontend's examples are missing: {EXAMPLES}")
        pytest.skip("the frontend sources are not here")
    return EXAMPLES


@pytest.mark.parametrize("name", sorted(MODELS))
def test_an_example_is_what_the_route_would_send(name: str) -> None:
    text = (_examples() / name).read_text()

    sent = MODELS[name].model_validate_json(text, strict=True).model_dump(mode="json")

    assert sent == json.loads(text)


def test_every_example_has_a_model() -> None:
    assert sorted(path.name for path in _examples().glob("*.json")) == sorted(MODELS)


def test_the_recordings_example_is_one_of_12_points() -> None:
    drawn = json.loads((_examples() / "activity-recording.json").read_text())

    lists = [
        drawn["seconds"],
        drawn["distance_m"],
        drawn["altitude"],
        drawn["gradient_percent"],
        *(drawn[part][of] for part in ("power", "heart_rate") for of in ("mean", "highest")),
    ]
    assert [len(one) for one in lists] == [12] * len(lists)
    # No more than 600 seconds: a point a second, whose mean is its highest.
    assert drawn["point_seconds"] == 1
    assert drawn["power"]["mean"] == drawn["power"]["highest"]
    assert drawn["heart_rate"]["mean"] == drawn["heart_rate"]["highest"]


def test_the_recordings_example_has_the_work_its_own_points_hold() -> None:
    """3 x 2 s of work at 211 to 225 W on its one point a second."""
    drawn = json.loads((_examples() / "activity-recording.json").read_text())
    planned = PlannedStep(
        kind="work",
        seconds=2,
        anchor="ftp",
        range=(0.844, 0.9),
        power_equivalent=None,
        resolved=(211, 225),
    )
    steps = (PlannedRepeat(count=3, steps=(planned,)),)
    time = [float(one) for one in drawn["seconds"]]
    power = [math.nan if one is None else float(one) for one in drawn["power"]["mean"]]
    found = repeats(
        steps,
        starts=measure(steps, time=time, effort=power).starts,
        moments=time,
        effort=power,
        heart_rate=[float(one) for one in drawn["heart_rate"]["mean"]],
    )
    flags = [(one["start_seconds"], one["end_seconds"]) for one in drawn["flags"]]

    assert drawn["work"]["repeats"] == [
        {**asdict(one), "flagged": touches(one.starts_at, one.ends_at, flags)} for one in found
    ]
    assert drawn["work"]["hr_end_seconds"] == HR_END_SECONDS
    assert drawn["work"]["hr_rise_min_seconds"] == HR_RISE_MIN_SECONDS


def test_the_recordings_example_has_the_road_its_own_points_hold() -> None:
    """Its gradients and its climb are the route's own of its points. A climb is at least
    500 m long, so its made-up road is ridden faster than anyone could: 640 m in 11 s."""
    example = json.loads((_examples() / "activity-recording.json").read_text())
    stored = {
        "time": [float(one) for one in example["seconds"]],
        "distance": [float(one) for one in example["distance_m"]],
        "altitude": [float(one) for one in example["altitude"]],
        "heart_rate": [float(one) for one in example["heart_rate"]["mean"]],
        "power": [math.nan if one is None else float(one) for one in example["power"]["mean"]],
    }
    flags = [(one["start_seconds"], one["end_seconds"]) for one in example["flags"]]

    drawn = recording.drawn(stored, sport="bike", measured_power=True, indoor=False)
    climbs = recording.recording_climbs(
        stored, sport="bike", measured_power=True, indoor=False, flagged=flags
    )

    assert drawn is not None
    said = drawn.model_dump()
    for name in ("seconds", "distance_m", "altitude", "gradient_percent", "gradient_window_m"):
        assert example[name] == said[name]
    assert climbs is not None
    assert len(climbs.climbs) == 1
    assert example["climbs"] == climbs.model_dump()


def test_the_routes_example_is_of_the_recordings_own_points() -> None:
    """An invented shape with a hole, on the points of the recording's example, its climb that
    example's. Its place is made up, in the open sea, and its degrees give its metres."""
    example = json.loads((_examples() / "activity-route.json").read_text())
    drawn = json.loads((_examples() / "activity-recording.json").read_text())

    assert drawn["route_offered"] is True
    assert example["point_seconds"] == drawn["point_seconds"]
    assert len(example["east_m"]) == len(example["north_m"]) == len(drawn["seconds"])
    held = [index for index, one in enumerate(example["east_m"]) if one is not None]
    assert held == [index for index, one in enumerate(example["north_m"]) if one is not None]
    assert (example["first_point"], example["last_point"]) == (held[0], held[-1])
    assert len(held) < len(drawn["seconds"])
    for metres, extent in (("east_m", "width_m"), ("north_m", "height_m")):
        placed = [one for one in example[metres] if one is not None]
        assert (min(placed), max(placed)) == (0, example[extent])
    of_the_degrees = route_shape(
        drawn["seconds"],
        list(zip(example["latitude_deg"], example["longitude_deg"], strict=True)),
        order="latitude_first",
    )
    assert of_the_degrees is not None
    for metres in ("east_m", "north_m"):
        for said, worked_out in zip(example[metres], getattr(of_the_degrees, metres), strict=True):
            assert (said is None) == (worked_out is None)
            # Five decimals of a degree are about a metre.
            assert said is None or abs(said - worked_out) <= 2
    assert example["climbs"] == [
        {
            "first_point": one["starts_at"] // drawn["point_seconds"],
            "last_point": one["ends_at"] // drawn["point_seconds"],
        }
        for one in drawn["climbs"]["climbs"]
    ]


def test_the_steady_works_example_says_what_its_halves_hold() -> None:
    """As if its whole watts and beats were the means themselves."""
    example = json.loads((_examples() / "activity-steady.json").read_text())
    first, second = (
        example[half]["power_watts"] / example[half]["heart_rate_bpm"]
        for half in ("first", "second")
    )

    assert example["decoupling_percent"] == round((first - second) / first * 100, 1)
    assert example["direction"] == "fell"
    assert example["change_percent"] == example["decoupling_percent"]


def test_the_distributions_example_adds_up() -> None:
    """The zones to the time counted, the sports to all three together, and the shares."""
    example = json.loads((_examples() / "stats-distribution.json").read_text())
    names = ("low", "moderate", "high", "counted_seconds", "of_seconds", "activities")

    for week in example["weeks"]:
        assert (week["aim"] is None) != (week["no_aim"] is None)
        for held in (week, week["four_weeks"]):
            for view in (held["power_pace"], held["heart_rate"]):
                every, *sports = view["scopes"]
                assert [one["scope"] for one in sports] == example["sports"]
                assert {name: every[name] for name in names} == {
                    name: sum(one[name] for one in sports) for name in names
                }
                for one in view["scopes"]:
                    counted = one["low"] + one["moderate"] + one["high"]
                    assert one["counted_seconds"] == counted
                    assert (one["shares"] is None) == (counted == 0)
                    assert one["shares"] is None or one["shares"] == {
                        zone: round(one[zone] / counted, 6) for zone in ("low", "moderate", "high")
                    }
            assert held["planned"] == [] or held["planned"][0]["seconds"] == sum(
                one["seconds"] for one in held["planned"][1:]
            )


def test_the_wellness_example_says_the_rules_and_shows_every_state() -> None:
    """What does not turn on the athlete is the route's own, and a day's state is what its
    lines say, none of them being near enough to its value for the rounding to matter."""
    example = json.loads((_examples() / "stats-wellness.json").read_text())
    fixed = ("label", "flagged", "not_enough", "rules", "after_altitude")
    # Without an athlete nothing is read, and the clock is not asked.
    unread: Any = None
    nothing = stats_wellness.read_wellness(unread, None, 1, now=unread).model_dump(mode="json")
    assert {name: example[name] for name in fixed} == {name: nothing[name] for name in fixed}
    days = [date.fromisoformat(one["day"]) for one in example["days"]]
    assert days == [days[0] + timedelta(days=after) for after in range(len(days))]
    assert example["today"] == example["days"][-1]["day"]

    seen: dict[str, set[str]] = {"hrv": set(), "resting_hr": set(), "sleep": set()}
    for one in example["days"]:
        for signal in ("hrv", "resting_hr"):
            held = one[signal]
            assert (held["low"] is None) == (held["high"] is None)
            if held["recent"] is None or held["low"] is None:
                state = "not_enough_data"
            elif signal == "hrv":
                state = "flagged" if held["recent"] < held["low"] else "fine"
            else:
                state = "flagged" if held["recent"] > held["high"] else "fine"
            assert held["state"] == state, (one["day"], signal)
            seen[signal].add(state)
        night = one["sleep"]
        shortfall = example["rules"]["sleep_shortfall_minutes"] * 60
        assert (night["usual"] is None) == (night["short_under"] is None)
        assert night["usual"] is None or night["usual"] - night["short_under"] == shortfall
        if night["seconds"] is None or night["short_under"] is None:
            state = "not_enough_data"
        else:
            state = "flagged" if night["seconds"] < night["short_under"] else "fine"
        assert night["state"] == state, one["day"]
        seen["sleep"].add(state)
    assert all(len(states) == 3 for states in seen.values())
    # A day with no record is there, its values null.
    assert any(
        one["hrv"]["value"] is one["resting_hr"]["value"] is one["sleep"]["seconds"] is None
        for one in example["days"]
    )


def test_the_power_curves_example_has_the_fit_of_the_efforts_it_gives() -> None:
    """Its curves keep a few durations only; an effort fitted at one of them is the curve's."""
    example = json.loads((_examples() / "stats-power-curve.json").read_text())
    last, reading = example["curves"][0], example["critical_power"]
    efforts = reading["fit"]["efforts"]
    found = ftp.critical_power_of(
        [
            BestEffort(one["seconds"], one["watts"], date.fromisoformat(one["day"]))
            for one in efforts
        ]
    )
    drawn = {one["seconds"]: one for one in last["points"]}

    assert found is not None
    assert len(found.efforts) == len(efforts)
    assert all(drawn.get(one["seconds"], one) == one for one in efforts)
    assert (reading["first_day"], reading["last_day"]) == (last["first_day"], last["last_day"])
    assert reading["fit"] == {
        "watts": found.watts,
        "w_prime_joules": found.w_prime_joules,
        "efforts": efforts,
        "fitted": [asdict(one) for one in ftp.fitted_curve(found)],
    }


def test_the_pace_curves_example_has_the_fit_of_its_own_efforts() -> None:
    """And a period whose runs are too short for one."""
    example = json.loads((_examples() / "stats-pace-curve.json").read_text())
    last, before, _ = example["curves"]
    reading = example["critical_speed"]

    def fit_of(curve: dict[str, Any]) -> critical_speed.Fit | critical_speed.NoFit:
        return critical_speed.fit_or_why(
            [
                critical_speed.RunEffort(
                    one["seconds"], one["metres"], date.fromisoformat(one["day"])
                )
                for one in curve["flat"]
            ]
        )

    for curve in example["curves"]:
        for one in (*curve["flat"], *curve["recorded"]):
            assert one["pace"] == critical_speed.pace_over(one["metres"], one["seconds"])
    found = fit_of(last)
    assert isinstance(found, critical_speed.Fit)
    assert (reading["first_day"], reading["last_day"]) == (last["first_day"], last["last_day"])
    assert reading["fit"] == {
        "pace": critical_speed.pace_of(found.critical_speed),
        "d_prime_metres": found.d_prime_metres,
        "efforts": last["flat"],
        "fitted": [
            {**asdict(one), "metres": round(one.metres, 1)}
            for one in critical_speed.fitted_curve(found)
        ],
    }
    assert fit_of(before) == "too_few_durations"


@pytest.mark.parametrize(
    "screen",
    [
        stats,
        stats_benchmarks,
        stats_conditions,
        stats_pace_curve,
        stats_weeks,
        stats_wellness,
        calendar,
        activities,
        activity_files,
        recording,
        route,
        steady,
        check_in,
        athlete,
        goals,
        benchmarks,
        availability,
        preferences,
        methodologies,
        intervals_key,
        language,
        sync,
        plan,
        publish,
        commands,
        changes,
        adapt_week,
        coach,
        adaptation,
        race_day,
    ],
)
def test_every_route_the_screens_read_has_an_example(
    screen: ModuleType,
) -> None:
    answered = {
        route.response_model
        for route in screen.router.routes
        if isinstance(route, APIRoute) and _named(route) not in ANSWER_NO_MODEL
    }

    assert answered <= set(MODELS.values())


# The routes a screen reads that answer no JSON model, each for what it is: the removal of
# an upload and the delete of a conversation answer 204 with no body, and a turn answers a
# stream of events, each event's data with an example of its own
# (`test_each_event_of_a_turn_has_an_example`).
ANSWER_NO_MODEL = {
    ("DELETE", "/api/v1/activities/{activity_id}"),
    ("DELETE", "/api/v1/coach/conversations/{conversation_id}"),
    ("POST", "/api/v1/coach/conversations/{conversation_id}/messages"),
}

# The events of a turn's stream, by the name each is sent under, and the model of its data.
TURN_EVENTS: dict[str, type[BaseModel]] = {
    "text": coach.TextEvent,
    "tool": coach.ToolEvent,
    "done": coach.DoneEvent,
    "stopped": coach.StoppedEvent,
    "error": coach.ErrorEvent,
}


def _named(route: APIRoute) -> tuple[str, str]:
    """A route by its one method and its path."""
    methods = sorted(route.methods or ())
    assert len(methods) == 1, route.path
    return methods[0], route.path


def test_the_routes_that_answer_no_model_are_these_and_answer_none() -> None:
    routes = [
        route
        for router in (activities.router, coach.router)
        for route in router.routes
        if isinstance(route, APIRoute)
    ]
    by_name = {_named(route): route for route in routes}

    assert set(by_name) >= ANSWER_NO_MODEL
    for name in ANSWER_NO_MODEL:
        assert by_name[name].response_model is None, name
    for name, delete in by_name.items():
        if name[0] == "DELETE":
            assert delete.status_code == 204, name
    stream = by_name[("POST", "/api/v1/coach/conversations/{conversation_id}/messages")]
    assert "text/event-stream" in stream.responses[200]["content"]


def test_each_event_of_a_turn_has_an_example() -> None:
    """Every event model of the coach's routes is one of the turn's events, and each has
    an example, `coach-event-<name>.json`, checked against it by
    `test_an_example_is_what_the_route_would_send`."""
    event_models = {
        one
        for one in vars(coach).values()
        if isinstance(one, type) and issubclass(one, BaseModel) and one.__name__.endswith("Event")
    }

    assert event_models == set(TURN_EVENTS.values())
    for name, model in TURN_EVENTS.items():
        assert MODELS[f"coach-event-{name}.json"] is model


def test_a_turn_sends_each_event_under_its_name_with_data_of_its_model() -> None:
    usage = Usage(input_tokens=1, output_tokens=2, cache_read_tokens=3, cache_write_tokens=4)
    outcomes: list[Outcome] = [
        TextOut(text="Made up."),
        Reading(label="Made-up label"),
        Done(message_id=uuid.uuid4(), unsupported_numbers=(), usage=usage),
        Stopped(reason=next(iter(STOPPED))),
        Failed(kind="provider_error"),
        Interrupted(),
    ]
    sent: set[str] = set()
    for outcome in outcomes:
        event_line, data_line, *_ = coach.encode(outcome).decode().split("\n")
        name = event_line.removeprefix("event: ")
        TURN_EVENTS[name].model_validate_json(data_line.removeprefix("data: "), strict=True)
        sent.add(name)

    assert sent == set(TURN_EVENTS)


def test_the_page_of_a_planned_session_has_an_example() -> None:
    """Named on its own: the route of step 12's page of a planned session."""
    (route,) = [
        one
        for one in plan.router.routes
        if isinstance(one, APIRoute) and one.path == "/api/v1/plan/sessions/{session_id}"
    ]

    assert route.response_model is plan.PlannedSessionDetail
    assert MODELS["plan-session.json"] is plan.PlannedSessionDetail


@pytest.mark.parametrize("name", [n for n, m in MODELS.items() if m is plan.PlannedSessionDetail])
def test_the_page_examples_say_what_the_rule_says_they_take(name: str) -> None:
    """Each a session read alone. The answer has no category, so the column is taken from
    `key`: true of these made-up examples, not a rule, since a key session can be of
    category low (step F1)."""
    example = json.loads((_examples() / name).read_text())
    assert example["brick"] is None

    said = fuel.target(
        fuel.shipped().file,
        sport=example["sport"],
        seconds=example["seconds"],
        category="high" if example["key"] else "low",
    )

    assert example["fuel"] == asdict(said)


def test_the_benchmark_series_example_is_of_the_shipped_ride_and_its_watts() -> None:
    example = json.loads((_examples() / "benchmark-series.json").read_text())
    ride = shipped_benchmarks().ride

    assert example["benchmark"] == {"id": ride.id, "name": ride.name}
    for one in (example["open"], *example["earlier"]):
        assert one["steady_w"] == watts(ride, one["ftp_w"])
    assert example["open"]["note"] == FTP_MOVED_NOTE


def test_the_benchmarks_done_of_the_example_are_as_the_route_leaves_them_off() -> None:
    """The shipped ride at the watts its series has, on the line or off it as the rules say."""
    example = json.loads((_examples() / "stats-benchmarks.json").read_text())
    ride = shipped_benchmarks().ride

    assert example["benchmark"] == {"id": ride.id, "name": ride.name}
    assert example["held_within_percent"] == round(benchmark_rules.HELD_WITHIN * 100)
    started = [one["started_on"] for one in example["series"]]
    assert started == sorted(started, reverse=True)
    for series in example["series"]:
        assert series["steady_w"] == watts(ride, series["ftp_w"])
        ridden = [point["ridden_on"] for point in series["points"]]
        assert ridden == sorted(ridden)
        for point in series["points"]:
            apart = abs(point["held_w"] - series["steady_w"]) / series["steady_w"]
            held = apart <= benchmark_rules.HELD_WITHIN
            assert point["on_the_line"] is held
            assert point["left_off"] == (None if held else benchmark_rules.OTHER_WATTS)
    assert example["no_series"]
    for point in example["no_series"]:
        assert (point["on_the_line"], point["left_off"]) == (False, benchmark_rules.NO_SERIES)


def test_the_refusal_example_says_what_the_code_says_for_its_counts() -> None:
    """The sentence of the made-up refusal is the one the import sends for those counts."""
    example = json.loads((_examples() / "sync-refused.json").read_text())
    counts = example["deletions"]
    refusal = TooManyDeletions(
        gone=counts["gone"],
        stored=counts["stored"],
        **{
            day: date.fromisoformat(counts[day])
            for day in ("oldest", "newest", "first_gone", "last_gone")
        },
    )

    # The import's 409 is the sentence without its full stop.
    assert example["detail"] == refusal.sentence.removesuffix(".")
    assert (counts["gone"], counts["stored"]) == (12, 269)


def test_the_proposal_example_is_what_the_formulas_give() -> None:
    """The made-up proposal is not only well-formed: its numbers are the formulas' own.

    Made up: an FTP in force of 250, a best 20 minutes of 276 W, and nine
    efforts for the fit held at CP + W' / t with CP 258 and W' 18,000. Worked
    out by hand:

    - estimate: 276 * 19 / 20 = 5244 / 20 = 262.2 W, the nearest whole watt 262
    - difference: (262 - 250) / 250 = 12 / 250 = 0.048, more than 0.02: above
    - each effort's work is (258 + 18000 / t) * t = 258 * t + 18000, on one
      line, so the fit gives critical power 258 and W' 18,000
    - the cross-check's difference: (258 - 262.2) / 262.2 = -4.2 / 262.2
      = -0.0160183066...; 100 * 258 = 25800 >= 97 * 262.2 = 25433.4: it supports
    - above by more than 2% and supported: proposed

    Two values do not end: 18000 / 420 = 42.857142..., so the 7-minute effort is
    300.857142... W, and the cross-check's difference. The example holds the
    shortest decimal that reads back as the very float the API computes, which
    is what it serializes. That is made sure of here: each effort is compared,
    float for float, with 258 + 18000 / t, and the difference with what assess
    gives from the example's own efforts, by equality and not by approximation.
    """
    example = json.loads((_examples() / "athlete-threshold-proposals.json").read_text())
    proposal, *_ = example["proposals"]
    shown = proposal["estimate"]
    shown_check = shown["cross_check"]
    efforts = [
        BestEffort(seconds=one["seconds"], watts=one["watts"], day=date.fromisoformat(one["day"]))
        for one in shown_check["efforts"]
    ]
    best = BestEffort(
        seconds=ESTIMATE_SECONDS,
        watts=shown["best"]["watts"],
        day=date.fromisoformat(shown["best"]["day"]),
    )

    assessed = assess(sorted([*efforts, best], key=lambda one: one.seconds), proposal["in_force"])

    assert [one["seconds"] for one in shown_check["efforts"]] == list(FIT_SECONDS)
    assert [one["watts"] for one in shown_check["efforts"]] == [
        258 + 18000 / seconds for seconds in FIT_SECONDS
    ]
    assert (proposal["in_force"], shown["best"]["watts"]) == (250, 276)
    assert assessed.estimate is not None
    assert assessed.cross_check is not None
    # 276 * 19 / 20 = 262.2; to the nearest whole watt 262.
    assert (shown["watts"], shown["value"]) == (262.2, 262)
    assert (assessed.estimate.watts, assessed.estimate.value) == (shown["watts"], shown["value"])
    # (262 - 250) / 250 = 0.048.
    assert shown["difference"] == 0.048
    assert assessed.share == shown["difference"]
    # The work of every effort is 258 * t + 18000, so the line is CP 258.
    assert shown_check["critical_power"] == 258
    assert assessed.cross_check.critical_power == shown_check["critical_power"]
    # (258 - 262.2) / 262.2 = -0.0160183066...
    assert shown_check["difference"] == (258 - 262.2) / 262.2
    assert assessed.cross_check.difference == shown_check["difference"]
    # 25800 >= 25433.4.
    assert assessed.cross_check.supports is shown_check["supports"] is True
    assert assessed.verdict == proposal["verdict"] == "proposed"
    # The shares the screen is told are the rules' own.
    assert (shown["share"], shown["margin"], shown_check["tolerance"]) == (0.95, 0.02, 0.03)
    # The estimate from shorter efforts (step A5 of stage 5), from the same nine efforts:
    # CP 258, 258 * 19 / 20 = 245.1, to the nearest whole watt 245; (245 - 250) / 250 =
    # -0.02, in line. The 20-minute estimate is above, so the verdict rests on it.
    shorter = proposal["shorter"]
    assert assessed.shorter is not None
    assert proposal["basis"] == assessed.basis == "twenty_minutes"
    assert shorter["efforts"] == shown_check["efforts"]
    assert shorter["critical_power"] == assessed.shorter.critical_power == 258
    assert (shorter["watts"], shorter["value"]) == (245.1, 245)
    assert (assessed.shorter.watts, assessed.shorter.value) == (shorter["watts"], shorter["value"])
    assert shorter["difference"] == assessed.shorter_share == -0.02
    assert (shorter["share"], shorter["margin"]) == (SHORTER_SHARE, MARGIN_SHARE)
    assert shorter["assumes"] == SHORTER_ASSUMES
    # The period is the 90 days that end today: 2026-09-03 to 2026-12-01.
    assert (example["today"], proposal["first_day"], proposal["last_day"]) == (
        "2026-12-01",
        "2026-09-03",
        "2026-12-01",
    )
    assert all(
        proposal["first_day"] <= one.day.isoformat() <= proposal["last_day"]
        for one in [*efforts, best]
    )


def test_the_runs_proposal_example_is_what_critical_speed_gives() -> None:
    """The made-up run's proposal (step A2 of stage 5) is the formulas' own.

    Made up: a threshold pace in force of 260 s per km, and the twelve flat-equivalent
    best efforts from 3 to 30 minutes on one line, distance = 4 x t + 200, from 920 m in
    3 minutes to 7,400 m in 30. Worked out by hand:

    - the line is exact, so the fit gives a critical speed of 4 m/s and D' 200 m;
    - 1000 / 4 = 250 s per km, a whole number already;
    - (250 - 260) / 260 = -10 / 260 = -0.0384615...; 100 x 10 = 1000 > 2 x 260 = 520,
      more than 2% faster: a proposal.
    """
    example = json.loads((_examples() / "athlete-threshold-proposals.json").read_text())
    ftp, run, _ = example["proposals"]
    assert (ftp["kind"], run["sport"], run["kind"]) == ("ftp", "run", "threshold_pace")
    efforts = [
        RunEffort(
            seconds=one["duration_seconds"],
            metres=one["distance_m"],
            day=date.fromisoformat(one["day"]),
        )
        for one in run["efforts"]
    ]

    assessed = critical_speed.assess(efforts, run["in_force_s_per_km"])

    assert [one.seconds for one in efforts] == list(critical_speed.FIT_SECONDS)
    assert [one.metres for one in efforts] == [4 * one.seconds + 200 for one in efforts]
    assert assessed.fit is not None
    assert assessed.fit.critical_speed == pytest.approx(4.0)
    assert assessed.fit.d_prime == pytest.approx(200.0)
    assert run["pace_s_per_km"] == assessed.pace == 250
    assert run["in_force_s_per_km"] == assessed.in_force == 260
    assert run["difference"] == assessed.share == (250 - 260) / 260
    assert run["verdict"] == assessed.verdict == "faster"
    assert run["verdict"] in critical_speed.MAY_BE_TAKEN
    assert run["margin"] == critical_speed.MARGIN_SHARE
    assert (run["no_fit"], run["why"]) == (assessed.no_fit, None) == (None, None)
    assert run["assumes"] == critical_speed.ASSUMES
    assert (run["first_day"], run["last_day"]) == (ftp["first_day"], ftp["last_day"])
    assert all(run["first_day"] <= one.day.isoformat() <= run["last_day"] for one in efforts)


def test_the_swims_proposal_example_is_what_the_laps_give() -> None:
    """The made-up swim's proposal (step A4 of stage 5) is the formulas' own.

    Made up: a CSS in force of 100 s per 100 m (1:40), a fastest 400 m lap of 360 s
    (6:00) and a fastest 200 m lap of 171 s (2:51). Worked out by hand:

    - the guards: the 400's pace is 360 / 4 = 90 s per 100 m, the 200's 171 / 2 = 85.5,
      faster by 4.5 / 90 = 5%: at least 2% (200 x 171 = 34,200 <= 98 x 360 = 35,280)
      and at most 12% (34,200 >= 88 x 360 = 31,680);
    - the CSS: (360 - 171) / 2 = 94.5 s per 100 m, slower than the 400's 90;
    - (94.5 - 100) / 100 = -0.055; in half seconds 100 x 11 = 1,100 > 2 x 200 = 400,
      more than 2% faster: a proposal.
    """
    example = json.loads((_examples() / "athlete-threshold-proposals.json").read_text())
    ftp, _, swim = example["proposals"]
    assert (swim["sport"], swim["kind"]) == ("swim", "css")
    long, short = (
        css_laps.BestLap(
            metres=one["distance_m"],
            seconds=one["moving_seconds"],
            day=date.fromisoformat(one["day"]),
        )
        for one in swim["laps"]
    )

    assessed = css_laps.assess(long, short, swim["in_force_s_per_100m"])

    assert (long.metres, short.metres) == (css_laps.LONG_M, css_laps.SHORT_M)
    assert swim["css_s_per_100m"] == assessed.css == 94.5
    assert swim["in_force_s_per_100m"] == assessed.in_force == 100
    assert swim["difference"] == assessed.share == (94.5 - 100) / 100
    assert swim["verdict"] == assessed.verdict == "faster"
    assert swim["verdict"] in css_laps.MAY_BE_TAKEN
    assert swim["margin"] == css_laps.MARGIN_SHARE
    assert (swim["no_fit"], swim["why"]) == (assessed.no_fit, None) == (None, None)
    assert swim["assumes"] == css_laps.ASSUMES
    assert (swim["first_day"], swim["last_day"]) == (ftp["first_day"], ftp["last_day"])
    assert all(swim["first_day"] <= one["day"] <= swim["last_day"] for one in swim["laps"])


def test_the_availability_example_adds_up_its_windows() -> None:
    """The made-up week's `windows_seconds` is the sum of its windows' lengths.

    06:00 to 07:15 is 4,500 s; 18:30 to 19:30, 3,600 s; 12:00 to 13:00, 3,600 s;
    06:00 to 07:30, 5,400 s; 08:00 to 12:00, 14,400 s:
    4,500 + 3,600 + 3,600 + 5,400 + 14,400 = 31,500.
    """
    example = json.loads((_examples() / "availability.json").read_text())
    windows = [
        rules.Window(
            start=rules.clock_time(one["start"]), end=rules.clock_time(one["end"]), sports=None
        )
        for day in example["week"]
        for one in day["windows"]
    ]

    assert example["windows_seconds"] == rules.windows_seconds(windows) == 31_500
    assert [day["day"] for day in example["week"]] == list(rules.WEEKDAYS)


def test_the_overrides_example_holds_to_the_rules() -> None:
    """The made-up overrides are ones the rules let through, listed as the route lists them.

    2026-12-01 + 365 days is 2027-12-01: the days between hold no 29 February.
    """
    example = json.loads((_examples() / "availability-overrides.json").read_text())
    today = date.fromisoformat(example["today"])
    days = [date.fromisoformat(one["date"]) for one in example["overrides"]]

    assert example["last_day"] == rules.override_last_day(today).isoformat() == "2027-12-01"
    assert days == sorted(days)
    for one, day in zip(example["overrides"], days, strict=True):
        windows = rules.from_stored(one["windows"])
        rules.check_override(day, windows, today=today)
        assert rules.to_stored(windows) == one["windows"]
    # A day not available, and a day with two windows.
    assert [] in [one["windows"] for one in example["overrides"]]
    assert 2 in [len(one["windows"]) for one in example["overrides"]]


def test_the_plan_example_holds_together() -> None:
    """The made-up plan's weeks and phases are the outline's own shape, and its sentences
    the planner's.

    The weeks run Monday to Sunday from the week generated, the first; the phases
    cover them, the last ending on the event's day, Sunday 3 January 2027, so the
    event's week plans six days. Its taper, with no week possible, aims at 0, set
    by the ceiling.
    """
    example = json.loads((_examples() / "plan.json").read_text())
    stored = example["plan"]
    weeks = stored["weeks"]

    assert example["missing"] == []
    assert example["next"]["week_start"] == stored["week_start"] == weeks[0]["week_start"]
    assert stored["is_next"] is example["next"]["planned"] is True
    assert [one["generated"] for one in weeks] == [True] + [False] * (len(weeks) - 1)
    for one in weeks:
        week = week_of(date.fromisoformat(one["week_start"]))
        assert (one["week_start"], one["week_end"]) == (
            week.first_day.isoformat(),
            week.last_day.isoformat(),
        )
    assert stored["phases"][0]["first_day"] == weeks[0]["week_start"]
    assert stored["phases"][-1]["last_day"] == stored["event"]["day"] == weeks[-1]["week_end"]
    assert [one["planned_days"] for one in weeks] == [7, 7, 7, 6]
    (empty,) = [one for one in stored["phases"] if one["no_week"] is not None]
    assert empty["no_week"] == empty_phase_text(NOTHING_FITS, [])
    assert {(one["target_load"], one["set_by"]) for one in weeks if one["phase"] == "taper"} == {
        (0.0, "ceiling")
    }


def test_the_plan_weeks_example_adds_up_its_sessions() -> None:
    """The made-up weeks' loads and seconds are their sessions', and their sentences the
    planner's.

    The first week, of the bike alone: loads 78.5 + 45.5 + 150.0 = 274.0; seconds
    3,600 + 3,600 + 10,800 = 18,000. The second, of the bike and the run, with a
    brick on its Sunday (the brick step of stage 3): loads 45.5 + 100.0 + 25.0 =
    170.5; seconds 3,600 + 7,200 + 1,800 = 12,600, the bike's 10,800 of them.
    """
    example = json.loads((_examples() / "plan-weeks.json").read_text())
    week, triathlon = example["weeks"]
    sessions = week["sessions"]

    assert week["load"] == math.fsum(one["load"] for one in sessions) == 274.0
    assert week["seconds"] == sum(one["seconds"] for one in sessions) == 18_000
    assert week["above_target"] is (week["load"] > week["target_load"]) is False
    # A plan of the bike alone: the bike holds the whole week.
    assert week["by_sport"] == [
        {"sport": "bike", "seconds": week["seconds"], "load": week["load"], "share": 1.0}
    ]
    assert week["limited_by"]["sentence"] == LIMITED_BY[week["limited_by"]["case"]]
    for one in sessions:
        assert one["reason"]["sentence"] == REASONS[one["reason"]["case"]]
        assert one["key"] is (one["reason"]["case"] == "key")
        # Until stage 3 every template stands at its first level, index 0 (decided, R33).
        assert one["level"] in (0, None)
        assert one["brick"] is None
    # A key session, the long ride and a fill, by day, then start.
    assert [one["reason"]["case"] for one in sessions] == ["key", "fill", "long"]
    assert week["left_out"] == []
    for each in example["weeks"]:
        assert [(one["day"], one["start"]) for one in each["sessions"]] == sorted(
            (one["day"], one["start"]) for one in each["sessions"]
        )
        assert all(each["week_start"] <= one["day"] <= each["week_end"] for one in each["sessions"])

    sessions = triathlon["sessions"]
    sports: tuple[Sport, ...] = ("bike", "run")
    assert triathlon["load"] == math.fsum(one["load"] for one in sessions) == 170.5
    assert triathlon["seconds"] == sum(one["seconds"] for one in sessions) == 12_600
    assert triathlon["by_sport"] == [
        {
            "sport": sport,
            "seconds": sum(one["seconds"] for one in sessions if one["sport"] == sport),
            "load": math.fsum(one["load"] for one in sessions if one["sport"] == sport),
            "share": sum(one["seconds"] for one in sessions if one["sport"] == sport)
            / triathlon["seconds"],
        }
        for sport in sports
    ]
    assert triathlon["limited_by"]["sentence"] == limited_by_sentence(
        triathlon["limited_by"]["case"], sports
    )
    for one in sessions:
        assert one["reason"]["sentence"] == reason_sentence(one["reason"]["case"], one["sport"])
    # A brick of a ride and then a run, back to back, as `brick_of` answers its legs.
    legs = [one for one in sessions if one["brick"] is not None]
    assert [(one["sport"], one["brick"]) for one in legs] == [
        ("bike", {"kind": "bike_run", "leg": 1, "legs": 2}),
        ("run", {"kind": "bike_run", "leg": 2, "legs": 2}),
    ]
    ride, run = legs
    assert ride["day"] == run["day"]
    assert date.fromisoformat(ride["day"]).weekday() == 6
    ends = datetime.combine(date.min, time.fromisoformat(ride["start"])) + timedelta(
        seconds=ride["seconds"]
    )
    assert ends.time() == time.fromisoformat(run["start"])
    # A brick asked on another day and left out, with the planner's sentence.
    assert triathlon["left_out"] == [
        {"day": "2026-12-17", "kind": "bike_run", "sentence": bricks.LEFT_OUT}
    ]
    # The first week was made with no brief; the second with one of the athlete's
    # that set no load, so its target is the progression's. Its bricks are the two
    # days asked, the one held and the one left out, and its split a whole week on
    # the steps of the brief.
    assert week["brief"] is None
    assert week["set_by"] == triathlon["set_by"] == "progression"
    brief = triathlon["brief"]
    assert brief["by"] == "athlete"
    assert brief["load"] is None
    assert [one["sport"] for one in brief["split"]] == list(sports)
    assert sum(one["percent"] for one in brief["split"]) == 100
    assert all(one["percent"] % STEP_PERCENT == 0 for one in brief["split"])
    assert [date.fromisoformat(one["day"]).weekday() for one in triathlon["left_out"]] == [3]
    assert brief["bricks"] == [
        {"day": "thu", "kind": "bike_run"},
        {"day": "sun", "kind": "bike_run"},
    ]
    # The first week's plan was made with no split of the athlete's; the second's with
    # one of its two sports, in order and on the steps (events, stage 3).
    assert week["own_split"] is None
    own = triathlon["own_split"]
    assert [one["sport"] for one in own] == list(sports)
    assert sum(one["percent"] for one in own) == 100
    assert all(one["percent"] % STEP_PERCENT == 0 for one in own)


def test_the_brief_example_holds_together() -> None:
    """The made-up reading of a week of the bike and the run: its constants and lengths are
    the brief's own, its suggested split is `on_the_steps` of its shares, and what the
    week built with no brief holds is among what a brief may ask.

    The shares are `SHARES` of the bike and the run rescaled: 0.5 / 0.8 = 0.625 and
    0.3 / 0.8 = 0.375, on the steps 65 and 35.
    """
    example = json.loads((_examples() / "plan-brief.json").read_text())
    split = example["split"]
    days = example["days"]
    keys = example["keys"]

    assert (split["step"], split["least"]) == (STEP_PERCENT, LEAST_PERCENT)
    # With no split of the athlete's, the shares are the default's.
    assert split["source"] == "default"
    shares = {one["sport"]: Fraction(one["share"]) for one in split["methodology"]}
    assert shares == dict(planned_shares(example["sports"]))
    assert [
        {"sport": sport, "percent": percent} for sport, percent in on_the_steps(shares).items()
    ] == split["suggested"]
    week = week_of(date.fromisoformat(example["week_start"]))
    assert example["week_end"] == week.last_day.isoformat()
    assert [(one["day"], one["date"]) for one in days] == [
        (WEEKDAYS[day.weekday()], day.isoformat()) for day in week.days[: example["planned_days"]]
    ]
    assert all(set(one["allowed"]) <= set(example["sports"]) for one in days)
    for brick in example["bricks"]:
        assert brick["methodology"] in (None, brick["preferred"])
        assert brick["date"] == week.days[WEEKDAYS.index(brick["day"])].isoformat()
    assert [one["sport"] for one in keys["per_sport"]] == example["sports"]
    by_id = {one["id"]: one for one in keys["templates"]}
    assert keys["least"] <= len(keys["methodology"]) <= keys["most"]
    for one in keys["methodology"]:
        assert one["level"] == by_id[one["template"]]["level"]
    for one in example["long"]:
        assert one["lengths"] == list(range(one["least"], one["most"] + 1, STEP))
        assert one["methodology"] is None or one["methodology"] in one["lengths"]
    assert example["load"]["methodology"] <= example["load"]["most"]
    assert example["refused"] is None


def test_the_commands_examples_add_up_and_say_what_an_edit_does() -> None:
    """The made-up preview and apply of step 11 of stage 3: a week of the bike alone in its
    build phase, whose Wednesday ride is moved to Friday 20:30, past its window, and to
    which a ride is added on Friday at 17:15.

    Before: loads 70.5 + 42.9025 + 128.7075 = 242.11, seconds 3,900 + 3,600 +
    10,800 = 18,300, of which the long intervals' 3 x 480 = 1,440 high. After: the
    added ride's 32.176875 and 2,700 s more, 274.286875 and 21,000 s.
    """
    shown = json.loads((_examples() / "commands-preview.json").read_text())
    applied = json.loads((_examples() / "commands-apply.json").read_text())
    build = load_file(INSTALLED_DIR / "polarized_80_20.yaml").phase("build")

    for side, load, seconds in (
        (shown["before"], 242.11, 18_300),
        (shown["after"], 274.286875, 21_000),
    ):
        sessions = [one for one in side["sessions"] if not one["skipped"]]
        assert side["load"] == math.fsum(one["load"] for one in sessions) == load
        assert side["seconds"] == sum(one["seconds"] for one in sessions) == seconds
        assert side["by_sport"] == [
            {"sport": "bike", "seconds": seconds, "load": load, "share": 1.0}
        ]
        assert side["form"] == side["fitness"] - side["fatigue"]
        zones = {one["zone"]: one["seconds"] for one in side["intensity"]["zones"]}
        against = shares_against(
            TimeInZones(low=zones["low"], moderate=zones["moderate"], high=zones["high"]),
            build.intensity_distribution,
        )
        assert against is not None
        assert side["intensity"]["zones"] == [
            {
                "zone": one.zone,
                "seconds": one.seconds,
                "share": one.share,
                "target": one.target,
                "min": one.min,
                "max": one.max,
                "verdict": one.verdict,
            }
            for one in against
        ]
        for one in side["sessions"]:
            assert one["reason"]["sentence"] == REASONS[one["reason"]["case"]]
    assert all(one["new"] is False for one in shown["before"]["violations"])
    (outside,) = shown["after"]["violations"]
    assert outside["sentence"] == case_of(outside["invariant"], outside["case"]).sentence
    assert outside["new"] is True
    # The moved ride is manual and locked; the added one has no id until it is stored.
    moved = [one for one in shown["after"]["sessions"] if one["start"] == "20:30"]
    added = [one for one in shown["after"]["sessions"] if one["id"] is None]
    assert [(one["origin"], one["locked"]) for one in moved + added] == [
        ("manual", True),
        ("manual", True),
    ]
    # The change touches the moved ride on both sides and the added one after it.
    assert [one["id"] for one in shown["before"]["sessions"] if one["changed"]] == [moved[0]["id"]]
    assert [one for one in shown["after"]["sessions"] if one["changed"]] == added + moved
    # Applied, the week is the after side with the added ride's new id, as GET /plan/weeks
    # answers it, and the violations are those previewed.
    week = applied["week"]
    assert (week["load"], week["seconds"], week["by_sport"]) == (
        shown["after"]["load"],
        shown["after"]["seconds"],
        shown["after"]["by_sport"],
    )
    assert [{**one, "id": None} for one in week["sessions"]] == [
        {key: value for key, value in one.items() if key != "changed"} | {"id": None}
        for one in shown["after"]["sessions"]
    ]
    assert all(one["id"] is not None for one in week["sessions"])
    assert applied["violations"] == shown["after"]["violations"]


def test_the_options_example_is_what_the_options_give_of_the_applied_week() -> None:
    """The made-up options of step 12 of stage 3: the week of the commands' example after
    its change, on Wednesday 20 January. Tuesday's intervals have passed and take nothing;
    the two Friday rides, changed by hand and locked, take an unlock; Saturday's ride, the
    engine's, takes a lock. A series runs, so the benchmark ride is listed last. Each easy
    ride's lengths are its template's in the build phase of the Polarized file, and the
    other templates are that phase's of the bike."""
    example = json.loads((_examples() / "commands-options.json").read_text())
    applied = json.loads((_examples() / "commands-apply.json").read_text())
    build = load_file(INSTALLED_DIR / "polarized_80_20.yaml").phase("build")
    keys = [one for one in build.key_sessions.templates if one.sport == "bike"]
    fills = [one for one in build.fill_sessions.templates if one.sport == "bike"]
    every: list[KeyTemplate | FillTemplate] = [*keys, *fills]
    templates = {one.id: one for one in every}

    *of_the_file, benchmark = example["templates"]
    ride = shipped_benchmarks().ride
    assert benchmark == {
        "id": ride.id,
        "name": ride.name,
        "sport": ride.sport,
        "key": False,
        "levels": None,
        "lengths": None,
    }
    assert [one["id"] for one in of_the_file] == list(templates)
    for one in of_the_file:
        template = templates[one["id"]]
        assert one["name"] == template.name
        if isinstance(template, KeyTemplate):
            assert one["levels"] == (None if template.levels is None else len(template.levels))
            assert one["lengths"] is None
        else:
            assert one["lengths"] == list(lengths_of(template))
    week = applied["week"]
    assert [one["id"] for one in example["sessions"]] == [one["id"] for one in week["sessions"]]
    by_title = {one.name: one for one in fills}
    for one, session in zip(example["sessions"], week["sessions"], strict=True):
        assert one["takes"] == [kind for kind in SESSION_COMMANDS if kind in one["takes"]]
        if one["lengths"] is not None:
            assert one["lengths"] == list(lengths_of(by_title[session["title"]]))
        assert ("lock_session" in one["takes"]) == (one["takes"] != [] and not session["locked"])
    assert [one["date"] for one in example["days"]] == [
        day.isoformat() for day in week_of(date(2027, 1, 18)).days
    ]
    assert example["adds"] is True


def test_the_calendar_example_adds_up_its_planned_week_and_judges_its_shares_by_the_rule() -> None:
    """The made-up generated week's figures are its sessions', and its shares are what
    W-DIST's rule gives against the build phase of the Polarized file.

    Sessions 3,780 + 2,700 + 1,800 + 10,800 = 19,080 s; loads 72.5 + 31.0 + 20.5 +
    150.0 = 274.0. The short intervals hold 4 x 240 = 960 s high and the rest,
    1,200 + 4 x 180 + 900 = 2,820 s, low: low 2,820 + 2,700 + 1,800 + 10,800 = 18,120 s.
    19,080 s is not a short week. Low: 0.85 x 19,080 = 16,218 <= 18,120 <= 0.97 x
    19,080 = 18,507.6. High: 0.03 x 19,080 = 572.4 <= 960 <= 0.15 x 19,080 = 2,862.
    The week after was not generated: nothing planned.
    """
    example = json.loads((_examples() / "calendar.json").read_text())
    generated, not_generated = example["weeks"]
    sessions = [one for day in generated["days"] for one in day["planned"]]
    planned = generated["planned"]
    zones = planned["intensity"]["zones"]
    seconds = TimeInZones(**{one["zone"]: one["seconds"] for one in zones})
    build = load_file(INSTALLED_DIR / "polarized_80_20.yaml").phase("build")
    against = shares_against(seconds, build.intensity_distribution)

    assert planned["sessions"] == len(sessions) == 4
    assert planned["seconds"] == sum(one["seconds"] for one in sessions) == 19_080
    assert planned["load"] == math.fsum(one["load"] for one in sessions) == 274.0
    assert (seconds.low, seconds.moderate, seconds.high) == (18_120, 0, 960)
    assert against is not None
    assert zones == [
        {
            "zone": one.zone,
            "seconds": one.seconds,
            "share": one.share,
            "target": one.target,
            "min": one.min,
            "max": one.max,
            "verdict": one.verdict,
        }
        for one in against
    ]
    assert planned["intensity"]["no_target"] is None
    for day in generated["days"]:
        assert all(one["day"] == day["day"] for one in day["planned"])
        assert [one["start"] for one in day["planned"]] == sorted(
            one["start"] for one in day["planned"]
        )
        for one in day["planned"]:
            assert one["reason"]["sentence"] == REASONS[one["reason"]["case"]]
    assert not_generated["planned"] is None
    assert all(day["planned"] == [] for day in not_generated["days"])


def test_the_publish_status_example_holds_together() -> None:
    """The made-up window is today to today + 13, the counts say a publish is pending, and
    the sentence is the route's for sessions that cannot be sent.

    25 November + 13 days: November has 30 days, so 25 + 13 = 38 is 8 December.
    """
    example = json.loads((_examples() / "publish-status.json").read_text())

    assert example["first_day"] == example["today"] == "2026-11-25"
    assert example["last_day"] == "2026-12-08"
    assert example["pending"] is (
        example["to_create"] + example["to_update"] + example["to_remove"] > 0
    )
    assert example["cannot"] > 0
    assert example["cannot_sentence"] == publish.CANNOT_SEND


def test_the_planned_session_example_is_what_its_steps_give() -> None:
    """The made-up short intervals, at an FTP of 250 W, from the fractions of the Polarized
    file's template at its first level, whole percentages here:

    - warm-up 0.56-0.75: 0.56 x 250 = 140 W, 0.75 x 250 = 187.5, 188 W;
    - 4 x (work 1.06-1.15: 265 W, 287.5, 288 W; recovery 0.45-0.55: 112.5, 113 W,
      137.5, 138 W);
    - cool-down 0.45-0.65: 113 W, 162.5, 163 W.

    1,200 + 4 x (240 + 180) + 900 = 3,780 s. Its text is that template's in
    `tests.publishing.test_text`.
    """
    example = json.loads((_examples() / "plan-session.json").read_text())
    ftp = example["snapshot"]["ftp"]

    def step(shown: dict[str, Any]) -> PlannedStep:
        low, high = shown["percent"]
        watts_low, watts_high = shown["target"]
        return PlannedStep(
            kind=shown["kind"],
            seconds=shown["seconds"],
            anchor=shown["anchor"],
            range=(low / 100, high / 100),
            power_equivalent=None,
            resolved=(watts_low, watts_high),
        )

    items: list[Item] = [
        PlannedRepeat(count=one["count"], steps=tuple(step(each) for each in one["steps"]))
        if "count" in one
        else step(one)
        for one in example["steps"]
    ]
    steps = flat_steps(items)

    assert ftp == 250.0
    for one in steps:
        assert percents(one) == tuple(round(end * 100) for end in one.range)
        assert one.resolved == tuple(nearest_whole(end * ftp) for end in one.range)
    assert example["seconds"] == sum(one.seconds for one in steps) == 3_780
    session = PlannedSession(
        day=date.fromisoformat(example["day"]),
        start=rules.clock_time(example["start"]),
        sport="bike",
        environment="trainer",
        template_id="bike_short_intervals",
        level=example["level"],
        key=example["key"],
        reason=example["reason"]["case"],
        category="high",
        steps=tuple(items),
        load=example["load"],
        snapshot=Snapshot(ftp=ftp, lthr=example["snapshot"]["lthr"]),
    )
    assert example["text"] == workout_text(session)
    assert example["reason"]["sentence"] == REASONS[example["reason"]["case"]]
    # Not published, so the frontend's tests of the page stay as they were.
    assert example["published"] is False
    assert (example["published_at"], example["remote_seconds"], example["length_agrees"]) == (
        None,
        None,
        None,
    )
    assert date.fromisoformat(example["week_start"]) == week_of(session.day).first_day


def test_the_benchmark_example_is_the_shipped_ride_on_its_own_ftp() -> None:
    """The page of a benchmark ride whose series was started at an FTP of 230 W: 115 to
    138 W, 161 W for an hour, 104 to 127 W (50 to 60%, 70%, 45 to 55%, a half going up)."""
    example = json.loads((_examples() / "plan-session-benchmark.json").read_text())
    ride = shipped_benchmarks().ride
    snapshot = Snapshot(ftp=example["snapshot"]["ftp"], lthr=example["snapshot"]["lthr"])
    session = benchmark_session(
        ride,
        snapshot,
        day=date.fromisoformat(example["day"]),
        start=rules.clock_time(example["start"]),
    )

    assert example["benchmark"] == {
        "steady_w": watts(ride, 230),
        "ftp_w": 230,
        "about": plan.BENCHMARK_ABOUT,
        "why_its_ftp": plan.BENCHMARK_FTP,
    }
    assert example["benchmark"]["steady_w"] == 161
    assert [
        (one["kind"], one["seconds"], tuple(one["target"]), tuple(one["percent"]))
        for one in example["steps"]
    ] == [(one.kind, one.seconds, one.resolved, percents(one)) for one in flat_steps(session.steps)]
    assert (example["title"], example["text"]) == (ride.name, workout_text(session))
    assert example["seconds"] == session.seconds == 4_500
    assert example["load"] == pytest.approx(session.load, abs=0.05)
    assert (example["key"], example["level"]) == (session.key, session.level)
    # Its reason is `fill` still, and its sentence the ride's own (follow-up to step B4).
    assert example["reason"] == {
        "case": session.reason,
        "sentence": session_reason_sentence(session.template_id, session.reason, session.sport),
    }
    assert example["reason"] == {"case": "fill", "sentence": BENCHMARK_REASON}
    assert REASONS["fill"] != BENCHMARK_REASON
    # As an added session is stored: by hand, and locked.
    assert (example["origin"], example["locked"]) == ("manual", True)


def test_the_coach_examples_say_what_the_code_says() -> None:
    """The made-up coach's list of what is sent is the route's own, its labels are the
    tools', and its sentences the loop's for the ends they name. The done event is the
    end of the made-up conversation's last finished turn."""
    status = json.loads((_examples() / "coach.json").read_text())
    shown = json.loads((_examples() / "coach-conversation.json").read_text())
    tool = json.loads((_examples() / "coach-event-tool.json").read_text())
    done = json.loads((_examples() / "coach-event-done.json").read_text())
    stopped = json.loads((_examples() / "coach-event-stopped.json").read_text())
    error = json.loads((_examples() / "coach-event-error.json").read_text())
    labels = {one.label for one in TOOLS.values()}

    assert status["sent_to_provider"] == coach.sent_to_provider()
    assert tool["label"] in labels
    for one in shown["messages"]:
        assert set(one["tools"]) <= labels
        ended = one["ended"]
        if ended is not None and ended["end"] != "end":
            assert ended["sentence"] == STOPPED[ended["end"]]
    assert stopped["detail"] == STOPPED[stopped["reason"]]
    assert error["detail"] == FAILED[error["kind"]]
    (reply,) = [one for one in shown["messages"] if one["id"] == done["message_id"]]
    assert (reply["role"], reply["unsupported_numbers"]) == ("coach", done["unsupported_numbers"])
    assert done["tokens"] == shown["tokens"]


def test_the_coach_draft_example_is_what_propose_brief_gives() -> None:
    """The made-up conversation's draft (step C3 of the coach) is what the tool gives and
    where the conversation's read puts it: the last coach message of a turn that drafted,
    every other message with none; its brief and week are a result of `propose_brief`
    that built a week, true to the planner's rules and sentences and to the Polarized
    file's key templates; its reason holds no number; its standing says nothing of the
    week planned unless it is offered.

    The week of the bike alone: loads 93.34230773869282 + 53.62812499999913 =
    146.97043273869195; seconds 4,500 + 4,500 = 9,000.
    """
    shown = json.loads((_examples() / "coach-conversation.json").read_text())
    messages = shown["messages"]
    holding = [place for place, one in enumerate(messages) if one["drafts"]]
    assert len(holding) == 1
    (place,) = holding
    (draft,) = messages[place]["drafts"]
    # The last coach message of its turn, whose coach messages read the tool.
    turn_start = max(at for at in range(place) if messages[at]["role"] == "athlete")
    turn = messages[turn_start + 1 :]
    turn = turn[: next((at for at, one in enumerate(turn) if one["role"] == "athlete"), len(turn))]
    assert turn[-1] is messages[place]
    assert PROPOSE_BRIEF.label in [label for one in turn for label in one["tools"]]
    assert all(one["drafts"] == [] for at, one in enumerate(messages) if at != place)

    result = ProposeResult.model_validate(
        {
            "week_start": draft["week_start"],
            "week_end": draft["week_end"],
            "brief": draft["brief"],
            "week": draft["week"],
            "refused": None,
            "in_the_way": None,
            "replaces": draft["planned"],
            "edited": draft["edited"],
            "same_as_planned": False,
        }
    )
    assert result.week is not None
    assert draft["standing"] in ("generated", "offered", "replaced", "past")
    if draft["standing"] != "offered":
        assert (draft["planned"], draft["edited"]) == (False, False)
    week = week_of(result.week_start)
    assert (result.week_start, result.week_end) == (week.first_day, week.last_day)

    brief = draft["brief"]
    assert not holds_a_number(brief["why"])
    assert 0 < len(brief["why"]) <= plan.WHY_MOST
    built = draft["week"]
    sessions = built["sessions"]
    sports: tuple[Sport, ...] = ("bike",)
    assert built["load"] == math.fsum(one["load"] for one in sessions) == 146.97043273869195
    assert built["planned_seconds"] == sum(one["length_seconds"] for one in sessions) == 9_000
    assert built["by_sport"] == [
        {
            "sport": "bike",
            "planned_seconds": built["planned_seconds"],
            "load": built["load"],
            "share": 1.0,
        }
    ]
    assert built["limited_by"] in {limited_by_sentence(case, sports) for case in LIMITED_BY}
    # The brief set no load, so the target is the methodology's.
    assert brief["load"] is None
    assert built["set_by"] == "progression"
    assert built["left_out"] == []
    assert [(one["day"], one["start"]) for one in sessions] == sorted(
        (one["day"], one["start"]) for one in sessions
    )
    assert all(draft["week_start"] <= one["day"] <= draft["week_end"] for one in sessions)
    assert all(
        one["reason"] in {reason_sentence(case, one["sport"]) for case in REASONS}
        for one in sessions
    )
    # The key session asked is the one planned, at its level, named as the file names it.
    keys = [one for one in sessions if one["key"]]
    assert [(one["title"], one["level"]) for one in keys] == [
        (one["name"], one["level"]) for one in brief["keys"]
    ]
    polarized = load_file(INSTALLED_DIR / "polarized_80_20.yaml").methodology
    templates = {one.id: one for one in polarized.key_sessions.templates}
    for one in brief["keys"]:
        template = templates[one["template"]]
        assert template.name == one["name"]
        assert template.levels is not None
        assert one["level"] < len(template.levels)


def _length(items: list[dict[str, Any]]) -> int:
    """The seconds of a session page's steps, a repeat counted `count` times."""
    return sum(
        one["count"] * _length(one["steps"]) if "count" in one else one["seconds"] for one in items
    )


@pytest.mark.parametrize(
    ("name", "removed", "added", "sports"),
    [
        ("coach-conversation-sessions.json", 1, 4, {"bike", "run", "swim"}),
        ("coach-conversation-sessions-change.json", 1, 1, {"bike", "run"}),
    ],
)
def test_the_sessions_draft_examples_hold_together(
    name: str, removed: int, added: int, sports: set[str]
) -> None:
    """The made-up drafts of sessions (step C4 of the coach) are on the last message, alone;
    a session the draft adds has no id and is written with a purpose, one that stays has an
    id; each session's length is its steps', and the week's sums are its sessions'."""
    messages = json.loads((_examples() / name).read_text())["messages"]
    assert [bool(one["sessions_drafts"]) for one in messages] == [False] * (len(messages) - 1) + [
        True
    ]
    assert all(not one["drafts"] for one in messages)
    (draft,) = messages[-1]["sessions_drafts"]
    sessions = draft["sessions"]

    assert len(draft["removed"]) == removed
    assert {one["id"] for one in draft["removed"]}.isdisjoint(one["id"] for one in sessions)
    new = [one for one in sessions if one["id"] is None]
    assert len(new) == added
    for one in sessions:
        assert one["written"] == (one["purpose"] is not None)
        assert one["written"] or one["id"] is not None
        assert one["length_seconds"] == _length(one["steps"])
        assert one["key"] == (one["category"] != "low")
    assert all(one["written"] and one["level"] is None for one in new)
    assert {one["sport"] for one in sessions} == sports
    assert any("count" in step for one in sessions for step in one["steps"])
    assert draft["planned_seconds"] == sum(one["length_seconds"] for one in sessions)
    assert draft["load"] == pytest.approx(sum(one["load"] for one in sessions))
    assert [one["sport"] for one in draft["by_sport"]] == [
        sport for sport in ("bike", "run", "swim") if sport in sports
    ]
    for part in draft["by_sport"]:
        its = [one for one in sessions if one["sport"] == part["sport"]]
        assert part["planned_seconds"] == sum(one["length_seconds"] for one in its)
        assert part["load"] == pytest.approx(sum(one["load"] for one in its))
        assert part["share"] == pytest.approx(part["planned_seconds"] / draft["planned_seconds"])


def test_the_written_examples_show_a_session_the_coach_wrote() -> None:
    """A week and a session's page each hold a session the coach wrote (step C4 of the
    coach): written, of the coach's origin, with no level; only the page has its purpose."""
    page = json.loads((_examples() / "plan-session-written.json").read_text())
    (week,) = json.loads((_examples() / "plan-weeks-written.json").read_text())["weeks"]
    listed = [one for one in week["sessions"] if one["written"]]

    assert page["written"]
    assert page["purpose"]
    assert page["origin"] == "coach"
    assert page["level"] is None
    assert page["seconds"] == _length(page["steps"])
    assert len(listed) == 1
    assert listed[0]["origin"] == "coach"
    assert listed[0]["level"] is None


def test_the_goals_example_gives_the_formats_of_the_rules_table() -> None:
    """The named formats and the Olympic event in force, the one goal in force, are the rules'
    own legs."""
    example = json.loads((_examples() / "goals.json").read_text())

    assert example["formats"] == [one.model_dump(mode="json") for one in goals.FORMATS]
    # The table's Olympic legs, 1,500 m, 40,000 m and 10,000 m, in kilometres.
    (in_force,) = example["in_force"]
    assert example["base"] is None
    assert (in_force["discipline"], in_force["format"]) == ("triathlon", "olympic")
    assert in_force["legs"] == {"swim_km": 1.5, "bike_km": 40, "run_km": 10}
    # 1.5 + 40 + 10 = 51.5 km.
    assert in_force["distance_km"] == 51.5
    # At least one earlier event is a cycling one.
    assert "cycling" in {one["discipline"] for one in example["earlier"]}


@dataclass(frozen=True)
class _RaceGoal:
    """A made-up event, as a stored goal holds it, for the race day's examples."""

    id: uuid.UUID
    name: str
    event_date: date
    priority: str
    discipline: str
    format: str | None = None
    swim_m: int | None = None
    bike_m: int | None = None
    run_m: int | None = None
    distance_m: int | None = None
    duration_s: int | None = None


# The race day's examples (step B2 of stage 5), each a made-up event and made-up
# thresholds: a half triathlon with every threshold, and a 10 km run without the run's
# threshold pace, the Calendar example's event.
RACE_DAYS: dict[str, tuple[_RaceGoal, Snapshot]] = {
    "race-day-half.json": (
        _RaceGoal(
            id=uuid.UUID("019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d20"),
            name="Made-up Bay Half",
            event_date=date(2027, 6, 13),
            priority="A",
            discipline="triathlon",
            format="half",
            swim_m=1_900,
            bike_m=90_000,
            run_m=21_100,
            distance_m=113_000,
        ),
        Snapshot(ftp=240, lthr=158, threshold_pace=280, css=110, run_lthr=166),
    ),
    "race-day-10k.json": (
        _RaceGoal(
            id=uuid.UUID("019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d21"),
            name="Made-up Riverside 10K",
            event_date=date(2026, 12, 5),
            priority="C",
            discipline="running",
            distance_m=10_000,
        ),
        Snapshot(ftp=240, lthr=158, threshold_pace=None, css=110, run_lthr=166),
    ),
}


# What the half's legs say of Intervals.icu (step B2 of stage 5, part 2): on a made-up
# today that puts its day in the window, the swim sent as it is now, the ride sent with
# another hash (a threshold changed since), the run never sent. The 10 km run cannot be
# sent, its threshold pace missing, whatever the day.
EXAMPLE_TODAY = date(2027, 6, 1)
EXAMPLE_SENT_AT = datetime(2026, 6, 1, 7, 30, tzinfo=UTC)


def _example_rows(goal: _RaceGoal, legs: tuple[race.RaceLeg, ...]) -> list[StoredLeg]:
    if goal.name != "Made-up Bay Half":
        return []
    rows = []
    for place in (1, 2):
        leg = legs[place - 1]
        event = leg_event(
            goal.id, goal.name, goal.event_date, place, leg, discipline=goal.discipline
        )
        assert not isinstance(event, CannotSend)
        rows.append(
            StoredLeg(
                id=uuid.UUID(int=place),
                goal_id=goal.id,
                leg=place,
                remote_event_id=5_000 + place,
                external_id=leg_external_id(goal.id, place),
                day=goal.event_date,
                sport=leg.sport,
                event_name=goal.name,
                name=leg_name(goal.name, leg.sport),
                published_hash=sent_hash(event) if place == 1 else "0" * 64,
                published_at=EXAMPLE_SENT_AT,
            )
        )
    return rows


@pytest.mark.parametrize("name", sorted(RACE_DAYS))
def test_the_race_day_examples_are_what_the_race_day_gives(name: str) -> None:
    """Each race day's example is the answer `race_day_answer` gives for its made-up event
    and thresholds: the numbers are the planner's, not typed by hand, and what each leg
    says of Intervals.icu is `race_day_published`'s."""
    goal, snapshot = RACE_DAYS[name]
    day = race.race_day(goal, snapshot)
    published = decide_race.race_day_published(
        EXAMPLE_TODAY,
        goal.id,
        goal.name,
        goal.event_date,
        day.discipline,
        day.legs,
        _example_rows(goal, day.legs),
    )

    answer = race_day.race_day_answer(goal, day, published)

    assert json.loads((_examples() / name).read_text()) == answer.model_dump(mode="json")


def test_the_race_day_examples_say_each_state_of_a_leg_sent() -> None:
    """The half: the swim sent with a time, the ride changed, the run not sent; the 10 km
    run cannot be sent. Each sentence is the contract's for its state."""
    half = json.loads((_examples() / "race-day-half.json").read_text())
    ten = json.loads((_examples() / "race-day-10k.json").read_text())

    assert [(leg["published"], leg["published_at"] is None) for leg in half["legs"]] == [
        ("sent", False),
        ("changed", False),
        ("not_sent", True),
    ]
    assert [leg["published"] for leg in ten["legs"]] == ["cannot"]
    for leg in half["legs"] + ten["legs"]:
        assert leg["published_sentence"] == PUBLISHED_SENTENCES[leg["published"]]


def test_the_publish_status_example_lists_the_halfs_legs_in_race_order() -> None:
    """The half's three legs, unchanged, update and create, named as a leg is named and
    with no sentence; `pending` true; the run's example counts the same of legs."""
    status = json.loads((_examples() / "publish-status.json").read_text())
    ran = json.loads((_examples() / "publish-run.json").read_text())
    half = json.loads((_examples() / "race-day-half.json").read_text())

    legs = status["race_legs"]
    assert [(one["leg"], one["sport"], one["action"]) for one in legs] == [
        (1, "swim", "unchanged"),
        (2, "bike", "update"),
        (3, "run", "create"),
    ]
    for one in legs:
        assert (one["goal_id"], one["event_name"], one["day"]) == (
            half["id"],
            half["name"],
            half["date"],
        )
        assert one["name"] == leg_name(one["event_name"], one["sport"])
        assert one["cannot_sentence"] is None
    assert status["pending"] is True
    assert (
        ran["race_legs_created"],
        ran["race_legs_updated"],
        ran["race_legs_removed"],
        ran["race_legs_unchanged"],
        ran["race_legs_cannot"],
    ) == (1, 1, 0, 1, 0)
    # The sentence a leg that cannot be sent would carry.
    assert CANNOT_LEG == "A threshold this leg needs is not set, so it cannot be sent."


def test_the_race_day_examples_show_what_they_are_for() -> None:
    """The half has every number, its run a ceiling in beats; the 10 km run lacks the run's
    threshold pace, so its target keeps its shares, resolves to nothing and says why; the
    Calendar's event is the 10 km's."""
    half = json.loads((_examples() / "race-day-half.json").read_text())
    ten = json.loads((_examples() / "race-day-10k.json").read_text())
    calendar_example = json.loads((_examples() / "calendar.json").read_text())

    assert [leg["sport"] for leg in half["legs"]] == ["swim", "bike", "run"]
    assert all(leg["missing"] == [] for leg in half["legs"])
    assert half["legs"][1]["target"]["power_watts"] is not None
    assert half["legs"][2]["hr_ceiling"]["ceiling_bpm"] is not None
    (run,) = ten["legs"]
    assert run["missing"] == ["threshold_pace"]
    assert run["sentences"] == [race.MISSING["threshold_pace"]]
    assert run["target"]["share_of_anchor"] is not None
    assert (run["target"]["target_s_per_km"], run["time_seconds"]) == (None, None)
    events = [
        one for week in calendar_example["weeks"] for day in week["days"] for one in day["events"]
    ]
    assert [(one["id"], one["name"], one["state"]) for one in events] == [
        (ten["id"], ten["name"], "in_force")
    ]


def test_the_preferences_example_holds_its_split_to_the_rule() -> None:
    """A split of three sports, read, so the profile names the three; it starts from the
    planner's shares of those sports on the split's steps."""
    example = json.loads((_examples() / "preferences.json").read_text())

    split = example["split"]
    assert [one["sport"] for one in split] == ["bike", "run", "swim"]
    assert fault(one["percent"] for one in split) is None
    assert example["split_read"] is True
    assert example["split_rules"] == {"step": STEP_PERCENT, "least": LEAST_PERCENT}
    sports: list[Sport] = [one["sport"] for one in split]
    assert example["split_start"] == [
        {"sport": sport, "percent": percent}
        for sport, percent in on_the_steps(planned_shares(sports)).items()
    ]
    # The planner's 50, 30 and 20 are on the steps already.
    assert [one["percent"] for one in example["split_start"]] == [50, 30, 20]


def test_the_history_example_says_what_the_history_can_say() -> None:
    """The made-up history (step 13 of stage 3) holds together as `GET /changes` answers:
    the current plan first and alone, its newest change first and alone marked so, a
    revert naming a change of its own plan that is reverted, an earlier plan's changes
    taking no revert and saying nothing, every refusal a sentence of the commands and
    every kind a command's own `type`."""
    example = json.loads((_examples() / "changes.json").read_text())
    current, *earlier = example["plans"]

    assert current["current"] is True
    assert all(one["current"] is False for one in earlier)
    entries = current["changes"]
    assert [one["newest"] for one in entries] == [True] + [False] * (len(entries) - 1)
    # Newest first, in each plan.
    for plan_history in example["plans"]:
        made = [one["made_at"] for one in plan_history["changes"]]
        assert made == sorted(made, reverse=True)
    by_id = {one["id"]: one for one in entries}
    for one in entries:
        if one["reverts"] is not None:
            target = by_id[one["reverts"]["id"]]
            assert target["made_at"] == one["reverts"]["made_at"]
            assert one["kinds"] == ["revert_change"]
            assert target["reverted"] is True
        assert (one["refused"] is None) == one["takes_revert"]
        assert one["refused"] is None or one["refused"] in SENTENCES.values()
    # One change drafted by the coach and one by the engine, each with its reason.
    drafted = [one["drafted_by"] for each in example["plans"] for one in each["changes"]]
    assert {"coach", "engine"} <= set(drafted)
    assert {SENTENCES["past_change"], SENTENCES["already_as_before"]} <= {
        one["refused"] for one in entries
    }
    for plan_history in earlier:
        for one in plan_history["changes"]:
            assert (one["takes_revert"], one["refused"], one["changed_later"], one["newest"]) == (
                False,
                None,
                False,
                False,
            )
    for plan_history in example["plans"]:
        # A brief's reason only with a brief, and the athlete gives none.
        assert plan_history["brief_by"] is not None or plan_history["brief_why"] is None
        assert plan_history["brief_by"] != "athlete" or plan_history["brief_why"] is None
        for one in plan_history["changes"]:
            assert set(one["kinds"]) <= set(COMMAND_TYPES)
            # A reason with a draft and only with one (step 8 of stage 4); the engine's is
            # one of its changes' sentences.
            assert (one["why"] is None) == (one["drafted_by"] is None)
            if one["drafted_by"] == "engine":
                assert one["why"] in CHANGE_SENTENCES.values()
            for pair in one["sessions"]:
                # Shown on its own: no brick and no warning's place.
                for side in (pair["before"], pair["after"]):
                    if side is not None:
                        assert (side["brick"], side["warned"]) == (None, False)


def test_the_adaptation_examples_name_templates_and_say_sentences_as_the_code_does() -> None:
    """Each template change of the report's and the plan's examples carries the name the
    installed Polarized file gives it (`template_name`), and each change its rule's
    sentence (step 7 of stage 4)."""
    polarized = load_file(INSTALLED_DIR / "polarized_80_20.yaml")
    report = json.loads((_examples() / "adaptation-report.json").read_text())
    made_from = json.loads((_examples() / "plan.json").read_text())["plan"]["made_from"]
    for name in ("adaptation-run.json", "adaptation-planning.json"):
        assert json.loads((_examples() / name).read_text())["report"] == report

    templates = [one for one in report["changes"] if one["part"] == "template"]
    templates += [one for one in made_from["adaptation"]["changes"] if one["part"] == "template"]
    assert templates
    for one in templates:
        assert one["name"] == template_name(polarized, one["template_id"])
        assert one["sentence"] == LEVEL_SENTENCES[one["rule"]]
    (basis,) = [one for one in report["changes"] if one["part"] == "basis"]
    assert basis["sentence"] == BASIS_SENTENCES[basis["rule"]]
    assert report["what_counts"] == COUNTS_SENTENCE
    # Step A6 of stage 5: the run's and the swim's proposals, after the bike's.
    assert [one["part"] for one in report["changes"]][-3:] == [
        "proposal",
        "run_proposal",
        "swim_proposal",
    ]
    (pace,) = [one for one in report["changes"] if one["part"] == "run_proposal"]
    (css,) = [one for one in report["changes"] if one["part"] == "swim_proposal"]
    assert (pace["rule"], pace["sentence"]) == ("pace_proposal_stands", PACE_PROPOSAL_SENTENCE)
    assert (css["rule"], css["sentence"]) == ("css_proposal_stands", CSS_PROPOSAL_SENTENCE)


def test_the_adaptation_examples_say_what_the_rules_say() -> None:
    """The made-up previews of "Adapt the rest of this week" (step 8 of stage 4): every
    sentence is the rules' own for its id, every id belongs to its rule, and a proposal
    and the sentence of nothing exclude each other, as `waiting` and `again` go together.

    The one that proposes: on Tuesday 19 January, readiness red, Tuesday's key session
    moves to Wednesday at the same start; Monday's key session was not done and waits
    for another press. Its preview moves that session alone: the week's sums are the
    same on both sides, loads 72.5 + 70.5 + 42.9025 + 128.7075 = 314.61 and seconds
    3,780 + 3,900 + 3,600 + 10,800 = 22,080.
    """
    proposes = json.loads((_examples() / "adaptation-week-preview.json").read_text())
    nothing = json.loads((_examples() / "adaptation-week-preview-nothing.json").read_text())

    for example in (proposes, nothing):
        week = week_of(date.fromisoformat(example["week_start"]))
        assert example["week_end"] == week.last_day.isoformat()
        assert example["week_start"] <= example["today"] <= example["week_end"]
        assert example["readiness"]["label"] == LABEL
        for one in example["found"]:
            assert one["sentence"] == NOTE_SENTENCES[one["case"]]
            assert one["rule"] == NOTE_RULE[one["case"]]
        assert (example["proposal"] is None) == (example["nothing"] is not None)
        assert example["nothing"] in (None, NOTHING)
        assert (example["again"] is None) == (example["waiting"] == [])
        assert example["again"] in (None, AGAIN)
        assert example["waiting"] == [one for one in RULES if one in example["waiting"]]
        if example["proposal"] is not None:
            rule = example["proposal"]["rule"]
            assert all(RULES.index(one) > RULES.index(rule) for one in example["waiting"])

    assert nothing["found"] == []
    assert nothing["waiting"] == []
    proposal = proposes["proposal"]
    assert proposes["readiness"]["state"] == "red"
    assert proposal["sentence"] == CHANGE_SENTENCES[proposal["case"]]
    assert proposal["rule"] == CHANGE_RULE[proposal["case"]] == "red_readiness"
    preview = proposal["preview"]
    (command,) = proposal["commands"]
    (moved,) = [one for one in preview["after"]["sessions"] if one["changed"]]
    (was,) = [one for one in preview["before"]["sessions"] if one["changed"]]
    assert command["session"] == moved["id"] == was["id"]
    assert (moved["day"], moved["start"]) == (command["day"], command["start"])
    assert was["key"] is True
    assert was["day"] == proposes["today"]
    for each in (preview["before"], preview["after"]):
        assert each["load"] == math.fsum(one["load"] for one in each["sessions"]) == 314.61
        assert each["seconds"] == sum(one["seconds"] for one in each["sessions"]) == 22_080
        assert each["form"] == each["fitness"] - each["fatigue"]
    assert proposes["waiting"] == ["key_not_done"]


@pytest.mark.parametrize(
    ("name", "heat"),
    [
        ("activity.json", False),
        ("activity-run.json", False),
        ("activity-file.json", False),
        # Heat is a reason in its check-in, and the athlete removed the mark.
        ("activity-garmin.json", True),
    ],
)
def test_the_conditions_of_an_activitys_example_are_what_the_rules_say(
    name: str, heat: bool
) -> None:
    example = json.loads((_examples() / name).read_text())
    shown = example["conditions"]
    device = shown["temperature_c"] if shown["temperature_source"] == "device" else None

    found = conditions_of(
        Stored(
            average_temp=device,
            average_weather_temp=None,
            average_altitude=shown["altitude_m"],
            indoor=example["indoor"],
        ),
        Said(**shown["said"]),
        heat_in_check_in=heat,
        lines=NO_LINES,
        sport=example["sport"],
    )

    assert asdict(found) == {**shown, "said": {**shown["said"], "said_at": None}}


def test_the_conditions_logs_example_is_what_the_rules_say() -> None:
    example = json.loads((_examples() / "stats-conditions.json").read_text())
    nothing: Any = stats_conditions.read_conditions_log(None, None, 1, now=None)  # type: ignore[arg-type]
    assert example["note"] == nothing.note
    today = date.fromisoformat(example["today"])
    lines = Lines(example["hot_from_c"], example["altitude_from_m"])

    for one in example["sessions"]:
        source = one["temperature_source"]
        found = conditions_of(
            Stored(
                average_temp=one["temperature_c"] if source == "device" else None,
                average_weather_temp=one["temperature_c"] if source == "weather" else None,
                average_altitude=one["altitude_m"],
                indoor=False,
            ),
            Said(
                hot=one["hot"]["by"] == "hand" or None,
                at_altitude=one["at_altitude"]["by"] == "hand" or None,
                temperature_c=one["temperature_c"] if source == "typed" else None,
            ),
            heat_in_check_in=one["hot"]["by"] == "check_in",
            lines=lines,
            sport=one["sport"],
        )
        for mark in ("hot", "at_altitude"):
            said = getattr(found, mark)
            assert one[mark] == {"marked": said.marked, "by": said.by}, (one["name"], mark)
    for mark in ("hot", "at_altitude"):
        marked = [date.fromisoformat(one["day"]) for one in example["sessions"] if one[mark]["by"]]
        assert example[mark] == {
            f"days_{days}": sum(day > today - timedelta(days=days) for day in marked)
            for days in (14, 28)
        }
    starts = [one["start"] for one in example["sessions"]]
    assert starts == sorted(starts, reverse=True)


def test_the_grade_adjusted_pace_examples_hold_together() -> None:
    """Step A1 of stage 5: a run's pace is its moving time over its distance, its
    grade-adjusted pace that over its factor, and a key run's work says by which pace it
    was read in the server's sentence."""
    run = json.loads((_examples() / "activity-run.json").read_text())
    check = json.loads((_examples() / "stats-data-check.json").read_text())
    session = json.loads((_examples() / "plan-session-run.json").read_text())
    (hilly, *_) = check["grade_adjusted_pace"]["runs"]

    assert run["pace"] == pytest.approx(run["moving_seconds"] / run["distance_m"] * 1000)
    assert hilly["intervals_id"] == run["intervals_id"]
    assert run["grade_adjusted_pace"] == pytest.approx(run["pace"] / hilly["grade_factor"])
    for one in check["grade_adjusted_pace"]["runs"]:
        assert one["pace_difference"] == pytest.approx(
            one["grade_adjusted_pace"] - one["intervals_grade_adjusted_pace"]
        )
    work = session["done"]["work"]
    assert work["channel"] == "pace"
    assert work["pace_read"]["sentence"] == PACE_READ[work["pace_read"]["case"]]
    assert work["rest"] == work["seconds"] - work["in_range"] - work["below"] - work["above"]
    assert session["done"]["activity_id"] == run["id"]
