"""What a publish would do with the legs of race days (spec 10.6, 14.2; step B2 of stage 5,
part 2).

A pure function, as `app.publishing.decide` is for sessions: no database, no client, no
clock. The race days come worked out as the race-day route works them out (the thresholds
in force on the athlete's today), and the rows of `race_leg_published` as stored; what
comes back is what `GET /publish/status` lists and what the run sends, so the two never
disagree.

Picked by the athlete on 2026-12-21 (pick 1a): the legs are published inside the Publish
there is, the button on Planning and the scheduled job, after the sessions, under the same
lock and the same switch. Each leg is a workout of its own (`app.publishing.race.leg_event`),
matched on its `external_id`.

A leg is looked at when its event is in force and its day is in the publisher's window,
today to today + 13 (`decide.in_the_window`); A, B and C events alike, wherever the
race-day file has a row. Then:

- create: it has an event and no stored row;
- update: it has an event and the hash of that event differs from the one stored (a
  threshold changed, the event renamed or moved to another day of the window: the upsert
  on its `external_id` changes the event where it is, a ruling of piece 2);
- unchanged: the same hash;
- cannot: it has no event (`race.CannotSend`): a threshold of its range is not set, or it
  has no range at all. Nothing is sent and a stored row is left as it is, as a session
  that cannot be sent keeps its event (a ruling of piece 2, after `decide`).
- remove: a stored row whose leg is no longer looked at: its event moved outside the
  window, set aside, deleted, no longer in force, or the race has fewer legs now. A row
  whose day as sent is gone by is left as it is and listed nowhere, as a session on a day
  gone by is never touched (a ruling of piece 2): a race once raced keeps its legs on the
  calendar.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from app.ingestion.schemas import EventToSend
from app.methodology.schema import Sport
from app.planner.race import RaceLeg
from app.publishing.decide import in_the_window
from app.publishing.events import sent_hash
from app.publishing.race import NO_THRESHOLD, CannotSend, leg_event, leg_name

Action = Literal["create", "update", "remove", "unchanged", "cannot"]
Published = Literal["sent", "changed", "not_sent", "cannot", "too_far"]

# The fixed sentence of a leg in the publish status that cannot be sent for a threshold
# missing (the contract of 2026-12-21). A leg with no range at all keeps piece 1's own
# sentence (`race.NO_RANGE`, `race.NO_PACE`): the contract's would be untrue of it (a
# ruling of piece 2).
CANNOT_LEG = "A threshold this leg needs is not set, so it cannot be sent."

# The fixed sentences of the race-day page, by state (the contract of 2026-12-21).
PUBLISHED_SENTENCES: dict[Published, str] = {
    "sent": "Sent to Intervals.icu as this page shows it.",
    "changed": "Sent to Intervals.icu, and changed since: the next publish sends it again.",
    "not_sent": "Not sent to Intervals.icu yet: the next publish sends it.",
    "cannot": "A threshold it needs is not set, so it cannot be sent to Intervals.icu.",
    "too_far": "Not sent: the race is not inside the two weeks a publish sends.",
}


@dataclass(frozen=True)
class RaceToPublish:
    """An event in force and its race day's legs, in the order raced."""

    goal_id: uuid.UUID
    event_name: str
    day: date
    # cycling, running, swimming or triathlon: a triathlon's swim is sent as open water.
    discipline: str
    legs: tuple[RaceLeg, ...]


@dataclass(frozen=True)
class StoredLeg:
    """A row of `race_leg_published`: what was sent of a leg."""

    id: uuid.UUID
    goal_id: uuid.UUID
    leg: int
    remote_event_id: int
    external_id: str
    day: date
    sport: Sport
    event_name: str
    name: str
    published_hash: str
    published_at: datetime


@dataclass(frozen=True)
class LegAction:
    """What a publish does with one leg.

    `event` and `hash` are what is sent, for create, update and unchanged; `stored` is the
    row, when there is one; `cannot_sentence` is set exactly for cannot. A removed leg is
    named by what was stored of it.
    """

    goal_id: uuid.UUID
    event_name: str
    day: date
    leg: int
    sport: Sport
    name: str
    action: Action
    event: EventToSend | None
    hash: str | None
    stored: StoredLeg | None
    cannot_sentence: str | None


@dataclass(frozen=True)
class RacePublish:
    """What a publish would do with the legs, in the order day, event name, leg."""

    legs: tuple[LegAction, ...]

    def _of(self, action: Action) -> tuple[LegAction, ...]:
        return tuple(one for one in self.legs if one.action == action)

    @property
    def create(self) -> tuple[LegAction, ...]:
        return self._of("create")

    @property
    def update(self) -> tuple[LegAction, ...]:
        return self._of("update")

    @property
    def unchanged(self) -> tuple[LegAction, ...]:
        return self._of("unchanged")

    @property
    def cannot(self) -> tuple[LegAction, ...]:
        return self._of("cannot")

    @property
    def remove(self) -> tuple[LegAction, ...]:
        return self._of("remove")

    @property
    def pending(self) -> bool:
        """Whether a publish would send or remove a leg."""
        return bool(self.create or self.update or self.remove)


