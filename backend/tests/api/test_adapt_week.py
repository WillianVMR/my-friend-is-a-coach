"""The routes that adapt the week under way (spec 13.2, 16; step 8 of stage 4).

On the made-up week of `tests.editing.stored_week`, generated from Monday 18 January
2027 for an athlete in São Paulo, three hours behind UTC:

    Tuesday    17:30  long intervals, level 0    65 min  key
    Wednesday  17:30  easy ride indoors          60 min
    Thursday   17:30  short intervals, level 0   63 min  key
    Saturday   07:30  long ride outdoors        180 min  long
    Sunday     07:30  easy ride outdoors         90 min

with windows of 17:00 to 20:00 from Tuesday to Friday, 07:00 to 12:00 on Saturday and
07:00 to 10:00 on Sunday. Unless a test says otherwise, it is Wednesday the 20th at
12:00 there, Tuesday's long intervals were not done (no activity) and readiness is red:
the wellness days of `tests.athlete.test_recovery` with today's HRV low and resting
heart rate high. Every wellness day and activity is made up.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, event, inspect, select
from sqlalchemy.orm import Session

from app.adaptation.inweek import CHANGE_SENTENCES, NOTE_SENTENCES, NOTHING
from app.adaptation.inweek_reads import adapting
from app.api.adapt_week import NOT_THIS_WEEK
from app.api.athlete import NO_ATHLETE
from app.athlete.inputs import Refused
from app.athlete.recovery import LABEL
from app.db.models import Activity, Athlete, AvailabilityWindow, PlanChange, WellnessDay
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.commands import SENTENCES
from app.editing.store import NOT_AS_PREVIEWED, NOT_GENERATED, read_week
from app.main import create_app
from app.methodology.loader import Installed
from tests.accounts import second_athlete
from tests.athlete.test_recovery import Values, history, ln
from tests.conftest import TEST_PASSWORD, make_settings
from tests.editing.stored_week import (
    MONDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    StoredWeek,
    a_stored_week,
    polarized,
)
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

PREVIEW = "/api/v1/adaptation/week/preview"
APPLY = "/api/v1/adaptation/week/apply"
CHANGES = "/api/v1/changes"
OPTIONS = "/api/v1/commands/options"
FRIDAY = date(2027, 1, 22)
# Wednesday 20 January 2027 at 12:00 in São Paulo.
NOW = datetime(2027, 1, 20, 15, 0, tzinfo=UTC)


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock(NOW)


@pytest.fixture
def api(migrated_database: str, clock: Clock) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = clock
    app.state.methodologies = Installed([polarized()])
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


@pytest.fixture
def week(engine: Engine) -> StoredWeek:
    return a_stored_week(engine)


def wellness(engine: Engine, athlete_id: uuid.UUID, today: date, *, red: bool) -> None:
    """The made-up history before `today`, and today red (HRV low and resting heart rate
    high) or not (as the history goes on)."""
    days: dict[int, Values] = history()
    if red:
        days[0].update({"hrv": ln(3.75), "resting_hr": 52})
    with Session(engine) as session, session.begin():
        for back, values in days.items():
            session.add(
                WellnessDay(
                    athlete_id=athlete_id,
                    local_date=today - timedelta(days=back),
                    hrv=values.get("hrv"),
                    resting_hr=values.get("resting_hr"),
                    sleep_seconds=values.get("sleep_seconds"),
                )
            )


@pytest.fixture
def red(engine: Engine, week: StoredWeek) -> StoredWeek:
    wellness(engine, week.athlete_id, WEDNESDAY, red=True)
    return week


def a_ride(engine: Engine, athlete_id: uuid.UUID, day: date, at: str, seconds: int) -> None:
    """A ride that carries out the session of `day` at `at` in São Paulo."""
    start = datetime.combine(day, time.fromisoformat(at), tzinfo=UTC) + timedelta(hours=3)
    with Session(engine) as session, session.begin():
        session.add(
            Activity(
                athlete_id=athlete_id,
                intervals_id=f"i{uuid.uuid4().hex[:8]}",
                sport="bike",
                type="VirtualRide",
                start_time=start,
                local_date=day,
                moving_seconds=seconds,
                intervals_load=60,
                raw={},
            )
        )


def preview(api: TestClient, monday: date = MONDAY) -> dict[str, Any]:
    response = api.post(PREVIEW, json={"week_start": monday.isoformat()})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def apply(api: TestClient, token: str, monday: date = MONDAY) -> Any:
    return api.post(APPLY, json={"week_start": monday.isoformat(), "token": token})


def changes(engine: Engine) -> list[PlanChange]:
    with Session(engine) as session:
        return list(session.scalars(select(PlanChange).order_by(PlanChange.made_at)))


def status_of(engine: Engine, session_id: uuid.UUID) -> tuple[date, time, str]:
    with Session(engine) as session:
        row = session.get_one(PlannedSessionRow, session_id)
        return row.local_date, row.start_time, row.status


@contextmanager
def every_statement() -> Iterator[list[str]]:
    heard: list[str] = []

    def counted(*args: Any) -> None:
        heard.append(args[2])

    event.listen(Engine, "before_cursor_execute", counted)
    try:
        yield heard
    finally:
        event.remove(Engine, "before_cursor_execute", counted)


# --- the preview -----------------------------------------------------------------------------


def test_red_readiness_moves_tomorrows_key_session(api: TestClient, red: StoredWeek) -> None:
    # Tomorrow's short intervals (63 min) are the next key session. Friday, the day
    # after, is empty, with a window of 17:00 to 20:00: they move there at 17:00, 71.5 h
    # after Tuesday's long intervals. Tuesday's were not done, and no day takes them:
    # the editor marks a rule new on Wednesday, Friday and Sunday, and Saturday's long
    # ride is never replaced. They are dropped, and nothing waits.
    answer = preview(api)

    assert (answer["week_start"], answer["week_end"], answer["today"]) == (
        "2027-01-18",
        "2027-01-24",
        "2027-01-20",
    )
    assert answer["readiness"]["state"] == "red"
    assert answer["readiness"]["label"] == LABEL
    first = answer["found"][0]
    assert (first["rule"], first["case"], first["session"]) == (
        "red_readiness",
        "red_next_key",
        str(red.short_intervals),
    )
    assert answer["found"][0]["sentence"] == NOTE_SENTENCES["red_next_key"]
    assert (answer["found"][0]["day"], answer["found"][0]["title"]) == (
        "2027-01-21",
        "Short intervals",
    )
    proposal = answer["proposal"]
    assert (proposal["rule"], proposal["case"], proposal["sentence"]) == (
        "red_readiness",
        "move_key",
        CHANGE_SENTENCES["move_key"],
    )
    assert proposal["commands"] == [
        {
            "type": "move_session",
            "session": str(red.short_intervals),
            "day": "2027-01-22",
            "start": "17:00",
        }
    ]
    after = {one["id"]: one for one in proposal["preview"]["after"]["sessions"]}
    assert (after[str(red.short_intervals)]["day"], after[str(red.short_intervals)]["start"]) == (
        "2027-01-22",
        "17:00",
    )
    assert not any(one["new"] for one in proposal["preview"]["after"]["violations"])
    assert answer["found"][1:] == [
        {
            "rule": "key_not_done",
            "case": "not_done_no_day",
            "sentence": NOTE_SENTENCES["not_done_no_day"],
            "session": str(red.long_intervals),
            "day": "2027-01-19",
            "title": "Long intervals",
        }
    ]
    assert answer["nothing"] is None
    assert (answer["waiting"], answer["again"]) == ([], None)


def test_the_preview_writes_nothing(api: TestClient, red: StoredWeek, engine: Engine) -> None:
    # The first request brings the accounts into their table (spec 5.6); here it has been.
    api.get(OPTIONS, params={"week_start": MONDAY.isoformat()})
    with every_statement() as heard:
        preview(api)

    # 26 on 2026-12-18, every one a select and none for update: the athlete, the
    # wellness days, the week as an edit reads it, the matching, and the plan's changes
    # once more for a session already made up.
    assert heard
    assert all(one.lstrip().split(None, 1)[0].upper() == "SELECT" for one in heard)
    assert not any("FOR UPDATE" in one.upper() for one in heard)
    assert changes(engine) == []


def test_nothing_to_adapt_says_so(api: TestClient, week: StoredWeek, engine: Engine) -> None:
    # Readiness green, and Tuesday's long intervals ridden.
    wellness(engine, week.athlete_id, WEDNESDAY, red=False)
    a_ride(engine, week.athlete_id, TUESDAY, "17:30", 3_900)

    answer = preview(api)

    assert answer["readiness"]["state"] == "green"
    assert (answer["found"], answer["proposal"], answer["nothing"]) == ([], None, NOTHING)
    assert (answer["waiting"], answer["again"]) == ([], None)


# --- the apply -------------------------------------------------------------------------------


def test_the_apply_stores_one_change_drafted_by_the_engine_with_its_reason(
    api: TestClient, red: StoredWeek, engine: Engine
) -> None:
    token = preview(api)["proposal"]["preview"]["token"]

    response = apply(api, token)

    assert response.status_code == 200, response.text
    (change,) = changes(engine)
    assert (change.actor, change.drafted_by, change.why) == (
        "athlete",
        "engine",
        CHANGE_SENTENCES["move_key"],
    )
    assert [one["type"] for one in change.commands] == ["move_session"]
    assert response.json()["change"] == str(change.id)
    assert status_of(engine, red.short_intervals) == (FRIDAY, time(17, 0), "planned")
    # The History says who drafted it and why.
    history_answer = api.get(CHANGES, params={"week_start": "2027-01-18"}).json()
    (entry,) = history_answer["plans"][0]["changes"]
    assert (entry["drafted_by"], entry["why"], entry["kinds"]) == (
        "engine",
        CHANGE_SENTENCES["move_key"],
        ["move_session"],
    )


def test_the_same_apply_sent_twice_stores_one_change_and_answers_it_both_times(
    api: TestClient, red: StoredWeek, engine: Engine
) -> None:
    token = preview(api)["proposal"]["preview"]["token"]

    first = apply(api, token)
    second = apply(api, token)

    assert (first.status_code, second.status_code) == (200, 200)
    assert first.json() == second.json()
    assert len(changes(engine)) == 1


def test_a_token_of_another_state_is_refused_and_nothing_is_written(
    api: TestClient, red: StoredWeek, engine: Engine
) -> None:
    response = apply(api, "0" * 64)

    assert response.status_code == 409
    assert response.json()["detail"] == NOT_AS_PREVIEWED.removesuffix(".")
    assert changes(engine) == []


def skipped_by_hand(api: TestClient, session_id: uuid.UUID) -> None:
    commands = [{"type": "skip_session", "session": str(session_id)}]
    body = {"week_start": "2027-01-18", "commands": commands}
    shown = api.post("/api/v1/commands/preview", json=body)
    assert shown.status_code == 200, shown.text
    applied = api.post("/api/v1/commands/apply", json={**body, "token": shown.json()["token"]})
    assert applied.status_code == 200, applied.text


def test_a_key_session_not_done_is_made_up_and_marked_skipped_in_one_change(
    api: TestClient, week: StoredWeek, engine: Engine, clock: Clock
) -> None:
    # No wellness (readiness has no recent data). The athlete skipped Thursday's short
    # intervals by hand; Tuesday's long intervals were not done.
    skipped_by_hand(api, week.short_intervals)

    shown = preview(api)

    # Wednesday's only session, the easy ride at 17:30, is still ahead of 12:00: it
    # becomes the long intervals at level 0. Tuesday's are marked skipped first.
    assert shown["found"] == [
        {
            "rule": "key_not_done",
            "case": "not_done",
            "sentence": NOTE_SENTENCES["not_done"],
            "session": str(week.long_intervals),
            "day": "2027-01-19",
            "title": "Long intervals",
        }
    ]
    proposal = shown["proposal"]
    assert (proposal["case"], proposal["sentence"]) == (
        "replace_easy",
        CHANGE_SENTENCES["replace_easy"],
    )
    assert proposal["commands"] == [
        {"type": "skip_session", "session": str(week.long_intervals)},
        {
            "type": "replace_session",
            "session": str(week.easy_indoors),
            "template": "bike_long_intervals",
            "level": 0,
        },
    ]

    response = apply(api, proposal["preview"]["token"])

    assert response.status_code == 200, response.text
    assert status_of(engine, week.long_intervals) == (TUESDAY, time(17, 30), "skipped")
    with Session(engine) as session:
        made_up = session.get_one(PlannedSessionRow, week.easy_indoors)
        assert (made_up.template_id, made_up.status) == ("bike_long_intervals", "planned")
    (_, change) = changes(engine)
    assert (change.drafted_by, change.why) == ("engine", CHANGE_SENTENCES["replace_easy"])
    # It reaches a day gone by, so it takes no revert: the History offers no Undo.
    (entry, _) = api.get(CHANGES, params={"week_start": "2027-01-18"}).json()["plans"][0]["changes"]
    assert (entry["takes_revert"], entry["refused"]) == (False, SENTENCES["past_change"])
    # Skipped, Tuesday's session no longer stands: the next press finds nothing, and
    # the matching no longer calls it missed, even days later.
    assert preview(api)["found"] == []
    clock.now = datetime(2027, 1, 24, 15, 0, tzinfo=UTC)
    calendar = api.get("/api/v1/calendar", params={"from": "2027-01-18", "to": "2027-01-24"})
    assert str(week.long_intervals) not in calendar.json()["missed"]


# --- what is refused -------------------------------------------------------------------------


def test_another_week_is_refused(api: TestClient, red: StoredWeek) -> None:
    for monday in (MONDAY + timedelta(days=7), MONDAY - timedelta(days=7), WEDNESDAY):
        response = api.post(PREVIEW, json={"week_start": monday.isoformat()})
        assert response.status_code == 409
        assert response.json()["detail"] == NOT_THIS_WEEK
        response = apply(api, "0" * 64, monday)
        assert response.status_code == 409
        assert response.json()["detail"] == NOT_THIS_WEEK


def test_a_week_not_generated_answers_as_the_editor_does(
    api: TestClient, red: StoredWeek, clock: Clock
) -> None:
    clock.now = NOW + timedelta(days=7)

    response = api.post(PREVIEW, json={"week_start": "2027-01-25"})

    assert response.status_code == 409
    assert response.json()["detail"] == NOT_GENERATED.removesuffix(".")


def test_no_athlete_is_refused(api: TestClient) -> None:
    response = api.post(PREVIEW, json={"week_start": MONDAY.isoformat()})

    assert (response.status_code, response.json()["detail"]) == (409, NO_ATHLETE)


def test_another_athletes_wellness_is_not_read(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    other_id = second_athlete(engine, week.athlete_id)
    wellness(engine, other_id, WEDNESDAY, red=True)

    answer = preview(api)

    assert answer["readiness"]["state"] != "red"
    assert all(one["rule"] != "red_readiness" for one in answer["found"])


def test_the_week_takes_an_adaptation_only_while_it_is_under_way(
    api: TestClient, week: StoredWeek, clock: Clock
) -> None:
    assert api.get(OPTIONS, params={"week_start": "2027-01-18"}).json()["adapts"] is True
    clock.now = datetime(2027, 1, 13, 15, 0, tzinfo=UTC)
    assert api.get(OPTIONS, params={"week_start": "2027-01-18"}).json()["adapts"] is False


def test_only_a_past_session_no_activity_carried_out_may_be_skipped_by_the_rules(
    week: StoredWeek, engine: Engine
) -> None:
    # Tuesday's long intervals ridden; Thursday the 21st at 12:00. The editing as read
    # holds no session not done; the adaptation's read holds those of days gone by that
    # no activity carried out: none here, Tuesday's being trained and Wednesday's not.
    a_ride(engine, week.athlete_id, TUESDAY, "17:30", 3_900)
    now = datetime(2027, 1, 21, 15, 0, tzinfo=UTC)
    with Session(engine) as session:
        athlete = session.get_one(Athlete, week.athlete_id)
        read = read_week(
            session, athlete, Installed([polarized()]), shipped_threshold_tests(), now, MONDAY
        )
        assert not isinstance(read, Refused)
        assert read.editing.not_done == frozenset()
        assert week.long_intervals in read.editing.trained
        assert adapting(read).editing.not_done == frozenset({week.easy_indoors})


# --- a locked session survives adaptation untouched (stage 4, "Done when") ----------------------


def by_hand(api: TestClient, commands: list[dict[str, Any]]) -> None:
    """The editor's own preview and apply of `commands`, as the athlete makes a change."""
    body = {"week_start": "2027-01-18", "commands": commands}
    shown = api.post("/api/v1/commands/preview", json=body)
    assert shown.status_code == 200, shown.text
    applied = api.post("/api/v1/commands/apply", json={**body, "token": shown.json()["token"]})
    assert applied.status_code == 200, applied.text


