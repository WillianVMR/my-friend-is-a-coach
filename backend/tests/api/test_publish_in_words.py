"""Publishing, in the language asked for (decision D23; step 4 of the languages).

The rows and the stand-in for Intervals.icu are those of Publish's own tests, and
everything here is made up.
"""

import uuid
from collections.abc import Callable
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine

from app.db.locks import wait_for_lock
from tests.accounts import whose
from tests.api import test_publish as publishing
from tests.api.test_calendar_in_words import answer, in_each_language
from tests.api.test_publish_race_legs import add_event, every_threshold

pytestmark = pytest.mark.db

# The fixtures of Publish's own tests. Pytest finds a fixture by its name in this module.
calendar = publishing.calendar
clock = publishing.clock
connections = publishing.connections
make_api = publishing.make_api
api = publishing.api
athlete_id = publishing.athlete_id
weeks = publishing.weeks


@in_each_language
def test_what_cannot_be_sent(
    api: TestClient,
    engine: Engine,
    athlete_id: uuid.UUID,
    weeks: publishing.Weeks,
    header: str | None,
    language: str,
) -> None:
    """A session with targets of two kinds, and a run whose threshold pace is not set."""
    every_threshold(engine, athlete_id, pace=False)
    add_event(
        engine,
        athlete_id,
        name="Made-up Riverside 10K",
        day=date(2027, 1, 17),
        discipline="running",
        priority="C",
    )

    status = answer(api, header, "publish/status")

    (leg,) = status["race_legs"]
    assert (status["cannot_sentence"], leg["cannot_sentence"]) == {
        "en": (
            "Some sessions have targets of two kinds and cannot be sent.",
            "A threshold this leg needs is not set, so it cannot be sent.",
        ),
        "pt": (
            "Alguns treinos têm alvos de dois tipos e não podem ser enviados.",
            "Um limiar de que este trecho precisa não está definido, por isso ele não pode ser"
            " enviado.",
        ),
        "es": (
            "Algunas sesiones tienen objetivos de dos tipos y no se pueden enviar.",
            "Un umbral que este segmento necesita no está definido, por eso no se puede enviar.",
        ),
    }[language]
    # The event's name is the athlete's own.
    assert leg["event_name"] == "Made-up Riverside 10K"


def publish(api: TestClient, header: str | None) -> tuple[int, object]:
    response = api.post(
        publishing.RUN, headers={} if header is None else {"Accept-Language": header}
    )
    return response.status_code, response.json()


@in_each_language
def test_a_publish_where_it_is_turned_off(
    make_api: Callable[..., TestClient],
    weeks: publishing.Weeks,
    header: str | None,
    language: str,
) -> None:
    said = {
        "en": "Publishing is turned off on this service",
        "pt": "A publicação está desativada neste serviço",
        "es": "La publicación está desactivada en este servicio",
    }

    assert publish(make_api(writes=False), header) == (409, {"detail": said[language]})


@in_each_language
def test_a_publish_while_another_runs(
    api: TestClient,
    migrated_database: str,
    weeks: publishing.Weeks,
    header: str | None,
    language: str,
) -> None:
    said = {
        "en": "A publish is already running",
        "pt": "Uma publicação já está em andamento",
        "es": "Ya hay una publicación en curso",
    }
    other_engine = create_engine(migrated_database)
    with other_engine.connect() as other:
        wait_for_lock(other, "intervals-publish", whose(other_engine))

        refused = publish(api, header)

    other_engine.dispose()
    assert refused == (409, {"detail": said[language]})
