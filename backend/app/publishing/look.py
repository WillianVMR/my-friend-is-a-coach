"""A read-only look at the athlete's calendar, before the drift check is built (spec 14.4).

    uv run python -m app.publishing.look [--env-file PATH]

The drift check of step 21 of stage 3 holds the events that carry our
`external_id` against what was last sent, and rests on Intervals.icu giving an
event back in the form it was sent, which is not known (pick 6 of the step,
decided by the athlete on 2026-12-09). This command looks, once, by hand.

It makes two reads, the athlete (for the time zone) and the events from the
athlete's today to 13 days ahead, read whole, and writes nothing: its client is
built as the probe's preview builds it, unable to write. It reads its key as the
probe does (`probe.key_from`), INTERVALS_API_KEY from the environment or from the
file named with --env-file; no other file, no other setting and no database.

An event is ours when its `external_id` is the text of a version 7 UUID, as a
planned session's id is. A race day's leg (step B2 of stage 5, part 2) is ours too, its
`external_id` the text of a version 5 UUID (`app.publishing.race.leg_external_id`): it is
counted on a line of its own and held to nothing, since comparing what a leg holds with
what was sent is left out of that step (spec 14.4). Of the sessions' it counts how many
carry each of the seven fields a publish sends, and how many hold each in the form our
code writes. It prints counts, field names and yes or no, never a name, a text, an id, a
time or a day of the athlete's, so the output can be pasted into a chat.
"""

import argparse
import re
import sys
import time
import uuid
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import timedelta
from pathlib import Path
from typing import Any, TextIO

from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.publishing import probe

COMMAND = "uv run python -m app.publishing.look"

# Today and the 13 days after it: the publish window of spec 14.2 (`decide.WINDOW_DAYS`,
# which a test holds equal; importing it here would load the database code).
LOOK_DAYS = 14

# The seven fields a publish sends (`events.event_for`), in the order of the plan.
SENT_FIELDS = (
    "category",
    "start_date_local",
    "type",
    "name",
    "description",
    "indoor",
    "external_id",
)
WORKOUT = "WORKOUT"
# The values of `events.TYPES`, written out because importing that module loads the
# database code through the planner; a test holds the two equal.
TYPE_NAMES = frozenset({"Ride", "Run", "Swim", "OpenWaterSwim"})
UUID_VERSION = 7
# A race leg's external_id is a version 5 UUID (`race.leg_external_id`).
LEG_UUID_VERSION = 5

# A start as a publish writes it: seconds always written, and they are 00.
_WHOLE_MINUTE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:00")

# --- the form of our workout text (`app/publishing/text.py`, spec 14.3) -----------------------
#
# Written out for the same reason as TYPE_NAMES; a test holds each equal to text.py's own.
WARM_UP = "Warm-up"
COOL_DOWN = "Cool-down"
PACE_UNITS = ("/km", "/100m")
METRES = "mtr"
SWIM_PACE_UNIT = "/100m"

_NUMBER = r"(?:0|[1-9][0-9]*)"
_COUNT = r"[1-9][0-9]*"
_DURATION = re.compile(rf"(?:(?P<h>{_COUNT})h)?(?:(?P<m>{_COUNT})m)?(?:(?P<s>{_COUNT})s)?")
_PERCENT = re.compile(rf"(?P<low>{_NUMBER})(?:-(?P<high>{_NUMBER}))?%(?: LTHR)?")
# A benchmark ride's (step B2).
_WATTS = re.compile(rf"(?P<low>{_NUMBER})(?:-(?P<high>{_NUMBER}))?w")
_UNITS = "|".join(re.escape(unit) for unit in PACE_UNITS)
_PACE = re.compile(
    rf"(?P<fm>{_NUMBER}):(?P<fs>[0-5][0-9])(?P<unit>{_UNITS})"
    rf"(?:-(?P<sm>{_NUMBER}):(?P<ss>[0-5][0-9])(?P=unit))? Pace"
)
_METRES = re.compile(rf"{_COUNT}{METRES}")
_REPEAT = re.compile(rf"{_COUNT}x")
SECONDS_IN_A_MINUTE = 60


def _duration(text: str) -> bool:
    """A duration as text.py writes one: hours, minutes and seconds, the parts that are 0 left out.

    Minutes and seconds are below 60, because hours and minutes take the rest.
    """
    found = _DURATION.fullmatch(text)
    if found is None or not text:
        return False
    return all(
        int(found[part]) < SECONDS_IN_A_MINUTE for part in ("m", "s") if found[part] is not None
    )


