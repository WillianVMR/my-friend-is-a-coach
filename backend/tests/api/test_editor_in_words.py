"""The editor of a week and the history of its changes, in the language asked for (decision
D23; step 6 of the languages).

On the made-up week of `tests.editing.stored_week`, as in the tests of the history: it is
noon on Wednesday 13 January 2027 for the athlete unless a test says another moment, and the
week runs from Monday the 18th.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.methodology.loader import Installed
from tests.api import test_changes as changes
from tests.api.test_calendar_in_words import answer, in_each_language
from tests.editing.stored_week import StoredWeek

pytestmark = pytest.mark.db

anonymous = changes.anonymous
api = changes.api
clock = changes.clock
week = changes.week

OPTIONS = "commands/options?week_start=2027-01-18"
HISTORY = "changes?week_start=2027-01-18"

NOT_GENERATED = {
    "en": "That week has not been generated",
    "pt": "Essa semana não foi gerada",
    "es": "Esa semana no se ha generado",
}
FILE_CHANGED = {
    "en": (
        "This week was made with a methodology file that is no longer installed."
        " It cannot be edited"
    ),
    "pt": (
        "Esta semana foi feita com um arquivo de metodologia que não está mais instalado."
        " Ela não pode ser editada"
    ),
    "es": (
        "Esta semana se hizo con un archivo de metodología que ya no está instalado."
        " No se puede editar"
    ),
}


def refused(
    api: TestClient, header: str | None, path: str, body: dict[str, Any]
) -> tuple[int, str]:
    """The status and the sentence of a request that is refused."""
    response = api.post(
        path, json=body, headers={} if header is None else {"Accept-Language": header}
    )
    return response.status_code, response.json()["detail"]


def the_file_is_gone(api: TestClient) -> None:
    api.app.state.methodologies = Installed([])  # type: ignore[attr-defined]


def a_skip(week: StoredWeek, **more: Any) -> dict[str, Any]:
    return {
        "week_start": "2027-01-18",
        "commands": [changes.one_of("skip_session", week.long_ride)],
        **more,
    }


# --- what an edit may hold, a preview and an apply ------------------------------------------------


@in_each_language
def test_a_week_that_takes_no_edit_says_why_without_its_stop(
    api: TestClient, week: StoredWeek, header: str | None, language: str
) -> None:
    """In place of the editor and on the history, and as the refusal of a change."""
    the_file_is_gone(api)

    # The screens close it with a full stop of their own.
    assert answer(api, header, OPTIONS)["refused"] == FILE_CHANGED[language]
    assert answer(api, header, HISTORY)["refused"] == FILE_CHANGED[language]
    assert refused(api, header, changes.PREVIEW, a_skip(week)) == (409, FILE_CHANGED[language])


@in_each_language
def test_a_week_never_generated(
    api: TestClient, week: StoredWeek, header: str | None, language: str
) -> None:
    another = "week_start=2027-01-25"
    said = NOT_GENERATED[language]

    assert answer(api, header, f"commands/options?{another}", 409)["detail"] == said
    assert answer(api, header, f"changes?{another}", 409)["detail"] == said
    body = a_skip(week, week_start="2027-01-25")
    assert refused(api, header, changes.PREVIEW, body) == (409, said)


@in_each_language
def test_a_command_refused(
    api: TestClient, week: StoredWeek, header: str | None, language: str
) -> None:
    def said(command: dict[str, Any]) -> tuple[int, str]:
        body = {"week_start": "2027-01-18", "commands": [command]}
        return refused(api, header, changes.PREVIEW, body)

    assert said(changes.one_of("skip_session", uuid.uuid7())) == (
        422,
        {
            "en": "There is no such session in this week",
            "pt": "Esse treino não existe nesta semana",
            "es": "Esa sesión no existe en esta semana",
        }[language],
    )
    resized = {"type": "resize_session", "session": str(week.long_intervals), "seconds": 3_600}
    assert said(resized) == (
        422,
        {
            "en": "A key session's length follows its level",
            "pt": "A duração de um treino-chave é definida pelo nível dele",
            "es": "La duración de una sesión clave la define su nivel",
        }[language],
    )


@in_each_language
def test_an_apply_of_a_week_no_longer_as_previewed(
    api: TestClient, week: StoredWeek, header: str | None, language: str
) -> None:
    assert refused(api, header, changes.APPLY, a_skip(week, token="0" * 64)) == (
        409,
        {
            "en": "The week is no longer as it was previewed. Preview the change again",
            "pt": (
                "A semana não está mais como na pré-visualização. Pré-visualize a alteração de novo"
            ),
            "es": (
                "La semana ya no está como en la previsualización. Previsualiza el cambio de nuevo"
            ),
        }[language],
    )


# --- the history ----------------------------------------------------------------------------------


@in_each_language
def test_a_change_that_takes_no_revert_says_why_without_its_stop(
    api: TestClient,
    week: StoredWeek,
    clock: changes.Clock,
    header: str | None,
    language: str,
) -> None:
    changes.changed(api, [changes.move(week.long_intervals, "2027-01-19", "18:00")])
    skipped = changes.changed(api, [changes.one_of("skip_session", week.long_ride)])
    changes.changed(api, [changes.revert(skipped["change"])])
    # Wednesday the 20th at noon: Tuesday, the day of the move, has passed.
    clock.now = datetime(2027, 1, 20, 15, 0, tzinfo=UTC)

    (plan,) = answer(api, header, HISTORY)["plans"]

    assert [one["refused"] for one in plan["changes"]] == [
        None,
        {
            "en": "The sessions of that change are already as they were before it",
            "pt": "Os treinos dessa alteração já estão como eram antes dela",
            "es": "Las sesiones de ese cambio ya están como estaban antes de él",
        }[language],
        {
            "en": "A change that reaches a day that has passed is not reverted",
            "pt": "Uma alteração que inclui um dia que já passou não é revertida",
            "es": "Un cambio que incluye un día que ya pasó no se revierte",
        }[language],
    ]
