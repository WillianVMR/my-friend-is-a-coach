"""Planning's week, the plan, Generate and the week's brief, in the language asked for
(decision D23; step 4 of the languages).

The rows are those of the plan's own tests, on Wednesday 13 January 2027 unless a test
says another moment, and everything here is made up.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.methodology.loader import INSTALLED_DIR, Installed, load_file
from tests.api import test_plan as plans
from tests.api.made_up_plans import store_plan, store_planned
from tests.api.test_calendar_in_words import answer, in_each_language
from tests.editing import stored_week
from tests.editing.test_store_marker import marker_copy
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

anonymous = plans.anonymous
api = plans.api
clock = plans.clock
athlete_id = plans.athlete_id

WEEK = "plan/weeks?from=2027-01-18&to=2027-01-24"

# --- a generated week -----------------------------------------------------------------------------


@in_each_language
def test_what_stopped_a_week_and_a_brick_left_out_of_it(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID, header: str | None, language: str
) -> None:
    store_plan(
        engine,
        athlete_id,
        plans.MONDAY,
        [plans.INTERVALS, plans.RIDE_LEG, plans.RUN_LEG],
        made_at=plans.NOW,
        parameters=plans.WITH_BRICKS,
    )

    (week,) = answer(api, header, WEEK)["weeks"]

    # A week of the bike and the run: easy training.
    assert week["limited_by"] == {
        "case": "target",
        "sentence": {
            "en": "More easy training would take the week over its target load.",
            "pt": "Mais treino leve faria a semana passar da carga-alvo.",
            "es": "Más entrenamiento suave haría que la semana superara su carga objetivo.",
        }[language],
    }
    assert [one["sentence"] for one in week["left_out"]] == [
        {
            "en": (
                "This brick was left out: no window of its day allows all its sports with room"
                " for them, a key session took the day, or the week had no room for it."
            ),
            "pt": (
                "Este brick ficou de fora: nenhuma janela do dia permite todos os esportes do"
                " brick com espaço para eles, um treino-chave ocupou o dia ou a semana não tinha"
                " espaço para o brick."
            ),
            "es": (
                "Este brick quedó fuera: ninguna franja de su día permite todos sus deportes con"
                " espacio para ellos, una sesión clave ocupó el día o la semana no tenía espacio"
                " para el brick."
            ),
        }[language]
    ]


@in_each_language
def test_a_test_left_out_of_its_week(
    api: TestClient, engine: Engine, header: str | None, language: str
) -> None:
    # The week's own five sessions under the copy that read the goal: no session is the test.
    store_planned(
        engine,
        stored_week.an_athlete(engine),
        stored_week.MONDAY,
        stored_week.sessions(),
        stored_week.polarized(),
        made_at=stored_week.MADE_AT,
        parameters={**stored_week.PARAMETERS, "marker": marker_copy(shipped_threshold_tests())},
    )

    (week,) = answer(api, header, WEEK)["weeks"]

    assert week["test"] == {
        "marker": "ftp",
        "planned": False,
        "sentence": {
            "en": (
                "The test was left out: no window of the week has room for it, or it could not be"
                " planned within the week's rules."
            ),
            "pt": (
                "O teste ficou de fora: nenhuma janela da semana tem espaço para ele ou não foi"
                " possível planejá-lo dentro das regras da semana."
            ),
            "es": (
                "El test quedó fuera: ninguna franja de la semana tiene espacio para él o no se"
                " pudo planificar dentro de las reglas de la semana."
            ),
        }[language],
    }


# --- a goal the methodology is not meant for ------------------------------------------------------


@in_each_language
def test_the_note_on_the_goal_on_planning_and_in_settings(
    api: TestClient, athlete_id: uuid.UUID, header: str | None, language: str
) -> None:
    api.app.state.methodologies = Installed(  # type: ignore[attr-defined]
        [load_file(INSTALLED_DIR / "long_distance.yaml")]
    )
    chosen = api.put("/api/v1/methodologies/chosen", json={"id": "long_distance"})
    assert chosen.status_code == 200, chosen.text

    # With no goal at all.
    noted = {answer(api, header, path)["not_meant_for_goal"] for path in ("plan", "methodologies")}

    assert noted == {
        {
            "en": (
                "Your goal is not what this methodology is meant for, so a plan takes none of its"
                " race-specific sessions."
            ),
            "pt": (
                "Seu objetivo não é aquele para o qual esta metodologia foi pensada, por isso um"
                " plano não usa nenhum dos treinos específicos de prova dela."
            ),
            "es": (
                "Tu objetivo no es aquel para el que está pensada esta metodología, por eso un"
                " plan no usa ninguna de sus sesiones específicas de competición."
            ),
        }[language]
    }
