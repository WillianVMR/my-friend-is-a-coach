"""Generate reads the weekly rules, and the report on Planning (spec 4.2, 10.2, 13.2, 13.3,
16; step 7 of stage 4).

Every row is made up: the athlete, the thresholds, the plans, the rides, the loads and the
wellness days. The athlete is the reference cyclist of `tests.planner.reference` on the
Polarized file, in São Paulo, three hours behind UTC. Now is Monday 18 January 2027 at
09:00 there: the week judged is the week of Monday 11 January, and Generate makes the
week of the 18th, this week, which has begun once it is planned.

The weeks of 4 and 11 January are generated (made-up plans whose week aims at 300 and
200), each with the short intervals at level 1 on Tuesday, ridden as planned. The week of
11 January did 240 of its 200 (120%, above 115%): the report holds the raise for one
week, and the short intervals advance from level 1 to level 2 (two sessions at level 1
that count, two needed). The reference load is 240, that week's; the fitness on Sunday
the 17th is 45, under which the ramp of 5 allows 7 (45 + 5 / c) = 543 and cuts nothing.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect, select, update
from sqlalchemy.orm import Session

from app.adaptation.weekly import BASIS_SENTENCES, LEVEL_SENTENCES
from app.api.adaptation import NO_METHODOLOGY, NOT_GENERATED, PLANNING_NEXT, PLANNING_NOTHING
from app.api.athlete import NO_ATHLETE
from app.db.models import (
    AdaptationReport,
    Athlete,
    Plan,
    PlannedSession,
    PlanningSetting,
    PlanWeek,
    SyncState,
    WellnessDay,
)
from app.main import create_app
from app.methodology.loader import Installed
from app.planner.store import HOLDS_LOCKED, NOT_THE_REPORT, what_generate_reads
from tests.adaptation.test_weekly_reads import LONG, SHORT, fill, key, ridden, statements
from tests.api.made_up_plans import edited, store_plan
from tests.api.test_plan import a_day, a_ready_athlete, synced
from tests.athlete.test_recovery import Values, history, ln
from tests.conftest import TEST_PASSWORD, make_settings
from tests.planner import reference
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

PLAN = "/api/v1/plan"
GENERATE = "/api/v1/plan/generate"
BRIEF = "/api/v1/plan/brief"
RUN = "/api/v1/adaptation/run"
PLANNING = "/api/v1/adaptation/planning"
CALENDAR = "/api/v1/calendar"

NOW = datetime(2027, 1, 18, 12, 0, tzinfo=UTC)
TODAY = date(2027, 1, 18)
JUDGED = date(2027, 1, 11)
EARLIER = date(2027, 1, 4)
OLDEST = date(2026, 12, 28)
MADE_AT = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
# A plan made without an event, whose week is the first of its cycle: the week after it
# takes the cycle's second place, a build week.
COPY = {"event": None, "first_position": 0}


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def api(migrated_database: str, clock: Clock) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = clock
    app.state.methodologies = Installed([reference.polarized()])
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


def a_ready(engine: Engine) -> Athlete:
    """The reference cyclist with everything Generate needs, synced this morning."""
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = a_ready_athlete(session)
        synced(session, athlete.id, datetime(2027, 1, 18, 11, 0, tzinfo=UTC))
    return athlete


def a_generated_week(
    engine: Engine,
    athlete: Athlete,
    monday: date,
    *,
    target: float,
    key_level: int = 1,
    template: str = SHORT,
) -> uuid.UUID:
    """The week of `monday` generated: the short intervals at `key_level` on Tuesday, an
    easy ride on Saturday; the week aims at `target`. Answers the key session's id."""
    tuesday, saturday = monday + timedelta(days=1), monday + timedelta(days=5)
    intervals, easy = store_plan(
        engine,
        athlete.id,
        monday,
        [key(tuesday, level=key_level), fill(saturday)],
        made_at=MADE_AT,
        parameters=COPY,
    )
    edited(engine, intervals, template_id=template)
    edited(engine, easy, template_id="bike_endurance_trainer")
    with Session(engine) as session, session.begin():
        plan_id = session.scalars(
            select(PlannedSession.plan_week_id).where(PlannedSession.id == intervals)
        ).one()
        session.execute(update(PlanWeek).where(PlanWeek.id == plan_id).values(target_load=target))
    return intervals


