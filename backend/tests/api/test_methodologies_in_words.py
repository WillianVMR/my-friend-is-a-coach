"""The methodologies of Settings, in the language asked for (decision D23; step 9 of the
languages): what an installed file says of itself and of its templates, the sentences the
code builds from it, and the refusal of one that is not installed.

The files are the installed ones, as the application reads them. The athlete is made up.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import Athlete
from app.main import create_app
from tests.api.test_calendar_in_words import answer, in_each_language
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db


@pytest.fixture
def api(migrated_database: str) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings(database_url=migrated_database))) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


def choose(api: TestClient, header: str | None, methodology_id: str) -> tuple[int, Any]:
    response = api.put(
        "/api/v1/methodologies/chosen",
        json={"id": methodology_id},
        headers={} if header is None else {"Accept-Language": header},
    )
    return response.status_code, response.json()


def by_id(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {one["id"]: one for one in rows}


NAMES = {
    "en": ["Long distance", "Norwegian", "Polarized 80/20", "Pyramidal"],
    "pt": ["Longa distância", "Norueguês", "Polarizado 80/20", "Piramidal"],
    "es": ["Larga distancia", "Noruego", "Polarizado 80/20", "Piramidal"],
}
# As the file folds it, with the line break at its end.
POLARIZED = {
    "en": (
        "Most training time at low intensity, a small share at high intensity, and as little as"
        " possible in between. For the bike, the run and the swim.\n"
    ),
    "pt": (
        "A maior parte do tempo de treino em intensidade baixa, uma proporção pequena em"
        " intensidade alta e o mínimo possível entre as duas. Para a bike, a corrida e a"
        " natação.\n"
    ),
    "es": (
        "La mayor parte del tiempo de entrenamiento en intensidad baja, una proporción pequeña en"
        " intensidad alta y lo mínimo posible entre las dos. Para la bici, la carrera a pie y la"
        " natación.\n"
    ),
}
MEANT_FOR = {
    "en": "Meant for a half or a full distance triathlon.",
    "pt": "Pensada para um triathlon de meia distância ou de distância completa.",
    "es": "Pensada para un triatlón de media distancia o de distancia completa.",
}
NOT_INSTALLED = {
    "en": "That methodology is not installed",
    "pt": "Essa metodologia não está instalada",
    "es": "Esa metodología no está instalada",
}


@in_each_language
def test_the_list_and_the_choice(
    api: TestClient, engine: Engine, header: str | None, language: str
) -> None:
    with Session(engine) as session, session.begin():
        session.add(Athlete(name="Test Athlete", intervals_athlete_id="i0001"))

    listed = answer(api, header, "methodologies")
    status, chosen = choose(api, header, "polarized_80_20")

    assert (status, chosen["chosen"]) == (200, "polarized_80_20")
    for installed in (listed["installed"], chosen["installed"]):
        # In the order of the English names, in every language.
        assert [one["name"] for one in installed] == NAMES[language]
        found = by_id(installed)
        assert found["polarized_80_20"]["summary"] == POLARIZED[language]
        assert found["polarized_80_20"]["meant_for"] is None
        assert found["long_distance"]["meant_for"]["sentence"] == MEANT_FOR[language]


@in_each_language
def test_a_methodology_that_is_not_installed(
    api: TestClient, engine: Engine, header: str | None, language: str
) -> None:
    with Session(engine) as session, session.begin():
        session.add(Athlete(name="Test Athlete", intervals_athlete_id="i0001"))
    refused = {"detail": NOT_INSTALLED[language]}

    assert answer(api, header, "methodologies/not_made", 404) == refused
    assert choose(api, header, "not_made") == (404, refused)


@in_each_language
def test_the_detail_of_norwegian(api: TestClient, header: str | None, language: str) -> None:
    detail = answer(api, header, "methodologies/norwegian")
    template = by_id(detail["templates"])["bike_threshold_8min"]
    rules = {one["rule"]: one["sentence"] for one in detail["rules"]}

    assert (
        detail["name"]
        == {
            "en": "Norwegian",
            "pt": "Norueguês",
            "es": "Noruego",
        }[language]
    )
    assert (
        detail["summary"]
        == {
            "en": (
                "Most training time at low intensity, with frequent threshold work held just below"
                " threshold by power, pace and a heart rate ceiling, and a small share at high"
                " intensity. Single threshold sessions, and double-threshold days, two short"
                " threshold sessions on one day, on the weekdays the athlete names. An"
                " approximation of the Norwegian method without lactate control. For the bike, the"
                " run and the swim.\n"
            ),
            "pt": (
                "A maior parte do tempo de treino em intensidade baixa, com esforços de limiar"
                " frequentes, mantidos logo abaixo do limiar pela potência, pelo ritmo e por um"
                " teto de frequência cardíaca, e uma proporção pequena em intensidade alta."
                " Treinos simples de limiar e dias de limiar duplo, com dois treinos curtos de"
                " limiar no mesmo dia, nos dias da semana que você indicar. Uma aproximação do"
                " método norueguês sem controle de lactato. Para a bike, a corrida e a natação.\n"
            ),
            "es": (
                "La mayor parte del tiempo de entrenamiento en intensidad baja, con trabajo de"
                " umbral frecuente, mantenido justo por debajo del umbral mediante la potencia, el"
                " ritmo y un techo de frecuencia cardíaca, y una proporción pequeña en intensidad"
                " alta. Sesiones simples de umbral y días de doble umbral, con dos sesiones cortas"
                " de umbral en un mismo día, los días de la semana que tú indiques. Una"
                " aproximación al método noruego sin control de lactato. Para la bici, la carrera"
                " a pie y la natación.\n"
            ),
        }[language]
    )
    assert (template["name"], template["description"], template["hr_ceiling"]) == {
        "en": (
            "Threshold 8-minute repeats",
            "Repeats of eight minutes just under FTP with two easy minutes between, after a long"
            " warm-up. Hold the effort controlled and under threshold, and heart rate at or below"
            " the ceiling; if easing off does not bring it back under, end the session there. One"
            " more repeat at each level.\n",
            "A heart rate ceiling on every work step: 5 beats below LTHR.",
        ),
        "pt": (
            "Limiar, tiros de 8 min",
            "Tiros de oito minutos logo abaixo do FTP, com dois minutos leves entre eles, depois"
            " de um aquecimento longo. Mantenha o esforço controlado e abaixo do limiar, e a"
            " frequência cardíaca no teto ou abaixo dele; se diminuir a intensidade não fizer com"
            " que ela volte a ficar abaixo do teto, encerre o treino ali. Um tiro a mais a cada"
            " nível.\n",
            "Um teto de frequência cardíaca em cada etapa de esforço: 5 batimentos abaixo do LTHR.",
        ),
        "es": (
            "Umbral, series de 8 min",
            "Series de ocho minutos justo por debajo del FTP, con dos minutos suaves entre ellas,"
            " después de un calentamiento largo. Mantén el esfuerzo controlado y por debajo del"
            " umbral, y la frecuencia cardíaca en el techo o por debajo de él; si bajar la"
            " intensidad no hace que vuelva a quedar por debajo del techo, termina la sesión ahí."
            " Una serie más en cada nivel.\n",
            "Un techo de frecuencia cardíaca en cada paso de trabajo: 5 latidos por debajo del"
            " LTHR.",
        ),
    }[language]
    assert (
        detail["key_sessions"]["double_days"]["sentence"]
        == {
            "en": (
                "Double threshold days: two threshold sessions on one day, on the weekdays the"
                " athlete names, in build weeks only, each at its template's first level, the"
                " second starting at least 6 hours after the first ends; at most 2 double days a"
                " week."
            ),
            "pt": (
                "Dias de limiar duplo: dois treinos de limiar no mesmo dia, nos dias da semana que"
                " você indicar, só em semanas de construção, cada um no primeiro nível do seu"
                " modelo de treino, o segundo começando pelo menos 6 horas depois do fim do"
                " primeiro; no máximo 2 dias de limiar duplo por semana."
            ),
            "es": (
                "Días de doble umbral: dos sesiones de umbral en un mismo día, los días de la"
                " semana que tú indiques, solo en semanas de construcción, cada una en el primer"
                " nivel de su plantilla, y la segunda empieza al menos 6 horas después del final"
                " de la primera; 2 días de doble umbral por semana como máximo."
            ),
        }[language]
    )
    assert {
        phase["double_days"]["sentence"] for phase in detail["phases"] if phase["double_days"]
    } == {detail["key_sessions"]["double_days"]["sentence"]}
    assert (rules["min_hours_between_key_sessions"], rules["max_hard_days_in_row"]) == {
        "en": ("At least 44 hours between two key sessions.", "At most one hard day in a row."),
        "pt": (
            "Pelo menos 44 horas entre dois treinos-chave.",
            "Nunca dois dias fortes seguidos.",
        ),
        "es": (
            "Al menos 44 horas entre dos sesiones clave.",
            "Nunca dos días fuertes seguidos.",
        ),
    }[language]


@in_each_language
def test_the_progressions_and_a_phases_own_templates(
    api: TestClient, header: str | None, language: str
) -> None:
    detail = answer(api, header, "methodologies/long_distance")
    phases = {one["name"]: one for one in detail["phases"]}
    peak = by_id(phases["peak"]["key_templates"])

    building, tapering = {
        "en": (
            "Three weeks of building, each 6% above the build week before it, then one lighter"
            " week at 65% of the last build week.",
            "Two weeks of tapering, at 65% then 45% of the load of the last week before the taper,"
            " keeping the intensity.",
        ),
        "pt": (
            "Três semanas de construção, cada uma 6% acima da semana de construção anterior, e"
            " depois uma semana mais leve, com 65% da última semana de construção.",
            "Duas semanas de polimento, com 65% e depois 45% da carga da última semana antes do"
            " polimento, mantendo a intensidade.",
        ),
        "es": (
            "Tres semanas de construcción, cada una un 6\u00a0% por encima de la semana de"
            " construcción anterior, y luego una semana más suave, al 65\u00a0% de la última"
            " semana de construcción.",
            "Dos semanas de afinamiento, al 65\u00a0% y luego al 45\u00a0% de la carga de la"
            " última semana antes del afinamiento, manteniendo la intensidad.",
        ),
    }[language]
    assert (detail["progression"], phases["peak"]["progression"]) == (building, building)
    assert phases["taper"]["progression"] == tapering
    assert detail["meant_for"]["sentence"] == MEANT_FOR[language]
    assert (
        peak["bike_half_durability"]["name"]
        == {
            "en": "Long ride with a late race block",
            "pt": "Pedal longo, bloco final de prova",
            "es": "Salida larga en bici, bloque final de competición",
        }[language]
    )
    # A number written as a word in English is one in every language.
    assert (
        by_id(detail["templates"])["swim_css_100s"]["name"]
        == {
            "en": "CSS hundreds",
            "pt": "Tiros de cem metros em CSS",
            "es": "Series de cien metros a CSS",
        }[language]
    )


@pytest.mark.parametrize("header", ["pt", "es"])
@pytest.mark.parametrize(
    "methodology_id", ["polarized_80_20", "pyramidal", "norwegian", "long_distance"]
)
def test_a_source_is_named_as_published_and_every_number_is_the_files(
    api: TestClient, methodology_id: str, header: str
) -> None:
    path = f"methodologies/{methodology_id}"
    english, worded = answer(api, None, path), answer(api, header, path)

    # What a source backs has words (`test_sources_in_words.py`); its title and author do not.
    for one, other in zip(worded.pop("sources"), english.pop("sources"), strict=True):
        assert {**one, "supports": None} == {**other, "supports": None}
    assert numbers_and_codes(worded) == numbers_and_codes(english)
    # And what has words has them: none of these is left in English.
    for one, other in zip(texts_of(worded), texts_of(english), strict=True):
        assert one != other


WORDED = {"name", "summary", "description", "sentence", "progression", "hr_ceiling"}


def texts_of(detail: dict[str, Any]) -> list[str]:
    """Every text of a detail that has words, but a phase's name, which is a code."""
    found: list[str] = []

    def look(value: Any) -> None:
        if isinstance(value, list):
            for one in value:
                look(one)
        elif isinstance(value, dict):
            for key, one in value.items():
                if key in WORDED and isinstance(one, str) and not a_phases(value, key):
                    found.append(one)
                else:
                    look(one)

    look(detail)
    assert len(found) > 20
    return found


def numbers_and_codes(value: Any) -> Any:
    """An answer without the texts that have words."""
    if isinstance(value, list):
        return [numbers_and_codes(one) for one in value]
    if isinstance(value, dict):
        return {
            key: numbers_and_codes(one)
            for key, one in value.items()
            if key not in WORDED or a_phases(value, key)
        }
    return value


def a_phases(value: dict[str, Any], key: str) -> bool:
    return key == "name" and "key_templates" in value
