"""Made-up Intervals.icu responses.

Shaped after the API's OpenAPI document (https://intervals.icu/api/v1/docs), with
invented values. Real responses hold personal and health data and never go into
the repository (spec 1.4).
"""

from typing import Any

ATHLETE: dict[str, Any] = {
    "id": "i0001",
    "name": "Test Athlete",
    "timezone": "America/Sao_Paulo",
    "sex": "M",
    "sportSettings": [],
}

TRAINER_RIDE: dict[str, Any] = {
    "id": "i100001",
    "icu_athlete_id": "i0001",
    "start_date_local": "2026-11-21T07:05:12",
    "start_date": "2026-11-21T10:05:12Z",
    "type": "VirtualRide",
    "name": "Morning trainer ride",
    "moving_time": 3600,
    "elapsed_time": 3725,
    "distance": 31250.5,
    "icu_average_watts": 182,
    "icu_weighted_avg_watts": 195,
    "average_heartrate": 141,
    "icu_training_load": 62,
    # The FTP Intervals.icu used for this ride.
    "icu_ftp": 250,
    "trainer": True,
    "device_watts": True,
    "source": "ZWIFT",
    "device_name": "Zwift",
    "external_id": "zwift-123456",
    "file_type": "fit",
    # When the activity reached Intervals.icu.
    "created": "2026-11-21T11:07:30.000+00:00",
    "a_field_added_by_the_api_later": {"anything": 1},
}

# The same trainer ride as the watch recorded it. It started half a minute
# later and was stopped later, so it is the longer of the two. It has heart
# rate but no power, and reached Intervals.icu after Zwift's.
WATCH_COPY_OF_TRAINER_RIDE: dict[str, Any] = {
    "id": "i100003",
    "icu_athlete_id": "i0001",
    "start_date_local": "2026-11-21T07:05:40",
    "start_date": "2026-11-21T10:05:40Z",
    "type": "Ride",
    "name": "Indoor Cycling",
    "moving_time": 3590,
    "elapsed_time": 3790,
    "distance": 0.0,
    "icu_average_watts": None,
    "icu_weighted_avg_watts": None,
    "average_heartrate": 139,
    "icu_training_load": 58,
    "trainer": True,
    "device_watts": False,
    "source": "GARMIN_CONNECT",
    "device_name": "Garmin fenix 6",
    "file_type": "fit",
    "created": "2026-11-21T11:20:00.000+00:00",
}

# An outdoor ride with heart rate only: no power fields at all.
OUTDOOR_RIDE: dict[str, Any] = {
    "id": "i100002",
    "start_date_local": "2026-11-22T08:30:00",
    "start_date": "2026-11-22T11:30:00Z",
    "type": "Ride",
    "name": "Long ride",
    "moving_time": 9000,
    "elapsed_time": 9900,
    "distance": 71000.0,
    "icu_average_watts": None,
    "icu_weighted_avg_watts": None,
    "average_heartrate": 133,
    "icu_training_load": 118,
    "trainer": False,
    "device_watts": False,
    "source": "GARMIN_CONNECT",
    "device_name": "Garmin fenix 6",
}

# A pool swim, with the threshold pace Intervals.icu used, a speed in metres
# per second, and its load from pace.
POOL_SWIM: dict[str, Any] = {
    "id": "i100004",
    "start_date_local": "2026-11-20T06:30:00",
    "start_date": "2026-11-20T09:30:00Z",
    "type": "Swim",
    "name": "Pool swim",
    "moving_time": 2400,
    "elapsed_time": 3100,
    "distance": 2150.0,
    "average_heartrate": 128,
    "icu_training_load": 41,
    "threshold_pace": 1.0869565217391304,
    "pace_load": 38.7,
    "trainer": False,
    "source": "GARMIN_CONNECT",
    "device_name": "Garmin fenix 6",
}

# A run whose threshold pace and pace load came as whole numbers.
EASY_RUN: dict[str, Any] = {
    "id": "i100005",
    "start_date_local": "2026-11-19T06:00:00",
    "start_date": "2026-11-19T09:00:00Z",
    "type": "Run",
    "name": "Easy run",
    "moving_time": 2700,
    "elapsed_time": 2760,
    "distance": 8100.0,
    "average_heartrate": 140,
    "icu_training_load": 45,
    "threshold_pace": 4,
    "pace_load": 47,
    "trainer": False,
    "source": "GARMIN_CONNECT",
    "device_name": "Garmin fenix 6",
}

