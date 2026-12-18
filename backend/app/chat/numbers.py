"""The number check: which numbers of the coach's reply the application did not give.

Pure, with no database (spec 15.4; step C1 of the coach). Decided by the athlete
on 2026-12-08: a number the application did not give is shown with a warning;
the reply is never dropped or rewritten. So the check answers the unsupported
numbers as they were written, in their order, each once. It is a warning, not
a gate, and it does not parse language: where a case cannot be decided, it
flags rather than guesses.

The reply is all the assistant text of a turn.

What supports a number: everything the model was shown by the application or
the athlete.

- Every number in every tool result of the conversation as the provider was
  shown it: the JSON numbers, and the numbers written inside JSON strings and
  keys, read as a reply is read below (a date "2026-12-08" supports 2026, 12
  and 8; a name "Polarized 80/20" supports 80 and 20; a time "08:30" supports
  8:30, 8 and 30). Inside a text a number is also taken without its minus.
- The length of every JSON array in those results.
- Not a field of `NOT_SUPPORT`, its key or its value: the reading a draft of sessions
  keeps of its week (step C4 of the coach), a token of the server's.
- The forms that follow from a number by its unit, read from its field's name
  (the tools put units in field names; the items of an array take the array's
  field name):
  - a field named `seconds` or ending `_s` or `_seconds`: its minutes and its
    hours as numbers; and, with its whole seconds taken down or to the nearest,
    its `h:mm:ss` and `m:ss`, and its minutes and leftover seconds as two
    numbers ("4 min 15 s"); and, with its whole minutes taken down or to the
    nearest, its `h:mm`, and its hours and leftover minutes as two numbers
    ("1 h 30 min");
  - a field ending `_s_per_km` or `_s_per_100m`, a pace: its `m:ss`, and its
    minutes and leftover seconds as two numbers, whole seconds taken down or to
    the nearest;
  - a field named `meters` or ending `_m` or `_meters`: its kilometres;
  - a share: a JSON number written with a fraction (`0.8`, `1.0`) from 0 to 1
    supports its percent, whatever its field;
  - a ratio: a field named `ratio` or ending `_ratio` supports its percent whatever
    its size, so a `load_ratio` of 1.2 supports 120 (step 10 of stage 4: the match's
    and the weekly report's ratios, a week at 120% of its target).
- Every number in the stable instructions (the prompt and, later, the notes).
- Every number the athlete wrote in the conversation (the user messages as the
  provider was shown them, the line that opens the first one included).

What is a written number:

- Digits, with a decimal point or a decimal comma: "1.5" and "1,5" are 1.5.
- Thousands are grouped in threes after a first group of one to three digits
  that does not start with 0, by a comma, a point, a thin, narrow or no-break
  space, or a normal space, one kind of mark in one number: "12,345,678",
  "1.250,5" and "12 500" are read as such. Where the grouping cannot be told
  from the position, both readings are tried and either supports it: "1,250"
  and "1.250" are 1250 or 1.250; "12 500" is 12500 or the two numbers 12 and
  500.
- A time is one to three digits and one or two groups of a colon and two
  digits: `h:mm`, `m:ss` or `h:mm:ss` ("4:15", "1:30:00"). It is supported by a
  time of the same parts; a leading zero does not count ("01:30" is 1:30).
- A percent sign and a unit, attached or after a space, are not part of the
  number ("80%", "250W", "3 km").
- A range "200-220" (with a hyphen or an en dash) is two numbers, and so is
  "4x8" or "4 x 8" (with an x or a multiplication sign).
- A minus counts only where it plainly is one: right before the digits, after
  the start of the text, a space or an opening parenthesis, and not after a
  number ("-12" and "(-5)" are negative, with a hyphen or the minus sign;
  "200 -220" and "2026-12-08" are not).

What is not checked:

- The marker of a numbered list at a line's start: "1." or "2)" followed by a
  space or the end of the line.
- Digits right after a word, which make an identifier: "Z2", "VO2max". The
  zone written "Z2" is left alone, not checked as 2: reading it as a number
  would be a guess. Digits after letters that follow a number are a number
  again ("4x8", "1h30").

How a number is matched: a written number is supported when a supporting value,
rounded to the decimals the reply wrote, equals it; at a half either rounding
rule is accepted (half up or half to even). "250" is supported by 249.6, and
"1.50" by 1.5. A minus must match: "12" is not supported by -12.
"""

import json
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, InvalidOperation

from app.chat.contract import Message

type Time = tuple[int, ...]