def the_history(engine: Engine, athlete: Athlete, *, done: float = 240.0) -> None:
    """The weeks of 28 December and 4 January generated with the short intervals at level
    1, the week of 11 January with the long intervals at level 0, each Tuesday's key ride
    ridden as planned; the series to Sunday the 17th, the week of the 11th doing `done`."""
    a_generated_week(engine, athlete, OLDEST, target=300.0)
    a_generated_week(engine, athlete, EARLIER, target=300.0)
    a_generated_week(engine, athlete, JUDGED, target=200.0, key_level=0, template=LONG)
    for monday in (OLDEST, EARLIER, JUDGED):
        ridden(engine, athlete, monday + timedelta(days=1))
    with Session(engine) as session, session.begin():
        held = session.get_one(Athlete, athlete.id)
        a_day(session, held, OLDEST, 0.0, 40.0)
        # The week judged: Tuesday 50, then the rest on Thursday and Saturday.
        a_day(session, held, JUDGED + timedelta(days=1), 50.0, 42.0)
        a_day(session, held, JUDGED + timedelta(days=3), (done - 50.0) / 2, 44.0)
        a_day(session, held, JUDGED + timedelta(days=5), (done - 50.0) / 2, 46.0)
        a_day(session, held, JUDGED + timedelta(days=6), 0.0, 45.0)


def ok(response: Any) -> dict[str, Any]:
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def written(api: TestClient) -> dict[str, Any]:
    report: dict[str, Any] = ok(api.post(RUN))["report"]
    return report


def generate(api: TestClient, **body: Any) -> Any:
    return api.post(GENERATE, json={"week_start": TODAY.isoformat(), **body})


def plans(engine: Engine) -> list[Plan]:
    with Session(engine) as session:
        return list(session.scalars(select(Plan).order_by(Plan.made_at, Plan.id)))


def first_week_of(answer: dict[str, Any]) -> dict[str, Any]:
    first: dict[str, Any]
    (first,) = [one for one in answer["plan"]["weeks"] if one["generated"]]
    return first


def short_levels(engine: Engine, monday: date) -> list[int | None]:
    """The levels of the short intervals in the newest plan of the week of `monday`."""
    with Session(engine) as session:
        plan = session.scalars(
            select(Plan)
            .where(Plan.week_start == monday)
            .order_by(Plan.made_at.desc(), Plan.id.desc())
            .limit(1)
        ).one()
        return list(
            session.scalars(
                select(PlannedSession.level)
                .join(PlanWeek, PlanWeek.id == PlannedSession.plan_week_id)
                .where(
                    PlanWeek.plan_id == plan.id,
                    PlanWeek.week_start == monday,
                    PlannedSession.template_id == SHORT,
                )
            )
        )


# --- F: a made-up athlete, end to end --------------------------------------------------------


def test_the_report_says_the_raise_is_held_and_the_template_advances(
    api: TestClient, engine: Engine
) -> None:
    the_history(engine, a_ready(engine))

    report = written(api)

    assert report["load"]["verdict"] == "above"
    assert report["load"]["ratio"] == pytest.approx(1.2)
    basis, *templates = report["changes"]
    assert (basis["rule"], basis["raise_held"], basis["reference_load"]) == (
        "raise_held",
        True,
        240.0,
    )
    (short,) = [one for one in templates if one["template_id"] == SHORT]
    assert (short["rule"], short["level"], short["after"]) == ("advances", 1, 2)
    assert short["name"] == "Short intervals"
    assert report["levels"] == {SHORT: 2}


