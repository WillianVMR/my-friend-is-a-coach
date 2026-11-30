"""Tell browsers and proxies to keep no copy of what the API answers.

The answers hold health data, which belongs in the database and nowhere else
(spec 5.6). And `/health` is how the frontend tells a sleeping service from a
running one (spec 5.4): a kept answer would say "awake" about one that sleeps.
The built frontend is not covered: its files set their own caching.
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class NoStoreMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not _never_stored(scope["path"]):
            await self.app(scope, receive, send)
            return

        async def send_no_store(message: Message) -> None:
            if message["type"] == "http.response.start":
                # A route that has its own idea keeps it.
                MutableHeaders(scope=message).setdefault("Cache-Control", "no-store")
            await send(message)

        await self.app(scope, receive, send_no_store)


def _never_stored(path: str) -> bool:
    return path == "/health" or path == "/api" or path.startswith("/api/")
