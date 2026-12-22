"""The route of what an edit of a week may hold now: GET /commands/options (spec 12.1, 16;
step 12 of stage 3).

On the made-up week of `tests.editing.stored_week`, on the test database: a week of the
bike alone in the build phase of the shipped Polarized file, from Monday 18 to Sunday
24 January 2027, read on Wednesday the 13th, so every day of it is open. Every field
expected is written out by hand from the week's sessions, its weekly template and the
templates of the file.
"""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.db.models import Plan
from app.editing.store import FILE_CHANGED
from app.main import create_app
from app.methodology.loader import Installed
from tests.api.made_up_plans import ANOTHER_HASH
from tests.conftest import TEST_PASSWORD, make_settings
from tests.editing.stored_week import NOW, StoredWeek, a_stored_week, polarized
from tests.editing.test_store import every_table
from tests.editing.test_store_marker import a_test_week

pytestmark = pytest.mark.db

OPTIONS = "/api/v1/commands/options"
PREVIEW = "/api/v1/commands/preview"
APPLY = "/api/v1/commands/apply"

# The build phase's easy rides: indoors from 45 min to 2 h and outdoors from 1 h to
# 5 h, each bound already on a step of five minutes.
INDOORS = list(range(2_700, 7_201, 300))
OUTDOORS = list(range(3_600, 18_001, 300))
EVENING = [{"start": "17:00", "end": "20:00", "sports": None}]

# What a session of the engine, not locked, takes on an open day, by its kind.
KEY_TAKES = [
    "move_session",
    "swap_sessions",
    "replace_session",
    "change_level",
    "skip_session",
    "delete_session",
    "lock_session",
]
EASY_TAKES = [
    "move_session",
    "swap_sessions",
    "replace_session",
    "resize_session",
    "skip_session",
    "delete_session",
    "lock_session",
]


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


def options(api: TestClient, monday: str = "2027-01-18") -> dict[str, Any]:
    response = api.get(OPTIONS, params={"week_start": monday})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def preview_and_apply(api: TestClient, commands: list[dict[str, Any]]) -> dict[str, Any]:
    body = {"week_start": "2027-01-18", "commands": commands}
    shown = api.post(PREVIEW, json=body)
    assert shown.status_code == 200, shown.text
    applied = api.post(APPLY, json={**body, "token": shown.json()["token"]})
    assert applied.status_code == 200, applied.text
    answer: dict[str, Any] = applied.json()
    return answer


def test_the_options_of_the_week_field_by_field(api: TestClient, week: StoredWeek) -> None:
    assert options(api) == {
        "week_start": "2027-01-18",
        "week_end": "2027-01-24",
        "refused": None,
        # The weekly template: no window on Monday, the evening from Tuesday to
        # Friday, the morning on the weekend; any sport in each.
        "days": [
            {"date": "2027-01-18", "open": True, "windows": []},
            {"date": "2027-01-19", "open": True, "windows": EVENING},
            {"date": "2027-01-20", "open": True, "windows": EVENING},
            {"date": "2027-01-21", "open": True, "windows": EVENING},
            {"date": "2027-01-22", "open": True, "windows": EVENING},
            {
                "date": "2027-01-23",
                "open": True,
                "windows": [{"start": "07:00", "end": "12:00", "sports": None}],
            },
            {
                "date": "2027-01-24",
                "open": True,
                "windows": [{"start": "07:00", "end": "10:00", "sports": None}],
            },
        ],
        # By day and start, as GET /plan/weeks lists them.
        "sessions": [
            # Tuesday's long intervals: three levels.
            {"id": str(week.long_intervals), "takes": KEY_TAKES, "lengths": None, "levels": 3},
            # Wednesday's ride indoors.
            {"id": str(week.easy_indoors), "takes": EASY_TAKES, "lengths": INDOORS, "levels": None},
            # Thursday's short intervals: five levels.
            {"id": str(week.short_intervals), "takes": KEY_TAKES, "lengths": None, "levels": 5},
            # Saturday's long ride and Sunday's ride, outdoors.
            {"id": str(week.long_ride), "takes": EASY_TAKES, "lengths": OUTDOORS, "levels": None},
            {
                "id": str(week.easy_outdoors),
                "takes": EASY_TAKES,
                "lengths": OUTDOORS,
                "levels": None,
            },
        ],
        # The bike's templates of the build phase, keys first, each in the file's order.
        "templates": [
            {
                "id": "bike_short_intervals",
                "name": "Short intervals",
                "sport": "bike",
                "key": True,
                "levels": 5,
                "lengths": None,
            },
            {
                "id": "bike_long_intervals",
                "name": "Long intervals",
                "sport": "bike",
                "key": True,
                "levels": 3,
                "lengths": None,
            },
            {
                "id": "bike_endurance_trainer",
                "name": "Endurance ride indoors",
                "sport": "bike",
                "key": False,
                "levels": None,
                "lengths": INDOORS,
            },
            {
                "id": "bike_endurance_outdoor",
                "name": "Endurance ride outdoors",
                "sport": "bike",
                "key": False,
                "levels": None,
                "lengths": OUTDOORS,
            },
        ],
        "adds": True,
        # The week can be made again (step 14 of stage 3). No threshold is confirmed,
        # so the thresholds in force hold no FTP and cannot set a session on them.
        "regenerates": True,
        "applies_thresholds": False,
        # Today, the 13th, is the week before: the week is not under way (step 8 of
        # stage 4).
        "adapts": False,
    }


