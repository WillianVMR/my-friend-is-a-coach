"""The door, through a small application made here with made-up catalogs.

Whether the language of the request is there at the moment FastAPI writes an answer, and
when a refusal is handled, is settled here (step 1 of the languages).
"""

import asyncio
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field, ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Message, Receive, Scope, Send

from app.main import create_app
from app.words.catalog import CatalogError, Catalogs, Entry
from app.words.door import LanguageMiddleware, Sentence, refusal_in_words
from app.words.wording import current_language, speaking, using
from tests.conftest import make_settings
from tests.words.conftest import MADE_UP_DIR

FULL = "The blue teapot is full"
WAITS = "The teapot waits until Tuesday, 3 of 12 cups poured."
UNKNOWN = "The kettle sings"
ANSWER: dict[str, Any] = {
    "said": FULL,
    "maybe": WAITS,
    "nothing": None,
    "several": [FULL, UNKNOWN],
    "plain": FULL,
}

FULL_IN = {"en": FULL, "pt": "O bule azul está cheio", "es": "La tetera azul está llena"}
WAITS_IN = {
    "en": WAITS,
    "pt": "Até terça-feira o bule espera, com 12 xícaras e 3 servidas.",
    "es": "Hasta el martes la tetera espera, con 12 tazas y 3 servidas.",
}


class Answer(BaseModel):
    said: Sentence
    maybe: Sentence | None
    nothing: Sentence | None
    several: list[Sentence]
    # Not a sentence: it leaves as it is.
    plain: str


def _refusing_dependency() -> None:
    raise HTTPException(409, FULL)


def small_app(*, door: bool, catalogs: Catalogs) -> FastAPI:
    """The same routes with the door or without it."""
    app = FastAPI()
    if door:
        app.add_middleware(LanguageMiddleware, catalogs=catalogs)
        app.add_exception_handler(StarletteHTTPException, refusal_in_words)

    @app.get("/api/model")
    def model() -> Answer:
        return Answer(**ANSWER)

    @app.get("/api/model-async")
    async def model_async() -> Answer:
        return Answer(**ANSWER)

    @app.get("/api/dict", response_model=Answer)
    def a_dict() -> dict[str, Any]:
        return ANSWER

    @app.get("/api/dict-async", response_model=Answer)
    async def a_dict_async() -> dict[str, Any]:
        return ANSWER

    @app.get("/api/refused")
    def refused() -> None:
        raise HTTPException(503, FULL, headers={"Retry-After": "7"})

    @app.get("/api/refused-async")
    async def refused_async() -> None:
        raise HTTPException(503, FULL, headers={"Retry-After": "7"})

    @app.get("/api/refused-by-a-dependency", dependencies=[Depends(_refusing_dependency)])
    def never() -> None: ...

    @app.get("/api/refused-with-a-list")
    def refused_with_a_list() -> None:
        raise HTTPException(422, [FULL, {"said": FULL}])

    @app.get("/api/refused-with-no-body")
    def refused_with_no_body() -> None:
        raise HTTPException(304, FULL)

    @app.get("/api/number")
    def number(one: int) -> int:
        return one

    @app.get("/api/fails")
    def fails() -> None:
        raise RuntimeError(f"made up, in {current_language()}")

    @app.get("/api/spoken")
    def spoken() -> str:
        return current_language()

    @app.get("/apiary")
    def apiary() -> str:
        return current_language()

    @app.get("/outside")
    def outside() -> None:
        raise HTTPException(404, FULL)

    @app.get("/api/streamed")
    def streamed() -> StreamingResponse:
        def parts() -> Iterator[str]:
            for _ in range(3):
                yield f"{current_language()} "

        return StreamingResponse(parts())

    @app.get("/api/streamed-async")
    async def streamed_async() -> StreamingResponse:
        async def parts() -> AsyncIterator[str]:
            for _ in range(3):
                await asyncio.sleep(0)
                yield f"{current_language()} "

        return StreamingResponse(parts())

    return app


@pytest.fixture
def client(made_up: Catalogs) -> Iterator[TestClient]:
    with TestClient(
        small_app(door=True, catalogs=made_up), raise_server_exceptions=False
    ) as client:
        # The client of the tests sends no language unless a test says one.
        client.headers.pop("accept-language", None)
        yield client


def asking(language: str) -> dict[str, str]:
    return {"Accept-Language": language}


# --- answer fields ---------------------------------------------------------------------------


@pytest.mark.parametrize("route", ["model", "model-async", "dict", "dict-async"])
@pytest.mark.parametrize("language", ["en", "pt", "es"])
def test_a_sentence_of_an_answer_is_in_the_requests_language(
    client: TestClient, route: str, language: str
) -> None:
    assert client.get(f"/api/{route}", headers=asking(language)).json() == {
        "said": FULL_IN[language],
        "maybe": WAITS_IN[language],
        "nothing": None,
        "several": [FULL_IN[language], UNKNOWN],
        "plain": FULL,
    }
    # The next request is in its own.
    assert client.get(f"/api/{route}").json() == ANSWER


