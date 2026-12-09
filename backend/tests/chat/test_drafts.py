"""The coach's drafts found in a conversation's stored messages (`app.chat.drafts`; step C3
of the coach), on made-up messages and results, with no database. Every brief, week and
reason here is made up."""

import json
import uuid
from datetime import UTC, date, datetime
from typing import Any

from app.chat.contract import Message, Text, ToolCall, ToolResult
from app.chat.drafts import drafts_of
from app.chat.sentences import ONE_BRIEF
from app.chat.store import StoredMessage
from app.chat.tools.propose_brief import (
    DraftBrief,
    DraftKey,
    DraftSession,
    DraftSportSum,
    DraftWeek,
    ProposeResult,
)
from app.planner.brief import KeyChoice, WeekBrief
from tests.chat.standin import MODEL

AT = datetime(2027, 1, 13, 15, 0, tzinfo=UTC)
WHY = "  Keep the long intervals and leave the rest to the method.  "
ARGUMENTS: dict[str, Any] = {
    "load": None,
    "split": None,
    "bricks": None,
    "days": None,
    "keys": [{"template": "bike_long_intervals", "level": 1}],
    "long": None,
    "why": WHY,
}
# The planner's brief of it, from the definition, and the reason trimmed.
BRIEF = WeekBrief(keys=(KeyChoice("bike_long_intervals", 1),))
TRIMMED = "Keep the long intervals and leave the rest to the method."

SESSION = DraftSession(
    day=date(2027, 1, 19),
    start="06:00",
    length_seconds=3600,
    title="Long intervals",
    sport="bike",
    environment="trainer",
    key=True,
    level=1,
    load=80.0,
    reason="One of the week's key sessions.",
    brick_kind=None,
    brick_leg=None,
    brick_legs=None,
)
BUILT = ProposeResult(
    week_start=date(2027, 1, 18),
    week_end=date(2027, 1, 24),
    brief=DraftBrief(
        why=TRIMMED,
        load=None,
        split=None,
        bricks=None,
        days=None,
        keys=[DraftKey(template="bike_long_intervals", name="Long intervals", level=1)],
        long=None,
    ),
    refused=None,
    in_the_way=None,
    replaces=False,
    edited=False,
    same_as_planned=False,
    week=DraftWeek(
        target_load=80.0,
        set_by="progression",
        load=80.0,
        planned_seconds=3600,
        by_sport=[DraftSportSum(sport="bike", planned_seconds=3600, load=80.0, share=1.0)],
        limited_by="The easy riding stops at the week's target load.",
        left_out=[],
        sessions=[SESSION],
    ),
).model_dump_json()
REFUSED = json.dumps(
    {
        **json.loads(BUILT),
        "refused": "The load asked is more than this week may carry",
        "replaces": None,
        "edited": None,
        "same_as_planned": None,
        "week": None,
    }
)


class Messages:
    """Stored messages made in order, each with an id and a number of its own."""

    def __init__(self) -> None:
        self.stored: list[StoredMessage] = []

    def add(self, message: Message) -> uuid.UUID:
        one = StoredMessage(
            id=uuid.uuid4(),
            seq=len(self.stored) + 1,
            message=message,
            usage=None,
            unsupported_numbers=None,
            client_id="made-up" if message.role == "user" else None,
            turn_end=None,
            turn_ended_at=None,
            created_at=AT,
        )
        self.stored.append(one)
        return one.id

    def athlete(self) -> uuid.UUID:
        return self.add(Message(role="user", parts=(Text("Draft next week's brief."),)))

    def calls(self, *calls: ToolCall) -> uuid.UUID:
        return self.add(
            Message(
                role="assistant",
                parts=(Text("Let me draft it."), *calls),
                stop_reason="tool_use",
                model=MODEL,
            )
        )

    def results(self, *results: ToolResult) -> uuid.UUID:
        return self.add(Message(role="tool", parts=results))

    def reply(self) -> uuid.UUID:
        return self.add(
            Message(role="assistant", parts=(Text("A reply."),), stop_reason="end", model=MODEL)
        )


def propose(call_id: str, arguments: dict[str, Any] = ARGUMENTS) -> ToolCall:
    return ToolCall(call_id, "propose_brief", arguments)


def built(call_id: str, content: str = BUILT, *, is_error: bool = False) -> ToolResult:
    return ToolResult(call_id, content, is_error=is_error)


def test_a_draft_is_found_with_its_row_its_turn_and_the_planners_brief() -> None:
    messages = Messages()
    turn = messages.athlete()
    messages.calls(propose("a"))
    row = messages.results(built("a"))
    messages.reply()

    (found,) = drafts_of(messages.stored)

    assert (found.id, found.turn) == (row, turn)
    assert (found.brief, found.why) == (BRIEF, TRIMMED)
    assert found.result == ProposeResult.model_validate_json(BUILT)
    assert found.arguments.why == WHY


def test_drafts_are_found_in_the_order_they_were_made_each_in_its_turn() -> None:
    messages = Messages()
    first_turn = messages.athlete()
    messages.calls(propose("a"))
    first = messages.results(built("a"))
    second_turn = messages.athlete()
    messages.calls(propose("a"))
    second = messages.results(built("a"))
    # The same turn goes on and drafts again in a later answer.
    messages.calls(propose("b"))
    third = messages.results(built("b"))

    assert [(one.id, one.turn) for one in drafts_of(messages.stored)] == [
        (first, first_turn),
        (second, second_turn),
        (third, second_turn),
    ]


def test_what_is_not_a_draft_is_left_out() -> None:
    messages = Messages()
    # Before any message of the athlete: no turn.
    messages.calls(propose("early"))
    messages.results(built("early"))
    messages.athlete()
    messages.calls(
        propose("refused"),
        propose("error"),
        ToolCall("other", "get_plan", {}),
        propose("extra", {**ARGUMENTS, "mood": "fine"}),
        propose("twice", {**ARGUMENTS, "long": [{"sport": "bike", "seconds": 3600}] * 2}),
        propose("nothing", {**ARGUMENTS, "keys": None}),
        propose("key-too-many"),
        propose("unreadable"),
    )
    messages.results(built("refused", REFUSED))
    messages.results(built("error", json.dumps({"error": ONE_BRIEF}), is_error=True))
    # A result of another tool, even one shaped as a draft's.
    messages.results(built("other"))
    messages.results(built("extra"))
    messages.results(built("twice"))
    messages.results(built("nothing"))
    messages.results(built("key-too-many", json.dumps({**json.loads(BUILT), "mood": "fine"})))
    messages.results(built("unreadable", json.dumps({"week_start": "2027-01-18"})))
    # A readable draft stored as an error.
    messages.calls(propose("as-error"))
    messages.results(built("as-error", is_error=True))
    # A result of a call of an earlier answer.
    messages.calls(ToolCall("later", "get_plan", {}))
    messages.results(built("as-error"))

    assert drafts_of(messages.stored) == ()


def test_a_row_holds_one_draft_at_most() -> None:
    messages = Messages()
    messages.athlete()
    messages.calls(propose("a"), propose("b"))
    row = messages.results(built("a"), built("b"))

    assert [one.id for one in drafts_of(messages.stored)] == [row]
