"""Availability in Settings, in the language asked for (decision D23; step 8 of the
languages): why a week, its hours or a single day is refused.

It is noon on Tuesday 1 December 2026 for the athlete, as in `tests.api.test_availability`,
and everything here is made up.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.db.models import Athlete
from tests.api import test_availability as weeks
from tests.api import test_availability_overrides as days
from tests.api.test_calendar_in_words import in_each_language

pytestmark = pytest.mark.db

clock = days.clock
anonymous = days.anonymous
api = days.api
athlete = days.athlete

DAY_HAS_PASSED = {
    "en": "A day that has passed cannot be changed",
    "pt": "Um dia que já passou não pode ser alterado",
    "es": "Un día que ya pasó no se puede modificar",
}


def asked(header: str | None) -> dict[str, str]:
    return {} if header is None else {"Accept-Language": header}


@pytest.mark.parametrize(
    ("body", "said"),
    [
        pytest.param(
            weeks.body(weekly_hours_max=0.5),
            {
                "en": "The weekly hours have to be between 1 and 40, in half hours",
                "pt": "As horas semanais precisam estar entre 1 e 40, de meia em meia hora",
                "es": "Las horas semanales deben estar entre 1 y 40, de media en media hora",
            },
            id="the weekly hours",
        ),
        pytest.param(
            weeks.body(weeks.week(mon=weeks.FIVE)),
            {
                "en": "On Monday, a day can have at most 4 windows",
                "pt": "Na segunda-feira, um dia pode ter no máximo 4 janelas",
                "es": "El lunes, un día puede tener 4 franjas como máximo",
            },
            id="a Monday",
        ),
        pytest.param(
            weeks.body(weeks.week(sat=[weeks.win("06:00", "07:01"), weeks.win("07:00", "08:00")])),
            {
                "en": "On Saturday, two windows overlap",
                "pt": "No sábado, duas janelas se sobrepõem",
                "es": "El sábado, dos franjas se superponen",
            },
            id="a Saturday",
        ),
    ],
)
@in_each_language
def test_what_cannot_be_a_week(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    header: str | None,
    language: str,
    body: dict[str, Any],
    said: dict[str, str],
) -> None:
    response = api.put(weeks.AVAILABILITY, json=body, headers=asked(header))

    assert weeks.refusal(response) == (422, said[language])
    assert weeks.windows(engine) == []


@pytest.mark.parametrize(
    ("day", "windows", "said"),
    [
        pytest.param("2026-11-30", days.TWO, DAY_HAS_PASSED, id="a day passed"),
        pytest.param(
            "2027-12-02",
            days.TWO,
            {
                "en": "A day can be set at most 365 days ahead",
                "pt": "Um dia pode ser definido com no máximo 365 dias de antecedência",
                "es": "Un día se puede definir con 365 días de antelación como máximo",
            },
            id="a day too far",
        ),
        pytest.param(
            "2026-12-05",
            [days.win("06:00", "06:14")],
            {
                "en": "A window has to be at least 15 minutes long",
                "pt": "Uma janela precisa durar pelo menos 15 minutos",
                "es": "Una franja debe durar al menos 15 minutos",
            },
            id="a window",
        ),
    ],
)
@in_each_language
def test_what_cannot_be_a_single_day(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    header: str | None,
    language: str,
    day: str,
    windows: list[dict[str, Any]],
    said: dict[str, str],
) -> None:
    response = api.put(f"{days.OVERRIDES}/{day}", json={"windows": windows}, headers=asked(header))

    assert days.refusal(response) == (422, said[language])
    assert days.rows(engine) == []


@in_each_language
def test_a_day_that_has_passed_is_not_given_back(
    api: TestClient, athlete: Athlete, header: str | None, language: str
) -> None:
    response = api.delete(f"{days.OVERRIDES}/2026-11-30", headers=asked(header))

    assert days.refusal(response) == (422, DAY_HAS_PASSED[language])
