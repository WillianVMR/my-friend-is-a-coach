"""What a provider is shown of a conversation (spec 15; step C1 of the coach).

A pure function of the stored messages and the day the conversation started on
the athlete's calendar, so the bytes sent for an old conversation never change:

- the messages in their order, except every message of a turn that ended
  `refused`: a refused exchange sent again would be refused again;
- an assistant message keeps the provider's own form (`native`) only when it
  ended with `end` or `tool_use`; any other is sent as its plain text and
  calls, and one that holds no part (an answer cut before it wrote anything)
  is left out;
- the results of one assistant message's calls, stored one message each so a
  cut loses none, are sent as one tool message;
- the first user message starts with one line that says the day the
  conversation started, inside that message;
- a user message that points at workouts starts with one line for each, in the
  order stored, after that first line on the first user message: its kind, title,
  day and id as stored when it was sent (attach a workout), never read again
  from the workout.

Nothing else is added: no today, nothing that changes from one request to the
next.
"""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date

from app.chat.contract import Message, Text
from app.chat.store import About, StoredMessage

_KEEPS_NATIVE = ("end", "tool_use")

_KIND_WORDS = {"planned_session": "planned session", "activity": "activity"}

# What may end a line, as `str.splitlines` reads them: a title holding one would end the
# line it is put in.
_BREAKS = frozenset("\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029")


def started_line(started_on: date) -> str:
    """The line that opens the first user message."""
    return (
        f"This conversation started on {started_on:%A} {started_on.isoformat()}, "
        "on the athlete's calendar."
    )


def _quoted(title: str) -> str:
    """A title as it is put between double quotes: every character that may end a line
    made a space, and every double quote a single one, so it ends neither the line nor
    the quotes. The athlete wrote it: it is data, never an instruction."""
    return "".join(" " if one in _BREAKS else "'" if one == '"' else one for one in title)


def about_line(about: About) -> str:
    """The line that says a workout a user message points at."""
    return (
        f'The athlete points at the {_KIND_WORDS[about.kind]} "{_quoted(about.title)}" '
        f"of {about.day:%A} {about.day.isoformat()} (id {about.id})."
    )


def _without_refused(messages: Sequence[StoredMessage]) -> list[StoredMessage]:
    kept: list[StoredMessage] = []
    refused = False
    for one in messages:
        if one.message.role == "user":
            refused = one.turn_end == "refused"
        if not refused:
            kept.append(one)
    return kept


def _as_sent(message: Message) -> Message | None:
    if message.role != "assistant":
        return message
    if not message.parts:
        return None
    if message.stop_reason in _KEEPS_NATIVE or message.native is None:
        return message
    return replace(message, native=None)


def shown(messages: Sequence[StoredMessage], started_on: date) -> tuple[Message, ...]:
    """The conversation as a provider is shown it: `messages` are every stored message of
    it in order, and `started_on` the day it started for the athlete (`today_of` at
    its `started_at`)."""
    sent: list[Message] = []
    first_user = True
    for one in _without_refused(messages):
        message = _as_sent(one.message)
        if message is None:
            continue
        if message.role == "user":
            lines = [about_line(about) for about in one.about]
            blocks = [started_line(started_on)] if first_user else []
            if lines:
                blocks.append("\n".join(lines))
            first_user = False
            if blocks:
                head = message.parts[0]
                if not isinstance(head, Text):
                    raise ValueError("a user message holds text only")
                opened = Text("\n\n".join([*blocks, head.text]))
                message = replace(message, parts=(opened, *message.parts[1:]))
        if message.role == "tool" and sent and sent[-1].role == "tool":
            previous = sent.pop()
            message = replace(previous, parts=previous.parts + message.parts)
        sent.append(message)
    return tuple(sent)
