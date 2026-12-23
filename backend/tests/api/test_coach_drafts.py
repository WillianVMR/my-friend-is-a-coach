"""The coach's drafts of a week's brief in its conversation, and the route that generates a
week from one (spec 15, 16; step C3 of the coach).

The conversations are written with the chat store, as the coach's other route tests
write them, and each draft's result is the tool's own, run as the loop runs it on the
reference cyclist of the plan's route tests: noon on Wednesday 13 January 2027 in São
Paulo, when Generate makes the week of Monday the 18th. No model is asked. Every
athlete, conversation, brief and reason is made up.
"""

import json
import re
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, event, select, update
from sqlalchemy.orm import Session

from app.api.coach import NEWER_DRAFT, NO_SUCH_CONVERSATION, NO_SUCH_DRAFT
from app.chat import store
from app.chat.contract import Message, Text, ToolCall, ToolResult, Usage
from app.chat.drafts import drafts_of
from app.chat.sentences import ONE_BRIEF, STOPPED
from app.chat.tool import ToolContext, ToolRefusal
from app.chat.tools.propose_brief import PROPOSE_BRIEF
from app.db.models import AvailabilityWindow, Plan, PlanningSetting, Threshold
from app.main import create_app
from app.methodology.loader import Installed
from app.planner.brief import SENTENCES as BRIEF_SENTENCES
from app.planner.brief import KeyChoice, WeekBrief
from app.planner.ready import MISSING
from app.planner.store import ALREADY_BEGUN, ALREADY_PLANNED, HOLDS_LOCKED, NOT_THE_WEEK
from app.planner.stored import brief_filled, brief_planned
from app.planner.week import SENTENCES as WEEK_SENTENCES
from tests.api.coach_made_up import a_conversation
from tests.api.test_plan import (
    MONDAY,
    MONDAY_NOW,
    NEXT_MONDAY,
    NOW,
    Clock,
    a_ready_athlete,
    synced,
    weeks_of,
)
from tests.api.test_week_marks import one_of, preview_and_apply
from tests.chat.standin import MODEL
from tests.chat.tools.test_propose_brief import above_the_most, as_route_brief, as_the_tool
from tests.chat.tools.world import every_row
from tests.conftest import TEST_PASSWORD, make_settings
from tests.planner import reference
from tests.planner.test_store import lock_one
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

CONVERSATIONS = "/api/v1/coach/conversations"
GENERATE = "/api/v1/plan/generate"
LABEL = PROPOSE_BRIEF.label

# Made-up reasons, in plain words.
WHY = "A lighter week before a made-up trip, with the long intervals kept."
OTHER_WHY = "Shorter efforts this time, as the athlete asked."
# Every part left to the methodology.
NOTHING: dict[str, Any] = {
    "load": None,
    "split": None,
    "bricks": None,
    "days": None,
    "keys": None,
    "long": None,
}
# A draft the week of the 18th takes: one key session at its second level.
A_DRAFT: dict[str, Any] = {
    **NOTHING,
    "keys": [{"template": "bike_long_intervals", "level": 1}],
    "why": WHY,
}
# The planner's brief of it, from the definition: the key session asked, nothing else.
A_BRIEF = WeekBrief(keys=(KeyChoice("bike_long_intervals", 1),))
# Another the same week takes: the short intervals at their first level.
OTHER_DRAFT: dict[str, Any] = {
    **NOTHING,
    "keys": [{"template": "bike_short_intervals", "level": 0}],
    "why": OTHER_WHY,
}
# One the engine refuses: a split of two sports for a plan of the bike alone. (A load far
# above what the week may carry was refused until step C4 of the coach, which takes it as
# asked, with the ramp rule's warning.)
REFUSED_DRAFT: dict[str, Any] = {
    **NOTHING,
    "split": [{"sport": "bike", "percent": 50}, {"sport": "run", "percent": 50}],
    "why": WHY,
}
# One that asks the bike on Tuesday, which its window allows.
TUESDAY_DRAFT: dict[str, Any] = {
    **NOTHING,
    "days": [{"day": "tue", "sports": ["bike"]}],
    "why": WHY,
}

# Tuesday the 19th, 12:00 in São Paulo: Generate makes the week of the 25th.
TUESDAY_NOW = datetime(2027, 1, 19, 15, 0, tzinfo=UTC)


# --- the application and the rows ---------------------------------------------------------


