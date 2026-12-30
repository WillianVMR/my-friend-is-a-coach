"""The benchmark ride Generate plans, on the plan's routes (step B4, part 2): what a generated
week answers of a ride left out, in the language asked for, and what stays as it was.

The cyclist is `tests.planner.benchmark_plans`'s, on Wednesday 13 January 2027, when Generate
makes Monday 18 to Sunday 24 January, the recovery week of her base phase; her series runs
on 230 W while 250 W is in force. The application is the plan's route tests'. Everything
here is made up.
"""

import uuid
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import Athlete, Plan, PlannedSession
from app.planner import benchmarks
from app.planner.model import reason_sentence
from app.planner.store import ALREADY_PLANNED
from tests.api import test_plan as plans
from tests.api.test_calendar_in_words import answer, in_each_language
from tests.api.test_plan import generate, the_plan, weeks_of
from tests.api.test_week_marks import one_of, preview_and_apply
from tests.planner.benchmark_plans import (
    A_WEEK_LATER,
    a_series,
    another_ride,
    copy_of,
    end_the_series,
    with_a_series,
    without_a_series,
)
from tests.planner.test_store import a_threshold

pytestmark = pytest.mark.db

anonymous = plans.anonymous
api = plans.api
clock = plans.clock

WEEK = "plan/weeks?from=2027-01-18&to=2027-01-24"
TITLE = "Benchmark ride"
LEFT_OUT = {
    "en": "This recovery week has no room for the benchmark ride, so it is planned without it.",
    "pt": (
        "Esta semana de recuperação não tem espaço para o pedal de referência, por isso foi"
        " planejada sem ele."
    ),
    "es": (
        "Esta semana de recuperación no tiene espacio para la sesión de referencia en bici,"
        " por eso se planificó sin ella."
    ),
}


# Why the ride is in its week, as the athlete accepted it on 2026-12-30 (follow-up to step B4).
REASON = {
    "en": "The benchmark ride of your series: the same watts each time.",
    "pt": "O pedal de referência da sua série: sempre os mesmos watts.",
    "es": "La sesión de referencia en bici de tu serie: siempre los mismos vatios.",
}


def the_week(api: TestClient) -> dict[str, Any]:
    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")
    return week


def rides(week: dict[str, Any]) -> list[dict[str, Any]]:
    return [one for one in week["sessions"] if one["title"] == TITLE]


def copies(engine: Engine) -> list[dict[str, Any]]:
    with Session(engine) as session:
        return [dict(one.parameters) for one in session.query(Plan).order_by(Plan.made_at)]


# --- the week with its ride -----------------------------------------------------------------


def test_generate_plans_the_ride_in_a_recovery_week_and_says_nothing_left_out(
    api: TestClient, engine: Engine
) -> None:
    with_a_series(engine)

    made = generate(api)

    week = the_week(api)
    assert (week["phase"], week["kind"]) == ("base", "recovery")
    (ride,) = rides(week)
    assert (ride["day"], ride["start"], ride["seconds"], ride["environment"]) == (
        "2027-01-24",
        "07:00",
        4500,
        "trainer",
    )
    assert (ride["key"], ride["level"], ride["origin"], ride["locked"]) == (
        False,
        None,
        "engine",
        False,
    )
    # Its own sentence, its case still `fill` (follow-up to step B4).
    assert ride["reason"] == {"case": "fill", "sentence": REASON["en"]}
    assert week["benchmark_left_out"] is None
    assert week["edited"] is False
    # Generate's own answer and the plan's read are the same plan.
    assert made == the_plan(api)
    assert copies(engine)[0]["benchmark"] == copy_of()


@in_each_language
def test_the_ride_generate_planned_says_its_own_reason_in_the_language_asked_for(
    api: TestClient, engine: Engine, header: str | None, language: str
) -> None:
    """Planning's week, the ride's page and the Calendar say the ride's own sentence, worded
    by the door, and every other session of the week its reason's (follow-up to step B4)."""
    with_a_series(engine)
    generate(api)
    (ride,) = rides(the_week(api))
    its_own = {"case": "fill", "sentence": REASON[language]}

    (week,) = answer(api, header, WEEK)["weeks"]
    page = answer(api, header, f"plan/sessions/{ride['id']}")
    (calendar,) = answer(api, header, "calendar?from=2027-01-18&to=2027-01-24")["weeks"]

    on_the_calendar = [one for day in calendar["days"] for one in day["planned"]]
    assert page["reason"] == its_own
    for sessions in (week["sessions"], on_the_calendar):
        assert [one["reason"] for one in sessions if one["id"] == ride["id"]] == [its_own]
        others = [one["reason"] for one in sessions if one["id"] != ride["id"]]
        assert others
        assert all(one["sentence"] != REASON[language] for one in others)
    assert len(on_the_calendar) == len(week["sessions"])


