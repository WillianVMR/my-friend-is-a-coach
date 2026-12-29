"""Planning's week, the plan, Generate and the week's brief, in the language asked for
(decision D23; step 4 of the languages).

The rows are those of the plan's own tests, on Wednesday 13 January 2027 unless a test
says another moment, and everything here is made up.
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, update
from sqlalchemy.orm import Session

from app.adaptation.weekly import BASIS_SENTENCES, LEVEL_SENTENCES
from app.athlete.week import week_of
from app.db.models import AvailabilityOverride, PlanningSetting, PlanPhase, Threshold
from app.methodology.loader import INSTALLED_DIR, Installed, load_file
from tests.api import test_plan as plans
from tests.api import test_plan_adapted as adapted
from tests.api.made_up_plans import store_plan, store_planned
from tests.api.test_calendar_in_words import SHORT_INTERVALS, answer, in_each_language
from tests.editing import stored_week
from tests.editing.test_store_marker import marker_copy
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

anonymous = plans.anonymous
api = plans.api
clock = plans.clock
athlete_id = plans.athlete_id
ready = plans.ready
with_an_event = plans.with_an_event

WEEK = "plan/weeks?from=2027-01-18&to=2027-01-24"
POLARIZED = {"en": "Polarized 80/20", "pt": "Polarizado 80/20", "es": "Polarizado 80/20"}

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
                " brick com espaço para eles, um treino-chave ocupou o dia, ou a semana não tinha"
                " espaço para o brick."
            ),
            "es": (
                "Este brick quedó fuera: ninguna franja de su día permite todos sus deportes con"
                " espacio para ellos, una sesión clave ocupó el día, o la semana no tenía espacio"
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


# --- the plan -------------------------------------------------------------------------------------


@in_each_language
def test_what_is_missing(
    api: TestClient, athlete_id: uuid.UUID, header: str | None, language: str
) -> None:
    missing = answer(api, header, "plan")["missing"]

    assert {one["case"]: one["sentence"] for one in missing} == {
        "en": {
            "stale_sync": "The last sync with Intervals.icu is too old to plan from. Sync first.",
            "no_ftp": "A week cannot be planned without an FTP.",
            "no_window": "No window of the weekly template allows the bike.",
            "no_methodology": "No methodology is chosen.",
        },
        "pt": {
            "stale_sync": (
                "A última sincronização com o Intervals.icu é antiga demais para planejar a partir"
                " dela. Sincronize primeiro."
            ),
            "no_ftp": "Não é possível planejar uma semana sem um FTP.",
            "no_window": "Nenhuma janela do modelo semanal permite bike.",
            "no_methodology": "Nenhuma metodologia foi escolhida.",
        },
        "es": {
            "stale_sync": (
                "La última sincronización con Intervals.icu es demasiado antigua para planificar a"
                " partir de ella. Sincroniza primero."
            ),
            "no_ftp": "No se puede planificar una semana sin un FTP.",
            "no_window": "Ninguna franja de la plantilla semanal permite la bici.",
            "no_methodology": "No se ha elegido ninguna metodología.",
        },
    }[language]


def a_phase_with_no_week(
    api: TestClient, engine: Engine, case: str, broken: list[str] | None = None
) -> None:
    """A plan generated, each of its phases then stored as one that holds no week."""
    plans.generate(api)
    with Session(engine) as session, session.begin():
        session.execute(update(PlanPhase).values(no_week_case=case, no_week_broken=broken))


@in_each_language
def test_a_phase_that_holds_no_week(
    api: TestClient, engine: Engine, with_an_event: uuid.UUID, header: str | None, language: str
) -> None:
    a_phase_with_no_week(api, engine, "nothing_fits")

    phase = answer(api, header, "plan")["plan"]["phases"][0]

    assert (
        phase["no_week"]
        == {
            "en": "No session of this phase fits the windows of the weekly template.",
            "pt": "Nenhum treino desta fase cabe nas janelas do modelo semanal.",
            "es": "Ninguna sesión de esta fase cabe en las franjas de la plantilla semanal.",
        }[language]
    )


# Followed by the rules in the way.
IN_THE_WAY = {
    "en": "No week that the windows can hold passes the methodology's rules. In the way: ",
    "pt": "Nenhuma semana que caiba nas janelas respeita as regras da metodologia. O que impede: ",
    "es": (
        "Ninguna semana que quepa en las franjas respeta las reglas de la metodología."
        " Lo que lo impide: "
    ),
}


@in_each_language
@pytest.mark.parametrize(
    ("broken", "said"),
    [
        (
            ["W-RAMP"],
            {
                "en": "Projected weekly fitness gain at most the maximum.",
                "pt": "Ganho semanal previsto de condicionamento dentro do máximo.",
                "es": "Aumento semanal previsto de la condición física dentro del máximo.",
            },
        ),
        # The second holds the "; " that parts the rules.
        (
            ["W-HOURS", "S-WINDOW"],
            {
                "en": (
                    "Planned time within the weekly hours limit;"
                    " Inside an availability window that allows its sport; no overlap."
                ),
                "pt": (
                    "Tempo planejado dentro do limite de horas semanais;"
                    " Treino dentro de uma janela de disponibilidade que permite o esporte dele;"
                    " sem sobreposição."
                ),
                "es": (
                    "Tiempo planificado dentro del límite de horas semanales;"
                    " Sesión dentro de una franja de disponibilidad que permite su deporte;"
                    " sin superposición."
                ),
            },
        ),
    ],
    ids=["one rule", "two rules"],
)
def test_a_phase_says_what_is_in_the_way(
    api: TestClient,
    engine: Engine,
    with_an_event: uuid.UUID,
    header: str | None,
    language: str,
    broken: list[str],
    said: dict[str, str],
) -> None:
    a_phase_with_no_week(api, engine, "no_week_passes", broken)

    phase = answer(api, header, "plan")["plan"]["phases"][0]

    assert phase["no_week"] == IN_THE_WAY[language] + said[language]


@in_each_language
def test_what_the_weekly_rules_changed(
    api: TestClient, engine: Engine, clock: plans.Clock, header: str | None, language: str
) -> None:
    clock.now = adapted.NOW
    adapted.the_history(engine, adapted.a_ready(engine))
    report = adapted.written(api)
    generated = api.post(
        plans.GENERATE,
        json={"week_start": adapted.TODAY.isoformat(), "report": report["id"]},
        headers={} if header is None else {"Accept-Language": header},
    )
    assert generated.status_code == 200, generated.text

    # What Generate answers and what the plan answers after it.
    for plan in (generated.json(), answer(api, header, "plan")):
        changes = plan["plan"]["made_from"]["adaptation"]["changes"]
        assert [one["sentence"] for one in changes] == {
            "en": [
                "The week before was above 115% of its target, so a build week right after it aims"
                " at the load already done, with no raise for that one week.",
                "Enough sessions at this level count, so the level goes up by one.",
            ],
            "pt": [
                "A semana anterior ficou acima de 115% do alvo, por isso uma semana de construção"
                " logo depois dela tem como alvo a carga já feita, e só nessa semana não há"
                " aumento.",
                "Há treinos suficientes que contam neste nível, por isso você sobe um nível.",
            ],
            "es": [
                "La semana anterior quedó por encima del 115\u00a0% de su objetivo, por eso una"
                " semana de construcción justo después toma como objetivo la carga ya hecha, y"
                " solo en esa semana no hay aumento.",
                "Hay suficientes sesiones que cuentan en este nivel, por eso subes un nivel.",
            ],
        }[language]
        assert [one["name"] for one in changes if one["part"] == "template"] == [
            SHORT_INTERVALS[language]
        ]
        assert plan["plan"]["methodology"]["name"] == POLARIZED[language]
    # The plan keeps the English, whatever was asked.
    newest = adapted.plans(engine)[-1]
    assert [one["sentence"] for one in newest.parameters["rules_changed"]] == [
        BASIS_SENTENCES["raise_held"],
        LEVEL_SENTENCES["advances"],
    ]


# --- the week's brief -----------------------------------------------------------------------------


@in_each_language
def test_the_key_sessions_a_brief_offers_and_the_ones_it_set(
    api: TestClient, ready: uuid.UUID, header: str | None, language: str
) -> None:
    long_intervals = {
        "en": "Long intervals",
        "pt": "Intervalos longos",
        "es": "Intervalos largos",
    }[language]
    template = "bike_long_intervals"

    options = answer(api, header, "plan/brief?week_start=2027-01-18")
    plans.generated_with(api, {"keys": [{"template": template, "level": 1}]})
    (week,) = answer(api, header, WEEK)["weeks"]

    offered = {one["id"]: one["name"] for one in options["keys"]["templates"]}
    assert offered[template] == long_intervals
    assert week["brief"]["keys"] == [{"template": template, "name": long_intervals, "level": 1}]
    assert [one["title"] for one in week["sessions"] if one["key"]] == [long_intervals]


@in_each_language
def test_a_week_with_no_brief_refused_says_why_without_its_stop(
    api: TestClient, engine: Engine, ready: uuid.UUID, header: str | None, language: str
) -> None:
    no_day_to_train(engine, ready)

    options = answer(api, header, "plan/brief?week_start=2027-01-18")

    # The screen sets it inside a sentence of its own, and adds the stop.
    assert options["refused"] == NO_WINDOW_FOR_A_KEY[language]


HOURS_IN_THE_WAY = {
    "en": "Planned time within the weekly hours limit",
    "pt": "Tempo planejado dentro do limite de horas semanais",
    "es": "Tiempo planificado dentro del límite de horas semanales",
}


def an_hour_a_week(engine: Engine) -> None:
    """Less than any week of the methodology takes."""
    with Session(engine) as session, session.begin():
        session.execute(update(PlanningSetting).values(weekly_minutes_max=60))


@in_each_language
def test_a_week_refused_for_a_rule_in_the_way(
    api: TestClient, engine: Engine, ready: uuid.UUID, header: str | None, language: str
) -> None:
    """As a field and as a refusal, neither with its last stop."""
    an_hour_a_week(engine)

    options = answer(api, header, "plan/brief?week_start=2027-01-18")

    assert options["refused"] == IN_THE_WAY[language] + HOURS_IN_THE_WAY[language]
    assert generate(api, header) == (409, options["refused"])


@in_each_language
def test_a_week_refused_for_two_rules_in_the_way(
    api: TestClient, engine: Engine, ready: uuid.UUID, header: str | None, language: str
) -> None:
    an_hour_a_week(engine)
    ramp = {
        "en": "Projected weekly fitness gain at most the maximum",
        "pt": "Ganho semanal previsto de condicionamento dentro do máximo",
        "es": "Aumento semanal previsto de la condición física dentro del máximo",
    }[language]

    # A long ride of four hours is past the hour, and past what the ramp allows.
    assert generate(api, header, brief={"long": {"bike": 14_400}}) == (
        409,
        f"{IN_THE_WAY[language]}{ramp}; {HOURS_IN_THE_WAY[language]}",
    )


@in_each_language
def test_a_week_made_again_and_refused_for_a_rule_in_the_way(
    api: TestClient, engine: Engine, ready: uuid.UUID, header: str | None, language: str
) -> None:
    plans.generate(api)
    an_hour_a_week(engine)

    response = api.post(
        plans.PREVIEW,
        json={"week_start": "2027-01-18", "commands": [{"type": "regenerate_week"}]},
        headers={} if header is None else {"Accept-Language": header},
    )

    assert (response.status_code, response.json()["detail"]) == (
        422,
        IN_THE_WAY[language] + HOURS_IN_THE_WAY[language],
    )


# --- Generate -------------------------------------------------------------------------------------

NO_WINDOW_FOR_A_KEY = {
    "en": "No window of the week is long enough for a key session",
    "pt": "Nenhuma janela da semana é longa o suficiente para um treino-chave",
    "es": "Ninguna franja de la semana es lo bastante larga para una sesión clave",
}


def generate(api: TestClient, header: str | None, **more: Any) -> tuple[int, str]:
    """The status and the sentence of a Generate of the week of the 18th that is refused."""
    response = api.post(
        plans.GENERATE,
        json={"week_start": "2027-01-18", **more},
        headers={} if header is None else {"Accept-Language": header},
    )
    return response.status_code, response.json()["detail"]


def no_day_to_train(engine: Engine, athlete_id: uuid.UUID) -> None:
    with Session(engine) as session, session.begin():
        for day in week_of(plans.MONDAY).days:
            session.add(AvailabilityOverride(athlete_id=athlete_id, local_date=day, windows=[]))


@in_each_language
def test_generate_refuses_a_week_already_planned(
    api: TestClient, ready: uuid.UUID, header: str | None, language: str
) -> None:
    plans.generate(api)

    # Another week than the one stored: the same one twice is answered, not refused.
    another = {"keys": [{"template": "bike_long_intervals", "level": 1}]}
    assert generate(api, header, brief=another) == (
        409,
        {
            "en": "That week is already planned. Generating it again replaces it",
            "pt": "Essa semana já está planejada. “Gerar de novo” substitui a semana",
            "es": "Esa semana ya está planificada. «Generar de nuevo» reemplaza la semana",
        }[language],
    )


@in_each_language
def test_generate_refuses_a_week_it_does_not_make_now(
    api: TestClient, ready: uuid.UUID, header: str | None, language: str
) -> None:
    assert generate(api, header, week_start="2027-02-01") == (
        409,
        {
            "en": "Generate does not make that week now",
            "pt": "Não é possível gerar essa semana agora",
            "es": "No se puede generar esa semana ahora",
        }[language],
    )


@in_each_language
def test_generate_refuses_for_one_thing_that_is_missing(
    api: TestClient, engine: Engine, ready: uuid.UUID, header: str | None, language: str
) -> None:
    with Session(engine) as session, session.begin():
        session.execute(delete(Threshold).where(Threshold.kind == "ftp"))

    assert generate(api, header) == (
        409,
        {
            "en": "A week cannot be planned without an FTP",
            "pt": "Não é possível planejar uma semana sem um FTP",
            "es": "No se puede planificar una semana sin un FTP",
        }[language],
    )


@in_each_language
def test_generate_refuses_for_several_missing_things_in_english(
    api: TestClient, engine: Engine, ready: uuid.UUID, header: str | None, language: str
) -> None:
    """Joined in one refusal, which a page behind the server alone meets (ruling 30)."""
    with Session(engine) as session, session.begin():
        session.execute(delete(Threshold).where(Threshold.kind == "ftp"))
        session.execute(update(PlanningSetting).values(methodology_id=None))

    assert generate(api, header) == (
        409,
        "A week cannot be planned without an FTP. No methodology is chosen",
    )


@in_each_language
def test_generate_refuses_a_week_that_cannot_be_built(
    api: TestClient, engine: Engine, ready: uuid.UUID, header: str | None, language: str
) -> None:
    no_day_to_train(engine, ready)

    assert generate(api, header) == (409, NO_WINDOW_FOR_A_KEY[language])


@in_each_language
@pytest.mark.parametrize(
    ("brief", "said"),
    [
        (
            {"days": {"tue": []}},
            {
                "en": "A day of the brief names at least one sport",
                "pt": "Cada dia das orientações precisa incluir pelo menos um esporte",
                "es": "Cada día de las indicaciones debe incluir al menos un deporte",
            },
        ),
        (
            {"keys": [{"template": "bike_long_intervals", "level": 99}]},
            {
                "en": "That key session has no such level",
                "pt": "Esse treino-chave não tem esse nível",
                "es": "Esa sesión clave no tiene ese nivel",
            },
        ),
    ],
    ids=["its shape", "its check"],
)
def test_generate_refuses_a_brief(
    api: TestClient,
    ready: uuid.UUID,
    header: str | None,
    language: str,
    brief: dict[str, Any],
    said: dict[str, str],
) -> None:
    assert generate(api, header, brief=brief) == (422, said[language])


# --- the refusals Settings shares -----------------------------------------------------------------


@in_each_language
def test_a_brick_on_the_rest_day_refused_by_the_preferences(
    api: TestClient, ready: uuid.UUID, header: str | None, language: str
) -> None:
    response = api.put(
        "/api/v1/preferences",
        json={
            "long_ride_day": "sat",
            "rest_day": "mon",
            "easy_rides": "outdoor",
            "long_run_day": "wed",
            "bricks": {"mon": "bike_run"},
            "doubles": [],
        },
        headers={} if header is None else {"Accept-Language": header},
    )

    assert (response.status_code, response.json()) == (
        422,
        {
            "detail": {
                "en": "A brick cannot be on the rest day",
                "pt": "Um brick não pode ficar no dia de descanso",
                "es": "Un brick no puede estar en el día de descanso",
            }[language]
        },
    )