@pytest.fixture
def clock() -> Clock:
    return Clock(NOW)


@pytest.fixture
def installed() -> Installed:
    return Installed([reference.polarized()])


@pytest.fixture
def anonymous(migrated_database: str, clock: Clock, installed: Installed) -> Iterator[TestClient]:
    """The application on the test database, with nobody logged in, the Polarized file and
    no coach connected."""
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = clock
    app.state.methodologies = installed
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    # The first request brings the accounts into their table (spec 5.6), so that a test
    # that counts what a route writes does not count them.
    assert anonymous.get(CONVERSATIONS).is_success
    return anonymous


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_ready_athlete(session).id


def ran(
    engine: Engine,
    installed: Installed,
    athlete_id: uuid.UUID,
    arguments: dict[str, Any],
    now: datetime,
) -> ToolResult:
    """The tool's result as the loop stores it: its arguments validated strictly from JSON,
    a session of its own closed without a commit, a refusal an error."""
    validated = PROPOSE_BRIEF.arguments.model_validate_json(json.dumps(arguments), strict=True)
    try:
        with Session(engine) as session:
            context = ToolContext(
                session=session,
                athlete_id=athlete_id,
                now=now,
                methodologies=installed,
                threshold_tests=shipped_threshold_tests(),
            )
            content = PROPOSE_BRIEF.run(context, validated).model_dump_json()
    except ToolRefusal as refused:
        return ToolResult("unset", json.dumps({"error": refused.sentence}), is_error=True)
    return ToolResult("unset", content, is_error=False)


@dataclass(frozen=True)
class Turn:
    user: uuid.UUID
    asked: uuid.UUID
    # The rows that hold the results, in the order of the calls.
    results: tuple[uuid.UUID, ...]
    reply: uuid.UUID | None


def a_turn(
    engine: Engine,
    conversation_id: uuid.UUID,
    calls: Sequence[tuple[dict[str, Any], ToolResult]],
    *,
    reply: str | None = "A made-up reply.",
    end: store.TurnEnd = "end",
    now: datetime = NOW,
) -> Turn:
    """Store a turn as the loop stores one: the athlete's message, one answer of the coach
    that calls `propose_brief` with each of `calls`' arguments, each result in a row of
    its own, then the reply when there is one, and the turn's end."""
    with Session(engine) as session, session.begin():
        user = store.append_message(
            session,
            conversation_id,
            Message(role="user", parts=(Text("Draft next week's brief."),)),
            now=now,
            client_id=str(uuid.uuid4()),
        )
        store.name_conversation(session, conversation_id, "Draft next week's brief.")
        ids = [f"call-{place}" for place in range(len(calls))]
        asked = store.append_message(
            session,
            conversation_id,
            Message(
                role="assistant",
                parts=(
                    Text("Let me draft it."),
                    *(
                        ToolCall(one, PROPOSE_BRIEF.name, arguments)
                        for one, (arguments, _) in zip(ids, calls, strict=True)
                    ),
                ),
                stop_reason="tool_use",
                model=MODEL,
            ),
            now=now,
            usage=USAGE,
        )
        results = [
            store.append_message(
                session,
                conversation_id,
                Message(
                    role="tool",
                    parts=(ToolResult(one, result.content, is_error=result.is_error),),
                ),
                now=now,
            ).id
            for one, (_, result) in zip(ids, calls, strict=True)
        ]
        replied = None
        if reply is not None:
            replied = store.append_message(
                session,
                conversation_id,
                Message(role="assistant", parts=(Text(reply),), stop_reason="end", model=MODEL),
                now=now,
                usage=USAGE,
                unsupported_numbers=[],
            ).id
        store.end_turn(session, user.id, end, now=now)
    return Turn(user=user.id, asked=asked.id, results=tuple(results), reply=replied)


USAGE = Usage(input_tokens=10, output_tokens=5, cache_read_tokens=0, cache_write_tokens=0)


