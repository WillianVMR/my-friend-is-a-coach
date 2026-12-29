"""The coach's drafts in the language asked for (decision D23; step 11 of the languages): the
titles and the fixed sentences of a draft are worded as the answer is written, by the route's
own models. The draft is found first, in English (`tests/words/test_drafts_in_english.py`),
and nothing stored changes. The coach's own words, a reason, a purpose and a title it wrote,
stay as written. Everything here is made up.
"""

import json
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.chat.drafts import drafts_of, sessions_drafts_of
from app.editing.store import WEEK_CHANGED
from app.words.languages import LANGUAGES, Language
from app.words.wording import in_language
from tests.api import test_coach_drafts as briefs
from tests.api import test_coach_sessions_drafts as written
from tests.api.coach_made_up import CONVERSATIONS, stored_messages
from tests.api.test_plan import MONDAY
from tests.chat.tools.test_propose_brief import above_the_most

pytestmark = pytest.mark.db

# The made-up week of the drafts' tests, on Wednesday 13 January 2027.
clock = briefs.clock
installed = briefs.installed
anonymous = briefs.anonymous
api = briefs.api
athlete_id = briefs.athlete_id
drafting = briefs.drafting


@pytest.fixture
def writing(engine: Engine, installed: Any, athlete_id: uuid.UUID, clock: Any) -> written.Drafting:
    return written.Drafting(engine, installed, athlete_id, clock)


def asking(language: str | None) -> dict[str, str]:
    return {} if language is None else {"Accept-Language": language}


@pytest.mark.parametrize(
    ("language", "said"),
    [
        ("pt", "A semana mudou desde este rascunho. Peça um novo ao treinador"),
        ("es", "La semana cambió desde este borrador. Pide uno nuevo al entrenador"),
    ],
)
def test_a_draft_its_week_no_longer_takes_is_refused_in_the_language_asked_for(
    api: TestClient, writing: written.Drafting, language: str, said: str
) -> None:
    conversation = writing.conversation()
    written.generated(api)
    row = writing.sessions(conversation, written.A_DRAFT)
    # The week gets another session after the draft read it.
    other = writing.conversation()
    changed = writing.sessions(other, written.OTHER_DRAFT)
    assert written.use(api, other, changed).status_code == 200

    def refused(header: str | None) -> tuple[int, str]:
        url = written.use_url(conversation, row)
        return written.refused(api.post(url, headers=asking(header)))

    assert refused(None) == (409, WEEK_CHANGED.removesuffix("."))
    assert refused(language) == (409, said)


# --- the drafts ---------------------------------------------------------------------------------


def compact(value: object) -> str:
    """As an answer writes it."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def worded(given: Any, language: Language, *names: str) -> Any:
    """A part of a tool's result with the fields of these names worded, and nothing else."""
    if isinstance(given, list):
        return [worded(one, language, *names) for one in given]
    if not isinstance(given, dict):
        return given
    return {
        name: in_language(one, language)
        if name in names and isinstance(one, str)
        else worded(one, language, *names)
        for name, one in given.items()
    }


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_draft_of_a_brief_is_found_and_its_titles_and_sentences_are_worded(
    api: TestClient, drafting: briefs.Drafting, engine: Engine, language: Language
) -> None:
    """And in English its brief and its week are the bytes of the tool's result."""
    load = above_the_most(engine, drafting.installed, drafting.athlete_id)
    conversation = drafting.conversation()
    row = drafting.draft(conversation, {**briefs.A_DRAFT, "load": load})
    rows = stored_messages(engine, drafting.athlete_id, conversation)
    (found,) = drafts_of(rows)
    stored = json.loads(found.result.model_dump_json())

    answer = api.get(f"{CONVERSATIONS}/{conversation}", headers=asking(language))

    (draft,) = [one for message in answer.json()["messages"] for one in message["drafts"]]
    assert (draft["id"], draft["standing"]) == (str(row), "offered")
    brief = worded(stored["brief"], language, "name")
    week = worded(stored["week"], language, "title", "reason", "sentence", "limited_by")
    # The names, the order of the fields and what is left out are the tool's own.
    assert f'"brief":{compact(brief)},"week":{compact(week)},' in answer.text
    assert brief["why"] == briefs.WHY
    # There is something of each to word.
    assert (brief["keys"][0]["name"], len(week["warnings"])) == (
        {"en": "Long intervals", "pt": "Intervalos longos", "es": "Intervalos largos"}[language],
        1,
    )
    assert "doubles_left_out" not in draft["week"]
    if language != "en":
        for one, english in zip(week["sessions"], stored["week"]["sessions"], strict=True):
            assert one["title"] != english["title"]
            assert one["reason"] != english["reason"]
        assert week["warnings"][0]["sentence"] != stored["week"]["warnings"][0]["sentence"]
        assert week["limited_by"] != stored["week"]["limited_by"]
    # Reading it changed nothing of what is stored.
    assert stored_messages(engine, drafting.athlete_id, conversation) == rows


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_draft_of_sessions_is_found_and_its_titles_and_sentences_are_worded(
    api: TestClient, writing: written.Drafting, engine: Engine, language: Language
) -> None:
    """The coach's own title, purpose and reason stay as it wrote them."""
    written.generated(api)
    gone = written.the_week(api)["sessions"][0]
    arguments = written.sessions_draft(remove=[gone["id"]])
    conversation = writing.conversation()
    row = writing.sessions(conversation, arguments)
    rows = stored_messages(engine, writing.athlete_id, conversation)
    (found,) = sessions_drafts_of(rows)
    stored = json.loads(found.draft.model_dump_json())

    answer = api.get(f"{CONVERSATIONS}/{conversation}", headers=asking(language))

    (draft,) = [one for each in answer.json()["messages"] for one in each["sessions_drafts"]]
    assert (draft["id"], draft["standing"]) == (str(row), "offered")
    removed = worded(stored["removed"], language, "title")
    sessions = worded(stored["sessions"], language, "title", "reason")
    warnings = worded(stored["warnings"], language, "sentence")
    assert (
        f'"why":{compact(written.WHY)},"removed":{compact(removed)}'
        f',"sessions":{compact(sessions)},"warnings":{compact(warnings)},'
    ) in answer.text
    assert (removed[0]["title"] != stored["removed"][0]["title"]) == (language != "en")
    (its_own,) = [one for one in draft["sessions"] if one["written"]]
    assert (its_own["title"], its_own["purpose"]) == (
        "Made-up steady ride",
        "A made-up purpose: steady aerobic time.",
    )
    assert draft["week_start"] == MONDAY.isoformat()
    assert stored_messages(engine, writing.athlete_id, conversation) == rows
