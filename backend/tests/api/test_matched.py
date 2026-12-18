"""The match in three answers (spec 13.1; step 2 of stage 4): `GET /calendar`, the page of a
planned session and the page of an activity, all from `app.api.matched`.

Every session and ride is made up. The athlete lives in São Paulo, three hours behind UTC.
It is noon on Tuesday 1 December 2026 there, so every day of the week of Monday 23
November is over and the day after each has passed too: a session with no pair is missed.

The week, and what each pair works out to by hand:

- Mon 23, a run of 3,600 s and load 40, and a run with no time and no load: a pair with no
  ratio, so no class.
- Tue 24, "Short intervals", a ride of 3,780 s and load 72.5, and a ride of 3,600 s and our
  load 61.5 started at 09:05:12 UTC, 06:05 on the athlete's clock: 3,600 / 3,780 =
  0.952380952... -> 0.952381; 61.5 / 72.5 = 0.848275862... -> 0.848276; both within 80 to
  120%, done as planned. A copy set aside the same morning is never read.
- Wed 25, a run of 3,600 s and load 50, and a run of 1,800 s and Intervals.icu's load 25:
  0.5 and 0.5, partial. Yoga the same day, sport `other`, is never read.
- Thu 26, a ride of 3,600 s and load 50, and a ride of 5,400 s and load 80: 1.5 and 1.6,
  exceeded. A swim the same day, with no swim planned near it, is unplanned.
- Fri 27, a ride of 3,600 s and load 50 with no ride that day; a ride on Sat 28 of 3,600 s
  and load 50 carries it out on the adjacent day: 1.0 and 1.0, done as planned. A run at
  18:00, skipped: neither paired nor missed.
- Sat 28, a swim of 1,800 s and load 30, with no swim near it: missed.
- Sun 29, a ride of 7,200 s and load 120 with no ride that day; a ride on Mon 30, in the
  next week, of 6,300 s and load 90 carries it out: 0.875 and 0.75, partial, a pair across
  the edge of the week.
"""

import itertools
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event
from sqlalchemy.orm import Session

from app.api.matched import calendar_matching
from app.athlete.compute import MODEL_VERSION
from app.chat.tool import Tool, ToolContext
from app.chat.tools.activity import GET_ACTIVITY
from app.chat.tools.planned_session import GET_PLANNED_SESSION
from app.chat.tools.week import GET_WEEK
from app.db.models import Activity, Athlete
from app.main import create_app
from app.planner.model import PlannedStep, Snapshot
from tests.api.made_up_plans import Made, edited, ftp_step, store_plan
from tests.chat.tools.test_week import as_the_tool
from tests.conftest import TEST_PASSWORD, make_settings
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

CALENDAR = "/api/v1/calendar"
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
MON = date(2026, 11, 23)
THE_WEEK = {"from": "2026-11-25", "to": "2026-11-25"}
NEXT_WEEK = {"from": "2026-12-01", "to": "2026-12-01"}

_numbers = itertools.count(300001)


@pytest.fixture
def api(migrated_database: str) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: NOW
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(
            name="Made-up Athlete", intervals_athlete_id="i0001", timezone="America/Sao_Paulo"
        )
        session.add(athlete)
    return athlete


def day(offset: int) -> date:
    return MON + timedelta(days=offset)


# The thresholds every made-up session was made with.
THRESHOLDS = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=100.0)


def one_step(sport: str, seconds: int) -> PlannedStep:
    """One easy step of the sport's anchor, its ends worked out by hand from `THRESHOLDS`."""
    if sport == "bike":
        return ftp_step("work", seconds, (0.56, 0.75), (140, 188))
    if sport == "run":
        # 270 / 0.9 = 300 and 270 / 0.8 = 337.5 -> 338 s/km.
        return PlannedStep(
            kind="work",
            seconds=seconds,
            anchor="threshold_pace",
            range=(0.8, 0.9),
            power_equivalent=None,
            resolved=(300, 338),
        )
    # 100 + 4 = 104 and 100 + 8 = 108 s per 100 m.
    return PlannedStep(
        kind="work",
        seconds=seconds,
        anchor="css",
        range=(4.0, 8.0),
        power_equivalent=None,
        resolved=(104, 108),
    )


