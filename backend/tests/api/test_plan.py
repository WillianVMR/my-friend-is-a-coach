"""The plan: what Generate would make, generating it, and the weeks generated (spec 4.2, 10, 16).

Every row here is made up: the athlete, the thresholds, the windows, the
events, the loads. The athlete is the reference cyclist of
`tests.planner.reference` (spec 11.3) unless a test says otherwise, on the
Polarized file, in the time zone of São Paulo, three hours behind UTC all
year. The expected numbers are what `what_generate_reads` and `make_plan`
give for the same inputs, read before the route is asked.
"""

import json
import math
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.plan import (
    _session_step,
    event_changed,
    generate_week,
    read_brief_options,
    week_events,
)
from app.athlete.availability import WEEKDAYS, Weekday, Window, clock_text, to_stored
from app.athlete.inputs import Refused
from app.athlete.preferences import Preferences
from app.athlete.week import week_of
from app.db.base import Base
from app.db.models import (
    Athlete,
    AvailabilityOverride,
    AvailabilityWindow,
    DailyLoad,
    Goal,
    Plan,
    PlanningSetting,
    PlanPhase,
    PlanWeek,
    SyncState,
    Threshold,
)
from app.db.models import PlannedSession as PlannedSessionRow
from app.main import create_app
from app.methodology.loader import Installed, LoadedMethodology
from app.planner import focus
from app.planner.brief import WeekBrief
from app.planner.model import REASONS, EventDay, PlannedHrCeiling, PlannedStep, Snapshot
from app.planner.plan import BriefBy, Event, MadePlan, brief_reading, make_plan, title_of
from app.planner.store import (
    ALREADY_BEGUN,
    ALREADY_PLANNED,
    NOT_THE_WEEK,
    generated_weeks,
    what_generate_reads,
)
from app.planner.week import SENTENCES
from tests.accounts import whose
from tests.api.made_up_plans import Made, edited, ftp_step, lthr_step, repeat, store_plan
from tests.conftest import TEST_PASSWORD, make_settings
from tests.planner import reference
from tests.planner.hr_ceilings import CEILINGED_ID, ceilinged
from tests.strategies import shipped_threshold_tests
from tests.validation.weeks import methodology as made_up_methodology

pytestmark = pytest.mark.db

PLAN = "/api/v1/plan"
GENERATE = "/api/v1/plan/generate"
WEEKS = "/api/v1/plan/weeks"
SESSIONS = "/api/v1/plan/sessions"

SAO_PAULO = "America/Sao_Paulo"
POLARIZED = "polarized_80_20"

# Wednesday 13 January 2027, 12:00 in São Paulo: Generate makes the week of
# Monday the 18th, to Sunday the 24th.
NOW = datetime(2027, 1, 13, 15, 0, tzinfo=UTC)
TODAY = date(2027, 1, 13)
MONDAY = date(2027, 1, 18)
SUNDAY = date(2027, 1, 24)
NEXT_MONDAY = date(2027, 1, 25)
THRESHOLDS_FROM = date(2026, 12, 1)
EVENT_NAME = "A made-up race"
EVENT_DAY = reference.EVENT_DAY  # Sunday 28 March 2027

# A made-up SHA-256 that is not the Polarized file's.
ANOTHER_HASH = "fedcba9876543210" * 4

# The fixed sentences of what limited a week, as the athlete reads them.
LIMITED_BY = {
    "target": "More easy riding would take the week over its target load.",
    "hours": "More easy riding would take the week over your weekly hours.",
    "windows": "No more easy riding fits in your availability windows.",
    "distribution": ("More easy riding would break the methodology's shares of time in each zone."),
    "ramp": "More easy riding would raise fitness faster than the methodology allows.",
}


# --- the application ----------------------------------------------------------------------


class Clock:
    """A clock a test can move."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock(NOW)


@pytest.fixture
def anonymous(migrated_database: str, clock: Clock) -> Iterator[TestClient]:
    """The application on a real database, with nobody logged in, and the Polarized file."""
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = clock
    app.state.methodologies = Installed([reference.polarized()])
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    return anonymous


def installed_of(api: TestClient) -> Installed:
    found: Installed = api.app.state.methodologies  # type: ignore[attr-defined]
    return found


# --- rows ---------------------------------------------------------------------------------


def an_athlete(session: Session) -> Athlete:
    athlete = Athlete(name="Test Athlete", timezone=SAO_PAULO)
    session.add(athlete)
    session.flush()
    return athlete


def a_threshold(
    session: Session,
    athlete_id: uuid.UUID,
    kind: str,
    value: float,
    valid_from: date,
    *,
    sport: str = "bike",
) -> None:
    session.add(
        Threshold(
            athlete_id=athlete_id,
            sport=sport,
            kind=kind,
            value=value,
            source="manual",
            valid_from=valid_from,
            confirmed_at=datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
        )
    )
    session.flush()


def the_template(
    session: Session,
    athlete: Athlete,
    template: dict[Weekday, tuple[Window, ...]] = reference.TEMPLATE,
) -> None:
    for weekday, windows in template.items():
        for one in windows:
            session.add(
                AvailabilityWindow(
                    athlete_id=athlete.id,
                    weekday=weekday,
                    start_time=one.start,
                    end_time=one.end,
                    sports=None if one.sports is None else list(one.sports),
                )
            )
    session.flush()


def the_settings(
    session: Session,
    athlete: Athlete,
    *,
    methodology_id: str = POLARIZED,
    preferences: Preferences = reference.PREFERENCES,
) -> None:
    session.add(
        PlanningSetting(
            athlete_id=athlete.id,
            max_sessions_per_day=reference.LIMITS.max_sessions_per_day,
            weekly_minutes_max=reference.LIMITS.weekly_minutes_max,
            long_ride_day=preferences.long_ride_day,
            rest_day=preferences.rest_day,
            easy_rides=preferences.easy_rides,
            methodology_id=methodology_id,
        )
    )
    session.flush()


def synced(session: Session, athlete_id: uuid.UUID, at: datetime) -> None:
    state = session.get(SyncState, athlete_id)
    if state is None:
        session.add(SyncState(athlete_id=athlete_id, last_succeeded_at=at))
    else:
        state.last_succeeded_at = at
    session.flush()


def an_event(session: Session, athlete: Athlete, day: date) -> None:
    session.add(
        Goal(
            athlete_id=athlete.id,
            type="event",
            name=EVENT_NAME,
            discipline="cycling",
            sports=["bike"],
            event_date=day,
            distance_m=100_000,
            priority="A",
            status="active",
        )
    )
    session.flush()


def a_day(session: Session, athlete: Athlete, day: date, load: float, fitness: float) -> None:
    """A day of the bike's series and the same day of the series of all sports, which
    holds every sport's days as the stored series does."""
    for sport in ("bike", "all"):
        session.add(
            DailyLoad(
                athlete_id=athlete.id,
                local_date=day,
                sport=sport,
                load=load,
                fitness_load=load,
                fitness=fitness,
                fatigue=0.0,
                form=fitness,
            )
        )
    session.flush()


def a_ready_athlete(session: Session) -> Athlete:
    """The reference cyclist with everything Generate needs and no event."""
    athlete = an_athlete(session)
    a_threshold(session, athlete.id, "ftp", 250.0, THRESHOLDS_FROM)
    a_threshold(session, athlete.id, "lthr", 160.0, THRESHOLDS_FROM)
    the_template(session, athlete)
    the_settings(session, athlete)
    synced(session, athlete.id, datetime(2027, 1, 13, 10, 0, tzinfo=UTC))
    return athlete