@dataclass
class Drafting:
    """What drafting needs: the engine, the installed files, the athlete and the clock."""

    engine: Engine
    installed: Installed
    athlete_id: uuid.UUID
    clock: Clock

    def conversation(self) -> uuid.UUID:
        return a_conversation(self.engine, self.athlete_id, started_at=self.clock.now)

    def result(self, arguments: dict[str, Any]) -> ToolResult:
        return ran(self.engine, self.installed, self.athlete_id, arguments, self.clock.now)

    def turn(self, conversation_id: uuid.UUID, *drafts: dict[str, Any], **kwargs: Any) -> Turn:
        """A turn that drafts each of `drafts` in one answer, each result the tool's own."""
        return a_turn(
            self.engine,
            conversation_id,
            [(one, self.result(one)) for one in drafts],
            now=self.clock.now,
            **kwargs,
        )

    def draft(self, conversation_id: uuid.UUID, arguments: dict[str, Any]) -> uuid.UUID:
        """A turn with one draft; the draft's id."""
        (result,) = self.turn(conversation_id, arguments).results
        return result


@pytest.fixture
def drafting(engine: Engine, installed: Installed, athlete_id: uuid.UUID, clock: Clock) -> Drafting:
    return Drafting(engine, installed, athlete_id, clock)


def shown(api: TestClient, conversation_id: uuid.UUID) -> dict[str, Any]:
    response = api.get(f"{CONVERSATIONS}/{conversation_id}")
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def drafts_shown(api: TestClient, conversation_id: uuid.UUID) -> list[dict[str, Any]]:
    """Every draft the conversation shows, in order."""
    return [one for message in shown(api, conversation_id)["messages"] for one in message["drafts"]]


def standings(api: TestClient, conversation_id: uuid.UUID) -> list[tuple[str, bool, bool]]:
    return [
        (one["standing"], one["planned"], one["edited"])
        for one in drafts_shown(api, conversation_id)
    ]


def generate_url(conversation_id: uuid.UUID, draft_id: uuid.UUID) -> str:
    return f"{CONVERSATIONS}/{conversation_id}/drafts/{draft_id}/generate"


def from_the_card(
    api: TestClient, conversation_id: uuid.UUID, draft_id: uuid.UUID, **body: Any
) -> Any:
    return api.post(generate_url(conversation_id, draft_id), json=body)


def refused(response: Any) -> tuple[int, str]:
    return response.status_code, response.json()["detail"]


def newest_copy(engine: Engine, monday: date = MONDAY) -> dict[str, Any]:
    """The copy of the inputs of the newest plan of the week."""
    with Session(engine) as session:
        plan = session.scalars(
            select(Plan)
            .where(Plan.week_start == monday)
            .order_by(Plan.made_at.desc(), Plan.id.desc())
            .limit(1)
        ).one()
        copy: dict[str, Any] = plan.parameters
        return copy


def stored_week(api: TestClient, monday: date = MONDAY) -> dict[str, Any]:
    """The week generated, as GET /plan/weeks answers it."""
    (week,) = weeks_of(api, monday.isoformat(), (monday + timedelta(days=6)).isoformat())
    return week


def plan_count(engine: Engine) -> int:
    return len(every_row(engine)["plan"])


# --- what a conversation shows ------------------------------------------------------------


def test_a_draft_is_offered_on_the_last_reply_of_its_turn_with_the_tools_own_brief_and_week(
    api: TestClient, drafting: Drafting
) -> None:
    conversation = drafting.conversation()
    turn = drafting.turn(conversation, A_DRAFT)
    (result_id,) = turn.results
    stored = json.loads(drafting.result(A_DRAFT).content)

    messages = shown(api, conversation)["messages"]

    assert [(one["role"], one["tools"]) for one in messages] == [
        ("athlete", []),
        ("coach", [LABEL]),
        ("coach", []),
    ]
    athlete, asked, reply = messages
    assert (athlete["drafts"], asked["drafts"]) == ([], [])
    assert asked["id"] == str(turn.asked)
    assert reply["id"] == str(turn.reply)
    assert reply["drafts"] == [
        {
            # Ours, the row of the result; no id of the provider.
            "id": str(result_id),
            "week_start": "2027-01-18",
            "week_end": "2027-01-24",
            "brief": stored["brief"],
            "week": stored["week"],
            # Nothing is planned on the 18th: Generate would store it.
            "standing": "offered",
            "planned": False,
            "edited": False,
        }
    ]
    assert reply["drafts"][0]["brief"]["why"] == WHY
    assert "call-0" not in json.dumps(messages)


def test_a_draft_in_a_turn_stopped_at_the_rounds_is_shown_and_offered(
    api: TestClient, drafting: Drafting
) -> None:
    conversation = drafting.conversation()
    turn = drafting.turn(conversation, A_DRAFT, reply=None, end="rounds")

    athlete, asked = shown(api, conversation)["messages"]

    assert athlete["ended"] == {"end": "rounds", "sentence": STOPPED["rounds"]}
    # The turn's only coach message is the one that called the tool.
    assert asked["id"] == str(turn.asked)
    assert [(one["id"], one["standing"]) for one in asked["drafts"]] == [
        (str(turn.results[0]), "offered")
    ]