_TOKEN = re.compile(
    # A time: h:mm, m:ss or h:mm:ss.
    r"(?P<time>\d{1,3}(?::[0-5]\d){1,2})(?![\d:])"
    # Grouped thousands, one kind of mark, and maybe a decimal part after the other mark.
    r"|(?P<lead>[1-9]\d{0,2})"
    r"(?P<groups>(?P<sep>[,. \u00a0\u2009\u202f])\d{3}(?:(?P=sep)\d{3})*)"
    r"(?:(?!(?P=sep))[.,](?P<frac>\d+))?(?!\d)"
    # Plain digits, maybe with a decimal point or comma.
    r"|(?P<plain>\d+(?:[.,]\d+)?)"
)
# A hyphen and the minus sign.
_MINUS = "-\u2212"


@dataclass(frozen=True)
class Number:
    """A number as written: its value and how many decimals it was written with."""

    value: Decimal
    decimals: int


def _number(digits: str, sign: int = 1) -> Number:
    whole, _, fraction = digits.replace(",", ".").partition(".")
    value = Decimal(f"{whole}.{fraction}" if fraction else whole)
    return Number(-value if sign < 0 else value, len(fraction))


@dataclass(frozen=True)
class _Token:
    """A number or a time found in a text, with every way it may be read."""

    start: int
    end: int
    readings: tuple[tuple[Number, ...], ...]
    time: Time | None


def _readings(match: re.Match[str], sign: int) -> tuple[tuple[Number, ...], ...]:
    if match["plain"] is not None:
        return ((_number(match["plain"], sign),),)
    lead, sep, frac = match["lead"], match["sep"], match["frac"]
    groups = match["groups"].split(sep)[1:]
    joined = lead + "".join(groups)
    readings: list[tuple[Number, ...]] = [(_number(f"{joined}.{frac}" if frac else joined, sign),)]
    if sep in ",." and len(groups) == 1 and frac is None:
        # "1,250": thousands or three decimals.
        readings.append((_number(f"{lead}.{groups[0]}", sign),))
    if sep == " ":
        # "12 500": one number grouped, or two numbers side by side.
        parts = [lead, *groups]
        if frac is not None:
            parts[-1] = f"{parts[-1]}.{frac}"
        readings.append(tuple(_number(part, sign if i == 0 else 1) for i, part in enumerate(parts)))
    return tuple(readings)


def _negative(text: str, start: int) -> bool:
    """Whether a minus plainly comes right before the digits at `start`."""
    if start == 0 or text[start - 1] not in _MINUS:
        return False
    minus = start - 1
    if minus > 0 and not (text[minus - 1].isspace() or text[minus - 1] == "("):
        return False
    before = text[:minus].rstrip()
    return not (before and before[-1].isdigit())


def _in_identifier(text: str, start: int) -> bool:
    """Whether the digits at `start` follow a word: letters not right after a number."""
    letters = start
    while letters > 0 and (text[letters - 1].isalpha() or text[letters - 1] == "_"):
        letters -= 1
    if letters == start:
        return False
    return not (letters > 0 and text[letters - 1].isdigit())


def _list_marker(text: str, match: re.Match[str]) -> bool:
    """Whether a plain whole number opens its line as a list's marker: "1." or "2)"."""
    plain = match["plain"]
    if plain is None or not plain.isdigit():
        return False
    line_start = text.rfind("\n", 0, match.start()) + 1
    if text[line_start : match.start()].strip():
        return False
    end = match.end()
    if text[end : end + 1] not in (".", ")"):
        return False
    return end + 1 == len(text) or text[end + 1].isspace()


def _tokens(text: str, *, as_reply: bool) -> Iterator[_Token]:
    """The numbers and times of a text. Read as a reply, list markers and identifiers are
    left out; read as support, nothing is."""
    for match in _TOKEN.finditer(text):
        start = match.start()
        if as_reply and (_list_marker(text, match) or _in_identifier(text, start)):
            continue
        if match["time"] is not None:
            time = tuple(int(part) for part in match["time"].split(":"))
            yield _Token(start, match.end(), (), time)
            continue
        sign = -1 if _negative(text, start) else 1
        written_start = start - 1 if sign < 0 else start
        yield _Token(written_start, match.end(), _readings(match, sign), None)


# --- what supports a number -------------------------------------------------------------------


def _whole(value: Decimal) -> set[int]:
    """A value taken down and to the nearest, by both rules at a half."""
    return {
        int(value.to_integral_value(rounding=rounding))
        for rounding in (ROUND_FLOOR, ROUND_HALF_UP, ROUND_HALF_EVEN)
    }


# The fields of a tool result whose value supports nothing: not a figure of the athlete's
# or of the application's, but a token the server keeps with the result. The reading of
# the week a draft of sessions read (`SessionsDraft.read`, step C4 of the coach) is a
# run of hexadecimal digits, and a number of a reply found only there is not supported.
NOT_SUPPORT = frozenset({"read"})