def made(offset: int, at: str, title: str, seconds: int, load: float, sport: str) -> Made:
    return Made(
        day(offset),
        time.fromisoformat(at),
        title,
        load,
        one_step(sport, seconds),
        sport=sport,
        environment={"bike": "trainer", "run": "outdoor", "swim": "pool"}[sport],
        snapshot=THRESHOLDS,
    )


def ride(engine: Engine, athlete: Athlete, offset: int, utc: str, **values: Any) -> uuid.UUID:
    """An activity on the athlete's day `offset` from Monday, started at `utc` that day in
    UTC (three hours later than on the athlete's clock)."""
    values.setdefault("intervals_id", f"i{next(_numbers)}")
    values.setdefault("sport", "bike")
    values.setdefault("type", "VirtualRide")
    with Session(engine, expire_on_commit=False) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            start_time=datetime.combine(day(offset), time.fromisoformat(utc), tzinfo=UTC),
            local_date=day(offset),
            raw={},
            **values,
        )
        session.add(activity)
    return activity.id


class Week:
    """The ids of the made-up week."""

    def __init__(self, engine: Engine, athlete: Athlete) -> None:
        (
            self.mon,
            self.tue,
            self.wed,
            self.thu,
            self.fri,
            self.fri_skipped,
            self.sat,
            self.sun,
        ) = store_plan(
            engine,
            athlete.id,
            MON,
            [
                made(0, "07:00", "Easy run", 3600, 40.0, "run"),
                made(1, "17:00", "Short intervals", 3780, 72.5, "bike"),
                made(2, "07:00", "Steady run", 3600, 50.0, "run"),
                made(3, "07:00", "Endurance ride", 3600, 50.0, "bike"),
                made(4, "07:00", "Easy ride", 3600, 50.0, "bike"),
                made(4, "18:00", "Skipped run", 1800, 20.0, "run"),
                made(5, "07:00", "Easy swim", 1800, 30.0, "swim"),
                made(6, "09:00", "Long ride", 7200, 120.0, "bike"),
            ],
            made_at=datetime(2026, 11, 20, 12, 0, tzinfo=UTC),
        )
        edited(engine, self.fri_skipped, status="skipped")
        # No time and no load.
        self.mon_run = ride(engine, athlete, 0, "10:00", sport="run", type="Run")
        self.tue_ride = ride(
            engine,
            athlete,
            1,
            "09:05:12",
            name="Sweet spot on the trainer",
            moving_seconds=3600,
            load=61.5,
            model_version=MODEL_VERSION,
            intervals_load=58,
        )
        self.tue_copy = ride(
            engine,
            athlete,
            1,
            "09:05:30",
            moving_seconds=3590,
            intervals_load=57,
            is_canonical=False,
        )
        self.wed_run = ride(
            engine,
            athlete,
            2,
            "10:00",
            sport="run",
            type="Run",
            moving_seconds=1800,
            intervals_load=25,
        )
        self.wed_yoga = ride(
            engine, athlete, 2, "20:00", sport="other", type="Yoga", moving_seconds=3600
        )
        self.thu_ride = ride(engine, athlete, 3, "10:00", moving_seconds=5400, intervals_load=80)
        self.thu_swim = ride(
            engine,
            athlete,
            3,
            "21:00",
            sport="swim",
            type="Swim",
            moving_seconds=1800,
            intervals_load=30,
            name="Evening swim",
        )
        self.sat_ride = ride(
            engine,
            athlete,
            5,
            "10:00",
            name="Saturday spin",
            moving_seconds=3600,
            intervals_load=50,
        )
        # Elapsed time only: the time from start to finish counts.
        self.next_mon_ride = ride(
            engine,
            athlete,
            7,
            "10:00",
            name="Monday long ride",
            elapsed_seconds=6300,
            intervals_load=90,
        )