# What the API returns for an activity that reached Intervals.icu through Strava.
STRAVA_STUB: dict[str, Any] = {
    "id": "9000000001",
    "icu_athlete_id": "i0001",
    "start_date_local": "2026-11-20T18:00:00",
    "source": "STRAVA",
    "_note": "STRAVA activities are not available via the API",
}

# Our guess at what the API may return for an activity from Garmin once it no longer
# passes Garmin's data on: nobody has seen one (**Verify**, spec 7.4). It has a type,
# which a Strava stub has not, and no duration.
GARMIN_STUB: dict[str, Any] = {
    "id": "i100002",  # the id of OUTDOOR_RIDE, so it names a stored activity
    "start_date_local": "2026-11-22T08:30:00",
    "type": "Ride",
    "source": "GARMIN_CONNECT",
}

WELLNESS_DAY: dict[str, Any] = {
    "id": "2026-11-21",
    "restingHR": 47,
    "hrv": 68.5,
    "hrvSDNN": None,
    "sleepSecs": 27000,
    "sleepScore": 81.0,
    "ctl": 55.2,
    "atl": 61.7,
    "rampRate": 1.4,
    "ctlLoad": 62.0,
    "atlLoad": 62.0,
    "weight": 72.4,
    "updated": "2026-11-21T08:00:00.000+00:00",
}

# A day on which the watch recorded nothing.
WELLNESS_EMPTY_DAY: dict[str, Any] = {"id": "2026-11-22", "ctl": 56.0, "atl": 65.1}

STREAMS: list[dict[str, Any]] = [
    {
        "type": "watts",
        "name": None,
        "data": [0, 120, 180, None, 200],
        "valueTypeIsArray": False,
        "allNull": False,
        "custom": False,
    },
    {"type": "heartrate", "data": [100, 101, 103, 104, 106]},
]

# Every stream of the trainer ride, cut down to five samples. The recording was
# paused between the third and the fourth, and one power sample is missing.
# Positions come as two lists: latitudes in `data`, longitudes in `data2`.
TRAINER_RIDE_STREAMS: list[dict[str, Any]] = [
    {"type": "time", "data": [0, 1, 2, 63, 64]},
    {"type": "watts", "data": [0, 120, 180, None, 200]},
    {"type": "heartrate", "data": [100, 101, 103, 104, 106]},
    {"type": "cadence", "data": [0, 80, 85, 86, 88]},
    {"type": "velocity_smooth", "data": [0.0, 5.21, 7.4, 7.9, 8.333]},
    {"type": "distance", "data": [0.0, 5.2, 12.6, 20.5, 28.83]},
    {"type": "altitude", "data": [12.0, 12.0, 12.2, 12.4, 12.4]},
    {"type": "torque", "data": [0, 14, 20, None, 22]},
    {"type": "temp", "data": [21, 21, 21, 21, 21]},
    {
        "type": "latlng",
        "data": [0.0001, 0.0002, 0.0003, 0.0004, 0.0005],
        "data2": [0.0011, 0.0012, 0.0013, 0.0014, 0.0015],
    },
]

# A ride recorded by the watch: no power, and samples at uneven steps.
OUTDOOR_RIDE_STREAMS: list[dict[str, Any]] = [
    {"type": "time", "data": [0, 3, 9, 10, 16]},
    {"type": "heartrate", "data": [95, 99, 110, 112, 118]},
    {"type": "velocity_smooth", "data": [0.0, 4.1, 6.3, 6.5, 7.02]},
    {"type": "distance", "data": [0.0, 12.3, 50.1, 56.6, 98.7]},
    {"type": "altitude", "data": [760.2, 760.4, 761.0, 761.0, 762.6]},
]

# Best power of each ride in a date range, at the durations that were asked for.
ACTIVITY_POWER_CURVES: dict[str, Any] = {
    "after_kj": 0,
    "secs": [5, 60, 300, 1200, 3600],
    "curves": [
        {
            "id": "i100001",
            "start_date_local": "2026-11-21T07:05:12",
            "weight": 72.4,
            # No hour-long value: the ride was shorter than that.
            "watts": [603, 395, 300, 251, None],
        },
        {"id": "i100002", "start_date_local": "2026-11-22T08:30:00", "watts": []},
    ],
}