def test_a_newer_draft_replaces_an_older_one_and_a_refused_try_or_an_error_does_not(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    first = drafting.draft(conversation, A_DRAFT)
    # A brief the engine refuses is a result with no week; a second draft in the same
    # answer is answered with the loop's sentence, an error.
    refused_try = drafting.result(REFUSED_DRAFT)
    assert json.loads(refused_try.content)["week"] is None
    one_brief = ToolResult("unset", json.dumps({"error": ONE_BRIEF}), is_error=True)
    a_turn(engine, conversation, [(REFUSED_DRAFT, refused_try), (OTHER_DRAFT, one_brief)])
    # A draft that sets nothing is refused by the tool, an error.
    drafting.turn(conversation, {**NOTHING, "why": WHY})

    assert [one["id"] for one in drafts_shown(api, conversation)] == [str(first)]
    assert standings(api, conversation) == [("offered", False, False)]

    second = drafting.draft(conversation, OTHER_DRAFT)

    assert [(one["id"], one["standing"]) for one in drafts_shown(api, conversation)] == [
        (str(first), "replaced"),
        (str(second), "offered"),
    ]


def test_two_conversations_each_offer_their_own_draft_of_the_same_week(
    api: TestClient, drafting: Drafting
) -> None:
    one = drafting.conversation()
    other = drafting.conversation()
    first = drafting.draft(one, A_DRAFT)
    second = drafting.draft(other, OTHER_DRAFT)

    assert [(x["id"], x["standing"]) for x in drafts_shown(api, one)] == [(str(first), "offered")]
    assert [(x["id"], x["standing"]) for x in drafts_shown(api, other)] == [
        (str(second), "offered")
    ]


def test_a_draft_whose_week_generate_no_longer_makes_is_past_and_the_route_refuses_it(
    api: TestClient, drafting: Drafting, engine: Engine, clock: Clock
) -> None:
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, A_DRAFT)
    clock.now = TUESDAY_NOW
    before = every_row(engine)

    assert standings(api, conversation) == [("past", False, False)]
    assert refused(from_the_card(api, conversation, draft)) == (
        409,
        NOT_THE_WEEK.removesuffix("."),
    )
    assert every_row(engine) == before


def test_an_offered_draft_says_whether_its_week_is_planned_and_changed_by_hand(
    api: TestClient, drafting: Drafting
) -> None:
    # The week as the methodology fills it, generated from Planning.
    assert api.post(GENERATE, json={"week_start": MONDAY.isoformat()}).status_code == 200
    conversation = drafting.conversation()
    drafting.draft(conversation, A_DRAFT)

    assert standings(api, conversation) == [("offered", True, False)]

    first = stored_week(api)["sessions"][0]["id"]
    preview_and_apply(api, [one_of("skip_session", uuid.UUID(first))])

    assert standings(api, conversation) == [("offered", True, True)]


def test_a_stored_draft_the_models_cannot_read_is_no_draft_and_breaks_nothing(
    api: TestClient, drafting: Drafting
) -> None:
    good = drafting.result(A_DRAFT)
    content = json.loads(good.content)
    unreadable: list[tuple[dict[str, Any], ToolResult]] = [
        # A result with a field the model does not have.
        (A_DRAFT, ToolResult("x", json.dumps({**content, "mood": "fine"}), is_error=False)),
        # A result missing one.
        (
            A_DRAFT,
            ToolResult(
                "x", json.dumps({k: v for k, v in content.items() if k != "brief"}), is_error=False
            ),
        ),
        # Arguments with a field the model does not have, or of another kind.
        ({**A_DRAFT, "mood": "fine"}, good),
        ({**A_DRAFT, "load": "high"}, good),
        # Arguments the shaping of a draft refuses: a sport named twice.
        (
            {
                **A_DRAFT,
                "long": [{"sport": "bike", "seconds": 7200}, {"sport": "bike", "seconds": 9000}],
            },
            good,
        ),
        # A readable result stored as an error.
        (A_DRAFT, ToolResult("x", good.content, is_error=True)),
    ]
    conversation = drafting.conversation()
    rows = [
        a_turn(drafting.engine, conversation, [one], now=drafting.clock.now).results[0]
        for one in unreadable
    ]

    assert drafts_shown(api, conversation) == []
    for row in rows:
        assert refused(from_the_card(api, conversation, row)) == (404, NO_SUCH_DRAFT)
    # A readable draft after them is shown and offered.
    readable = drafting.draft(conversation, A_DRAFT)
    assert [(one["id"], one["standing"]) for one in drafts_shown(api, conversation)] == [
        (str(readable), "offered")
    ]