def test_a_sentence_is_worded_only_as_it_is_written_as_json(made_up: Catalogs) -> None:
    with using(made_up), speaking("pt"):
        answer = Answer(**ANSWER)
        assert answer.said == FULL
        assert answer.model_dump() == ANSWER
        assert answer.model_dump(mode="json")["said"] == FULL_IN["pt"]
        assert Answer.model_validate_json(answer.model_dump_json()).said == FULL_IN["pt"]


def test_a_sentence_is_validated_as_text() -> None:
    with pytest.raises(ValidationError) as as_sentence:
        Answer.model_validate({**ANSWER, "said": 3})
    with pytest.raises(ValidationError) as as_text:
        Answer.model_validate({**ANSWER, "plain": 3})

    ((said,), (plain,)) = (as_sentence.value.errors(), as_text.value.errors())
    assert {**said, "loc": ()} == {**plain, "loc": ()}


@pytest.mark.parametrize("mode", ["validation", "serialization"])
def test_the_schema_of_a_sentence_is_that_of_text(mode: Any) -> None:
    def sentences() -> type[BaseModel]:
        class Made(BaseModel):
            one: Sentence
            maybe: Sentence | None = None
            several: list[Sentence]
            short: Sentence = Field(max_length=9, description="Made up.")

        return Made

    def texts() -> type[BaseModel]:
        class Made(BaseModel):
            one: str
            maybe: str | None = None
            several: list[str]
            short: str = Field(max_length=9, description="Made up.")

        return Made

    assert sentences().model_json_schema(mode=mode) == texts().model_json_schema(mode=mode)


def test_the_openapi_document_of_a_sentence_is_that_of_text() -> None:
    def document(field: Any) -> dict[str, Any]:
        # Both sent and answered, where FastAPI could tell two schemas apart.
        made: Any = type("Made", (BaseModel,), {"__annotations__": {"one": field}})
        app = FastAPI()

        def route(body: Any) -> Any: ...

        route.__annotations__ = {"body": made, "return": made}
        app.post("/made")(route)
        return app.openapi()

    assert document(Sentence) == document(str)
    assert document(str)["components"]["schemas"]["Made"]["properties"] == {
        "one": {"type": "string", "title": "One"}
    }


# --- refusals --------------------------------------------------------------------------------


@pytest.mark.parametrize("route", ["refused", "refused-async"])
@pytest.mark.parametrize("language", ["en", "pt", "es"])
def test_a_refusal_is_in_the_requests_language_and_keeps_its_headers(
    client: TestClient, route: str, language: str
) -> None:
    response = client.get(f"/api/{route}", headers=asking(language))

    assert response.status_code == 503
    assert response.json() == {"detail": FULL_IN[language]}
    assert response.headers["retry-after"] == "7"


def test_a_refusal_of_a_dependency_is_worded_too(client: TestClient) -> None:
    response = client.get("/api/refused-by-a-dependency", headers=asking("es"))

    assert (response.status_code, response.json()) == (409, {"detail": FULL_IN["es"]})


def test_a_refusal_whose_detail_is_no_text_is_left_alone(client: TestClient) -> None:
    response = client.get("/api/refused-with-a-list", headers=asking("pt"))

    assert (response.status_code, response.json()) == (422, {"detail": [FULL, {"said": FULL}]})


@pytest.mark.parametrize("language", ["en", "pt", "es"])
def test_a_refusal_and_a_field_without_their_last_stop_are_worded_without_it(
    language: str,
) -> None:
    """An entry is written with its stop; the application drops it where a screen adds it."""
    catalogs = Catalogs(
        [Entry(en="The pot is dry.", pt="O pote está seco.", es="La olla está seca.")]
    )
    app = FastAPI()
    app.add_middleware(LanguageMiddleware, catalogs=catalogs)
    app.add_exception_handler(StarletteHTTPException, refusal_in_words)

    class Said(BaseModel):
        whole: Sentence
        cut: Sentence | None

    @app.get("/api/said")
    def said() -> Said:
        return Said(whole="The pot is dry.", cut="The pot is dry")

    @app.get("/api/refused")
    def refused() -> None:
        raise HTTPException(409, "The pot is dry")

    dry = {"en": "The pot is dry", "pt": "O pote está seco", "es": "La olla está seca"}[language]
    with TestClient(app) as client:
        field = client.get("/api/said", headers=asking(language))
        detail = client.get("/api/refused", headers=asking(language))

    assert field.json() == {"whole": f"{dry}.", "cut": dry}
    assert (detail.status_code, detail.json()) == (409, {"detail": dry})


