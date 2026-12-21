"""What an event says for one leg of a race day (step B2 of stage 5, part 2; spec 10.6, 14.3).

Pure functions: no database, no client, no clock. A race day is worked out when read
(`app.planner.race`) and is no planned session; each leg that is worked out is sent as a
workout of its own on the race's day, as the athlete picked on 2026-12-21 ("Each leg as a
workout"). What the event says:

- `category` WORKOUT; `start_date_local` the race's day at `FIRST_START`, a minute more
  for each leg after the first, so the legs stand in race order on the calendar (ruling
  1 of the writer of B2 part 2, piece 1).
- `type` the sport's, through `events.TYPES`: a ride and a run outdoors (a race is
  outdoors, D3); a triathlon's swim in open water (`OpenWaterSwim`), a swimming event's
  in the pool (`Swim`). Decided by the athlete on 2026-12-21 ("Open water for
  triathlons"), which closes R404: a stored goal says nothing of where a swim is raced,
  and piece 1 had sent every swim as a pool's.
- `indoor` false; `name` `"<event> · <Swim|Ride|Run>"`; `external_id` a UUIDv5 under
  `NAMESPACE` of the goal's id and the leg's place, from 1, so a leg keeps its id while
  its numbers change.
- `description` the workout's text: one step holding the leg's length and its range,
  then, after a blank line, plain lines that are never a step: a ride's power
  equivalent where an FTP is set, a run's heart rate ceiling where the run's LTHR is set,
  and a swim's or a run's time at the two ends of its range.

The step, after 14.3:

- A ride: its duration where the leg has one (a cycling event, whose row is chosen by
  its duration), else its distance (a triathlon's ride); its range as whole percentages
  of the bike's LTHR, written as a planned step against LTHR is (`text.percent_text`).
  Ruling 3: the duration first.
- A run: its distance where the leg has one, else its duration; its resolved pace as a
  planned run's (`text.pace_range_text`, `/km`).
- A swim: its metres as `mtr`, as a planned swim's step by distance; its resolved pace
  per 100 m.
- A distance other than a swim's is written in kilometres, `10km`, `21.097km`: whole
  kilometres with no point, else up to three decimals with no trailing zero (ruling 4).
  A step by distance, in `km` and in `mtr`, with a pace or a share of LTHR, was read as
  a distance with its target by the probe of race legs (`app.publishing.race_probe`)
  on 2026-12-21 (spec 14.3, R403 closed), and a decimal, `21.097km`, by its `--race half`
  the same day (R420 closed). What a watch shows stays a **Verify**.

A leg is not sent when it has no range (no row of the file: a cycling event with only a
distance, a swimming event with only a duration), or when the threshold of its own range
is not set; it is then a `CannotSend` with a fixed sentence the routes repeat. A missing
FTP only leaves out a ride's power line, a missing run LTHR a run's ceiling line (ruling
5). The hash of what is sent is `events.sent_hash`, as for a session.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.ingestion.schemas import EventToSend
from app.methodology.schema import Environment, Sport
from app.planner.model import Anchor
from app.planner.race import RaceDay, RaceLeg
from app.planner.targets import nearest_whole
from app.publishing.events import INDOORS, TYPES
from app.publishing.text import (
    METRES,
    PACE_UNITS,
    PERCENT,
    duration_text,
    pace_range_text,
    percent_text,
)

# A leg's external_id is made under this namespace from the goal's id and its place.
NAMESPACE = uuid.UUID("3f6b2a9e-1c47-5d80-b2e6-7a9d4c1f0e53")

# The first leg starts at this hour of the race's morning, each next one a minute later
# (ruling 1): a race's start is not stored, and the order is what the calendar keeps.
FIRST_START = time(7, 0)
BETWEEN_LEGS = timedelta(minutes=1)

# The word after the event's name in a leg's name.
LEG_NAMES: dict[Sport, str] = {"swim": "Swim", "bike": "Ride", "run": "Run"}
NAME_SEPARATOR = " · "

# Where each sport's leg is raced, for its type: a race is outdoors (D3); a swimming
# event's swim is a pool's, a triathlon's is in open water (the athlete, 2026-12-21; R404).
ENVIRONMENTS: dict[Sport, Environment] = {"swim": "pool", "bike": "outdoor", "run": "outdoor"}
TRIATHLON = "triathlon"


def environment_of(discipline: str, sport: Sport) -> Environment:
    """Where a leg of `sport` of an event of `discipline` is raced."""
    if sport == "swim" and discipline == TRIATHLON:
        return "open_water"
    return ENVIRONMENTS[sport]


KILOMETRES = "km"
METRES_IN_A_KILOMETRE = 1000

# Fixed sentences, in plain English, with no number: why a leg is not sent.
NO_RANGE = "This leg has no range to race at, so it cannot be sent."
NO_THRESHOLD: dict[Anchor, str] = {
    "lthr": "The bike's LTHR is not set, so the ride's leg cannot be sent.",
    "threshold_pace": "The run's threshold pace is not set, so the run's leg cannot be sent.",
    "css": "The CSS is not set, so the swim's leg cannot be sent.",
}
NO_PACE = "A pace is sent only when it is above zero, so this leg cannot be sent."


@dataclass(frozen=True)
class CannotSend:
    """A leg that has no event, and the fixed sentence that says why."""

    sentence: str


class _NotSent(Exception):
    def __init__(self, sentence: str) -> None:
        super().__init__(sentence)
        self.sentence = sentence


def leg_external_id(goal_id: uuid.UUID, place: int) -> str:
    """The external_id of the leg at `place` (from 1) of the race of `goal_id`."""
    return str(uuid.uuid5(NAMESPACE, f"{goal_id}/leg-{place}"))


def leg_name(event_name: str, sport: Sport) -> str:
    """The workout's name: the event's, then the leg's sport."""
    return f"{event_name}{NAME_SEPARATOR}{LEG_NAMES[sport]}"


