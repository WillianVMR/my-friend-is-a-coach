"""The Calendar and the pages of an activity, a planned session and a race day, in the
language asked for (decision D23; step 3 of the languages).

What a test's own session says after it is in `test_plan_marker.py`, and the refusals of an
answer to an edit outside in `test_publish_outside.py`, beside the rows they need. It is
noon on Tuesday 1 December 2026 for the athlete, and everything here is made up.
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.db.models import Athlete
from tests.api import test_matched as matched
from tests.api.made_up_plans import ANOTHER_HASH
from tests.api.test_calendar import INTERVALS, LONG_RIDE, MONDAY, planned_on, store
from tests.api.test_measured_session import pace_work, stored, work
from tests.api.test_race_day import add_event, confirm
from tests.api.test_readiness import amber_today
from tests.api.test_readiness import store as store_wellness

pytestmark = pytest.mark.db

api = matched.api
athlete = matched.athlete

# What a request says of its language, and the language it is answered in.
ASKED = [(None, "en"), ("pt-BR,pt;q=0.9", "pt"), ("es", "es")]
in_each_language = pytest.mark.parametrize(("header", "language"), ASKED)

SHORT_INTERVALS = {"en": "Short intervals", "pt": "Intervalos curtos", "es": "Intervalos cortos"}


def answer(api: TestClient, header: str | None, path: str, status: int = 200) -> Any:
    response = api.get(
        f"/api/v1/{path}", headers={} if header is None else {"Accept-Language": header}
    )
    assert response.status_code == status, response.text
    return response.json()


# --- the Calendar ---------------------------------------------------------------------------------


@in_each_language
def test_readiness_and_its_label(
    api: TestClient, engine: Engine, athlete: Athlete, header: str | None, language: str
) -> None:
    store_wellness(engine, athlete, amber_today())

    readiness = answer(api, header, "calendar?from=2026-12-01&to=2026-12-01")["readiness"]

    assert readiness["state"] == "amber"
    assert (readiness["sentence"], readiness["label"]) == {
        "en": (
            "Resting heart rate above your usual range.",
            "Decision support, not a medical judgment.",
        ),
        "pt": (
            "Frequência cardíaca em repouso acima da sua faixa habitual.",
            "Apoio à decisão, não avaliação médica.",
        ),
        "es": (
            "Frecuencia cardíaca en reposo por encima de tu rango habitual.",
            "Apoyo a la decisión, no una valoración médica.",
        ),
    }[language]


@in_each_language
def test_readiness_of_two_flags_joined(
    api: TestClient, engine: Engine, athlete: Athlete, header: str | None, language: str
) -> None:
    days = amber_today()
    # Two hours under the usual eight.
    days[0]["sleep_seconds"] = 21_600
    store_wellness(engine, athlete, days)

    readiness = answer(api, header, "calendar?from=2026-12-01&to=2026-12-01")["readiness"]

    assert (
        readiness["sentence"]
        == {
            "en": (
                "Resting heart rate above your usual range."
                " Last night's sleep more than 90 minutes below your usual."
            ),
            "pt": (
                "Frequência cardíaca em repouso acima da sua faixa habitual."
                " Sono da última noite mais de 90 minutos abaixo do seu habitual."
            ),
            "es": (
                "Frecuencia cardíaca en reposo por encima de tu rango habitual."
                " Sueño de la última noche más de 90 minutos por debajo de lo habitual en ti."
            ),
        }[language]
    )


@in_each_language
def test_a_target_not_shown_and_the_reasons_of_a_week(
    api: TestClient, engine: Engine, athlete: Athlete, header: str | None, language: str
) -> None:
    store(engine, athlete, MONDAY, [INTERVALS, LONG_RIDE], methodology_hash=ANOTHER_HASH)

    (week,) = answer(api, header, "calendar?from=2026-11-25&to=2026-11-25")["weeks"]

    (key,) = planned_on(week, INTERVALS.day)
    (long,) = planned_on(week, LONG_RIDE.day)
    assert week["planned"]["intensity"]["no_target"] == {
        "case": "changed",
        "sentence": {
            "en": (
                "The methodology file has changed since this week was planned,"
                " so its target is not shown."
            ),
            "pt": (
                "O arquivo da metodologia mudou desde que esta semana foi planejada,"
                " por isso o alvo da semana não é mostrado."
            ),
            "es": (
                "El archivo de la metodología ha cambiado desde que se planificó esta semana,"
                " por eso no se muestra el objetivo de la semana."
            ),
        }[language],
    }
    assert [one["reason"]["sentence"] for one in (key, long)] == {
        "en": ["One of the week's key sessions.", "The week's long ride."],
        "pt": ["Um dos treinos-chave da semana.", "O pedal longo da semana."],
        "es": ["Una de las sesiones clave de la semana.", "La salida larga en bici de la semana."],
    }[language]
    # The first title is a template's name; the other, which no template has, stays as stored.
    assert (key["title"], long["title"]) == (SHORT_INTERVALS[language], "Long ride")


@in_each_language
def test_the_title_of_the_session_an_activity_carried_out(
    api: TestClient, engine: Engine, athlete: Athlete, header: str | None, language: str
) -> None:
    week = matched.Week(engine, athlete)

    matches = answer(api, header, "calendar?from=2026-11-25&to=2026-11-25")["matches"]
    activity = answer(api, header, f"activities/{week.tue_ride}")

    titles = {one["session_id"]: one["session_title"] for one in matches}
    assert titles[str(week.tue)] == SHORT_INTERVALS[language]
    assert activity["planned"]["session_title"] == SHORT_INTERVALS[language]


# --- a planned session ----------------------------------------------------------------------------


@in_each_language
def test_a_sessions_reason_and_why_its_work_and_ceiling_are_not_read(
    api: TestClient, engine: Engine, athlete: Athlete, header: str | None, language: str
) -> None:
    # The plan held no LTHR, and the activity's recording is still to be fetched.
    session_id = stored(engine, athlete, work(20, no_beats=True), fetched=False)

    session = answer(api, header, f"plan/sessions/{session_id}")

    assert (
        session["reason"]["sentence"],
        session["done"]["work_unmeasured"],
        session["done"]["ceiling_unchecked"],
    ) == {
        "en": (
            "One of the week's key sessions.",
            {"case": "not_fetched", "sentence": "The activity's recording is not fetched yet."},
            {
                "case": "no_lthr",
                "sentence": "The plan held no LTHR, so the ceiling has no beats.",
            },
        ),
        "pt": (
            "Um dos treinos-chave da semana.",
            {"case": "not_fetched", "sentence": "O registro da atividade ainda não foi buscado."},
            {
                "case": "no_lthr",
                "sentence": "O plano não tinha LTHR, por isso o teto não tem valor em batimentos.",
            },
        ),
        "es": (
            "Una de las sesiones clave de la semana.",
            {
                "case": "not_fetched",
                "sentence": "El registro de la actividad aún no se ha descargado.",
            },
            {
                "case": "no_lthr",
                "sentence": "El plan no tenía LTHR, por eso el techo no tiene valor en latidos.",
            },
        ),
    }[language]


@in_each_language
def test_by_which_pace_a_run_was_read(
    api: TestClient, engine: Engine, athlete: Athlete, header: str | None, language: str
) -> None:
    session_id = stored(engine, athlete, pace_work(10), sport="run", channels={"speed": [3.2] * 12})

    session = answer(api, header, f"plan/sessions/{session_id}")

    assert session["done"]["work"]["pace_read"] == {
        "case": "recorded",
        "sentence": {
            "en": "Read by the pace as recorded.",
            "pt": "Leitura pelo ritmo, tal como registrado.",
            "es": "Lectura por el ritmo, tal como se registró.",
        }[language],
    }


# --- a race day -----------------------------------------------------------------------------------


@in_each_language
def test_a_race_days_legs_and_what_its_numbers_rest_on(
    api: TestClient, engine: Engine, athlete: Athlete, header: str | None, language: str
) -> None:
    # The bike's LTHR alone: the swim and the ride's power have nothing to rest on.
    confirm(engine, athlete, "bike", "lthr", 158)
    goal_id = add_event(
        engine, athlete, discipline="triathlon", format="olympic", legs=(1_500, 40_000, 10_000)
    )

    race_day = answer(api, header, f"goals/{goal_id}/race-day")

    swim, bike, _ = race_day["legs"]
    assert (swim["sentences"], bike["sentences"]) == {
        "en": (
            ["The CSS is not set, so the swim's paces are not worked out."],
            ["The FTP is not set, so the ride's range of power is not worked out."],
        ),
        "pt": (
            ["O CSS não está definido, por isso os ritmos da natação não são calculados."],
            ["O FTP não está definido, por isso a faixa de potência da bike não é calculada."],
        ),
        "es": (
            ["El CSS no está definido, por eso no se calculan los ritmos de la natación."],
            ["El FTP no está definido, por eso no se calcula el rango de potencia de la bici."],
        ),
    }[language]
    assert (bike["published"], bike["published_sentence"]) == (
        "too_far",
        {
            "en": "Not sent: the race is not inside the two weeks a publish sends.",
            "pt": "Não enviado: a prova não está dentro das duas semanas que uma publicação envia.",
            "es": (
                "No enviado: la prueba no está dentro de las dos semanas que envía una publicación."
            ),
        }[language],
    )
    assert (
        race_day["basis"]
        == {
            "en": (
                "The ranges are those of the methodology's race-day file, proposed from the sources"
                " it names; the numbers are worked out from the thresholds in force today."
            ),
            "pt": (
                "As faixas são as do arquivo do dia da prova da metodologia, propostas a partir"
                " das fontes que ele cita; os números são calculados a partir dos limiares em"
                " vigor hoje."
            ),
            "es": (
                "Los rangos son los del archivo del día de la prueba de la metodología, propuestos"
                " a partir de las fuentes que este cita; los números se calculan a partir de los"
                " umbrales vigentes hoy."
            ),
        }[language]
    )


# --- what is not there ----------------------------------------------------------------------------


@in_each_language
@pytest.mark.parametrize(
    ("path", "said"),
    [
        (
            "activities/{id}",
            {
                "en": "No such activity. It may be gone from Intervals.icu",
                "pt": "Atividade não encontrada. Talvez não esteja mais no Intervals.icu",
                "es": "Actividad no encontrada. Puede que ya no esté en Intervals.icu",
            },
        ),
        (
            "plan/sessions/{id}",
            {
                "en": "There is no such planned session",
                "pt": "Esse treino planejado não existe",
                "es": "Esa sesión planificada no existe",
            },
        ),
        (
            "goals/{id}/race-day",
            {
                "en": "There is no race day for that goal",
                "pt": "Não há dia da prova para esse objetivo",
                "es": "No hay día de la prueba para ese objetivo",
            },
        ),
    ],
    ids=["activity", "planned session", "race day"],
)
def test_a_page_of_what_is_not_there(
    api: TestClient,
    athlete: Athlete,
    header: str | None,
    language: str,
    path: str,
    said: dict[str, str],
) -> None:
    refused = answer(api, header, path.format(id=uuid.uuid7()), status=404)

    assert refused == {"detail": said[language]}
