"""Which activities are the same workout, and which copy counts (spec 7.3).

The same workout can arrive twice: a trainer ride recorded by Zwift and by the
watch, for one. Both rows are kept. They share a group, and one of them, the
canonical one, is the copy that counts.

`find_duplicates` is a pure function of what is stored about each activity, so
running it again on the same activities gives the same answer, in whatever
order they come. `mark_duplicates` writes that answer down, and only where it
differs from what is already there.

The athlete has the last word. A recording can be called no copy of anything,
and then it joins no group. Or it can be chosen as the one that counts, and
then it does, whatever the order of preference says. Those choices are part of
what the rules are given, so the answer stays a pure function of its input.

After that word, a copy that holds a recording counts before one known to hold
none, wherever either came from.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.models import Activity, DedupChoice
from app.ingestion.origin import INTERVALS
from app.ingestion.streams import without_recording

# Two recordings are the same workout when they share this much of the longer
# one. Measured against the longer, not the shorter: a short file inside a long
# ride, a warm-up say, is another workout, and dropping it would lose training.
MIN_SHARED_OF_THE_LONGER = 0.8
# Or when they share some time, start this close together and last about as
# long. This is what catches short recordings, where a late start already
# costs a fifth.
MAX_START_GAP = timedelta(minutes=5)
MAX_DURATION_DIFFERENCE = 0.05

_UNKNOWN_ARRIVAL = datetime.max.replace(tzinfo=UTC)


@dataclass(frozen=True)
class Recording:
    """What the rules need to know about one activity."""

    id: uuid.UUID
    # bike, run, swim or other, and Intervals.icu's finer type.
    sport: str
    type: str
    start: datetime
    # From the first sample to the last, pauses included. Devices pause
    # differently, so moving time would make copies look less alike.
    seconds: int | None
    # Power measured by a trainer, the one source of power there is (decision D3).
    trainer_power: bool
    heart_rate: bool
    # When it reached Intervals.icu, or the application when it came another way, if known.
    arrived: datetime | None
    # Whether it came from Intervals.icu, and not from an upload or from Garmin.
    intervals: bool
    # The athlete's own word (spec 7.3), which the rules give way to.
    # This recording is no copy of anything, whatever it shares with others.
    alone: bool = False
    # When the athlete chose this recording as the one that counts.
    preferred_at: datetime | None = None
    # False when the activity is known to hold no recording (`streams.without_recording`). One
    # not asked for yet may still come, and is as one that is here.
    recording: bool = True


@dataclass(frozen=True)
class Verdict:
    # Shared by the copies of one workout; None for an activity with no copy.
    group_id: uuid.UUID | None
    # True for the one copy that counts, and for every activity with no copy.
    is_canonical: bool


def find_duplicates(recordings: Iterable[Recording]) -> dict[uuid.UUID, Verdict]:
    """A verdict for every recording given."""
    by_start = sorted(recordings, key=lambda recording: (recording.start, recording.id))

    # Copies of copies are one workout: join everything that is linked.
    group_of = {recording.id: {recording.id} for recording in by_start}
    for index, first in enumerate(by_start):
        if not first.seconds:
            continue
        end = first.start + timedelta(seconds=first.seconds)
        for second in by_start[index + 1 :]:
            # One workout recorded twice always shares some time, so nothing
            # that starts after this one has ended is its copy. Without this,
            # two short recordings made one after the other would pass the
            # second rule. Sorted by start: the rest start later still.
            if second.start >= end:
                break
            if _same_workout(first, second) and group_of[first.id] is not group_of[second.id]:
                joined = group_of[first.id] | group_of[second.id]
                for member in joined:
                    group_of[member] = joined

    by_id = {recording.id: recording for recording in by_start}
    verdicts: dict[uuid.UUID, Verdict] = {}
    for recording in by_start:
        members = group_of[recording.id]
        if len(members) == 1:
            verdicts[recording.id] = Verdict(group_id=None, is_canonical=True)
            continue
        # Ids are UUIDv7: the smallest belongs to the member stored first, so a
        # group keeps its name for as long as that member is part of it.
        canonical = min((by_id[member] for member in members), key=_preference)
        verdicts[recording.id] = Verdict(
            group_id=min(members), is_canonical=recording.id == canonical.id
        )
    return verdicts


def share_enough(
    first_start: datetime, first_seconds: int, second_start: datetime, second_seconds: int
) -> bool:
    """Whether two recordings cover the same time closely enough to be one workout.

    The time alone: which sport they are, and what the athlete says, is the caller's to ask.
    """
    first_end = first_start + timedelta(seconds=first_seconds)
    second_end = second_start + timedelta(seconds=second_seconds)
    shared = (min(first_end, second_end) - max(first_start, second_start)).total_seconds()
    # Two short recordings one after the other would pass the second rule below.
    if shared <= 0:
        return False
    longer = max(first_seconds, second_seconds)
    shorter = min(first_seconds, second_seconds)
    if shared >= MIN_SHARED_OF_THE_LONGER * longer:
        return True
    return (
        abs(first_start - second_start) <= MAX_START_GAP
        and longer - shorter <= MAX_DURATION_DIFFERENCE * longer
    )


def _same_workout(first: Recording, second: Recording) -> bool:
    """Whether two recordings that share some time are copies of one workout."""
    # The athlete's word comes first: what they call no copy is linked to nothing.
    if first.alone or second.alone:
        return False
    if not first.seconds or not second.seconds or _family(first) != _family(second):
        return False
    return share_enough(first.start, first.seconds, second.start, second.seconds)


def _family(recording: Recording) -> str:
    """Road and virtual rides are one sport. "Other" is many: there, only the same type."""
    return recording.sport if recording.sport != "other" else f"other:{recording.type}"


def _preference(
    recording: Recording,
) -> tuple[bool, float, bool, bool, bool, bool, int, datetime, uuid.UUID]:
    """Sorts the copy to keep first: a recording, trainer power, heart rate, Intervals.icu's
    before an upload, longer, arrived earlier.

    A copy known to hold no recording comes after every one that holds one or may: nothing
    can be worked out from it. Between two that hold none the rest of the order decides.

    Intervals.icu's copy comes before the length, so that a file that ends a second later
    moves no total; what a recording holds still comes before where it is from.

    Before all of that, the copy the athlete chose; between two chosen ones,
    the one chosen last. An unknown arrival counts as the latest. With nothing
    left to tell two copies apart, the one stored first is kept.
    """
    chosen = recording.preferred_at
    return (
        chosen is None,
        -chosen.timestamp() if chosen is not None else 0.0,
        not recording.recording,
        not recording.trainer_power,
        not recording.heart_rate,
        not recording.intervals,
        -(recording.seconds or 0),
        recording.arrived or _UNKNOWN_ARRIVAL,
        recording.id,
    )


_ALONE = Verdict(group_id=None, is_canonical=True)

# What the athlete can say about a recording (spec 7.3), as it is stored.
COUNTS = "counts"
ALONE = "alone"

# Nothing was said about a recording.
_NOTHING: tuple[str | None, datetime | None] = (None, None)


def _preferred(said: tuple[str | None, datetime | None]) -> datetime | None:
    """When the athlete chose the recording as the one that counts, if they did."""
    choice, chosen_at = said
    return chosen_at if choice == COUNTS else None


def mark_duplicates(session: Session, athlete_id: uuid.UUID) -> None:
    """Make every activity of the athlete agree with the rules. The caller owns the transaction.

    It looks at the whole history each time, not at the days a sync asked about:
    a copy and its original can sit either side of any window, and a group must
    never be left half updated. Only a few columns are read, so this stays
    small however long the history is, and a row is written only when its
    group or its flag changes.

    The athlete's choices are read and handed to the rules. They are never
    written here: a choice is the athlete's to make and to take back.
    """
    said = {
        activity_id: (choice, chosen_at)
        for activity_id, choice, chosen_at in session.execute(
            select(DedupChoice.activity_id, DedupChoice.choice, DedupChoice.chosen_at)
            .join(Activity, Activity.id == DedupChoice.activity_id)
            .where(Activity.athlete_id == athlete_id)
        )
    }
    rows = session.execute(
        select(
            Activity.id,
            Activity.sport,
            Activity.type,
            Activity.start_time,
            Activity.elapsed_seconds,
            Activity.indoor,
            Activity.measured_power,
            Activity.average_heartrate,
            Activity.origin,
            without_recording().label("without_recording"),
            # When the activity reached Intervals.icu, from the stored payload.
            func.jsonb_extract_path_text(Activity.raw, "created").label("created"),
            Activity.deleted_at,
            Activity.dedup_group_id,
            Activity.is_canonical,
        ).where(Activity.athlete_id == athlete_id)
    ).all()

    verdicts = find_duplicates(
        Recording(
            id=row.id,
            sport=row.sport,
            type=row.type,
            start=row.start_time,
            seconds=row.elapsed_seconds,
            trainer_power=bool(row.indoor and row.measured_power),
            heart_rate=row.average_heartrate is not None,
            arrived=_arrival(row.created),
            intervals=row.origin == INTERVALS,
            alone=said.get(row.id, _NOTHING)[0] == ALONE,
            preferred_at=_preferred(said.get(row.id, _NOTHING)),
            recording=not row.without_recording,
        )
        for row in rows
        # A deleted activity is no longer anyone's copy, and nothing is its copy.
        if row.deleted_at is None
    )
    for row in rows:
        verdict = verdicts.get(row.id, _ALONE)
        if (row.dedup_group_id, row.is_canonical) != (verdict.group_id, verdict.is_canonical):
            session.execute(
                update(Activity)
                .where(Activity.id == row.id)
                .values(dedup_group_id=verdict.group_id, is_canonical=verdict.is_canonical)
            )


def say(session: Session, activity_id: uuid.UUID, choice: str | None, *, now: datetime) -> None:
    """Store what the athlete says about one recording, or take it back with None.

    The caller owns the transaction, and marks the copies again afterwards.
    Saying it again moves its time forward: between two recordings chosen
    to count, the one spoken about last has the last word.
    """
    stored = session.scalars(
        select(DedupChoice).where(DedupChoice.activity_id == activity_id)
    ).one_or_none()
    if choice is None:
        if stored is not None:
            session.delete(stored)
    elif stored is None:
        session.add(DedupChoice(activity_id=activity_id, choice=choice, chosen_at=now))
    else:
        stored.choice = choice
        stored.chosen_at = now


def count_duplicates(session: Session, athlete_id: uuid.UUID | None) -> int:
    """How many of the athlete's activities are set aside because another copy counts."""
    return session.scalars(
        select(func.count())
        .select_from(Activity)
        .where(
            Activity.athlete_id == athlete_id,
            Activity.deleted_at.is_(None),
            Activity.is_canonical.is_(False),
        )
    ).one()


def _arrival(created: str | None) -> datetime | None:
    """Intervals.icu's `created` time, or None when it is missing or unreadable."""
    try:
        arrived = datetime.fromisoformat(created or "")
    except ValueError:
        return None
    # Without an offset it cannot be compared with the others.
    return arrived if arrived.tzinfo is not None else None
