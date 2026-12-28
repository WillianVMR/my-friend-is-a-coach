"""The sentences of step 7 of the languages: the first half of Settings. Thresholds and the
CSS test, what the rides, runs and swims show, an uploaded file, and a sync or an import
refused over deletions.

Built from the application's own constants and tables, so that a new case, or a bound that
changes, is another sentence here and fails until it has words.
"""

from datetime import date

from app.api import activity_files
from app.api.sync import _IMPORT_THE_HISTORY
from app.athlete import critical_speed, css_laps, ftp, pace, thresholds
from app.athlete.availability import Sport
from app.ingestion.sync import TooManyDeletions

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

FILES = (
    *activity_files.REFUSED.values(),
    activity_files.IN_THE_FUTURE,
    activity_files.SYNC_FIRST,
)


def refused_over(gone: int, stored: int) -> str:
    """What a refused import and the status say: these counts of made-up activities."""
    return TooManyDeletions(
        gone=gone, stored=stored, oldest=_TODAY, newest=_TODAY, first_gone=_TODAY, last_gone=_TODAY
    ).sentence


def sync_refused_over(gone: int, stored: int) -> str:
    """What a refused sync says: the same, then what to do about it."""
    return f"{refused_over(gone, stored)} {_IMPORT_THE_HISTORY}"


# Each finished with two counts, as its template words it.
DELETIONS = (refused_over(11, 12), sync_refused_over(11, 12))

SENTENCES = (*THRESHOLDS, *PROPOSALS, *FILES, *DELETIONS)
