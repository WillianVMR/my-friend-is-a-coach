"""The thresholds of Settings, in the language asked for (decision D23; step 7 of the
languages): why a typed value, a claimed estimate and two test times are refused.

It is noon on Tuesday 1 December 2026 for the athlete, as in `tests.api.test_athlete`, and
everything here is made up.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.db.models import Athlete
from tests.api import test_athlete as settings
from tests.api.test_calendar_in_words import in_each_language
from tests.api.test_editor_in_words import refused

pytestmark = pytest.mark.db

server = settings.server
clock = settings.clock
anonymous = settings.anonymous
api = settings.api
athlete = settings.athlete


def typed(sport: str, kind: str, **more: Any) -> dict[str, Any]:
    return {"sport": sport, "kind": kind, "source": "manual", **more}


@pytest.mark.parametrize(
    ("body", "said"),
    [
        pytest.param(
            typed("bike", "ftp", value=49),
            {
                "en": "An FTP is between 50 and 600 watts",
                "pt": "Um FTP fica entre 50 e 600 watts",
                "es": "Un FTP está entre 50 y 600 vatios",
            },
            id="a bound",
        ),
        pytest.param(
            typed("run", "threshold_pace", pace="2:29"),
            {
                "en": "A threshold pace is between 2:30 and 10:00 per kilometre",
                "pt": "Um ritmo de limiar fica entre 2:30 e 10:00 por quilômetro",
                "es": "Un ritmo umbral está entre 2:30 y 10:00 por kilómetro",
            },
            id="a bound of a pace",
        ),
        pytest.param(
            typed("swim", "lthr", value=150.5),
            {
                "en": "An LTHR is a whole number of beats per minute",
                "pt": "Um LTHR é um número inteiro de batimentos por minuto",
                "es": "Un LTHR es un número entero de latidos por minuto",
            },
            id="a form",
        ),
        pytest.param(
            typed("swim", "css", pace="1:4"),
            {
                "en": (
                    "A CSS is written as minutes and two digits of seconds, like 1:40,"
                    " or with a half second, like 1:40.5"
                ),
                "pt": (
                    "Um CSS é escrito com os minutos e dois dígitos de segundos, como 1:40,"
                    " ou com meio segundo, como 1:40,5"
                ),
                "es": (
                    "Un CSS se escribe con los minutos y dos dígitos de segundos, como 1:40,"
                    " o con medio segundo, como 1:40,5"
                ),
            },
            id="a CSS as text",
        ),
        pytest.param(
            typed("run", "max_hr", value=185, valid_from="2026-12-02"),
            {
                "en": "A threshold cannot hold from a day that is still to come",
                "pt": "Um limiar não pode entrar em vigor em um dia que ainda não chegou",
                "es": "Un umbral no puede entrar en vigor en un día que aún no ha llegado",
            },
            id="a day to come",
        ),
    ],
)
@in_each_language
def test_a_threshold_that_cannot_be(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    header: str | None,
    language: str,
    body: dict[str, Any],
    said: dict[str, str],
) -> None:
    assert refused(api, header, settings.THRESHOLDS, body) == (422, said[language])
    assert settings.rows(engine) == 0


@pytest.mark.parametrize(
    ("body", "said"),
    [
        pytest.param(
            typed("bike", "ftp", value=265),
            {
                "en": "That is not our estimate any more. Look at what your rides show again",
                "pt": ("Essa não é mais a nossa estimativa. Veja de novo o que os pedais mostram"),
                "es": (
                    "Esa ya no es nuestra estimación."
                    " Mira de nuevo lo que muestran las salidas en bici"
                ),
            },
            id="bike",
        ),
        pytest.param(
            typed("run", "threshold_pace", pace="4:10"),
            {
                "en": (
                    "That is not a pace your runs propose now. Look at what your runs show again"
                ),
                "pt": (
                    "Esse não é um ritmo proposto agora pelas suas corridas."
                    " Veja de novo o que as corridas mostram"
                ),
                "es": (
                    "Ese no es un ritmo propuesto ahora por tus sesiones de carrera."
                    " Mira de nuevo lo que muestran las sesiones de carrera"
                ),
            },
            id="run",
        ),
        pytest.param(
            typed("swim", "css", pace="1:34.5"),
            {
                "en": (
                    "That is not a CSS your swims propose now. Look at what your swims show again"
                ),
                "pt": (
                    "Esse não é um CSS proposto agora pelos seus treinos de natação."
                    " Veja de novo o que os treinos de natação mostram"
                ),
                "es": (
                    "Ese no es un CSS propuesto ahora por tus sesiones de natación."
                    " Mira de nuevo lo que muestran las sesiones de natación"
                ),
            },
            id="swim",
        ),
    ],
)
@in_each_language
def test_an_estimate_claimed_that_is_gone(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    header: str | None,
    language: str,
    body: dict[str, Any],
    said: dict[str, str],
) -> None:
    """With nothing recorded, there is no estimate of ours to take."""
    body = {**body, "source": "estimated"}

    assert refused(api, header, settings.THRESHOLDS, body) == (409, said[language])
    assert settings.rows(engine) == 0


@in_each_language
def test_two_test_times_that_give_no_css(
    api: TestClient, header: str | None, language: str
) -> None:
    def said(time_400m: str, time_200m: str) -> tuple[int, str]:
        body = {"time_400m": time_400m, "time_200m": time_200m}
        return refused(api, header, settings.CSS_FROM_TEST, body)

    assert said("3:00", "3:10") == (
        422,
        {
            "en": "The 400 m time has to be slower than the 200 m time",
            "pt": "O tempo dos 400 m precisa ser maior que o tempo dos 200 m",
            "es": "El tiempo de los 400 m debe ser mayor que el tiempo de los 200 m",
        }[language],
    )
    assert said("4:50", "3:12") == (
        422,
        {
            "en": "Those test times give a CSS outside 0:50 to 5:00 per 100 m",
            "pt": "Esses tempos de teste dão um CSS fora da faixa de 0:50 a 5:00 por 100 m",
            "es": "Esos tiempos de test dan un CSS fuera del rango de 0:50 a 5:00 por 100 m",
        }[language],
    )
