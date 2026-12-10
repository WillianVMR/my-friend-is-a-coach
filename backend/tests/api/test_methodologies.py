"""The methodologies installed and the athlete's choice (spec 3.4, 9 and 16).

Every methodology here is made up (`tests/methodology/documents.py`), written to
a directory of the test and put on `app.state.methodologies` in place of the
shipped ones. One test reads the shipped file through the real application, for
the shape of its detail only.
"""

import hashlib
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.methodologies import read_methodology
from app.db.base import Base
from app.db.models import Athlete, PlanningSetting
from app.main import create_app
from app.methodology.loader import INSTALLED_DIR, load_file, load_installed
from tests.conftest import TEST_PASSWORD, make_settings
from tests.methodology.documents import FILE_NAME, document, write

pytestmark = pytest.mark.db

LIST = "/api/v1/methodologies"
CHOSEN = "/api/v1/methodologies/chosen"
PREFERENCES = "/api/v1/preferences"

NOT_INSTALLED = "That methodology is not installed"


def named(methodology_id: str, name: str) -> dict[str, Any]:
    return document() | {"id": methodology_id, "name": name}


def summary(methodology_id: str, name: str) -> dict[str, Any]:
    return {
        "id": methodology_id,
        "name": name,
        "version": 1,
        "summary": "An invented methodology, for tests only.",
        "sports": ["bike"],
        "meant_for": None,
    }


# By name, then by id; neither the order of the ids nor that of the files.
INSTALLED = [
    summary("z_first", "A first made-up method"),
    summary("made_up", "Made-up method"),
    summary("a_twin", "Twin method"),
    summary("b_twin", "Twin method"),
]


@pytest.fixture
def made_up(tmp_path: Path) -> Path:
    directory = tmp_path / "installed"
    directory.mkdir()
    write(directory, document())
    write(directory, named("a_twin", "Twin method"), "a_twin.yaml")
    write(directory, named("b_twin", "Twin method"), "b_twin.yaml")
    write(directory, named("z_first", "A first made-up method"), "z_first.yaml")
    return directory


@pytest.fixture
def anonymous(migrated_database: str, made_up: Path) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
    app.state.methodologies = load_installed(made_up)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    return anonymous


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete", intervals_athlete_id="i0001")
        session.add(athlete)
    return athlete


def choose(api: TestClient, methodology_id: str) -> dict[str, Any]:
    response = api.put(CHOSEN, json={"id": methodology_id})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def rows(engine: Engine) -> list[tuple[Any, ...]]:
    with Session(engine) as session:
        return [tuple(row) for row in session.execute(select(PlanningSetting.__table__))]


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


# --- the session and the cache ------------------------------------------------------------


def test_every_route_needs_a_login(anonymous: TestClient, athlete: Athlete, engine: Engine) -> None:
    assert anonymous.get(LIST).status_code == 401
    assert anonymous.get(f"{LIST}/made_up").status_code == 401
    assert anonymous.put(CHOSEN, json={"id": "made_up"}).status_code == 401
    assert rows(engine) == []


def test_every_answer_is_not_to_be_stored(api: TestClient, engine: Engine) -> None:
    responses = [
        api.get(LIST),
        api.get(f"{LIST}/made_up"),
        api.get(f"{LIST}/not_made"),
        # Without an athlete: the 409.
        api.put(CHOSEN, json={"id": "made_up"}),
    ]
    with Session(engine) as session, session.begin():
        session.add(Athlete(name="Test Athlete", intervals_athlete_id="i0001"))
    responses += [api.put(CHOSEN, json={"id": "made_up"}), api.put(CHOSEN, json={"id": "x"})]

    assert [response.status_code for response in responses] == [200, 200, 404, 409, 200, 404]
    for response in responses:
        assert response.headers["cache-control"] == "no-store"


# --- the list -------------------------------------------------------------------------------


