"""The tool `get_methodology` (spec 15). Every methodology here but the shipped one is made up."""

import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.chat.tools.methodology import GET_METHODOLOGY, NONE_CHOSEN, methodology_result
from app.methodology.loader import Installed, load_installed
from tests.api.test_plan import an_athlete, the_settings
from tests.chat.tools.world import Rows, call, read, refusal
from tests.methodology.documents import document, write
from tests.methodology.test_shipped import SOURCE_IDS

pytestmark = pytest.mark.db


def an_athlete_who_chose(engine: Engine, methodology_id: str | None) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        if methodology_id is not None:
            the_settings(session, athlete, methodology_id=methodology_id)
        return athlete.id


def test_the_methodology_chosen_is_its_page(engine: Engine, tmp_path: Path) -> None:
    """Worked out by hand from `document()`, as the route's own test does: 3h is 10,800 s
    and 20m 1,200 s; the base phase lays low 0.75 and moderate 0.15 over the zones and one
    key session a week at most."""
    write(tmp_path, document())
    installed = load_installed(tmp_path)
    athlete_id = an_athlete_who_chose(engine, "made_up")
    cycle = (
        "Two weeks of building, each 5% above the build week before it, "
        "then one lighter week at 70% of the last build week."
    )

    def shares(target: float, low: float, high: float) -> dict[str, float]:
        return {"target_share": target, "min_share": low, "max_share": high}

    def template(
        name: str, description: str, kind: str, place: str, category: str, **shape: Any
    ) -> Any:
        # The file's ids, which `propose_changes` names a template by (step 9 of stage 4).
        ids = {
            "Made-up intervals": "bike_made_up_intervals",
            "Made-up tempo": "bike_made_up_tempo",
            "Made-up easy ride indoors": "bike_made_up_easy_trainer",
            "Made-up easy ride outdoors": "bike_made_up_easy_outdoor",
        }
        return {
            "id": ids[name],
            "name": name,
            "description": description,
            "kind": kind,
            "sport": "bike",
            "environment": place,
            "category": category,
            "distance": None,
            "long": False,
            "steps": None,
            "level_count": None,
            "first_level": None,
            "last_level": None,
            "fill": None,
            **shape,
        }

    def ftp(kind: str, seconds: int | None, low: float, high: float, **more: Any) -> Any:
        # A field that does not apply to a step is left out, not sent as null.
        length = {} if seconds is None else {"seconds": seconds}
        return {"kind": kind, **length, **more, "anchor": "ftp", "range": [low, high]}

    assert call(engine, installed, athlete_id, GET_METHODOLOGY, {}) == {
        "name": "Made-up method",
        "version": 1,
        "summary": "An invented methodology, for tests only.",
        "sports": ["bike"],
        "meant_for": None,
        "sources": [
            {
                "id": "a-2001",
                "title": "An invented book",
                "author": "A. Nobody",
                "year": 2001,
                "url": "https://example.org/invented",
                "supports": "the shares of the three zones",
            },
            {
                "id": "b-nd",
                "title": "An invented article",
                "author": "B. Nobody",
                "year": None,
                "url": None,
                "supports": "the rest",
            },
        ],
        "distribution": {
            "low": shares(0.7, 0.6, 0.8),
            "moderate": shares(0.2, 0.1, 0.3),
            "high": shares(0.1, 0.05, 0.2),
            "short_week_under_seconds": 10_800,
            "short_week_tolerance_seconds": 1_200,
        },
        "key_sessions": {
            "per_week_min": 1,
            "per_week_max": 2,
            "per_sport_most": [{"sport": "bike", "most": 2}],
            # The made-up file plans no double threshold day.
            "double_days": None,
        },
        "templates": [
            # 10m is 600 s, 2m 120 s, 5m 300 s, 3m 180 s and 3m30s 210 s; the work step's
            # length and the repeat's count are the levels', named as in the file.
            template(
                "Made-up intervals",
                "Invented repeats, longer at each level.",
                "key",
                "trainer",
                "high",
                steps=[
                    ftp("warmup", 600, 0.5, 0.6),
                    {
                        "repeat_of_level": "reps",
                        "steps": [
                            ftp("work", None, 1.0, 1.1, seconds_of_level="work"),
                            ftp("recovery", 120, 0.4, 0.5),
                        ],
                    },
                    ftp("cooldown", 300, 0.5, 0.6),
                ],
                level_count=2,
                first_level=[{"name": "reps", "count": 3}, {"name": "work", "seconds": 180}],
                last_level=[{"name": "reps", "count": 4}, {"name": "work", "seconds": 210}],
            ),
            # 20m is 1,200 s.
            template(
                "Made-up tempo",
                "One invented block at a steady effort.",
                "key",
                "trainer",
                "moderate",
                steps=[
                    ftp("warmup", 600, 0.5, 0.6),
                    ftp("work", 1200, 0.8, 0.9),
                    ftp("cooldown", 300, 0.5, 0.6),
                ],
            ),
            # 45m is 2,700 s, 1h30m 5,400 s, 1h 3,600 s and 3h 10,800 s.
            template(
                "Made-up easy ride indoors",
                "An invented easy ride on the trainer.",
                "fill",
                "trainer",
                "low",
                fill={
                    "shortest_seconds": 2_700,
                    "longest_seconds": 5_400,
                    "anchor": "ftp",
                    "range": [0.5, 0.7],
                },
            ),
            template(
                "Made-up easy ride outdoors",
                "An invented easy ride outside, by heart rate.",
                "fill",
                "outdoor",
                "low",
                fill={
                    "shortest_seconds": 3_600,
                    "longest_seconds": 10_800,
                    "anchor": "lthr",
                    "range": [0.7, 0.8],
                    "power_equivalent": [0.55, 0.7],
                },
            ),
        ],
        # Of the week's time in its own sport, the bike's.
        "long_session": [{"sport": "bike", "most_share_of_the_sports_week_time": 0.4}],
        "progression": cycle,
        "rules": [
            {"rule": "max_hard_days_in_row", "sentence": "At most two hard days in a row."},
            {
                "rule": "min_hours_between_key_sessions",
                "sentence": "At least 36 hours between two key sessions.",
            },
            {"rule": "max_fitness_ramp_per_week", "sentence": "Fitness rises by at most 4 a week."},
            {"rule": "max_sessions_per_day", "sentence": "At most two sessions on a day."},
            {
                "rule": "key_bike_power_sessions_on_trainer",
                "sentence": (
                    "Key bike sessions above low intensity are ridden on the trainer, by power."
                ),
            },
            {
                "rule": "recovery_week_every",
                "sentence": "A recovery week at least every three weeks.",
            },
        ],
        "phases": [
            {
                "name": "base",
                "low": shares(0.75, 0.6, 0.8),
                "moderate": shares(0.15, 0.1, 0.3),
                "high": shares(0.1, 0.05, 0.2),
                "key_sessions_per_week_min": 1,
                "key_sessions_per_week_max": 1,
                "progression": cycle,
                "double_days": None,
                "weeks": None,
                "key_templates": None,
            }
        ],
    }