# A planned workout on the athlete's calendar, as the events calls return it.
EVENT: dict[str, Any] = {
    "id": 4201,
    "uid": "00000000-0000-4000-8000-000000000001",
    "external_id": "made-up-session-0001",
    "oauth_client_id": 9001,
    "athlete_id": "i0001",
    "category": "WORKOUT",
    "type": "Ride",
    "name": "Invented tempo session",
    "description": "- 10m 55%\n- 3x8m 88%\n- 10m 50%",
    "start_date_local": "2027-02-01T07:00:00",
    "end_date_local": None,
    "indoor": True,
    "moving_time": 3600,
    "icu_training_load": 64,
    "color": None,
    "updated": "2026-12-02T10:15:00.000+00:00",
    "a_field_added_by_the_api_later": {"anything": 1},
}

# A note: what a list asked for with `fields` looks like, nulls left out.
NOTE_EVENT: dict[str, Any] = {
    "id": 4202,
    "category": "NOTE",
    "name": "Invented note",
    "start_date_local": "2027-02-02T00:00:00",
}

# What a bulk delete answers.
BULK_DELETED: dict[str, Any] = {"eventsDeleted": 2}

SPORT_SETTINGS: list[dict[str, Any]] = [
    {
        "id": 11,
        "types": ["Ride", "VirtualRide"],
        "ftp": 250,
        "indoor_ftp": 245,
        "lthr": 165,
        "max_hr": 188,
        "threshold_pace": None,
        "power_zones": [55, 75, 90, 105, 120, 150, 999],
        "hr_zones": [135, 150, 157, 164, 169, 174, 188],
    },
    {
        "id": 12,
        "types": ["Run"],
        "ftp": None,
        "lthr": 172,
        "max_hr": 192,
        "threshold_pace": 4.1,
        "pace_units": "MINS_KM",
        # A field the schema does not read, for the names the check prints.
        "pace_zones": [77.5, 87.7, 94.3, 100, 103.4, 111.5, 999],
    },
    {
        "id": 13,
        "types": ["Swim"],
        "ftp": None,
        "lthr": None,
        "threshold_pace": 1.18,
        "pace_units": "SECS_100M",
        # A field the schema does not read, for the names the check prints.
        "warmup_time": 600,
    },
]

# --- a pool swim's intervals (stage 5, step A3) -------------------------------------------
# Made-up swims and the intervals Intervals.icu might draw in them: what a pool
# swim's intervals are is not known, so each shape the probe has to tell apart
# has a swim of its own.


def interval(
    distance: float | None,
    moving_time: float | None,
    *,
    kind: str | None = "WORK",
    label: str | None = None,
    **more: Any,
) -> dict[str, Any]:
    """One made-up interval, its kind (WORK, RECOVERY) as `type`."""
    return {
        "type": kind,
        "label": label,
        "distance": distance,
        "moving_time": moving_time,
        "elapsed_time": None if moving_time is None else moving_time + 7,
        "average_speed": None if not moving_time or not distance else distance / moving_time,
        "start_index": 13,
        "end_index": 13 + int(moving_time or 0),
        **more,
    }


def swim(activity_id: str, start: str, distance: float | None, **record: Any) -> dict[str, Any]:
    """One made-up pool swim as the activity list gives it."""
    return {
        "id": activity_id,
        "start_date_local": start,
        "type": "Swim",
        "name": "Invented pool swim",
        "moving_time": 1777,
        "elapsed_time": 2333,
        "distance": distance,
        "source": "GARMIN_CONNECT",
        **record,
    }


# Its intervals are its lengths: four lengths of a 25 m pool, while the watch
# counted two laps.
SWIM_LAPS_AS_LENGTHS = swim(
    "i700001",
    "2026-11-21T06:31:00",
    100.0,
    pool_length=25.0,
    lengths=4,
    icu_lap_count=2,
)
INTERVALS_AS_LENGTHS: dict[str, Any] = {
    "id": "i700001",
    "analyzed": "2026-11-21T07:13:00Z",
    "icu_intervals": [
        interval(25.0, 23.4, average_heartrate=131),
        interval(25.0, 24.1),
        interval(25.0, 24.7),
        interval(25.0, 23.9),
    ],
    "icu_groups": [],
}