def test_before_there_is_an_athlete_the_installed_ones_are_listed(api: TestClient) -> None:
    response = api.get(LIST)

    assert response.status_code == 200
    assert response.json() == {
        "athlete": False,
        "chosen": None,
        "gone": None,
        "installed": INSTALLED,
        "not_meant_for_goal": None,
    }


def test_before_a_choice_none_is_chosen(api: TestClient, athlete: Athlete) -> None:
    assert api.get(LIST).json() == {
        "athlete": True,
        "chosen": None,
        "gone": None,
        "installed": INSTALLED,
        "not_meant_for_goal": None,
    }


def test_a_read_writes_nothing(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    choose(api, "made_up")
    before = every_table(engine)

    assert api.get(LIST).status_code == 200
    assert api.get(f"{LIST}/made_up").status_code == 200
    assert every_table(engine) == before


def test_a_choice_no_longer_installed_counts_as_none_and_the_answer_says_so(
    api: TestClient, athlete: Athlete, engine: Engine, tmp_path: Path
) -> None:
    choose(api, "made_up")
    left = tmp_path / "left"
    left.mkdir()
    write(left, named("a_twin", "Twin method"), "a_twin.yaml")
    api.app.state.methodologies = load_installed(left)  # type: ignore[attr-defined]
    before = every_table(engine)

    assert api.get(LIST).json() == {
        "athlete": True,
        "chosen": None,
        "gone": "made_up",
        "installed": [summary("a_twin", "Twin method")],
        "not_meant_for_goal": None,
    }
    # Kept as it was: installed again, it is the one chosen.
    assert every_table(engine) == before


# --- the choice -----------------------------------------------------------------------------


def test_a_choice_goes_round(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    after = choose(api, "b_twin")

    assert after == {
        "athlete": True,
        "chosen": "b_twin",
        "gone": None,
        "installed": INSTALLED,
        "not_meant_for_goal": None,
    }
    assert api.get(LIST).json() == after
    with Session(engine) as session:
        row = session.scalars(select(PlanningSetting)).one()
        assert (row.athlete_id, row.methodology_id) == (athlete.id, "b_twin")
        # The limits and the preferences made with the row are their defaults.
        assert (
            row.max_sessions_per_day,
            row.weekly_minutes_max,
            row.long_ride_day,
            row.rest_day,
            row.easy_rides,
        ) == (2, None, None, None, "trainer")


def test_another_choice_replaces_the_first(api: TestClient, athlete: Athlete) -> None:
    choose(api, "b_twin")

    assert choose(api, "z_first")["chosen"] == "z_first"
    assert api.get(LIST).json()["chosen"] == "z_first"


def test_the_same_choice_twice_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = choose(api, "made_up")
    before = every_table(engine)

    assert choose(api, "made_up") == first
    # Every column, `updated_at` among them, is as it was.
    assert every_table(engine) == before


def test_a_gone_choice_is_replaced_by_choosing_again(
    api: TestClient, athlete: Athlete, tmp_path: Path
) -> None:
    choose(api, "made_up")
    left = tmp_path / "left"
    left.mkdir()
    write(left, named("a_twin", "Twin method"), "a_twin.yaml")
    api.app.state.methodologies = load_installed(left)  # type: ignore[attr-defined]

    assert choose(api, "a_twin") == {
        "athlete": True,
        "chosen": "a_twin",
        "gone": None,
        "installed": [summary("a_twin", "Twin method")],
        "not_meant_for_goal": None,
    }


def test_the_choice_and_the_preferences_leave_each_other_alone(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    choose(api, "made_up")
    preferences = {
        "long_ride_day": "sat",
        "rest_day": "mon",
        "easy_rides": "outdoor",
        "long_run_day": "wed",
        "bricks": {"sat": "bike_run"},
        "split": {"bike": 100},
        "doubles": ["tue"],
    }
    assert api.put(PREFERENCES, json=preferences).status_code == 200

    assert api.get(LIST).json()["chosen"] == "made_up"

    choose(api, "a_twin")

    # The split too, which the athlete of the bike alone has read.
    assert api.get(PREFERENCES).json() == {
        "athlete": True,
        **preferences,
        "split": [{"sport": "bike", "percent": 100}],
        "split_read": True,
        "split_rules": {"step": 5, "least": 10},
        # Neither made-up file plans double threshold days.
        "doubles_offered": False,
        "split_start": [{"sport": "bike", "percent": 100}],
    }
    assert len(rows(engine)) == 1


def test_without_an_athlete_nothing_can_be_chosen(api: TestClient, engine: Engine) -> None:
    response = api.put(CHOSEN, json={"id": "made_up"})

    assert (response.status_code, response.json()["detail"]) == (409, NO_ATHLETE)
    assert rows(engine) == []


def test_without_an_athlete_the_409_comes_before_the_id_is_looked_at(
    api: TestClient, engine: Engine
) -> None:
    response = api.put(CHOSEN, json={"id": "not_made"})

    assert (response.status_code, response.json()["detail"]) == (409, NO_ATHLETE)
    assert rows(engine) == []


def test_an_id_not_installed_cannot_be_chosen(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    choose(api, "made_up")
    before = every_table(engine)

    response = api.put(CHOSEN, json={"id": "not_made_up_here"})

    assert (response.status_code, response.json()) == (404, {"detail": NOT_INSTALLED})
    # The id sent is not repeated.
    assert "not_made_up_here" not in response.text
    assert every_table(engine) == before


def test_an_id_not_installed_makes_no_row(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    assert api.put(CHOSEN, json={"id": "chosen"}).status_code == 404
    assert rows(engine) == []


@pytest.mark.parametrize("sent", [{}, {"id": 7}, {"id": None}, {"name": "made_up"}])
def test_what_the_framework_refuses_is_its_own_list(
    api: TestClient, athlete: Athlete, engine: Engine, sent: dict[str, Any]
) -> None:
    response = api.put(CHOSEN, json=sent)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert rows(engine) == []


# --- the detail -----------------------------------------------------------------------------


def test_the_detail_of_a_methodology(api: TestClient, made_up: Path) -> None:
    """Every field of the made-up file's detail, worked out by hand from `document()`.

    3h is 10,800 s and 20m 1,200 s. The step cycle (2, 1, 0.05, 0.7) reads as
    two build weeks 5% apart and one lighter week at 70%. The base phase lays
    low 0.75 and moderate 0.15 over the zones, and one key session a week at
    most over the sessions; the rest is the file's.
    """
    response = api.get(f"{LIST}/made_up")

    assert response.status_code == 200
    cycle = (
        "Two weeks of building, each 5% above the build week before it, "
        "then one lighter week at 70% of the last build week."
    )
    assert response.json() == {
        "id": "made_up",
        "name": "Made-up method",
        "version": 1,
        "summary": "An invented methodology, for tests only.",
        "sports": ["bike"],
        "meant_for": None,
        "sha256": hashlib.sha256((made_up / FILE_NAME).read_bytes()).hexdigest(),
        "sources": [
            {
                "title": "An invented book",
                "author": "A. Nobody",
                "year": 2001,
                "url": "https://example.org/invented",
                "supports": "the shares of the three zones",
            },
            {
                "title": "An invented article",
                "author": "B. Nobody",
                "year": None,
                "url": None,
                "supports": "the rest",
            },
        ],
        "distribution": {
            "basis": "time_in_zone",
            "low": {"target": 0.7, "min": 0.6, "max": 0.8},
            "moderate": {"target": 0.2, "min": 0.1, "max": 0.3},
            "high": {"target": 0.1, "min": 0.05, "max": 0.2},
            "short_week_under_seconds": 10_800,
            "short_week_tolerance_seconds": 1_200,
        },
        "key_sessions": {
            "per_week_min": 1,
            "per_week_max": 2,
            "per_sport_max": [{"sport": "bike", "max": 2}],
            "double_days": None,
        },
        "templates": [
            {
                "id": "bike_made_up_intervals",
                "name": "Made-up intervals",
                "description": "Invented repeats, longer at each level.",
                "kind": "key",
                "sport": "bike",
                "environment": "trainer",
                "category": "high",
                "hr_ceiling": None,
                "distance": None,
                "long": False,
            },
            {
                "id": "bike_made_up_tempo",
                "name": "Made-up tempo",
                "description": "One invented block at a steady effort.",
                "kind": "key",
                "sport": "bike",
                "environment": "trainer",
                "category": "moderate",
                "hr_ceiling": None,
                "distance": None,
                "long": False,
            },
            {
                "id": "bike_made_up_easy_trainer",
                "name": "Made-up easy ride indoors",
                "description": "An invented easy ride on the trainer.",
                "kind": "fill",
                "sport": "bike",
                "environment": "trainer",
                "category": "low",
                "hr_ceiling": None,
                "distance": None,
                "long": False,
            },
            {
                "id": "bike_made_up_easy_outdoor",
                "name": "Made-up easy ride outdoors",
                "description": "An invented easy ride outside, by heart rate.",
                "kind": "fill",
                "sport": "bike",
                "environment": "outdoor",
                "category": "low",
                "hr_ceiling": None,
                "distance": None,
                "long": False,
            },
        ],
        "long_session": [{"sport": "bike", "max_share_of_week": 0.4}],
        "progression": cycle,
        "rules": [
            {
                "rule": "max_hard_days_in_row",
                "invariant": "W-HARDROW",
                "sentence": "At most two hard days in a row.",
            },
            {
                "rule": "min_hours_between_key_sessions",
                "invariant": "W-SPACING",
                "sentence": "At least 36 hours between two key sessions.",
            },
            {
                "rule": "max_fitness_ramp_per_week",
                "invariant": "W-RAMP",
                "sentence": "Fitness rises by at most 4 a week.",
            },
            {
                "rule": "max_sessions_per_day",
                "invariant": "S-DAYMAX",
                "sentence": "At most two sessions on a day.",
            },
            {
                "rule": "key_bike_power_sessions_on_trainer",
                "invariant": "S-ENV",
                "sentence": (
                    "Key bike sessions above low intensity are ridden on the trainer, by power."
                ),
            },
            {
                "rule": "recovery_week_every",
                "invariant": "B-RECOVERY",
                "sentence": "A recovery week at least every three weeks.",
            },
        ],
        "phases": [
            {
                "name": "base",
                "low": {"target": 0.75, "min": 0.6, "max": 0.8},
                "moderate": {"target": 0.15, "min": 0.1, "max": 0.3},
                "high": {"target": 0.1, "min": 0.05, "max": 0.2},
                "per_week_min": 1,
                "per_week_max": 1,
                "progression": cycle,
                "double_days": None,
                # The base takes the weeks that remain: none of its own.
                "weeks": None,
                "key_templates": None,
            }
        ],
    }


def test_the_phases_come_in_their_order_whatever_the_files(api: TestClient, tmp_path: Path) -> None:
    phased = document()
    phased["phases"] = {
        "taper": {
            "progression": {
                "weekly_load": {
                    "strategy": "taper",
                    "params": {"weeks": 2, "volume_factors": [0.6, 0.4], "keep_intensity": True},
                }
            }
        },
        "build": {"weeks": 3, "key_sessions": {"per_week": {"min": 2, "max": 2}}},
        "peak": {"weeks": 1},
    }
    directory = tmp_path / "phased"
    directory.mkdir()
    write(directory, phased)
    api.app.state.methodologies = load_installed(directory)  # type: ignore[attr-defined]

    phases = api.get(f"{LIST}/made_up").json()["phases"]

    cycle = (
        "Two weeks of building, each 5% above the build week before it, "
        "then one lighter week at 70% of the last build week."
    )
    # Build and peak last the weeks they say; the taper has none of its own,
    # though its progression lasts two.
    assert [
        (one["name"], one["per_week_min"], one["weeks"], one["progression"]) for one in phases
    ] == [
        ("build", 2, 3, cycle),
        ("peak", 1, 1, cycle),
        (
            "taper",
            1,
            None,
            "Two weeks of tapering, at 60% then 40% of the load of the last week "
            "before the taper, keeping the intensity.",
        ),
    ]


def test_the_detail_needs_no_athlete_and_writes_nothing(api: TestClient, engine: Engine) -> None:
    before = every_table(engine)

    assert api.get(f"{LIST}/a_twin").json()["name"] == "Twin method"
    assert every_table(engine) == before


@pytest.mark.parametrize("unknown", ["not_made", "chosen", "MADE_UP"])
def test_a_methodology_not_installed_is_not_found(api: TestClient, unknown: str) -> None:
    response = api.get(f"{LIST}/{unknown}")

    assert (response.status_code, response.json()) == (404, {"detail": NOT_INSTALLED})


def test_the_shipped_methodology_has_a_detail_of_the_same_shape(
    migrated_database: str,
) -> None:
    """Through the real application and its shipped file: the shape, not every number."""
    with TestClient(create_app(make_settings(database_url=migrated_database))) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        listed = client.get(LIST).json()
        detail = client.get(f"{LIST}/polarized_80_20").json()

    assert "polarized_80_20" in [one["id"] for one in listed["installed"]]
    assert set(detail) == {
        "id",
        "name",
        "version",
        "summary",
        "sports",
        "meant_for",
        "sha256",
        "sources",
        "distribution",
        "key_sessions",
        "templates",
        "long_session",
        "progression",
        "rules",
        "phases",
    }
    assert detail["sports"] == ["bike", "run", "swim"]
    assert {template["sport"] for template in detail["templates"]} == {"bike", "run", "swim"}
    assert [(one["sport"], one["max"]) for one in detail["key_sessions"]["per_sport_max"]] == [
        ("bike", 2),
        ("run", 1),
        ("swim", 1),
    ]
    assert [(phase["name"], phase["weeks"]) for phase in detail["phases"]] == [
        ("base", None),
        ("build", 7),
        ("taper", None),
    ]
    assert {template["kind"] for template in detail["templates"]} == {"key", "fill"}
    assert "recovery_week_every" in [rule["rule"] for rule in detail["rules"]]
    assert all(rule["sentence"].endswith(".") for rule in detail["rules"])
    assert detail["phases"][-1]["progression"].startswith("Two weeks of tapering")


# The sentence of a heart rate ceiling of 5 beats below LTHR, as `HrCeiling.describe` says
# it: "beats", plural, for 5.
FIVE_BELOW = "A heart rate ceiling on every work step: 5 beats below LTHR."


def test_the_norwegian_files_four_threshold_rides_and_runs_say_their_ceiling() -> None:
    """The schema's sentence, on the two threshold rides and the two threshold runs of
    the shipped Norwegian file and on no other template, every fill template included."""
    detail = read_methodology(load_file(INSTALLED_DIR / "norwegian.yaml"))

    assert [(one.id, one.hr_ceiling) for one in detail.templates if one.hr_ceiling] == [
        ("bike_threshold_8min", FIVE_BELOW),
        ("bike_threshold_12min", FIVE_BELOW),
        ("run_threshold_6min", FIVE_BELOW),
        ("run_threshold_3min", FIVE_BELOW),
    ]
    assert all(one.hr_ceiling is None for one in detail.templates if one.kind == "fill")
    assert len([one for one in detail.templates if one.hr_ceiling is None]) == (
        len(detail.templates) - 4
    )


@pytest.mark.parametrize("file_name", ["polarized_80_20.yaml", "pyramidal.yaml"])
def test_the_other_shipped_files_say_no_ceiling(file_name: str) -> None:
    detail = read_methodology(load_file(INSTALLED_DIR / file_name))

    assert detail.templates
    assert [one.hr_ceiling for one in detail.templates] == [None] * len(detail.templates)
