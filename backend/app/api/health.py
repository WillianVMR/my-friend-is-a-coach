"""Liveness check.

Answers without touching the database, so the frontend can tell "waking up"
from "broken" (spec 16). Do not add a database ping here.
"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class Health(BaseModel):
    status: Literal["ok"] = "ok"


# A coroutine on purpose: it runs on the event loop and needs no worker thread.
# Database calls use worker threads, and a stalled database can tie all of them up.
@router.get("/health")
async def health() -> Health:
    return Health()
