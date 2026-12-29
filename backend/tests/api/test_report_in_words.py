"""The weekly report, and the block of Planning that shows it, in the language asked for
(decision D23; step 6 of the languages).

On the week judged of `tests.api.test_adaptation`, Monday 11 January 2027. The report is
stored in English whatever the language it is written under, so a run under another language
finds the same report and stores no other.
"""

import json
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.adaptation.weekly import BASIS_SENTENCES, COUNTS_SENTENCE, LEVEL_SENTENCES
from app.db.models import AdaptationReport
from tests.adaptation.test_report_store import NOW, an_athlete, the_week
from tests.adaptation.test_weekly_reads import SHORT, three_weeks
from tests.api import test_adaptation as adaptation
from tests.api.made_up_plans import edited
from tests.api.test_calendar_in_words import SHORT_INTERVALS, answer, in_each_language

pytestmark = pytest.mark.db

make_api = adaptation.make_api
api = adaptation.api
clock = adaptation.clock

BELOW = {
    "en": BASIS_SENTENCES["builds_on_done"],
    "pt": (
        "A semana anterior ficou abaixo de 85% do alvo. Nada é acrescentado para compensar:"
        " toda semana parte da carga já feita."
    ),
    "es": (
        "La semana anterior quedó por debajo del 85\u00a0% de su objetivo. No se añade nada para"
        " compensar: cada semana parte de la carga ya hecha."
    ),
}
HOLDS = {
    "en": LEVEL_SENTENCES["holds"],
    "pt": "O nível continua o mesmo até haver treinos suficientes que contem.",
    "es": "El nivel sigue igual hasta que cuenten suficientes sesiones.",
}
COUNTS = {
    "en": COUNTS_SENTENCE,
    "pt": (
        "Um treino conta quando foi feito como planejado ou acima do planejado, a menos que a"
        " maior parte do esforço tenha ficado abaixo do alvo, que o treino tenha passado do"
        " teto de frequência cardíaca ou que você tenha avaliado o esforço dele em 9 ou 10."
    ),
    "es": (
        "Una sesión cuenta cuando se hizo según lo planificado o por encima de lo planificado,"
        " salvo que la mayor parte del trabajo haya quedado por debajo del objetivo, que la"
        " sesión haya superado su techo de frecuencia cardíaca o que hayas valorado su esfuerzo"
        " en 9 o 10."
    ),
}


def run(api: TestClient, header: str | None, status: int = 200) -> dict[str, Any]:
    response = api.post(
        adaptation.RUN, headers={} if header is None else {"Accept-Language": header}
    )
    assert response.status_code == status, response.text
    given: dict[str, Any] = response.json()
    return given


def said(report: dict[str, Any]) -> list[str]:
    """What a report says: each change's sentence, then what counts."""
    return [*(one["sentence"] for one in report["changes"]), report["what_counts"]]


# --- the report -----------------------------------------------------------------------------------


@in_each_language
def test_a_report_is_stored_in_english_and_read_in_the_language_asked_for(
    api: TestClient, engine: Engine, header: str | None, language: str
) -> None:
    the_week(engine, an_athlete(engine))
    worded = [BELOW[language], HOLDS[language], COUNTS[language]]

    given = run(api, header)

    assert given["stored"] is True
    assert said(given["report"]) == worded
    (row,) = adaptation.stored(engine)
    assert said(row.content) == [BELOW["en"], HOLDS["en"], COUNTS["en"]]
    assert said(answer(api, header, "adaptation/report")) == worded
    # English, read by a request that names no language.
    assert said(answer(api, None, "adaptation/report")) == said(row.content)


@in_each_language
def test_the_titles_and_the_templates_of_a_report(
    api: TestClient, engine: Engine, header: str | None, language: str
) -> None:
    week = the_week(engine, an_athlete(engine))
    edited(engine, week[0], title="Short intervals")

    run(api, header)

    report = answer(api, header, "adaptation/report")
    # The easy ride's title is no template's name.
    assert [one["title"] for one in report["sessions"]] == [
        SHORT_INTERVALS[language],
        "A made-up easy ride",
    ]
    (level,) = [one for one in report["changes"] if one["part"] == "template"]
    assert (level["template_id"], level["name"]) == (SHORT, SHORT_INTERVALS[language])
    # The report keeps the English.
    (row,) = adaptation.stored(engine)
    assert row.content["sessions"][0]["title"] == "Short intervals"