def match(
    session_id: uuid.UUID,
    session_day: date,
    session_title: str,
    activity_id: uuid.UUID,
    activity_day: date,
    activity_name: str | None,
    kind: str | None,
    adjacent: bool,
    time_ratio: float | None,
    load_ratio: float | None,
) -> dict[str, Any]:
    return {
        "session_id": str(session_id),
        "session_day": session_day.isoformat(),
        "session_title": session_title,
        "activity_id": str(activity_id),
        "activity_day": activity_day.isoformat(),
        "activity_name": activity_name,
        "kind": kind,
        "adjacent": adjacent,
        "time_ratio": time_ratio,
        "load_ratio": load_ratio,
    }


# --- GET /calendar ---------------------------------------------------------------------------


def test_the_calendar_gives_every_pair_missed_and_unplanned(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)
    answer = api.get(CALENDAR, params=THE_WEEK).json()

    assert answer["matches"] == [
        match(week.mon, day(0), "Easy run", week.mon_run, day(0), None, None, False, None, None),
        match(
            week.tue,
            day(1),
            "Short intervals",
            week.tue_ride,
            day(1),
            "Sweet spot on the trainer",
            "done_as_planned",
            False,
            0.952381,
            0.848276,
        ),
        match(
            week.wed, day(2), "Steady run", week.wed_run, day(2), None, "partial", False, 0.5, 0.5
        ),
        match(
            week.thu,
            day(3),
            "Endurance ride",
            week.thu_ride,
            day(3),
            None,
            "exceeded",
            False,
            1.5,
            1.6,
        ),
        match(
            week.fri,
            day(4),
            "Easy ride",
            week.sat_ride,
            day(5),
            "Saturday spin",
            "done_as_planned",
            True,
            1.0,
            1.0,
        ),
        # Across the edge: the ride is on Monday 30, outside the week answered.
        match(
            week.sun,
            day(6),
            "Long ride",
            week.next_mon_ride,
            day(7),
            "Monday long ride",
            "partial",
            True,
            0.875,
            0.75,
        ),
    ]
    assert answer["missed"] == [str(week.sat)]
    # Not the copy set aside, not the yoga, not the ride of the next week.
    assert answer["unplanned"] == [str(week.thu_swim)]


def test_a_pair_across_the_edge_is_given_from_the_week_of_its_activity(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)
    answer = api.get(CALENDAR, params=NEXT_WEEK).json()

    assert answer["matches"] == [
        match(
            week.sun,
            day(6),
            "Long ride",
            week.next_mon_ride,
            day(7),
            "Monday long ride",
            "partial",
            True,
            0.875,
            0.75,
        )
    ]
    # Its week was not generated: nothing is missed nor unplanned.
    assert (answer["missed"], answer["unplanned"]) == ([], [])


