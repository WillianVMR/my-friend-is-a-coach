"""What still stands between the athlete and a generated week (step 11 of stage 2).

A pure function of what its caller read: no table, no clock, no request. The
cases and their order were decided by the athlete on 2026-12-04, and widened
to the run and the swim by the athlete on 2026-12-07, with the plan of step 10
of stage 3. A goal is not among them: without an event the plan is eight weeks
of base (spec 10.2).

Each case has one fixed sentence, with no number and nothing of the
athlete's. The four about thresholds are the week builder's own sentences,
the same objects, so a screen says what a refused week would say.
"""

from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Literal

from app.athlete.availability import Weekday, Window
from app.athlete.preferences import Preferences
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PHASE_NAMES, NamedFormat, Sport
from app.planner.distance import planned_phase
from app.planner.model import Snapshot
from app.planner.sessions import anchors
from app.planner.week import BIKE, RUN, SENTENCES, SWIM, needed_templates, needs_lthr

MissingCase = Literal[
    "stale_sync",
    "no_ftp",
    "no_lthr",
    "no_threshold_pace",
    "no_css",
    "no_window",
    "no_run_window",
    "no_swim_window",
    "no_methodology",
]

# In the order `missing` answers them.
MISSING: dict[MissingCase, str] = {
    "stale_sync": "The last sync with Intervals.icu is too old to plan from. Sync first.",
    "no_ftp": SENTENCES["no_ftp"],
    "no_lthr": SENTENCES["no_lthr"],
    "no_threshold_pace": SENTENCES["no_threshold_pace"],
    "no_css": SENTENCES["no_css"],
    "no_window": "No window of the weekly template allows the bike.",
    "no_run_window": "No window of the weekly template allows the run.",
    "no_swim_window": "No window of the weekly template allows the swim.",
    "no_methodology": "No methodology is chosen.",
}

# The case of a sport no window of the weekly template allows.
_NO_WINDOW: dict[Sport, MissingCase] = {
    BIKE: "no_window",
    RUN: "no_run_window",
    SWIM: "no_swim_window",
}


def _allows(window: Window, sport: Sport) -> bool:
    # A window that names no sports takes any sport.
    return window.sports is None or sport in window.sports


def _needs_anchor(
    methodology: LoadedMethodology,
    preferences: Preferences,
    sports: Sequence[Sport],
    anchor: str,
    distance: NamedFormat | None,
) -> bool:
    # The week builder's own rule (`_thresholds` in `app.planner.week`): a
    # template a week needs (`needed_templates`) has a target against `anchor`.
    return any(
        anchor in anchors(one)
        for name in PHASE_NAMES
        for one in needed_templates(planned_phase(methodology, name, distance), preferences, sports)
    )


def missing(
    *,
    methodology: LoadedMethodology | None,
    snapshot: Snapshot,
    preferences: Preferences,
    template: Mapping[Weekday, Sequence[Window]],
    last_sync: date | None,
    today: date,
    sports: Sequence[Sport] = (BIKE,),
    distance: NamedFormat | None = None,
) -> tuple[MissingCase, ...]:
    """What is still missing to generate a week planned for `sports`, each case once, in
    the order of `MISSING`.

    Decided by the athlete on 2026-12-04, for the bike, and on 2026-12-07, with
    the plan of step 10 of stage 3, for the run and the swim. `sports` are the
    sports the plan is made for, the bike alone unless told otherwise:

    - `stale_sync`: no sync has succeeded (`last_sync` None), or the last one
      that did, as a day on the athlete's calendar, is before yesterday.
      Yesterday and today are fresh.
    - `no_ftp`: the bike is planned and the snapshot holds no FTP.
    - `no_lthr`: the bike is planned, a methodology is given, the snapshot
      holds no LTHR, and in some phase a template a week needs has a target by
      heart rate. What a week needs is the week builder's own rule
      (`needs_lthr`), so the two cannot disagree; it does not depend on
      whether an FTP holds.
    - `no_threshold_pace`: the run is planned, a methodology is given, the
      snapshot holds no threshold pace, and in some phase a template a week
      needs (`needed_templates`) has a target against it.
    - `no_css`: the same for the swim and the CSS.
    - `no_window`, `no_run_window`, `no_swim_window`: the bike, the run or the
      swim is planned and no window of the weekly template allows it.
    - `no_methodology`: no methodology is chosen.

    A template a week needs is one of the key templates a plan of `distance` takes
    (`app.planner.distance.planned_phase`; long distance, stage 3), None by default.
    """
    found: list[MissingCase] = []
    if last_sync is None or last_sync < today - timedelta(days=1):
        found.append("stale_sync")
    if BIKE in sports and snapshot.ftp is None:
        found.append("no_ftp")
    if (
        BIKE in sports
        and methodology is not None
        and snapshot.lthr is None
        and any(
            needs_lthr(planned_phase(methodology, name, distance), preferences, sports)
            for name in PHASE_NAMES
        )
    ):
        found.append("no_lthr")
    if (
        RUN in sports
        and methodology is not None
        and snapshot.threshold_pace is None
        and _needs_anchor(methodology, preferences, sports, "threshold_pace", distance)
    ):
        found.append("no_threshold_pace")
    if (
        SWIM in sports
        and methodology is not None
        and snapshot.css is None
        and _needs_anchor(methodology, preferences, sports, "css", distance)
    ):
        found.append("no_css")
    for sport in (BIKE, RUN, SWIM):
        if sport in sports and not any(
            _allows(one, sport) for windows in template.values() for one in windows
        ):
            found.append(_NO_WINDOW[sport])
    if methodology is None:
        found.append("no_methodology")
    return tuple(found)
