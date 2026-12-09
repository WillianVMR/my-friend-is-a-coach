"""The routes of a week made again and of thresholds applied (`regenerate_week`,
`apply_threshold`; spec 12.1, 16, step 14 of stage 3).

On the made-up week of `tests.editing.stored_week`, on the test database, unless a test
generates a week of the reference cyclist through Generate (`a_ready_athlete`, an FTP of
250 W and an LTHR of 160 from the 1st of December). Which sessions the week builder
makes is the builder's, held by its own tests; every other value expected is worked out
by hand beside its test.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.athlete import thresholds
from app.db.models import Athlete, Plan, PlanChange
from app.db.models import PlannedSession as PlannedSessionRow
from app.main import create_app
from app.methodology.loader import Installed
from app.planner.model import flat_steps
from app.planner.store import HOLDS_LOCKED
from app.planner.stored import steps_from_json
from tests.api.made_up_plans import store_planned
from tests.api.test_plan import THRESHOLDS_FROM, a_day, a_ready_athlete, a_ready_triathlete
from tests.conftest import TEST_PASSWORD, make_settings
from tests.editing.stored_week import (
    MADE_AT,
    MONDAY,
    NOW,
    PARAMETERS,
    StoredWeek,
    a_stored_week,
    an_athlete,
    polarized,
    sessions,
)
from tests.editing.test_store import published
from tests.planner import reference
from tests.planner.hr_ceilings import CEILINGED_ID, ceilinged

pytestmark = pytest.mark.db

PREVIEW = "/api/v1/commands/preview"
APPLY = "/api/v1/commands/apply"
OPTIONS = "/api/v1/commands/options"
WEEKS = "/api/v1/plan/weeks"
PLAN = "/api/v1/plan"
GENERATE = "/api/v1/plan/generate"
CHANGES = "/api/v1/changes"
PUBLISH_STATUS = "/api/v1/publish/status"
THE_WEEK = {"from": "2027-01-18", "to": "2027-01-24"}

REGENERATE = {"type": "regenerate_week"}
APPLY_THRESHOLDS = {"type": "apply_threshold"}

# Wednesday the 20th at 12:00 in São Paulo: the week under way.
WEDNESDAY_NOON = datetime(2027, 1, 20, 15, 0, tzinfo=UTC)
FIRST_OF_DECEMBER = date(2026, 12, 1)

# The sentences of the commands' 422s, as `app.editing.commands.SENTENCES` holds them.
REGENERATE_NOT_ALONE = "A week is made again in a change of its own"
NO_DAY_LEFT = "That week has no day left to plan"
APPLY_NOT_ALONE = "Thresholds are applied in a change of their own"
THRESHOLDS_CANNOT_MAKE = "The thresholds in force cannot make a session of this week"
THRESHOLDS_ALREADY = "This week is already on the thresholds in force"
CHANGES_NOTHING = "This change leaves the week as it was"
ALREADY_AS_BEFORE = "The sessions of that change are already as they were before it"
# The week builder's own sentence, as a refused Generate says it, without its full stop.
LONG_DOES_NOT_FIT = "The long session asked does not fit this week"


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock(NOW)


@pytest.fixture
def anonymous(migrated_database: str, clock: Clock) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = clock
    app.state.methodologies = Installed([polarized()])
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    return anonymous


@pytest.fixture
def week(engine: Engine) -> StoredWeek:
    return a_stored_week(engine)


def body(commands: list[dict[str, Any]]) -> dict[str, Any]:
    return {"week_start": MONDAY.isoformat(), "commands": commands}


def preview(api: TestClient, commands: list[dict[str, Any]]) -> dict[str, Any]:
    response = api.post(PREVIEW, json=body(commands))
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def changed(api: TestClient, commands: list[dict[str, Any]]) -> dict[str, Any]:
    """Preview and apply the commands; the apply's answer."""
    shown = preview(api, commands)
    response = api.post(APPLY, json={**body(commands), "token": shown["token"]})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def refused(api: TestClient, commands: list[dict[str, Any]]) -> tuple[int, Any]:
    response = api.post(PREVIEW, json=body(commands))
    return response.status_code, response.json()["detail"]


