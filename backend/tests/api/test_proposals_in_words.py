"""What the rides, runs and swims show in Settings, in the language asked for (decision D23;
step 7 of the languages): what a proposal assumes, and why there is none.

The 90 days end on Tuesday 1 December 2026, as in `tests.api.test_athlete`, and everything
here is made up.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.db.models import Athlete
from tests.api import test_athlete as settings
from tests.api.test_calendar_in_words import answer, in_each_language

pytestmark = pytest.mark.db

server = settings.server
clock = settings.clock
anonymous = settings.anonymous
api = settings.api
athlete = settings.athlete

RIDES_ASSUME = {
    "en": (
        "This FTP comes from your best 3- to 15-minute efforts of the last 90 days, read as 95%"
        " of the power they point to. It assumes each was ridden as hard as you could hold for"
        " that long; if some were not, it can be too high or too low."
    ),
    "pt": (
        "Este FTP vem dos seus melhores esforços de 3 a 15 minutos dos últimos 90 dias, lido"
        " como 95% da potência que eles indicam. Ele presume que cada um foi feito na maior"
        " intensidade que você conseguia manter por esse tempo; se alguns não foram, ele pode"
        " ser alto demais ou baixo demais."
    ),
    "es": (
        "Este FTP proviene de tus mejores esfuerzos de 3 a 15 minutos de los últimos 90 días,"
        " leído como el 95\u00a0% de la potencia que indican. Da por supuesto que cada uno se"
        " hizo a la mayor intensidad que podías mantener durante ese tiempo; si algunos no se"
        " hicieron así, puede ser demasiado alto o demasiado bajo."
    ),
}
RUNS_ASSUME = {
    "en": (
        "This pace comes from your best 3- to 30-minute efforts on outdoor runs of the last 90"
        " days, each corrected for hills by grade-adjusted pace. It assumes each was run as hard"
        " as you could hold for that long; if some were not, it can be too slow or too fast."
    ),
    "pt": (
        "Este ritmo vem dos seus melhores esforços de 3 a 30 minutos em corridas ao ar livre dos"
        " últimos 90 dias, cada um com as subidas e descidas corrigidas pelo ritmo ajustado à"
        " inclinação. Ele presume que cada um foi feito na maior intensidade que você conseguia"
        " manter por esse tempo; se alguns não foram, ele pode ser lento demais ou rápido demais."
    ),
    "es": (
        "Este ritmo proviene de tus mejores esfuerzos de 3 a 30 minutos en sesiones de carrera al"
        " aire libre de los últimos 90 días, cada uno con las subidas y bajadas corregidas"
        " mediante el ritmo ajustado a la pendiente. Da por supuesto que cada uno se hizo a la"
        " mayor intensidad que podías mantener durante ese tiempo; si algunos no se hicieron así,"
        " puede ser demasiado lento o demasiado rápido."
    ),
}
SWIMS_ASSUME = {
    "en": (
        "This CSS comes from your fastest 400 m and 200 m laps in the pool of the last 90 days,"
        " by the CSS test's formula. It assumes both were swum as hard as you could hold for that"
        " distance. Sets in training rarely are, so it is more often too slow than too fast, and"
        " a slower CSS is never proposed."
    ),
    "pt": (
        "Este CSS vem das suas voltas mais rápidas de 400 m e 200 m na piscina nos últimos 90"
        " dias, pela fórmula do teste de CSS. Ele presume que as duas foram nadadas na maior"
        " intensidade que você conseguia manter por essa distância. As séries dos treinos"
        " raramente são nadadas assim, por isso ele é lento demais com mais frequência do que"
        " rápido demais, e um CSS mais lento nunca é proposto."
    ),
    "es": (
        "Este CSS proviene de tus vueltas más rápidas de 400 m y 200 m en piscina de los últimos"
        " 90 días, según la fórmula del test de CSS. Da por supuesto que las dos se nadaron a la"
        " mayor intensidad que podías mantener durante esa distancia. Las series de los"
        " entrenamientos rara vez se nadan así, por eso es demasiado lento con más frecuencia que"
        " demasiado rápido, y nunca se propone un CSS más lento."
    ),
}


def shown(api: TestClient, header: str | None) -> list[dict[str, Any]]:
    """What the rides, the runs and the swims show, in that order."""
    found: list[dict[str, Any]] = answer(api, header, "athlete/threshold-proposals")["proposals"]
    assert [one["sport"] for one in found] == ["bike", "run", "swim"]
    return found


@in_each_language
def test_with_no_run_and_no_swim_each_says_why_without_a_stop(
    api: TestClient, athlete: Athlete, header: str | None, language: str
) -> None:
    rides, runs, swims = shown(api, header)

    assert rides["shorter"] is None
    # The screen closes a why with a full stop of its own; what is assumed holds its own.
    assert (runs["no_fit"], runs["why"]) == (
        "no_efforts",
        {
            "en": (
                "No outdoor run of the last 90 days with an altitude profile lasts 3 minutes,"
                " so there is no pace to propose"
            ),
            "pt": (
                "Nenhuma corrida ao ar livre dos últimos 90 dias com perfil de altitude chega a"
                " 3 minutos, por isso não há ritmo para propor"
            ),
            "es": (
                "Ninguna sesión de carrera al aire libre de los últimos 90 días con perfil de"
                " altitud llega a 3 minutos, por eso no hay ningún ritmo que proponer"
            ),
        }[language],
    )
    assert (swims["no_fit"], swims["why"]) == (
        "no_400",
        {
            "en": (
                "No pool swim of the last 90 days has a lap of exactly 400 m, so there is no CSS"
                " to propose"
            ),
            "pt": (
                "Nenhum treino de natação na piscina dos últimos 90 dias tem uma volta de"
                " exatamente 400 m, por isso não há CSS para propor"
            ),
            "es": (
                "Ninguna sesión de natación en piscina de los últimos 90 días tiene una vuelta de"
                " exactamente 400 m, por eso no hay ningún CSS que proponer"
            ),
        }[language],
    )
    assert (runs["assumes"], swims["assumes"]) == (RUNS_ASSUME[language], SWIMS_ASSUME[language])


@in_each_language
def test_with_a_proposal_each_says_what_it_assumes_and_no_why(
    api: TestClient, engine: Engine, athlete: Athlete, header: str | None, language: str
) -> None:
    settings.ride(engine, athlete, "2026-11-20", dict.fromkeys((180, 300, 600, 720), 300.0))
    settings.run(engine, athlete, "2026-11-20", settings.on_a_line(4.0, 200.0))
    settings.swim(engine, athlete, "2026-11-20", settings.TEST_SET)

    rides, runs, swims = shown(api, header)

    assert [one["verdict"] for one in (rides, runs, swims)] == ["candidate"] * 3
    assert rides["shorter"]["assumes"] == RIDES_ASSUME[language]
    assert (runs["why"], runs["assumes"]) == (None, RUNS_ASSUME[language])
    assert (swims["why"], swims["assumes"]) == (None, SWIMS_ASSUME[language])