def test_the_next_run_under_another_language_finds_the_same_report(
    api: TestClient, engine: Engine, clock: adaptation.Clock
) -> None:
    the_week(engine, an_athlete(engine))
    first = run(api, "pt-BR")
    (row,) = adaptation.stored(engine)
    before = json.dumps(row.content)

    for header in ("es", None, "pt"):
        clock.now += timedelta(minutes=5)
        again = run(api, header)
        assert (again["stored"], again["report"]["id"]) == (False, first["report"]["id"])

    (row,) = adaptation.stored(engine)
    assert json.dumps(row.content) == before


@in_each_language
def test_a_threshold_proposed_and_a_level_at_its_top(
    api: TestClient, engine: Engine, header: str | None, language: str
) -> None:
    athlete = an_athlete(engine)
    sessions = three_weeks(engine, athlete)
    adaptation.a_key_swim_at_its_top_level(engine, sessions[SHORT][2])
    adaptation.the_run_and_the_swim_propose(engine, athlete)

    changes = run(api, header)["report"]["changes"]

    found = {(one["part"], one["rule"]): one["sentence"] for one in changes}
    assert (
        found["template", "at_top"]
        == {
            "en": "This is the top level, so the level stays the same.",
            "pt": "Este é o nível mais alto, por isso o nível continua o mesmo.",
            "es": "Este es el nivel más alto, por eso el nivel sigue igual.",
        }[language]
    )
    assert (
        found["proposal", "proposal_stands"]
        == {
            "en": (
                "An FTP proposal stands, from your best twenty minutes."
                " Only you confirm a threshold."
            ),
            "pt": (
                "Há uma proposta de FTP, a partir dos seus melhores vinte minutos."
                " Só você confirma um limiar."
            ),
            "es": (
                "Hay una propuesta de FTP, a partir de tus mejores veinte minutos."
                " Solo tú confirmas un umbral."
            ),
        }[language]
    )
    assert (
        found["run_proposal", "pace_proposal_stands"]
        == {
            "en": (
                "A threshold pace proposal stands, from your best run efforts."
                " Only you confirm a threshold."
            ),
            "pt": (
                "Há uma proposta de ritmo de limiar, a partir dos seus melhores esforços de"
                " corrida. Só você confirma um limiar."
            ),
            "es": (
                "Hay una propuesta de ritmo umbral, a partir de tus mejores esfuerzos de carrera."
                " Solo tú confirmas un umbral."
            ),
        }[language]
    )
    assert (
        found["swim_proposal", "css_proposal_stands"]
        == {
            "en": (
                "A CSS proposal stands, from your fastest 400 m and 200 m laps."
                " Only you confirm a threshold."
            ),
            "pt": (
                "Há uma proposta de CSS, a partir das suas voltas mais rápidas de 400 m e 200 m."
                " Só você confirma um limiar."
            ),
            "es": (
                "Hay una propuesta de CSS, a partir de tus vueltas más rápidas de 400 m y 200 m."
                " Solo tú confirmas un umbral."
            ),
        }[language]
    )


@pytest.mark.parametrize("header", ["pt", "es"])
def test_an_earlier_wording_in_a_stored_report_leaves_as_it_is(
    api: TestClient, engine: Engine, header: str
) -> None:
    the_week(engine, an_athlete(engine))
    run(api, None)
    earlier = "A made-up earlier wording of what the next week builds on."
    with Session(engine) as session, session.begin():
        row = session.scalars(select(AdaptationReport)).one()
        basis, *others = row.content["changes"]
        row.content = {**row.content, "changes": [{**basis, "sentence": earlier}, *others]}

    report = answer(api, header, "adaptation/report")

    assert said(report) == [earlier, HOLDS[header], COUNTS[header]]


