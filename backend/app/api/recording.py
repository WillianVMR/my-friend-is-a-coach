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
11. **The climbs** of a drawn bike ride or run, unless indoors, are found by
   `app.adaptation.ascents` on the channels of rule 3, with no other read of them, worked
   out here and stored nowhere. Null for any other, and where there is no road with an
   altitude to look for them on; an empty list when there is one and it holds none. A
   climb says power by rule 4's condition and pace on a run alone. Each number is rounded
   once, by `nearest_whole`, from the climb's own: the gradient to a tenth of a percent, a
   half going up. So a gain and the two altitudes beside it may differ by a metre, and so
   may a length and the two distances.
12. **The gradient** of a point, wherever the altitude of rule 4 is drawn and there is a road
   to read it on, is the slope of the grade factor's profile (`app.athlete.grade`, its own
   functions) over its `WINDOW_M` metres centred on the distance the point reached, before
   that distance is rounded. Towards the two ends of the road the window is held inside it.
   It is as read, nothing cut off, in whole percent, a half going up: 2.5 is 3 and -2.5 is
   -2. A point without a distance has none. Null as a whole without a distance or where the
   profile is shorter than the window; when it is not null, the altitude and the distance
   are not either.
13. **The route is offered** on a drawn recording by `offers_route` alone: of an activity
   that may have one, which `no_route` decides here and in the route's own read
   (`app.api.route`), one from Intervals.icu, outdoors and not in a pool, or on a virtual
   road wherever it was ridden or run; and that has a stored distance above 0, so that
   strength work or yoga is not offered one. Whether it has positions is not known before it
   is asked for.

