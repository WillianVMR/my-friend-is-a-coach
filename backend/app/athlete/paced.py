"""The load of a run and of a swim, from stored numbers and a threshold pace (spec 8.5).

Pure functions. One hour at threshold speed scores 100:
hours x (average speed / threshold speed)^k x 100, with k = 2 for a run and
k = 3 for a swim. The functions read no stream. A run's distance is the one
`app.athlete.load.load_distance` gives: the recorded distance times the run's
grade factor where it holds one of the current formulas, so its average speed is
its grade-adjusted speed (step A1 of stage 5, spec 8.3); the factor is the
pass's, from the streams, and a factor of older formulas is not used, so the
load itself needs no formula version. The threshold comes in as a pace, seconds
per kilometre for a run and per 100 m for a swim, as the thresholds are stored.

Where the spec left a choice open, it was made by measuring which variant
gives what Intervals.icu gives for the same activities (spec 8.8). Measured on
2026-12-07 on the local copy of a year, of 65 swims carrying Intervals.icu's
`pace_load` and threshold pace: hours as moving time, average speed as
distance / moving time, Intervals.icu's threshold read as metres per second
and k = 3 agreed within 3% or 2 points on 64. Every variant on elapsed time
agreed on 16 or fewer; Intervals.icu's `average_speed` on 40 of 62; k = 2 on
36; the threshold read as minutes or seconds per 100 m on at most 1. No run in
the copy carries a pace load or a threshold pace, so the run's variant is not
measured: it follows the spec's table and the swim's (moving time, distance /
moving time).
"""


def run_load(
    moving_seconds: int | None, distance_m: float | None, threshold_pace: float | None
) -> float | None:
    """A run's load: hours x (average speed / threshold speed)^2 x 100.

    `distance_m` as `app.athlete.load.load_distance` gives it. `threshold_pace` in
    seconds per kilometre. None without a moving time, a distance or a threshold
    above zero.
    """
    return _load(moving_seconds, distance_m, threshold_pace, metres=1000, exponent=2)


def swim_load(
    moving_seconds: int | None, distance_m: float | None, css: float | None
) -> float | None:
    """A swim's load: hours x (average speed / CSS speed)^3 x 100.

    `css` in seconds per 100 m. None without a moving time, a distance or a
    CSS above zero.
    """
    return _load(moving_seconds, distance_m, css, metres=100, exponent=3)


def _load(
    moving_seconds: int | None,
    distance_m: float | None,
    pace: float | None,
    *,
    metres: int,
    exponent: int,
) -> float | None:
    if moving_seconds is None or moving_seconds <= 0:
        return None
    if distance_m is None or distance_m <= 0:
        return None
    if pace is None or pace <= 0:
        return None
    speed = distance_m / moving_seconds
    threshold_speed = metres / pace
    return moving_seconds / 3600 * (speed / threshold_speed) ** exponent * 100
