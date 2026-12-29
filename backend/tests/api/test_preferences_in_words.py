"""Preferences in Settings that cannot go together, in the language asked for (decision D23;
step 8 of the languages).

The long ride is on Saturday, the rest day on Monday and the long run on Wednesday, as in
`tests.api.test_preferences`; everything here is made up.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.db.models import Athlete
from tests.api import test_preferences as preferences
from tests.api.test_calendar_in_words import in_each_language

pytestmark = pytest.mark.db

anonymous = preferences.anonymous
api = preferences.api
athlete = preferences.athlete


@pytest.mark.parametrize(
    ("changed", "said"),
    [
        pytest.param(
            {"long_run_day": "sun"},
            {
                "en": "The long run cannot be the day after the long ride",
                "pt": "A corrida longa não pode ser no dia seguinte ao pedal longo",
                "es": "El rodaje largo no puede ser al día siguiente de la salida larga en bici",
            },
            id="the long run",
        ),
        pytest.param(
            {"doubles": ["mon"]},
            {
                "en": "A double threshold day cannot be on the rest day",
                "pt": "Um dia de limiar duplo não pode ser o dia de descanso",
                "es": "Un día de doble umbral no puede ser el día de descanso",
            },
            id="a double threshold day",
        ),
        pytest.param(
            {"bricks": {"mon": "bike_run"}},
            {
                "en": "A brick cannot be on the rest day",
                "pt": "Um brick não pode ficar no dia de descanso",
                "es": "Un brick no puede estar en el día de descanso",
            },
            id="a brick, in the brief's words",
        ),
    ],
)
@in_each_language
def test_preferences_that_cannot_go_together(
    api: TestClient,
    athlete: Athlete,
    header: str | None,
    language: str,
    changed: dict[str, Any],
    said: dict[str, str],
) -> None:
    response = api.put(
        preferences.PREFERENCES,
        json=preferences.SATURDAY_LONG | changed,
        headers={} if header is None else {"Accept-Language": header},
    )

    assert (response.status_code, response.json()["detail"]) == (422, said[language])
