"""What a double threshold day is (spec 9.5, R77; double-threshold days, stage 3).

This is the one definition. No session carries a mark: a double day is worked
out from what a day holds. On a week whose phase's file has a `double_days`
block (`KeySessions.double_days`), a double day is a day holding exactly two key
sessions, both threshold sessions, that is key sessions of category
`moderate`. Nothing else decides it: not the level, not the hours between the
two, not the sports, not the weekday, not how many such days a week holds.
Those are faults a double day can have, which W-DOUBLE reports
(`app.validation.week`).

The validator asks it first, for W-DOUBLE and for what a double day does to
W-SPACING and W-KEYS; the week builder and the routes are to ask the same
function. It is pure: no table, no clock.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import date

from app.methodology.schema import Methodology
from app.planner.model import PlannedSession


def is_threshold(session: PlannedSession) -> bool:
    """Whether the session is a threshold session: a key session of category `moderate`."""
    return session.key and session.category == "moderate"


def _in_time(session: PlannedSession) -> tuple[date, int, int, str]:
    # The validator's own order of sessions: start, end, template id. Within a
    # day, as here, the day's start and end in seconds order them the same way.
    return (session.day, session.start_seconds, session.end_seconds, session.template_id)


def double_days(
    sessions: Iterable[PlannedSession], phase: Methodology
) -> Mapping[date, tuple[PlannedSession, PlannedSession]]:
    """The double days of `sessions`, by day in date order, each day's two in time order.

    Empty for a phase whose file has no `double_days` block. Otherwise every day
    of the sessions given, whatever week it is in, that holds exactly two key
    sessions, both threshold (`is_threshold`).
    """
    if phase.key_sessions.double_days is None:
        return {}
    keys: dict[date, list[PlannedSession]] = defaultdict(list)
    for session in sessions:
        if session.key:
            keys[session.day].append(session)
    found: dict[date, tuple[PlannedSession, PlannedSession]] = {}
    for day in sorted(keys):
        of_day = sorted(keys[day], key=_in_time)
        if len(of_day) == 2 and all(is_threshold(one) for one in of_day):
            found[day] = (of_day[0], of_day[1])
    return found