`drawn` is the arithmetic of rules 4 to 8 and 12, with `gradients` for the last, and
`recording_climbs` that of rule 11, all pure: no database and no clock. They answer the
response's own models, so they stand here rather than beside the thinning.
"""

import math
import uuid
from collections.abc import Mapping, Sequence
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptation.ascents import MIN_GRADIENT, MIN_LENGTH_M, Ascent, ascents, climb_rate
from app.adaptation.measured import laid, on_seconds
from app.adaptation.reads import channels
from app.adaptation.thinned import thin
from app.api.activities import NOT_FOUND, FlaggedStretch, flagged_stretches
from app.api.matched import WORK_UNMEASURED, RecordingWork, recording_work, touches
from app.athlete import grade
from app.athlete.quality import HEART_RATE_FLOOR, POWER_CEILING_WATTS
from app.athlete.thresholds import today_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Activity, Athlete
from app.db.session import get_session
from app.ingestion.origin import INTERVALS
from app.ingestion.sport import Sport, is_pool_swim, is_virtual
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


class ClimbRow(BaseModel):
    """One climb of the road, as its recording holds it."""

    # Whole seconds on the recording's clock, as `Recording.seconds` and the flags count.
    starts_at: int
    ends_at: int
    # `ends_at` less `starts_at`: on the clock, a pause counted.
    seconds: int
    # Whole metres, the gain from its start to its top.
    length_m: int
    gain_m: int
    # Whole metres along the recording's distance, for the mark on the profile.
    start_distance_m: int
    end_distance_m: int
    # The gain over the length, to one decimal.
    gradient_percent: float
    # Whole metres climbed per hour of the clock.
    climb_rate_m_per_h: int
    # Whole metres at its start and at its top, for the mark on the chart.
    from_altitude_m: int
    to_altitude_m: int
    # Whole beats per minute. Null without a reading, as the two below.
    heart_rate: int | None
    # Whole watts; a bike ride whose power was measured only.
    power: int | None
    # Whole seconds per kilometre; a run only.
    pace: int | None
    # Whether its span touches a stretch a stream check flagged.
    flagged: bool


class RecordingClimbs(BaseModel):
    """The climbs of an outdoor ride or run, and the least a climb is."""

    # In order. Empty when the road has none.
    climbs: list[ClimbRow]
    # The two least numbers of the rule, for the page to say them.
    min_length_m: int
    min_gradient_percent: int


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
    # Whole percent, a descent below 0: the slope of the road around the distance each point
    # reached. Null where the altitude or the distance is, and on a road too short for it.
    gradient_percent: list[int | None] | None
    # The metres a gradient is read over. Given exactly when the gradients are.
    gradient_window_m: int | None
    # The work of the key session the activity carried out, step by step. Null unless drawn,
    # and for an activity that carried out no key session with a work step.
    work: RecordingWork | None
    # The climbs of the road. Null unless drawn, on a sport other than a bike ride or a run,
    # indoors, and without a road and its altitude to look for them on.
    climbs: RecordingClimbs | None
    # Whether the page offers to ask for the route (`GET /activities/{id}/route`). False
    # unless drawn, and for an activity that can have none.
    route_offered: bool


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
    there is nothing to draw; with the planned work found on it and the climbs of its road."""
    if athlete is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    found = session.execute(
        select(
            Activity.origin,
            Activity.type,
            Activity.sport,
            Activity.local_date,
            Activity.measured_power,
            Activity.indoor,
            Activity.distance_m,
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
    flagged = [(one.start_seconds, one.end_seconds) for one in recording.flags]
    recording.work = recording_work(
        session,
        athlete,
        activity_id,
        found.local_date,
        today=today_of(athlete, request.app.state.clock()),
        measured_power=found.measured_power is True,
        indoor=found.indoor,
        stored=stored,
        flagged=flagged,
    )
    recording.climbs = recording_climbs(
        stored,
        sport=found.sport,
        measured_power=found.measured_power,
        indoor=found.indoor,
        flagged=flagged,
    )
    recording.route_offered = offers_route(
        origin=found.origin,
        activity_type=found.type,
        indoor=found.indoor,
        distance_m=found.distance_m,
    )
    return recording


def no_route(
    *, origin: str, activity_type: str | None, indoor: bool | None
) -> Literal["not_from_intervals", "indoors"] | None:
    """Why an activity can have no route, by its stored columns; None when it may (rule 13).

    One whose `indoor` is not known counts as outdoors, as for its altitude, its climbs and a
    run's grade factor (`app.athlete.compute`). A swim in a pool is answered as indoors. A
    workout on a virtual road, such as Zwift's, may have one though it was indoors: its
    positions are that road's. Only the route asks this; what else `indoor` decides holds.
    """
    if origin != INTERVALS:
        return "not_from_intervals"
    if is_virtual(activity_type):
        return None
    if indoor is True or is_pool_swim(activity_type):
        return "indoors"
    return None


def offers_route(
    *, origin: str, activity_type: str | None, indoor: bool | None, distance_m: float | None
) -> bool:
    """Whether the page of a drawn recording offers its route, by stored columns (rule 13)."""
    may_have_one = no_route(origin=origin, activity_type=activity_type, indoor=indoor) is None
    return may_have_one and distance_m is not None and distance_m > 0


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
        gradient_percent=None,
        gradient_window_m=None,
        work=None,
        climbs=None,
        route_offered=False,
    )


def drawn(
    stored: Mapping[str, Sequence[float]],
    *,
    sport: Sport,
    measured_power: bool | None,
    indoor: bool | None,
) -> Recording | None:
    """The recording as drawn, without its flags, its planned work, its climbs and whether its
    route is offered; None when there is nothing to draw.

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
    gradient = None
    if altitude is not None and "distance" in read:
        gradient = gradients(read["distance"].last, time, used["distance"], used["altitude"])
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
        gradient_percent=gradient,
        gradient_window_m=None if gradient is None else grade.WINDOW_M,
        work=None,
        climbs=None,
        route_offered=False,
    )


def gradients(
    reached: Sequence[float | None],
    time: Sequence[float],
    distance: Sequence[float],
    altitude: Sequence[float],
) -> list[int | None] | None:
    """The road's gradient at each distance reached (rule 12); None without a profile."""
    profile = grade.profile_of(grade.rises_of(time, distance, altitude), grade.WINDOW_M)
    if profile is None:
        return None
    return [
        None
        if point is None
        else nearest_whole(grade.slope_at(*profile, point, grade.WINDOW_M) * 100)
        for point in reached
    ]


def recording_climbs(
    stored: Mapping[str, Sequence[float]],
    *,
    sport: Sport,
    measured_power: bool | None,
    indoor: bool | None,
    flagged: Sequence[tuple[float, float]],
) -> RecordingClimbs | None:
    """The climbs of the recording (rule 11), None where they are not looked for.

    `stored` as `drawn` takes them; `flagged` the stretches a stream check flagged.
    """
    if sport not in ("bike", "run") or indoor is True:
        return None
    time = stored.get("time", ())
    used = {name: samples for name, samples in stored.items() if len(samples) == len(time)}
    if "distance" not in used or "altitude" not in used:
        return None
    found = ascents(
        time,
        used["distance"],
        used["altitude"],
        heart_rate=used.get("heart_rate"),
        power=used.get("power") if sport == "bike" and measured_power is True else None,
        speed=used.get("speed") if sport == "run" else None,
    )
    if found is None:
        return None
    return RecordingClimbs(
        climbs=[climb_row(one, flagged) for one in found],
        min_length_m=MIN_LENGTH_M,
        min_gradient_percent=nearest_whole(MIN_GRADIENT * 100),
    )


def climb_row(ascent: Ascent, flagged: Sequence[tuple[float, float]]) -> ClimbRow:
    """One climb rounded, each number from the climb's own (rule 11)."""
    return ClimbRow(
        starts_at=ascent.starts_at,
        ends_at=ascent.ends_at,
        seconds=ascent.seconds,
        length_m=nearest_whole(ascent.length),
        gain_m=nearest_whole(ascent.gain),
        start_distance_m=nearest_whole(ascent.start_m),
        end_distance_m=nearest_whole(ascent.end_m),
        # Whole tenths of a percent, then the tenths as a percent.
        gradient_percent=nearest_whole(ascent.gradient * 1000) / 10,
        climb_rate_m_per_h=nearest_whole(climb_rate(ascent.gain, ascent.seconds)),
        from_altitude_m=nearest_whole(ascent.start_height),
        to_altitude_m=nearest_whole(ascent.top_height),
        heart_rate=_nearest(ascent.heart_rate),
        power=_nearest(ascent.power),
        pace=_nearest(ascent.pace),
        flagged=touches(ascent.starts_at, ascent.ends_at, flagged),
    )


def _nearest(value: float | None) -> int | None:
    return None if value is None else nearest_whole(value)


def _whole(values: Sequence[float | None]) -> list[int | None]:
    return [_nearest(value) for value in values]


def _paces(speeds: Sequence[float | None]) -> list[int | None]:
    """Each speed, in metres per second, as a pace (rule 8)."""
    return [
        None if speed is None or speed <= 0 else nearest_whole(1000 / speed) for speed in speeds
    ]
