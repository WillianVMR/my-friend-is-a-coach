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


def sport_of(activity_type: str) -> str:
    """bike, run, swim or other."""
    return _SPORTS.get(activity_type, "other")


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
