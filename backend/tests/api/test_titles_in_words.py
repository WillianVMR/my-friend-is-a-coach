"""A session's title and a template's name wherever a route sends them, in the language asked
for (decision D23; step 9 of the languages).

A title is stored in English, with the name the template had when the week was made, and is
worded only as an answer leaves. One the coach wrote has no words, unless it is a template's
name. The rows are the editor's made-up week. The match, the report, the plan and Publish say
theirs in the files of their own.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from tests.api import test_adapt_week as adapting
from tests.api.made_up_plans import edited
from tests.api.test_calendar_in_words import answer, in_each_language
from tests.api.test_changes import changed, one_of
from tests.editing.stored_week import StoredWeek

pytestmark = pytest.mark.db

# The made-up week of the editor's tests, on Wednesday 20 January 2027.
clock = adapting.clock
api = adapting.api
week = adapting.week
red = adapting.red

NAMES = {
    "Long intervals": {
        "en": "Long intervals",
        "pt": "Intervalos longos",
        "es": "Intervalos largos",
    },
    "Short intervals": {
        "en": "Short intervals",
        "pt": "Intervalos curtos",
        "es": "Intervalos cortos",
    },
    "Tempo intervals": {
        "en": "Tempo intervals",
        "pt": "Intervalos em ritmo tempo run",
        "es": "Intervalos a ritmo tempo",
    },
    "Endurance ride indoors": {
        "en": "Endurance ride indoors",
        "pt": "Pedal de endurance no rolo",
        "es": "Resistencia en bici en rodillo",
    },
    "Endurance ride outdoors": {
        "en": "Endurance ride outdoors",
        "pt": "Pedal de endurance ao ar livre",
        "es": "Resistencia en bici al aire libre",
    },
}

WEEK = "plan/weeks?from=2027-01-18&to=2027-01-24"
CALENDAR = "calendar?from=2027-01-18&to=2027-01-24"
HISTORY = "changes?week_start=2027-01-18"
OPTIONS = "commands/options?week_start=2027-01-18"


def posted(api: TestClient, header: str | None, path: str, body: dict[str, Any]) -> Any:
    response = api.post(
        path, json=body, headers={} if header is None else {"Accept-Language": header}
    )
    assert response.status_code == 200, response.text
    return response.json()


def titles(sessions: list[dict[str, Any]]) -> dict[str, str]:
    return {one["id"]: one["title"] for one in sessions}


def of_the_calendar(calendar: dict[str, Any]) -> dict[str, str]:
    (shown,) = calendar["weeks"]
    return titles([one for day in shown["days"] for one in day["planned"]])


# --- a session's title ----------------------------------------------------------------------------


@in_each_language
def test_a_weeks_titles_on_the_calendar_on_planning_and_on_a_page(
    api: TestClient, week: StoredWeek, header: str | None, language: str
) -> None:
    worded = {
        str(session): NAMES[name][language]
        for session, name in (
            (week.long_intervals, "Long intervals"),
            (week.easy_indoors, "Endurance ride indoors"),
            (week.short_intervals, "Short intervals"),
            (week.long_ride, "Endurance ride outdoors"),
            (week.easy_outdoors, "Endurance ride outdoors"),
        )
    }

    (planned,) = answer(api, header, WEEK)["weeks"]

    assert titles(planned["sessions"]) == worded
    assert of_the_calendar(answer(api, header, CALENDAR)) == worded
    page = answer(api, header, f"plan/sessions/{week.long_intervals}")
    assert page["title"] == NAMES["Long intervals"][language]


@in_each_language
def test_the_titles_of_a_preview_of_the_history_and_of_the_options(
    api: TestClient, week: StoredWeek, header: str | None, language: str
) -> None:
    skip = [one_of("skip_session", week.long_ride)]
    before = posted(
        api, header, "/api/v1/commands/preview", {"week_start": "2027-01-18", "commands": skip}
    )["before"]
    assert titles(before["sessions"])[str(week.long_intervals)] == NAMES["Long intervals"][language]
    changed(api, skip)

    (plan,) = answer(api, header, HISTORY)["plans"]
    (change,) = plan["changes"]
    (one,) = change["sessions"]

    assert {one["before"]["title"], one["after"]["title"]} == {
        NAMES["Endurance ride outdoors"][language]
    }
    offered = {one["name"] for one in answer(api, header, OPTIONS)["templates"]}
    assert offered >= {
        NAMES[name][language] for name in ("Short intervals", "Endurance ride indoors")
    }


@in_each_language
def test_the_title_of_what_adapt_found(
    api: TestClient, red: StoredWeek, header: str | None, language: str
) -> None:
    found = posted(api, header, adapting.PREVIEW, {"week_start": "2027-01-18"})["found"]

    assert (found[0]["session"], found[0]["title"]) == (
        str(red.short_intervals),
        NAMES["Short intervals"][language],
    )


@in_each_language
@pytest.mark.parametrize("title", ["Made-up steady ride", "Tempo intervals"])
def test_a_title_the_coach_wrote_is_said_as_written_unless_it_is_a_templates_name(
    api: TestClient,
    engine: Engine,
    week: StoredWeek,
    title: str,
    header: str | None,
    language: str,
) -> None:
    purpose = "A made-up purpose: steady aerobic time."
    edited(
        engine,
        week.easy_indoors,
        origin="coach",
        template_id=None,
        level=None,
        title=title,
        purpose=purpose,
    )
    said = NAMES[title][language] if title in NAMES else title

    (planned,) = answer(api, header, WEEK)["weeks"]
    page = answer(api, header, f"plan/sessions/{week.easy_indoors}")

    assert titles(planned["sessions"])[str(week.easy_indoors)] == said
    assert of_the_calendar(answer(api, header, CALENDAR))[str(week.easy_indoors)] == said
    # Its purpose is the coach's own words too.
    assert (page["title"], page["purpose"]) == (said, purpose)
