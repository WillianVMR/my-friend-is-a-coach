"""The conditions of a completed workout: its temperature, its altitude, and the athlete's word
on them (spec 4.1).

What is shown is decided here and nowhere else (`conditions_of`): one temperature with whose
it is, one mean altitude, and two marks, hot and at altitude, each with what put it there. A
mark is a record. It changes no number: no load, no daily series, no matching and no plan
reads one, so a write rebuilds nothing.

What the athlete says belongs to the workout, as a check-in does (`app.athlete.check_in`). A
row belongs to the recording it was said of. What was said of a workout is the row of the
recording that counts, else the newest among the other recordings of its group that are not
marked deleted (`held_by`). A write names the recording that counts and leaves the workout one
row or none.

The rules are pure functions; the functions at the end read and write rows. Every write locks
the athlete's row first, and never the sync's lock.
"""

import math
import uuid
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.athlete.check_in import NotNow, Recording, Refused, recording_of
from app.athlete.inputs import lock_athlete
from app.db.models import Activity, ActivityConditions, Athlete

# What a typed temperature may be, in degrees Celsius. No source gives these bounds: they are a
# default, wide enough for any training outdoors, that catches a slip of the keyboard.
TEMPERATURE_MIN = -40
TEMPERATURE_MAX = 60

# The fixed sentences of a refusal, in the order they are checked. The first has its full stop,
# which the route drops; the second has none: the frontend adds it.
SET_ASIDE = "This recording is set aside. Mark the one that counts."
TEMPERATURE_OUT_OF_RANGE = (
    f"A temperature is a whole number from {TEMPERATURE_MIN} to {TEMPERATURE_MAX}"
)

# Whose a temperature is: the athlete typed it, the weather record's, or the device's.
TemperatureSource = Literal["typed", "weather", "device"]

# What put a mark there: the athlete's hand, or heat among the reasons of the check-in.
MarkedBy = Literal["hand", "check_in"]


@dataclass(frozen=True)
class Stored:
    """The three numbers stored of a recording, as they came, and whether it is indoors."""

    average_temp: float | None
    average_weather_temp: float | None
    average_altitude: float | None
    # None where it is not known.
    indoor: bool | None


@dataclass(frozen=True)
class Said:
    """What the athlete says of a workout, the whole of it."""

    # True: marked. False: the mark removed. None: nothing said.
    hot: bool | None = None
    at_altitude: bool | None = None
    # As it was sent until `check` has passed it; a whole number once stored.
    temperature_c: float | None = None
    # When it was last changed. None before it is stored.
    said_at: datetime | None = None

    @property
    def says_nothing(self) -> bool:
        return self.hot is None and self.at_altitude is None and self.temperature_c is None


NOTHING = Said()


@dataclass(frozen=True)
class Given:
    """A stored word, with the recording it was said of and that one's group."""

    activity_id: uuid.UUID
    group: uuid.UUID | None
    said: Said
    said_at: datetime


@dataclass(frozen=True)
class Mark:
    marked: bool
    # Null when it is not marked.
    by: MarkedBy | None
    # The athlete's hand removed it while something else would put it there.
    removed: bool


@dataclass(frozen=True)
class Conditions:
    # Whole degrees Celsius, and whose they are. Both None without one.
    temperature_c: int | None
    temperature_source: TemperatureSource | None
    # The mean altitude, in whole metres.
    altitude_m: int | None
    hot: Mark
    at_altitude: Mark
    # The hand's own values as stored, for a form to start from.
    said: Said


def whole(value: float) -> int:
    """The nearest whole number, a half going up, below zero too: -2.5 is -2."""
    below = math.floor(value)
    return below + (value - below >= 0.5)


def check(said: Said, *, counts: bool) -> None:
    """Raise with the first sentence that applies, in this order: the activity is a copy set
    aside (NotNow); the temperature is not a whole number within its bounds (Refused)."""
    if not counts:
        raise NotNow(SET_ASIDE)
    typed = said.temperature_c
    # What is no number, or is infinite, fails the bounds before it is asked to be whole.
    if typed is not None and not (
        TEMPERATURE_MIN <= typed <= TEMPERATURE_MAX and typed == int(typed)
    ):
        raise Refused(TEMPERATURE_OUT_OF_RANGE)


def conditions_of(stored: Stored, said: Said, *, heat_in_check_in: bool) -> Conditions:
    """What is shown of a workout's conditions.

    `heat_in_check_in` says whether heat is among the reasons of its check-in, which marks it
    hot unless the hand said otherwise. Of an activity known to be indoors neither the
    weather's temperature nor the altitude is read: the weather is outside, and the altitude
    is a virtual course's."""
    outdoors = stored.indoor is not True
    temperature, source = _temperature(stored, said, outdoors=outdoors)
    altitude = stored.average_altitude if outdoors else None
    return Conditions(
        temperature_c=temperature,
        temperature_source=source,
        altitude_m=None if altitude is None else whole(altitude),
        hot=_mark(said.hot, "check_in" if heat_in_check_in else None),
        at_altitude=_mark(said.at_altitude, None),
        said=said,
    )


