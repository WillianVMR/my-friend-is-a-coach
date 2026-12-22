"""The coach's conversations, drafts and turns are the session's athlete's (spec 5.6, 15;
step D1 of stage 5).

The owner's athlete is the reference cyclist of the drafts' tests; the provider is the
stand-in. Everything here is made up.
"""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.api.coach import NO_SUCH_CONVERSATION, WORKOUT_GONE
from app.chat.contract import TextPiece
from app.chat.prompts import COACH as PROMPT
from app.chat.tools.propose_brief import PROPOSE_BRIEF
from app.chat.tools.propose_changes import PROPOSE_CHANGES
from app.chat.tools.propose_sessions import PROPOSE_SESSIONS
from app.db.models import Account, Plan
from app.main import create_app
from app.methodology.loader import Installed, load_installed
from tests.accounts import SECOND, SECOND_ACCOUNT, logged_in, second_athlete
from tests.api.coach_made_up import (
    CONNECTED,
    CONVERSATIONS,
    a_conversation,
    blocks_of,
    events_of,
    join_turns,
    messages_url,
    provide,
    turns_of,
)
from tests.api.test_coach import (
    FIRST_NOTES,
    a_body,
    a_planned_session,
    an_activity,
    choose,
    methodologies_with_notes,
    pointing,
    with_notes,
)
from tests.api.test_coach_sessions_drafts import (
    A_BRIEF,
    A_DRAFT,
    GENERATE,
    Drafting,
    athlete_id,
    clock,
    drafting,
    installed,
)
from tests.api.test_plan import MONDAY, Clock
from tests.api.unbound import NO_ATHLETE
from tests.chat.standin import end
from tests.chat.tools.world import every_row
from tests.conftest import make_settings

pytestmark = pytest.mark.db

__all__ = ["athlete_id", "clock", "drafting", "installed"]

COACH = "/api/v1/coach"
NOT_FOUND = {"detail": NO_SUCH_CONVERSATION}


@dataclass
class Coached:
    """The application with a connected coach and two accounts, the owner's athlete the
    reference cyclist."""

    app: FastAPI
    engine: Engine
    owner: TestClient
    second: TestClient
    owner_id: uuid.UUID
    second_id: uuid.UUID

    def unbind(self) -> None:
        with Session(self.engine) as session, session.begin():
            session.execute(update(Account).where(Account.name == SECOND).values(athlete_id=None))


@pytest.fixture
def two(
    migrated_database: str,
    engine: Engine,
    athlete_id: uuid.UUID,
    clock: Clock,
    installed: Installed,
) -> Iterator[Coached]:
    app = create_app(
        make_settings(database_url=migrated_database, accounts=SECOND_ACCOUNT, **CONNECTED)
    )
    app.state.clock = clock
    app.state.methodologies = installed
    provide(app, [])
    second_id = second_athlete(engine, athlete_id)
    owner, second = logged_in(app), logged_in(app, second=True)
    yield Coached(app, engine, owner, second, athlete_id, second_id)
    join_turns(app)
    app.state.engine.dispose()


def generate_the_week(two: Coached) -> None:
    made = two.owner.post(GENERATE, json={"week_start": MONDAY.isoformat()})
    assert made.status_code == 200, made.text


def drafts_of_every_kind(two: Coached, drafting: Drafting) -> list[tuple[uuid.UUID, str, Any]]:
    """The owner's conversations, each with a draft of a kind: its id, the address that uses
    the draft, and the body it takes."""
    generate_the_week(two)
    options = two.owner.get("/api/v1/commands/options", params={"week_start": MONDAY.isoformat()})
    ride = next(one for one in options.json()["sessions"] if "skip_session" in one["takes"])
    change = {
        "week_start": MONDAY.isoformat(),
        "why": "Rest instead, as the athlete asked.",
        "commands": [{"type": "skip_session", "session": ride["id"]}],
    }
    found: list[tuple[uuid.UUID, str, Any]] = []
    for name, arguments, kind, action, body in (
        (PROPOSE_BRIEF.name, A_BRIEF, "drafts", "generate", {"replace": True}),
        (PROPOSE_SESSIONS.name, A_DRAFT, "sessions-drafts", "use", None),
        (PROPOSE_CHANGES.name, change, "changes-drafts", "use", None),
    ):
        conversation = drafting.conversation()
        (row,) = drafting.turn(conversation, [(name, arguments, None)])
        found.append((conversation, f"{CONVERSATIONS}/{conversation}/{kind}/{row}/{action}", body))
    return found


