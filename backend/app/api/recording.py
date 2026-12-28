"""One activity's stored recording, thinned so that its page can draw it (spec 4.1, 16).

It reads stored rows, writes nothing and asks Intervals.icu nothing. The rules:

1. **Whose.** The session's athlete's, as the detail of an activity
   (`app.api.activities`): no athlete, another athlete's activity, one gone from
   Intervals.icu and one never stored are all not found, with the same sentence. A copy
   set aside is found, and drawn.
2. **The state.** `refused` when Intervals.icu refused the recording; else `not_fetched`
   when it is still to be fetched, which a changed activity's is again, so the old one
   still stored is not drawn; else `none` when there is nothing to draw: no time channel,
   an empty one, or no power, heart rate, pace nor altitude of rule 4; else `drawn`. The
   channels are read only for the last two.
3. **The channels** are read in one query and thinned by `app.adaptation.thinned.thin`,
   to at most its 600 points. One not as long as the time channel is left out.
4. **What is drawn.** Power on a bike ride whose power was measured (decision D3); pace on
   a run that moved; heart rate on any sport; altitude on any sport but a swim, unless
   indoors; distance, the last reading of each point, whenever there is one. Each only
   with a reading, and null otherwise.
5. **Rounding** is `nearest_whole`'s, after the thinning.
6. **Power is drawn as recorded**, a flagged spike too: a flag changes no number here. The
   power axis ends at the highest sample at or under the ceiling of the spike check.
7. **A heart rate** missing or under the floor of the stream checks is no reading.
8. **A pace** is 1000 over a speed, null for a point with no reading or standing still:
   the mean speed's, and the highest speed's as the fastest. The pace axis ends, on its
   slow side, at one and a half times the pace of the mean speed of the seconds that moved.
9. **The flags** are the detail's own.
10. **The planned work.** A drawn recording of an activity that carried out a key session
   says each of its work steps as found on it (`app.api.matched.recording_work`), from the
   channels of rule 3 with no other read of them, and with the pair the detail names on
   the route's clock. Null for any other.

`drawn` is all the arithmetic (rules 4 to 8), pure: no database and no clock. It answers
the response's own model, so it stands here rather than beside the thinning.
"""

import math
import uuid
from collections.abc import Mapping, Sequence
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptation.measured import laid, on_seconds
from app.adaptation.reads import channels
from app.adaptation.thinned import thin
from app.api.activities import NOT_FOUND, FlaggedStretch, flagged_stretches
from app.api.matched import WORK_UNMEASURED, RecordingWork, recording_work
from app.athlete.quality import HEART_RATE_FLOOR, POWER_CEILING_WATTS
from app.athlete.thresholds import today_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Activity, Athlete
from app.db.session import get_session
from app.ingestion.sport import Sport
from app.planner.targets import nearest_whole
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/activities", tags=["activities"], dependencies=[Depends(require_session)]
)

# Why nothing is drawn, beside `WORK_UNMEASURED`'s sentence of a recording not fetched yet.
NO_RECORDING = "This activity has no recording."
REFUSED = "Intervals.icu did not give this activity's recording."

# The stored channels a chart is made of (`app.ingestion.streams.CHANNELS`).
CHANNELS_DRAWN = ("time", "power", "heart_rate", "speed", "distance", "altitude")

# Where the pace axis ends on its slow side, as a share of the pace of the mean speed of the
# seconds that moved: a stop or a walk must not flatten the chart. A slower point is drawn on
# the edge, and the text gives its real number. A default no source gives, chosen by the checker
# after seeing a run drawn on 2026-12-23.
SLOW_END = 1.5


class PowerDrawn(BaseModel):
    """Measured power, in whole watts, as recorded."""

    mean: list[int | None]
    # The highest sample of each point.
    highest: list[int | None]
    # Where the power axis ends: the highest sample that is no spike. A point above it is
    # drawn on the edge. Null when every sample is a spike.
    axis_highest: int | None


class HeartRateDrawn(BaseModel):
    """Heart rate, in whole beats per minute."""

    mean: list[int | None]
    highest: list[int | None]


class PaceDrawn(BaseModel):
    """A run's pace as recorded, in whole seconds per kilometre."""

    # From each point's mean speed; null where it stood still.
    mean: list[int | None]
    # From each point's highest speed.
    fastest: list[int | None]
    # Where the pace axis ends on its slow side: one and a half times the pace
    # of the seconds that moved.
    axis_slowest: int


class Recording(BaseModel):
    """An activity's recording as a chart draws it. Every list of a drawn one is as long
    as `seconds`, null where a point has no reading, as in a pause."""

    state: Literal["drawn", "not_fetched", "refused", "none"]
    # Why nothing is drawn. Null when drawn.
    sentence: Sentence | None
    # The stretches the stream checks flagged, as the detail gives them. Empty unless drawn.
    flags: list[FlaggedStretch]
    # What one point stands for. 1 unless drawn.
    point_seconds: int
    # Where each point starts on the recording's clock, pauses included.
    seconds: list[int]
    # Whole metres reached by the end of each point.
    distance_m: list[int | None] | None
    power: PowerDrawn | None
    heart_rate: HeartRateDrawn | None
    pace: PaceDrawn | None
    # Whole metres, the mean of each point.
    altitude: list[int | None] | None
    # The work of the key session the activity carried out, step by step. Null unless drawn,
    # and for an activity that carried out no key session with a work step.
    work: RecordingWork | None