def test_the_report_names_no_template_when_its_file_is_no_longer_installed(
    api: TestClient, engine: Engine
) -> None:
    the_history(engine, a_ready(engine))
    report = written(api)
    with Session(engine) as session, session.begin():
        session.execute(
            update(AdaptationReport)
            .where(AdaptationReport.id == uuid.UUID(report["id"]))
            .values(methodology_hash="ab" * 32)
        )

    shown = planning(api)["report"]

    assert {one["name"] for one in shown["changes"] if one["part"] == "template"} == {None}
    assert shown["changes"] != report["changes"]


def test_generate_from_the_report_follows_it_and_made_from_says_so(
    api: TestClient, engine: Engine, clock: Clock
) -> None:
    the_history(engine, a_ready(engine))
    report = written(api)

    answer = ok(generate(api, report=report["id"]))

    first = first_week_of(answer)
    made_from = answer["plan"]["made_from"]
    # The raise held: the build week aims at the reference load itself, 240, not 240 x
    # 1.06; neither the ramp (543) nor the ceiling cuts it.
    assert (first["kind"], first["set_by"]) == ("build", "progression")
    assert first["target_load"] == made_from["reference_load"] == 240.0
    assert made_from["adaptation"] == {
        "report": {"id": report["id"], "week_start": "2027-01-11", "made_at": report["made_at"]},
        "changes": [
            {"part": "basis", "rule": "raise_held", "sentence": BASIS_SENTENCES["raise_held"]},
            {
                "part": "template",
                "rule": "advances",
                "sentence": LEVEL_SENTENCES["advances"],
                "template_id": SHORT,
                "name": "Short intervals",
                "level": 1,
                "after": 2,
            },
        ],
    }
    # The short intervals of the week made stand at the level after.
    assert short_levels(engine, TODAY)
    assert set(short_levels(engine, TODAY)) == {2}
    # The same request again answers the stored plan, later the same morning.
    clock.now = NOW + timedelta(minutes=30)
    assert ok(generate(api, report=report["id"])) == answer
    assert len(plans(engine)) == 4
    assert ok(api.get(PLAN)) == answer


def test_a_brief_that_sets_the_load_and_the_keys_level_wins_and_made_from_lists_neither(
    api: TestClient, engine: Engine
) -> None:
    the_history(engine, a_ready(engine))
    report = written(api)

    answer = ok(
        generate(
            api,
            report=report["id"],
            brief={"load": 200.0, "keys": [{"template": SHORT, "level": 1}]},
        )
    )

    first = first_week_of(answer)
    assert (first["target_load"], first["set_by"]) == (200.0, "brief")
    assert answer["plan"]["made_from"]["adaptation"] == {
        "report": {"id": report["id"], "week_start": "2027-01-11", "made_at": report["made_at"]},
        "changes": [],
    }
    assert set(short_levels(engine, TODAY)) == {1}


def test_without_the_report_generate_still_follows_the_rules(
    api: TestClient, engine: Engine
) -> None:
    """Pick 1a: Generate always follows the weekly rules; the report's id only confirms."""
    the_history(engine, a_ready(engine))

    answer = ok(generate(api))

    assert first_week_of(answer)["target_load"] == 240.0
    adaptation = answer["plan"]["made_from"]["adaptation"]
    assert adaptation["report"] is None
    assert [one["rule"] for one in adaptation["changes"]] == ["raise_held", "advances"]


def test_a_week_within_its_target_raises_as_before(api: TestClient, engine: Engine) -> None:
    # 200 of 200: within. The build week aims at 200 x 1.06.
    the_history(engine, a_ready(engine), done=200.0)

    answer = ok(generate(api))

    assert first_week_of(answer)["target_load"] == pytest.approx(212.0)
    assert [one["rule"] for one in answer["plan"]["made_from"]["adaptation"]["changes"]] == [
        "advances"
    ]


