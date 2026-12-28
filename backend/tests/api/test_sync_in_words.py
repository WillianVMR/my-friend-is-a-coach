"""A sync and a history import refused over deletions, and why the last sync failed, in the
language asked for (decision D23; step 7 of the languages).

Intervals.icu is the stand-in of `tests.api.test_sync`, and everything here is made up.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.db.models import SyncState
from app.ingestion.sync import AnotherAthletesKey
from tests.api import test_sync as sync
from tests.api.test_calendar_in_words import answer, in_each_language
from tests.ingestion.fake import FakeIntervals
from tests.words.settings_one import refused_over

pytestmark = pytest.mark.db

server = sync.server
make_app_client = sync.make_app_client
api = sync.api

# What was found, without its last stop, by the count of activities gone and of those stored.
FOUND = {
    "en": (
        "{} of the {} activities stored for this period are missing from Intervals.icu."
        " Nothing was changed"
    ),
    "pt": (
        "Atividades salvas deste período que faltam no Intervals.icu: {} de {}. Nada foi alterado"
    ),
    "es": (
        "Actividades guardadas de este período que faltan en Intervals.icu: {} de {}."
        " No se modificó nada"
    ),
}
WHAT_TO_DO = {
    "en": "If they really are gone, import the history and confirm the deletions",
    "pt": ("Se o que falta realmente não existe mais, importe o histórico e confirme as exclusões"),
    "es": (
        "Si lo que falta realmente ya no existe, importa el historial y confirma las eliminaciones"
    ),
}


def asking(header: str | None) -> dict[str, str]:
    return {} if header is None else {"Accept-Language": header}


@pytest.mark.parametrize("kept", [11, 1], ids=["one gone", "many gone"])
@in_each_language
def test_an_import_refused_over_deletions(
    api: TestClient, server: FakeIntervals, header: str | None, language: str, kept: int
) -> None:
    history = sync.march_rides(12)
    sync.serve_a_backfill(server, history)
    assert api.post(sync.BACKFILL).is_success

    sync.serve_a_backfill(server, history[:kept])
    response = api.post(sync.BACKFILL, headers=asking(header))

    assert response.status_code == 409
    body = response.json()
    assert set(body) == {"detail", "code", "deletions"}
    assert body["detail"] == FOUND[language].format(12 - kept, 12)
    # What a screen goes by is the same in every language.
    assert body["code"] == "deletions"
    assert body["deletions"] == {
        "gone": 12 - kept,
        "stored": 12,
        "oldest": "2024-11-22",
        "newest": "2026-11-22",
        "first_gone": f"2026-03-{kept + 1:02d}",
        "last_gone": "2026-03-12",
    }


@in_each_language
def test_a_sync_refused_over_deletions_and_what_the_status_remembers_of_it(
    api: TestClient,
    server: FakeIntervals,
    engine: Engine,
    migrated_database: str,
    header: str | None,
    language: str,
) -> None:
    rides = sync.november_rides(12)
    sync.serve_a_backfill(server, rides)
    assert api.post(sync.BACKFILL).is_success
    sync.pretend_the_last_sync_was_at(migrated_database, sync.EARLIER)
    sync.serve_a_backfill(server, rides[:1])

    response = api.post(sync.RUN, headers=asking(header))

    found = FOUND[language].format(11, 12)
    assert response.status_code == 409
    assert response.json() == {
        "detail": f"{found}. {WHAT_TO_DO[language]}",
        "code": "deletions",
        "deletions": sync.REFUSED_SYNC,
    }
    # Stored in English under whatever language the sync was asked for, and worded as it is
    # read, here with its stop.
    with Session(engine) as session:
        assert session.scalars(select(SyncState.last_error)).one() == refused_over(11, 12)
    assert answer(api, header, "sync/status")["last_error"] == f"{found}."
    assert answer(api, None, "sync/status")["last_error"] == refused_over(11, 12)


@pytest.mark.parametrize(
    ("stored", "said"),
    [
        pytest.param(
            refused_over(1, 40),
            {language: f"{found.format(1, 40)}." for language, found in FOUND.items()},
            id="deletions",
        ),
        pytest.param(
            AnotherAthletesKey.sentence,
            {
                "en": "The Intervals.icu API key belongs to another athlete",
                "pt": "A chave de API do Intervals.icu é de outro atleta",
                "es": "La clave de API de Intervals.icu es de otro atleta",
            },
            id="another athlete's key",
        ),
        # No sentence of ours: it leaves as it is stored, in every language.
        pytest.param(
            "/athlete/0/activities: HTTP 503",
            dict.fromkeys(("en", "pt", "es"), "/athlete/0/activities: HTTP 503"),
            id="technical",
        ),
        pytest.param(None, dict.fromkeys(("en", "pt", "es")), id="none"),
    ],
)
@in_each_language
def test_why_the_last_sync_failed(
    api: TestClient,
    server: FakeIntervals,
    engine: Engine,
    header: str | None,
    language: str,
    stored: str | None,
    said: dict[str, str | None],
) -> None:
    sync.serve_a_sync(server)
    assert api.post(sync.RUN).is_success
    with Session(engine) as session, session.begin():
        session.execute(update(SyncState).values(last_failed_at=sync.NOW, last_error=stored))

    assert answer(api, header, "sync/status")["last_error"] == said[language]