@pytest.fixture
def ready(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_ready_athlete(session).id


@pytest.fixture
def with_an_event(engine: Engine) -> uuid.UUID:
    """The reference cyclist with the A event of 28 March and a bike series to today."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, EVENT_DAY)
        a_day(session, athlete, date(2027, 1, 9), 230.0, 44.0)
        a_day(session, athlete, TODAY, 60.0, 45.0)
        return athlete.id


def made_now(
    engine: Engine, athlete_id: uuid.UUID, installed: Installed, now: datetime
) -> MadePlan:
    """The plan `make_plan` makes of what Generate reads now, written nowhere."""
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        inputs = what_generate_reads(
            session, athlete, installed, shipped_threshold_tests(), now
        ).inputs
    assert inputs is not None
    made = make_plan(inputs)
    assert isinstance(made, MadePlan), made
    return made


def counts(engine: Engine) -> dict[str, int]:
    with Session(engine) as session:
        return {
            model.__tablename__: session.scalar(select(func.count()).select_from(model)) or 0
            for model in (Plan, PlanPhase, PlanWeek, PlannedSessionRow)
        }


NOTHING = {"plan": 0, "plan_phase": 0, "plan_week": 0, "planned_session": 0}


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


def sent(week_start: date, replace: bool | None) -> dict[str, Any]:
    """The body of a Generate: the week's Monday, and `replace` unless it is None."""
    body: dict[str, Any] = {"week_start": week_start.isoformat()}
    if replace is not None:
        body["replace"] = replace
    return body


def generate(
    api: TestClient, *, week_start: date = MONDAY, replace: bool | None = None
) -> dict[str, Any]:
    """Generate the week from `week_start`; by default the 18th, the week Generate makes
    on Wednesday the 13th (`NOW`)."""
    response = api.post(GENERATE, json=sent(week_start, replace))
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def refusal(api: TestClient, *, week_start: date = MONDAY, replace: bool = False) -> str:
    response = api.post(GENERATE, json=sent(week_start, replace))
    assert response.status_code == 409, response.text
    detail: str = response.json()["detail"]
    return detail


def the_plan(api: TestClient) -> dict[str, Any]:
    response = api.get(PLAN)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def weeks_of(api: TestClient, start: str, end: str) -> list[dict[str, Any]]:
    response = api.get(WEEKS, params={"from": start, "to": end})
    assert response.status_code == 200, response.text
    weeks: list[dict[str, Any]] = response.json()["weeks"]
    return weeks


def set_on_the_plan(engine: Engine, plan_id: str, **columns: str) -> None:
    """Set columns of a stored plan by hand, as if it had been made with another file."""
    with Session(engine) as session, session.begin():
        plan = session.get_one(Plan, uuid.UUID(plan_id))
        for name, value in columns.items():
            setattr(plan, name, value)


def the_plan_id(engine: Engine, monday: date) -> str:
    with Session(engine) as session:
        (one,) = session.scalars(
            select(Plan.id).where(Plan.week_start == monday).order_by(Plan.made_at.desc()).limit(1)
        )
        return str(one)


# --- the session and the cache ------------------------------------------------------------


def test_every_route_needs_a_login(anonymous: TestClient, ready: uuid.UUID, engine: Engine) -> None:
    assert anonymous.get(PLAN).status_code == 401
    assert anonymous.post(GENERATE, json=sent(MONDAY, None)).status_code == 401
    assert (
        anonymous.get(WEEKS, params={"from": "2027-01-18", "to": "2027-01-18"}).status_code == 401
    )
    assert counts(engine) == NOTHING


def test_every_answer_is_not_to_be_stored(api: TestClient, engine: Engine) -> None:
    week = {"from": "2027-01-18", "to": "2027-01-18"}
    responses = [
        api.get(PLAN),
        api.get(WEEKS, params=week),
        # Without an athlete: the 409.
        api.post(GENERATE, json=sent(MONDAY, None)),
        # The period ends before it starts: the 422.
        api.get(WEEKS, params={"from": "2027-01-19", "to": "2027-01-18"}),
        # A Generate that names no week: the 422.
        api.post(GENERATE, json={}),
    ]
    with Session(engine) as session, session.begin():
        a_ready_athlete(session)
    responses += [
        api.post(GENERATE, json=sent(MONDAY, None)),
        api.get(PLAN),
        api.get(WEEKS, params=week),
    ]

    assert [response.status_code for response in responses] == [
        200,
        200,
        409,
        422,
        422,
        200,
        200,
        200,
    ]
    for response in responses:
        assert response.headers["cache-control"] == "no-store"


# --- GET /plan ----------------------------------------------------------------------------


def test_before_there_is_an_athlete_there_is_nothing_to_plan(api: TestClient) -> None:
    assert the_plan(api) == {
        "athlete": False,
        "today": None,
        "next": None,
        "missing": [],
        "plan": None,
        "not_meant_for_goal": None,
    }
    assert weeks_of(api, "2027-01-18", "2027-01-18") == []


def test_what_is_missing_comes_with_its_sentences_in_order(api: TestClient, engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        an_athlete(session)

    assert the_plan(api) == {
        "athlete": True,
        "today": "2027-01-13",
        "next": {
            "week_start": "2027-01-18",
            "week_end": "2027-01-24",
            "planned": False,
            "edited": False,
        },
        "missing": [
            {
                "case": "stale_sync",
                "sentence": "The last sync with Intervals.icu is too old to plan from. Sync first.",
            },
            {"case": "no_ftp", "sentence": "A week cannot be planned without an FTP."},
            {"case": "no_window", "sentence": "No window of the weekly template allows the bike."},
            {"case": "no_methodology", "sentence": "No methodology is chosen."},
        ],
        "plan": None,
        "not_meant_for_goal": None,
    }


def test_a_ready_athlete_with_no_plan_has_the_next_week_and_nothing_missing(
    api: TestClient, ready: uuid.UUID
) -> None:
    assert the_plan(api) == {
        "athlete": True,
        "today": "2027-01-13",
        "next": {
            "week_start": "2027-01-18",
            "week_end": "2027-01-24",
            "planned": False,
            "edited": False,
        },
        "missing": [],
        "plan": None,
        "not_meant_for_goal": None,
    }


def expected_plan(
    made: MadePlan, *, made_on: str, marker: dict[str, Any] | None = None
) -> dict[str, Any]:
    """The newest plan as GET /plan would say it, from what `make_plan` made: the plan of
    the week Generate would make now, of the installed file it was made with, and the
    thresholds unchanged since. `marker` is the marker goal it read, as the route says
    it, worked out by hand by the caller; none by default (step 16 of stage 3, part 2)."""
    inputs = made.inputs
    loaded = inputs.methodology
    event = inputs.event
    return {
        "made_on": made_on,
        "week_start": inputs.week.first_day.isoformat(),
        "is_next": True,
        "methodology": {
            "id": loaded.methodology.id,
            "name": loaded.methodology.name,
            "installed": True,
            "changed": False,
        },
        "event": None if event is None else {"name": event.name, "day": event.day.isoformat()},
        # These plans read no B or C event (step 15 of stage 3, part 2).
        "events": [],
        "marker": marker,
        # These athletes hold no A event after the plan's own (step 17 of stage 3, part 1).
        "later_events": [],
        "phases": [
            {
                "name": one.name,
                "first_day": one.first_day.isoformat(),
                "last_day": one.last_day.isoformat(),
                "no_week": None,
                "focus": one.focus,
            }
            for one in made.outline.phases
        ],
        "weeks": [
            {
                "week_start": one.week.first_day.isoformat(),
                "week_end": one.week.last_day.isoformat(),
                "phase": one.phase,
                "kind": one.kind,
                "planned_days": one.planned_days,
                "target_load": one.target_load,
                "set_by": one.set_by,
                "generated": at == 0,
            }
            for at, one in enumerate(made.outline.weeks)
        ],
        "made_from": {
            "ftp": inputs.snapshot.ftp,
            "lthr": inputs.snapshot.lthr,
            # A plan of the bike alone holds neither.
            "threshold_pace": None,
            "css": None,
            # A plan of the bike alone reads no run's LTHR.
            "run_lthr": None,
            # A plan just made has no "Apply thresholds" (the follow-up of step 14 of
            # stage 3).
            "thresholds_applied": False,
            "reference_load": inputs.reference_load,
            "fitness": inputs.fitness,
            "series_last_day": None
            if inputs.series_last_day is None
            else inputs.series_last_day.isoformat(),
            "own_split": None,
            "thresholds_changed": False,
            "event_changed": False,
            # The goal read now is the one the plan read, or none for both.
            "goal_changed": False,
            # Polarized marks no key template for a distance (long distance, stage 3).
            "distance": None,
            # Made by Generate after step 7 of stage 4 with no report sent; these athletes
            # have no key session behind them and no week judged, so nothing acted.
            "adaptation": {"report": None, "changes": []},
        },
    }


def test_generate_makes_the_plan_and_answers_it_as_get_plan_does(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    made = made_now(engine, with_an_event, installed_of(api), NOW)
    # The event shapes an outline of several phases and weeks.
    assert len(made.outline.phases) > 1
    assert len(made.outline.weeks) > 1

    answer = generate(api)

    assert answer == {
        "athlete": True,
        "today": "2027-01-13",
        "next": {
            "week_start": "2027-01-18",
            "week_end": "2027-01-24",
            "planned": True,
            "edited": False,
        },
        "missing": [],
        "plan": expected_plan(made, made_on="2027-01-13"),
        "not_meant_for_goal": None,
    }
    assert the_plan(api) == answer
    assert answer["plan"]["event"] == {"name": EVENT_NAME, "day": "2027-03-28"}
    # The series ends today, the 13th, with a fitness of 45.0.
    assert answer["plan"]["made_from"]["series_last_day"] == "2027-01-13"
    assert counts(engine) == {
        "plan": 1,
        "plan_phase": len(made.outline.phases),
        "plan_week": len(made.outline.weeks),
        "planned_session": len(made.built.week.sessions),
    }


def test_the_same_generate_again_answers_the_same_plan_and_stores_one(
    api: TestClient, engine: Engine, clock: Clock, ready: uuid.UUID
) -> None:
    first = generate(api)
    stored = every_table(engine)
    # An hour later, the same day: the same inputs.
    clock.now = NOW + timedelta(hours=1)

    again = generate(api)

    assert again == first
    assert every_table(engine) == stored
    assert counts(engine)["plan"] == 1


def test_without_replace_the_default_is_not_to_replace(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    first = generate(api, replace=None)
    with Session(engine) as session, session.begin():
        a_threshold(session, ready, "ftp", 260.0, TODAY)

    response = api.post(GENERATE, json={"week_start": MONDAY.isoformat()})

    assert response.status_code == 409
    assert response.json() == {"detail": ALREADY_PLANNED.removesuffix(".")}
    assert the_plan(api)["plan"]["made_from"] == first["plan"]["made_from"] | {
        "thresholds_changed": True
    }


def a_marker_goal(session: Session, athlete_id: uuid.UUID, day: date, marker: str = "ftp") -> None:
    """A marker goal in force of a block of 8 weeks whose day names its test week: made up."""
    sport = {"ftp": "bike", "threshold_pace": "run", "css": "swim"}[marker]
    session.add(
        Goal(
            athlete_id=athlete_id,
            type="marker",
            name="",
            sports=[sport],
            marker=marker,
            event_date=day,
            focus_weeks=8,
            target_value=265.0 if marker == "ftp" else None,
            status="active",
        )
    )


def test_with_a_marker_goal_of_the_bike_generate_plans_its_focus(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    # Since step 16 of stage 3, part 2, a plan reads the marker goal in force whose sport
    # is practiced (this test replaces part 1's, which held that no plan read one). Its
    # test week is the week of 22 February, five weeks after the 18th; its block of 8
    # weeks began on 4 January: the plan is one base phase with the bike's focus, and the
    # week of the 18th takes the place 4 - 1 - 5 = -2, 2 modulo 4.
    base = made_now(engine, ready, installed_of(api), NOW)
    with Session(engine) as session, session.begin():
        a_marker_goal(session, ready, date(2027, 2, 24))
    assert [one["type"] for one in api.get("/api/v1/goals").json()["in_force"]] == ["marker"]
    made = made_now(engine, ready, installed_of(api), NOW)
    assert made != base
    assert made.inputs.event is None
    assert made.inputs.goal is not None

    answer = generate(api)

    assert answer["plan"] == expected_plan(
        made,
        made_on="2027-01-13",
        # The goal of the bike's FTP with its day on Wednesday 24 February: its test
        # week runs from Monday the 22nd to Sunday the 28th, its block of 8 weeks from
        # Monday 4 January, 7 weeks before the 22nd.
        marker={
            "marker": "ftp",
            "sport": "bike",
            "block_first_day": "2027-01-04",
            "test_week_first_day": "2027-02-22",
            "test_week_last_day": "2027-02-28",
        },
    )
    assert answer["plan"]["phases"] == [
        {
            "name": "base",
            "first_day": "2027-01-18",
            "last_day": "2027-02-28",
            "no_week": None,
            "focus": "bike",
        }
    ]
    with Session(engine) as session:
        copy = session.scalars(select(Plan.parameters)).one()
        phases = [
            (one.name, one.first_day, one.last_day, one.focus)
            for one in session.scalars(select(PlanPhase).order_by(PlanPhase.first_day))
        ]
    assert copy["event"] is None
    assert copy["marker"]["marker"] == "ftp"
    assert copy["marker"]["place"] == 2
    assert phases == [("base", MONDAY, date(2027, 2, 28), "bike")]


def test_a_goal_set_aside_after_the_plan_marks_the_goal_changed(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        a_marker_goal(session, ready, date(2027, 2, 24))
    assert generate(api)["plan"]["made_from"]["goal_changed"] is False
    with Session(engine) as session, session.begin():
        session.scalars(select(Goal)).one().status = "set_aside"

    # Generate now reads no goal for the week of the 18th: the plan's has changed.
    assert the_plan(api)["plan"]["made_from"]["goal_changed"] is True


def test_a_goal_set_after_the_plan_marks_the_goal_changed(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    assert generate(api)["plan"]["made_from"]["goal_changed"] is False
    with Session(engine) as session, session.begin():
        a_marker_goal(session, ready, date(2027, 2, 24))

    plan = the_plan(api)["plan"]
    assert plan["made_from"]["goal_changed"] is True
    # The plan as stored read none.
    assert plan["marker"] is None
    assert [one["focus"] for one in plan["phases"]] == [None]


def test_the_brief_of_a_test_week_asks_no_key_session(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    # The goal's day, Wednesday the 20th, names the week of the 18th as its test week: the
    # test is that week's one key session, so a brief may name none (piece 7's limits).
    with Session(engine) as session, session.begin():
        a_marker_goal(session, ready, date(2027, 1, 20))

    response = api.get("/api/v1/plan/brief", params={"week_start": "2027-01-18"})

    assert response.status_code == 200, response.text
    keys = response.json()["keys"]
    assert (keys["least"], keys["most"]) == (0, 0)
    # The week built with no brief holds the test as its one key session.
    assert keys["methodology"] == [{"template": "bike_ftp_test_20", "level": None}]


def test_a_test_week_with_one_c_event_holds_its_test_beside_it(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    # Step 17 of stage 3, part 1, ruling 7: no new rule, the builder decides as before. A C
    # event on Tuesday the 19th stands for a key session (W-KEYS); the Polarized file's
    # base allows two a week, so the test's try, the test as the one key session added,
    # still has a week, and the test is planned.
    with Session(engine) as session, session.begin():
        a_marker_goal(session, ready, date(2027, 1, 20))
    a_b_or_c_event(engine, ready, date(2027, 1, 19), "C")

    generate(api)

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")
    assert week["test"] == {"marker": "ftp", "planned": True, "sentence": None}


def test_a_test_week_whose_events_fill_its_key_sessions_leaves_the_test_out_and_says_it(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    # Ruling 7: two C events in the test week, on Tuesday the 19th and Thursday the 21st,
    # stand for the two key sessions the Polarized file allows a week, so the test's try
    # has no week (one key session more is above the most) and the week is built without
    # it, which the week says in the fixed sentence of a test left out.
    with Session(engine) as session, session.begin():
        a_marker_goal(session, ready, date(2027, 1, 20))
    a_b_or_c_event(engine, ready, date(2027, 1, 19), "C")
    a_b_or_c_event(engine, ready, date(2027, 1, 21), "C", name="Another made-up smaller race")

    generate(api)

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")
    assert week["test"] == {"marker": "ftp", "planned": False, "sentence": focus.TEST_LEFT_OUT}
    assert not [one for one in week["sessions"] if one["key"]]


def test_a_marker_goal_of_a_sport_not_practiced_changes_nothing(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    before = the_plan(api)
    base = made_now(engine, ready, installed_of(api), NOW)
    with Session(engine) as session, session.begin():
        a_marker_goal(session, ready, date(2027, 2, 24), marker="css")

    assert the_plan(api) == before
    assert made_now(engine, ready, installed_of(api), NOW) == base
    generate(api)
    with Session(engine) as session:
        copy = session.scalars(select(Plan.parameters)).one()
    assert "marker" not in copy


def test_an_event_in_force_beside_a_past_marker_goal_is_the_plans(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        a_marker_goal(session, with_an_event, date(2027, 1, 6))

    made = made_now(engine, with_an_event, installed_of(api), NOW)

    assert made.inputs.event == Event(name=EVENT_NAME, day=EVENT_DAY)
    assert made.inputs.goal is None
    generate(api)
    with Session(engine) as session:
        copy = session.scalars(select(Plan.parameters)).one()
    assert "marker" not in copy


def test_what_is_missing_refuses_with_its_sentences_and_stores_nothing(
    api: TestClient, engine: Engine
) -> None:
    with Session(engine) as session, session.begin():
        an_athlete(session)

    # The sentences joined by a space, without the last full stop: the frontend adds it.
    assert refusal(api) == (
        "The last sync with Intervals.icu is too old to plan from. Sync first."
        " A week cannot be planned without an FTP."
        " No window of the weekly template allows the bike."
        " No methodology is chosen"
    )
    assert counts(engine) == NOTHING


def test_without_an_athlete_generate_refuses_and_stores_nothing(
    api: TestClient, engine: Engine
) -> None:
    response = api.post(GENERATE, json=sent(MONDAY, True))

    assert response.status_code == 409
    assert response.json() == {"detail": NO_ATHLETE}
    assert counts(engine) == NOTHING


def test_a_refused_week_refuses_with_its_sentence_and_stores_nothing(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        # Every day of the week the athlete cannot train: no window for a key session.
        for offset in range(7):
            session.add(
                AvailabilityOverride(
                    athlete_id=ready,
                    local_date=MONDAY + timedelta(days=offset),
                    windows=to_stored([]),
                )
            )

    assert refusal(api) == "No window of the week is long enough for a key session"
    assert counts(engine) == NOTHING


@pytest.fixture
def an_ftp_from_today(api: TestClient, engine: Engine, ready: uuid.UUID) -> dict[str, Any]:
    """The week of the 18th generated, then a new FTP from today, the 13th, which holds on
    the plan's Monday: the plan made now would differ."""
    first = generate(api)
    with Session(engine) as session, session.begin():
        a_threshold(session, ready, "ftp", 260.0, TODAY)
    return first


def test_a_week_already_planned_is_refused_without_replace_and_stores_nothing(
    api: TestClient, engine: Engine, an_ftp_from_today: dict[str, Any]
) -> None:
    stored = every_table(engine)

    assert refusal(api) == "That week is already planned. Generating it again replaces it"
    assert every_table(engine) == stored


def test_after_a_new_ftp_for_a_day_not_after_the_plans_monday_the_thresholds_changed(
    api: TestClient, an_ftp_from_today: dict[str, Any]
) -> None:
    plan = the_plan(api)["plan"]

    assert plan["made_from"] == an_ftp_from_today["plan"]["made_from"] | {
        "thresholds_changed": True
    }
    # Nothing changes the week by itself.
    assert {key: value for key, value in plan.items() if key != "made_from"} == {
        key: value for key, value in an_ftp_from_today["plan"].items() if key != "made_from"
    }


@pytest.mark.parametrize(
    "valid_from",
    [
        # The Tuesday of the plan's week, the 19th: Tuesday to Sunday keep the old targets.
        date(2027, 1, 19),
        # Its Sunday, the 24th, the last day of the week.
        SUNDAY,
    ],
)
def test_an_ftp_from_a_day_of_the_plans_week_changes_its_thresholds(
    api: TestClient, engine: Engine, ready: uuid.UUID, valid_from: date
) -> None:
    generate(api)
    with Session(engine) as session, session.begin():
        # Written by hand: the application stores no value from a day to come.
        a_threshold(session, ready, "ftp", 260.0, valid_from)

    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is True


def test_a_value_in_force_only_on_earlier_days_of_the_week_leaves_its_thresholds_unchanged(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    # The thresholds are compared on the week's last day (R13, a ruling approved with the
    # plan, step 14 of stage 3): an FTP of 260 from Tuesday the 19th, then 250 again from
    # Thursday the 21st, leaves Sunday's 250, the plan's.
    generate(api)
    with Session(engine) as session, session.begin():
        # Written by hand: the application stores no value from a day to come.
        a_threshold(session, ready, "ftp", 260.0, date(2027, 1, 19))
        a_threshold(session, ready, "ftp", 250.0, date(2027, 1, 21))

    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is False


def test_values_from_the_monday_after_the_plans_week_leave_its_thresholds_unchanged(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    generate(api)
    with Session(engine) as session, session.begin():
        # Written by hand, from Monday the 25th: no day of the week of the 18th.
        a_threshold(session, ready, "ftp", 260.0, NEXT_MONDAY)
        a_threshold(session, ready, "lthr", 170.0, NEXT_MONDAY)

    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is False


def test_an_lthr_where_the_plan_had_none_changes_its_thresholds(
    api: TestClient, engine: Engine
) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        a_threshold(session, athlete.id, "ftp", 250.0, THRESHOLDS_FROM)
        the_template(session, athlete)
        # Easy rides indoors: the week needs no LTHR.
        the_settings(
            session,
            athlete,
            preferences=Preferences(long_ride_day="sat", rest_day="mon", easy_rides="trainer"),
        )
        synced(session, athlete.id, datetime(2027, 1, 13, 10, 0, tzinfo=UTC))
        athlete_id = athlete.id
    assert generate(api)["plan"]["made_from"]["lthr"] is None
    with Session(engine) as session, session.begin():
        a_threshold(session, athlete_id, "lthr", 165.0, TODAY)

    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is True


def test_the_runs_heart_rates_leave_the_plans_thresholds_unchanged(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    generate(api)
    with Session(engine) as session, session.begin():
        # The run's, which the plan does not read: its snapshot is the bike's.
        a_threshold(session, ready, "lthr", 170.0, TODAY, sport="run")
        a_threshold(session, ready, "max_hr", 190.0, TODAY, sport="run")

    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is False


def test_a_new_lthr_alone_changes_the_thresholds_too(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    generate(api)
    with Session(engine) as session, session.begin():
        a_threshold(session, ready, "lthr", 165.0, TODAY)

    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is True


def test_replace_stores_a_second_plan_and_answers_it(
    api: TestClient, engine: Engine, ready: uuid.UUID, an_ftp_from_today: dict[str, Any]
) -> None:
    made = made_now(engine, ready, installed_of(api), NOW)

    answer = generate(api, replace=True)

    assert counts(engine)["plan"] == 2
    assert answer["plan"] == expected_plan(made, made_on="2027-01-13")
    assert answer["plan"]["made_from"]["ftp"] == 260.0
    assert the_plan(api) == answer


def test_a_plan_of_a_changed_file_says_so(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    generate(api)
    set_on_the_plan(engine, the_plan_id(engine, MONDAY), methodology_hash=ANOTHER_HASH)

    methodology = the_plan(api)["plan"]["methodology"]

    assert methodology == {
        "id": POLARIZED,
        "name": installed_of(api)[POLARIZED].methodology.name,
        "installed": True,
        "changed": True,
    }


def test_a_plan_of_a_file_no_longer_installed_has_no_name(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    generate(api)
    api.app.state.methodologies = Installed([])  # type: ignore[attr-defined]

    answer = the_plan(api)

    assert answer["plan"]["methodology"] == {
        "id": POLARIZED,
        "name": None,
        "installed": False,
        "changed": False,
    }
    # With no file chosen that is installed, a methodology is missing now.
    assert [one["case"] for one in answer["missing"]] == ["no_methodology"]


def test_once_its_week_has_begun_the_plan_is_not_the_next(
    api: TestClient, engine: Engine, clock: Clock, ready: uuid.UUID
) -> None:
    generate(api)
    # Tuesday the 19th, 12:00 in São Paulo, after a sync that day.
    clock.now = datetime(2027, 1, 19, 15, 0, tzinfo=UTC)
    with Session(engine) as session, session.begin():
        synced(session, ready, clock.now)

    answer = the_plan(api)

    assert answer["today"] == "2027-01-19"
    assert answer["next"] == {
        "week_start": "2027-01-25",
        "week_end": "2027-01-31",
        "planned": False,
        "edited": False,
    }
    assert answer["plan"]["week_start"] == "2027-01-18"
    assert answer["plan"]["is_next"] is False
    assert answer["plan"]["made_on"] == "2027-01-13"


PREVIEW = "/api/v1/commands/preview"
APPLY = "/api/v1/commands/apply"


def test_generate_again_with_replace_makes_an_edited_week_anew_from_the_same_inputs(
    api: TestClient, engine: Engine, clock: Clock, ready: uuid.UUID
) -> None:
    # Decided by the athlete on 2026-12-08, step 12 of stage 3: an edited week is made
    # anew even from the same inputs.
    generate(api)
    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")
    edit = {
        "week_start": MONDAY.isoformat(),
        "commands": [{"type": "skip_session", "session": week["sessions"][0]["id"]}],
    }
    shown = api.post(PREVIEW, json=edit)
    assert shown.status_code == 200, shown.text
    applied = api.post(APPLY, json={**edit, "token": shown.json()["token"]})
    assert applied.status_code == 200, applied.text
    assert the_plan(api)["next"]["edited"] is True
    # An hour later, the same day: the same inputs.
    clock.now = NOW + timedelta(hours=1)

    answer = generate(api, replace=True)

    assert counts(engine)["plan"] == 2
    assert answer["next"]["edited"] is False
    assert the_plan(api)["next"] == {
        "week_start": "2027-01-18",
        "week_end": "2027-01-24",
        "planned": True,
        "edited": False,
    }
    (again,) = weeks_of(api, "2027-01-18", "2027-01-24")
    assert again["edited"] is False
    assert [one["skipped"] for one in again["sessions"]] == [False] * len(week["sessions"])


# Monday the 18th, 12:00 in São Paulo.
MONDAY_NOW = datetime(2027, 1, 18, 15, 0, tzinfo=UTC)


@pytest.fixture
def on_a_monday(engine: Engine, clock: Clock, ready: uuid.UUID) -> uuid.UUID:
    """The ready athlete on Monday the 18th, synced that day, nothing planned."""
    clock.now = MONDAY_NOW
    with Session(engine) as session, session.begin():
        synced(session, ready, MONDAY_NOW)
    return ready


def test_a_generate_that_names_no_week_is_refused_by_its_shape(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    response = api.post(GENERATE, json={"replace": False})

    assert response.status_code == 422
    assert counts(engine) == NOTHING


def test_on_a_monday_the_same_request_twice_stores_one_plan_and_answers_it_both_times(
    api: TestClient, engine: Engine, on_a_monday: uuid.UUID
) -> None:
    # The Monday the screen sends back is the one GET /plan gave: today, the 18th.
    shown = the_plan(api)["next"]
    assert shown == {
        "week_start": "2027-01-18",
        "week_end": "2027-01-24",
        "planned": False,
        "edited": False,
    }

    first = generate(api, week_start=date.fromisoformat(shown["week_start"]))
    stored = every_table(engine)
    # Sent again, as a request with no answer is: it still means this week.
    again = generate(api, week_start=date.fromisoformat(shown["week_start"]))

    assert again == first
    assert every_table(engine) == stored
    assert counts(engine)["plan"] == 1
    assert first["plan"]["week_start"] == "2027-01-18"
    # Generate now makes the week of the 25th, and naming it stores the second plan.
    assert first["next"] == {
        "week_start": "2027-01-25",
        "week_end": "2027-01-31",
        "planned": False,
        "edited": False,
    }
    second = generate(api, week_start=NEXT_MONDAY)
    assert counts(engine)["plan"] == 2
    assert second["plan"]["week_start"] == "2027-01-25"


@pytest.mark.parametrize(
    "week_start",
    [
        # This week's Monday, the 11th: a week under way.
        date(2027, 1, 11),
        # The Monday after the coming one.
        NEXT_MONDAY,
        # Tuesday the 19th, not a Monday.
        date(2027, 1, 19),
    ],
)
def test_on_a_wednesday_a_week_generate_does_not_make_now_is_refused(
    api: TestClient, engine: Engine, ready: uuid.UUID, week_start: date
) -> None:
    assert refusal(api, week_start=week_start) == NOT_THE_WEEK.removesuffix(".")
    assert refusal(api, week_start=week_start, replace=True) == NOT_THE_WEEK.removesuffix(".")
    assert counts(engine) == NOTHING


def test_on_a_monday_the_monday_after_next_is_refused(
    api: TestClient, engine: Engine, on_a_monday: uuid.UUID
) -> None:
    # Nothing planned: next Monday is not made yet.
    assert refusal(api, week_start=NEXT_MONDAY) == NOT_THE_WEEK.removesuffix(".")
    generate(api, week_start=MONDAY)
    stored = every_table(engine)

    # This week planned: the Monday after next is not made yet either.
    assert refusal(api, week_start=NEXT_MONDAY + timedelta(days=7)) == (
        NOT_THE_WEEK.removesuffix(".")
    )
    assert every_table(engine) == stored


@pytest.mark.parametrize("replace", [False, True])
def test_a_week_begun_is_not_generated_again_whatever_replace_says(
    api: TestClient, engine: Engine, clock: Clock, on_a_monday: uuid.UUID, replace: bool
) -> None:
    generate(api, week_start=MONDAY)
    # A new FTP from Wednesday the 13th holds on the 18th: the plan would differ.
    with Session(engine) as session, session.begin():
        a_threshold(session, on_a_monday, "ftp", 260.0, TODAY)
    stored = every_table(engine)
    clock.now = MONDAY_NOW + timedelta(hours=1)

    sentence = refusal(api, week_start=MONDAY, replace=replace)

    assert sentence == "That week has begun. It is not generated again"
    assert sentence == ALREADY_BEGUN.removesuffix(".")
    assert every_table(engine) == stored


# A made-up athlete on the made-up file of `tests.methodology.documents`, as in
# `tests.planner.test_store`: windows of 30 minutes, 18:00 to 18:30, every day,
# an A event on Sunday 20 December 2026, Generate on Wednesday 18 November, so
# the outline is two weeks of base and two of build, and the build asks for two
# key sessions, whose tempo fits no window of 30 minutes.
HALF_HOURS: dict[Weekday, tuple[Window, ...]] = {
    name: (Window(start=time(18, 0), end=time(18, 30), sports=None),) for name in WEEKDAYS
}
MADE_UP_NOW = datetime(2026, 11, 18, 15, 0, tzinfo=UTC)


def test_a_phase_with_no_week_says_why(
    api: TestClient, engine: Engine, clock: Clock, tmp_path: Path
) -> None:
    def with_a_build(data: dict[str, Any]) -> None:
        data["phases"]["build"] = {
            "weeks": 2,
            "key_sessions": {"per_week": {"min": 2, "max": 2}, "per_sport_max": {"bike": 2}},
        }

    loaded: LoadedMethodology = made_up_methodology(tmp_path, with_a_build)
    api.app.state.methodologies = Installed([loaded])  # type: ignore[attr-defined]
    clock.now = MADE_UP_NOW
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        a_threshold(session, athlete.id, "ftp", 250.0, date(2026, 11, 1))
        the_template(session, athlete, HALF_HOURS)
        the_settings(
            session,
            athlete,
            methodology_id=loaded.methodology.id,
            preferences=Preferences(long_ride_day=None, rest_day=None, easy_rides="trainer"),
        )
        synced(session, athlete.id, MADE_UP_NOW)
        an_event(session, athlete, date(2026, 12, 20))

    phases = generate(api, week_start=date(2026, 11, 23))["plan"]["phases"]

    assert [(one["name"], one["no_week"]) for one in phases] == [
        ("base", None),
        ("build", SENTENCES["key_sessions_cannot_be_placed"]),
    ]


def test_the_reads_write_nothing(api: TestClient, engine: Engine, with_an_event: uuid.UUID) -> None:
    generate(api)
    stored = every_table(engine)

    the_plan(api)
    weeks_of(api, "2027-01-01", "2027-01-31")

    assert every_table(engine) == stored


# --- GET /plan/weeks ----------------------------------------------------------------------


def test_a_period_that_ends_before_it_starts_is_refused(api: TestClient, ready: uuid.UUID) -> None:
    response = api.get(WEEKS, params={"from": "2027-01-19", "to": "2027-01-18"})

    assert response.status_code == 422
    assert response.json() == {"detail": "The period ends before it starts"}


def test_a_period_as_long_as_the_calendars_limit_is_refused_and_one_day_shorter_answered(
    api: TestClient, ready: uuid.UUID
) -> None:
    # 1 January to 3 April 2027 is 31 + 28 + 31 + 2 = 92 days from `from` to `to`,
    # the Calendar's limit; to 2 April, 91.
    assert (date(2027, 4, 3) - date(2027, 1, 1)).days == 92
    refused = api.get(WEEKS, params={"from": "2027-01-01", "to": "2027-04-03"})

    assert refused.status_code == 422
    assert refused.json() == {"detail": "The period is longer than 92 days"}
    assert weeks_of(api, "2027-01-01", "2027-04-02") == []


@pytest.mark.parametrize("params", [{}, {"from": "2027-01-18"}, {"to": "2027-01-18"}])
def test_the_period_has_to_be_named(
    api: TestClient, ready: uuid.UUID, params: dict[str, str]
) -> None:
    assert api.get(WEEKS, params=params).status_code == 422


def expected_week(made: MadePlan, *, made_on: str, ids: list[str]) -> dict[str, Any]:
    """The generated week as GET /plan/weeks would say it, from what `make_plan` made and
    the ids its sessions were stored under."""
    week = made.outline.weeks[0]
    built = made.built
    sessions = built.week.sessions
    return {
        "week_start": week.week.first_day.isoformat(),
        "week_end": week.week.last_day.isoformat(),
        "made_on": made_on,
        "phase": week.phase,
        "kind": week.kind,
        "planned_days": week.planned_days,
        "target_load": week.target_load,
        "set_by": week.set_by,
        "load": math.fsum(one.load for one in sessions),
        "seconds": sum(one.seconds for one in sessions),
        # The reference cyclist's plan is of the bike alone.
        "by_sport": [
            {
                "sport": "bike",
                "seconds": sum(one.seconds for one in sessions),
                "load": math.fsum(one.load for one in sessions),
                "share": 1.0,
            }
        ],
        "limited_by": {"case": built.limited_by, "sentence": LIMITED_BY[built.limited_by]},
        "above_target": built.above_target,
        "sessions": [
            {
                "id": id,
                "day": one.day.isoformat(),
                "start": clock_text(one.start),
                "seconds": one.seconds,
                "title": title_of(made.inputs.methodology, one),
                "sport": one.sport,
                "environment": one.environment,
                "key": one.key,
                "level": one.level,
                "load": one.load,
                "reason": {"case": one.reason, "sentence": REASONS[one.reason]},
                # A plan of the bike alone has no brick.
                "brick": None,
                "double": None,
                # Generate stores a session as the engine's, not locked and planned.
                "origin": "engine",
                "locked": False,
                "skipped": False,
                # No change was stored: no warning names it.
                "warned": False,
                "edited_outside": None,
                "written": False,
            }
            for id, one in zip(ids, sessions, strict=True)
        ],
        "left_out": [],
        "doubles_left_out": [],
        # Its plan was asked for no benchmark ride (step B4, part 2).
        "benchmark_left_out": None,
        # Made with no brief and no split of the athlete's.
        "brief": None,
        "own_split": None,
        # No event in the week or beside it (step 15 of stage 3, part 2).
        "events": [],
        # No marker goal read (step 16 of stage 3, part 2).
        "focus": None,
        "test": None,
        # Never changed by a command (step 12 of stage 3).
        "edited": False,
        "warnings": [],
    }


def stored_ids(engine: Engine, athlete_id: uuid.UUID, monday: date) -> list[str]:
    """The ids of the sessions of the week from `monday`, by day and start, from `store`."""
    with Session(engine) as session:
        (week,) = generated_weeks(session, athlete_id, monday, monday)
        return [str(row.id) for row in week.rows]


def test_a_day_is_answered_with_the_week_generated_that_holds_it(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    made = made_now(engine, with_an_event, installed_of(api), NOW)
    generate(api)

    weeks = weeks_of(api, "2027-01-20", "2027-01-20")

    assert weeks == [
        expected_week(made, made_on="2027-01-13", ids=stored_ids(engine, with_an_event, MONDAY))
    ]
    (week,) = weeks
    # A key session among them, and the sessions by day, then start.
    assert {one["reason"]["case"] for one in week["sessions"]} >= {"key"}
    assert [(one["day"], one["start"]) for one in week["sessions"]] == sorted(
        (one["day"], one["start"]) for one in week["sessions"]
    )


def test_the_sums_of_a_week_are_its_sessions(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    generate(api)

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert week["load"] == math.fsum(one["load"] for one in week["sessions"])
    assert week["seconds"] == sum(one["seconds"] for one in week["sessions"])
    assert len(week["sessions"]) > 1


def test_a_month_lists_only_the_weeks_generated_oldest_first(
    api: TestClient, engine: Engine, clock: Clock, ready: uuid.UUID
) -> None:
    generate(api)
    # A week later, on Wednesday the 20th, after a sync that day: the week of the 25th.
    clock.now = NOW + timedelta(days=7)
    with Session(engine) as session, session.begin():
        synced(session, ready, clock.now)
    generate(api, week_start=NEXT_MONDAY)

    january = weeks_of(api, "2027-01-01", "2027-01-31")
    # The weeks of December 28 to February 7 touch January; the 4th and the 11th have
    # no generated week, nor has February.
    assert [(one["week_start"], one["week_end"], one["made_on"]) for one in january] == [
        ("2027-01-18", "2027-01-24", "2027-01-13"),
        ("2027-01-25", "2027-01-31", "2027-01-20"),
    ]
    # A period that touches the week of the 25th by its Sunday alone.
    assert [one["week_start"] for one in weeks_of(api, "2027-01-31", "2027-02-02")] == [
        "2027-01-25"
    ]


def test_a_period_with_no_week_generated_is_answered_with_none(
    api: TestClient, ready: uuid.UUID
) -> None:
    generate(api)

    assert weeks_of(api, "2027-01-04", "2027-01-17") == []
    assert weeks_of(api, "2027-01-25", "2027-02-28") == []


def test_a_week_generated_twice_is_read_from_the_newer_plan(
    api: TestClient,
    engine: Engine,
    clock: Clock,
    ready: uuid.UUID,
    an_ftp_from_today: dict[str, Any],
) -> None:
    athlete_id = ready
    before = stored_ids(engine, athlete_id, MONDAY)
    # The next day, Thursday the 14th, after a sync that day.
    clock.now = NOW + timedelta(days=1)
    with Session(engine) as session, session.begin():
        synced(session, athlete_id, clock.now)
    made = made_now(engine, athlete_id, installed_of(api), clock.now)
    generate(api, replace=True)

    (week,) = weeks_of(api, "2027-01-18", "2027-01-18")

    newer = stored_ids(engine, athlete_id, MONDAY)
    assert set(newer).isdisjoint(before)
    assert week == expected_week(made, made_on="2027-01-14", ids=newer)
    assert counts(engine)["plan"] == 2


# --- GET /plan/sessions/{id} --------------------------------------------------------------
#
# The sessions are stored by hand (`tests.api.made_up_plans`) against a made-up
# FTP of 250 W and LTHR of 160 bpm. A target's watts are the fraction times the
# FTP and its beats per minute the fraction times the LTHR, each to the nearest
# whole number with a half going up, as the planner resolves them; its
# percentages are the fraction times 100, rounded alike.

NO_SUCH_SESSION = "There is no such planned session"

# Tuesday 19 January 2027 at 17:30, short intervals:
# - warm-up 900 s at 0.565-0.75 of FTP: 0.565 x 250 = 141.25, 141 W; 0.75 x 250 = 187.5,
#   188 W; 0.565 x 100 = 56.5, 57%; 75%;
# - 5 x (180 s at 1.06-1.20: 265 W and 300 W, 106% and 120%; 180 s at 0.40-0.55:
#   100 W and 0.55 x 250 = 137.5, 138 W, 40% and 55%);
# - cool-down 600 s at 0.40-0.55: 100 W and 138 W, 40% and 55%.
# 900 + 5 x (180 + 180) + 600 = 3,300 s.
INTERVALS = Made(
    date(2027, 1, 19),
    time(17, 30),
    "Short intervals",
    70.0,
    ftp_step("warmup", 900, (0.565, 0.75), (141, 188)),
    repeat(
        5,
        ftp_step("work", 180, (1.06, 1.20), (265, 300)),
        ftp_step("recovery", 180, (0.40, 0.55), (100, 138)),
    ),
    ftp_step("cooldown", 600, (0.40, 0.55), (100, 138)),
    reason="key",
    category="high",
)

# Saturday 23 January at 08:00 outdoors, by heart rate: 5,400 s at 0.69-0.83 of LTHR:
# 0.69 x 160 = 110.4, 110 bpm; 0.83 x 160 = 132.8, 133 bpm; 69% and 83%.
OUTDOORS = Made(
    date(2027, 1, 23),
    time(8, 0),
    "Endurance outdoors",
    120.0,
    lthr_step("work", 5_400, (0.69, 0.83), (110, 133)),
    reason="long",
    environment="outdoor",
    level=None,
)


def a_planned_session(api: TestClient, id: str) -> dict[str, Any]:
    response = api.get(f"{SESSIONS}/{id}")
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def not_found(api: TestClient, id: str) -> None:
    response = api.get(f"{SESSIONS}/{id}")
    assert response.status_code == 404
    assert response.json() == {"detail": NO_SUCH_SESSION}


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return an_athlete(session).id


def fuel_said(kind: str, **others: Any) -> dict[str, Any]:
    """`fuel` as the page answers it: everything null or false but what is given."""
    return {
        "kind": kind,
        "low_g_per_hour": None,
        "high_g_per_hour": None,
        "low_g": None,
        "high_g": None,
        "lower_end_enough": False,
        "mix_above_g_per_hour": None,
        "practised_up_to_g_per_hour": None,
        "by_brick": False,
        **others,
    }


def test_a_planned_session_has_its_steps_targets_and_text(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    (one,) = store_plan(engine, athlete_id, MONDAY, [INTERVALS], made_at=NOW)

    assert a_planned_session(api, str(one)) == {
        "id": str(one),
        "day": "2027-01-19",
        "start": "17:30",
        "seconds": 3_300,
        "title": "Short intervals",
        "sport": "bike",
        "environment": "trainer",
        "key": True,
        "level": 0,
        "load": 70.0,
        "reason": {"case": "key", "sentence": "One of the week's key sessions."},
        "brick": None,
        "double": None,
        "origin": "engine",
        "locked": False,
        "skipped": False,
        "warned": False,
        "edited_outside": None,
        "written": False,
        "week_start": "2027-01-18",
        "snapshot": {
            "ftp": 250.0,
            "lthr": 160.0,
            "threshold_pace": None,
            "css": None,
            "run_lthr": None,
        },
        "steps": [
            {
                "kind": "warmup",
                "seconds": 900,
                "anchor": "ftp",
                "target": [141, 188],
                "percent": [57, 75],
                "metres": None,
                "hr_ceiling": None,
            },
            {
                "count": 5,
                "steps": [
                    {
                        "kind": "work",
                        "seconds": 180,
                        "anchor": "ftp",
                        "target": [265, 300],
                        "percent": [106, 120],
                        "metres": None,
                        "hr_ceiling": None,
                    },
                    {
                        "kind": "recovery",
                        "seconds": 180,
                        "anchor": "ftp",
                        "target": [100, 138],
                        "percent": [40, 55],
                        "metres": None,
                        "hr_ceiling": None,
                    },
                ],
            },
            {
                "kind": "cooldown",
                "seconds": 600,
                "anchor": "ftp",
                "target": [100, 138],
                "percent": [40, 55],
                "metres": None,
                "hr_ceiling": None,
            },
        ],
        # 900 s is 15m, 180 s 3m, 600 s 10m.
        "text": (
            "Warm-up\n- 15m 57-75%\n\n5x\n- 3m 106-120%\n- 3m 40-55%\n\nCool-down\n- 10m 40-55%"
        ),
        "published": False,
        "published_at": None,
        "remote_seconds": None,
        "length_agrees": None,
        # A key template of the methodology, no threshold test (step 16 of stage 3, part 2).
        "test": None,
        "benchmark": None,
        # Not written by the coach (step C4 of the coach).
        "purpose": None,
        # No ride on its day, which is still to come: neither done nor missed.
        "done": None,
        "missed": False,
        # A key session of 55 minutes: a small amount or a mouth rinse, no number.
        "fuel": fuel_said("optional"),
    }


def published_as(engine: Engine, session_id: uuid.UUID, remote_seconds: int | None) -> None:
    """Mark a stored session as the publisher would have: a made-up event id, hash and time,
    and the length Intervals.icu answered."""
    with Session(engine) as session, session.begin():
        row = session.get_one(PlannedSessionRow, session_id)
        row.remote_event_id = 5001
        row.published_hash = ANOTHER_HASH
        row.published_at = datetime(2027, 1, 13, 14, 30, tzinfo=UTC)
        row.remote_seconds = remote_seconds
        row.remote_load = None if remote_seconds is None else 55


def what_was_published(answer: dict[str, Any]) -> tuple[Any, ...]:
    return (
        answer["published"],
        None if answer["published_at"] is None else datetime.fromisoformat(answer["published_at"]),
        answer["remote_seconds"],
        answer["length_agrees"],
    )


def test_a_published_session_whose_length_intervals_answered_is_ours_agrees(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    (one,) = store_plan(engine, athlete_id, MONDAY, [INTERVALS], made_at=NOW)
    # 900 + 5 x (180 + 180) + 600 = 3,300 s, its own length.
    published_as(engine, one, 3_300)

    assert what_was_published(a_planned_session(api, str(one))) == (
        True,
        datetime(2027, 1, 13, 14, 30, tzinfo=UTC),
        3_300,
        True,
    )


def test_a_published_session_whose_length_intervals_answered_is_another_does_not_agree(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    (one,) = store_plan(engine, athlete_id, MONDAY, [INTERVALS], made_at=NOW)
    published_as(engine, one, 3_000)

    assert what_was_published(a_planned_session(api, str(one))) == (
        True,
        datetime(2027, 1, 13, 14, 30, tzinfo=UTC),
        3_000,
        False,
    )


def test_a_published_session_with_no_length_answered_has_no_verdict(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    (one,) = store_plan(engine, athlete_id, MONDAY, [INTERVALS], made_at=NOW)
    published_as(engine, one, None)

    assert what_was_published(a_planned_session(api, str(one))) == (
        True,
        datetime(2027, 1, 13, 14, 30, tzinfo=UTC),
        None,
        None,
    )


def test_a_session_by_heart_rate_has_its_targets_in_beats_and_ends_its_text_in_lthr(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    (one,) = store_plan(engine, athlete_id, MONDAY, [OUTDOORS], made_at=NOW)

    answer = a_planned_session(api, str(one))

    assert (answer["environment"], answer["key"], answer["level"]) == ("outdoor", False, None)
    assert answer["reason"] == {"case": "long", "sentence": "The week's long ride."}
    assert answer["steps"] == [
        {
            "kind": "work",
            "seconds": 5_400,
            "anchor": "lthr",
            "target": [110, 133],
            "percent": [69, 83],
            "metres": None,
            "hr_ceiling": None,
        }
    ]
    # 5,400 s is 1h30m.
    assert answer["text"] == "- 1h30m 69-83% LTHR"
    assert answer["published"] is False


def test_a_session_planned_with_no_lthr_says_so_and_keeps_its_steps_and_text(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    # An athlete who has confirmed no LTHR yet is still given rides by power.
    # 5,400 s at 0.56-0.75 of FTP: 0.56 x 250 = 140 W, 0.75 x 250 = 187.5, 188 W;
    # 56% and 75%; 5,400 s is 1h30m.
    by_power = Made(
        date(2027, 1, 20),
        time(18, 0),
        "Endurance on the trainer",
        60.0,
        ftp_step("work", 5_400, (0.56, 0.75), (140, 188)),
        level=None,
        snapshot=Snapshot(ftp=250.0, lthr=None),
    )
    (one,) = store_plan(engine, athlete_id, MONDAY, [by_power], made_at=NOW)

    answer = a_planned_session(api, str(one))

    assert answer["snapshot"] == {
        "ftp": 250.0,
        "lthr": None,
        "threshold_pace": None,
        "css": None,
        "run_lthr": None,
    }
    assert answer["steps"] == [
        {
            "kind": "work",
            "seconds": 5_400,
            "anchor": "ftp",
            "target": [140, 188],
            "percent": [56, 75],
            "metres": None,
            "hr_ceiling": None,
        }
    ]
    assert answer["text"] == "- 1h30m 56-75%"
    assert (answer["seconds"], answer["published"]) == (5_400, False)


def test_a_session_with_two_target_kinds_has_no_text(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    # Stored by hand: the methodology loader now refuses a template whose steps mix FTP
    # and LTHR (spec R46), but a session stored before it did could still have both, and
    # the page still shows its steps.
    mixed = Made(
        date(2027, 1, 21),
        time(18, 0),
        "Mixed",
        50.0,
        ftp_step("warmup", 600, (0.56, 0.75), (140, 188)),
        lthr_step("work", 3_600, (0.69, 0.83), (110, 133)),
    )
    (one,) = store_plan(engine, athlete_id, MONDAY, [mixed], made_at=NOW)

    answer = a_planned_session(api, str(one))

    assert answer["text"] is None
    assert [(step["anchor"], step["target"]) for step in answer["steps"]] == [
        ("ftp", [140, 188]),
        ("lthr", [110, 133]),
    ]
    assert answer["seconds"] == 4_200


def test_before_the_first_sync_there_is_no_planned_session(api: TestClient) -> None:
    not_found(api, str(uuid.uuid7()))


def test_an_id_no_session_has_is_not_found(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    store_plan(engine, athlete_id, MONDAY, [INTERVALS], made_at=NOW)

    not_found(api, str(uuid.uuid7()))
    # Not an id at all: the framework's own 422.
    assert api.get(f"{SESSIONS}/not-an-id").status_code == 422


def test_a_session_of_a_replaced_week_is_not_found(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    (old,) = store_plan(engine, athlete_id, MONDAY, [INTERVALS], made_at=NOW)
    (new,) = store_plan(engine, athlete_id, MONDAY, [OUTDOORS], made_at=NOW + timedelta(hours=1))

    not_found(api, str(old))
    assert a_planned_session(api, str(new))["title"] == "Endurance outdoors"


def test_the_page_of_a_session_needs_a_login_and_is_not_to_be_stored(
    anonymous: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    (one,) = store_plan(engine, athlete_id, MONDAY, [INTERVALS], made_at=NOW)
    assert anonymous.get(f"{SESSIONS}/{one}").status_code == 401
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success

    found = anonymous.get(f"{SESSIONS}/{one}")
    missing = anonymous.get(f"{SESSIONS}/{uuid.uuid7()}")

    assert (found.status_code, missing.status_code) == (200, 404)
    assert found.headers["cache-control"] == missing.headers["cache-control"] == "no-store"


def test_reading_a_planned_session_writes_nothing(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    (one,) = store_plan(engine, athlete_id, MONDAY, [INTERVALS], made_at=NOW)
    # The first request brings the accounts into their table (spec 5.6); here it has been.
    a_planned_session(api, str(one))
    stored = every_table(engine)

    a_planned_session(api, str(one))

    assert every_table(engine) == stored


def test_the_page_of_a_session_shows_a_runs_step_by_pace_with_its_percentages() -> None:
    # Made up: 0.80-0.88 of the threshold speed at a threshold pace of 270 s/km:
    # 270 / 0.88 = 306.8, 307 s/km, the faster end first; 270 / 0.80 = 337.5, 338.
    # 80% and 88% of the threshold speed.
    shown = _session_step(
        PlannedStep(
            kind="work",
            seconds=3_600,
            anchor="threshold_pace",
            range=(0.80, 0.88),
            power_equivalent=None,
            resolved=(307, 338),
        )
    )

    assert (shown.anchor, shown.target, shown.percent, shown.metres) == (
        "threshold_pace",
        (307, 338),
        (80, 88),
        None,
    )


def test_the_page_of_a_session_shows_a_swims_step_by_distance_with_no_percentage() -> None:
    # Made up: 400 m at CSS + 4 to + 8 s/100 m against a CSS of 100, 104 to 108.
    shown = _session_step(
        PlannedStep(
            kind="work",
            seconds=424,
            anchor="css",
            range=(4.0, 8.0),
            power_equivalent=None,
            resolved=(104, 108),
            metres=400,
        )
    )

    assert (shown.anchor, shown.target, shown.percent, shown.metres) == (
        "css",
        (104, 108),
        None,
        400,
    )


def test_the_page_of_a_session_shows_a_rides_step() -> None:
    # Made up: 0.56-0.75 of an FTP of 250 W, 140 to 188 W; 56% to 75%.
    shown = _session_step(
        PlannedStep(
            kind="work",
            seconds=600,
            anchor="ftp",
            range=(0.56, 0.75),
            power_equivalent=None,
            resolved=(140, 188),
        )
    )

    assert (shown.anchor, shown.target, shown.percent, shown.metres) == (
        "ftp",
        (140, 188),
        (56, 75),
        None,
    )


# --- the sports of the profile (step 10 of stage 3) ----------------------------------------
#
# The reference triathlete of `tests.planner.reference`, made up: the bike's FTP
# of 250 W and LTHR of 160, a threshold pace of 270 s/km and a CSS of 105 s/100 m,
# all from 1 December, the triathlete's template, limits and preferences.

# The fixed sentences of why a session is in its week, by sport, as the athlete reads them.
REASON_SENTENCES = {
    ("bike", "key"): "One of the week's key sessions.",
    ("bike", "long"): "The week's long ride.",
    ("bike", "fill"): "Easy riding that brings the week to its load.",
    ("run", "key"): "One of the week's key sessions.",
    ("run", "long"): "The week's long run.",
    ("run", "fill"): "Easy running that brings the week to its load.",
    ("swim", "key"): "One of the week's key sessions.",
    ("swim", "long"): "The week's long swim.",
    ("swim", "fill"): "Easy swimming that brings the week to its load.",
}

# What limited a week of several sports, said of easy training.
LIMITED_BY_OF_SEVERAL = {
    "target": "More easy training would take the week over its target load.",
    "hours": "More easy training would take the week over your weekly hours.",
    "windows": "No more easy training fits in your availability windows.",
    "distribution": (
        "More easy training would break the methodology's shares of time in each zone."
    ),
    "ramp": "More easy training would raise fitness faster than the methodology allows.",
}


def a_ready_triathlete(
    session: Session,
    sports: tuple[str, ...] = ("bike", "run", "swim"),
    *,
    methodology_id: str = POLARIZED,
) -> Athlete:
    athlete = an_athlete(session)
    athlete.sports = list(sports)
    a_threshold(session, athlete.id, "ftp", 250.0, THRESHOLDS_FROM)
    a_threshold(session, athlete.id, "lthr", 160.0, THRESHOLDS_FROM)
    a_threshold(session, athlete.id, "threshold_pace", 270.0, THRESHOLDS_FROM, sport="run")
    a_threshold(session, athlete.id, "css", 105.0, THRESHOLDS_FROM, sport="swim")
    the_template(session, athlete, reference.TRIATHLON_TEMPLATE)
    preferences = reference.TRIATHLON_PREFERENCES
    session.add(
        PlanningSetting(
            athlete_id=athlete.id,
            max_sessions_per_day=reference.TRIATHLON_LIMITS.max_sessions_per_day,
            weekly_minutes_max=reference.TRIATHLON_LIMITS.weekly_minutes_max,
            long_ride_day=preferences.long_ride_day,
            rest_day=preferences.rest_day,
            easy_rides=preferences.easy_rides,
            long_run_day=preferences.long_run_day,
            methodology_id=methodology_id,
        )
    )
    synced(session, athlete.id, datetime(2027, 1, 13, 10, 0, tzinfo=UTC))
    return athlete


def a_day_of_the_sports(
    session: Session, athlete: Athlete, day: date, loads: dict[str, tuple[float, float]]
) -> None:
    """A day of each sport's series, `loads` holding its load and fitness, and the same day
    of the series of all sports, their sums, as the stored series holds it."""
    every = (
        "all",
        math.fsum(load for load, _ in loads.values()),
        math.fsum(f for _, f in loads.values()),
    )
    for sport, load, fitness in [(sport, *one) for sport, one in loads.items()] + [every]:
        session.add(
            DailyLoad(
                athlete_id=athlete.id,
                local_date=day,
                sport=sport,
                load=load,
                fitness_load=load,
                fitness=fitness,
                fatigue=0.0,
                form=fitness,
            )
        )
    session.flush()


@pytest.fixture
def triathlete(engine: Engine) -> uuid.UUID:
    """The ready triathlete with a series of the three sports to today, as the reference
    triathlete's: 450 a week over the weeks before the 18th (250 of the bike, 130 of the
    run, 70 of the swim) and a fitness of 35 + 17 + 8 = 60 today (all made up)."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_triathlete(session)
        for monday in (date(2026, 12, 21), date(2026, 12, 28), date(2027, 1, 4)):
            a_day_of_the_sports(
                session, athlete, monday + timedelta(days=1), {"bike": (250.0, 30.0)}
            )
            a_day_of_the_sports(
                session, athlete, monday + timedelta(days=2), {"run": (130.0, 15.0)}
            )
            a_day_of_the_sports(session, athlete, monday + timedelta(days=3), {"swim": (70.0, 7.0)})
        a_day_of_the_sports(session, athlete, date(2027, 1, 12), {"bike": (250.0, 34.0)})
        a_day_of_the_sports(
            session,
            athlete,
            TODAY,
            {"bike": (0.0, 35.0), "run": (130.0, 17.0), "swim": (0.0, 8.0)},
        )
        return athlete.id


def stored_rows(engine: Engine, athlete_id: uuid.UUID) -> list[PlannedSessionRow]:
    """The stored sessions of the week of the 18th, by day and start, from `store`."""
    with Session(engine) as session:
        (week,) = generated_weeks(session, athlete_id, MONDAY, MONDAY)
        session.expunge_all()
        return list(week.rows)


def flat(steps: list[Any]) -> list[Any]:
    """Stored steps or steps of a page, each repeat's steps once."""
    return [
        one
        for item in steps
        for one in (item["steps"] if "repeat" in item or "count" in item else [item])
    ]


def test_a_triathletes_plan_was_made_from_every_threshold_of_its_sports(
    api: TestClient, triathlete: uuid.UUID
) -> None:
    made_from = generate(api)["plan"]["made_from"]

    assert {key: made_from[key] for key in ("ftp", "lthr", "threshold_pace", "css")} == {
        "ftp": 250.0,
        "lthr": 160.0,
        "threshold_pace": 270.0,
        "css": 105.0,
    }
    assert made_from["thresholds_changed"] is False


def test_a_plan_without_the_bike_has_no_ftp(api: TestClient, engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = a_ready_triathlete(session, sports=("run", "swim")).id

    made_from = generate(api)["plan"]["made_from"]

    assert (made_from["ftp"], made_from["lthr"]) == (None, None)
    assert (made_from["threshold_pace"], made_from["css"]) == (270.0, 105.0)
    # The bike's FTP is not among what the plan is made with: a new one changes nothing.
    with Session(engine) as session, session.begin():
        a_threshold(session, athlete_id, "ftp", 260.0, TODAY)
    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is False
    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")
    assert [one["sport"] for one in week["by_sport"]] == ["run", "swim"]


@pytest.mark.parametrize(
    ("kind", "sport", "value"),
    [("threshold_pace", "run", 265.0), ("css", "swim", 102.5)],
)
def test_a_new_pace_for_a_day_of_the_week_changes_a_triathletes_thresholds(
    api: TestClient, engine: Engine, triathlete: uuid.UUID, kind: str, sport: str, value: float
) -> None:
    generate(api)
    with Session(engine) as session, session.begin():
        # Written by hand from the week's Wednesday: the application stores no value
        # from a day to come.
        a_threshold(session, triathlete, kind, value, date(2027, 1, 20), sport=sport)

    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is True


def test_the_same_paces_again_and_the_runs_heart_rate_leave_the_thresholds_unchanged(
    api: TestClient, engine: Engine, triathlete: uuid.UUID
) -> None:
    # On the Polarized file, which has no heart rate ceiling, the plan does not read
    # the run's LTHR, so a new one changes nothing; a plan of a file with a run's
    # ceiling does (`test_a_runs_lthr_changes_the_thresholds_of_a_plan_that_read_it`).
    generate(api)
    with Session(engine) as session, session.begin():
        a_threshold(session, triathlete, "threshold_pace", 270.0, TODAY, sport="run")
        a_threshold(session, triathlete, "css", 105.0, TODAY, sport="swim")
        a_threshold(session, triathlete, "lthr", 170.0, TODAY, sport="run")
        # From the Monday after the plan's week: no day of it.
        a_threshold(session, triathlete, "css", 99.0, NEXT_MONDAY, sport="swim")

    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is False


def test_the_swims_heart_rates_leave_a_triathletes_thresholds_unchanged(
    api: TestClient, engine: Engine, triathlete: uuid.UUID
) -> None:
    made_from = generate(api)["plan"]["made_from"]
    with Session(engine) as session, session.begin():
        # The swim's LTHR and maximum heart rate, which the plan does not read.
        a_threshold(session, triathlete, "lthr", 150.0, TODAY, sport="swim")
        a_threshold(session, triathlete, "max_hr", 180.0, TODAY, sport="swim")

    assert the_plan(api)["plan"]["made_from"] == made_from
    assert made_from["thresholds_changed"] is False


def test_a_triathletes_week_says_its_sentences_by_sport_and_adds_up_each_sport(
    api: TestClient, engine: Engine, triathlete: uuid.UUID
) -> None:
    generate(api)
    rows = stored_rows(engine, triathlete)

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert {one["sport"] for one in week["sessions"]} == {"bike", "run", "swim"}
    for one in week["sessions"]:
        assert one["reason"]["sentence"] == REASON_SENTENCES[(one["sport"], one["reason"]["case"])]
    assert week["limited_by"]["sentence"] == LIMITED_BY_OF_SEVERAL[week["limited_by"]["case"]]
    total = sum(row.seconds for row in rows)
    assert total > 0
    assert week["seconds"] == total
    assert week["by_sport"] == [
        {
            "sport": sport,
            "seconds": sum(row.seconds for row in rows if row.sport == sport),
            "load": math.fsum(row.planned_load for row in rows if row.sport == sport),
            "share": sum(row.seconds for row in rows if row.sport == sport) / total,
        }
        for sport in ("bike", "run", "swim")
    ]
    # The Calendar lists the same sessions in the same words.
    calendar = api.get("/api/v1/calendar", params={"from": "2027-01-18", "to": "2027-01-24"})
    assert calendar.status_code == 200, calendar.text
    on_the_calendar = [one for day in calendar.json()["weeks"][0]["days"] for one in day["planned"]]
    assert on_the_calendar == week["sessions"]


def test_the_page_of_a_triathletes_run_has_its_paces_and_percentages(
    api: TestClient, engine: Engine, triathlete: uuid.UUID
) -> None:
    generate(api)
    run = next(row for row in stored_rows(engine, triathlete) if row.sport == "run")

    answer = a_planned_session(api, str(run.id))

    assert answer["reason"]["sentence"] == REASON_SENTENCES[("run", run.reason)]
    assert answer["snapshot"] == {
        "ftp": 250.0,
        "lthr": 160.0,
        "threshold_pace": 270.0,
        "css": 105.0,
        # Polarized has no heart rate ceiling: its plan reads no run's LTHR.
        "run_lthr": None,
    }
    shown, stored = flat(answer["steps"]), flat(run.steps)
    assert len(shown) == len(stored) > 0
    for one, its in zip(shown, stored, strict=True):
        assert one["anchor"] == its["anchor"] == "threshold_pace"
        # Seconds per kilometre as stored, the faster end first.
        assert one["target"] == its["resolved"]
        assert one["target"][0] <= one["target"][1]
        # Whole percentages of the threshold speed, a half going up.
        assert one["percent"] == [math.floor(end * 100 + 0.5) for end in its["fraction"]]
        assert one["metres"] is None


def test_the_page_of_a_triathletes_swim_has_its_css_targets_and_distances(
    api: TestClient, engine: Engine, triathlete: uuid.UUID
) -> None:
    generate(api)
    swims = [row for row in stored_rows(engine, triathlete) if row.sport == "swim"]
    assert swims

    for swim in swims:
        answer = a_planned_session(api, str(swim.id))
        assert answer["reason"]["sentence"] == REASON_SENTENCES[("swim", swim.reason)]
        shown, stored = flat(answer["steps"]), flat(swim.steps)
        assert len(shown) == len(stored) > 0
        for one, its in zip(shown, stored, strict=True):
            assert one["anchor"] == its["anchor"] == "css"
            assert one["target"] == its["resolved"]
            assert one["target"][0] <= one["target"][1]
            # An offset has no percentage.
            assert one["percent"] is None
            assert one["metres"] == its.get("metres")


def test_the_page_of_a_swim_by_distance_has_its_metres_and_no_percentage(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    # Made up, against a CSS of 105 s/100 m: a warm-up of 400 m at CSS + 8 to + 14,
    # 113 to 119 s/100 m, at the middle 116 s/100 m: 400 x 116 / 100 = 464 s; then
    # 600 s at CSS - 2 to + 0, 103 to 105 s/100 m. 464 + 600 = 1,064 s.
    swim = Made(
        date(2027, 1, 21),
        time(7, 0),
        "Easy swim",
        25.0,
        PlannedStep(
            kind="warmup",
            seconds=464,
            anchor="css",
            range=(8.0, 14.0),
            power_equivalent=None,
            resolved=(113, 119),
            metres=400,
        ),
        PlannedStep(
            kind="work",
            seconds=600,
            anchor="css",
            range=(-2.0, 0.0),
            power_equivalent=None,
            resolved=(103, 105),
        ),
        environment="pool",
        level=None,
        snapshot=Snapshot(ftp=None, lthr=None, css=105.0),
        sport="swim",
    )
    (one,) = store_plan(engine, athlete_id, MONDAY, [swim], made_at=NOW)

    answer = a_planned_session(api, str(one))

    assert (answer["sport"], answer["environment"], answer["seconds"]) == ("swim", "pool", 1_064)
    assert answer["reason"] == {
        "case": "fill",
        "sentence": "Easy swimming that brings the week to its load.",
    }
    assert answer["snapshot"] == {
        "ftp": None,
        "lthr": None,
        "threshold_pace": None,
        "css": 105.0,
        "run_lthr": None,
    }
    assert answer["steps"] == [
        {
            "kind": "warmup",
            "seconds": 464,
            "anchor": "css",
            "target": [113, 119],
            "percent": None,
            "metres": 400,
            "hr_ceiling": None,
        },
        {
            "kind": "work",
            "seconds": 600,
            "anchor": "css",
            "target": [103, 105],
            "percent": None,
            "metres": None,
            "hr_ceiling": None,
        },
    ]
    assert answer["text"] is not None


# --- bricks (the brick step of stage 3) ------------------------------------------------------

# Sunday 24 January 2027: a ride from 07:00 for 5,400 s, then a run from 08:30, the
# second leg; the run's step at 0.75-0.85 of threshold speed against 4:30 per km:
# 270 / 0.85 = 317.6, 318 s; 270 / 0.75 = 360 s, the faster end first.
RIDE_LEG = Made(
    SUNDAY,
    time(7, 0),
    "Endurance outdoors",
    90.0,
    lthr_step("work", 5_400, (0.69, 0.83), (110, 133)),
    reason="long",
    environment="outdoor",
    level=None,
    brick=1,
)
RUN_LEG = Made(
    SUNDAY,
    time(8, 30),
    "Endurance run outdoors",
    20.0,
    PlannedStep(
        kind="work",
        seconds=1_200,
        anchor="threshold_pace",
        range=(0.75, 0.85),
        power_equivalent=None,
        resolved=(318, 360),
    ),
    environment="outdoor",
    level=None,
    snapshot=Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0),
    sport="run",
    brick=2,
)
# The plan's copy asks a brick on the rest day (not looked at), on Wednesday (left
# out: no leg that day) and on Sunday (held).
WITH_BRICKS = {
    "sports": ["bike", "run"],
    "preferences": {
        "long_ride_day": "sun",
        "rest_day": "mon",
        "easy_rides": "outdoor",
        "long_run_day": None,
        "bricks": [["mon", "bike_run"], ["wed", "bike_run"], ["sun", "bike_run"]],
    },
}
LEFT_OUT_SENTENCE = (
    "This brick was left out: no window of its day allows all its sports with room for them,"
    " a key session took the day, or the week had no room for it."
)


def test_a_weeks_legs_say_their_brick_and_a_brick_it_does_not_hold_is_left_out(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [INTERVALS, RIDE_LEG, RUN_LEG],
        made_at=NOW,
        parameters=WITH_BRICKS,
    )

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert [one["brick"] for one in week["sessions"]] == [
        None,
        {"kind": "bike_run", "leg": 1, "legs": 2},
        {"kind": "bike_run", "leg": 2, "legs": 2},
    ]
    assert week["left_out"] == [
        {"day": "2027-01-20", "kind": "bike_run", "sentence": LEFT_OUT_SENTENCE}
    ]


def test_a_brick_the_week_was_not_asked_to_hold_is_not_left_out(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    # The same plan, whose copy says the week was asked for no brick (the week
    # brief, stage 3: with no brief, the bricks come every second week).
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [INTERVALS],
        made_at=NOW,
        parameters={**WITH_BRICKS, "bricks_asked": []},
    )

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert week["left_out"] == []


def test_a_brick_the_week_was_asked_to_hold_and_does_not_is_left_out(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [INTERVALS, RIDE_LEG, RUN_LEG],
        made_at=NOW,
        parameters={**WITH_BRICKS, "bricks_asked": [["wed", "bike_run"], ["sun", "bike_run"]]},
    )

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert week["left_out"] == [
        {"day": "2027-01-20", "kind": "bike_run", "sentence": LEFT_OUT_SENTENCE}
    ]


LEFT_OUT_FOR_AN_EVENT = (
    "This brick was left out: its day is an event's day or one of the lighter days before"
    " a B event."
)


@pytest.mark.parametrize(
    "events",
    [
        # A C event on Wednesday 20 January.
        [["2027-01-20", "C", 0]],
        # A B event on Friday 22 January, whose two lighter days before are 20 and 21.
        [["2027-01-22", "B", 2]],
    ],
)
def test_a_brick_left_out_on_an_events_day_or_a_lighter_day_says_so(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID, events: list[list[Any]]
) -> None:
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [INTERVALS, RIDE_LEG, RUN_LEG],
        made_at=NOW,
        parameters={**WITH_BRICKS, "events": events},
    )

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert week["left_out"] == [
        {"day": "2027-01-20", "kind": "bike_run", "sentence": LEFT_OUT_FOR_AN_EVENT}
    ]


def test_a_brick_left_out_on_the_day_of_the_plans_own_a_event_says_so(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [INTERVALS, RIDE_LEG, RUN_LEG],
        made_at=NOW,
        parameters={**WITH_BRICKS, "event": {"name": EVENT_NAME, "day": "2027-01-20"}},
    )

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert week["left_out"] == [
        {"day": "2027-01-20", "kind": "bike_run", "sentence": LEFT_OUT_FOR_AN_EVENT}
    ]


def test_a_week_of_a_plan_that_reads_no_brick_leaves_none_out(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    store_plan(engine, athlete_id, MONDAY, [INTERVALS], made_at=NOW)

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert week["left_out"] == []
    assert week["sessions"][0]["brick"] is None


def test_the_page_of_a_leg_says_its_brick_from_the_other_legs_of_its_day(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    intervals, ride, run = store_plan(
        engine,
        athlete_id,
        MONDAY,
        [INTERVALS, RIDE_LEG, RUN_LEG],
        made_at=NOW,
        parameters=WITH_BRICKS,
    )

    assert a_planned_session(api, str(ride))["brick"] == {"kind": "bike_run", "leg": 1, "legs": 2}
    assert a_planned_session(api, str(run))["brick"] == {"kind": "bike_run", "leg": 2, "legs": 2}
    assert a_planned_session(api, str(intervals))["brick"] is None


def test_a_day_whose_legs_make_no_kind_answers_no_brick(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    # A run and then a ride is no kind of brick; Generate stores no such day, and
    # the routes answer null rather than fail.
    run_first = Made(
        SUNDAY,
        time(6, 0),
        "Endurance run outdoors",
        20.0,
        *RUN_LEG.steps,
        environment="outdoor",
        level=None,
        snapshot=RUN_LEG.snapshot,
        sport="run",
        brick=1,
    )
    ride_second = Made(
        SUNDAY,
        time(6, 20),
        "Endurance outdoors",
        90.0,
        *RIDE_LEG.steps,
        reason="long",
        environment="outdoor",
        level=None,
        brick=2,
    )
    run, ride = store_plan(
        engine, athlete_id, MONDAY, [run_first, ride_second], made_at=NOW, parameters=WITH_BRICKS
    )

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert [one["brick"] for one in week["sessions"]] == [None, None]
    assert a_planned_session(api, str(run))["brick"] is None
    assert a_planned_session(api, str(ride))["brick"] is None


# --- sessions edited (step 11 of stage 3) ----------------------------------------------------
#
# Nothing writes `origin`, `locked` or `status` but their defaults yet: these
# tests set them on the rows directly (`edited`), as the commands will.

# Thursday 21 January at 06:00, an easy ride of 2,700 s at 0.56-0.75 of FTP:
# 0.56 x 250 = 140 W, 0.75 x 250 = 187.5, 188 W.
EASY = Made(
    date(2027, 1, 21),
    time(6, 0),
    "Easy ride",
    30.5,
    ftp_step("work", 2_700, (0.56, 0.75), (140, 188)),
    reason="fill",
    level=None,
)


def test_a_week_lists_a_skipped_session_marked_adds_up_only_what_stands_and_hides_a_deleted_one(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    intervals, easy, outdoors = store_plan(
        engine, athlete_id, MONDAY, [INTERVALS, EASY, OUTDOORS], made_at=NOW
    )
    edited(engine, outdoors, status="skipped", origin="manual", locked=True)
    edited(engine, easy, status="deleted", origin="manual")

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    # Only the intervals stand: 3,300 s and a load of 70.0, all of it the bike's.
    assert (week["seconds"], week["load"]) == (3_300, 70.0)
    assert week["by_sport"] == [{"sport": "bike", "seconds": 3_300, "load": 70.0, "share": 1.0}]
    assert [
        (one["id"], one["origin"], one["locked"], one["skipped"]) for one in week["sessions"]
    ] == [(str(intervals), "engine", False, False), (str(outdoors), "manual", True, True)]


def test_an_edited_week_leaves_no_brick_out(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    intervals, _, _ = store_plan(
        engine,
        athlete_id,
        MONDAY,
        [INTERVALS, RIDE_LEG, RUN_LEG],
        made_at=NOW,
        parameters=WITH_BRICKS,
    )
    # Unedited, the week leaves Wednesday's brick out
    # (`test_a_weeks_legs_say_their_brick_and_a_brick_it_does_not_hold_is_left_out`).
    edited(engine, intervals, origin="manual", locked=True)

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert week["left_out"] == []


@pytest.mark.parametrize("status", ["skipped", "deleted"])
def test_a_week_with_a_session_not_planned_leaves_no_brick_out(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID, status: str
) -> None:
    intervals, _, _ = store_plan(
        engine,
        athlete_id,
        MONDAY,
        [INTERVALS, RIDE_LEG, RUN_LEG],
        made_at=NOW,
        parameters=WITH_BRICKS,
    )
    edited(engine, intervals, status=status)

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert week["left_out"] == []


def test_a_deleted_session_is_not_found_and_a_skipped_one_is_answered(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    intervals, outdoors = store_plan(engine, athlete_id, MONDAY, [INTERVALS, OUTDOORS], made_at=NOW)
    edited(engine, intervals, status="deleted", origin="manual")
    edited(engine, outdoors, status="skipped", origin="manual", locked=True)

    not_found(api, str(intervals))
    answer = a_planned_session(api, str(outdoors))
    assert (answer["origin"], answer["locked"], answer["skipped"]) == ("manual", True, True)
    assert answer["title"] == "Endurance outdoors"


def test_a_skipped_leg_is_still_a_leg_of_its_brick(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    ride, run = store_plan(
        engine, athlete_id, MONDAY, [RIDE_LEG, RUN_LEG], made_at=NOW, parameters=WITH_BRICKS
    )
    edited(engine, ride, status="skipped")

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert [one["brick"] for one in week["sessions"]] == [
        {"kind": "bike_run", "leg": 1, "legs": 2},
        {"kind": "bike_run", "leg": 2, "legs": 2},
    ]
    assert a_planned_session(api, str(run))["brick"] == {"kind": "bike_run", "leg": 2, "legs": 2}


@pytest.mark.parametrize(
    ("deleted", "left"),
    [
        # The run deleted: the ride is a single leg, 1 of 1, which is no kind.
        ("run", "ride"),
        # The ride deleted: the run is leg 2 with no leg 1, a gap in the places.
        ("ride", "run"),
    ],
)
def test_a_leg_left_alone_by_a_deletion_answers_no_brick(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID, deleted: str, left: str
) -> None:
    ride, run = store_plan(
        engine, athlete_id, MONDAY, [RIDE_LEG, RUN_LEG], made_at=NOW, parameters=WITH_BRICKS
    )
    ids = {"ride": ride, "run": run}
    edited(engine, ids[deleted], status="deleted", origin="manual")

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert [one["brick"] for one in week["sessions"]] == [None]
    assert a_planned_session(api, str(ids[left]))["brick"] is None


def test_two_legs_with_one_place_answer_no_brick(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    ride, run = store_plan(
        engine, athlete_id, MONDAY, [RIDE_LEG, RUN_LEG], made_at=NOW, parameters=WITH_BRICKS
    )
    # As an edit could leave them: both legs in place 1.
    edited(engine, run, brick_leg=1, origin="manual")

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert [one["brick"] for one in week["sessions"]] == [None, None]
    assert a_planned_session(api, str(ride))["brick"] is None
    assert a_planned_session(api, str(run))["brick"] is None


# --- what a session takes (step F1) -----------------------------------------------------------


def easy_ride(seconds: int) -> Made:
    return Made(
        date(2027, 1, 23),
        time(8, 0),
        "Endurance outdoors",
        120.0,
        lthr_step("work", seconds, (0.69, 0.83), (110, 133)),
        reason="long",
        environment="outdoor",
        level=None,
    )


def test_the_page_says_what_a_session_read_alone_takes(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    # An easy ride of 40 minutes; one of 3 hours, easy: 3 x 60 = 180 g and 3 x 90 = 270 g,
    # above 60 g an hour at its high end; and the key ride of 55 minutes.
    short, long, key = store_plan(
        engine,
        athlete_id,
        MONDAY,
        [easy_ride(2_400), easy_ride(10_800), INTERVALS],
        made_at=NOW,
    )

    assert a_planned_session(api, str(short))["fuel"] == fuel_said("none")
    assert a_planned_session(api, str(key))["fuel"] == fuel_said("optional")
    in_all = fuel_said(
        "range",
        low_g_per_hour=60,
        high_g_per_hour=90,
        low_g=180,
        high_g=270,
        lower_end_enough=True,
        mix_above_g_per_hour=60,
    )
    assert a_planned_session(api, str(long))["fuel"] == in_all

    # A skipped session is still answered.
    edited(engine, long, status="skipped")
    assert a_planned_session(api, str(long))["fuel"] == in_all


def test_the_page_of_a_long_key_ride_says_what_some_take_with_practice(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    # A key ride of 3 hours: 3 x 60 = 180 g and 3 x 90 = 270 g, and beside the range the 120.
    ride = Made(
        date(2027, 1, 23),
        time(8, 0),
        "Long intervals",
        150.0,
        lthr_step("work", 10_800, (0.95, 1.00), (152, 160)),
        reason="key",
        category="moderate",
        environment="outdoor",
    )
    (one,) = store_plan(engine, athlete_id, MONDAY, [ride], made_at=NOW)

    assert a_planned_session(api, str(one))["fuel"] == fuel_said(
        "range",
        low_g_per_hour=60,
        high_g_per_hour=90,
        low_g=180,
        high_g=270,
        mix_above_g_per_hour=60,
        practised_up_to_g_per_hour=120,
    )


def test_the_page_of_a_swim_says_it_has_no_target_in_the_water(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    swim = Made(
        date(2027, 1, 21),
        time(7, 0),
        "Easy swim",
        25.0,
        PlannedStep(
            kind="work",
            seconds=5_400,
            anchor="css",
            range=(8.0, 14.0),
            power_equivalent=None,
            resolved=(113, 119),
        ),
        environment="pool",
        level=None,
        snapshot=Snapshot(ftp=None, lthr=None, css=105.0),
        sport="swim",
    )
    (one,) = store_plan(engine, athlete_id, MONDAY, [swim], made_at=NOW)

    assert a_planned_session(api, str(one))["fuel"] == fuel_said("not_in_water")


def test_the_page_of_a_leg_says_its_bricks_range_over_its_own_time(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    # 5,400 + 1,200 = 6,600 s, 1 h 50 min: 30 to 60 g an hour. The ride's hour and a half
    # is 45 and 90 g, the run's 20 minutes 10 and 20 g; both legs are easy.
    ride, run = store_plan(
        engine, athlete_id, MONDAY, [RIDE_LEG, RUN_LEG], made_at=NOW, parameters=WITH_BRICKS
    )
    the_range = {
        "low_g_per_hour": 30,
        "high_g_per_hour": 60,
        "lower_end_enough": True,
    }

    assert a_planned_session(api, str(ride))["fuel"] == fuel_said(
        "range", **the_range, low_g=45, high_g=90, by_brick=True
    )
    assert a_planned_session(api, str(run))["fuel"] == fuel_said(
        "range", **the_range, low_g=10, high_g=20, by_brick=True
    )

    # Left alone by a deletion the run is no brick's leg: 20 easy minutes take none.
    edited(engine, ride, status="deleted", origin="manual")
    assert a_planned_session(api, str(run))["fuel"] == fuel_said("none")


# --- the week brief (stage 3) ----------------------------------------------------------------
#
# The triathlete of `triathlete` with a brick day on Saturday, a ride then a run, as
# the reference triathlete with a brick: Polarized, the week of the 18th generated on
# Wednesday the 13th, with no week before it.

BRIEF = "/api/v1/plan/brief"
# The fixed sentences of a brief refused by its shape.
DAY_WITHOUT_SPORT = "A day of the brief names at least one sport"
NOT_A_BRIEF = "That is not a brief a week can take"
WHY_TOO_LONG = "The reason given is too long"
WHY = "A made-up reason"


def brick_days(engine: Engine, athlete_id: uuid.UUID, bricks: dict[str, str]) -> None:
    with Session(engine) as session, session.begin():
        setting = session.scalars(
            select(PlanningSetting).where(PlanningSetting.athlete_id == athlete_id)
        ).one()
        setting.bricks = bricks


@pytest.fixture
def brick_triathlete(engine: Engine, triathlete: uuid.UUID) -> uuid.UUID:
    brick_days(engine, triathlete, {"sat": "bike_run"})
    return triathlete


def options(api: TestClient, week_start: date = MONDAY) -> dict[str, Any]:
    response = api.get(BRIEF, params={"week_start": week_start.isoformat()})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def options_refused(api: TestClient, week_start: date = MONDAY) -> str:
    response = api.get(BRIEF, params={"week_start": week_start.isoformat()})
    assert response.status_code == 409, response.text
    detail: str = response.json()["detail"]
    return detail


def with_brief(
    api: TestClient, brief: dict[str, Any] | None, *, week_start: date = MONDAY, **more: Any
) -> Any:
    """A Generate of the week from `week_start` sent with `brief`; its response."""
    return api.post(GENERATE, json={**sent(week_start, None), "brief": brief, **more})


def generated_with(api: TestClient, brief: dict[str, Any], week_start: date = MONDAY) -> Any:
    response = with_brief(api, brief, week_start=week_start)
    assert response.status_code == 200, response.text
    return response.json()


def brief_refused(api: TestClient, brief: Any, status: int = 422) -> Any:
    response = with_brief(api, brief)
    assert response.status_code == status, response.text
    return response.json()["detail"]


def stored_copy(engine: Engine, monday: date = MONDAY) -> dict[str, Any]:
    with Session(engine) as session:
        plan = session.get_one(Plan, uuid.UUID(the_plan_id(engine, monday)))
        copy: dict[str, Any] = plan.parameters
        return copy


def the_week(api: TestClient, monday: date = MONDAY) -> dict[str, Any]:
    (week,) = weeks_of(api, monday.isoformat(), monday.isoformat())
    return week


def reading_now(engine: Engine, athlete_id: uuid.UUID, now: datetime = NOW) -> Any:
    """The planner's reading of the week Generate makes now, written nowhere."""
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        inputs = what_generate_reads(
            session, athlete, reference_installed(), shipped_threshold_tests(), now
        ).inputs
    assert inputs is not None
    return brief_reading(inputs)


def reference_installed() -> Installed:
    return Installed([reference.polarized()])


def a_week_later(engine: Engine, clock: Clock, athlete_id: uuid.UUID) -> None:
    """Wednesday the 20th, after a sync that day: Generate makes the week of the 25th."""
    clock.now = NOW + timedelta(days=7)
    with Session(engine) as session, session.begin():
        synced(session, athlete_id, clock.now)


# The planned days of the triathlete's week of the 18th, with the sports their
# windows allow: Monday, her rest day, has none; every other day a window that
# names no sport, which allows all three.
TRIATHLON_DAYS = [
    {
        "day": day,
        "date": f"2027-01-{18 + at}",
        "allowed": [] if day == "mon" else ["bike", "run", "swim"],
    }
    for at, day in enumerate(WEEKDAYS)
]


def test_what_a_brief_of_a_triathletes_week_may_hold(
    api: TestClient, engine: Engine, brick_triathlete: uuid.UUID
) -> None:
    reading = reading_now(engine, brick_triathlete)
    built = reading.built

    answer = options(api)

    # The figures of the week built and the most a brief may ask are the planner's
    # (`tests.planner.test_plan` works them out by hand on a made-up file).
    assert answer["load"]["most"] == reading.first.most
    assert answer["keys"]["methodology"] == [
        {"template": one.template_id, "level": one.level} for one in built.week.sessions if one.key
    ]
    run_long = [one.seconds for one in built.week.sessions if one.reason == "long"]
    # Her easy rides: no brick in the first week (none with no generated week before).
    rides = [one.seconds for one in built.week.sessions if one.sport == "bike" and not one.key]
    assert answer == {
        "week_start": "2027-01-18",
        "week_end": "2027-01-24",
        # No event: the base, and its first week a build week.
        "phase": "base",
        "kind": "build",
        "planned_days": 7,
        "sports": ["bike", "run", "swim"],
        "refused": None,
        "load": {
            # The progression on the reference load of 450: 450 x 1.06 = 477.
            "methodology": 477.0,
            "set_by": "progression",
            "most": reading.first.most,
            # A load the athlete types above it is taken as typed and warned (decided by
            # the athlete on 2026-12-11).
            "above_most": "warned",
        },
        "split": {
            "step": 5,
            "least": 10,
            # The shares of `fill.SHARES` for the three sports: they add up to 1.
            "methodology": [
                {"sport": "bike", "share": 0.5},
                {"sport": "run", "share": 0.3},
                {"sport": "swim", "share": 0.2},
            ],
            # 10 each, and the 70 left five at a time to the furthest behind.
            "suggested": [
                {"sport": "bike", "percent": 50},
                {"sport": "run", "percent": 30},
                {"sport": "swim", "percent": 20},
            ],
            # No split of her own: the default's.
            "source": "default",
        },
        "bricks": [
            {
                "day": "sat",
                "date": "2027-01-23",
                # Saturday is the long ride's day: a brick with no ride is refused there.
                "kinds": ["bike_run", "swim_bike", "swim_bike_run"],
                "preferred": "bike_run",
                # No generated week before this one: no brick (decided by the athlete
                # on 2026-12-08).
                "methodology": None,
            }
        ],
        "days": TRIATHLON_DAYS,
        "keys": {
            # One to two a week, at most two rides, one run and one swim.
            "least": 1,
            "most": 2,
            "per_sport": [
                {"sport": "bike", "most": 2},
                {"sport": "run", "most": 1},
                {"sport": "swim", "most": 1},
            ],
            # The file's key templates, all of planned sports; nothing planned before,
            # so each at its first level.
            "templates": [
                {
                    "id": "bike_short_intervals",
                    "name": "Short intervals",
                    "sport": "bike",
                    "long": False,
                    "levels": 5,
                    "level": 0,
                },
                {
                    "id": "bike_long_intervals",
                    "name": "Long intervals",
                    "sport": "bike",
                    "long": False,
                    "levels": 3,
                    "level": 0,
                },
                {
                    "id": "run_short_intervals",
                    "name": "Short run intervals",
                    "sport": "run",
                    "long": False,
                    "levels": 3,
                    "level": 0,
                },
                {
                    "id": "run_long_intervals",
                    "name": "Long run intervals",
                    "sport": "run",
                    "long": False,
                    "levels": 3,
                    "level": 0,
                },
                {
                    "id": "swim_short_intervals",
                    "name": "Short swim intervals",
                    "sport": "swim",
                    "long": False,
                    "levels": 4,
                    "level": 0,
                },
                {
                    "id": "swim_long_intervals",
                    "name": "Long swim intervals",
                    "sport": "swim",
                    "long": False,
                    "levels": 3,
                    "level": 0,
                },
            ],
            "methodology": answer["keys"]["methodology"],
        },
        "long": [
            # Easy rides from 45 minutes (indoors) to 5 hours (outdoors); the week
            # built holds one easy ride, not called long, which is the bike's first
            # slot and so what a brief's long ride sets.
            {
                "sport": "bike",
                "least": 2_700,
                "most": 18_000,
                "lengths": list(range(2_700, 18_001, 300)),
                "methodology": rides[0],
            },
            # Easy runs from 30 minutes to 2 hours 30 minutes.
            {
                "sport": "run",
                "least": 1_800,
                "most": 9_000,
                "lengths": list(range(1_800, 9_001, 300)),
                "methodology": run_long[0],
            },
        ],
    }
    # Of the week built: a key session or more, the long run its one long session, and
    # one easy ride, with no leg of a brick.
    assert answer["keys"]["methodology"]
    assert len(run_long) == 1
    assert len(rides) == 1
    assert all(one.brick is None for one in built.week.sessions)
    assert answer["load"]["most"] > 477.0


def test_the_bricks_a_week_holds_with_no_brief_are_said_after_a_week_without_one(
    api: TestClient, engine: Engine, clock: Clock, brick_triathlete: uuid.UUID
) -> None:
    generate(api)
    a_week_later(engine, clock, brick_triathlete)

    (brick,) = options(api, NEXT_MONDAY)["bricks"]

    # The week of the 18th held no leg: the week of the 25th holds Saturday's brick.
    assert brick == {
        "day": "sat",
        "date": "2027-01-30",
        "kinds": ["bike_run", "swim_bike", "swim_bike_run"],
        "preferred": "bike_run",
        "methodology": "bike_run",
    }


def test_a_brick_day_that_is_not_planned_or_of_no_kind_allowed(
    api: TestClient, engine: Engine, triathlete: uuid.UUID
) -> None:
    # Monday is her rest day, where no brick is allowed; Wednesday her long run's day,
    # where only a swim then a run is.
    brick_days(engine, triathlete, {"mon": "bike_run", "wed": "swim_run"})

    assert options(api)["bricks"] == [
        {
            "day": "mon",
            "date": "2027-01-18",
            "kinds": [],
            "preferred": "bike_run",
            "methodology": None,
        },
        {
            "day": "wed",
            "date": "2027-01-20",
            "kinds": ["swim_run"],
            "preferred": "swim_run",
            "methodology": None,
        },
    ]


def test_the_brief_is_refused_in_generates_order_with_its_sentences(
    api: TestClient, engine: Engine
) -> None:
    assert options_refused(api) == NO_ATHLETE
    with Session(engine) as session, session.begin():
        an_athlete(session)

    # A week Generate does not make now, before what is missing; then what is missing,
    # each as Generate says it.
    assert options_refused(api, NEXT_MONDAY) == refusal(api, week_start=NEXT_MONDAY)
    assert options_refused(api, NEXT_MONDAY) == NOT_THE_WEEK.removesuffix(".")
    assert options_refused(api) == refusal(api)
    assert options_refused(api) == (
        "The last sync with Intervals.icu is too old to plan from. Sync first."
        " A week cannot be planned without an FTP."
        " No window of the weekly template allows the bike."
        " No methodology is chosen"
    )


def a_b_or_c_event(
    engine: Engine,
    athlete_id: uuid.UUID,
    day: date,
    priority: str,
    *,
    light_days: int | None = None,
    name: str = "A made-up smaller race",
) -> uuid.UUID:
    """A made-up cycling event of `priority` on `day`, stored by hand."""
    with Session(engine) as session, session.begin():
        goal = Goal(
            athlete_id=athlete_id,
            type="event",
            name=name,
            discipline="cycling",
            sports=["bike"],
            event_date=day,
            distance_m=60_000,
            priority=priority,
            light_days=light_days,
            status="active",
        )
        session.add(goal)
        session.flush()
        return goal.id


def test_a_week_with_a_c_event_offers_one_key_session_fewer_at_the_most_and_least(
    api: TestClient, engine: Engine, triathlete: uuid.UUID
) -> None:
    plain = options(api)["keys"]
    a_b_or_c_event(engine, triathlete, date(2027, 1, 20), "C")

    found = options(api)["keys"]

    # One to two a week; the C event stands for one of them.
    assert (plain["least"], plain["most"]) == (1, 2)
    assert (found["least"], found["most"]) == (0, 1)
    assert found["per_sport"] == plain["per_sport"]


def test_a_week_whose_default_is_refused_still_answers_its_limits(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        # Every day of the week the athlete cannot train.
        for day in week_of(MONDAY).days:
            session.add(AvailabilityOverride(athlete_id=ready, local_date=day, windows=[]))

    answer = options(api)

    assert answer["refused"] == "No window of the week is long enough for a key session"
    assert answer["keys"]["methodology"] == []
    assert [one["methodology"] for one in answer["long"]] == [None]
    # The limits stand: every planned day with no sport allowed, the bike's long ride.
    assert answer["days"] == [
        {"day": day, "date": f"2027-01-{18 + at}", "allowed": []} for at, day in enumerate(WEEKDAYS)
    ]
    assert answer["sports"] == ["bike"]
    assert answer["split"]["suggested"] == [{"sport": "bike", "percent": 100}]
    assert [one["id"] for one in answer["keys"]["templates"]] == [
        "bike_short_intervals",
        "bike_long_intervals",
    ]


def test_the_brief_reading_writes_nothing_and_needs_a_login(
    anonymous: TestClient, engine: Engine, brick_triathlete: uuid.UUID
) -> None:
    assert anonymous.get(BRIEF, params={"week_start": "2027-01-18"}).status_code == 401
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    # The first request brings the accounts into their table (spec 5.6); here it has been.
    the_plan(anonymous)
    before = every_table(engine)

    response = anonymous.get(BRIEF, params={"week_start": "2027-01-18"})

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert anonymous.get(BRIEF).status_code == 422
    assert every_table(engine) == before


def options_read(engine: Engine, api: TestClient, athlete_id: uuid.UUID | None) -> dict[str, Any]:
    """What `read_brief_options` answers now, as JSON, in a session closed without a commit."""
    with Session(engine) as session:
        athlete = None if athlete_id is None else session.get_one(Athlete, athlete_id)
        found = read_brief_options(
            session,
            athlete,
            installed_of(api),
            api.app.state.threshold_tests,  # type: ignore[attr-defined]
            api.app.state.clock(),  # type: ignore[attr-defined]
        )
    answer: dict[str, Any] = found.model_dump(mode="json")
    return answer


def options_read_refused(engine: Engine, api: TestClient, athlete_id: uuid.UUID | None) -> str:
    with pytest.raises(Refused) as caught:
        options_read(engine, api, athlete_id)
    return caught.value.sentence


def test_the_read_behind_the_brief_answers_what_the_route_answers_for_the_next_week(
    api: TestClient, engine: Engine, clock: Clock, brick_triathlete: uuid.UUID
) -> None:
    # The first request brings the accounts into their table (spec 5.6); here it has been.
    the_plan(api)
    before = every_table(engine)
    next_week = date.fromisoformat(the_plan(api)["next"]["week_start"])
    assert next_week == MONDAY

    assert options_read(engine, api, brick_triathlete) == options(api, next_week)
    assert every_table(engine) == before

    # On Monday the 18th with that week generated, Generate makes the next week.
    generate(api)
    clock.now = MONDAY_NOW
    with Session(engine) as session, session.begin():
        synced(session, brick_triathlete, MONDAY_NOW)
    assert the_plan(api)["next"]["week_start"] == NEXT_MONDAY.isoformat()
    assert options_read(engine, api, brick_triathlete) == options(api, NEXT_MONDAY)


def test_the_read_behind_the_brief_refuses_as_the_route_does(
    api: TestClient, engine: Engine
) -> None:
    assert options_read_refused(engine, api, None) == NO_ATHLETE
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id

    # What is missing, each sentence as Generate says it, with its last full stop,
    # which only the route drops.
    sentence = options_read_refused(engine, api, athlete_id)
    assert sentence.removesuffix(".") == options_refused(api)
    assert sentence.endswith("No methodology is chosen.")


# --- the one function both Generate routes call (step C3 of the coach) ----------------------


def generated_by(
    api: TestClient, brief: WeekBrief | None, by: BriefBy, *, replace: bool = False
) -> dict[str, Any]:
    """`generate_week` called as a route calls it, for the week of the 18th; its answer as JSON."""
    state = api.app.state  # type: ignore[attr-defined]
    answer: dict[str, Any] = generate_week(
        state.engine,
        whose(state.engine),
        state.methodologies,
        state.threshold_tests,
        state.clock(),
        week_start=MONDAY,
        replace=replace,
        brief=brief,
        why=WHY,
        by=by,
    ).model_dump(mode="json")
    return answer


def test_generate_week_stores_who_filled_the_brief_and_answers_what_get_plan_answers(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    answer = generated_by(api, WeekBrief(load=200.0), "coach")

    assert answer == the_plan(api)
    assert (stored_copy(engine)["brief_by"], stored_copy(engine)["brief_why"]) == ("coach", WHY)
    assert the_week(api)["brief"]["by"] == "coach"


def test_generate_week_refuses_as_the_route_refuses(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    with pytest.raises(HTTPException) as no_brief:
        # A split of two sports for a plan of the bike alone.
        generated_by(api, WeekBrief(split={"bike": 50, "run": 50}), "coach")
    assert no_brief.value.status_code == 422
    assert no_brief.value.detail == brief_refused(api, {"split": {"bike": 50, "run": 50}})

    generated_by(api, WeekBrief(load=200.0), "coach")
    with pytest.raises(HTTPException) as planned:
        generated_by(api, WeekBrief(load=150.0), "coach")
    assert planned.value.status_code == 409
    assert planned.value.detail == ALREADY_PLANNED.removesuffix(".")
    assert counts(engine)["plan"] == 1


def test_generate_week_takes_the_coachs_load_above_the_most_and_the_week_warns(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    # Once refused with load_above_most; since step C4 of the coach (contract section 7,
    # closing R240) the coach's brief is taken above the most as the athlete's is.
    first = reading_now(engine, ready).first
    assert options(api)["load"]["above_most"] == "warned"
    typed = 1.1 * first.most

    answer = generated_by(api, WeekBrief(load=typed), "coach")

    assert (answer["plan"]["weeks"][0]["target_load"], stored_copy(engine)["brief_by"]) == (
        typed,
        "coach",
    )
    (planned,) = weeks_of(api, "2027-01-18", "2027-01-18")
    assert [(one["invariant"], one["case"], one["new"]) for one in planned["warnings"]] == [
        ("W-RAMP", "above_max", True)
    ]


def test_generate_week_refuses_the_coachs_load_in_a_week_of_no_planned_days(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, ready), MONDAY)
    assert options(api)["load"]["above_most"] == "refused"

    with pytest.raises(HTTPException) as refused:
        generated_by(api, WeekBrief(load=1.0), "coach")
    assert refused.value.status_code == 422
    assert refused.value.detail == "The load asked is more than this week may carry"
    assert counts(engine) == NOTHING


# --- Generate with a brief -------------------------------------------------------------------

# One brief a field, each what the triathlete's week of the 18th can take, and the
# brief as the generated week says it.
EACH_FIELD: list[tuple[dict[str, Any], dict[str, Any]]] = [
    ({"load": 400.0}, {"load": 400.0}),
    (
        {"split": {"swim": 15, "bike": 60, "run": 25}},
        {
            "split": [
                {"sport": "bike", "percent": 60},
                {"sport": "run", "percent": 25},
                {"sport": "swim", "percent": 15},
            ]
        },
    ),
    (
        {"bricks": [{"day": "sat", "kind": "bike_run"}]},
        {"bricks": [{"day": "sat", "kind": "bike_run"}]},
    ),
    ({"days": {"sun": ["run", "bike"]}}, {"days": [{"day": "sun", "sports": ["bike", "run"]}]}),
    (
        {"keys": [{"template": "run_long_intervals"}]},
        {"keys": [{"template": "run_long_intervals", "name": "Long run intervals", "level": None}]},
    ),
    ({"long": {"run": 4_800}}, {"long": [{"sport": "run", "seconds": 4_800}]}),
]
NOTHING_SET = {
    "load": None,
    "split": None,
    "bricks": None,
    "days": None,
    "keys": None,
    "long": None,
}


@pytest.mark.parametrize(("brief", "said"), EACH_FIELD)
def test_generate_takes_each_field_of_a_brief_and_the_week_says_it(
    api: TestClient,
    engine: Engine,
    brick_triathlete: uuid.UUID,
    brief: dict[str, Any],
    said: dict[str, Any],
) -> None:
    answer = generated_with(api, {**brief, "why": WHY})

    week = the_week(api)
    assert week["brief"] == {"by": "athlete", "why": WHY, **NOTHING_SET, **said}
    set_by = "brief" if "load" in brief else "progression"
    assert week["set_by"] == answer["plan"]["weeks"][0]["set_by"] == set_by
    assert "brief" in stored_copy(engine)


def test_generate_takes_a_brief_with_every_field(
    api: TestClient, engine: Engine, brick_triathlete: uuid.UUID
) -> None:
    brief: dict[str, Any] = {}
    said: dict[str, Any] = {}
    for one, shown in EACH_FIELD:
        brief.update(one)
        said.update(shown)

    answer = generated_with(api, brief)

    assert answer["plan"]["weeks"][0]["set_by"] == "brief"
    assert answer["plan"]["weeks"][0]["target_load"] == 400.0
    week = the_week(api)
    assert week["brief"] == {"by": "athlete", "why": None, **said}
    assert week["set_by"] == "brief"
    # The run's first easy session lasts what was asked (it is the run's only easy
    # session besides the brick's leg, so it is not called the long run), the key
    # session is the one asked, and Saturday's brick is held.
    sessions = week["sessions"]
    assert [
        one["seconds"]
        for one in sessions
        if one["sport"] == "run" and not one["key"] and one["brick"] is None
    ] == [4_800]
    assert [one["title"] for one in sessions if one["key"] and one["sport"] == "run"] == [
        "Long run intervals"
    ]
    assert [one["brick"]["kind"] for one in sessions if one["brick"] is not None] == [
        "bike_run",
        "bike_run",
    ]


def test_a_week_made_with_no_brief_says_none_and_its_target_as_set(
    api: TestClient, brick_triathlete: uuid.UUID
) -> None:
    generate(api)

    week = the_week(api)

    assert week["brief"] is None
    assert week["set_by"] == "progression"


def test_a_key_session_of_a_file_changed_since_is_named_by_its_id(
    api: TestClient, engine: Engine, brick_triathlete: uuid.UUID
) -> None:
    generated_with(api, {"keys": [{"template": "run_long_intervals", "level": 1}]})
    set_on_the_plan(engine, the_plan_id(engine, MONDAY), methodology_hash=ANOTHER_HASH)

    assert the_week(api)["brief"]["keys"] == [
        {"template": "run_long_intervals", "name": "run_long_intervals", "level": 1}
    ]


def test_a_brief_with_nothing_set_is_no_brief_and_its_why_is_dropped(
    api: TestClient, engine: Engine, brick_triathlete: uuid.UUID
) -> None:
    generated_with(api, {**NOTHING_SET, "why": "x" * 600})

    assert "brief" not in stored_copy(engine)
    assert the_week(api)["brief"] is None


def test_a_why_of_spaces_is_none_and_one_of_the_most_characters_is_kept(
    api: TestClient, engine: Engine, clock: Clock, brick_triathlete: uuid.UUID
) -> None:
    generated_with(api, {"load": 400.0, "why": "   "})
    assert stored_copy(engine)["brief_why"] is None
    # Who filled it and why are not compared: the same brief with a reason of 500
    # characters is the same plan, and its reason is not stored again.
    generated_with(api, {"load": 400.0, "why": "y" * 500})
    assert counts(engine)["plan"] == 1


@pytest.mark.parametrize(
    ("brief", "sentence"),
    [
        ({"days": {"sat": []}}, DAY_WITHOUT_SPORT),
        # Checked first: a day with no sport, then the constructors.
        ({"days": {"sat": []}, "load": -1.0}, DAY_WITHOUT_SPORT),
        (
            {"bricks": [{"day": "sat", "kind": "bike_run"}, {"day": "sat", "kind": "swim_bike"}]},
            NOT_A_BRIEF,
        ),
        ({"days": {"sun": ["run", "run"]}}, NOT_A_BRIEF),
        ({"split": {"bike": 101, "run": -1, "swim": 0}}, NOT_A_BRIEF),
        ({"split": {}}, NOT_A_BRIEF),
        # A share that is not whole is a sentence, not the framework's list.
        ({"split": {"bike": 12.5, "run": 67.5, "swim": 20}}, NOT_A_BRIEF),
        # Checked after a day with no sport and before the reason's length.
        ({"days": {"sat": []}, "split": {"bike": 12.5}}, DAY_WITHOUT_SPORT),
        ({"split": {"bike": 12.5}, "why": "z" * 501}, NOT_A_BRIEF),
        ({"long": {"run": 0}}, NOT_A_BRIEF),
        ({"load": -0.5}, NOT_A_BRIEF),
        ({"keys": [{"template": ""}]}, NOT_A_BRIEF),
        ({"keys": [{"template": "run_long_intervals", "level": -1}]}, NOT_A_BRIEF),
        ({"load": 400.0, "why": "z" * 501}, WHY_TOO_LONG),
        # The constructors before the reason's length.
        ({"load": -1.0, "why": "z" * 501}, NOT_A_BRIEF),
        # The check of the brief: its case's sentence, with no full stop.
        ({"split": {"bike": 100}}, "The split names every sport of this week's plan, and no other"),
        ({"long": {"swim": 1_800}}, "That sport has no long session this week"),
    ],
)
def test_a_brief_that_cannot_be_is_refused_with_its_sentence_and_stores_nothing(
    api: TestClient,
    engine: Engine,
    brick_triathlete: uuid.UUID,
    brief: dict[str, Any],
    sentence: str,
) -> None:
    assert brief_refused(api, brief) == sentence
    assert counts(engine) == NOTHING


# --- the athlete's load, taken as typed (decided by the athlete on 2026-12-11) ---------------


def test_the_athletes_load_above_the_most_is_generated_and_the_week_warns(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    # The cyclist with no series: a fitness of 0, so the ramp sets the most, under the
    # ceiling; a tenth above it is past what the ramp allows.
    first = reading_now(engine, ready).first
    assert first.kind == "build"
    assert options(api)["load"]["above_most"] == "warned"
    typed = 1.1 * first.most

    answer = generated_with(api, {"load": typed})

    first_week = answer["plan"]["weeks"][0]
    assert (first_week["target_load"], first_week["set_by"]) == (typed, "brief")
    # GET /plan/weeks says the week's warning, the one W-RAMP finds of it, as a week
    # with no change says none.
    (planned,) = weeks_of(api, "2027-01-18", "2027-01-18")
    assert [
        (one["invariant"], one["case"], one["day"], one["start"], one["new"])
        for one in planned["warnings"]
    ] == [("W-RAMP", "above_max", None, None, True)]
    assert planned["warnings"][0]["sentence"]


def test_the_load_of_a_brief_above_the_most_of_a_week_of_no_planned_days_is_refused(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    # An A event on the Monday of the week Generate makes: no planned day.
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, ready), MONDAY)
    answer = options(api)
    assert (answer["planned_days"], answer["load"]["most"]) == (0, 0.0)
    assert answer["load"]["above_most"] == "refused"

    assert brief_refused(api, {"load": 1.0}) == "The load asked is more than this week may carry"
    assert counts(engine) == NOTHING


def test_a_load_that_is_not_finite_is_not_a_brief(
    api: TestClient, engine: Engine, brick_triathlete: uuid.UUID
) -> None:
    # JSON as Python reads it takes Infinity.
    response = api.post(
        GENERATE,
        content='{"week_start": "2027-01-18", "brief": {"load": Infinity}}',
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422, response.text
    assert response.json()["detail"] == NOT_A_BRIEF
    assert counts(engine) == NOTHING


@pytest.mark.parametrize("share", ["Infinity", "-Infinity", "NaN"])
def test_a_share_that_is_not_finite_is_not_a_brief(
    api: TestClient, engine: Engine, brick_triathlete: uuid.UUID, share: str
) -> None:
    # JSON as Python reads it takes Infinity and NaN.
    response = api.post(
        GENERATE,
        content=(
            '{"week_start": "2027-01-18", "brief": {"split": '
            f'{{"bike": {share}, "run": 30, "swim": 20}}}}}}'
        ),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422, response.text
    assert response.json()["detail"] == NOT_A_BRIEF
    assert counts(engine) == NOTHING


def test_whole_shares_sent_as_floats_are_the_whole_numbers(
    api: TestClient, engine: Engine, brick_triathlete: uuid.UUID
) -> None:
    generated_with(api, {"split": {"bike": 60.0, "run": 25.0, "swim": 15.0}})
    as_floats = (stored_copy(engine), the_week(api)["brief"]["split"])

    generated_with(api, {"split": {"bike": 60, "run": 25, "swim": 15}})

    # The same plan: the second Generate stores nothing new.
    assert counts(engine)["plan"] == 1
    assert as_floats == (stored_copy(engine), the_week(api)["brief"]["split"])
    assert stored_copy(engine)["brief"]["split"] == {"bike": 60, "run": 25, "swim": 15}
    assert as_floats[1] == [
        {"sport": "bike", "percent": 60},
        {"sport": "run", "percent": 25},
        {"sport": "swim", "percent": 15},
    ]


@pytest.mark.parametrize(
    "brief",
    [
        {"pace": 1},
        {"bricks": [{"day": "sat", "kind": "bike_run", "legs": 2}]},
        {"keys": [{"template": "run_long_intervals", "minutes": 60}]},
        {"split": {"row": 100}},
        {"days": {"someday": ["bike"]}},
    ],
)
def test_a_brief_of_another_shape_is_the_frameworks_422(
    api: TestClient, engine: Engine, brick_triathlete: uuid.UUID, brief: dict[str, Any]
) -> None:
    detail = brief_refused(api, brief)

    assert isinstance(detail, list)
    assert counts(engine) == NOTHING


def test_bricks_and_sports_sent_out_of_order_are_taken_in_order(
    api: TestClient, engine: Engine, brick_triathlete: uuid.UUID
) -> None:
    brick_days(engine, brick_triathlete, {"sat": "bike_run", "sun": "bike_run"})

    generated_with(
        api,
        {
            "bricks": [{"day": "sun", "kind": "bike_run"}, {"day": "sat", "kind": "bike_run"}],
            "days": {"sun": ["swim", "bike", "run"], "tue": ["swim", "run"]},
        },
    )

    stored = stored_copy(engine)["brief"]
    assert stored["bricks"] == [["sat", "bike_run"], ["sun", "bike_run"]]
    assert stored["days"] == {"sun": ["bike", "run", "swim"], "tue": ["run", "swim"]}
    assert the_week(api)["brief"]["days"] == [
        {"day": "tue", "sports": ["run", "swim"]},
        {"day": "sun", "sports": ["bike", "run", "swim"]},
    ]


def test_the_same_brief_twice_stores_one_plan(
    api: TestClient, engine: Engine, clock: Clock, brick_triathlete: uuid.UUID
) -> None:
    brief = {"load": 400.0, "keys": [{"template": "run_long_intervals"}], "why": WHY}
    first = generated_with(api, brief)
    stored = every_table(engine)
    clock.now = NOW + timedelta(hours=1)

    again = generated_with(api, brief)

    assert again == first
    assert every_table(engine) == stored


# --- what the reading suggests, sent back ----------------------------------------------------


def suggested(answer: dict[str, Any], field: str) -> dict[str, Any]:
    """A brief of one field as the reading of the week suggests it."""
    if field == "split":
        return {"split": {one["sport"]: one["percent"] for one in answer["split"]["suggested"]}}
    if field == "keys":
        return {"keys": answer["keys"]["methodology"]}
    if field == "long":
        return {
            "long": {
                one["sport"]: one["methodology"]
                for one in answer["long"]
                if one["methodology"] is not None
            }
        }
    assert field == "bricks"
    return {
        "bricks": [
            {"day": one["day"], "kind": one["methodology"]}
            for one in answer["bricks"]
            if one["methodology"] is not None
        ]
    }


@pytest.mark.parametrize("field", ["split", "keys", "long"])
def test_what_the_reading_suggests_of_a_field_is_taken_by_generate(
    api: TestClient, engine: Engine, brick_triathlete: uuid.UUID, field: str
) -> None:
    brief = suggested(options(api), field)
    assert all(brief.values())

    generated_with(api, brief)

    assert set(stored_copy(engine)["brief"]) == {field}
    assert the_week(api)["brief"][field]


def test_the_brick_the_reading_suggests_is_taken_by_generate(
    api: TestClient, engine: Engine, clock: Clock, brick_triathlete: uuid.UUID
) -> None:
    # On the week of the 25th, after a week of no leg, the reading suggests the brick.
    generate(api)
    a_week_later(engine, clock, brick_triathlete)
    brief = suggested(options(api, NEXT_MONDAY), "bricks")
    assert brief == {"bricks": [{"day": "sat", "kind": "bike_run"}]}

    generated_with(api, brief, NEXT_MONDAY)

    assert stored_copy(engine, NEXT_MONDAY)["brief"] == {"bricks": [["sat", "bike_run"]]}
    week = the_week(api, NEXT_MONDAY)
    assert [one["brick"]["kind"] for one in week["sessions"] if one["brick"] is not None] == [
        "bike_run",
        "bike_run",
    ]


def test_everything_the_reading_suggests_is_taken_by_generate_at_once(
    api: TestClient, engine: Engine, brick_triathlete: uuid.UUID
) -> None:
    answer = options(api)
    brief: dict[str, Any] = {"load": answer["load"]["methodology"]}
    for field in ("split", "keys", "long", "bricks"):
        brief.update(suggested(answer, field))
    # With no week before, the reading suggests no brick: the empty list.
    assert brief["bricks"] == []

    generated_with(api, brief)

    week = the_week(api)
    assert set(stored_copy(engine)["brief"]) == {"load", "split", "keys", "long", "bricks"}
    assert week["brief"]["load"] == week["target_load"] == answer["load"]["methodology"]
    assert week["set_by"] == "brief"


# --- the athlete's own split and the event (events, stage 3) -------------------------------
#
# The triathlete of `triathlete`, her own split stored in her planning settings as the
# Preferences section saves it: sport to whole percent.

TOWARD_THE_RUN = {"bike": 30, "run": 50, "swim": 20}
TOWARD_THE_RUN_ANSWERED = [
    {"sport": "bike", "percent": 30},
    {"sport": "run", "percent": 50},
    {"sport": "swim", "percent": 20},
]


def own_split_stored(engine: Engine, athlete_id: uuid.UUID, split: dict[str, Any] | None) -> None:
    with Session(engine) as session, session.begin():
        setting = session.scalars(
            select(PlanningSetting).where(PlanningSetting.athlete_id == athlete_id)
        ).one()
        setting.split = split


def split_read_now(engine: Engine, athlete_id: uuid.UUID) -> Any:
    """The athlete's own split in what Generate reads now (`PlanInputs.split`)."""
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        inputs = what_generate_reads(
            session, athlete, reference_installed(), shipped_threshold_tests(), NOW
        ).inputs
    assert inputs is not None
    return inputs.split


def lines_of(rows: list[PlannedSessionRow]) -> list[tuple[Any, ...]]:
    return [
        (one.local_date, one.start_time, one.sport, one.template_id, one.reason, one.seconds)
        for one in rows
    ]


def easy_seconds(rows: list[PlannedSessionRow], sport: str) -> int:
    return sum(one.seconds for one in rows if one.sport == sport and not one.is_key)


def test_a_split_of_the_plans_sports_is_read_stored_with_the_plan_and_answered(
    api: TestClient, engine: Engine, triathlete: uuid.UUID
) -> None:
    own_split_stored(engine, triathlete, TOWARD_THE_RUN)

    split = split_read_now(engine, triathlete)
    answer = generate(api)

    # Whole numbers in the order bike, run, swim, as `PlanInputs.split` holds them.
    assert split == (("bike", 30), ("run", 50), ("swim", 20))
    assert all(type(percent) is int for _, percent in split)
    assert stored_copy(engine)["split"] == TOWARD_THE_RUN
    assert answer["plan"]["made_from"]["own_split"] == TOWARD_THE_RUN_ANSWERED
    assert the_plan(api) == answer
    assert the_week(api)["own_split"] == TOWARD_THE_RUN_ANSWERED


def test_a_split_stored_as_whole_floats_is_read_as_whole_numbers(
    api: TestClient, engine: Engine, triathlete: uuid.UUID
) -> None:
    # A stored split passed the rule when it was saved, so its shares are whole; read
    # back from JSON as floats, each is the same whole number.
    own_split_stored(engine, triathlete, {"bike": 30.0, "run": 50.0, "swim": 20.0})

    split = split_read_now(engine, triathlete)
    generate(api)

    assert split == (("bike", 30), ("run", 50), ("swim", 20))
    assert all(type(percent) is int for _, percent in split)
    assert stored_copy(engine)["split"] == TOWARD_THE_RUN
    assert all(type(percent) is int for percent in stored_copy(engine)["split"].values())


def test_the_default_shares_as_her_split_build_the_week_none_builds_and_ask_to_replace(
    api: TestClient, engine: Engine, clock: Clock, triathlete: uuid.UUID
) -> None:
    # 50 %, 30 % and 20 % are exactly the shares of `fill.SHARES` for her three
    # sports, 1/2, 3/10 and 1/5, and the planner reads one set of shares, so the
    # ceilings and the week are those of a plan with no split; but the copy holds
    # the split, so the plan is not the same one and Generate asks to replace it.
    generate(api)
    without = lines_of(stored_rows(engine, triathlete))
    first_copy = stored_copy(engine)
    own_split_stored(engine, triathlete, {"bike": 50, "run": 30, "swim": 20})
    # An hour later, the same day, so that the second plan is the newer one.
    clock.now = NOW + timedelta(hours=1)

    assert refusal(api) == ALREADY_PLANNED.removesuffix(".")
    answer = generate(api, replace=True)

    assert counts(engine)["plan"] == 2
    assert lines_of(stored_rows(engine, triathlete)) == without
    copy = stored_copy(engine)
    assert copy["split"] == {"bike": 50, "run": 30, "swim": 20}
    assert {key: value for key, value in copy.items() if key != "split"} == first_copy
    assert answer["plan"]["made_from"]["own_split"] == [
        {"sport": "bike", "percent": 50},
        {"sport": "run", "percent": 30},
        {"sport": "swim", "percent": 20},
    ]


def test_a_split_toward_the_run_gives_more_easy_running_and_less_easy_riding(
    api: TestClient, engine: Engine, clock: Clock, triathlete: uuid.UUID
) -> None:
    # As `test_a_split_turned_toward_the_run_gives_more_easy_running_and_less_easy_riding`
    # (`tests.planner.test_week_brief`) works out by hand: the easy training goes each
    # time to the sport furthest behind its share, so a share moved from the bike to
    # the run moves easy time from riding to running.
    generate(api)
    without = stored_rows(engine, triathlete)
    own_split_stored(engine, triathlete, TOWARD_THE_RUN)
    clock.now = NOW + timedelta(hours=1)

    generate(api, replace=True)
    toward_the_run = stored_rows(engine, triathlete)

    assert easy_seconds(toward_the_run, "run") > easy_seconds(without, "run")
    assert easy_seconds(toward_the_run, "bike") < easy_seconds(without, "bike")


def test_a_split_of_other_sports_is_not_read_and_the_plan_is_the_one_made_without(
    api: TestClient, engine: Engine, triathlete: uuid.UUID
) -> None:
    first = generate(api)
    stored = every_table(engine)
    # The bike and the run, saved while she rode and ran: not her three sports.
    own_split_stored(engine, triathlete, {"bike": 60, "run": 40})

    split = split_read_now(engine, triathlete)
    again = generate(api)

    assert split is None
    # The same inputs: the same plan answered and nothing written, its copy holding no
    # split, under its preferences either.
    assert again == first
    assert every_table(engine) == stored | {
        "planning_setting": every_table(engine)["planning_setting"]
    }
    copy = stored_copy(engine)
    assert "split" not in copy
    assert "split" not in copy["preferences"]
    assert '"split"' not in json.dumps(copy)
    assert again["plan"]["made_from"]["own_split"] is None
    assert the_week(api)["own_split"] is None


def test_the_same_generate_with_a_split_twice_writes_nothing(
    api: TestClient, engine: Engine, clock: Clock, triathlete: uuid.UUID
) -> None:
    own_split_stored(engine, triathlete, TOWARD_THE_RUN)
    first = generate(api)
    stored = every_table(engine)
    clock.now = NOW + timedelta(hours=1)

    again = generate(api)

    assert again == first
    assert every_table(engine) == stored
    assert counts(engine)["plan"] == 1


def test_a_changed_split_asks_to_replace_the_week(
    api: TestClient, engine: Engine, clock: Clock, triathlete: uuid.UUID
) -> None:
    own_split_stored(engine, triathlete, TOWARD_THE_RUN)
    generate(api)
    own_split_stored(engine, triathlete, {"bike": 40, "run": 40, "swim": 20})
    clock.now = NOW + timedelta(hours=1)

    assert refusal(api) == ALREADY_PLANNED.removesuffix(".")
    answer = generate(api, replace=True)

    assert counts(engine)["plan"] == 2
    assert stored_copy(engine)["split"] == {"bike": 40, "run": 40, "swim": 20}
    assert answer["plan"]["made_from"]["own_split"] == [
        {"sport": "bike", "percent": 40},
        {"sport": "run", "percent": 40},
        {"sport": "swim", "percent": 20},
    ]


def test_a_plan_made_with_no_split_says_none(api: TestClient, ready: uuid.UUID) -> None:
    answer = generate(api)

    assert answer["plan"]["made_from"]["own_split"] is None
    assert the_week(api)["own_split"] is None


def test_the_brief_reading_aims_at_her_split_and_says_it_is_hers(
    api: TestClient, engine: Engine, triathlete: uuid.UUID
) -> None:
    own_split_stored(engine, triathlete, TOWARD_THE_RUN)

    split = options(api)["split"]

    # 30 / 100, 50 / 100 and 20 / 100, already on the steps.
    assert split == {
        "step": 5,
        "least": 10,
        "methodology": [
            {"sport": "bike", "share": 0.3},
            {"sport": "run", "share": 0.5},
            {"sport": "swim", "share": 0.2},
        ],
        "suggested": TOWARD_THE_RUN_ANSWERED,
        "source": "athlete",
    }


def test_the_brief_reading_of_a_split_of_other_sports_is_the_default(
    api: TestClient, engine: Engine, triathlete: uuid.UUID
) -> None:
    own_split_stored(engine, triathlete, {"bike": 60, "run": 40})

    split = options(api)["split"]

    assert split["source"] == "default"
    assert split["methodology"] == [
        {"sport": "bike", "share": 0.5},
        {"sport": "run", "share": 0.3},
        {"sport": "swim", "share": 0.2},
    ]


def the_event_row(engine: Engine, athlete_id: uuid.UUID, **columns: Any) -> None:
    """Set columns of the athlete's one event by hand."""
    with Session(engine) as session, session.begin():
        goal = session.scalars(select(Goal).where(Goal.athlete_id == athlete_id)).one()
        for name, value in columns.items():
            setattr(goal, name, value)


def test_an_unchanged_event_has_not_changed(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    answer = generate(api)

    assert answer["plan"]["event"] == {"name": EVENT_NAME, "day": "2027-03-28"}
    assert answer["plan"]["made_from"]["event_changed"] is False
    assert the_plan(api)["plan"]["made_from"]["event_changed"] is False


def test_an_event_whose_day_moved_has_changed_and_generate_asks_to_replace(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    generate(api)
    stored = every_table(engine)
    the_event_row(engine, with_an_event, event_date=EVENT_DAY + timedelta(days=7))
    goals_after = every_table(engine)["goal"]

    plan = the_plan(api)["plan"]

    assert plan["made_from"]["event_changed"] is True
    # Nothing stored changes by itself: the plan still says the event it was made for.
    assert plan["event"] == {"name": EVENT_NAME, "day": "2027-03-28"}
    assert every_table(engine) == stored | {"goal": goals_after}
    assert refusal(api) == ALREADY_PLANNED.removesuffix(".")


def test_an_event_renamed_has_changed(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    generate(api)
    the_event_row(engine, with_an_event, name="Another made-up race")

    assert the_plan(api)["plan"]["made_from"]["event_changed"] is True


def test_an_event_set_aside_has_changed(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    generate(api)
    the_event_row(engine, with_an_event, status="set_aside")

    assert the_plan(api)["plan"]["made_from"]["event_changed"] is True


def test_an_event_set_where_the_plan_had_none_has_changed(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    answer = generate(api)
    assert answer["plan"]["event"] is None
    assert answer["plan"]["made_from"]["event_changed"] is False
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, ready), EVENT_DAY)

    assert the_plan(api)["plan"]["made_from"]["event_changed"] is True


def test_a_b_event_in_force_then_and_now_has_not_changed(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    # A B event is never the plan's event: none in the copy, none read now.
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, ready), EVENT_DAY)
    the_event_row(engine, ready, priority="B")

    answer = generate(api)

    assert answer["plan"]["event"] is None
    assert answer["plan"]["made_from"]["event_changed"] is False
    assert the_plan(api)["plan"]["made_from"]["event_changed"] is False


# The day after the A event of 28 March, and that day itself, at noon in São Paulo.
DAY_AFTER_THE_EVENT = datetime(2027, 3, 29, 15, 0, tzinfo=UTC)
ON_THE_EVENTS_DAY = datetime(2027, 3, 28, 15, 0, tzinfo=UTC)


def test_an_event_that_has_passed_has_not_changed(
    api: TestClient, engine: Engine, clock: Clock, with_an_event: uuid.UUID
) -> None:
    # No event is in force once its day has passed, but the plan's event only took
    # place: an event whose day has passed is not a change.
    generate(api)
    clock.now = DAY_AFTER_THE_EVENT

    assert the_plan(api)["plan"]["made_from"]["event_changed"] is False


def test_an_event_that_has_passed_has_not_changed_whatever_is_set_after_it(
    api: TestClient, engine: Engine, clock: Clock, with_an_event: uuid.UUID
) -> None:
    generate(api)
    clock.now = DAY_AFTER_THE_EVENT
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, with_an_event), date(2027, 5, 30))

    assert the_plan(api)["plan"]["made_from"]["event_changed"] is False


def test_on_the_events_day_an_unchanged_event_has_not_changed(
    api: TestClient, engine: Engine, clock: Clock, with_an_event: uuid.UUID
) -> None:
    generate(api)
    clock.now = ON_THE_EVENTS_DAY

    assert the_plan(api)["plan"]["made_from"]["event_changed"] is False


def test_on_the_events_day_an_event_set_aside_has_changed(
    api: TestClient, engine: Engine, clock: Clock, with_an_event: uuid.UUID
) -> None:
    generate(api)
    clock.now = ON_THE_EVENTS_DAY
    the_event_row(engine, with_an_event, status="set_aside")

    assert the_plan(api)["plan"]["made_from"]["event_changed"] is True


def test_a_b_event_added_beside_the_generated_week_marks_its_event_changed(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    generate(api)
    # A C event three weeks after the week: outside the days compared.
    a_b_or_c_event(engine, ready, date(2027, 2, 10), "C")
    assert the_plan(api)["plan"]["made_from"]["event_changed"] is False

    # A B event on the Tuesday after the week, which Generate would read now.
    a_b_or_c_event(engine, ready, date(2027, 1, 26), "B", light_days=4)

    assert the_plan(api)["plan"]["made_from"]["event_changed"] is True


def test_a_b_event_the_week_was_generated_with_has_not_changed(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    a_b_or_c_event(engine, ready, date(2027, 1, 26), "B", light_days=4)
    answer = generate(api)

    assert answer["plan"]["made_from"]["event_changed"] is False
    assert the_plan(api)["plan"]["made_from"]["event_changed"] is False


# --- a season of several goals (step 17 of stage 3, part 1; ruling 10) -------------------


def test_an_a_event_added_before_the_plans_own_has_changed(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    # The plan aims at the A event of 28 March; an A event on Sunday 7 March, after the
    # week's Monday and before the plan's own, is the A event Generate aims at now.
    generate(api)
    a_b_or_c_event(engine, with_an_event, date(2027, 3, 7), "A", name="An earlier race")

    assert the_plan(api)["plan"]["made_from"]["event_changed"] is True


def test_an_a_event_added_after_the_plans_own_has_not_changed(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    # An A event on Sunday 30 May, after the plan's own: the plan still aims at 28 March.
    generate(api)
    a_b_or_c_event(engine, with_an_event, date(2027, 5, 30), "A", name="A later race")

    made_from = the_plan(api)["plan"]["made_from"]
    assert made_from["event_changed"] is False
    assert made_from["goal_changed"] is False


def test_a_b_event_added_far_from_the_generated_week_has_not_changed(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    # A B event on Saturday 6 March, six weeks after the week of 18 January: outside the
    # days compared, and never the plan's event.
    generate(api)
    a_b_or_c_event(engine, with_an_event, date(2027, 3, 6), "B", light_days=3)

    assert the_plan(api)["plan"]["made_from"]["event_changed"] is False


def test_a_marker_goal_added_beside_the_plans_a_event_is_a_change_of_goal(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    # A marker goal of the bike whose test week is the week of 22 February, before the A
    # event's week: since step 17 of stage 3, part 2 (rulings 1 and 11) Generate reads it
    # beside the A event, so a plan made before it, which read none, warns that its goal
    # changed; its event has not.
    generate(api)
    with Session(engine) as session, session.begin():
        a_marker_goal(session, with_an_event, date(2027, 2, 24))

    made_from = the_plan(api)["plan"]["made_from"]
    assert made_from["goal_changed"] is True
    assert made_from["event_changed"] is False


def test_a_marker_goal_added_after_the_plans_a_event_changes_nothing(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    # Its test week, that of 5 April, is after the A event's week: it waits for the event
    # (the athlete's pick 1), so the plan's goal, none, has not changed.
    generate(api)
    with Session(engine) as session, session.begin():
        a_marker_goal(session, with_an_event, date(2027, 4, 7))

    made_from = the_plan(api)["plan"]["made_from"]
    assert made_from["goal_changed"] is False
    assert made_from["event_changed"] is False


def test_a_plan_made_beside_its_a_event_with_a_marker_goal_unchanged_says_no_change(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    # The marker goal of the week of 22 February, before the A event's week, set before
    # Generate: the plan read it beside its event (step 17 of stage 3, part 2), and the
    # goal Generate would read now is the same.
    with Session(engine) as session, session.begin():
        a_marker_goal(session, with_an_event, date(2027, 2, 24))
    generate(api)

    made_from = the_plan(api)["plan"]["made_from"]
    assert made_from["goal_changed"] is False
    assert made_from["event_changed"] is False


def test_a_plan_made_beside_its_a_event_whose_marker_goal_changed_says_it(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    # A second marker goal of the bike, its test week that of 15 February, earlier than
    # the first's: Generate would now read it (the earliest test week), so the goal the
    # plan read beside its event changed; its event has not.
    with Session(engine) as session, session.begin():
        a_marker_goal(session, with_an_event, date(2027, 2, 24))
    generate(api)
    with Session(engine) as session, session.begin():
        a_marker_goal(session, with_an_event, date(2027, 2, 17))

    made_from = the_plan(api)["plan"]["made_from"]
    assert made_from["goal_changed"] is True
    assert made_from["event_changed"] is False


def test_an_a_event_set_in_a_base_plans_week_stays_a_change_once_its_day_passed(
    api: TestClient, engine: Engine, clock: Clock, ready: uuid.UUID
) -> None:
    # A base plan of the week of 18 January; an A event set after it on Thursday the 21st
    # is a change. On Friday the 22nd its day has passed and it is still the plan's event
    # by its day (ruling 5), and in any case an event of the week that the copy does not
    # hold (`events_near`), which made it a change before step 17 too.
    generate(api)
    a_b_or_c_event(engine, ready, date(2027, 1, 21), "A", name="A race in the week")
    assert the_plan(api)["plan"]["made_from"]["event_changed"] is True

    clock.now = datetime(2027, 1, 22, 15, 0, tzinfo=UTC)

    assert the_plan(api)["plan"]["made_from"]["event_changed"] is True


def test_a_generated_week_near_a_b_event_says_its_events_and_the_plan_those_it_read(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    # A B event on Tuesday 26 January with four lighter days, 22 to 25 January: the
    # week of 18 January holds Friday, Saturday and Sunday of them.
    a_b_or_c_event(engine, ready, date(2027, 1, 26), "B", light_days=4)
    generate(api)

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")
    plan = the_plan(api)["plan"]

    assert week["events"] == [
        {
            "day": "2027-01-26",
            "priority": "B",
            "in_week": False,
            "light_days": ["2027-01-22", "2027-01-23", "2027-01-24"],
        }
    ]
    assert plan["event"] is None
    assert plan["events"] == [{"day": "2027-01-26", "priority": "B", "light_days": 4}]


def test_a_generated_week_with_no_event_near_says_none(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    generate(api)

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert week["events"] == []
    assert the_plan(api)["plan"]["events"] == []


def test_a_weeks_events_come_from_its_plans_copy_with_its_own_a_event(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [INTERVALS],
        made_at=NOW,
        parameters={
            "event": {"name": EVENT_NAME, "day": "2027-01-24"},
            "events": [["2027-01-20", "C", 0]],
        },
    )

    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")

    assert week["events"] == [
        {"day": "2027-01-20", "priority": "C", "in_week": True, "light_days": []},
        {"day": "2027-01-24", "priority": "A", "in_week": True, "light_days": []},
    ]


# The week of Monday 15 March 2027, to Sunday 21 March.
MARCH_WEEK = week_of(date(2027, 3, 15))


@pytest.mark.parametrize(
    ("events", "found"),
    [
        # A B event on Saturday 20 March with three lighter days: Wednesday to Friday.
        (
            (EventDay(day=date(2027, 3, 20), priority="B", light_days=3),),
            [
                (
                    date(2027, 3, 20),
                    "B",
                    True,
                    [date(2027, 3, 17), date(2027, 3, 18), date(2027, 3, 19)],
                )
            ],
        ),
        # A B event on the next week's Tuesday, 23 March, with three: this Saturday and Sunday.
        (
            (EventDay(day=date(2027, 3, 23), priority="B", light_days=3),),
            [(date(2027, 3, 23), "B", False, [date(2027, 3, 20), date(2027, 3, 21)])],
        ),
        # A B event on Monday 15 March: its lighter days are all in the week before.
        (
            (EventDay(day=date(2027, 3, 15), priority="B", light_days=3),),
            [(date(2027, 3, 15), "B", True, [])],
        ),
        # A C event on Wednesday 17 March.
        (
            (EventDay(day=date(2027, 3, 17), priority="C"),),
            [(date(2027, 3, 17), "C", True, [])],
        ),
        # An A event on Sunday 21 March: its own week.
        (
            (EventDay(day=date(2027, 3, 21), priority="A"),),
            [(date(2027, 3, 21), "A", True, [])],
        ),
        # An A event on Sunday 28 March, the week after: not listed.
        ((EventDay(day=date(2027, 3, 28), priority="A"),), []),
        # A B event three weeks away, on Saturday 10 April: not listed.
        ((EventDay(day=date(2027, 4, 10), priority="B", light_days=5),), []),
        # A C event on Friday 19 March among a B event's lighter days: that day is an
        # event's day, not a lighter day; in day order.
        (
            (
                EventDay(day=date(2027, 3, 20), priority="B", light_days=3),
                EventDay(day=date(2027, 3, 19), priority="C"),
            ),
            [
                (date(2027, 3, 19), "C", True, []),
                (date(2027, 3, 20), "B", True, [date(2027, 3, 17), date(2027, 3, 18)]),
            ],
        ),
        # None.
        ((), []),
    ],
)
def test_the_events_a_week_says(
    events: tuple[EventDay, ...], found: list[tuple[date, str, bool, list[date]]]
) -> None:
    said = [
        (one.day, one.priority, one.in_week, one.light_days)
        for one in week_events(events, MARCH_WEEK)
    ]
    assert said == found


MADE_FOR = {"name": EVENT_NAME, "day": "2027-03-28"}
THE_EVENT = Event(name=EVENT_NAME, day=EVENT_DAY)


@pytest.mark.parametrize(
    ("made_for", "now", "today", "changed"),
    [
        # The day after the plan's event: not a change, whatever is read now.
        (MADE_FOR, None, date(2027, 3, 29), False),
        (
            MADE_FOR,
            Event(name="Another made-up race", day=date(2027, 5, 30)),
            date(2027, 3, 29),
            False,
        ),
        # On its day: compared.
        (MADE_FOR, THE_EVENT, EVENT_DAY, False),
        (MADE_FOR, None, EVENT_DAY, True),
        # Before it: a name or a day that differs.
        (MADE_FOR, THE_EVENT, TODAY, False),
        (MADE_FOR, Event(name="Another made-up race", day=EVENT_DAY), TODAY, True),
        (MADE_FOR, Event(name=EVENT_NAME, day=date(2027, 4, 4)), TODAY, True),
        (MADE_FOR, None, TODAY, True),
        # A base: none then and none now, or an event now.
        (None, None, TODAY, False),
        (None, THE_EVENT, TODAY, True),
        (None, THE_EVENT, date(2027, 3, 29), True),
    ],
)
def test_whether_the_event_changed(
    made_for: dict[str, str] | None, now: Event | None, today: date, changed: bool
) -> None:
    assert event_changed(made_for, now, today, week=week_of(MONDAY)) is changed


# The events near the week of 18 January 2027 are read from Monday 11 to Sunday 31 January.
NEAR_B = EventDay(day=date(2027, 1, 26), priority="B", light_days=3)
NEAR_C_PASSED = EventDay(day=date(2027, 1, 12), priority="C")


@pytest.mark.parametrize(
    ("planned", "read", "today", "changed"),
    [
        # Nothing then, nothing now.
        ((), (), TODAY, False),
        # A B event added after the week was generated.
        ((), (NEAR_B,), TODAY, True),
        # Its lighter days changed from 3 to 5.
        ((NEAR_B,), (EventDay(day=date(2027, 1, 26), priority="B", light_days=5),), TODAY, True),
        # Its day moved out of the days compared, to Tuesday 2 February.
        ((NEAR_B,), (EventDay(day=date(2027, 2, 2), priority="B", light_days=3),), TODAY, True),
        # Set aside: no longer read.
        ((NEAR_B,), (), TODAY, True),
        # A C event three weeks ahead added: outside the days compared.
        ((), (EventDay(day=date(2027, 2, 7), priority="C"),), TODAY, False),
        # A passed C event in the week before, there then and now.
        ((NEAR_C_PASSED,), (NEAR_C_PASSED,), date(2027, 1, 20), False),
        # Whichever their order.
        ((NEAR_C_PASSED, NEAR_B), (NEAR_B, NEAR_C_PASSED), TODAY, False),
        # A priority changed on the same day.
        ((NEAR_C_PASSED,), (EventDay(day=date(2027, 1, 12), priority="A"),), TODAY, True),
    ],
)
def test_whether_the_events_near_the_week_changed(
    planned: tuple[EventDay, ...], read: tuple[EventDay, ...], today: date, changed: bool
) -> None:
    found = event_changed(None, None, today, week=week_of(MONDAY), planned=planned, read=read)
    assert found is changed


def test_an_a_event_on_the_day_of_the_plans_own_is_left_to_the_first_comparison() -> None:
    own = {"name": EVENT_NAME, "day": "2027-01-24"}
    now = Event(name=EVENT_NAME, day=SUNDAY)
    a_event = EventDay(day=SUNDAY, priority="A")
    week = week_of(MONDAY)

    # The copy leaves its own A event out of its events; it is read now.
    assert event_changed(own, now, TODAY, week=week, planned=(), read=(a_event,)) is False
    # The same day of another priority is compared.
    c_event = EventDay(day=SUNDAY, priority="C")
    assert event_changed(own, now, TODAY, week=week, planned=(), read=(c_event,)) is True
    # A plan whose own event has passed still sees an event near its week change.
    after = date(2027, 1, 25)
    assert event_changed(own, None, after, week=week, planned=(), read=(a_event,)) is False
    assert event_changed(own, None, after, week=week, planned=(), read=(NEAR_B,)) is True


# --- the run's LTHR of a heart rate ceiling (the Norwegian step of stage 3) ------------------


def on_ceilings(api: TestClient, engine: Engine, run_lthr: float | None) -> uuid.UUID:
    """The ready triathlete planned with the Polarized file with a heart rate ceiling on its
    key templates of the bike and the run, installed beside the shipped one, with the
    run's LTHR confirmed or not."""
    api.app.state.methodologies = Installed(  # type: ignore[attr-defined]
        [reference.polarized(), ceilinged(methodology_id=CEILINGED_ID)]
    )
    with Session(engine) as session, session.begin():
        athlete = a_ready_triathlete(session, methodology_id=CEILINGED_ID)
        if run_lthr is not None:
            a_threshold(session, athlete.id, "lthr", run_lthr, THRESHOLDS_FROM, sport="run")
        return athlete.id


def test_a_runs_lthr_changes_the_thresholds_of_a_plan_that_read_it(
    api: TestClient, engine: Engine
) -> None:
    athlete_id = on_ceilings(api, engine, None)
    generate(api)
    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is False

    # One where the snapshot had none.
    with Session(engine) as session, session.begin():
        a_threshold(session, athlete_id, "lthr", 170.0, TODAY, sport="run")

    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is True


def test_a_new_runs_lthr_for_a_day_of_the_week_changes_the_thresholds(
    api: TestClient, engine: Engine
) -> None:
    athlete_id = on_ceilings(api, engine, 170.0)
    generate(api)
    with Session(engine) as session, session.begin():
        # The same value again, and another from the Monday after the plan's week.
        a_threshold(session, athlete_id, "lthr", 170.0, TODAY, sport="run")
        a_threshold(session, athlete_id, "lthr", 175.0, NEXT_MONDAY, sport="run")
    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is False

    with Session(engine) as session, session.begin():
        # Written by hand from the week's Wednesday: the application stores no value
        # from a day to come.
        a_threshold(session, athlete_id, "lthr", 172.0, date(2027, 1, 20), sport="run")

    assert the_plan(api)["plan"]["made_from"]["thresholds_changed"] is True


# --- a heart rate ceiling on the page of a session (the Norwegian step of stage 3) ---------

# Made up: a threshold ride whose work steps stay at or below 5 beats under the bike's
# LTHR of 160, 160 - 5 = 155 bpm; 0.88-0.94 of an FTP of 250 W is 220 to 235 W, 88% and
# 94%; the recoveries 0.45-0.55, 112.5, 113 W, to 137.5, 138 W, 45% and 55%, with none.
# 2 x (480 + 120) = 1,200 s.
CEILINGED_RIDE = Made(
    date(2027, 1, 19),
    time(18, 0),
    "Threshold 8-minute repeats",
    60.0,
    repeat(
        2,
        PlannedStep(
            kind="work",
            seconds=480,
            anchor="ftp",
            range=(0.88, 0.94),
            power_equivalent=None,
            resolved=(220, 235),
            hr_ceiling=PlannedHrCeiling(below_lthr=5, beats=155),
        ),
        ftp_step("recovery", 120, (0.45, 0.55), (113, 138)),
    ),
    reason="key",
)

# Made up: a threshold run of one work step 0.92-0.97 of the threshold speed at a
# threshold pace of 270 s/km: 270 / 0.97 = 278.35, 278 s/km, and 270 / 0.92 = 293.48,
# 293 s/km, the faster end first; 92% and 97%. Its ceiling is 5 beats under the run's LTHR,
# which the snapshot does not hold: no beats.
NO_RUN_LTHR = Made(
    date(2027, 1, 20),
    time(7, 0),
    "Threshold 6-minute run repeats",
    50.0,
    PlannedStep(
        kind="work",
        seconds=360,
        anchor="threshold_pace",
        range=(0.92, 0.97),
        power_equivalent=None,
        resolved=(278, 293),
        hr_ceiling=PlannedHrCeiling(below_lthr=5, beats=None),
    ),
    sport="run",
    environment="outdoor",
    reason="key",
    snapshot=Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0),
)


def test_a_rides_work_steps_say_their_heart_rate_ceiling_and_its_recoveries_none(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    (one,) = store_plan(engine, athlete_id, MONDAY, [CEILINGED_RIDE], made_at=NOW)

    answer = a_planned_session(api, str(one))

    assert answer["snapshot"] == {
        "ftp": 250.0,
        "lthr": 160.0,
        "threshold_pace": None,
        "css": None,
        "run_lthr": None,
    }
    assert answer["steps"] == [
        {
            "count": 2,
            "steps": [
                {
                    "kind": "work",
                    "seconds": 480,
                    "anchor": "ftp",
                    "target": [220, 235],
                    "percent": [88, 94],
                    "metres": None,
                    "hr_ceiling": {"below_lthr": 5, "beats": 155},
                },
                {
                    "kind": "recovery",
                    "seconds": 120,
                    "anchor": "ftp",
                    "target": [113, 138],
                    "percent": [45, 55],
                    "metres": None,
                    "hr_ceiling": None,
                },
            ],
        }
    ]


def test_a_runs_ceiling_without_the_runs_lthr_has_no_beats(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    (one,) = store_plan(engine, athlete_id, MONDAY, [NO_RUN_LTHR], made_at=NOW)

    answer = a_planned_session(api, str(one))

    assert answer["snapshot"]["run_lthr"] is None
    (step,) = answer["steps"]
    assert step["hr_ceiling"] == {"below_lthr": 5, "beats": None}


def test_a_runs_ceiling_with_the_runs_lthr_has_its_beats_and_the_snapshot_that_lthr(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    # Made up: a run's LTHR of 170, 170 - 5 = 165 bpm.
    step = PlannedStep(
        kind="work",
        seconds=360,
        anchor="threshold_pace",
        range=(0.92, 0.97),
        power_equivalent=None,
        resolved=(278, 293),
        hr_ceiling=PlannedHrCeiling(below_lthr=5, beats=165),
    )
    run = Made(
        NO_RUN_LTHR.day,
        NO_RUN_LTHR.start,
        NO_RUN_LTHR.title,
        NO_RUN_LTHR.load,
        step,
        sport="run",
        environment="outdoor",
        reason="key",
        snapshot=Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, run_lthr=170.0),
    )
    (one,) = store_plan(engine, athlete_id, MONDAY, [run], made_at=NOW)

    answer = a_planned_session(api, str(one))

    assert answer["snapshot"] == {
        "ftp": 250.0,
        "lthr": 160.0,
        "threshold_pace": 270.0,
        "css": None,
        "run_lthr": 170.0,
    }
    assert answer["steps"][0]["hr_ceiling"] == {"below_lthr": 5, "beats": 165}


def test_a_step_without_a_ceiling_says_none() -> None:
    # Made up: 0.56-0.75 of an FTP of 250 W, 140 to 188 W.
    shown = _session_step(
        PlannedStep(
            kind="work",
            seconds=600,
            anchor="ftp",
            range=(0.56, 0.75),
            power_equivalent=None,
            resolved=(140, 188),
        )
    )

    assert shown.hr_ceiling is None


def test_a_plan_that_read_the_runs_lthr_was_made_from_it(api: TestClient, engine: Engine) -> None:
    athlete_id = on_ceilings(api, engine, 170.0)

    made_from = generate(api)["plan"]["made_from"]

    assert made_from["run_lthr"] == 170.0
    assert the_plan(api)["plan"]["made_from"] == made_from
    # Its key ride's work steps carry the ceiling in beats under the bike's LTHR of 160,
    # 160 - 5 = 155, and its snapshot the run's LTHR the plan read.
    (ride,) = [row for row in stored_rows(engine, athlete_id) if row.is_key]
    page = a_planned_session(api, str(ride.id))
    assert (page["sport"], page["snapshot"]["run_lthr"]) == ("bike", 170.0)
    steps = flat(page["steps"])
    assert [one["hr_ceiling"] for one in steps if one["kind"] == "work"] == [
        {"below_lthr": 5, "beats": 155}
    ] * len([one for one in steps if one["kind"] == "work"])
    assert all(one["hr_ceiling"] is None for one in steps if one["kind"] != "work")


def test_a_plan_that_read_no_runs_lthr_was_made_from_none(api: TestClient, engine: Engine) -> None:
    # The run's LTHR not confirmed: read, and none.
    on_ceilings(api, engine, None)

    assert generate(api)["plan"]["made_from"]["run_lthr"] is None


# --- the later A events the outline names (step 17 of stage 3, part 1; pick 2) -------------


def test_the_later_a_events_are_named_earliest_first_and_a_later_b_event_is_not(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID
) -> None:
    # The plan aims at the A event of 28 March; A events on Sundays 29 August and 30 May
    # come after it, a B event on Sunday 25 April is not an A event.
    a_b_or_c_event(engine, with_an_event, date(2027, 8, 29), "A", name="The last race")
    a_b_or_c_event(engine, with_an_event, date(2027, 5, 30), "A", name="A later race")
    a_b_or_c_event(engine, with_an_event, date(2027, 4, 25), "B", light_days=3)

    answer = generate(api)

    later = [
        {"name": "A later race", "day": "2027-05-30"},
        {"name": "The last race", "day": "2027-08-29"},
    ]
    assert answer["plan"]["later_events"] == later
    assert the_plan(api)["plan"]["later_events"] == later


def test_a_plan_with_an_a_event_and_none_after_names_none(
    api: TestClient, with_an_event: uuid.UUID
) -> None:
    generate(api)

    assert the_plan(api)["plan"]["later_events"] == []


def test_a_plan_with_no_a_event_of_its_own_names_no_later_event(
    api: TestClient, engine: Engine, ready: uuid.UUID
) -> None:
    # A base plan; an A event set after it is not the plan's, and is not named here.
    generate(api)
    a_b_or_c_event(engine, ready, date(2027, 5, 30), "A", name="A later race")

    plan = the_plan(api)["plan"]
    assert plan["event"] is None
    assert plan["later_events"] == []