def test_the_briefs_options_give_the_level_generate_would_take(
    api: TestClient, engine: Engine
) -> None:
    the_history(engine, a_ready(engine))

    options = ok(api.get(BRIEF, params={"week_start": TODAY.isoformat()}))

    levels = {one["id"]: one["level"] for one in options["keys"]["templates"]}
    assert levels[SHORT] == 2


# --- B: the reading --------------------------------------------------------------------------


def test_with_nothing_acting_the_plan_made_is_the_plan_made_before_this_step(
    api: TestClient, engine: Engine
) -> None:
    """No template advances (the key sessions ridden are one) and the week before is
    within its target: the plan made reads the levels and the raise it read before this
    step, so its copy is that copy and its first week that week."""
    athlete = a_ready(engine)
    a_generated_week(engine, athlete, JUDGED, target=200.0)
    ridden(engine, athlete, JUDGED + timedelta(days=1))
    with Session(engine) as session, session.begin():
        held = session.get_one(Athlete, athlete.id)
        a_day(session, held, JUDGED + timedelta(days=1), 200.0, 44.0)
        a_day(session, held, JUDGED + timedelta(days=6), 0.0, 45.0)
        installed: Installed = api.app.state.methodologies  # type: ignore[attr-defined]
        before = what_generate_reads(
            session, held, installed, shipped_threshold_tests(), NOW
        ).inputs
    assert before is not None

    answer = ok(generate(api))

    (plan,) = [one for one in plans(engine) if one.week_start == TODAY]
    assert plan.parameters["rules_changed"] == []
    assert "raise_held" not in plan.parameters
    assert plan.parameters["levels"] == dict(before.levels) == {SHORT: 1}
    assert plan.parameters["reference_load"] == before.reference_load
    assert first_week_of(answer)["target_load"] == pytest.approx(200.0 * 1.06)


def test_get_plan_does_not_read_the_rules(api: TestClient, engine: Engine) -> None:
    """The page's own read never reads the rules: the matching's read of the activities is
    theirs alone, and GET /plan sends none, nor reads a report."""
    the_history(engine, a_ready(engine))
    written(api)
    used: Engine = api.app.state.engine  # type: ignore[attr-defined]
    with statements(used) as made:
        ok(generate(api))
    with statements(used) as heard:
        ok(api.get(PLAN))

    assert heard
    assert not any("FROM activity" in one or "adaptation_report" in one for one in heard)
    assert any("FROM activity" in one for one in made)


# --- D: the report's id on Generate ----------------------------------------------------------


def refused_with_the_report_sentence(api: TestClient, engine: Engine, report: Any) -> None:
    before = len(plans(engine))
    response = generate(api, report=report)
    assert response.status_code == 409, response.text
    assert response.json() == {"detail": NOT_THE_REPORT.removesuffix(".")}
    assert len(plans(engine)) == before


def test_an_older_report_of_the_week_is_refused(
    api: TestClient, engine: Engine, clock: Clock
) -> None:
    athlete = a_ready(engine)
    the_history(engine, athlete)
    older = written(api)
    # A ride synced late makes the next report another.
    ridden(engine, athlete, JUDGED + timedelta(days=2), at=18)
    clock.now = NOW + timedelta(minutes=10)
    newer = written(api)
    assert newer["id"] != older["id"]

    refused_with_the_report_sentence(api, engine, older["id"])
    assert generate(api, report=newer["id"]).status_code == 200


def test_a_report_of_another_week_is_refused(api: TestClient, engine: Engine, clock: Clock) -> None:
    athlete = a_ready(engine)
    the_history(engine, athlete)
    # A week earlier, the week of 4 January was judged.
    clock.now = NOW - timedelta(days=7)
    earlier = written(api)
    assert earlier["week_start"] == "2027-01-04"
    clock.now = NOW

    refused_with_the_report_sentence(api, engine, earlier["id"])


