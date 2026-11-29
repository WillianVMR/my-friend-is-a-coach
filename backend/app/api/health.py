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


@router.get("/health")
def health() -> Health:
    return Health()