def _percent(text: str) -> bool:
    """`56-75%` or `75%`, with ` LTHR` after it or not: two ends only when the low one is lower."""
    return _low_first(_PERCENT.fullmatch(text))


def _watts(text: str) -> bool:
    """`125-150w` or `175w`: two ends only when the low one is lower."""
    return _low_first(_WATTS.fullmatch(text))


def _low_first(found: re.Match[str] | None) -> bool:
    if found is None:
        return False
    return found["high"] is None or int(found["low"]) < int(found["high"])


def _pace(text: str) -> tuple[bool, str | None]:
    """Whether the text is a pace target as text.py writes one, and its unit.

    The faster end first, above zero; two ends only when they differ, each with the unit.
    """
    found = _PACE.fullmatch(text)
    if found is None:
        return False, None
    faster = int(found["fm"]) * SECONDS_IN_A_MINUTE + int(found["fs"])
    if faster <= 0:
        return False, None
    if found["sm"] is not None:
        slower = int(found["sm"]) * SECONDS_IN_A_MINUTE + int(found["ss"])
        if faster >= slower:
            return False, None
    return True, found["unit"]


def _step(line: str) -> bool:
    """`- <duration> <percent or watts>`, or `- <duration or metres> <pace>`; metres for a swim
    only."""
    if not line.startswith("- "):
        return False
    length, _, target = line[2:].partition(" ")
    if _percent(target) or _watts(target):
        return _duration(length)
    is_pace, unit = _pace(target)
    if not is_pace:
        return False
    return _duration(length) or (unit == SWIM_PACE_UNIT and _METRES.fullmatch(length) is not None)


def _block(lines: list[str]) -> bool:
    """A step alone, a heading and its step, or a repeat's count and its steps."""
    head, *rest = lines
    if not rest:
        return _step(head)
    if head in (WARM_UP, COOL_DOWN):
        return len(rest) == 1 and _step(rest[0])
    return _REPEAT.fullmatch(head) is not None and all(_step(line) for line in rest)


def fits_our_text(text: str) -> bool:
    """True when every line of the text is one `workout_text` can write, where it writes it.

    Blocks one blank line apart, no blank line first or last, no trailing newline,
    and no carriage return: text.py joins lines with a newline alone. An empty text
    is no workout.
    """
    if not text or "\r" in text:
        return False
    return all(block and _block(block.split("\n")) for block in text.split("\n\n"))


# --- what is counted -------------------------------------------------------------------------

# What the command says first, and the three ways its last line can go.
FIRST_LINE = "A look at the calendar: two reads, and nothing is written."
NONE_OF_OURS = (
    f"No event of ours was found in the {LOOK_DAYS} days from today, so nothing can be said"
    " of the form ours come back in."
)
ALL_IN_OUR_FORM = "Every event of ours came back in our form, in all of these counts."
NOT_ALL_IN_OUR_FORM = "Not every event of ours came back in our form: see the counts above."


def _uuid_of_version(external_id: object, version: int) -> bool:
    if not isinstance(external_id, str):
        return False
    try:
        parsed = uuid.UUID(external_id)
    except ValueError:
        return False
    return parsed.version == version and str(parsed) == external_id


def is_ours(external_id: object) -> bool:
    """True when the value is the text of a version 7 UUID, as `str()` writes a session's id."""
    return _uuid_of_version(external_id, UUID_VERSION)


def is_race_leg(external_id: object) -> bool:
    """True when the value is the text of a version 5 UUID, as a race leg's external_id is."""
    return _uuid_of_version(external_id, LEG_UUID_VERSION)


def _carries(record: dict[str, Any], name: str) -> bool:
    return record.get(name) is not None


def _has_external_id(record: dict[str, Any]) -> bool:
    return record.get("external_id") not in (None, "")


def _trimmed(value: object) -> bool:
    return isinstance(value, str) and value == value.strip()


def _ends_clean(value: object) -> bool:
    return isinstance(value, str) and bool(value) and not value[-1].isspace()


def _fits(value: object) -> bool:
    return isinstance(value, str) and fits_our_text(value)


def _carriage_return(value: object) -> bool:
    return isinstance(value, str) and "\r" in value


def _whole_minute(value: object) -> bool:
    return isinstance(value, str) and _WHOLE_MINUTE.fullmatch(value) is not None


