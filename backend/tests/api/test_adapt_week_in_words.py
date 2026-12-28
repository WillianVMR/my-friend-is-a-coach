"""The rest of the week adapted, in the language asked for: what the rules find, the change
they propose and the reason the history keeps of it (decision D23; step 6 of the languages).

On the week of `tests.api.test_adapt_week`: Wednesday 20 January 2027 at noon for the
athlete, Tuesday's long intervals not done.
"""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete
from sqlalchemy.orm import Session

from app.adaptation.inweek import AGAIN, CHANGE_SENTENCES, NOTHING
from app.db.models import AvailabilityWindow, PlanChange
from tests.api import test_adapt_week as adapt
from tests.api.test_calendar_in_words import answer, in_each_language
from tests.editing.stored_week import TUESDAY, WEDNESDAY, StoredWeek

pytestmark = pytest.mark.db

api = adapt.api
clock = adapt.clock
week = adapt.week
red = adapt.red

HISTORY = "changes?week_start=2027-01-18"

MOVE_KEY = {
    "en": "Readiness is red, so the next key session moves later in the week.",
    "pt": (
        "A prontidão está vermelha, por isso o próximo treino-chave passa para mais adiante"
        " na semana."
    ),
    "es": (
        "La disposición está roja, por eso la próxima sesión clave pasa a más adelante en la"
        " semana."
    ),
}
# A made-up reason, as the coach writes one: in the language of the conversation.
OF_THE_COACH = "The long ride moves to Sunday, as you asked."


def posted(
    api: TestClient, header: str | None, path: str, body: dict[str, Any], status: int = 200
) -> dict[str, Any]:
    response = api.post(
        path, json=body, headers={} if header is None else {"Accept-Language": header}
    )
    assert response.status_code == status, response.text
    given: dict[str, Any] = response.json()
    return given


def preview(api: TestClient, header: str | None) -> dict[str, Any]:
    return posted(api, header, adapt.PREVIEW, {"week_start": "2027-01-18"})


def stored(engine: Engine) -> list[tuple[str | None, str | None]]:
    return [(one.drafted_by, one.why) for one in adapt.changes(engine)]


@in_each_language
def test_what_is_found_and_the_change_proposed(
    api: TestClient, red: StoredWeek, header: str | None, language: str
) -> None:
    given = preview(api, header)

    assert [(one["case"], one["sentence"]) for one in given["found"]] == [
        (
            "red_next_key",
            {
                "en": "Readiness is red and this is the next key session.",
                "pt": "A prontidão está vermelha e este é o próximo treino-chave.",
                "es": "La disposición está roja y esta es la próxima sesión clave.",
            }[language],
        ),
        (
            "not_done_no_day",
            {
                "en": "No day left this week can take this key session, so it is dropped.",
                "pt": (
                    "Nenhum dia que resta nesta semana pode receber este treino-chave, por isso"
                    " ele é descartado."
                ),
                "es": (
                    "Ningún día de los que quedan esta semana admite esta sesión clave, por eso"
                    " se descarta."
                ),
            }[language],
        ),
    ]
    assert given["proposal"]["sentence"] == MOVE_KEY[language]
    assert (given["nothing"], given["again"]) == (None, None)


@in_each_language
def test_nothing_to_adapt(
    api: TestClient, week: StoredWeek, engine: Engine, header: str | None, language: str
) -> None:
    adapt.wellness(engine, week.athlete_id, WEDNESDAY, red=False)
    adapt.a_ride(engine, week.athlete_id, TUESDAY, "17:30", 3_900)

    assert (
        preview(api, header)["nothing"]
        == {
            "en": NOTHING,
            "pt": "Nada nesta semana precisa ser adaptado agora.",
            "es": "Nada de esta semana necesita adaptarse ahora.",
        }[language]
    )