def cannot_sentence(cannot: CannotSend) -> str:
    """The sentence of the publish status for a leg that cannot be sent."""
    return CANNOT_LEG if cannot.sentence in NO_THRESHOLD.values() else cannot.sentence


def _order(one: LegAction) -> tuple[date, str, int, uuid.UUID]:
    return one.day, one.event_name, one.leg, one.goal_id


def what_to_publish_legs(
    today: date, races: Iterable[RaceToPublish], stored: Iterable[StoredLeg]
) -> RacePublish:
    """What a publish on the athlete's `today` would do with the legs of `races`, the events
    in force with their race days, given the rows `stored`."""
    rows = {(one.goal_id, one.leg): one for one in stored}
    looked: set[tuple[uuid.UUID, int]] = set()
    found: list[LegAction] = []
    for race in races:
        if not in_the_window(today, race.day):
            continue
        for place, leg in enumerate(race.legs, start=1):
            key = (race.goal_id, place)
            looked.add(key)
            row = rows.get(key)
            event = leg_event(
                race.goal_id, race.event_name, race.day, place, leg, discipline=race.discipline
            )
            name = leg_name(race.event_name, leg.sport)
            if isinstance(event, CannotSend):
                found.append(
                    LegAction(
                        race.goal_id,
                        race.event_name,
                        race.day,
                        place,
                        leg.sport,
                        name,
                        "cannot",
                        None,
                        None,
                        row,
                        cannot_sentence(event),
                    )
                )
                continue
            digest = sent_hash(event)
            action: Action = (
                "create"
                if row is None
                else "update"
                if row.published_hash != digest
                else "unchanged"
            )
            found.append(
                LegAction(
                    race.goal_id,
                    race.event_name,
                    race.day,
                    place,
                    leg.sport,
                    name,
                    action,
                    event,
                    digest,
                    row,
                    None,
                )
            )
    for key, row in rows.items():
        if key in looked or row.day < today:
            continue
        found.append(
            LegAction(
                row.goal_id,
                row.event_name,
                row.day,
                row.leg,
                row.sport,
                row.name,
                "remove",
                None,
                None,
                row,
                None,
            )
        )
    return RacePublish(tuple(sorted(found, key=_order)))


@dataclass(frozen=True)
class LegPublished:
    """Whether a leg of the race-day page is sent: its state, when it was last sent, and the
    fixed sentence of the state."""

    published: Published
    published_at: datetime | None
    sentence: str


def leg_published(
    today: date,
    goal_id: uuid.UUID,
    event_name: str,
    day: date,
    place: int,
    leg: RaceLeg,
    stored: StoredLeg | None,
    *,
    discipline: str,
) -> LegPublished:
    """What the race-day page says of the leg at `place` of an event in force on `day`.

    cannot when it has no event, whatever its day (a ruling of piece 2: a threshold to set
    is said before the race is near); else too_far outside the window; else not_sent with
    no row, sent with the hash stored, changed with another. A leg with no range at all is
    cannot with piece 1's own sentence, the contract's being of a threshold missing.
    `published_at` is the row's, whatever the state.
    """
    at = None if stored is None else stored.published_at
    event = leg_event(goal_id, event_name, day, place, leg, discipline=discipline)
    if isinstance(event, CannotSend):
        sentence = (
            PUBLISHED_SENTENCES["cannot"]
            if event.sentence in NO_THRESHOLD.values()
            else event.sentence
        )
        return LegPublished("cannot", at, sentence)
    state: Published
    if not in_the_window(today, day):
        state = "too_far"
    elif stored is None:
        state = "not_sent"
    elif stored.published_hash == sent_hash(event):
        state = "sent"
    else:
        state = "changed"
    return LegPublished(state, at, PUBLISHED_SENTENCES[state])


def race_day_published(
    today: date,
    goal_id: uuid.UUID,
    event_name: str,
    day: date,
    discipline: str,
    legs: Sequence[RaceLeg],
    stored: Iterable[StoredLeg],
) -> tuple[LegPublished, ...]:
    """What the race-day page says of each leg, in the order raced."""
    rows = {one.leg: one for one in stored if one.goal_id == goal_id}
    return tuple(
        leg_published(
            today, goal_id, event_name, day, place, leg, rows.get(place), discipline=discipline
        )
        for place, leg in enumerate(legs, start=1)
    )
