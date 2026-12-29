"""What the plan's routes answer of a marker goal (step 16 of stage 3, part 2).

On the made-up test week of `tests.editing.test_store_marker`: the week of Monday 18 to
Sunday 24 January 2027, generated on Wednesday the 13th, of the bike alone with the
shipped Polarized file, whose plan read the FTP goal with its day on Thursday the 21st
and a block of 6 weeks. Every value expected is worked out by hand beside its test.
"""

from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.api.plan import goal_changed
from app.main import create_app
from app.methodology.loader import Installed
from app.planner import focus
from app.planner.model import MarkerGoalRead
from tests.api.made_up_plans import store_planned
from tests.conftest import TEST_PASSWORD, make_settings
from tests.editing.stored_week import (
    MADE_AT,
    MONDAY,
    NOW,
    PARAMETERS,
    an_athlete,
    polarized,
    sessions,
)
from tests.editing.test_store_marker import TEST_ID, a_test_week, marker_copy
from tests.strategies import shipped_threshold_tests

WEEKS = "/api/v1/plan/weeks"
PREVIEW = "/api/v1/commands/preview"
APPLY = "/api/v1/commands/apply"

LEFT_OUT = (
    "The test was left out: no window of the week has room for it, or it could not be"
    " planned within the week's rules."
)
AFTER_FTP = (
    "After the test, sync and look at What the rides show in Settings: a threshold is only"
    " ever confirmed by you."
)


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def api(migrated_database: str) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = Clock(NOW)
    app.state.methodologies = Installed([polarized()])
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


def the_week(api: TestClient) -> dict[str, Any]:
    response = api.get(WEEKS, params={"from": "2027-01-18", "to": "2027-01-24"})
    assert response.status_code == 200, response.text
    (week,) = response.json()["weeks"]
    answer: dict[str, Any] = week
    return answer


def the_session(api: TestClient, session_id: object) -> dict[str, Any]:
    response = api.get(f"/api/v1/plan/sessions/{session_id}")
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


@pytest.mark.db
def test_a_test_week_says_its_focus_and_its_test_planned(api: TestClient, engine: Engine) -> None:
    a_test_week(engine)

    week = the_week(api)

    # The block of 6 weeks ends with the week of the 18th: the bike's focus, its test week.
    assert (week["focus"], week["test"]) == (
        "bike",
        {"marker": "ftp", "planned": True, "sentence": None},
    )


@pytest.mark.db
def test_a_test_week_whose_test_was_left_out_says_it(api: TestClient, engine: Engine) -> None:
    # The week's own five sessions under the copy that read the goal: no session is the test.
    store_planned(
        engine,
        an_athlete(engine),
        MONDAY,
        sessions(),
        polarized(),
        made_at=MADE_AT,
        parameters={**PARAMETERS, "marker": marker_copy(shipped_threshold_tests())},
    )

    week = the_week(api)

    assert week["test"] == {"marker": "ftp", "planned": False, "sentence": LEFT_OUT}
    assert focus.TEST_LEFT_OUT == LEFT_OUT


@pytest.mark.db
def test_a_test_deleted_by_hand_is_not_planned_and_not_said_left_out(
    api: TestClient, engine: Engine
) -> None:
    week = a_test_week(engine)
    body = {
        "week_start": "2027-01-18",
        "commands": [{"type": "delete_session", "session": str(week.short_intervals)}],
    }
    token = api.post(PREVIEW, json=body).json()["token"]
    applied = api.post(APPLY, json={**body, "token": token})
    assert applied.status_code == 200, applied.text

    answer = the_week(api)

    assert answer["edited"] is True
    assert answer["test"] == {"marker": "ftp", "planned": False, "sentence": None}
    # The applied change answers the week as the weeks' route does.
    assert applied.json()["week"]["test"] == answer["test"]


@pytest.mark.db
def test_a_week_whose_plan_read_no_goal_says_no_focus_and_no_test(
    api: TestClient, engine: Engine
) -> None:
    a_test_week(engine, with_marker=False)

    week = the_week(api)

    assert (week["focus"], week["test"]) == (None, None)


@pytest.mark.db
def test_the_page_of_a_test_says_what_to_do_after_it(api: TestClient, engine: Engine) -> None:
    week = a_test_week(engine)

    test = the_session(api, week.short_intervals)
    other = the_session(api, week.long_intervals)

    assert test["test"] == {"marker": "ftp", "after": AFTER_FTP}
    assert test["title"] == "FTP test, 20 minutes"
    assert other["test"] is None