@router.get(
    "/{activity_id}/recording", responses={404: {"description": "No such activity is stored"}}
)
def get_recording(
    activity_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Recording:
    """One activity's recording, thinned to at most 600 points for its page to draw, or why
    there is nothing to draw; with the planned work found on it."""
    if athlete is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    found = session.execute(
        select(
            Activity.sport,
            Activity.local_date,
            Activity.measured_power,
            Activity.indoor,
            Activity.streams_error,
            Activity.streams_fetched_at,
        ).where(
            Activity.id == activity_id,
            Activity.athlete_id == athlete.id,
            Activity.deleted_at.is_(None),
        )
    ).one_or_none()
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    if found.streams_error is not None:
        return _not_drawn("refused", REFUSED)
    if found.streams_fetched_at is None:
        return _not_drawn("not_fetched", WORK_UNMEASURED["not_fetched"])
    stored = channels(session, activity_id, CHANNELS_DRAWN)
    recording = drawn(
        stored,
        sport=found.sport,
        measured_power=found.measured_power,
        indoor=found.indoor,
    )
    if recording is None:
        return _not_drawn("none", NO_RECORDING)
    recording.flags = flagged_stretches(session, activity_id)
    recording.work = recording_work(
        session,
        athlete,
        activity_id,
        found.local_date,
        today=today_of(athlete, request.app.state.clock()),
        measured_power=found.measured_power is True,
        indoor=found.indoor,
        stored=stored,
        flagged=[(one.start_seconds, one.end_seconds) for one in recording.flags],
    )
    return recording


def _not_drawn(state: Literal["not_fetched", "refused", "none"], sentence: str) -> Recording:
    return Recording(
        state=state,
        sentence=sentence,
        flags=[],
        point_seconds=1,
        seconds=[],
        distance_m=None,
        power=None,
        heart_rate=None,
        pace=None,
        altitude=None,
        work=None,
    )


def drawn(
    stored: Mapping[str, Sequence[float]],
    *,
    sport: Sport,
    measured_power: bool | None,
    indoor: bool | None,
) -> Recording | None:
    """The recording as drawn, without its flags and its planned work; None when there is
    nothing to draw.

    `stored` are the stored channels, decoded (NaN for a missing sample), the time channel
    among them."""
    time = stored.get("time")
    if not time:
        return None
    used = {
        name: samples
        for name, samples in stored.items()
        if name in CHANNELS_DRAWN and name != "time" and len(samples) == len(time)
    }
    if "heart_rate" in used:
        # A missing sample stays missing: no comparison with NaN holds.
        used["heart_rate"] = [
            sample if sample >= HEART_RATE_FLOOR else math.nan for sample in used["heart_rate"]
        ]
    thinned = thin(time, used)
    # A channel with no reading at any point is as one not stored.
    read = {
        name: channel
        for name, channel in thinned.channels.items()
        if any(one is not None for one in channel.mean)
    }

    power = heart_rate = pace = altitude = None
    if "power" in read and sport == "bike" and measured_power is True:
        real = [sample for sample in used["power"] if sample <= POWER_CEILING_WATTS]
        power = PowerDrawn(
            mean=_whole(read["power"].mean),
            highest=_whole(read["power"].highest),
            axis_highest=nearest_whole(max(real)) if real else None,
        )
    if "heart_rate" in read:
        heart_rate = HeartRateDrawn(
            mean=_whole(read["heart_rate"].mean), highest=_whole(read["heart_rate"].highest)
        )
    if "speed" in read and sport == "run":
        moving = [speed for speed in laid(used["speed"], on_seconds(time)) if speed > 0]
        if moving:
            pace = PaceDrawn(
                mean=_paces(read["speed"].mean),
                fastest=_paces(read["speed"].highest),
                axis_slowest=nearest_whole(SLOW_END * 1000 / (sum(moving) / len(moving))),
            )
    if "altitude" in read and sport != "swim" and indoor is not True:
        altitude = _whole(read["altitude"].mean)
    if power is None and heart_rate is None and pace is None and altitude is None:
        return None
    return Recording(
        state="drawn",
        sentence=None,
        flags=[],
        point_seconds=thinned.point_seconds,
        seconds=list(thinned.seconds),
        distance_m=_whole(read["distance"].last) if "distance" in read else None,
        power=power,
        heart_rate=heart_rate,
        pace=pace,
        altitude=altitude,
        work=None,
    )


def _whole(values: Sequence[float | None]) -> list[int | None]:
    return [None if value is None else nearest_whole(value) for value in values]


def _paces(speeds: Sequence[float | None]) -> list[int | None]:
    """Each speed, in metres per second, as a pace (rule 8)."""
    return [
        None if speed is None or speed <= 0 else nearest_whole(1000 / speed) for speed in speeds
    ]
