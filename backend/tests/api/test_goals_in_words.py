"""The goal of Settings, in the language asked for (decision D23; step 8 of the languages):
why an event or a marker goal is refused, and the two notes under a goal in force.

It is noon on Tuesday 1 December 2026 for the athlete, as in `tests.api.test_goals`, and
everything here is made up.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.db.models import Athlete
from tests.api import test_goals as goals
from tests.api.test_calendar_in_words import answer, in_each_language
from tests.api.test_editor_in_words import refused

pytestmark = pytest.mark.db

clock = goals.clock
anonymous = goals.anonymous
api = goals.api
athlete = goals.athlete

FTP = {"type": "marker", "marker": "ftp", "date": "2027-01-31"}


def changed(
    api: TestClient, header: str | None, goal_id: str, body: dict[str, Any]
) -> tuple[int, str]:
    """The status and the sentence of a change that is refused."""
    response = api.put(
        f"{goals.GOALS}/{goal_id}",
        json=body,
        headers={} if header is None else {"Accept-Language": header},
    )
    return response.status_code, response.json()["detail"]


def marker(api: TestClient, day: str) -> None:
    response = api.post(goals.GOALS, json={**FTP, "date": day})
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    ("body", "said"),
    [
        pytest.param(
            goals.event(date="2026-11-30"),
            {
                "en": "An event cannot be on a day that has passed",
                "pt": "Uma prova não pode ser em um dia que já passou",
                "es": "Una prueba no puede ser en un día que ya pasó",
            },
            id="an event",
        ),
        pytest.param(
            goals.event(distance_km=1001),
            {
                "en": "The distance has to be between 1 and 1,000 km",
                "pt": "A distância precisa estar entre 1 e 1.000 km",
                "es": "La distancia debe estar entre 1 y 1.000 km",
            },
            id="a distance",
        ),
        pytest.param(
            goals.triathlon(format="custom", legs={"swim_km": 0.05, "bike_km": 40, "run_km": 10}),
            {
                "en": "The swim has to be between 0.1 and 100 km",
                "pt": "A natação precisa ter entre 0,1 e 100 km",
                "es": "La natación debe tener entre 0,1 y 100 km",
            },
            id="a leg",
        ),
        pytest.param(
            {**FTP, "focus_weeks": 5},
            {
                "en": "A focus block lasts 6, 7 or 8 weeks",
                "pt": "Um bloco de foco dura 6, 7 ou 8 semanas",
                "es": "Un bloque de enfoque dura 6, 7 u 8 semanas",
            },
            id="a marker goal",
        ),
        pytest.param(
            {**FTP, "target": 601},
            {
                "en": "An FTP is between 50 and 600 watts",
                "pt": "Um FTP fica entre 50 e 600 watts",
                "es": "Un FTP está entre 50 y 600 vatios",
            },
            id="a marker goal's target, in the thresholds' words",
        ),
    ],
)
@in_each_language
def test_what_cannot_be_a_goal(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    header: str | None,
    language: str,
    body: dict[str, Any],
    said: dict[str, str],
) -> None:
    assert refused(api, header, goals.GOALS, body) == (422, said[language])
    assert goals.count(engine) == 0


@in_each_language
def test_two_events_on_one_day_and_a_goal_that_is_not_there(
    api: TestClient, athlete: Athlete, header: str | None, language: str
) -> None:
    goals.post(api)

    assert refused(api, header, goals.GOALS, goals.event(name="Another made-up race")) == (
        409,
        {
            "en": "There is already an event on that day",
            "pt": "Já há uma prova nesse dia",
            "es": "Ya hay una prueba ese día",
        }[language],
    )
    assert changed(api, header, str(uuid.uuid4()), goals.event(status="active")) == (
        404,
        {
            "en": "There is no such goal",
            "pt": "Esse objetivo não existe",
            "es": "Ese objetivo no existe",
        }[language],
    )


@in_each_language
def test_a_goal_whose_day_has_passed(
    api: TestClient,
    athlete: Athlete,
    clock: goals.Clock,
    header: str | None,
    language: str,
) -> None:
    goals.post(api, date="2026-12-05")
    marker(api, "2026-12-06")
    ids = [one["id"] for one in api.get(goals.GOALS).json()["in_force"]]
    clock.now = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)

    assert [
        changed(api, header, ids[0], goals.event(status="active")),
        changed(api, header, ids[1], {**FTP, "status": "active"}),
    ] == [
        (409, one)
        for one in {
            "en": ("This event's day has passed", "This goal's test day has passed"),
            "pt": ("O dia desta prova já passou", "O dia do teste deste objetivo já passou"),
            "es": ("El día de esta prueba ya pasó", "El día del test de este objetivo ya pasó"),
        }[language]
    ]


# --- the notes under a goal in force --------------------------------------------------------------

WAITS_FOR_THE_EVENT = {
    "en": "The plan aims at the A event before this one first.",
    "pt": "O plano é feito primeiro para a prova A que vem antes deste objetivo.",
    "es": "El plan se hace primero para la prueba A anterior a este objetivo.",
}
WAITS_FOR_THE_MARKER_GOAL = {
    "en": "The plan reads the marker goal with the earlier test week first.",
    "pt": "O plano leva em conta primeiro o objetivo de limiar cuja semana de teste vem antes.",
    "es": "El plan tiene en cuenta primero el objetivo de umbral cuya semana de test va antes.",
}
IN_THE_LAST_WEEKS = {
    "en": "Its test week is in the last weeks before your A event: the plan holds no test there.",
    "pt": (
        "A semana de teste deste objetivo está entre as últimas semanas antes da sua prova A:"
        " o plano não tem teste nessa semana."
    ),
    "es": (
        "La semana de test de este objetivo está entre las últimas semanas antes de tu prueba A:"
        " el plan no tiene ningún test esa semana."
    ),
}
NOT_A_RECOVERY_WEEK = {
    "en": "Its test week is not a recovery week of the plan towards your A event.",
    "pt": (
        "A semana de teste deste objetivo não é uma semana de recuperação do plano para a sua"
        " prova A."
    ),
    "es": (
        "La semana de test de este objetivo no es una semana de recuperación del plan para tu"
        " prueba A."
    ),
}


@in_each_language
def test_a_goal_the_plan_does_not_plan_yet_says_why(
    api: TestClient, athlete: Athlete, header: str | None, language: str
) -> None:
    """Under an event and under a marker goal alike."""
    goals.post(api)
    goals.post(api, name="A later fondo", date="2027-08-15")
    marker(api, "2027-06-02")

    assert goals.said_of(answer(api, header, "goals")) == [
        ("Made-up Gran Fondo", None),
        ("ftp", WAITS_FOR_THE_EVENT[language]),
        ("A later fondo", WAITS_FOR_THE_EVENT[language]),
    ]


@in_each_language
def test_the_later_of_two_marker_goals_says_it_waits(
    api: TestClient, athlete: Athlete, header: str | None, language: str
) -> None:
    marker(api, "2027-01-31")
    marker(api, "2027-03-28")

    assert goals.said_of(answer(api, header, "goals")) == [
        ("ftp", None),
        ("ftp", WAITS_FOR_THE_MARKER_GOAL[language]),
    ]


@pytest.mark.parametrize(
    ("day", "note"),
    [
        pytest.param("2027-05-05", IN_THE_LAST_WEEKS, id="the taper"),
        pytest.param("2027-04-14", NOT_A_RECOVERY_WEEK, id="a build week"),
    ],
)
@in_each_language
def test_a_marker_goal_beside_the_a_event_says_its_test_week(
    api: TestClient,
    athlete: Athlete,
    header: str | None,
    language: str,
    day: str,
    note: dict[str, str],
) -> None:
    """The answer to setting it says it too."""
    goals.chosen(api)
    goals.post(api)
    response = api.post(
        goals.GOALS,
        json={**FTP, "date": day},
        headers={} if header is None else {"Accept-Language": header},
    )
    assert response.status_code == 200, response.text

    assert goals.noted_of(response.json()) == [
        ("ftp", note[language]),
        ("Made-up Gran Fondo", None),
    ]
    assert goals.noted_of(answer(api, header, "goals")) == goals.noted_of(response.json())