def test_the_marks_are_for_today(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """On Saturday 28 November Friday is over, so its ride takes Saturday's; the swim of
    today is not missed yet, and Sunday's ride is still to come."""
    week = Week(engine, athlete)
    api.app.state.clock = lambda: datetime(2026, 11, 28, 15, 0, tzinfo=UTC)  # type: ignore[attr-defined]
    answer = api.get(CALENDAR, params=THE_WEEK).json()

    assert [one["session_id"] for one in answer["matches"]] == [
        str(one) for one in (week.mon, week.tue, week.wed, week.thu, week.fri)
    ]
    assert answer["missed"] == []
    assert answer["unplanned"] == [str(week.thu_swim)]


def test_before_the_first_sync_there_is_no_match(api: TestClient) -> None:
    answer = api.get(CALENDAR, params=THE_WEEK).json()
    assert (answer["matches"], answer["missed"], answer["unplanned"]) == ([], [], [])


@contextmanager
def statements(engine: Engine) -> Iterator[list[str]]:
    heard: list[str] = []

    def counted(*args: Any) -> None:
        heard.append(args[2])

    event.listen(engine, "before_cursor_execute", counted)
    try:
        yield heard
    finally:
        event.remove(engine, "before_cursor_execute", counted)


def test_the_calendars_match_reads_three_queries_and_one_a_side_outside(
    engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)
    with Session(engine) as session:
        found = session.get_one(Athlete, athlete.id)
        sessions = (week.mon, week.tue, week.wed, week.thu, week.fri, week.sat, week.sun)
        titles = dict.fromkeys(sessions, "made up")
        activities = (
            week.mon_run,
            week.tue_ride,
            week.wed_run,
            week.thu_ride,
            week.thu_swim,
            week.sat_ride,
        )
        names: dict[uuid.UUID, str | None] = dict.fromkeys(activities)
        with statements(engine) as inside:
            calendar_matching(
                session, found, day(0), day(6), today=NOW.date(), titles=titles, names=names
            )
        with statements(engine) as both:
            calendar_matching(session, found, day(0), day(6), today=NOW.date(), titles={}, names={})
    # The matching's three; the ride of Monday 30 is outside, read in one more.
    assert len(inside) == 4
    # Every half read: one more a side.
    assert len(both) == 5
    assert all(one.lstrip().upper().startswith("SELECT") for one in inside + both)


# --- GET /plan/sessions/{id} -------------------------------------------------------------------


def session_page(api: TestClient, session_id: uuid.UUID) -> dict[str, Any]:
    answer = api.get(f"/api/v1/plan/sessions/{session_id}")
    assert answer.status_code == 200, answer.text
    page: dict[str, Any] = answer.json()
    return page


def test_a_planned_sessions_page_gives_what_was_done(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)

    tue = session_page(api, week.tue)
    assert (tue["done"], tue["missed"]) == (
        {
            "activity_id": str(week.tue_ride),
            "activity_day": "2026-11-24",
            "activity_name": "Sweet spot on the trainer",
            "start": "06:05",
            "seconds": 3600,
            "load": 61.5,
            "load_source": "ours",
            "kind": "done_as_planned",
            "adjacent": False,
            "time_ratio": 0.952381,
            "load_ratio": 0.848276,
            # Not a key session: nothing of its work (step 3 of stage 4).
            "work": None,
            "work_unmeasured": None,
            "ceiling": None,
            "ceiling_unchecked": None,
        },
        False,
    )
    assert session_page(api, week.wed)["done"]["kind"] == "partial"
    thu = session_page(api, week.thu)["done"]
    assert (thu["kind"], thu["load_source"], thu["load"]) == ("exceeded", "intervals", 80.0)
    fri = session_page(api, week.fri)["done"]
    assert (fri["activity_id"], fri["activity_day"], fri["adjacent"], fri["start"]) == (
        str(week.sat_ride),
        "2026-11-28",
        True,
        "07:00",
    )
    sun = session_page(api, week.sun)["done"]
    assert (sun["activity_day"], sun["seconds"], sun["kind"]) == ("2026-11-30", 6300, "partial")
    mon = session_page(api, week.mon)["done"]
    assert (mon["kind"], mon["seconds"], mon["load"], mon["load_source"]) == (
        None,
        None,
        None,
        None,
    )
    assert (mon["time_ratio"], mon["load_ratio"]) == (None, None)


def test_a_missed_and_a_skipped_session(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    week = Week(engine, athlete)
    sat = session_page(api, week.sat)
    assert (sat["done"], sat["missed"]) == (None, True)
    skipped = session_page(api, week.fri_skipped)
    assert skipped["skipped"] is True
    assert (skipped["done"], skipped["missed"]) == (None, False)


def test_a_session_still_open_has_neither(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)
    # Saturday 28 November: the swim of today is not missed yet.
    api.app.state.clock = lambda: datetime(2026, 11, 28, 15, 0, tzinfo=UTC)  # type: ignore[attr-defined]
    sat = session_page(api, week.sat)
    assert (sat["done"], sat["missed"]) == (None, False)


def test_a_session_of_an_older_plan_is_still_not_found(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)
    store_plan(
        engine,
        athlete.id,
        MON,
        [made(1, "17:00", "Short intervals", 3780, 72.5, "bike")],
        made_at=datetime(2026, 11, 21, 12, 0, tzinfo=UTC),
    )
    assert api.get(f"/api/v1/plan/sessions/{week.tue}").status_code == 404


# --- GET /activities/{id} ------------------------------------------------------------------------


def activity_page(api: TestClient, activity_id: uuid.UUID) -> dict[str, Any]:
    answer = api.get(f"/api/v1/activities/{activity_id}")
    assert answer.status_code == 200, answer.text
    page: dict[str, Any] = answer.json()
    return page


def test_an_activitys_page_gives_what_was_planned(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)

    tue = activity_page(api, week.tue_ride)
    assert (tue["planned"], tue["unplanned"]) == (
        {
            "session_id": str(week.tue),
            "session_day": "2026-11-24",
            "session_title": "Short intervals",
            "start": "17:00",
            "seconds": 3780,
            "load": 72.5,
            "kind": "done_as_planned",
            "adjacent": False,
            "time_ratio": 0.952381,
            "load_ratio": 0.848276,
        },
        False,
    )
    sat = activity_page(api, week.sat_ride)["planned"]
    assert (sat["session_id"], sat["session_day"], sat["adjacent"]) == (
        str(week.fri),
        "2026-11-27",
        True,
    )
    # Across the edge: the session is in the week before.
    nxt = activity_page(api, week.next_mon_ride)["planned"]
    assert (nxt["session_title"], nxt["session_day"], nxt["kind"]) == (
        "Long ride",
        "2026-11-29",
        "partial",
    )
    assert activity_page(api, week.mon_run)["planned"]["kind"] is None
    assert activity_page(api, week.wed_run)["planned"]["kind"] == "partial"
    assert activity_page(api, week.thu_ride)["planned"]["kind"] == "exceeded"


def test_an_unplanned_activity_a_copy_and_another_sport(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)
    swim = activity_page(api, week.thu_swim)
    assert (swim["planned"], swim["unplanned"]) == (None, True)
    for one in (week.tue_copy, week.wed_yoga):
        page = activity_page(api, one)
        assert (page["planned"], page["unplanned"]) == (None, False)


def test_an_activity_gone_from_intervals_is_still_not_found(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)
    with Session(engine) as session, session.begin():
        session.get_one(Activity, week.tue_ride).deleted_at = NOW
    assert api.get(f"/api/v1/activities/{week.tue_ride}").status_code == 404


# --- the three agree ---------------------------------------------------------------------------


def test_the_three_answers_agree_on_a_pair(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)
    calendar = api.get(CALENDAR, params=THE_WEEK).json()["matches"]
    shared = ("kind", "adjacent", "time_ratio", "load_ratio")
    for one in calendar:
        done = session_page(api, uuid.UUID(one["session_id"]))["done"]
        planned = activity_page(api, uuid.UUID(one["activity_id"]))["planned"]
        assert {key: one[key] for key in shared} == {key: done[key] for key in shared}
        assert {key: one[key] for key in shared} == {key: planned[key] for key in shared}
        assert (done["activity_id"], done["activity_day"], done["activity_name"]) == (
            one["activity_id"],
            one["activity_day"],
            one["activity_name"],
        )
        assert (planned["session_id"], planned["session_day"], planned["session_title"]) == (
            one["session_id"],
            one["session_day"],
            one["session_title"],
        )
    assert [one["session_id"] for one in calendar] == [
        str(one) for one in (week.mon, week.tue, week.wed, week.thu, week.fri, week.sun)
    ]


# --- what the coach's tools read of it (step 10 of stage 4) ---------------------------------


def as_the_coach(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    tool: Tool[Any],
    arguments: dict[str, Any],
    *,
    now: datetime = NOW,
) -> Any:
    """The tool's result as the model reads it, at the same clock as the routes."""
    validated = tool.arguments.model_validate_json(json.dumps(arguments), strict=True)
    with Session(engine) as session:
        context = ToolContext(
            session=session,
            athlete_id=athlete.id,
            now=now,
            methodologies=api.app.state.methodologies,  # type: ignore[attr-defined]
            threshold_tests=shipped_threshold_tests(),
        )
        return json.loads(tool.run(context, validated).model_dump_json())


def coach_done(page: dict[str, Any] | None) -> dict[str, Any] | None:
    """A planned session's page's `done`, renamed as `get_planned_session` gives it."""
    if page is None:
        return None
    work, ceiling = page["work"], page["ceiling"]
    return {
        "activity_id": page["activity_id"],
        "day": page["activity_day"],
        "name": page["activity_name"],
        "start": page["start"],
        "seconds": page["seconds"],
        "load": page["load"],
        "load_source": page["load_source"],
        "kind": page["kind"],
        "adjacent": page["adjacent"],
        "time_ratio": page["time_ratio"],
        "load_ratio": page["load_ratio"],
        "work": None
        if work is None
        else {
            "channel": work["channel"],
            "seconds": work["seconds"],
            "found_seconds": work["found"],
            "in_range_seconds": work["in_range"],
            "below_seconds": work["below"],
            "above_seconds": work["above"],
            "missing_seconds": work["rest"],
            "in_share": work["in_share"],
        },
        "work_unmeasured": page["work_unmeasured"],
        "ceiling": None
        if ceiling is None
        else {
            "ceiling_bpm": ceiling["beats"],
            "seconds": ceiling["seconds"],
            "above_seconds": ceiling["above"],
            "share_above": ceiling["share_above"],
            "over": ceiling["over"],
        },
        "ceiling_unchecked": page["ceiling_unchecked"],
    }


def coach_planned(page: dict[str, Any] | None) -> dict[str, Any] | None:
    """An activity's page's `planned`, renamed as `get_activity` gives it."""
    if page is None:
        return None
    return {
        "session_id": page["session_id"],
        "day": page["session_day"],
        "title": page["session_title"],
        "start": page["start"],
        "seconds": page["seconds"],
        "load": page["load"],
        "kind": page["kind"],
        "adjacent": page["adjacent"],
        "time_ratio": page["time_ratio"],
        "load_ratio": page["load_ratio"],
    }


def test_the_coachs_week_gives_each_sessions_class_and_pair_and_each_activitys_session(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    """`get_week` copies the Calendar's match: a class and the activity paired for each
    planned session, and for each activity the session it carried out or that nothing
    planned it."""
    week = Week(engine, athlete)
    calendar = api.get(CALENDAR, params=THE_WEEK).json()

    found = as_the_coach(api, engine, athlete, GET_WEEK, {"day": "2026-11-25"})

    assert found == as_the_tool(calendar)
    planned = {one["id"]: one for day in found["days"] for one in day["planned"]}
    assert {key: (one["kind"], one["done_by"]) for key, one in planned.items()} == {
        # A pair with no ratio has no class.
        str(week.mon): (None, str(week.mon_run)),
        str(week.tue): ("done_as_planned", str(week.tue_ride)),
        str(week.wed): ("partial", str(week.wed_run)),
        str(week.thu): ("exceeded", str(week.thu_ride)),
        # Carried out on the adjacent day.
        str(week.fri): ("done_as_planned", str(week.sat_ride)),
        # Skipped: neither paired nor missed.
        str(week.fri_skipped): (None, None),
        str(week.sat): ("missed", None),
        # Carried out on the next week's Monday, outside this week.
        str(week.sun): ("partial", str(week.next_mon_ride)),
    }
    done = {one["id"]: one for day in found["days"] for one in day["done"]}
    assert {key: (one["carried_out"], one["unplanned"]) for key, one in done.items()} == {
        str(week.mon_run): (str(week.mon), False),
        str(week.tue_ride): (str(week.tue), False),
        # A copy set aside and yoga are neither paired nor unplanned.
        str(week.tue_copy): (None, False),
        str(week.wed_run): (str(week.wed), False),
        str(week.wed_yoga): (None, False),
        str(week.thu_ride): (str(week.thu), False),
        str(week.thu_swim): (None, True),
        str(week.sat_ride): (str(week.fri), False),
    }
    # The ratios are on the pages, not in the week.
    assert not keys_of(found) & {"time_ratio", "load_ratio", "adjacent"}


def test_the_next_weeks_activity_names_the_session_it_carried_out_in_the_week_before(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)

    found = as_the_coach(api, engine, athlete, GET_WEEK, {"day": "2026-12-01"})

    (ride,) = [one for day in found["days"] for one in day["done"]]
    assert (ride["id"], ride["carried_out"], ride["unplanned"]) == (
        str(week.next_mon_ride),
        str(week.sun),
        False,
    )


def test_the_coachs_planned_session_gives_what_was_done_as_its_page_does(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)

    for one in (week.mon, week.tue, week.wed, week.thu, week.fri, week.sun, week.sat):
        page = session_page(api, one)
        found = as_the_coach(api, engine, athlete, GET_PLANNED_SESSION, {"session_id": str(one)})
        assert (found["done"], found["missed"]) == (coach_done(page["done"]), page["missed"])
    tue = as_the_coach(api, engine, athlete, GET_PLANNED_SESSION, {"session_id": str(week.tue)})
    assert tue["done"] == {
        "activity_id": str(week.tue_ride),
        "day": "2026-11-24",
        "name": "Sweet spot on the trainer",
        "start": "06:05",
        "seconds": 3600,
        "load": 61.5,
        "load_source": "ours",
        "kind": "done_as_planned",
        "adjacent": False,
        "time_ratio": 0.952381,
        "load_ratio": 0.848276,
        "work": None,
        "work_unmeasured": None,
        "ceiling": None,
        "ceiling_unchecked": None,
    }
    sat = as_the_coach(api, engine, athlete, GET_PLANNED_SESSION, {"session_id": str(week.sat)})
    assert (sat["done"], sat["missed"]) == (None, True)
    skipped = as_the_coach(
        api, engine, athlete, GET_PLANNED_SESSION, {"session_id": str(week.fri_skipped)}
    )
    assert (skipped["skipped"], skipped["done"], skipped["missed"]) == (True, None, False)


def test_the_coachs_planned_session_not_yet_judged_has_neither(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)
    # Saturday 28 November: the swim of today is not missed yet.
    saturday = datetime(2026, 11, 28, 15, 0, tzinfo=UTC)

    sat = as_the_coach(
        api, engine, athlete, GET_PLANNED_SESSION, {"session_id": str(week.sat)}, now=saturday
    )
    found = as_the_coach(api, engine, athlete, GET_WEEK, {"day": "2026-11-28"}, now=saturday)

    assert (sat["done"], sat["missed"]) == (None, False)
    (swim,) = [one for one in found["days"][5]["planned"] if one["id"] == str(week.sat)]
    assert (swim["kind"], swim["done_by"]) == (None, None)


def test_the_coachs_activity_gives_the_session_it_carried_out_as_its_page_does(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    week = Week(engine, athlete)

    for one in (
        week.mon_run,
        week.tue_ride,
        week.tue_copy,
        week.wed_run,
        week.wed_yoga,
        week.thu_ride,
        week.thu_swim,
        week.sat_ride,
        week.next_mon_ride,
    ):
        page = activity_page(api, one)
        found = as_the_coach(api, engine, athlete, GET_ACTIVITY, {"activity_id": str(one)})
        assert (found["planned"], found["unplanned"]) == (
            coach_planned(page["planned"]),
            page["unplanned"],
        )
    tue = as_the_coach(api, engine, athlete, GET_ACTIVITY, {"activity_id": str(week.tue_ride)})
    assert tue["planned"] == {
        "session_id": str(week.tue),
        "day": "2026-11-24",
        "title": "Short intervals",
        "start": "17:00",
        "seconds": 3780,
        "load": 72.5,
        "kind": "done_as_planned",
        "adjacent": False,
        "time_ratio": 0.952381,
        "load_ratio": 0.848276,
    }
    swim = as_the_coach(api, engine, athlete, GET_ACTIVITY, {"activity_id": str(week.thu_swim)})
    assert (swim["planned"], swim["unplanned"]) == (None, True)


def keys_of(value: Any) -> set[str]:
    """Every key of a JSON value, at any depth."""
    if isinstance(value, dict):
        return set(value) | {key for one in value.values() for key in keys_of(one)}
    if isinstance(value, list):
        return {key for one in value for key in keys_of(one)}
    return set()