def _temperature(
    stored: Stored, said: Said, *, outdoors: bool
) -> tuple[int, TemperatureSource] | tuple[None, None]:
    """The first there is: typed, the weather's, the device's."""
    if said.temperature_c is not None:
        return whole(said.temperature_c), "typed"
    if outdoors and stored.average_weather_temp is not None:
        return whole(stored.average_weather_temp), "weather"
    if stored.average_temp is not None:
        return whole(stored.average_temp), "device"
    return None, None


def _mark(hand: bool | None, otherwise: MarkedBy | None) -> Mark:
    """The hand wins both ways; `otherwise` is what else would put the mark there, if any."""
    if hand is None:
        return Mark(marked=otherwise is not None, by=otherwise, removed=False)
    if hand:
        return Mark(marked=True, by="hand", removed=False)
    return Mark(marked=False, by=None, removed=otherwise is not None)


def held_by(recording: Recording, given: Iterable[Given]) -> Said:
    """What was said of the recording's workout: its own, else the newest said on another
    recording of its group. Nothing for a copy set aside: the one that counts holds it."""
    if not recording.counts:
        return NOTHING
    among_copies: list[Given] = []
    for one in given:
        if one.activity_id == recording.id:
            return one.said
        if recording.group is not None and one.group == recording.group:
            among_copies.append(one)
    if not among_copies:
        return NOTHING
    return max(among_copies, key=lambda one: (one.said_at, one.activity_id)).said


# --- the rows ---------------------------------------------------------------------------------


def said_of(
    session: Session, athlete_id: uuid.UUID, recordings: Collection[Recording]
) -> Mapping[uuid.UUID, Said]:
    """What was said of each recording's workout (`held_by`), by the recording's id, those of
    which nothing was said left out. One query for all of them, and none when none counts."""
    counting = [one for one in recordings if one.counts]
    if not counting:
        return {}
    given = [
        Given(
            activity_id=row.activity_id,
            group=row.dedup_group_id,
            said=Said(
                hot=row.hot,
                at_altitude=row.at_altitude,
                temperature_c=row.temperature_c,
                said_at=row.said_at,
            ),
            said_at=row.said_at,
        )
        for row in session.execute(
            select(
                ActivityConditions.activity_id,
                Activity.dedup_group_id,
                ActivityConditions.hot,
                ActivityConditions.at_altitude,
                ActivityConditions.temperature_c,
                ActivityConditions.said_at,
            )
            .join(Activity, Activity.id == ActivityConditions.activity_id)
            .where(
                Activity.athlete_id == athlete_id,
                Activity.deleted_at.is_(None),
                or_(
                    Activity.id.in_([one.id for one in counting]),
                    Activity.dedup_group_id.in_(
                        {one.group for one in counting if one.group is not None}
                    ),
                ),
            )
        )
    ]
    found = {one.id: held_by(one, given) for one in counting}
    return {id: said for id, said in found.items() if not said.says_nothing}


def save(
    session: Session, athlete: Athlete, activity_id: uuid.UUID, said: Said, *, now: datetime
) -> None:
    """Keep what the athlete says of the activity's workout. The caller owns the transaction.

    The activity's row is written only where it differs, so the same thing said twice writes
    nothing and `said_at` stays; when nothing is said there is no row. What was said on another
    recording of the workout is removed. Raises NoSuchActivity (`app.athlete.check_in`), then
    what `check` raises, having written nothing."""
    lock_athlete(session, athlete)
    recording = recording_of(session, athlete.id, activity_id, hold=True)
    check(said, counts=recording.counts)
    row = session.get(ActivityConditions, recording.id)
    temperature = None if said.temperature_c is None else int(said.temperature_c)
    if said.says_nothing:
        if row is not None:
            session.delete(row)
    elif row is None:
        session.add(
            ActivityConditions(
                activity_id=recording.id,
                hot=said.hot,
                at_altitude=said.at_altitude,
                temperature_c=temperature,
                said_at=now,
            )
        )
    elif (row.hot, row.at_altitude, row.temperature_c) != (
        said.hot,
        said.at_altitude,
        temperature,
    ):
        row.hot = said.hot
        row.at_altitude = said.at_altitude
        row.temperature_c = temperature
        row.said_at = now
    _remove_from_copies(session, athlete.id, recording)


def _remove_from_copies(session: Session, athlete_id: uuid.UUID, recording: Recording) -> None:
    """Remove what was said on the other recordings of the workout, one marked deleted
    included."""
    if recording.group is None:
        return
    copies = select(Activity.id).where(
        Activity.athlete_id == athlete_id,
        Activity.dedup_group_id == recording.group,
        Activity.id != recording.id,
    )
    session.execute(
        delete(ActivityConditions)
        .where(ActivityConditions.activity_id.in_(copies))
        .execution_options(synchronize_session=False)
    )