@in_each_language
def test_a_report_that_is_not_there(
    api: TestClient, engine: Engine, header: str | None, language: str
) -> None:
    an_athlete(engine)

    assert (
        answer(api, header, "adaptation/report", 404)["detail"]
        == {
            "en": "There is no adaptation report for that week",
            "pt": "Não há relatório de adaptação para essa semana",
            "es": "No hay ningún informe de adaptación para esa semana",
        }[language]
    )
    assert (
        answer(api, header, "adaptation/report?week=2027-01-12", 422)["detail"]
        == {
            "en": "A week is named by its Monday",
            "pt": "Uma semana é indicada pela segunda-feira dela",
            "es": "Una semana se indica por su lunes",
        }[language]
    )


# --- why there is none, and Planning's block ------------------------------------------------------

NOT_GENERATED = {
    "en": "The week to judge was not generated, so there is no report to write.",
    "pt": "A semana a avaliar não foi gerada, por isso não há relatório para escrever.",
    "es": "La semana que hay que evaluar no se generó, por eso no hay ningún informe que escribir.",
}
NO_METHODOLOGY = {
    "en": "No methodology is chosen, so there is no report to write.",
    "pt": "Nenhuma metodologia foi escolhida, por isso não há relatório para escrever.",
    "es": "No se ha elegido ninguna metodología, por eso no hay ningún informe que escribir.",
}


@in_each_language
def test_nothing_to_write_is_refused_without_the_stop_planning_shows(
    api: TestClient, engine: Engine, header: str | None, language: str
) -> None:
    an_athlete(engine)
    sentence = NOT_GENERATED[language]

    assert run(api, header, 409)["detail"] == sentence.removesuffix(".")
    given = answer(api, header, "adaptation/planning")
    assert given["nothing"] == {"case": "not_generated", "sentence": sentence}


@in_each_language
def test_no_methodology_chosen(
    api: TestClient, engine: Engine, header: str | None, language: str
) -> None:
    an_athlete(engine, choose=False)
    sentence = NO_METHODOLOGY[language]

    assert run(api, header, 409)["detail"] == sentence.removesuffix(".")
    given = answer(api, header, "adaptation/planning")
    assert given["nothing"] == {"case": "no_methodology", "sentence": sentence}


@in_each_language
def test_plannings_block(
    api: TestClient,
    engine: Engine,
    clock: adaptation.Clock,
    header: str | None,
    language: str,
) -> None:
    the_week(engine, an_athlete(engine))

    given = answer(api, header, "adaptation/planning")
    assert given["nothing"] == {
        "case": "not_written",
        "sentence": {
            "en": "The week to judge was generated, and its report is not written yet.",
            "pt": "A semana a avaliar foi gerada, e o relatório dela ainda não foi escrito.",
            "es": (
                "La semana que hay que evaluar se generó, y su informe todavía no se ha escrito."
            ),
        }[language],
    }

    run(api, header)
    given = answer(api, header, "adaptation/planning")
    assert said(given["report"]) == [BELOW[language], HOLDS[language], COUNTS[language]]
    assert given["next"] == {
        "case": "generates",
        "sentence": {
            "en": "Generate makes the week after it now, and follows this report.",
            "pt": "“Gerar” cria agora a semana seguinte e segue este relatório.",
            "es": "«Generar» crea ahora la semana siguiente y sigue este informe.",
        }[language],
    }

    # Tuesday the 19th: the week after it goes on, never generated.
    clock.now = NOW + timedelta(days=1)
    given = answer(api, header, "adaptation/planning")
    assert given["next"] == {
        "case": "passed",
        "sentence": {
            "en": (
                "The week after it is under way and was never generated, so this report changes"
                " nothing in it."
            ),
            "pt": (
                "A semana seguinte está em andamento e nunca foi gerada, por isso este relatório"
                " não muda nada nela."
            ),
            "es": (
                "La semana siguiente está en curso y nunca se generó, por eso este informe no"
                " cambia nada en ella."
            ),
        }[language],
    }