# What the tool adds to each template from the file, which the page does not show (step C4
# of the coach).
FROM_THE_FILE = ("steps", "level_count", "first_level", "last_level", "fill")


def without_the_files_shapes(result: dict[str, Any]) -> dict[str, Any]:
    """The tool's answer without what it adds to each template from the file."""

    def template(one: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in one.items() if key not in FROM_THE_FILE}

    return {
        **result,
        "templates": [template(one) for one in result["templates"]],
        "phases": [
            {
                **phase,
                "key_templates": None
                if phase["key_templates"] is None
                else [template(one) for one in phase["key_templates"]],
            }
            for phase in result["phases"]
        ],
    }


def as_the_tool(page: dict[str, Any], source_ids: list[str]) -> dict[str, Any]:
    """The methodology's page, its fields selected and renamed as the tool's, and each
    source given the id pinned for it, which the page does not show."""

    def shares(zone: dict[str, float]) -> dict[str, float]:
        return {"target_share": zone["target"], "min_share": zone["min"], "max_share": zone["max"]}

    def template(one: dict[str, Any]) -> dict[str, Any]:
        # The heart rate ceiling's sentence is the page's and not the tool's.
        return {key: value for key, value in one.items() if key != "hr_ceiling"}

    distribution = page["distribution"]
    return {
        **{key: page[key] for key in ("name", "version", "summary", "sports")},
        "meant_for": page["meant_for"],
        "sources": [
            {"id": source_id, **source}
            for source_id, source in zip(source_ids, page["sources"], strict=True)
        ],
        "distribution": {
            "low": shares(distribution["low"]),
            "moderate": shares(distribution["moderate"]),
            "high": shares(distribution["high"]),
            "short_week_under_seconds": distribution["short_week_under_seconds"],
            "short_week_tolerance_seconds": distribution["short_week_tolerance_seconds"],
        },
        "key_sessions": {
            "per_week_min": page["key_sessions"]["per_week_min"],
            "per_week_max": page["key_sessions"]["per_week_max"],
            "per_sport_most": [
                {"sport": one["sport"], "most": one["max"]}
                for one in page["key_sessions"]["per_sport_max"]
            ],
            "double_days": page["key_sessions"]["double_days"],
        },
        "templates": [template(one) for one in page["templates"]],
        "long_session": [
            {
                "sport": one["sport"],
                "most_share_of_the_sports_week_time": one["max_share_of_week"],
            }
            for one in page["long_session"]
        ],
        "progression": page["progression"],
        "rules": [{"rule": one["rule"], "sentence": one["sentence"]} for one in page["rules"]],
        "phases": [
            {
                "name": one["name"],
                "low": shares(one["low"]),
                "moderate": shares(one["moderate"]),
                "high": shares(one["high"]),
                "key_sessions_per_week_min": one["per_week_min"],
                "key_sessions_per_week_max": one["per_week_max"],
                "progression": one["progression"],
                "double_days": one["double_days"],
                "weeks": one["weeks"],
                "key_templates": (
                    None
                    if one["key_templates"] is None
                    else [template(each) for each in one["key_templates"]]
                ),
            }
            for one in page["phases"]
        ],
    }