def options(api: TestClient) -> dict[str, Any]:
    response = api.get(OPTIONS, params={"week_start": MONDAY.isoformat()})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def the_week(api: TestClient) -> dict[str, Any]:
    response = api.get(WEEKS, params=THE_WEEK)
    assert response.status_code == 200, response.text
    (found,) = response.json()["weeks"]
    answer: dict[str, Any] = found
    return answer


def history(api: TestClient) -> list[dict[str, Any]]:
    """The changes of the week's current plan, newest first."""
    response = api.get(CHANGES, params={"week_start": MONDAY.isoformat()})
    assert response.status_code == 200, response.text
    current: list[dict[str, Any]] = response.json()["plans"][0]["changes"]
    return current


def thresholds_changed(api: TestClient) -> bool:
    response = api.get(PLAN)
    assert response.status_code == 200, response.text
    found: bool = response.json()["plan"]["made_from"]["thresholds_changed"]
    return found


def made_from(api: TestClient) -> dict[str, Any]:
    """The "Made from" block of `GET /plan`, the five thresholds and whether an apply gave
    them; the plan's own inputs left out."""
    response = api.get(PLAN)
    assert response.status_code == 200, response.text
    found = response.json()["plan"]["made_from"]
    keys = ("ftp", "lthr", "threshold_pace", "css", "run_lthr", "thresholds_applied")
    return {key: found[key] for key in keys}


def confirmed(
    engine: Engine,
    athlete_id: uuid.UUID,
    kind: thresholds.Kind,
    value: float,
    valid_from: date | None,
    now: datetime,
) -> None:
    with Session(engine) as session, session.begin():
        thresholds.confirm(
            session,
            session.get_one(Athlete, athlete_id),
            sport="bike",
            kind=kind,
            value=value,
            valid_from=valid_from,
            source="manual",
            now=now,
        )


def snapshots(engine: Engine) -> dict[str, tuple[date, str, dict[str, Any]]]:
    """Every stored session's day, status and snapshot, by id."""
    with Session(engine) as session:
        return {
            str(one.id): (one.local_date, one.status, one.snapshot)
            for one in session.scalars(select(PlannedSessionRow))
        }


def plan_count(engine: Engine) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(Plan)) or 0


def a_generated_week(api: TestClient, engine: Engine) -> uuid.UUID:
    """The reference cyclist, with a load of 50 a day over the four weeks to the 13th and a
    fitness of 50, so that the week has a load to aim at and the ramp lets it carry it,
    and the week of the 18th generated on the 13th; the athlete's id."""
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        for back in range(28):
            a_day(session, athlete, date(2027, 1, 13) - timedelta(days=back), 50.0, 50.0)
        athlete_id = athlete.id
    response = api.post(GENERATE, json={"week_start": "2027-01-18"})
    assert response.status_code == 200, response.text
    return athlete_id


# --- what is sent and refused -----------------------------------------------------------------


@pytest.mark.parametrize("command", [REGENERATE, APPLY_THRESHOLDS])
def test_a_field_the_two_commands_do_not_have_is_refused(
    api: TestClient, week: StoredWeek, command: dict[str, Any]
) -> None:
    response = api.post(PREVIEW, json=body([{**command, "session": str(week.long_ride)}]))

    # The framework's own 422, a list, which the screens do not show.
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_each_new_refusal_of_the_commands_is_a_422_with_its_sentence(
    api: TestClient, week: StoredWeek, engine: Engine, clock: Clock
) -> None:
    skip = {"type": "skip_session", "session": str(week.long_ride)}
    assert refused(api, [REGENERATE, skip]) == (422, REGENERATE_NOT_ALONE)
    assert refused(api, [skip, APPLY_THRESHOLDS]) == (422, APPLY_NOT_ALONE)
    # No threshold is confirmed: the thresholds in force hold no FTP.
    assert refused(api, [APPLY_THRESHOLDS]) == (422, THRESHOLDS_CANNOT_MAKE)
    # The FTP and LTHR of the plan's snapshot confirmed: the week is on them already.
    confirmed(engine, week.athlete_id, "ftp", 250.0, FIRST_OF_DECEMBER, NOW)
    confirmed(engine, week.athlete_id, "lthr", 160.0, FIRST_OF_DECEMBER, NOW)
    assert refused(api, [APPLY_THRESHOLDS]) == (422, THRESHOLDS_ALREADY)
    # Made again once, the same inputs make every session as one that stands.
    changed(api, [REGENERATE])
    assert refused(api, [REGENERATE]) == (422, CHANGES_NOTHING)
    # On Monday the 25th, the day after the week, no day of it is left to plan.
    clock.now = datetime(2027, 1, 25, 15, 0, tzinfo=UTC)
    assert refused(api, [REGENERATE]) == (422, NO_DAY_LEFT)