@dataclass
class Support:
    """The numbers and times that support a reply's numbers."""

    numbers: set[Decimal] = field(default_factory=set)
    times: set[Time] = field(default_factory=set)
    _rounded: dict[int, set[Decimal]] = field(default_factory=dict)

    def add_number(self, value: Decimal | int) -> None:
        self.numbers.add(Decimal(value))
        self._rounded.clear()

    def add_text(self, text: str) -> None:
        """Every number and time written in a text, each number with and without its
        minus, a time's parts as numbers too."""
        for token in _tokens(text, as_reply=False):
            if token.time is not None:
                self.times.add(token.time)
                for part in token.time:
                    self.add_number(part)
            for reading in token.readings:
                for number in reading:
                    self.add_number(number.value)
                    self.add_number(abs(number.value))

    def add_result(self, content: str) -> None:
        """Every number of a tool result's JSON text, with what follows from it."""
        self._walk(json.loads(content, parse_float=Decimal), None)

    def _walk(self, value: object, key: str | None) -> None:
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, int | Decimal):
            self._add_value(Decimal(value), key, is_fraction=isinstance(value, Decimal))
        elif isinstance(value, str):
            self.add_text(value)
        elif isinstance(value, list):
            self.add_number(len(value))
            for item in value:
                self._walk(item, key)
        elif isinstance(value, dict):
            for name, item in value.items():
                if name in NOT_SUPPORT:
                    continue
                self.add_text(name)
                self._walk(item, name)

    def _add_value(self, value: Decimal, key: str | None, *, is_fraction: bool) -> None:
        self.add_number(value)
        if is_fraction and 0 <= value <= 1:
            self.add_number(value * 100)
        if key is None or not value.is_finite() or value < 0:
            return
        if key == "ratio" or key.endswith("_ratio"):
            self.add_number(value * 100)
        if key.endswith(("_s_per_km", "_s_per_100m")):
            for whole in _whole(value):
                self._minutes_and_seconds(whole)
        elif key == "seconds" or key.endswith(("_s", "_seconds")):
            self.add_number(value / 60)
            self.add_number(value / 3600)
            for whole in _whole(value):
                self._minutes_and_seconds(whole)
                self.times.add((whole // 3600, whole % 3600 // 60, whole % 60))
            for minutes in _whole(value / 60):
                self.times.add((minutes // 60, minutes % 60))
                self.add_number(minutes // 60)
                self.add_number(minutes % 60)
        elif key == "meters" or key.endswith(("_m", "_meters")):
            self.add_number(value / 1000)

    def _minutes_and_seconds(self, whole: int) -> None:
        self.times.add((whole // 60, whole % 60))
        self.add_number(whole // 60)
        self.add_number(whole % 60)

    def supports(self, number: Number) -> bool:
        """Whether a supporting value, rounded to the number's decimals by either rule at a
        half, equals it."""
        rounded = self._rounded.get(number.decimals)
        if rounded is None:
            rounded = set()
            step = Decimal(1).scaleb(-number.decimals)
            for value in self.numbers:
                for rounding in (ROUND_HALF_UP, ROUND_HALF_EVEN):
                    try:
                        rounded.add(value.quantize(step, rounding=rounding))
                    except InvalidOperation:
                        continue
            self._rounded[number.decimals] = rounded
        return number.value in rounded


def support_of(*, instructions: str, shown: Sequence[Message]) -> Support:
    """What supports a reply: the numbers of the stable instructions, of every tool result
    and of every user message the provider was shown."""
    support = Support()
    support.add_text(instructions)
    for message in shown:
        if message.role == "user":
            support.add_text(message.text)
        elif message.role == "tool":
            for result in message.tool_results:
                support.add_result(result.content)
    return support


# --- the check ------------------------------------------------------------------------------


def unsupported(reply: str, support: Support) -> tuple[str, ...]:
    """The numbers of `reply` that `support` does not support, as written, in their order,
    each once."""
    found: list[str] = []
    for token in _tokens(reply, as_reply=True):
        if token.time is not None:
            supported = token.time in support.times
        else:
            supported = any(
                all(support.supports(number) for number in reading) for reading in token.readings
            )
        written = reply[token.start : token.end]
        if not supported and written not in found:
            found.append(written)
    return tuple(found)


def holds_a_number(text: str) -> bool:
    """Whether `text` holds a written number, read exactly as a reply is read: "Z2",
    "VO2max" and a list's marker hold none; "zone 2", "80/20", "4x8", "3 weeks", a time
    and a date hold one. The coach's reason for a brief is judged by it (step C3 of the
    coach)."""
    return next(_tokens(text, as_reply=True), None) is not None


def unsupported_numbers(
    reply: str, *, instructions: str, shown: Sequence[Message]
) -> tuple[str, ...]:
    """The numbers of a turn's reply that nothing the model was shown supports: the stable
    `instructions` and the conversation as the provider was `shown` it."""
    return unsupported(reply, support_of(instructions=instructions, shown=shown))


def reply_of(texts: Iterable[str]) -> str:
    """The reply of a turn: the text of each of its assistant messages, in order, a blank
    line between two so their numbers never run together."""
    return "\n\n".join(text for text in texts if text)
