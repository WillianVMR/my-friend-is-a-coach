"""Small, pure helpers for turning Intervals.icu records into ours."""

import unicodedata
from typing import Any, Literal

# What an activity is filed under: a sport of the triathlon, or everything else.
Sport = Literal["bike", "run", "swim", "other"]

# The groups Intervals.icu's own sport settings use (spec 7.1). Anything else,
# from Pilates to kayaking, still counts for load under "other".
_SPORTS = {
    "Ride": "bike",
    "VirtualRide": "bike",
    "MountainBikeRide": "bike",
    "GravelRide": "bike",
    "TrackRide": "bike",
    "Cyclocross": "bike",
    "Run": "run",
    "VirtualRun": "run",
    "TrailRun": "run",
    "Swim": "swim",
    "OpenWaterSwim": "swim",
}


# The type Intervals.icu files a swim in a pool under. Both it and OpenWaterSwim
# are a swim; only this one swims lengths of a pool, and only its laps are read
# (stage 5, step A3). The probe of the laps and the pass that stores them both
# read it here.
POOL_SWIM = "Swim"


def sport_of(activity_type: str) -> str:
    """bike, run, swim or other."""
    return _SPORTS.get(activity_type, "other")


def is_pool_swim(activity_type: str | None) -> bool:
    """A swim in a pool: of the types that are a swim, Swim, not OpenWaterSwim.

    The record's `pool_length` is not part of the rule.
    """
    return activity_type == POOL_SWIM and sport_of(activity_type) == "swim"


def is_virtual(activity_type: str | None) -> bool:
    """Whether an activity of this type was on a virtual road, such as Zwift's: a type that
    starts with Virtual (VirtualRide, VirtualRun).

    Its positions are a made-up world's. It does not say that the workout was indoors, which
    is the record's `trainer` (stored as `indoor`).
    """
    return activity_type is not None and activity_type.startswith("Virtual")


# The types of Intervals.icu that are strength work, told apart from the other sports in
# Statistics' volume alone (spec 4.3); the Calendar names an activity by its type itself.
# Their sport stays "other", and no load, series, matching or plan reads this. A strength
# session of a file has this type too (`app.ingestion.fit`).
STRENGTH_TYPES = ("WeightTraining",)


def is_strength(activity_type: str | None) -> bool:
    """Whether an activity of this type is strength work."""
    return activity_type in STRENGTH_TYPES


def clean_text(value: str | None) -> str | None:
    """Text from a device, made safe to store and show (spec 7.4).

    Device names arrive with stray control characters. They are dropped, runs
    of whitespace become one space, and nothing left means None.
    """
    if value is None:
        return None
    kept = "".join(
        " " if char.isspace() else char
        for char in value
        if char.isspace() or unicodedata.category(char) != "Cc"
    )
    return " ".join(kept.split()) or None


def without_nul(value: Any) -> Any:
    """A JSON-like value with NUL characters removed: PostgreSQL cannot store them."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, dict):
        return {without_nul(key): without_nul(item) for key, item in value.items()}
    if isinstance(value, list):
        return [without_nul(item) for item in value]
    return value
