"""Made-up conversations, stored as the loop stores them, and the moments it asks a provider.

`build` turns a list of `TurnShape` into the stored messages of one conversation
and its request points: each time the loop would ask the provider, how many
messages were stored then and which turn was going on. Every text, id and block
here is made up.
"""

import json
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from typing import Literal

from app.chat.contract import JSON, Message, StopReason, Text, ToolCall, ToolResult, Usage
from app.chat.store import StoredMessage, TurnEnd

MODEL = "claude-opus-5-5"
FALLBACK_MODEL = "claude-made-up-fallback"
STARTED_ON = date(2027, 2, 3)
USAGE = Usage(input_tokens=10, output_tokens=5, cache_read_tokens=0, cache_write_tokens=0)

# How a turn ends, as the loop stores each:
# - end: the provider ended with text;
# - max_tokens, refused: a text-only answer (perhaps empty) with that stop reason;
# - stopped, time: a stopped message with the text so far, perhaps none; a stop
#   between two tool calls gives the calls left error results;
# - rounds: the turn reached its bound of tool rounds after its last results;
# - closed: the host cut the turn after part of a round's results, and the next
#   athlete message closed it, giving the missing calls error results;
# - failed: the provider failed before anything was stored, and the next
#   athlete message closed the turn (two athlete messages in a row).
Ending = Literal["end", "max_tokens", "refused", "stopped", "time", "rounds", "closed", "failed"]


@dataclass(frozen=True)
class TurnShape:
    ending: Ending
    rounds: int  # tool rounds before the ending
    calls: int  # calls in each round
    text: bool  # whether the answers write text
    fallback: bool  # whether the answers were given by the fallback


@dataclass(frozen=True)
class Point:
    """The loop asks the provider when `count` messages are stored, during turn `turn`."""

    count: int
    turn: int


@dataclass(frozen=True)
class Built:
    messages: tuple[StoredMessage, ...]
    points: tuple[Point, ...]
    user_seqs: tuple[int, ...]  # the number of each turn's user message
    refused: frozenset[int]  # the turns that ended refused


def thinking(name: str) -> dict[str, JSON]:
    return {"type": "thinking", "thinking": "", "signature": f"made-up-signature-{name}"}


def fallback_block() -> dict[str, JSON]:
    return {
        "type": "fallback",
        "from": {"model": MODEL},
        "to": {"model": FALLBACK_MODEL},
        "trigger": {"type": "refusal", "category": None},
    }


def tool_use(call: ToolCall) -> dict[str, JSON]:
    return {"type": "tool_use", "id": call.id, "name": call.name, "input": call.arguments}