def test_another_athletes_report_is_refused(api: TestClient, engine: Engine) -> None:
    athlete = a_ready(engine)
    the_history(engine, athlete)
    report = written(api)
    with Session(engine) as session, session.begin():
        other = Athlete(name="Another made-up athlete", timezone="America/Sao_Paulo")
        session.add(other)
        session.flush()
        session.execute(
            update(AdaptationReport)
            .where(AdaptationReport.id == uuid.UUID(report["id"]))
            .values(athlete_id=other.id)
        )

    refused_with_the_report_sentence(api, engine, report["id"])


def test_an_unknown_report_is_refused(api: TestClient, engine: Engine) -> None:
    the_history(engine, a_ready(engine))
    written(api)

    refused_with_the_report_sentence(api, engine, str(uuid.uuid4()))


def test_the_report_is_checked_right_after_the_week(api: TestClient, engine: Engine) -> None:
    the_history(engine, a_ready(engine))
    report = written(api)

    # Another week: the week's sentence first.
    response = api.post(GENERATE, json={"week_start": "2027-01-25", "report": report["id"]})
    assert response.status_code == 409
    assert response.json()["detail"] != NOT_THE_REPORT.removesuffix(".")
    # The report's before what is missing: a sync too old.
    with Session(engine) as session, session.begin():
        session.execute(
            update(SyncState).values(last_succeeded_at=datetime(2026, 1, 1, tzinfo=UTC))
        )
    refused_with_the_report_sentence(api, engine, str(uuid.uuid4()))


# --- E: the read for Planning ----------------------------------------------------------------


def planning(api: TestClient) -> dict[str, Any]:
    return ok(api.get(PLANNING))


def test_planning_refuses_without_an_athlete(api: TestClient) -> None:
    response = api.get(PLANNING)
    assert response.status_code == 409
    assert response.json() == {"detail": NO_ATHLETE}
    assert response.headers["cache-control"] == "no-store"


def test_planning_needs_the_session(migrated_database: str) -> None:
    app = create_app(make_settings(database_url=migrated_database))
    with TestClient(app) as client:
        assert client.get(PLANNING).status_code == 401


def test_planning_without_a_methodology(api: TestClient, engine: Engine) -> None:
    athlete = a_ready(engine)
    with Session(engine) as session, session.begin():
        session.execute(
            update(PlanningSetting)
            .where(PlanningSetting.athlete_id == athlete.id)
            .values(methodology_id=None)
        )

    answer = planning(api)

    assert answer["nothing"] == {
        "case": "no_methodology",
        "sentence": PLANNING_NOTHING["no_methodology"],
    }
    assert PLANNING_NOTHING["no_methodology"] == f"{NO_METHODOLOGY}."
    assert (answer["report"], answer["next"], answer["today"]) == (None, None, "2027-01-18")


def test_planning_when_the_week_judged_was_never_generated(api: TestClient, engine: Engine) -> None:
    a_ready(engine)

    answer = planning(api)

    assert answer["nothing"] == {
        "case": "not_generated",
        "sentence": f"{NOT_GENERATED}.",
    }
    assert (answer["report"], answer["next"]) == (None, None)


def test_planning_when_the_report_is_not_written_yet_writes_nothing(
    api: TestClient, engine: Engine
) -> None:
    the_history(engine, a_ready(engine))

    answer = planning(api)

    assert answer["nothing"] == {"case": "not_written", "sentence": PLANNING_NOTHING["not_written"]}
    with Session(engine) as session:
        assert session.scalars(select(AdaptationReport)).all() == []


def next_of(api: TestClient) -> dict[str, Any] | None:
    answer = planning(api)
    found: dict[str, Any] | None = answer["next"]
    return found