def test_the_rides_sentence_is_the_planners_own_and_its_stored_reason_is_fill(
    api: TestClient, engine: Engine
) -> None:
    with_a_series(engine)
    generate(api)

    week = the_week(api)
    (ride,) = rides(week)
    assert REASON["en"] == benchmarks.REASON
    assert ride["reason"]["sentence"] == benchmarks.REASON
    # Every other session says its reason's sentence of its sport, as before.
    for one in week["sessions"]:
        if one["id"] != ride["id"]:
            assert one["reason"]["sentence"] == reason_sentence(one["reason"]["case"], one["sport"])
    # Nothing stored says it: the row's reason is `fill`, and no migration was needed.
    with Session(engine) as session:
        row = session.get_one(PlannedSession, uuid.UUID(ride["id"]))
        assert (row.reason, row.template_id) == ("fill", "benchmark_ride")


def test_the_rides_page_says_the_watts_of_its_series(api: TestClient, engine: Engine) -> None:
    with_a_series(engine)
    generate(api)
    (ride,) = rides(the_week(api))

    page = api.get(f"/api/v1/plan/sessions/{ride['id']}").json()

    # 70% of the 230 W her series was started on, not of the 250 W in force.
    assert page["benchmark"]["steady_w"] == 161
    work = [one for one in page["steps"] if one.get("kind") == "work"]
    assert [(one["seconds"], one["target"]) for one in work] == [(3600, [161, 161])]


def test_a_ride_on_the_ftp_of_its_series_does_not_mark_the_thresholds_changed(
    api: TestClient, engine: Engine
) -> None:
    with_a_series(engine)

    made = generate(api)

    # The plan is made with the 250 W in force; the ride's own 230 W is no threshold of it.
    made_from = made["plan"]["made_from"]
    assert (made_from["ftp"], made_from["thresholds_changed"]) == (250.0, False)
    assert made_from["thresholds_applied"] is False


def test_the_same_request_twice_stores_one_plan(api: TestClient, engine: Engine) -> None:
    with_a_series(engine)

    first = generate(api)
    again = generate(api)

    assert again == first
    assert len(copies(engine)) == 1


# --- weeks that take none -------------------------------------------------------------------


def test_with_no_series_the_week_answers_the_field_null_and_the_copy_names_no_benchmark(
    api: TestClient, engine: Engine
) -> None:
    without_a_series(engine)

    generate(api)

    week = the_week(api)
    assert rides(week) == []
    assert week["benchmark_left_out"] is None
    assert "benchmark" not in copies(engine)[0]


def test_a_build_week_is_the_week_of_before_whether_a_series_runs_or_not(
    api: TestClient, engine: Engine
) -> None:
    athlete_id = with_a_series(engine, event_day=A_WEEK_LATER)
    generate(api)
    with_it = the_week(api)
    assert (with_it["kind"], rides(with_it), with_it["benchmark_left_out"]) == ("build", [], None)
    (copy,) = copies(engine)
    assert "benchmark" not in copy

    # Her series ended: the same plan, so Generate again stores nothing.
    with Session(engine) as session, session.begin():
        end_the_series(session, session.get_one(Athlete, athlete_id))
    generate(api)

    assert copies(engine) == [copy]
    assert the_week(api) == with_it


def test_the_routes_read_the_rides_the_application_installed(
    api: TestClient, engine: Engine
) -> None:
    # Another benchmarks' file installed, on whose ride her series was not started.
    with_a_series(engine)
    api.app.state.benchmarks = another_ride()  # type: ignore[attr-defined]

    generate(api)

    week = the_week(api)
    assert (week["kind"], rides(week), week["benchmark_left_out"]) == ("recovery", [], None)
    assert "benchmark" not in copies(engine)[0]


# --- the week with no room ------------------------------------------------------------------


@in_each_language
def test_a_recovery_week_with_no_room_is_planned_without_the_ride_and_says_so(
    api: TestClient, engine: Engine, header: str | None, language: str
) -> None:
    with_a_series(engine, room=False)

    generate(api)

    (week,) = answer(api, header, WEEK)["weeks"]
    assert week["kind"] == "recovery"
    assert rides(week) == []
    assert week["sessions"]
    assert week["benchmark_left_out"] == LEFT_OUT[language]
    # The copy still says what the week was asked for.
    assert copies(engine)[0]["benchmark"] == copy_of()


def test_the_sentence_is_the_planners_own(api: TestClient, engine: Engine) -> None:
    with_a_series(engine, room=False)

    generate(api)
    again = generate(api)

    assert LEFT_OUT["en"] == benchmarks.LEFT_OUT
    assert the_week(api)["benchmark_left_out"] == benchmarks.LEFT_OUT
    # The same request twice stores one plan here too.
    assert again == the_plan(api)
    assert len(copies(engine)) == 1


def test_an_edited_week_says_nothing_of_a_ride_left_out(api: TestClient, engine: Engine) -> None:
    with_a_series(engine, room=False)
    generate(api)
    first = the_week(api)["sessions"][0]

    applied = preview_and_apply(api, [one_of("skip_session", uuid.UUID(first["id"]))])

    # The answer of the apply carries the week too, with the same field.
    assert applied["week"]["edited"] is True
    assert applied["week"]["benchmark_left_out"] is None
    assert the_week(api)["benchmark_left_out"] is None