def lock(api: TestClient, session_id: uuid.UUID) -> None:
    by_hand(api, [{"type": "lock_session", "session": str(session_id)}])


def row_of(engine: Engine, session_id: uuid.UUID) -> dict[str, Any]:
    """Every column of the stored session, its steps among them."""
    with Session(engine) as session:
        row = session.get_one(PlannedSessionRow, session_id)
        return {one.key: getattr(row, one.key) for one in inspect(PlannedSessionRow).column_attrs}


def named(commands: list[dict[str, Any]]) -> set[str]:
    """The sessions the commands name."""
    return {
        str(value)
        for one in commands
        for field, value in one.items()
        if field in ("session", "one", "other")
    }


def test_a_locked_session_on_a_closed_day_is_kept_whole_when_the_week_is_made_again(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    # Thursday and Sunday closed since the week was made (their windows gone), Thursday's
    # short intervals locked by hand. Sunday's easy ride stands on a closed day: the week is
    # made again around what is kept, and Thursday's intervals are named as left.
    lock(api, week.short_intervals)
    with Session(engine) as session, session.begin():
        session.execute(
            delete(AvailabilityWindow).where(
                AvailabilityWindow.athlete_id == week.athlete_id,
                AvailabilityWindow.weekday.in_(("thu", "sun")),
            )
        )
    before = row_of(engine, week.short_intervals)

    shown = preview(api)

    proposal = shown["proposal"]
    assert (proposal["rule"], proposal["case"]) == ("closed_day", "make_again")
    assert proposal["commands"] == [{"type": "regenerate_week"}]
    closed = [
        (one["case"], one["session"]) for one in shown["found"] if one["rule"] == "closed_day"
    ]
    assert ("locked_on_closed_day", str(week.short_intervals)) in closed
    assert ("on_closed_day", str(week.easy_outdoors)) in closed

    response = apply(api, proposal["preview"]["token"])

    assert response.status_code == 200, response.text
    assert row_of(engine, week.short_intervals) == before
    # The rule changed the week: Sunday's ride no longer stands where it stood.
    assert status_of(engine, week.easy_outdoors) != (SUNDAY, time(7, 30), "planned")
    (_, change) = changes(engine)
    assert (change.drafted_by, change.why) == ("engine", CHANGE_SENTENCES["make_again"])


def test_a_locked_key_session_under_red_readiness_is_left_and_the_next_one_changes(
    api: TestClient, red: StoredWeek, engine: Engine
) -> None:
    # Readiness red. Wednesday's easy ride, still ahead at 17:30, replaced by hand with the
    # long intervals at level 0: a key session of today, locked as every change by hand is.
    # It is the first key session of today or tomorrow, and is left; the rule changes
    # Thursday's short intervals instead.
    by_hand(
        api,
        [
            {
                "type": "replace_session",
                "session": str(red.easy_indoors),
                "template": "bike_long_intervals",
                "level": 0,
            }
        ],
    )
    before = row_of(engine, red.easy_indoors)
    assert (before["locked"], before["is_key"]) == (True, True)

    shown = preview(api)

    red_found = [
        (one["case"], one["session"]) for one in shown["found"] if one["rule"] == "red_readiness"
    ]
    assert red_found[:2] == [
        ("red_key_locked", str(red.easy_indoors)),
        ("red_next_key", str(red.short_intervals)),
    ]
    proposal = shown["proposal"]
    # No move to Friday or Saturday passes the editor, so the short intervals are eased to
    # the first easy template whose bounds hold their 63 min.
    assert (proposal["rule"], proposal["case"]) == ("red_readiness", "ease_key")
    assert proposal["commands"] == [
        {
            "type": "replace_session",
            "session": str(red.short_intervals),
            "template": "bike_endurance_trainer",
            "level": None,
        }
    ]

    response = apply(api, proposal["preview"]["token"])

    assert response.status_code == 200, response.text
    assert row_of(engine, red.easy_indoors) == before
    (_, change) = changes(engine)
    assert (change.drafted_by, change.why) == ("engine", CHANGE_SENTENCES[proposal["case"]])


def test_a_locked_easy_ride_does_not_take_the_place_of_a_key_session_not_done(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    # As in the made-up case above (Thursday's intervals skipped by hand, Tuesday's long
    # intervals not done), with Wednesday's easy ride locked by hand: it is where the long
    # intervals were made up, and now another day takes them.
    skipped_by_hand(api, week.short_intervals)
    lock(api, week.easy_indoors)
    before = row_of(engine, week.easy_indoors)

    shown = preview(api)

    proposal = shown["proposal"]
    # Wednesday's ride is locked; Thursday holds the skipped intervals; Friday is empty,
    # with a window from 17:00: the long intervals are added there.
    assert (proposal["rule"], proposal["case"]) == ("key_not_done", "add_missed")
    assert proposal["commands"] == [
        {"type": "skip_session", "session": str(week.long_intervals)},
        {
            "type": "add_session",
            "day": "2027-01-22",
            "start": "17:00",
            "template": "bike_long_intervals",
            "level": 0,
            "seconds": None,
        },
    ]
    assert str(week.easy_indoors) not in named(proposal["commands"])

    response = apply(api, proposal["preview"]["token"])

    assert response.status_code == 200, response.text
    assert row_of(engine, week.easy_indoors) == before
    assert status_of(engine, week.long_intervals) == (TUESDAY, time(17, 30), "skipped")
    *_, change = changes(engine)
    assert (change.drafted_by, change.why) == ("engine", CHANGE_SENTENCES[proposal["case"]])


# --- what a change of the rules leaves on the sessions it touches (R337) ----------------------


def held_as(engine: Engine, session_id: uuid.UUID) -> tuple[str, bool]:
    row = row_of(engine, session_id)
    return row["origin"], row["locked"]


def made_again(api: TestClient) -> None:
    by_hand(api, [{"type": "regenerate_week"}])


def added_on(engine: Engine, day: date, template: str) -> uuid.UUID:
    """The id of the one listed session of `template` on `day`."""
    with Session(engine) as session:
        (found,) = session.scalars(
            select(PlannedSessionRow.id).where(
                PlannedSessionRow.local_date == day,
                PlannedSessionRow.template_id == template,
                PlannedSessionRow.listed,
            )
        )
        return found


def red_on(engine: Engine, athlete_id: uuid.UUID, today: date) -> None:
    """The wellness days written again so that readiness is red on `today`."""
    with Session(engine) as session, session.begin():
        session.execute(delete(WellnessDay).where(WellnessDay.athlete_id == athlete_id))
    wellness(engine, athlete_id, today, red=True)


# Thursday 21 January 2027 at 12:00 in São Paulo.
THURSDAY_NOON = datetime(2027, 1, 21, 15, 0, tzinfo=UTC)


def test_a_key_session_made_up_on_a_free_day_is_stored_manual_and_locked_and_make_again_keeps_it(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    """What the application does (R337): the session the rule adds is stored as one added by
    hand, `manual` and locked, so Make again keeps its row as it is."""
    skipped_by_hand(api, week.short_intervals)
    lock(api, week.easy_indoors)
    shown = preview(api)
    assert shown["proposal"]["case"] == "add_missed"
    assert apply(api, shown["proposal"]["preview"]["token"]).status_code == 200
    added = added_on(engine, FRIDAY, "bike_long_intervals")
    before = row_of(engine, added)

    assert held_as(engine, added) == ("manual", True)
    made_again(api)
    assert row_of(engine, added) == before


def test_a_key_session_made_up_in_place_of_an_easy_one_is_stored_manual_and_locked_and_kept(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    """As above for the easy ride replaced by the session made up: `manual` and locked, and
    Make again keeps its row as it is (R337)."""
    skipped_by_hand(api, week.short_intervals)
    shown = preview(api)
    assert shown["proposal"]["case"] == "replace_easy"
    assert apply(api, shown["proposal"]["preview"]["token"]).status_code == 200
    before = row_of(engine, week.easy_indoors)

    assert held_as(engine, week.easy_indoors) == ("manual", True)
    made_again(api)
    assert row_of(engine, week.easy_indoors) == before


def test_a_key_session_moved_under_red_is_stored_manual_and_locked_and_left_the_next_red_day(
    api: TestClient, red: StoredWeek, engine: Engine, clock: Clock
) -> None:
    """Thursday's short intervals moved to Friday 17:00 are `manual` and locked; on Thursday,
    readiness red again, they are the next key session and the rule leaves them as locked
    (`red_key_locked`), proposing nothing."""
    shown = preview(api)
    assert shown["proposal"]["case"] == "move_key"
    assert apply(api, shown["proposal"]["preview"]["token"]).status_code == 200

    assert held_as(engine, red.short_intervals) == ("manual", True)
    red_on(engine, red.athlete_id, THURSDAY)
    clock.now = THURSDAY_NOON
    later = preview(api)
    assert later["readiness"]["state"] == "red"
    assert [(one["case"], one["session"]) for one in later["found"]] == [
        ("red_key_locked", str(red.short_intervals)),
        ("not_done_no_day", str(red.long_intervals)),
    ]
    assert later["proposal"] is None


def test_a_key_session_eased_under_red_is_stored_manual_and_locked_and_no_key_the_next_red_day(
    api: TestClient, red: StoredWeek, engine: Engine, clock: Clock
) -> None:
    """Thursday's short intervals eased (Wednesday's ride replaced by hand with the long
    intervals, as in the locked case above) are `manual`, locked and no key session; on
    Thursday, readiness red again, red finds no key session today or tomorrow, and the rule
    of a key session not done answers: Wednesday's long intervals, not ridden, are made up
    on Friday at 17:00 and Tuesday's dropped."""
    by_hand(
        api,
        [
            {
                "type": "replace_session",
                "session": str(red.easy_indoors),
                "template": "bike_long_intervals",
                "level": 0,
            }
        ],
    )
    shown = preview(api)
    assert shown["proposal"]["case"] == "ease_key"
    assert apply(api, shown["proposal"]["preview"]["token"]).status_code == 200

    assert held_as(engine, red.short_intervals) == ("manual", True)
    assert row_of(engine, red.short_intervals)["is_key"] is False
    red_on(engine, red.athlete_id, THURSDAY)
    clock.now = THURSDAY_NOON
    later = preview(api)
    assert later["readiness"]["state"] == "red"
    assert [(one["case"], one["session"]) for one in later["found"]] == [
        ("red_no_key", None),
        ("not_done_no_day", str(red.long_intervals)),
        ("not_done", str(red.easy_indoors)),
    ]
    assert later["proposal"]["case"] == "add_missed"
    assert later["proposal"]["commands"][0] == {
        "type": "skip_session",
        "session": str(red.easy_indoors),
    }