def test_a_report_waiting_is_answered_and_generate_makes_its_next_week(
    api: TestClient, engine: Engine
) -> None:
    the_history(engine, a_ready(engine))
    report = written(api)

    answer = planning(api)

    assert answer["report"] == report
    assert answer["nothing"] is None
    assert answer["next"] == {"case": "generates", "sentence": PLANNING_NEXT["generates"]}


def test_after_generate_from_the_report_its_next_week_is_made(
    api: TestClient, engine: Engine
) -> None:
    the_history(engine, a_ready(engine))
    report = written(api)
    ok(generate(api, report=report["id"]))

    assert next_of(api) == {"case": "made", "sentence": PLANNING_NEXT["made"]}


def test_a_week_planned_otherwise_and_begun_is_said(api: TestClient, engine: Engine) -> None:
    """Pick 2a: the report changes nothing in a week that has begun, and says so."""
    the_history(engine, a_ready(engine))
    ok(generate(api))
    written(api)

    assert next_of(api) == {"case": "begun", "sentence": PLANNING_NEXT["begun"]}


def test_a_week_under_way_never_generated_has_passed(
    api: TestClient, engine: Engine, clock: Clock
) -> None:
    the_history(engine, a_ready(engine))
    clock.now = NOW + timedelta(days=1)
    with Session(engine) as session, session.begin():
        session.execute(update(SyncState).values(last_succeeded_at=clock.now))
    written(api)

    assert next_of(api) == {"case": "passed", "sentence": PLANNING_NEXT["passed"]}


def test_on_sunday_the_week_judged_is_this_week_and_generate_makes_the_next(
    api: TestClient, engine: Engine, clock: Clock
) -> None:
    athlete = a_ready(engine)
    the_history(engine, athlete)
    # Sunday the 17th at 20:00 in São Paulo.
    clock.now = datetime(2027, 1, 17, 23, 0, tzinfo=UTC)
    report = written(api)

    answer = planning(api)

    assert (answer["today"], report["week_start"]) == ("2027-01-17", "2027-01-11")
    assert answer["next"] == {"case": "generates", "sentence": PLANNING_NEXT["generates"]}


def test_two_athletes_do_not_see_each_others_report(api: TestClient, engine: Engine) -> None:
    athlete = a_ready(engine)
    the_history(engine, athlete)
    report = written(api)
    # The report stored as another athlete's, created after: the athlete read is the first.
    with Session(engine) as session, session.begin():
        other = Athlete(name="Another made-up athlete", timezone="America/Sao_Paulo")
        session.add(other)
        session.flush()
        session.execute(
            update(AdaptationReport)
            .where(AdaptationReport.id == uuid.UUID(report["id"]))
            .values(athlete_id=other.id)
        )

    answer = planning(api)

    assert answer["report"] is None
    assert answer["nothing"] == {"case": "not_written", "sentence": PLANNING_NOTHING["not_written"]}


def wellness(engine: Engine, athlete: Athlete, days: dict[int, Values]) -> None:
    with Session(engine) as session, session.begin():
        for back, values in days.items():
            session.add(
                WellnessDay(
                    athlete_id=athlete.id,
                    local_date=TODAY - timedelta(days=back),
                    hrv=values.get("hrv"),
                    resting_hr=values.get("resting_hr"),
                    sleep_seconds=values.get("sleep_seconds"),
                )
            )


def amber() -> dict[int, Values]:
    days = history()
    days[0]["resting_hr"] = 52
    return days


def red() -> dict[int, Values]:
    days = amber()
    days[0]["hrv"] = ln(2.0)
    return days


@pytest.mark.parametrize(
    ("state", "days"),
    [
        ("green", history()),
        ("amber", amber()),
        ("red", red()),
        ("not_enough_data", {0: {"hrv": ln(4.0), "resting_hr": 50}}),
        ("no_recent_data", {}),
    ],
)
def test_readiness_is_the_calendars_in_each_state(
    api: TestClient, engine: Engine, state: str, days: dict[int, Values]
) -> None:
    athlete = a_ready(engine)
    wellness(engine, athlete, days)
    # Another athlete's days are not read.
    with Session(engine, expire_on_commit=False) as session, session.begin():
        other = Athlete(name="Another made-up athlete", timezone="America/Sao_Paulo")
        session.add(other)
    wellness(engine, other, red())

    found = planning(api)["readiness"]

    calendar = ok(api.get(CALENDAR, params={"from": "2027-01-18", "to": "2027-01-18"}))
    assert found == calendar["readiness"]
    assert found["state"] == state