def test_a_conversation_without_drafts_answers_as_before_and_reads_nothing_of_the_plan(
    api: TestClient, drafting: Drafting
) -> None:
    conversation = drafting.conversation()
    # A refused try and an error: no draft.
    drafting.turn(conversation, REFUSED_DRAFT)
    drafting.turn(conversation, {**NOTHING, "why": WHY})

    with Statements(api) as said:
        messages = shown(api, conversation)["messages"]

    assert all(one["drafts"] == [] for one in messages)
    assert said
    assert [one for one in said if PLAN_TABLES.search(one)] == []


def test_a_conversation_reads_each_drafted_weeks_plan_once_whatever_its_drafts(
    api: TestClient, drafting: Drafting
) -> None:
    conversation = drafting.conversation()
    drafting.draft(conversation, A_DRAFT)

    with Statements(api) as one_draft:
        shown(api, conversation)

    drafting.draft(conversation, OTHER_DRAFT)
    drafting.draft(conversation, A_DRAFT)

    with Statements(api) as three_drafts:
        shown(api, conversation)

    read = [one for one in one_draft if PLAN_TABLES.search(one)]
    # The newest plan of the week drafted, and the Mondays planned, for the week
    # Generate makes now; no week is planned, so nothing else.
    assert len(read) == 2
    assert len([one for one in three_drafts if PLAN_TABLES.search(one)]) == 2


# A statement that reads a table of the plans.
PLAN_TABLES = re.compile(
    r"\b(from|join)\s+(plan|plan_week|plan_phase|planned_session|plan_change)\b"
)


class Statements:
    """The SQL statements the application sends inside a `with`, lowercased."""

    def __init__(self, api: TestClient) -> None:
        self.engine = api.app.state.engine  # type: ignore[attr-defined]
        self.said: list[str] = []

    def _heard(self, *args: Any) -> None:
        self.said.append(str(args[2]).lower())

    def __enter__(self) -> list[str]:
        event.listen(self.engine, "before_cursor_execute", self._heard)
        return self.said

    def __exit__(self, *_: object) -> None:
        event.remove(self.engine, "before_cursor_execute", self._heard)


# --- generating from a draft ----------------------------------------------------------------


def test_the_route_generates_exactly_the_stored_brief_filled_by_the_coach(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, A_DRAFT)
    stored = json.loads(drafting.result(A_DRAFT).content)

    response = from_the_card(api, conversation, draft, replace=False)

    assert response.status_code == 200, response.text
    assert response.json() == api.get("/api/v1/plan").json()
    copy = newest_copy(engine)
    assert brief_planned(copy) == A_BRIEF
    assert brief_filled(copy) == ("coach", WHY)
    # The History says who wrote the plan's brief and why (step 8 of stage 4).
    history = api.get("/api/v1/changes", params={"week_start": MONDAY.isoformat()})
    assert history.status_code == 200, history.text
    (plan,) = history.json()["plans"]
    assert (plan["brief_by"], plan["brief_why"]) == ("coach", WHY)
    # The week stored is the week the card showed, session by session.
    assert as_the_tool(stored_week(api)) == {"brief": stored["brief"], "week": stored["week"]}
    assert standings(api, conversation) == [("generated", False, False)]


def test_a_draft_above_the_most_is_generated_with_the_ramps_warning_shown_and_stored(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    # Since step C4 of the coach (contract section 7, closing R240) a draft's load above
    # the most is taken as asked, as the athlete's own brief; once it was refused.
    load = above_the_most(engine, drafting.installed, drafting.athlete_id)
    arguments = {**A_DRAFT, "keys": None, "load": load}
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, arguments)
    stored = json.loads(drafting.result(arguments).content)
    (warning,) = stored["week"]["warnings"]
    # The card's week is the tool's, its warning with it.
    assert drafts_shown(api, conversation)[0]["week"] == stored["week"]

    response = from_the_card(api, conversation, draft)

    assert response.status_code == 200, response.text
    assert newest_copy(engine)["load_as_typed"] is True
    week = stored_week(api)
    assert [(one["invariant"], one["case"], one["sentence"]) for one in week["warnings"]] == [
        ("W-RAMP", "above_max", warning["sentence"])
    ]
    assert as_the_tool(week) == {"brief": stored["brief"], "week": stored["week"]}
    assert standings(api, conversation) == [("generated", False, False)]


