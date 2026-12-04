"""What still stands between the athlete and a generated week (step 11 of stage 2).

A pure function of what its caller read: no table, no clock, no request. The
cases and their order were decided by the athlete on 2026-12-04. A goal is not
among them: without an event the plan is eight weeks of base (spec 10.2).

Each case has one fixed sentence, with no number and nothing of the
athlete's. The two about thresholds are the week builder's own sentences, the
same objects, so a screen says what a refused week would say.
"""

from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Literal

from app.athlete.availability import Weekday, Window
from app.athlete.preferences import Preferences
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PHASE_NAMES
from app.planner.model import Snapshot
from app.planner.week import BIKE, SENTENCES, needs_lthr

MissingCase = Literal["stale_sync", "no_ftp", "no_lthr", "no_window", "no_methodology"]

# In the order `missing` answers them.
MISSING: dict[MissingCase, str] = {
    "stale_sync": "The last sync with Intervals.icu is too old to plan from. Sync first.",
    "no_ftp": SENTENCES["no_ftp"],
    "no_lthr": SENTENCES["no_lthr"],
    "no_window": "No window of the weekly template allows the bike.",
    "no_methodology": "No methodology is chosen.",
}


def _allows_the_bike(window: Window) -> bool:
    # A window that names no sports takes any sport.
    return window.sports is None or BIKE in window.sports


def missing(
    *,
    methodology: LoadedMethodology | None,
    snapshot: Snapshot,
    preferences: Preferences,
    template: Mapping[Weekday, Sequence[Window]],
    last_sync: date | None,
    today: date,
) -> tuple[MissingCase, ...]:
    """What is still missing to generate a week, each case once, in the order of `MISSING`.

    Decided by the athlete on 2026-12-04:

    - `stale_sync`: no sync has succeeded (`last_sync` None), or the last one
      that did, as a day on the athlete's calendar, is before yesterday.
      Yesterday and today are fresh.
    - `no_ftp`: the snapshot holds no FTP.
    - `no_lthr`: a methodology is given, the snapshot holds no LTHR, and in some
      phase a template a week needs has a target by heart rate. What a week
      needs is the week builder's own rule (`needs_lthr`), so the two cannot
      disagree; it does not depend on whether an FTP holds.
    - `no_window`: no window of the weekly template allows the bike.
    - `no_methodology`: no methodology is chosen.
    """
    found: list[MissingCase] = []
    if last_sync is None or last_sync < today - timedelta(days=1):
        found.append("stale_sync")
    if snapshot.ftp is None:
        found.append("no_ftp")
    if (
        methodology is not None
        and snapshot.lthr is None
        and any(needs_lthr(methodology.phase(name), preferences) for name in PHASE_NAMES)
    ):
        found.append("no_lthr")
    if not any(_allows_the_bike(one) for windows in template.values() for one in windows):
        found.append("no_window")
    if methodology is None:
        found.append("no_methodology")
    return tuple(found)