# --- C: the copy and Made from ---------------------------------------------------------------


def test_a_plan_stored_before_this_step_still_answers_for_the_same_inputs(
    api: TestClient, engine: Engine, clock: Clock
) -> None:
    """A copy with none of the step's keys, as a plan stored before it: Made from says
    nothing of the rules, and the same request answers that plan and stores nothing."""
    the_history(engine, a_ready(engine), done=200.0)
    ok(generate(api))
    with Session(engine) as session, session.begin():
        (plan,) = session.scalars(select(Plan).where(Plan.week_start == TODAY))
        old = {
            name: value
            for name, value in plan.parameters.items()
            if name not in ("rules_changed", "adaptation_report")
        }
        assert "raise_held" not in old
        plan.parameters = old
    shown = ok(api.get(PLAN))
    assert shown["plan"]["made_from"]["adaptation"] is None
    clock.now = NOW + timedelta(minutes=5)

    assert ok(generate(api)) == shown
    assert len(plans(engine)) == 4


def test_made_from_names_no_template_when_its_file_is_no_longer_installed(
    api: TestClient, engine: Engine
) -> None:
    the_history(engine, a_ready(engine))
    ok(generate(api))
    with Session(engine) as session, session.begin():
        session.execute(
            update(Plan).where(Plan.week_start == TODAY).values(methodology_hash="ab" * 32)
        )

    (advances,) = [
        one
        for one in ok(api.get(PLAN))["plan"]["made_from"]["adaptation"]["changes"]
        if one["part"] == "template"
    ]

    assert (advances["template_id"], advances["name"]) == (SHORT, None)


# --- a locked session survives the weekly side (stage 4, "Done when") ------------------------


def row_of(engine: Engine, session_id: uuid.UUID) -> dict[str, Any]:
    """Every column of the stored session, its steps among them."""
    with Session(engine) as session:
        row = session.get_one(PlannedSession, session_id)
        return {one.key: getattr(row, one.key) for one in inspect(PlannedSession).column_attrs}


def test_nothing_that_follows_the_report_changes_a_week_that_holds_a_locked_session(
    api: TestClient, engine: Engine, clock: Clock
) -> None:
    """The report's run writes no week, and Generate, with the report's id or without it,
    refuses a week that holds a locked session (`HOLDS_LOCKED`, `what_generate_answers`):
    the locked session's row, its steps among its columns, is as it was."""
    athlete = a_ready(engine)
    the_history(engine, athlete)
    # The week of the 18th generated already, its key session locked by hand. Sunday the
    # 17th at 20:00 in São Paulo: the week judged is the 11th's, and the week Generate
    # makes is the 18th's, not begun.
    locked = a_generated_week(engine, athlete, TODAY, target=250.0)
    edited(engine, locked, locked=True)
    clock.now = datetime(2027, 1, 17, 23, 0, tzinfo=UTC)
    before = row_of(engine, locked)
    stored = len(plans(engine))

    report = written(api)

    assert report["next_week"] == TODAY.isoformat()
    assert [one["rule"] for one in report["changes"]] == ["raise_held", "holds", "advances"]
    for body in ({"report": report["id"]}, {"report": report["id"], "replace": True}, {}):
        response = generate(api, **body)
        assert response.status_code == 409, response.text
        assert response.json() == {"detail": HOLDS_LOCKED.removesuffix(".")}
    assert row_of(engine, locked) == before
    assert len(plans(engine)) == stored
