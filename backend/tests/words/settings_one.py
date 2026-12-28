"""The sentences of step 7 of the languages: the first half of Settings. Thresholds and the
CSS test, and what the rides, runs and swims show.

Built from the application's own constants and tables, so that a new case, or a bound that
changes, is another sentence here and fails until it has words.
"""

from datetime import date

from app.athlete import critical_speed, css_laps, ftp, pace, thresholds
from app.athlete.availability import Sport

_TODAY = date(2027, 1, 4)


def out_of_bounds(sport: Sport, kind: thresholds.Kind, value: float) -> str:
    """What `check` itself says of a made-up value outside a threshold's bounds."""
    try:
        thresholds.check(sport, kind, value, valid_from=_TODAY, today=_TODAY)
    except thresholds.Refused as refused:
        return refused.sentence
    raise AssertionError(f"{value} can be the {sport}'s {kind}")


# Said by `check` one below the lowest value and one above the highest of each of the nine
# thresholds. The heart rates have the same bounds in every sport, so they are said once.
BOUNDS = tuple(
    dict.fromkeys(
        out_of_bounds(sport, kind, value)
        for sport, kind in thresholds.THRESHOLDS
        for value in (
            thresholds.BOUNDS[sport, kind].lowest - 1,
            thresholds.BOUNDS[sport, kind].highest + 1,
        )
    )
)
FORMS = tuple(dict.fromkeys(thresholds.form_sentence(kind) for _, kind in thresholds.THRESHOLDS))

THRESHOLDS = (
    *BOUNDS,
    *FORMS,
    thresholds.DAY_STILL_TO_COME,
    thresholds.LTHR_NOT_BELOW,
    thresholds.MAX_HR_NOT_ABOVE,
    thresholds.NOT_A_THRESHOLD,
    thresholds.ONLY_THE_ESTIMATED,
    thresholds.NOT_OUR_ESTIMATE,
    thresholds.NOT_OUR_PACE,
    thresholds.NOT_OUR_CSS,
    pace.PACE_FORM,
    pace.CSS_FORM,
    pace.TIME_FORM,
    pace.TIME_ABOVE_ZERO,
    pace.SLOWER_400,
    pace.CSS_OUT_OF_BOUNDS,
)

PROPOSALS = (
    ftp.SHORTER_ASSUMES,
    *critical_speed.NO_FIT_SENTENCES.values(),
    critical_speed.ASSUMES,
    *css_laps.NO_FIT_SENTENCES.values(),
    css_laps.ASSUMES,
)

SENTENCES = (*THRESHOLDS, *PROPOSALS)
