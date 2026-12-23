"""Invented answers of Garmin, in the shapes of its published description (spec 7.5).

Every value is made up. What a real answer carries and the client must drop, places and
names, is here too, so the tests that it is dropped mean something.
"""

import base64
import json
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Any

# What a listed workout carries and nothing of ours may keep.
NEVER_KEPT = (
    "12.3456",
    "65.4321",
    "Madeup Town",
    "Nobody At All",
    "nobody-at-all",
    "Invented loop",
    "pictures.test",
)

NEWEST = datetime(2031, 5, 20, 6, 0, tzinfo=UTC)


def jwt(claims: object) -> str:
    """A token in the form of Garmin's, holding `claims`; its signature is no signature."""

    def part(value: object) -> str:
        return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()

    return f"{part({'alg': 'none'})}.{part(claims)}.c2ln"


def listed(number: int = 1, **changes: Any) -> dict[str, Any]:
    """One item of the list; a higher number is an older workout."""
    start = NEWEST - timedelta(days=number)
    item: dict[str, Any] = {
        "activityId": 1000 + number,
        "activityUUID": "made-up-uuid",
        "activityName": "Invented loop",
        "parentId": None,
        "isParent": False,
        "startTimeLocal": f"{start + timedelta(hours=2):%Y-%m-%d %H:%M:%S}",
        "startTimeGMT": f"{start:%Y-%m-%d %H:%M:%S}",
        "beginTimestamp": int(start.timestamp() * 1000),
        "activityType": {"typeId": 1, "typeKey": "running", "parentTypeId": 17},
        "duration": 1800.0,
        "elapsedDuration": 1830.6,
        "movingDuration": 1711.7,
        "distance": 5000.0,
        "averageHR": 111.0,
        "manualActivity": False,
        "isManualActivity": False,
        "manufacturer": "MADE_UP",
        "startLatitude": 12.3456,
        "startLongitude": 65.4321,
        "endLatitude": 12.3456,
        "endLongitude": 65.4321,
        "locationName": "Madeup Town",
        "ownerFullName": "Nobody At All",
        "ownerDisplayName": "nobody-at-all",
        "ownerProfileImageUrlSmall": "https://pictures.test/small.png",
    }
    return item | changes


def night(day: date, **changes: Any) -> dict[str, Any]:
    """One night of the sleep summaries."""
    item: dict[str, Any] = {
        "calendarDate": day.isoformat(),
        "sleepTimeSeconds": 25000,
        "napTimeSeconds": 600,
        "deepSleepSeconds": 5000,
        "sleepScores": {
            "overall": {"value": 71, "qualifierKey": "FAIR"},
            "remPercentage": {"value": 22, "qualifierKey": "GOOD"},
            "stress": {"qualifierKey": "GOOD"},
            "totalDuration": {"value": None, "qualifierKey": "FAIR"},
            "restlessness": {"value": 40.5, "qualifierKey": "FAIR"},
            "awakeCount": None,
        },
        "avgHeartRate": 55.0,
    }
    return item | changes


def hrv(*days: date, values: Mapping[date, tuple[int, int, int]] | None = None) -> dict[str, Any]:
    """The HRV of a range of days; `values` gives a day its own three numbers."""
    of_day = dict.fromkeys(days, (51, 77, 53)) | dict(values or {})
    return {
        "hrvSummaries": [
            {
                "calendarDate": day.isoformat(),
                "lastNightAvg": average,
                "lastNight5MinHigh": high,
                "weeklyAvg": weekly,
                "status": "BALANCED",
                "baseline": {"lowUpper": 40, "balancedLow": 44, "balancedUpper": 60},
            }
            for day, (average, high, weekly) in of_day.items()
        ]
    }


def summaries(values: dict[date, int | None]) -> dict[str, Any]:
    """The daily summaries, with each day's resting heart rate."""
    return {
        "data": [
            {
                "calendarDate": day.isoformat(),
                "source": "garmin",
                "heartRate": {"restingValue": value, "maxValue": 150},
            }
            for day, value in values.items()
        ]
    }


def heart_rate(day: date, resting: int | None) -> dict[str, Any]:
    """One day's heart rate."""
    return {
        "calendarDate": day.isoformat(),
        "restingHeartRate": resting,
        "lastSevenDaysAvgRestingHeartRate": 49,
        "maxHeartRate": 150,
    }