@pytest.mark.parametrize("bound", [True, False], ids=["with an athlete", "with none"])
def test_another_athletes_conversations_and_drafts_are_not_found_and_not_changed(
    two: Coached, drafting: Drafting, bound: bool
) -> None:
    made = drafts_of_every_kind(two, drafting)
    if not bound:
        two.unbind()
    before = every_row(two.engine)

    assert two.second.get(CONVERSATIONS).json() == {"conversations": []}
    for conversation, used_at, body in made:
        for answer in (
            two.second.get(f"{CONVERSATIONS}/{conversation}"),
            two.second.post(used_at, json=body),
            two.second.post(messages_url(conversation), json=a_body()),
            two.second.delete(f"{CONVERSATIONS}/{conversation}"),
        ):
            assert (answer.status_code, answer.json()) == (404, NOT_FOUND)

    assert every_row(two.engine) == before
    assert len(two.owner.get(CONVERSATIONS).json()["conversations"]) == len(made)


@pytest.mark.parametrize("kind", [0, 1, 2], ids=["a brief", "sessions", "a change"])
def test_the_owner_uses_a_draft_among_two(two: Coached, drafting: Drafting, kind: int) -> None:
    _, used_at, body = drafts_of_every_kind(two, drafting)[kind]

    used = two.owner.post(used_at, json=body)

    assert used.status_code == 200, used.text
    with Session(two.engine) as session:
        assert set(session.scalars(select(Plan.athlete_id))) == {two.owner_id}


def test_a_conversation_whose_turn_runs_tells_another_account_nothing(two: Coached) -> None:
    mine = a_conversation(two.engine, two.owner_id)
    assert turns_of(two.app).take(mine)

    deleted = two.second.delete(f"{CONVERSATIONS}/{mine}")
    sent = two.second.post(messages_url(mine), json=a_body())

    assert (deleted.status_code, deleted.json()) == (404, NOT_FOUND)
    assert (sent.status_code, sent.json()) == (404, NOT_FOUND)
    # The owner's turn still holds it.
    assert turns_of(two.app).taken(mine)
    assert two.owner.delete(f"{CONVERSATIONS}/{mine}").status_code == 409
    turns_of(two.app).release(mine)


def test_each_account_talks_in_its_own_conversations_under_its_own_ceiling(two: Coached) -> None:
    two.app.state.settings.coach_turns_per_day = 1
    standin = provide(two.app, [[TextPiece("Easy."), end()], [TextPiece("Also easy."), end()]])

    for client in (two.owner, two.second):
        started = client.post(CONVERSATIONS)
        assert started.status_code == 200, started.text
        assert client.get(COACH).json()["turns_today"] == 0
        for last in ("done", "error"):
            answer = client.post(messages_url(started.json()["id"]), json=a_body())
            assert events_of(blocks_of(answer.text))[-1][0] == last
        assert client.get(COACH).json()["turns_today"] == 1
        (listed,) = client.get(CONVERSATIONS).json()["conversations"]
        assert listed["id"] == started.json()["id"]
    assert len(standin.calls) == 2


def test_a_message_cannot_point_at_another_athletes_workout(two: Coached) -> None:
    mine = a_conversation(two.engine, two.second_id)
    theirs = (
        ("planned_session", a_planned_session(two.engine, two.owner_id)),
        ("activity", an_activity(two.engine, two.owner_id)),
    )
    before = every_row(two.engine)

    for one in theirs:
        answer = two.second.post(messages_url(mine), json=pointing(one))
        assert (answer.status_code, answer.json()) == (404, {"detail": WORKOUT_GONE})

    assert every_row(two.engine) == before


def test_a_turn_is_sent_the_notes_of_the_methodology_its_own_athlete_chose(
    two: Coached, tmp_path: Path
) -> None:
    two.app.state.methodologies = load_installed(methodologies_with_notes(tmp_path))
    choose(two.engine, two.owner_id, "first")
    standin = provide(two.app, [[TextPiece("Easy."), end()], [TextPiece("Easy."), end()]])

    for client, athlete in ((two.owner, two.owner_id), (two.second, two.second_id)):
        conversation = a_conversation(two.engine, athlete)
        assert client.post(messages_url(conversation), json=a_body()).status_code == 200
        join_turns(two.app)

    assert [call.instructions for call in standin.calls] == [with_notes(FIRST_NOTES), PROMPT]


def test_an_account_with_no_athlete_gets_what_there_is_before_the_first_sync(
    two: Coached,
) -> None:
    two.unbind()

    status = two.second.get(COACH).json()
    assert (status["connected"], status["turns_today"]) == (True, 0)
    started = two.second.post(CONVERSATIONS)
    assert (started.status_code, started.json()) == (409, NO_ATHLETE)