def test_the_route_sent_twice_stores_one_plan_and_answers_the_same(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, A_DRAFT)

    first = from_the_card(api, conversation, draft)
    rows = every_row(engine)
    again = from_the_card(api, conversation, draft)

    assert (first.status_code, again.status_code) == (200, 200)
    assert again.json() == first.json()
    assert every_row(engine) == rows
    assert plan_count(engine) == 1


def test_a_draft_equal_to_a_brief_the_athlete_generated_is_generated_and_stays_theirs(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    own = {**as_route_brief(A_DRAFT), "why": "My own made-up reason."}
    assert (
        api.post(GENERATE, json={"week_start": MONDAY.isoformat(), "brief": own}).status_code == 200
    )
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, A_DRAFT)
    rows = every_row(engine)

    assert standings(api, conversation) == [("generated", False, False)]
    response = from_the_card(api, conversation, draft)

    assert response.status_code == 200
    assert every_row(engine) == rows
    assert brief_filled(newest_copy(engine)) == ("athlete", "My own made-up reason.")


@pytest.mark.parametrize("body", [{"replace": True, "brief": {"load": 300}}, {"why": "Mine."}])
def test_a_body_with_anything_but_replace_is_refused_by_its_shape(
    api: TestClient, drafting: Drafting, engine: Engine, body: dict[str, Any]
) -> None:
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, A_DRAFT)
    rows = every_row(engine)

    assert from_the_card(api, conversation, draft, **body).status_code == 422
    assert every_row(engine) == rows


def test_a_week_already_planned_is_replaced_only_when_asked(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    assert api.post(GENERATE, json={"week_start": MONDAY.isoformat()}).status_code == 200
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, A_DRAFT)
    rows = every_row(engine)

    assert refused(from_the_card(api, conversation, draft)) == (
        409,
        ALREADY_PLANNED.removesuffix("."),
    )
    assert every_row(engine) == rows

    assert from_the_card(api, conversation, draft, replace=True).status_code == 200
    assert plan_count(engine) == 2
    assert brief_filled(newest_copy(engine)) == ("coach", WHY)
    assert standings(api, conversation) == [("generated", False, False)]


def test_a_week_that_holds_a_locked_session_is_refused_whatever_replace_says(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    planned = api.post(GENERATE, json={"week_start": MONDAY.isoformat()})
    assert planned.status_code == 200
    with Session(engine) as session:
        plan_id = session.scalars(select(Plan.id)).one()
    lock_one(engine, plan_id)
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, A_DRAFT)
    rows = every_row(engine)

    for replace in (False, True):
        assert refused(from_the_card(api, conversation, draft, replace=replace)) == (
            409,
            HOLDS_LOCKED.removesuffix("."),
        )
    assert every_row(engine) == rows


def no_ftp(engine: Engine, athlete_id: uuid.UUID) -> None:
    with Session(engine) as session, session.begin():
        session.execute(
            delete(Threshold).where(Threshold.athlete_id == athlete_id, Threshold.kind == "ftp")
        )


def tuesday_for_the_swim_alone(engine: Engine, athlete_id: uuid.UUID) -> None:
    with Session(engine) as session, session.begin():
        session.execute(
            update(AvailabilityWindow)
            .where(AvailabilityWindow.athlete_id == athlete_id, AvailabilityWindow.weekday == "tue")
            .values(sports=["swim"])
        )


def an_hour_a_week(engine: Engine, athlete_id: uuid.UUID) -> None:
    with Session(engine) as session, session.begin():
        session.execute(
            update(PlanningSetting)
            .where(PlanningSetting.athlete_id == athlete_id)
            .values(weekly_minutes_max=60)
        )