def leg_start(day: date, place: int) -> datetime:
    """The leg's start on the race's day, on the athlete's clock with no zone."""
    return datetime.combine(day, FIRST_START) + (place - 1) * BETWEEN_LEGS


def kilometres_text(metres: int) -> str:
    """Whole metres in kilometres: `10km`, `40.5km`, `21.097km` (ruling 4; decimals read, R420)."""
    whole, rest = divmod(metres, METRES_IN_A_KILOMETRE)
    if not rest:
        return f"{whole}{KILOMETRES}"
    return f"{whole}.{rest:03d}".rstrip("0") + KILOMETRES


def _length(leg: RaceLeg) -> str:
    if leg.sport == "swim":
        if leg.metres is None:
            raise _NotSent(NO_RANGE)
        return f"{leg.metres}{METRES}"
    by_time = leg.seconds if leg.sport == "bike" else None
    if by_time is not None:
        return duration_text(by_time)
    if leg.metres is not None:
        return kilometres_text(leg.metres)
    if leg.seconds is not None:
        return duration_text(leg.seconds)
    raise _NotSent(NO_RANGE)


def _once_or_range(low: int, high: int, unit: str) -> str:
    return f"{low}{unit}" if low == high else f"{low}-{high}{unit}"


def _text(leg: RaceLeg) -> str:
    """The workout text of a leg: its one step, then its plain lines after a blank line."""
    target = leg.target
    if target is None or leg.row is None:
        raise _NotSent(NO_RANGE)
    if target.resolved is None:
        raise _NotSent(NO_THRESHOLD.get(target.anchor, NO_RANGE))
    length = _length(leg)
    lines: list[str] = []
    if leg.sport == "bike":
        low, high = target.range
        share = percent_text(nearest_whole(low * PERCENT), nearest_whole(high * PERCENT), lthr=True)
        step = f"- {length} {share}"
        if target.watts is not None:
            lines.append(f"Power equivalent: {_once_or_range(*target.watts, ' W')}")
    else:
        faster, slower = target.resolved
        try:
            pace = pace_range_text(faster, slower, PACE_UNITS[target.anchor])
        except ValueError:
            raise _NotSent(NO_PACE) from None
        step = f"- {length} {pace}"
        if leg.hr_ceiling is not None and leg.hr_ceiling.beats is not None:
            lines.append(f"Heart rate ceiling: {leg.hr_ceiling.beats} bpm")
    if leg.times is not None:
        fast, slow = leg.times
        times = (
            duration_text(fast)
            if fast == slow
            else f"{duration_text(fast)} to {duration_text(slow)}"
        )
        lines.append(f"Time at this range: {times}")
    return "\n\n".join([step, "\n".join(lines)]) if lines else step


def leg_event(
    goal_id: uuid.UUID,
    event_name: str,
    day: date,
    place: int,
    leg: RaceLeg,
    *,
    discipline: str,
) -> EventToSend | CannotSend:
    """The event that publishes the leg at `place` (from 1) of the race `goal_id` named
    `event_name` on `day`, an event of `discipline`, or why it has none."""
    try:
        text = _text(leg)
    except _NotSent as not_sent:
        return CannotSend(not_sent.sentence)
    environment = environment_of(discipline, leg.sport)
    return EventToSend(
        category="WORKOUT",
        start_date_local=leg_start(day, place),
        type=TYPES[(leg.sport, environment)],
        name=leg_name(event_name, leg.sport),
        description=text,
        indoor=environment in INDOORS,
        external_id=leg_external_id(goal_id, place),
    )


def race_day_events(
    goal_id: uuid.UUID, event_name: str, day: date, race_day: RaceDay
) -> Sequence[EventToSend | CannotSend]:
    """Each leg's event, or why it has none, in race order."""
    return tuple(
        leg_event(goal_id, event_name, day, place, leg, discipline=race_day.discipline)
        for place, leg in enumerate(race_day.legs, start=1)
    )