# Its intervals are the sets the athlete swam, with a rest between them that
# covers no distance and has no moving time; the watch's laps are the same.
SWIM_LAPS_AS_SETS = swim(
    "i700002",
    "2026-11-19T06:32:00",
    1450.0,
    pool_length=25.0,
    lengths=58,
    icu_lap_count=7,
)
INTERVALS_AS_SETS: dict[str, Any] = {
    "id": "i700002",
    "analyzed": "2026-11-19T07:44:00Z",
    "icu_intervals": [
        interval(400.0, 377.3, label="Invented set label"),
        interval(0.0, 0, kind="RECOVERY"),
        interval(200.0, 183.6, label="Invented set label"),
        interval(0.0, 0, kind="RECOVERY"),
        interval(400.0, 379.9, label="Invented set label"),
        interval(0.0, 0, kind="RECOVERY"),
        interval(450.0, 431.2, label="Invented set label"),
    ],
    "icu_groups": [{"id": "invented-group", "count": 3}],
}

# One interval over the whole swim, its distance a little off the swim's and
# not a whole number of the 50 m pool's lengths.
SWIM_ONE_INTERVAL = swim(
    "i700003",
    "2026-11-17T06:33:00",
    1000.0,
    pool_length=50.0,
    lengths=20,
    icu_lap_count=1,
)
INTERVALS_ONE: dict[str, Any] = {
    "id": "i700003",
    "analyzed": "2026-11-17T07:55:00Z",
    "icu_intervals": [interval(987.5, 1111.0)],
    "icu_groups": None,
}

# No interval at all; its pool length came as text, and its lap count is zero.
SWIM_NO_INTERVALS = swim(
    "i700004",
    "2026-11-15T06:34:00",
    750.0,
    pool_length="25m",
    icu_lap_count=0,
)
INTERVALS_NONE: dict[str, Any] = {
    "id": "i700004",
    "analyzed": None,
    "icu_intervals": [],
    "icu_groups": [],
}

# A swim whose intervals the API refuses.
SWIM_REFUSED = swim("i700005", "2026-11-13T06:35:00", 1200.0, pool_length=25.0)

# Not asked: a swim in open water, and a ride.
OPEN_WATER_SWIM: dict[str, Any] = {
    **swim("i700006", "2026-11-20T07:36:00", 1900.0),
    "type": "OpenWaterSwim",
}

# --- positions (P4a) ----------------------------------------------------------------------
# Every coordinate is invented and tiny; none is a place where anybody trains.

# Latitudes and longitudes as two lists, one half missing at one sample, both at another.
POSITIONS_TWO_LISTS: list[dict[str, Any]] = [
    {"type": "time", "data": [0, 1, 2, 3, 4]},
    {
        "type": "latlng",
        "data": [0.0001, None, 0.0003, None, 0.0005],
        "data2": [0.0011, 0.0012, 0.0013, None, 0.0015],
    },
]

# A pair a sample: one with a half missing, one with both, and a sample with no pair.
POSITIONS_PAIRS: list[dict[str, Any]] = [
    {"type": "time", "data": [0, 1, 2, 3]},
    {"type": "latlng", "data": [[0.0021, 0.0031], [0.0022, None], [None, None], None]},
]

# Fewer positions than time samples.
POSITIONS_FEWER: list[dict[str, Any]] = [
    {"type": "time", "data": [0, 1, 2]},
    {"type": "latlng", "data": [0.0041, 0.0042], "data2": [0.0051, 0.0052]},
]

# Three positions of exactly 0 and 0, one of them of a -0.0 and an integer. Two have one half
# of 0, and one has its other half missing.
POSITIONS_ZEROS_TWO_LISTS: list[dict[str, Any]] = [
    {"type": "time", "data": [0, 1, 2, 3, 4, 5, 6]},
    {
        "type": "latlng",
        "data": [0.0, 0.0, 0, 0.0, 0.0083, 0, 0.0085],
        "data2": [0.0, 0.0, -0.0, 0.0093, 0, None, 0.0095],
    },
]

# Two such positions, one of them of integers, beside one with one half of 0 and a hole.
POSITIONS_ZEROS_PAIRS: list[dict[str, Any]] = [
    {"type": "time", "data": [0, 1, 2, 3]},
    {"type": "latlng", "data": [[0, 0], [0.0, 0.0086], None, [0.0, 0.0]]},
]

# A shape nobody described, with a key made of a value.
POSITIONS_OTHER_SHAPE: list[dict[str, Any]] = [
    {"type": "time", "data": [0, 1]},
    {
        "type": "latlng",
        "name": "Invented stream name",
        "data": [{"lat": 0.0061, "lng": 0.0071}, {"lat": 0.0062, "0.0072": True}],
    },
]

POSITIONS_NONE: list[dict[str, Any]] = [{"type": "time", "data": [0, 1, 2]}]
