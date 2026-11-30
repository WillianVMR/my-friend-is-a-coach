"""Which activities are the same workout, and which copy counts (spec 7.3).

The same workout can arrive twice: a trainer ride recorded by Zwift and by the
watch, for one. Both rows are kept. They share a group, and one of them, the
canonical one, is the copy that counts.

Everything here is a pure function of what is stored about each activity, so
running it again on the same activities gives the same answer, in whatever
order they come.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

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
    # When the activity reached Intervals.icu, if known.
    arrived: datetime | None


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


def _same_workout(first: Recording, second: Recording) -> bool:
    """Whether two recordings that share some time are copies of one workout."""
    if not first.seconds or not second.seconds or _family(first) != _family(second):
        return False
    shared = (min(_end(first), _end(second)) - max(first.start, second.start)).total_seconds()
    longer = max(first.seconds, second.seconds)
    shorter = min(first.seconds, second.seconds)
    if shared >= MIN_SHARED_OF_THE_LONGER * longer:
        return True
    return (
        abs(first.start - second.start) <= MAX_START_GAP
        and longer - shorter <= MAX_DURATION_DIFFERENCE * longer
    )


def _end(recording: Recording) -> datetime:
    return recording.start + timedelta(seconds=recording.seconds or 0)


def _family(recording: Recording) -> str:
    """Road and virtual rides are one sport. "Other" is many: there, only the same type."""
    return recording.sport if recording.sport != "other" else f"other:{recording.type}"


def _preference(recording: Recording) -> tuple[bool, bool, int, datetime, uuid.UUID]:
    """Sorts the copy to keep first: trainer power, heart rate, longer, arrived earlier.

    An unknown arrival counts as the latest. With nothing left to tell two
    copies apart, the one stored first is kept.
    """
    return (
        not recording.trainer_power,
        not recording.heart_rate,
        -(recording.seconds or 0),
        recording.arrived or _UNKNOWN_ARRIVAL,
        recording.id,
    )