@pytest.mark.parametrize(
    ("changed", "status", "sentence"),
    [
        # Something is missing now.
        (no_ftp, 409, MISSING["no_ftp"].removesuffix(".")),
        # The brief's check now refuses the day it asks.
        (tuesday_for_the_swim_alone, 422, BRIEF_SENTENCES["day_sport_not_allowed"]),
        # The week cannot be planned in an hour: what stood in the way follows.
        (an_hour_a_week, 409, WEEK_SENTENCES["no_week_passes"]),
    ],
)
def test_a_draft_refused_after_a_setting_changed_answers_generates_own_refusal(
    api: TestClient,
    drafting: Drafting,
    engine: Engine,
    athlete_id: uuid.UUID,
    changed: Any,
    status: int,
    sentence: str,
) -> None:
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, TUESDAY_DRAFT)
    changed(engine, athlete_id)
    rows = every_row(engine)

    answer = refused(from_the_card(api, conversation, draft, replace=True))
    generate = refused(
        api.post(
            GENERATE,
            json={
                "week_start": MONDAY.isoformat(),
                "replace": True,
                "brief": as_route_brief(TUESDAY_DRAFT),
            },
        )
    )

    assert answer == generate
    assert answer[0] == status
    assert answer[1].startswith(sentence)
    assert every_row(engine) == rows


def test_an_older_draft_is_refused_by_the_route(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    first = drafting.draft(conversation, A_DRAFT)
    drafting.draft(conversation, OTHER_DRAFT)
    rows = every_row(engine)

    assert refused(from_the_card(api, conversation, first)) == (409, NEWER_DRAFT)
    assert every_row(engine) == rows


def test_what_is_not_a_draft_of_the_conversation_is_not_found(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    other = drafting.conversation()
    turn = drafting.turn(conversation, A_DRAFT)
    (draft,) = turn.results
    rows = every_row(engine)

    # No such conversation, and one deleted.
    assert refused(from_the_card(api, uuid.uuid7(), draft)) == (404, NO_SUCH_CONVERSATION)
    # No such draft: an id no row has, the message that called the tool, another
    # conversation's.
    for not_one in (uuid.uuid7(), turn.asked, turn.user):
        assert refused(from_the_card(api, conversation, not_one)) == (404, NO_SUCH_DRAFT)
    assert refused(from_the_card(api, other, draft)) == (404, NO_SUCH_DRAFT)
    assert api.delete(f"{CONVERSATIONS}/{conversation}").status_code == 204
    rows = every_row(engine)
    assert refused(from_the_card(api, conversation, draft)) == (404, NO_SUCH_CONVERSATION)
    assert every_row(engine) == rows


def test_the_route_needs_a_login(anonymous: TestClient, drafting: Drafting) -> None:
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, A_DRAFT)

    assert from_the_card(anonymous, conversation, draft).status_code == 401


def test_the_route_generates_while_the_coach_is_not_connected(
    api: TestClient, drafting: Drafting
) -> None:
    assert api.get("/api/v1/coach").json()["connected"] is False
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, A_DRAFT)

    assert from_the_card(api, conversation, draft).status_code == 200


# --- on a Monday --------------------------------------------------------------------------


@pytest.fixture
def on_a_monday(engine: Engine, clock: Clock, athlete_id: uuid.UUID) -> uuid.UUID:
    """The ready athlete on Monday the 18th, synced that day, nothing planned."""
    clock.now = MONDAY_NOW
    with Session(engine) as session, session.begin():
        synced(session, athlete_id, MONDAY_NOW)
    return athlete_id


def test_on_a_monday_two_drafts_of_its_week_once_one_is_generated_the_other_meets_a_begun_week(
    api: TestClient, drafting: Drafting, engine: Engine, on_a_monday: uuid.UUID
) -> None:
    one = drafting.conversation()
    other = drafting.conversation()
    first = drafting.draft(one, A_DRAFT)
    second = drafting.draft(other, OTHER_DRAFT)
    # Generate makes this week on a Monday whose week is not planned.
    assert [x["week_start"] for x in drafts_shown(api, one) + drafts_shown(api, other)] == [
        "2027-01-18",
        "2027-01-18",
    ]
    assert standings(api, one) == standings(api, other) == [("offered", False, False)]

    assert from_the_card(api, one, first).status_code == 200
    rows = every_row(engine)

    assert standings(api, one) == [("generated", False, False)]
    # Generate now makes the week of the 25th.
    assert standings(api, other) == [("past", False, False)]
    assert refused(from_the_card(api, other, second, replace=True)) == (
        409,
        ALREADY_BEGUN.removesuffix("."),
    )
    assert every_row(engine) == rows

    # A draft made now is of the week of the 25th, and offered.
    third = drafting.draft(other, OTHER_DRAFT)
    assert [(x["id"], x["week_start"], x["standing"]) for x in drafts_shown(api, other)] == [
        (str(second), "2027-01-18", "replaced"),
        (str(third), NEXT_MONDAY.isoformat(), "offered"),
    ]