def test_the_shipped_methodology_chosen_is_the_page_of_the_route(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    chosen = read(api, "/api/v1/methodologies")["chosen"]

    assert without_the_files_shapes(
        call(engine, installed, rows.athlete_id, GET_METHODOLOGY, {})
    ) == as_the_tool(read(api, f"/api/v1/methodologies/{chosen}"), SOURCE_IDS[f"{chosen}.yaml"])


def test_each_source_is_given_with_the_id_a_note_cites_it_by(
    engine: Engine, tmp_path: Path
) -> None:
    """Worked out by hand: two sources by Nobody in 2001 share an id and take a letter
    each in the file's order, one with no year takes nd, and Ødegård folds to odegard."""
    data = document()
    data["sources"] = [
        {"title": "First", "author": "Nobody A, Other B", "year": 2001, "supports": "the zones"},
        {"title": "Second", "author": "Nobody A", "supports": "the levels"},
        {"title": "Third", "author": "Ødegård K", "year": 1999, "supports": "the taper"},
        {"title": "Fourth", "author": "Nobody, Other", "year": 2001, "supports": "the rest"},
    ]
    write(tmp_path, data)
    installed = load_installed(tmp_path)
    athlete_id = an_athlete_who_chose(engine, "made_up")

    sources = call(engine, installed, athlete_id, GET_METHODOLOGY, {})["sources"]

    assert [(one["id"], one["title"], one["author"], one["year"]) for one in sources] == [
        ("nobody-2001a", "First", "Nobody A, Other B", 2001),
        ("nobody-nd", "Second", "Nobody A", None),
        ("odegard-1999", "Third", "Ødegård K", 1999),
        ("nobody-2001b", "Fourth", "Nobody, Other", 2001),
    ]


def test_the_tool_answers_what_its_pure_function_gives_for_the_file_chosen(
    engine: Engine, tmp_path: Path
) -> None:
    write(tmp_path, document())
    installed = load_installed(tmp_path)
    athlete_id = an_athlete_who_chose(engine, "made_up")

    assert call(engine, installed, athlete_id, GET_METHODOLOGY, {}) == (
        methodology_result(installed["made_up"]).model_dump(mode="json")
    )


def test_the_long_session_s_share_is_said_to_be_of_its_own_sport_s_time() -> None:
    assert "of the week's time in its own sport" in GET_METHODOLOGY.description
    assert "longest share of the week" not in GET_METHODOLOGY.description


@pytest.mark.parametrize("stored", [None, "no_longer_installed"])
def test_with_no_methodology_chosen_that_is_installed_it_refuses(
    engine: Engine, installed: Installed, stored: str | None
) -> None:
    athlete_id = an_athlete_who_chose(engine, stored)

    assert refusal(engine, installed, athlete_id, GET_METHODOLOGY, {}) == NONE_CHOSEN


def test_before_the_first_sync_it_refuses(engine: Engine, installed: Installed) -> None:
    assert refusal(engine, installed, uuid.uuid7(), GET_METHODOLOGY, {}) == NO_ATHLETE