class _Builder:
    def __init__(self) -> None:
        self.messages: list[StoredMessage] = []
        self.points: list[Point] = []
        self.user_seqs: list[int] = []
        self.refused: set[int] = set()
        self.turn = -1
        self.calls_made = 0

    def add(self, message: Message, **values: object) -> None:
        seq = len(self.messages) + 1
        self.messages.append(
            StoredMessage(
                id=uuid.uuid7(),
                seq=seq,
                message=message,
                usage=values.get("usage"),  # type: ignore[arg-type]
                unsupported_numbers=None,
                client_id=values.get("client_id"),  # type: ignore[arg-type]
                turn_end=values.get("turn_end"),  # type: ignore[arg-type]
                turn_ended_at=None,
                created_at=datetime(2027, 2, 3, 18, 0, tzinfo=UTC),
            )
        )

    def end_turn(self, end: TurnEnd) -> None:
        index = self.user_seqs[self.turn] - 1
        stored = self.messages[index]
        self.messages[index] = replace(stored, turn_end=end, turn_ended_at=stored.created_at)
        if end == "refused":
            self.refused.add(self.turn)

    def ask(self) -> None:
        self.points.append(Point(count=len(self.messages), turn=self.turn))

    def user(self, text: str) -> None:
        self.turn += 1
        self.add(
            Message(role="user", parts=(Text(text),)),
            client_id=f"client-{self.turn}",
        )
        self.user_seqs.append(len(self.messages))

    def answer(
        self, stop: StopReason, *, text: str | None, calls: int, fallback: bool
    ) -> tuple[ToolCall, ...]:
        """An assistant message with its native blocks, as the adapter would give it."""
        made = []
        for _ in range(calls):
            self.calls_made += 1
            made.append(
                ToolCall(
                    id=f"toolu_made_up_{self.calls_made}",
                    name="get_week",
                    arguments={"day": f"2027-02-{1 + self.calls_made % 28:02d}"},
                )
            )
        found = tuple(made)
        parts: list[Text | ToolCall] = []
        if text is not None:
            parts.append(Text(text))
        parts.extend(found)
        native: list[JSON] = []
        if fallback:
            # What the refusing model wrote, then the switch, then the answer.
            native.extend([thinking(f"{self.calls_made}-before"), fallback_block()])
        native.append(thinking(str(self.calls_made)))
        if text is not None:
            native.append({"type": "text", "text": text})
        native.extend(tool_use(call) for call in found)
        self.add(
            Message(
                role="assistant",
                parts=tuple(parts),
                stop_reason=stop,
                native=native,
                model=FALLBACK_MODEL if fallback else MODEL,
            ),
            usage=USAGE,
        )
        return found

    def text_only(self, stop: StopReason, text: str | None) -> None:
        parts = () if text is None else (Text(text),)
        self.add(
            Message(role="assistant", parts=parts, stop_reason=stop, model=MODEL),
            usage=None if stop == "stopped" else USAGE,
        )

    def result(self, call: ToolCall, *, error: bool = False) -> None:
        content = (
            json.dumps({"error": "The turn ended before this tool ran"})
            if error
            else json.dumps({"day": call.arguments["day"], "load": 42})
        )
        self.add(
            Message(
                role="tool",
                parts=(ToolResult(call_id=call.id, content=content, is_error=error),),
            )
        )


def build(shapes: list[TurnShape]) -> Built:
    builder = _Builder()
    pending_close: tuple[ToolCall, ...] | None = None
    for number, shape in enumerate(shapes):
        if pending_close is not None:
            # The next athlete message closes the turn left unfinished.
            for call in pending_close:
                builder.result(call, error=True)
            builder.end_turn("closed")
            pending_close = None
        builder.user(f"A made-up question number {number}.")
        text = f"A made-up answer to {number}." if shape.text else None
        if shape.ending == "failed":
            builder.ask()
            pending_close = ()
            continue
        for _ in range(shape.rounds):
            builder.ask()
            calls = builder.answer(
                "tool_use", text=text, calls=shape.calls, fallback=shape.fallback
            )
            for call in calls:
                builder.result(call)
        if shape.ending == "rounds":
            builder.end_turn("rounds")
            continue
        builder.ask()
        if shape.ending == "end":
            builder.answer("end", text=text or "Made up.", calls=0, fallback=shape.fallback)
            builder.end_turn("end")
        elif shape.ending in ("max_tokens", "refused"):
            builder.text_only(shape.ending, text)
            builder.end_turn(shape.ending)
        elif shape.ending in ("stopped", "time"):
            if shape.calls > 1:
                # Stopped between two calls of a round: the rest get error results.
                calls = builder.answer(
                    "tool_use", text=text, calls=shape.calls, fallback=shape.fallback
                )
                builder.result(calls[0])
                for call in calls[1:]:
                    builder.result(call, error=True)
            elif text is not None:
                builder.text_only("stopped", text)
            builder.end_turn(shape.ending)
        else:  # closed: cut after part of a round's results
            calls = builder.answer(
                "tool_use", text=text, calls=shape.calls, fallback=shape.fallback
            )
            builder.result(calls[0])
            pending_close = calls[1:]
    if pending_close is not None:
        for call in pending_close:
            builder.result(call, error=True)
        builder.end_turn("closed")
    return Built(
        messages=tuple(builder.messages),
        points=tuple(builder.points),
        user_seqs=tuple(builder.user_seqs),
        refused=frozenset(builder.refused),
    )


def as_it_stood(built: Built, point: Point) -> tuple[StoredMessage, ...]:
    """The stored messages when the loop asked at `point`: its turn not yet ended."""
    stood = list(built.messages[: point.count])
    index = built.user_seqs[point.turn] - 1
    stored = stood[index]
    stood[index] = replace(stored, turn_end=None, turn_ended_at=None)
    return tuple(stood)
