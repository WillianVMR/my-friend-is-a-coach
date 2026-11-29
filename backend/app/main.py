"""Application factory.

Run with `uvicorn app.main:create_app --factory`.
"""

from fastapi import FastAPI

from app.api import health
from app.settings import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    app = FastAPI(
        title="My Friend Is a Coach",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings

    app.include_router(health.router)

    return app