def test_a_ride_removed_by_hand_is_not_said_left_out(api: TestClient, engine: Engine) -> None:
    with_a_series(engine)
    generate(api)
    (ride,) = rides(the_week(api))

    preview_and_apply(api, [one_of("delete_session", uuid.UUID(ride["id"]))])

    week = the_week(api)
    assert (rides(week), week["edited"], week["benchmark_left_out"]) == ([], True, None)


# --- what a plan made before a series says once one runs ------------------------------------


def test_a_plan_made_before_a_series_started_says_nothing_until_generated_again(
    api: TestClient, engine: Engine
) -> None:
    athlete_id = without_a_series(engine)
    generate(api)
    before = the_plan(api)
    week = the_week(api)

    with Session(engine) as session, session.begin():
        a_series(session, session.get_one(Athlete, athlete_id))

    # Nothing warns: the plan's answer and its week are what they were.
    assert the_plan(api) == before
    assert the_week(api) == week
    # Generate again is another plan, so it asks before it replaces, and then holds the ride.
    assert plans.refusal(api) == ALREADY_PLANNED.removesuffix(".")
    generate(api, replace=True)
    assert len(rides(the_week(api))) == 1
    assert len(copies(engine)) == 2


# --- thresholds applied ---------------------------------------------------------------------


def test_thresholds_applied_from_planning_leave_the_ride_as_it_was(
    api: TestClient, engine: Engine
) -> None:
    athlete_id = with_a_series(engine)
    generate(api)
    (ride,) = rides(the_week(api))
    page = api.get(f"/api/v1/plan/sessions/{ride['id']}").json()
    with Session(engine) as session, session.begin():
        a_threshold(session, session.get_one(Athlete, athlete_id), "ftp", 270.0, date(2027, 1, 10))
    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is True

    preview_and_apply(api, [{"type": "apply_threshold"}])

    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is False
    (after,) = rides(the_week(api))
    assert after == ride
    assert api.get(f"/api/v1/plan/sessions/{ride['id']}").json() == page


# --- Generate again after the ride was removed or skipped by hand ---------------------------


@pytest.mark.parametrize("kind", ["delete_session", "skip_session"])
def test_generate_again_after_the_ride_was_deleted_or_skipped_plans_it_again(
    api: TestClient, engine: Engine, kind: str
) -> None:
    """Generate again makes an edited week anew and drops every edit, a skip included: the
    new plan's week is asked for the ride as the first was. Only "Make again" honours a
    skip (`tests.editing.test_store_benchmark`)."""
    with_a_series(engine)
    generate(api)
    (ride,) = rides(the_week(api))
    preview_and_apply(api, [one_of(kind, uuid.UUID(ride["id"]))])
    edited = the_week(api)
    assert edited["edited"] is True
    assert [one["skipped"] for one in rides(edited)] == ([True] if kind == "skip_session" else [])

    # The same inputs, but the week is edited: it asks before it replaces, then is made anew.
    assert plans.refusal(api) == ALREADY_PLANNED.removesuffix(".")
    generate(api, replace=True)

    week = the_week(api)
    (again,) = rides(week)
    assert again["id"] != ride["id"]
    assert (again["day"], again["start"], again["seconds"], again["load"]) == (
        ride["day"],
        ride["start"],
        ride["seconds"],
        ride["load"],
    )
    assert (again["origin"], again["locked"], again["skipped"]) == ("engine", False, False)
    assert (week["edited"], week["benchmark_left_out"]) == (False, None)
    # Two plans of the week, both asked for the ride on the 230 W of her series.
    assert [one["benchmark"] for one in copies(engine)] == [copy_of(), copy_of()]


# --- a second ride by hand ------------------------------------------------------------------


def test_a_week_that_holds_the_engines_ride_still_offers_and_takes_one_added_by_hand(
    api: TestClient, engine: Engine
) -> None:
    """The editor's rule as it stands since step B2, pinned here for a week Generate planned
    the ride in: while the series runs the ride is offered among the templates to add,
    whatever the week holds, and an add of it is applied, so the week then holds two."""
    with_a_series(engine)
    generate(api)
    (planned,) = rides(the_week(api))

    offered = api.get("/api/v1/commands/options", params={"week_start": "2027-01-18"}).json()

    assert offered["adds"] is True
    assert offered["templates"][-1]["id"] == "benchmark_ride"
    adding = {
        "type": "add_session",
        "day": "2027-01-21",
        "start": "06:00",
        "template": "benchmark_ride",
        "level": None,
        "seconds": None,
    }
    applied = preview_and_apply(api, [adding])

    both = sorted(rides(applied["week"]), key=lambda one: str(one["day"]))
    assert [(one["day"], one["start"], one["origin"], one["locked"]) for one in both] == [
        ("2027-01-21", "06:00", "manual", True),
        ("2027-01-24", "07:00", "engine", False),
    ]
    assert both[1]["id"] == planned["id"]
    # Both on the watts of her series, the same ride twice.
    assert both[0]["load"] == both[1]["load"]
    assert applied["week"]["benchmark_left_out"] is None