ROUTES = [
    "/api/model",
    "/api/dict",
    "/api/refused",
    "/api/refused-by-a-dependency",
    "/api/refused-with-a-list",
    "/api/refused-with-no-body",
    "/api/number?one=two",
    "/api/nowhere",
    "/outside",
]


@pytest.mark.parametrize("path", ROUTES)
@pytest.mark.parametrize("header", [None, "en", "fr", "pt;q=broken"])
def test_english_is_byte_for_byte_what_fastapi_answers(
    client: TestClient, made_up: Catalogs, path: str, header: str | None
) -> None:
    headers = {} if header is None else asking(header)
    with TestClient(small_app(door=False, catalogs=made_up)) as without:
        expected = without.get(path, headers=headers)

    answered = client.get(path, headers=headers)

    assert answered.status_code == expected.status_code
    assert answered.content == expected.content
    assert answered.headers.raw == expected.headers.raw


def test_a_body_that_does_not_validate_is_the_frameworks_422(
    client: TestClient,
) -> None:
    path = "/api/number?one=two"

    assert client.get(path, headers=asking("pt")).content == client.get(path).content


# --- the language of a request -----------------------------------------------------------------


def test_the_language_is_the_requests_under_api_and_english_elsewhere(client: TestClient) -> None:
    assert client.get("/api/spoken", headers=asking("pt-BR,en;q=0.3")).json() == "pt"
    assert client.get("/api/spoken").json() == "en"
    assert client.get("/apiary", headers=asking("pt")).json() == "en"
    assert client.get("/outside", headers=asking("pt")).json() == {"detail": FULL}


def test_a_header_on_two_lines_is_one_list(client: TestClient) -> None:
    lines = [("Accept-Language", "en;q=0.2"), ("Accept-Language", "es;q=0.4")]

    assert client.get("/api/spoken", headers=lines).json() == "es"


@pytest.mark.parametrize("route", ["streamed", "streamed-async"])
def test_a_streamed_answer_keeps_the_language_to_its_end(client: TestClient, route: str) -> None:
    assert client.get(f"/api/{route}", headers=asking("es")).text == "es es es "


def test_a_request_that_fails_leaves_english(client: TestClient) -> None:
    assert client.get("/api/fails", headers=asking("pt")).status_code == 500
    assert client.get("/api/spoken").json() == "en"


async def _nothing_received() -> Message:
    return {"type": "http.request"}


async def _nothing_sent(_: Message) -> None: ...


@pytest.mark.parametrize("fails", [False, True])
def test_what_was_there_before_is_put_back(made_up: Catalogs, fails: bool) -> None:
    """In one context, which a server that reuses it would show."""
    seen = []

    async def inner(scope: Scope, receive: Receive, send: Send) -> None:
        seen.append(current_language())
        if fails:
            raise RuntimeError("made up")

    async def ask() -> None:
        scope = {
            "type": "http",
            "path": "/api/made-up",
            "headers": [(b"accept-language", b"pt")],
        }
        with speaking("es"):
            try:
                await LanguageMiddleware(inner, catalogs=made_up)(
                    scope, _nothing_received, _nothing_sent
                )
            except RuntimeError:
                assert fails
            seen.append(current_language())

    asyncio.run(ask())

    assert seen == ["pt", "es"]


# --- the application ----------------------------------------------------------------------------


def test_a_refusal_of_the_application_no_catalog_knows_is_the_same_bytes(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(), catalogs_dir=tmp_path)) as client:
        plain = client.get("/api/v1/auth/me", headers=asking("en"))
        asked = client.get("/api/v1/auth/me", headers=asking("pt"))

    assert plain.status_code == asked.status_code == 401
    assert plain.content == asked.content == b'{"detail":"Not logged in"}'
    assert plain.headers.raw == asked.headers.raw


def test_the_application_words_a_refusal_its_catalogs_know(tmp_path: Path) -> None:
    (tmp_path / "made_up.yaml").write_text(
        '- en: "Not logged in"\n  pt: "Palavras inventadas"\n  es: "Palabras inventadas"\n'
    )
    with TestClient(create_app(make_settings(), catalogs_dir=tmp_path)) as client:
        response = client.get("/api/v1/auth/me", headers=asking("pt"))

    assert (response.status_code, response.json()) == (401, {"detail": "Palavras inventadas"})
    assert response.headers["cache-control"] == "no-store"


def test_the_application_starts_with_other_catalogs_when_told() -> None:
    create_app(make_settings(), catalogs_dir=MADE_UP_DIR)


def test_a_catalog_that_fails_stops_the_start(tmp_path: Path) -> None:
    (tmp_path / "broken.yaml").write_text('- en: "Made up"\n')

    with pytest.raises(CatalogError) as refused:
        create_app(make_settings(), catalogs_dir=tmp_path)

    assert refused.value.lines == (
        "broken.yaml: entry 1: an entry has exactly the keys en, pt and es",
    )