def test_a_week_the_builder_cannot_make_again_says_the_builders_own_sentence(
    api: TestClient, engine: Engine
) -> None:
    # The week was made with a brief that asks a long ride of 9,000 s, which no window of
    # the week holds now (the evenings last three hours and the long ride would start at
    # least half an hour in): the builder refuses, as a refused Generate says it.
    athlete_id = an_athlete(engine)
    store_planned(
        engine,
        athlete_id,
        MONDAY,
        sessions(),
        polarized(),
        made_at=MADE_AT,
        parameters={
            **PARAMETERS,
            "brief": {"long": {"bike": 9000}},
            "brief_by": "athlete",
            "brief_why": None,
        },
    )

    assert refused(api, [REGENERATE]) == (422, LONG_DOES_NOT_FIT)


# --- the options and the preview --------------------------------------------------------------


def test_the_options_say_whether_the_week_is_made_again_and_takes_the_thresholds(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    # No threshold confirmed: made again, but nothing to set the week on.
    found = options(api)
    assert (found["regenerates"], found["applies_thresholds"]) == (True, False)
    # The plan's thresholds confirmed, then an FTP of 260 from today.
    confirmed(engine, week.athlete_id, "ftp", 250.0, FIRST_OF_DECEMBER, NOW)
    confirmed(engine, week.athlete_id, "lthr", 160.0, FIRST_OF_DECEMBER, NOW)
    assert options(api)["applies_thresholds"] is False
    confirmed(engine, week.athlete_id, "ftp", 260.0, None, NOW)

    found = options(api)

    assert (found["regenerates"], found["applies_thresholds"]) == (True, True)


def test_the_preview_of_an_apply_says_the_thresholds_before_and_after_and_no_other_does(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    confirmed(engine, week.athlete_id, "ftp", 250.0, FIRST_OF_DECEMBER, NOW)
    confirmed(engine, week.athlete_id, "lthr", 160.0, FIRST_OF_DECEMBER, NOW)
    confirmed(engine, week.athlete_id, "ftp", 260.0, None, NOW)

    assert preview(api, [APPLY_THRESHOLDS])["thresholds"] == {
        "before": {
            "ftp": 250.0,
            "lthr": 160.0,
            "threshold_pace": None,
            "css": None,
            "run_lthr": None,
        },
        "after": {
            "ftp": 260.0,
            "lthr": 160.0,
            "threshold_pace": None,
            "css": None,
            "run_lthr": None,
        },
    }
    assert preview(api, [REGENERATE])["thresholds"] is None
    assert (
        preview(api, [{"type": "skip_session", "session": str(week.long_ride)}])["thresholds"]
        is None
    )


# --- a week made again ------------------------------------------------------------------------


def test_a_week_made_again_through_the_routes_is_edited_and_its_locked_session_kept(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    changed(api, [{"type": "lock_session", "session": str(week.long_ride)}])

    answer = changed(api, [REGENERATE])

    # It holds deleted sessions, so it counts as changed by hand (R9).
    assert answer["week"]["edited"] is True
    assert the_week(api)["edited"] is True
    listed = {one["id"]: one for one in answer["week"]["sessions"]}
    # The locked long ride is listed as it was; the replaced sessions are not listed.
    assert listed[str(week.long_ride)]["locked"] is True
    assert set(listed) & {str(one) for one in week.ids} == {str(week.long_ride)}
    # The sessions added are the engine's, not locked.
    for one in listed.values():
        if one["id"] != str(week.long_ride):
            assert (one["origin"], one["locked"], one["skipped"]) == ("engine", False, False)
    with Session(engine) as session:
        (change,) = session.scalars(
            select(PlanChange).where(PlanChange.commands == [REGENERATE])
        ).all()
        assert str(change.id) == answer["change"]


def test_the_publish_status_after_a_week_made_again_removes_the_replaced_and_creates_the_added(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    changed(api, [{"type": "lock_session", "session": str(week.long_ride)}])
    # Published by hand, with a made-up hash: the locked long ride and Sunday's ride.
    published(engine, week.long_ride)
    published(engine, week.easy_outdoors)

    answer = changed(api, [REGENERATE])

    added = [one for one in answer["week"]["sessions"] if one["id"] != str(week.long_ride)]
    status = api.get(PUBLISH_STATUS).json()
    # In the window from today, the 13th, to the 26th: Sunday's ride, published and now
    # deleted, is removed; the kept long ride, whose hash is made up, is sent again; each
    # session added is sent for the first time; the other replaced ones were never sent.
    assert (status["to_remove"], status["to_update"], status["to_create"]) == (
        1,
        1,
        len(added),
    )
    assert status["unchanged"] == 0


def test_a_week_generate_made_made_again_from_the_same_inputs_changes_nothing(
    api: TestClient, engine: Engine
) -> None:
    # The week to make again is read as Generate read it: its brief, levels, windows,
    # limits, preferences, fitness and week before, so the builder makes every session
    # as one that stands.
    a_generated_week(api, engine)

    assert refused(api, [REGENERATE]) == (422, CHANGES_NOTHING)


def test_a_generated_week_made_again_follows_the_rules_of_an_edited_week_at_generate(
    api: TestClient, engine: Engine
) -> None:
    a_generated_week(api, engine)
    first, *_, last = (one["id"] for one in the_week(api)["sessions"])
    changed(api, [{"type": "lock_session", "session": first}])
    changed(api, [{"type": "delete_session", "session": last}])
    made = changed(api, [REGENERATE])
    # A week made again is made on the week's thresholds and applies none: "Made from"
    # still says the plan's (decided by the athlete on 2026-12-09, follow-up of step 14).
    assert made_from(api) == {
        "ftp": 250.0,
        "lthr": 160.0,
        "threshold_pace": None,
        "css": None,
        "run_lthr": None,
        "thresholds_applied": False,
    }
    # The deleted session stays deleted and the builder adds one in its place.
    assert last not in {one["id"] for one in made["week"]["sessions"]}
    assert len(made["week"]["sessions"]) == len(the_week(api)["sessions"])
    assert the_week(api)["edited"] is True

    # Generate again still refuses a week that holds a locked session, in the new words.
    again = api.post(GENERATE, json={"week_start": "2027-01-18", "replace": True})
    assert again.status_code == 409
    assert again.json()["detail"] == (
        "That week holds a locked session. Make it again around what is locked, or unlock it first"
    )
    assert HOLDS_LOCKED.removesuffix(".") == again.json()["detail"]

    # Unlocked, the week is edited and its inputs the same: Generate does not answer the
    # stored plan; it refuses as for a plan that differs, then replaces the week.
    changed(api, [{"type": "unlock_session", "session": first}])
    kept = api.post(GENERATE, json={"week_start": "2027-01-18"})
    assert kept.status_code == 409
    assert kept.json()["detail"] == "That week is already planned. Generating it again replaces it"
    generated = api.post(GENERATE, json={"week_start": "2027-01-18", "replace": True})
    assert generated.status_code == 200, generated.text
    assert plan_count(engine) == 2
    assert the_week(api)["edited"] is False


# --- thresholds applied through the routes ----------------------------------------------------


def test_thresholds_applied_and_reverted_through_the_routes(
    api: TestClient, engine: Engine, clock: Clock
) -> None:
    athlete_id = a_generated_week(api, engine)
    # On Wednesday the 20th the athlete confirms an FTP of 260 from that day.
    clock.now = WEDNESDAY_NOON
    confirmed(engine, athlete_id, "ftp", 260.0, None, WEDNESDAY_NOON)
    # In force on Sunday the 24th, 260 is not the week's 250.
    assert thresholds_changed(api) is True
    assert options(api)["applies_thresholds"] is True
    old = {"ftp": 250.0, "lthr": 160.0}
    new = {"ftp": 260.0, "lthr": 160.0}
    # Before any apply, "Made from" says the plan's thresholds (decided by the athlete on
    # 2026-12-09, follow-up of step 14 of stage 3).
    of_the_plan = {
        "ftp": 250.0,
        "lthr": 160.0,
        "threshold_pace": None,
        "css": None,
        "run_lthr": None,
        "thresholds_applied": False,
    }
    assert made_from(api) == of_the_plan
    before = snapshots(engine)

    applied = changed(api, [APPLY_THRESHOLDS])

    after = snapshots(engine)
    # Every session standing from today on is on the FTP of 260; the others as they were.
    for day, status, snapshot in after.values():
        if day >= date(2027, 1, 20) and status == "planned":
            assert snapshot == new
        else:
            assert snapshot == old
    assert any(snapshot == new for _, _, snapshot in after.values())
    assert set(after) == set(before)
    assert thresholds_changed(api) is False
    assert options(api)["applies_thresholds"] is False
    # "Made from" says the thresholds applied, and that they were.
    assert made_from(api) == {**of_the_plan, "ftp": 260.0, "thresholds_applied": True}

    # A session added afterwards is made with the applied thresholds.
    add = an_add(options(api))
    changed(api, [add])
    (first,) = [one for one in snapshots(engine) if one not in after]
    assert snapshots(engine)[first][2] == new

    # The apply reverted: the week is on the plan's thresholds again.
    changed(api, [{"type": "revert_change", "change": applied["change"]}])
    assert thresholds_changed(api) is True
    assert made_from(api) == of_the_plan
    with_first = snapshots(engine)
    changed(api, [an_add(options(api), later=True)])
    (second,) = [one for one in snapshots(engine) if one not in with_first]
    assert snapshots(engine)[second][2] == old


# Monday the 18th at 12:00 in São Paulo: the first day of the week, so every day is from
# today on.
MONDAY_NOON = datetime(2027, 1, 18, 15, 0, tzinfo=UTC)


def run_ceilings(engine: Engine) -> dict[str, list[int | None]]:
    """The beats of the heart rate ceilings of each stored run key session's work steps, by
    id; only the runs that stand."""
    with Session(engine) as session:
        rows = session.scalars(
            select(PlannedSessionRow).where(
                PlannedSessionRow.sport == "run",
                PlannedSessionRow.is_key.is_(True),
                PlannedSessionRow.status == "planned",
            )
        )
        return {
            str(row.id): [
                None if one.hr_ceiling is None else one.hr_ceiling.beats
                for one in flat_steps(steps_from_json(row.steps))
                if one.kind == "work"
            ]
            for row in rows
        }


def test_thresholds_applied_set_the_beats_of_a_runs_ceiling_on_the_runs_lthr_in_force(
    api: TestClient, engine: Engine, clock: Clock
) -> None:
    # The ready triathlete planned with the Polarized file with a ceiling 5 beats below
    # LTHR on its key templates of the bike and the run (the Norwegian step of stage 3),
    # a run's LTHR of 170 confirmed from the 1st of December, and the week of the 18th
    # generated on the 13th with a brief asking for the file's first run key template as
    # its one key session: the plan reads the run's LTHR.
    api.app.state.methodologies = Installed(  # type: ignore[attr-defined]
        [reference.polarized(), ceilinged(methodology_id=CEILINGED_ID)]
    )
    with Session(engine) as session, session.begin():
        athlete = a_ready_triathlete(session, methodology_id=CEILINGED_ID)
        for back in range(28):
            a_day(session, athlete, date(2027, 1, 13) - timedelta(days=back), 50.0, 50.0)
        athlete_id = athlete.id
    with Session(engine) as session, session.begin():
        thresholds.confirm(
            session,
            session.get_one(Athlete, athlete_id),
            sport="run",
            kind="lthr",
            value=170.0,
            valid_from=THRESHOLDS_FROM,
            source="manual",
            now=NOW,
        )
    response = api.post(
        GENERATE,
        json={"week_start": "2027-01-18", "brief": {"keys": [{"template": "run_short_intervals"}]}},
    )
    assert response.status_code == 200, response.text
    made = run_ceilings(engine)
    # The week holds a run key session, each work step's ceiling 170 - 5 = 165.
    assert made
    assert all(beats == [165] * len(beats) and beats for beats in made.values())
    assert thresholds_changed(api) is False
    # "Made from" says the plan's thresholds, the run's LTHR read among them.
    of_the_plan = {
        "ftp": 250.0,
        "lthr": 160.0,
        "threshold_pace": 270.0,
        "css": 105.0,
        "run_lthr": 170.0,
        "thresholds_applied": False,
    }
    assert made_from(api) == of_the_plan

    # On Monday the 18th the athlete confirms a run's LTHR of 176 from that day.
    clock.now = MONDAY_NOON
    with Session(engine) as session, session.begin():
        thresholds.confirm(
            session,
            session.get_one(Athlete, athlete_id),
            sport="run",
            kind="lthr",
            value=176.0,
            valid_from=None,
            source="manual",
            now=MONDAY_NOON,
        )
    assert thresholds_changed(api) is True
    shown = preview(api, [APPLY_THRESHOLDS])["thresholds"]
    assert (shown["before"]["run_lthr"], shown["after"]["run_lthr"]) == (170.0, 176.0)

    changed(api, [APPLY_THRESHOLDS])

    # Every run key session stands from today on: its ceilings are 176 - 5 = 171.
    applied = run_ceilings(engine)
    assert set(applied) == set(made)
    assert all(beats == [171] * len(beats) for beats in applied.values())
    assert thresholds_changed(api) is False
    # "Made from" says the run's LTHR applied, the other thresholds as they were.
    assert made_from(api) == {**of_the_plan, "run_lthr": 176.0, "thresholds_applied": True}


def an_add(found: dict[str, Any], *, later: bool = False) -> dict[str, Any]:
    """An easy session of the shortest length the options offer, at the start of the last
    open day's last window, or at its end less the length when `later`."""
    easy = next(one for one in found["templates"] if not one["key"])
    seconds = easy["lengths"][0]
    day = [one for one in found["days"] if one["open"] and one["windows"]][-1]
    window = day["windows"][-1]
    start = window["start"]
    if later:
        hours, minutes = (int(part) for part in window["end"].split(":"))
        total = hours * 60 + minutes - seconds // 60
        start = f"{total // 60:02d}:{total % 60:02d}"
    return {
        "type": "add_session",
        "day": day["date"],
        "start": start,
        "template": easy["id"],
        "seconds": seconds,
    }


# --- the history of the two -------------------------------------------------------------------


def test_the_history_lists_a_week_made_again_and_its_revert_as_any_change(
    api: TestClient, week: StoredWeek
) -> None:
    made = changed(api, [REGENERATE])

    (entry,) = history(api)
    assert entry["id"] == made["change"]
    assert entry["kinds"] == ["regenerate_week"]
    assert (entry["reverts"], entry["reverted"], entry["changed_later"]) == (None, False, False)
    assert (entry["newest"], entry["takes_revert"], entry["refused"]) == (True, True, None)

    revert = changed(api, [{"type": "revert_change", "change": made["change"]}])

    newest, earlier = history(api)
    assert newest["id"] == revert["change"]
    assert newest["kinds"] == ["revert_change"]
    assert newest["reverts"]["id"] == made["change"]
    assert (newest["newest"], newest["takes_revert"]) == (True, True)
    # Reverted, and already as before it: a second revert of it is refused.
    assert earlier["id"] == made["change"]
    assert (earlier["reverted"], earlier["newest"]) == (True, False)
    assert (earlier["takes_revert"], earlier["refused"]) == (False, ALREADY_AS_BEFORE)
    # Its sessions were set back by the revert, so they are not as its `after` holds them.
    assert earlier["changed_later"] is True


def test_the_history_lists_thresholds_applied_and_their_revert_as_any_change(
    api: TestClient, week: StoredWeek, engine: Engine
) -> None:
    confirmed(engine, week.athlete_id, "ftp", 250.0, FIRST_OF_DECEMBER, NOW)
    confirmed(engine, week.athlete_id, "lthr", 160.0, FIRST_OF_DECEMBER, NOW)
    confirmed(engine, week.athlete_id, "ftp", 260.0, None, NOW)
    applied = changed(api, [APPLY_THRESHOLDS])

    (entry,) = history(api)
    assert entry["kinds"] == ["apply_threshold"]
    assert (entry["reverted"], entry["changed_later"]) == (False, False)
    assert (entry["newest"], entry["takes_revert"], entry["refused"]) == (True, True, None)
    # Every one of the five sessions stands from today on: each is touched.
    assert len(entry["sessions"]) == 5

    changed(api, [{"type": "revert_change", "change": applied["change"]}])

    newest, earlier = history(api)
    assert newest["reverts"]["id"] == applied["change"]
    assert (earlier["reverted"], earlier["takes_revert"]) == (True, False)
    assert earlier["refused"] == ALREADY_AS_BEFORE
