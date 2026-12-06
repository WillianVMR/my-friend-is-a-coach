"""Check the Intervals.icu connection with real calls.

    uv run python -m app.ingestion.check

Needs INTERVALS_API_KEY. It reports what each endpoint returned as counts and
names of things, never a person's name or a measurement, so the output can be
pasted into a chat or an issue. Of the sport settings it says which fields
each group holds and, of a threshold pace, only yes or no facts about its form
(`pace_form`), so the unit Intervals.icu stores it in can be told apart without
the number ever being printed.
"""

import math
import re
import sys
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import TextIO

from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.settings import get_settings

DAYS = 14
NAMED_STREAMS = ("watts", "heartrate")

# How close to a whole number counts as whole, in the form of a threshold pace.
WHOLE_WITHIN = 0.01
# A name from a response is printed only when it is made of these, so that
# nothing odd it holds reaches a terminal.
_PLAIN_NAME = re.compile(r"[A-Za-z0-9_]+")


def run_check(client: IntervalsClient, *, today: date, out: TextIO) -> None:
    oldest = today - timedelta(days=DAYS)

    athlete = client.get_athlete()
    print(f"Athlete: found, time zone {athlete.timezone}", file=out)

    groups = client.list_sport_settings()
    print(f"Sport settings: {len(groups)} groups", file=out)
    for group in groups:
        print(
            f"  {', '.join(group.types)}: FTP {_is_set(group.ftp)}, "
            f"indoor FTP {_is_set(group.indoor_ftp)}, LTHR {_is_set(group.lthr)}, "
            f"maximum HR {_is_set(group.max_hr)}, "
            f"threshold pace {_is_set(group.threshold_pace)}, "
            f"pace units {_unit(group.pace_units)}",
            file=out,
        )
        print(f"    fields with a value: {_names(group.fields_with_a_value)}", file=out)
        if group.threshold_pace is not None:
            print(f"    threshold pace: {_describe(pace_form(group.threshold_pace))}", file=out)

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


@dataclass(frozen=True)
class PaceForm:
    """Yes or no facts about a threshold pace, from which its unit can be told.

    Intervals.icu's threshold pace could be a speed in metres per second, a pace
    in minutes or one in seconds; the number itself is never printed.
    """

    # Below 30: a speed in m/s or a pace in minutes, not one in seconds.
    below_30: bool
    # 1000 / it is a whole number: a speed in m/s made from a whole number of
    # seconds per kilometre.
    per_km_whole: bool
    # 100 / it is a whole number: the same for seconds per 100 m.
    per_100m_whole: bool
    # It x 60 is a whole number: minutes per kilometre written to the second.
    minutes_whole: bool


def pace_form(value: float) -> PaceForm | None:
    """The form of a threshold pace, or None when it is not a positive number.

    Whole means within `WHOLE_WITHIN` of a whole number. Something that is not
    finite counts as not a positive number too (a ruling of step 2 of stage 3).
    """
    if not math.isfinite(value) or value <= 0:
        return None
    return PaceForm(
        below_30=value < 30,
        per_km_whole=_whole(1000 / value),
        per_100m_whole=_whole(100 / value),
        minutes_whole=_whole(value * 60),
    )


def _whole(number: float) -> bool:
    return abs(number - round(number)) <= WHOLE_WITHIN


def _describe(form: PaceForm | None) -> str:
    if form is None:
        return "not a positive number"
    return (
        f"below 30 {_yes(form.below_30)}; 1000 / pace whole {_yes(form.per_km_whole)}; "
        f"100 / pace whole {_yes(form.per_100m_whole)}; "
        f"pace x 60 whole {_yes(form.minutes_whole)}"
    )


def _yes(fact: bool) -> str:
    return "yes" if fact else "no"


def _unit(name: str | None) -> str:
    """The name of a unit as Intervals.icu gives it, printed only if it is a plain name."""
    if name is None:
        return "not set"
    return name if _PLAIN_NAME.fullmatch(name) else "set, not a plain name"


def _names(names: Iterable[str]) -> str:
    """Field names, sorted: the plain ones printed, the others only counted."""
    every = list(names)
    plain = sorted(name for name in every if _PLAIN_NAME.fullmatch(name))
    said = ", ".join(plain) if plain else "none"
    odd = len(every) - len(plain)
    if odd == 1:
        return f"{said}; 1 more not a plain name, not printed"
    if odd:
        return f"{said}; {odd} more not plain names, not printed"
    return said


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