# --- the drafts found ---------------------------------------------------------------------


def test_drafts_are_found_with_their_turn_and_the_planners_brief(
    drafting: Drafting, engine: Engine, athlete_id: uuid.UUID
) -> None:
    conversation = drafting.conversation()
    first = drafting.turn(conversation, A_DRAFT)
    second = drafting.turn(conversation, REFUSED_DRAFT)
    third = drafting.turn(conversation, OTHER_DRAFT, reply=None, end="time")

    with Session(engine) as session:
        messages = store.read_conversation(session, athlete_id, conversation).messages
    found = drafts_of(messages)

    assert [(one.id, one.turn) for one in found] == [
        (first.results[0], first.user),
        (third.results[0], third.user),
    ]
    assert second.results[0] not in {one.id for one in found}
    assert (found[0].brief, found[0].why) == (A_BRIEF, WHY)
    assert found[1].brief == WeekBrief(keys=(KeyChoice("bike_short_intervals", 0),))


# --- in another language (decision D23; step 4 of the languages) ----------------------------------

FROM_THE_COACH = {
    # What stopped a week of the bike, by its case.
    "pt": {
        "target": "Mais pedal leve faria a semana passar da carga-alvo.",
        "hours": "Mais pedal leve faria a semana passar das suas horas semanais.",
        "windows": "Não cabe mais pedal leve nas suas janelas de disponibilidade.",
        "distribution": (
            "Mais pedal leve sairia das proporções da metodologia para o tempo em cada zona."
        ),
        "ramp": (
            "Mais pedal leve aumentaria o condicionamento mais rápido do que a metodologia permite."
        ),
    },
    "es": {
        "target": "Más pedaleo suave haría que la semana superara su carga objetivo.",
        "hours": "Más pedaleo suave haría que la semana superara tus horas semanales.",
        "windows": "No cabe más pedaleo suave en tus franjas de disponibilidad.",
        "distribution": (
            "Más pedaleo suave no respetaría las proporciones de la metodología para el tiempo en"
            " cada zona."
        ),
        "ramp": (
            "Más pedaleo suave aumentaría la condición física más rápido de lo que permite la"
            " metodología."
        ),
    },
}


@pytest.mark.parametrize("language", ["pt", "es"])
def test_a_draft_generated_in_another_language_is_stored_as_in_english(
    api: TestClient, drafting: Drafting, engine: Engine, athlete_id: uuid.UUID, language: str
) -> None:
    """The answers are worded; the plan and the draft are the rows an English request writes."""
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, A_DRAFT)
    api.headers["Accept-Language"] = language

    # Found again as it was stored, and generated.
    assert standings(api, conversation) == [("offered", False, False)]
    generated = from_the_card(api, conversation, draft)
    assert generated.status_code == 200, generated.text
    assert standings(api, conversation) == [("generated", False, False)]
    limited = stored_week(api)["limited_by"]
    assert limited["sentence"] == FROM_THE_COACH[language][limited["case"]]

    # The rows are those of the same request in English.
    rows = every_row(engine)
    del api.headers["Accept-Language"]
    assert from_the_card(api, conversation, draft).status_code == 200
    assert every_row(engine) == rows
    assert brief_filled(newest_copy(engine)) == ("coach", WHY)


@pytest.mark.parametrize(
    ("language", "said"),
    [
        ("pt", "Essa semana já está planejada. “Gerar de novo” substitui a semana"),
        ("es", "Esa semana ya está planificada. «Generar de nuevo» reemplaza la semana"),
    ],
)
def test_a_draft_of_a_planned_week_is_refused_in_the_language_asked_for(
    api: TestClient, drafting: Drafting, language: str, said: str
) -> None:
    assert api.post(GENERATE, json={"week_start": MONDAY.isoformat()}).status_code == 200
    conversation = drafting.conversation()
    draft = drafting.draft(conversation, A_DRAFT)
    api.headers["Accept-Language"] = language

    assert refused(from_the_card(api, conversation, draft)) == (409, said)