@pytest.mark.db
def test_the_page_of_a_test_says_it_whatever_the_plan_read(api: TestClient, engine: Engine) -> None:
    # The session is a test by its template id among the installed tests alone.
    week = a_test_week(engine, with_marker=False)

    assert the_session(api, week.short_intervals)["test"]["marker"] == "ftp"


def test_the_sentences_after_a_test_are_one_by_marker() -> None:
    assert focus.AFTER_TEST == {
        "ftp": AFTER_FTP,
        "threshold_pace": (
            "After the test, confirm the pace you held in its time trial as your threshold pace"
            " in Settings."
        ),
        "css": (
            "After the test, type your two times in Settings to work out your CSS, then confirm it."
        ),
    }
    assert {one.marker for one in shipped_threshold_tests().file.tests} == set(focus.AFTER_TEST)
    assert shipped_threshold_tests().by_marker["ftp"].id == TEST_ID


def test_no_sentence_after_a_test_or_of_a_test_left_out_holds_a_digit() -> None:
    for sentence in (*focus.AFTER_TEST.values(), focus.TEST_LEFT_OUT):
        assert not any(character.isdigit() for character in sentence), sentence


# --- whether the marker goal changed -------------------------------------------------------

# Wednesday 13 January 2027, the day the plans are read on.
TODAY = date(2027, 1, 13)


def goal(day: date, *, marker: str = "ftp", weeks: int = 8) -> MarkerGoalRead:
    sport = {"ftp": "bike", "threshold_pace": "run", "css": "swim"}[marker]
    return MarkerGoalRead(marker=marker, sport=sport, day=day, focus_weeks=weeks)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("made_with", "now", "changed"),
    [
        pytest.param(None, None, False, id="none and none"),
        pytest.param(goal(date(2027, 2, 24)), goal(date(2027, 2, 24)), False, id="the same goal"),
        # Another day of the same test week is another goal: the copy keeps the day.
        pytest.param(goal(date(2027, 2, 24)), goal(date(2027, 2, 25)), True, id="another day"),
        pytest.param(
            goal(date(2027, 2, 24)), goal(date(2027, 2, 24), weeks=6), True, id="another block"
        ),
        pytest.param(
            goal(date(2027, 2, 24)),
            goal(date(2027, 2, 24), marker="threshold_pace"),
            True,
            id="another marker",
        ),
        pytest.param(goal(date(2027, 2, 24)), None, True, id="a goal gone"),
        pytest.param(None, goal(date(2027, 2, 24)), True, id="a goal now where none was"),
        # The test week of Wednesday 6 January ended on Sunday the 10th, before the 13th.
        pytest.param(goal(date(2027, 1, 6)), None, False, id="the plan's goal has passed"),
        pytest.param(
            goal(date(2027, 1, 6)), goal(date(2027, 2, 24)), False, id="passed beside another"
        ),
        pytest.param(None, goal(date(2027, 1, 6)), False, id="the goal read now has passed"),
        # The test week of Monday the 11th ends on Sunday the 17th: not passed on the 13th.
        pytest.param(goal(date(2027, 1, 11)), None, True, id="a test week under way"),
    ],
)
def test_whether_the_goal_changed(
    made_with: MarkerGoalRead | None, now: MarkerGoalRead | None, changed: bool
) -> None:
    assert goal_changed(made_with, now, TODAY) is changed


def test_a_goal_whose_test_week_ends_today_has_not_passed() -> None:
    # The test week of Wednesday 6 January ends on Sunday the 10th.
    assert goal_changed(goal(date(2027, 1, 6)), None, date(2027, 1, 10)) is True
    assert goal_changed(goal(date(2027, 1, 6)), None, date(2027, 1, 11)) is False


@pytest.mark.db
@pytest.mark.parametrize(
    ("language", "title", "after"),
    [
        (
            "pt",
            "Teste de FTP, 20 min",
            "Depois do teste, sincronize e veja O que os pedais mostram, em Configurações:"
            " só você confirma um limiar.",
        ),
        (
            "es",
            "Test de FTP, 20 min",
            "Después del test, sincroniza y mira Lo que muestran las sesiones en bici, en"
            " Configuración: solo tú confirmas un umbral.",
        ),
    ],
)
def test_the_page_of_a_test_says_it_in_the_language_asked_for(
    api: TestClient, engine: Engine, language: str, title: str, after: str
) -> None:
    week = a_test_week(engine)
    api.headers["Accept-Language"] = language

    test = the_session(api, week.short_intervals)

    assert test["test"] == {"marker": "ftp", "after": after}
    assert test["title"] == title
