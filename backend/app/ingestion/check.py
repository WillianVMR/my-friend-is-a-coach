"""Check the Intervals.icu connection with real calls.

    uv run python -m app.ingestion.check

Needs INTERVALS_API_KEY. It reports what each endpoint returned as counts and
names of things, never a person's name or a measurement, so the output can be
pasted into a chat or an issue.
"""

import sys
from collections import Counter
from collections.abc import Iterable
from datetime import date, timedelta
from typing import TextIO

from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.settings import get_settings

DAYS = 14
NAMED_STREAMS = ("watts", "heartrate")


def run_check(client: IntervalsClient, *, today: date, out: TextIO) -> None:
    oldest = today - timedelta(days=DAYS)

    athlete = client.get_athlete()
    print(f"Athlete: found, time zone {athlete.timezone}", file=out)

    groups = client.list_sport_settings()
    print(f"Sport settings: {len(groups)} groups", file=out)
    for group in groups:
        print(
            f"  {', '.join(group.types)}: FTP {_is_set(group.ftp)}, LTHR {_is_set(group.lthr)}, "
            f"threshold pace {_is_set(group.threshold_pace)}",
            file=out,
        )

    activities = client.list_activities(oldest=oldest, newest=today)
    with_data = [activity for activity in activities if not activity.is_stub]
    print(
        f"Activities since {oldest}: {len(activities)}, of which "
        f"{len(activities) - len(with_data)} without data (Strava import)",
        file=out,
    )
    if with_data:
        print(f"  types: {_tally(activity.type for activity in with_data)}", file=out)
    if activities:
        print(f"  sources: {_tally(activity.source for activity in activities)}", file=out)

    if with_data:
        newest = with_data[0]  # the API lists newest first
        everything = client.get_activity_streams(newest.id)
        described = ", ".join(
            sorted(
                f"{s.type} ({len(s.data) if s.data is not None else 0} samples)" for s in everything
            )
        )
        print(f"Streams of the newest activity with data: {described}", file=out)
        named = client.get_activity_streams(newest.id, types=NAMED_STREAMS)
        print(
            f"  asked for {' and '.join(NAMED_STREAMS)} by name, got: "
            f"{', '.join(sorted(s.type for s in named))}",
            file=out,
        )
    else:
        print("Streams: no activity with data to ask about", file=out)

    days = client.list_wellness(oldest=oldest, newest=today)
    print(
        f"Wellness since {oldest}: {len(days)} days; "
        f"resting HR on {sum(d.resting_hr is not None for d in days)}, "
        f"HRV on {sum(d.hrv is not None for d in days)}, "
        f"sleep on {sum(d.sleep_seconds is not None for d in days)}",
        file=out,
    )

    limit = client.rate_limit
    if limit is None:
        print("Rate limit: not reported", file=out)
    else:
        print(
            f"Rate limit: {limit.window_remaining} of {limit.window_limit} left in this "
            f"15-minute window, {limit.daily_remaining} of {limit.daily_limit} today",
            file=out,
        )


def _is_set(value: object) -> str:
    return "set" if value is not None else "not set"


def _tally(values: Iterable[str | None]) -> str:
    counts = Counter(str(value) for value in values)
    return ", ".join(f"{name} {count}" for name, count in sorted(counts.items()))


def main() -> int:
    try:
        with IntervalsClient.from_settings(get_settings()) as client:
            run_check(client, today=date.today(), out=sys.stdout)
    except IntervalsError as error:
        print(f"Intervals.icu check failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