@in_each_language
def test_more_than_one_change_to_make(
    api: TestClient, red: StoredWeek, engine: Engine, header: str | None, language: str
) -> None:
    # Sunday closed since the week was made: the week is made again first, and red readiness
    # waits for the next press.
    with Session(engine) as session, session.begin():
        session.execute(
            delete(AvailabilityWindow).where(
                AvailabilityWindow.athlete_id == red.athlete_id,
                AvailabilityWindow.weekday == "sun",
            )
        )

    given = preview(api, header)

    assert "red_readiness" in given["waiting"]
    assert (
        given["proposal"]["sentence"]
        == {
            "en": CHANGE_SENTENCES["make_again"],
            "pt": (
                "Há treinos em dias em que você não tem janela, por isso o resto da semana é"
                " refeito em torno do que você mantém."
            ),
            "es": (
                "Hay sesiones en días en los que no tienes ninguna franja, por eso el resto de"
                " la semana se rehace en torno a lo que conservas."
            ),
        }[language]
    )
    assert (
        given["again"]
        == {
            "en": AGAIN,
            "pt": (
                "Há mais uma coisa a adaptar: aplique esta alteração e depois adapte a semana"
                " de novo."
            ),
            "es": (
                "Hay algo más que adaptar: aplica este cambio y después adapta la semana de nuevo."
            ),
        }[language]
    )


@in_each_language
def test_a_week_that_is_not_under_way_and_one_no_longer_as_previewed(
    api: TestClient, red: StoredWeek, header: str | None, language: str
) -> None:
    refused = posted(api, header, adapt.PREVIEW, {"week_start": "2027-01-25"}, 409)
    assert (
        refused["detail"]
        == {
            "en": "Only the week under way can be adapted",
            "pt": "Só a semana em andamento pode ser adaptada",
            "es": "Solo se puede adaptar la semana en curso",
        }[language]
    )

    body = {"week_start": "2027-01-18", "token": "0" * 64}
    assert (
        posted(api, header, adapt.APPLY, body, 409)["detail"]
        == {
            "en": "The week is no longer as it was previewed. Preview the change again",
            "pt": (
                "A semana não está mais como na pré-visualização. Pré-visualize a alteração de novo"
            ),
            "es": (
                "La semana ya no está como en la previsualización. Previsualiza el cambio de nuevo"
            ),
        }[language]
    )


# --- the reason of a change, in the history -------------------------------------------------------


@in_each_language
def test_the_reason_of_a_rule_is_stored_in_english_and_read_in_the_language_asked_for(
    api: TestClient, red: StoredWeek, engine: Engine, header: str | None, language: str
) -> None:
    token = preview(api, header)["proposal"]["preview"]["token"]
    posted(api, header, adapt.APPLY, {"week_start": "2027-01-18", "token": token})

    assert stored(engine) == [("engine", MOVE_KEY["en"])]
    (plan,) = answer(api, header, HISTORY)["plans"]
    assert [one["why"] for one in plan["changes"]] == [MOVE_KEY[language]]


@in_each_language
def test_the_coachs_reason_leaves_as_it_was_written_and_a_change_by_hand_has_none(
    api: TestClient,
    week: StoredWeek,
    engine: Engine,
    clock: adapt.Clock,
    header: str | None,
    language: str,
) -> None:
    adapt.skipped_by_hand(api, week.easy_outdoors)
    clock.now += timedelta(minutes=1)
    adapt.skipped_by_hand(api, week.long_ride)
    (by_hand, of_the_coach) = adapt.changes(engine)
    said_by_the_coach(engine, of_the_coach.id)

    (plan,) = answer(api, header, HISTORY)["plans"]

    assert [(one["id"], one["why"]) for one in plan["changes"]] == [
        (str(of_the_coach.id), OF_THE_COACH),
        (str(by_hand.id), None),
    ]


def said_by_the_coach(engine: Engine, change: uuid.UUID) -> None:
    """The change as one the coach drafted, with its own reason."""
    with Session(engine) as session, session.begin():
        row = session.get_one(PlanChange, change)
        row.drafted_by, row.why = "coach", OF_THE_COACH