def report(records: Sequence[dict[str, Any]]) -> list[str]:
    """The lines printed about the events read, from their raw records: counts and names only."""
    with_id = [record for record in records if _has_external_id(record)]
    ours = [record for record in with_id if is_ours(record.get("external_id"))]
    legs = sum(1 for record in with_id if is_race_leg(record.get("external_id")))
    shared = Counter(record["external_id"] for record in with_id)

    def count(test: Callable[[object], bool], name: str) -> int:
        return sum(1 for record in ours if test(record.get(name)))

    carried = {name: sum(1 for r in ours if _carries(r, name)) for name in SENT_FIELDS}
    in_form = (
        ("category WORKOUT", count(lambda value: value == WORKOUT, "category")),
        ("a type we send", count(lambda value: value in TYPE_NAMES, "type")),
        ("indoor a JSON boolean", count(lambda value: isinstance(value, bool), "indoor")),
        (
            "start_date_local written YYYY-MM-DDTHH:MM:SS, on a whole minute",
            count(_whole_minute, "start_date_local"),
        ),
        ("a name with no leading or trailing whitespace", count(_trimmed, "name")),
        ("a description in the form of our workout text", count(_fits, "description")),
        ("a description that ends with no whitespace", count(_ends_clean, "description")),
    )
    carriage = count(_carriage_return, "description")
    sharing = sum(1 for record in ours if shared[record["external_id"]] > 1)
    lacked = [name for name in SENT_FIELDS if carried[name] < len(ours)]

    lines = [
        f"Events read in the {LOOK_DAYS} days from today: {len(records)}",
        f"  with an external_id: {len(with_id)}",
        f"  of ours, an external_id that is a version {UUID_VERSION} UUID: {len(ours)}",
        f"  of ours, a race day's leg, an external_id that is a version {LEG_UUID_VERSION}"
        f" UUID, held to nothing: {legs}",
        "Of ours, how many carry each field we send, with a value that is not null:",
        *(f"  {name}: {carried[name]}" for name in SENT_FIELDS),
        "Of ours, how many hold it in our form:",
        *(f"  {label}: {number}" for label, number in in_form),
        f"  a description holding a carriage return: {carriage}",
        f"  sharing an external_id with another event read: {sharing}",
        f"Fields we send that an event of ours lacks: {', '.join(lacked) or 'none'}",
    ]
    if not ours:
        lines.append(NONE_OF_OURS)
    elif (
        not lacked
        and all(number == len(ours) for _, number in in_form)
        and carriage == 0
        and sharing == 0
    ):
        lines.append(ALL_IN_OUR_FORM)
    else:
        lines.append(NOT_ALL_IN_OUR_FORM)
    return lines


# --- the command line ------------------------------------------------------------------------


def look(client: IntervalsClient, *, now: probe.Clock, ask: probe._Asker, say: probe._Out) -> int:
    """The two reads and what they found; 0 when both were read, 1 otherwise."""
    say(FIRST_LINE)
    try:
        athlete = ask(client.get_athlete)
    except IntervalsError as error:
        say(f"Could not read the athlete: {probe._sentence(error)}.")
        return 1
    today = probe.today_of(athlete.timezone, now())
    if today is None:
        say(probe.NO_ZONE)
        return 1
    last = today + timedelta(days=LOOK_DAYS - 1)
    try:
        events = ask(lambda: client.list_events(oldest=today, newest=last))
    except IntervalsError as error:
        say(
            f"Could not read the events of the {LOOK_DAYS} days from today:"
            f" {probe._sentence(error)}."
        )
        return 1
    for line in report([event.raw for event in events]):
        say(line)
    return 0


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    """The command line; a mistyped one raises SystemExit(2) after argparse says why."""
    parser = argparse.ArgumentParser(
        prog="python -m app.publishing.look",
        description="A look at the calendar for spec 14.4. Nothing is written.",
    )
    parser.add_argument("--env-file", type=Path, help="a file that sets INTERVALS_API_KEY")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    connect: probe.Connect | None = None,
    clock: probe.Clock = probe._now,
    sleep: probe.Sleep = time.sleep,
    out: TextIO | None = None,
) -> int:
    say = probe._Out(out if out is not None else sys.stdout)
    try:
        args = _parse(argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    key = probe.key_from(args.env_file, say)
    if key is None:
        return 1
    # The probe's own way to the real service, looked up when called, and never able
    # to write: the second argument is always False.
    make = connect if connect is not None else probe.connect_to_intervals
    with make(key.get_secret_value(), False) as client:
        return look(client, now=clock, ask=probe._Asker(sleep), say=say)


if __name__ == "__main__":
    raise SystemExit(main())
