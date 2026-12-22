"""The door: where what leaves the server is worded in the language the request asks for.

Inside, everything is English: what is compared, stored, done by a job and shown to the
coach. A text is worded here, as it leaves, in one of two ways:

- a refusal's `detail`, by `refusal_in_words`, the handler of every HTTPException;
- a field of an answer annotated `Sentence`, when the answer is written as JSON.

Both read the language that LanguageMiddleware holds for the request.
"""

from dataclasses import dataclass
from typing import Annotated, Any, cast

from fastapi.exception_handlers import http_exception_handler
from pydantic import GetCoreSchemaHandler
from pydantic_core import CoreSchema, core_schema
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from app.words.catalog import Catalogs
from app.words.languages import language_asked_for
from app.words.wording import current_language, in_language, speaking, using


class LanguageMiddleware:
    """Holds the language and the catalogs of a request under `/api` while it is served.

    Until the last byte of a streamed answer; then what was there before is put back.
    """

    def __init__(self, app: ASGIApp, *, catalogs: Catalogs) -> None:
        self.app = app
        self.catalogs = catalogs

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not _is_the_api(scope["path"]):
            await self.app(scope, receive, send)
            return

        # A header sent on several lines is one list (RFC 9110, 5.3).
        header = ",".join(Headers(scope=scope).getlist("accept-language"))
        with using(self.catalogs), speaking(language_asked_for(header)):
            await self.app(scope, receive, send)


def _is_the_api(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


async def refusal_in_words(request: Request, refusal: Exception) -> Response:
    """FastAPI's own answer to an HTTPException, its sentence in the request's language.

    A detail that is not a text is left as it is.
    """
    if not isinstance(refusal, HTTPException):
        # Registered for HTTPException alone, so never reached.
        raise refusal
    # FastAPI's HTTPException takes any detail, whatever Starlette's type says.
    detail: Any = refusal.detail
    if isinstance(detail, str):
        refusal = HTTPException(refusal.status_code, _worded(detail), refusal.headers)
    return await http_exception_handler(request, refusal)


def _worded(text: str) -> str:
    return in_language(text, current_language())


@dataclass(frozen=True)
class _WordedAsJson:
    """Words a `str` field when it is written as JSON, and changes nothing else of it.

    Not `pydantic.PlainSerializer`: the schema of an answer would then be the
    serializer's return type, and lose the field's own limits, such as a length.
    """

    def __get_pydantic_core_schema__(
        self, source: type[Any], handler: GetCoreSchemaHandler
    ) -> CoreSchema:
        schema: Any = handler(source)
        schema["serialization"] = core_schema.plain_serializer_function_ser_schema(
            _worded, when_used="json"
        )
        return cast(CoreSchema, schema)


# A field of an answer that holds a text of the application: a `str` in every way, whose
# words are the request's when the answer is written. Give such a field no default text:
# the schema of the API writes a default as an answer would, and is written once.
Sentence = Annotated[str, _WordedAsJson()]
