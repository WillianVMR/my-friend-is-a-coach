"""The rules a week breaks, in the language asked for, on every route that answers them
(decision D23; step 5 of the languages).

On the made-up week of `tests.editing.stored_week`, under way: it is noon on Wednesday 20
January 2027 for the athlete, as in the tests of Adapt. The week raises fitness from
nothing, so it breaks the ramp's rule before any change; a ride moved to an evening past its
window breaks another at its day and start.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api import test_adapt_week as adapt
from tests.api import test_week_marks as marks
from tests.api.test_calendar_in_words import answer, in_each_language
from tests.editing.stored_week import StoredWeek

pytestmark = pytest.mark.db

api = adapt.api
clock = adapt.clock
week = adapt.week
red = adapt.red

THE_WEEK = "from=2027-01-18&to=2027-01-24"

RAMP = {
    "en": "The week's planned load raises fitness by more than the methodology allows.",
    "pt": (
        "A carga planejada da semana aumenta o condicionamento mais do que a metodologia permite."
    ),
    "es": (
        "La carga planificada de la semana aumenta la condición física más de lo que permite la"
        " metodología."
    ),
}
OUTSIDE = {
    "en": "This session does not lie inside one of the day's windows.",
    "pt": "Este treino não fica dentro de nenhuma das janelas do dia.",
    "es": "Esta sesión no queda dentro de ninguna de las franjas del día.",
}


def ramp(language: str) -> dict[str, Any]:
    """The rule of the whole week, broken before any change."""
    return {**marks.RAMP, "sentence": RAMP[language]}


def outside(language: str) -> dict[str, Any]:
    """The rule the moved ride breaks, new with its change."""
    return {**marks.OUTSIDE, "sentence": OUTSIDE[language]}


def sent(api: TestClient, header: str | None, path: str, body: dict[str, Any]) -> Any:
    response = api.post(
        path, json=body, headers={} if header is None else {"Accept-Language": header}
    )
    assert response.status_code == 200, response.text
    return response.json()


def a_move(week: StoredWeek) -> dict[str, Any]:
    """The easy ride of Wednesday, moved to Friday at 20:30."""
    return {
        "week_start": "2027-01-18",
        "commands": [marks.move(week.easy_indoors, "2027-01-22", "20:30")],
    }


@in_each_language
def test_a_change_previewed_and_applied(
    api: TestClient, week: StoredWeek, header: str | None, language: str
) -> None:
    broken = [ramp(language), outside(language)]

    shown = sent(api, header, marks.PREVIEW, a_move(week))

    assert shown["before"]["violations"] == [ramp(language)]
    assert shown["after"]["violations"] == broken

    applied = sent(api, header, marks.APPLY, {**a_move(week), "token": shown["token"]})

    assert applied["violations"] == applied["week"]["warnings"] == broken


@in_each_language
def test_a_changed_week_on_planning_on_the_calendar_and_in_the_history(
    api: TestClient, week: StoredWeek, header: str | None, language: str
) -> None:
    # Changed in English: what is stored is worded as it is read.
    marks.preview_and_apply(api, a_move(week)["commands"])
    broken = [ramp(language), outside(language)]

    (planned,) = answer(api, header, f"plan/weeks?{THE_WEEK}")["weeks"]
    (calendar,) = answer(api, header, f"calendar?{THE_WEEK}")["weeks"]
    (plan,) = answer(api, header, "changes?week_start=2027-01-18")["plans"]
    (change,) = plan["changes"]

    assert planned["warnings"] == broken
    assert calendar["planned"]["warnings"] == broken
    assert change["violations"] == broken


@in_each_language
def test_a_week_adapted(
    api: TestClient, red: StoredWeek, header: str | None, language: str
) -> None:
    """Adapt proposes no change that breaks a rule anew, so the week's own is all it shows."""
    proposed = sent(api, header, adapt.PREVIEW, {"week_start": "2027-01-18"})["proposal"]

    for side in ("before", "after"):
        assert proposed["preview"][side]["violations"] == [ramp(language)]

    applied = sent(
        api,
        header,
        adapt.APPLY,
        {"week_start": "2027-01-18", "token": proposed["preview"]["token"]},
    )

    assert applied["violations"] == applied["week"]["warnings"] == [ramp(language)]