def test_the_options_follow_the_week_as_edited_and_the_day(
    api: TestClient, week: StoredWeek, clock: Clock
) -> None:
    preview_and_apply(
        api,
        [
            {"type": "skip_session", "session": str(week.easy_outdoors)},
            {"type": "delete_session", "session": str(week.easy_indoors)},
            {"type": "lock_session", "session": str(week.long_ride)},
        ],
    )
    # Thursday 21 January at noon in São Paulo: Monday to Wednesday have passed.
    clock.now = datetime(2027, 1, 21, 15, 0, tzinfo=UTC)

    found = options(api)

    assert [(one["date"], one["open"]) for one in found["days"]] == [
        ("2027-01-18", False),
        ("2027-01-19", False),
        ("2027-01-20", False),
        ("2027-01-21", True),
        ("2027-01-22", True),
        ("2027-01-23", True),
        ("2027-01-24", True),
    ]
    assert found["sessions"] == [
        # Tuesday's intervals have passed: nothing.
        {"id": str(week.long_intervals), "takes": [], "lengths": None, "levels": None},
        # The deleted ride is not listed; Thursday's intervals are today's.
        {"id": str(week.short_intervals), "takes": KEY_TAKES, "lengths": None, "levels": 5},
        # The long ride is locked: an unlock in place of a lock.
        {
            "id": str(week.long_ride),
            "takes": [*EASY_TAKES[:-1], "unlock_session"],
            "lengths": OUTDOORS,
            "levels": None,
        },
        # The skipped ride takes a delete alone.
        {
            "id": str(week.easy_outdoors),
            "takes": ["delete_session"],
            "lengths": None,
            "levels": None,
        },
    ]
    assert found["adds"] is True
    # The Monday after the week: nothing is open and nothing can be added.
    clock.now = datetime(2027, 1, 25, 15, 0, tzinfo=UTC)
    after = options(api)
    assert all(one["open"] is False for one in after["days"])
    assert all(one["takes"] == [] for one in after["sessions"])
    assert after["adds"] is False


def test_the_options_write_nothing(api: TestClient, week: StoredWeek, engine: Engine) -> None:
    # The first request brings the accounts into their table (spec 5.6); here it has been.
    options(api)
    before = every_table(engine)

    options(api)
    options(api)

    assert every_table(engine) == before


def test_the_options_need_a_login(anonymous: TestClient, week: StoredWeek) -> None:
    assert anonymous.get(OPTIONS, params={"week_start": "2027-01-18"}).status_code == 401


def test_before_there_is_an_athlete_the_options_refuse_as_the_commands_do(
    api: TestClient,
) -> None:
    response = api.get(OPTIONS, params={"week_start": "2027-01-18"})

    assert response.status_code == 409
    assert response.json()["detail"] == NO_ATHLETE


@pytest.mark.parametrize("monday", ["2027-01-25", "2027-01-20"])
def test_a_week_not_generated_is_the_commands_own_refusal(
    api: TestClient, week: StoredWeek, monday: str
) -> None:
    # The Monday after, which no plan generated, and a Wednesday, which is no Monday.
    response = api.get(OPTIONS, params={"week_start": monday})

    assert response.status_code == 409
    assert response.json()["detail"] == "That week has not been generated"


@pytest.mark.parametrize("change", ["gone", "another hash"])
def test_a_week_whose_file_is_not_installed_as_it_was_says_why_in_place(
    api: TestClient, week: StoredWeek, engine: Engine, change: str
) -> None:
    if change == "gone":
        api.app.state.methodologies = Installed([])  # type: ignore[attr-defined]
    else:
        with Session(engine) as session, session.begin():
            session.scalars(select(Plan)).one().methodology_hash = ANOTHER_HASH

    assert options(api) == {
        "week_start": "2027-01-18",
        "week_end": "2027-01-24",
        "refused": (
            "This week was made with a methodology file that is no longer installed."
            " It cannot be edited"
        ),
        "days": [],
        "sessions": [],
        "templates": [],
        "adds": False,
        "regenerates": False,
        "applies_thresholds": False,
        "adapts": False,
    }
    assert FILE_CHANGED.removesuffix(".") == options(api)["refused"]


def test_a_week_whose_threshold_tests_file_changed_says_why_in_place(
    api: TestClient, engine: Engine
) -> None:
    # A test week whose plan read a marker goal under another tests' hash than the
    # installed one (step 16 of stage 3, part 2): refused as a changed methodology file.
    a_test_week(engine)
    assert "move_session" in options(api)["sessions"][2]["takes"]
    with Session(engine) as session, session.begin():
        plan = session.scalars(select(Plan)).one()
        plan.parameters = {
            **plan.parameters,
            "marker": {**plan.parameters["marker"], "tests_sha256": "0" * 64},
        }

    answer = options(api)

    assert answer["refused"] == FILE_CHANGED.removesuffix(".")
    assert (answer["sessions"], answer["regenerates"]) == ([], False)


def test_the_week_start_must_be_a_day(api: TestClient, week: StoredWeek) -> None:
    for sent in ({"week_start": "next week"}, {}):
        response = api.get(OPTIONS, params=sent)
        assert response.status_code == 422
        assert isinstance(response.json()["detail"], list)
    assert date(2027, 1, 18).isoformat() == options(api)["week_start"]
