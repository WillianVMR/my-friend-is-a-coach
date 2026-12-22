"""The language an account chose: read and saved (step 1 of the languages)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Account
from tests.accounts import OWNER, SECOND, TwoAccounts
from tests.api.unbound import unbind

pytestmark = pytest.mark.db

LANGUAGE = "/api/v1/language"


def ok(response: Any) -> Any:
    assert response.status_code == 200, response.text
    return response.json()


def stored(two: TwoAccounts) -> dict[str, str | None]:
    with Session(two.engine) as session:
        return {row.name: row.language for row in session.scalars(select(Account))}


def test_both_routes_refuse_without_a_session(two: TwoAccounts) -> None:
    nobody = TestClient(two.app)

    assert nobody.get(LANGUAGE).status_code == 401
    assert nobody.put(LANGUAGE, json={"language": "pt"}).status_code == 401
    assert stored(two) == {OWNER: None, SECOND: None}


def test_an_account_that_never_chose_has_none_whatever_its_request_asks(two: TwoAccounts) -> None:
    asked = two.owner.get(LANGUAGE, headers={"Accept-Language": "pt"})

    assert ok(asked) == {"language": None}


@pytest.mark.parametrize("language", ["en", "pt", "es"])
def test_a_language_saved_is_read_back(two: TwoAccounts, language: str) -> None:
    body = {"language": language}

    assert ok(two.owner.put(LANGUAGE, json=body)) == body
    assert ok(two.owner.get(LANGUAGE)) == body


def test_a_second_save_replaces_the_first_and_may_be_sent_twice(two: TwoAccounts) -> None:
    ok(two.owner.put(LANGUAGE, json={"language": "pt"}))
    for _ in range(2):
        assert ok(two.owner.put(LANGUAGE, json={"language": "es"})) == {"language": "es"}

    assert ok(two.owner.get(LANGUAGE)) == {"language": "es"}


@pytest.mark.parametrize(
    "body", [{"language": "fr"}, {"language": "pt-BR"}, {"language": "PT"}, {"language": None}, {}]
)
def test_any_other_value_is_refused_and_keeps_what_was_saved(
    two: TwoAccounts, body: dict[str, Any]
) -> None:
    ok(two.owner.put(LANGUAGE, json={"language": "pt"}))

    response = two.owner.put(LANGUAGE, json=body)

    assert response.status_code == 422
    # The framework's own: a list, not a sentence.
    assert isinstance(response.json()["detail"], list)
    assert ok(two.owner.get(LANGUAGE)) == {"language": "pt"}


def test_each_account_has_its_own(two: TwoAccounts) -> None:
    ok(two.owner.put(LANGUAGE, json={"language": "pt"}))
    assert ok(two.second.get(LANGUAGE)) == {"language": None}

    ok(two.second.put(LANGUAGE, json={"language": "es"}))

    assert ok(two.owner.get(LANGUAGE)) == {"language": "pt"}
    assert stored(two) == {OWNER: "pt", SECOND: "es"}


def test_an_account_may_choose_before_it_has_an_athlete(two: TwoAccounts) -> None:
    unbind(two)

    assert ok(two.second.put(LANGUAGE, json={"language": "es"})) == {"language": "es"}
    assert ok(two.second.get(LANGUAGE)) == {"language": "es"}
