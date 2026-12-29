"""The language the account chose for the application.

- `GET /language`: the language, or null when the account never chose one.
- `PUT /language`: keep one. Safe to send twice.

They work for the session's account and not for its athlete: an account may choose
before its first sync makes one. What is kept here words no answer: an answer is worded
in the language its request asks for (`app.words.door`). It words the names of the
sessions published to Intervals.icu (`app.api.publish`).
"""

from typing import cast

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.accounts import session_account_row
from app.auth.session import require_session
from app.db.models import Account
from app.db.session import get_session
from app.words.languages import Language

router = APIRouter(prefix="/api/v1", tags=["language"], dependencies=[Depends(require_session)])


class AccountLanguage(BaseModel):
    # Null: the account never chose one.
    language: Language | None


class ChosenLanguage(BaseModel):
    language: Language


@router.get("/language")
def get_language(
    account: Account = Depends(session_account_row),  # noqa: B008
) -> AccountLanguage:
    """The language the account chose."""
    # The table's check holds the column to the three.
    return AccountLanguage(language=cast(Language | None, account.language))


@router.put("/language")
def put_language(
    chosen: ChosenLanguage,
    session: Session = Depends(get_session),  # noqa: B008
    account: Account = Depends(session_account_row),  # noqa: B008
) -> AccountLanguage:
    """Keep the language chosen for the account, in place of any before it."""
    account.language = chosen.language
    session.commit()
    return AccountLanguage(language=chosen.language)
