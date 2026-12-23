"""The sentences of step 3 of the languages: what the server says on the Calendar and on the
pages of an activity, a planned session and a race day.

Each comes from the constant or the table that holds it, finished, as the application sends
it. Some stand in two tables or two modules and are one sentence here.
"""

from itertools import combinations

from app.api import activities, matched, plan, race_day, stats
from app.api import calendar as calendar_api
from app.athlete import recovery
from app.planner import focus, model, race
from app.publishing import answers, decide_race
from app.publishing import race as race_event

# Every way two or three flags are joined, in the order `readiness` joins them: the parts,
# and the sentence they make.
JOINED: dict[tuple[str, ...], str] = {
    parts: " ".join(parts)
    for count in range(2, len(recovery.SIGNALS) + 1)
    for parts in combinations([recovery.FLAG_SENTENCES[one] for one in recovery.SIGNALS], count)
}

CALENDAR = (
    *recovery.FLAG_SENTENCES.values(),
    *JOINED.values(),
    *recovery.STATE_SENTENCES.values(),
    recovery.LABEL,
    *calendar_api.NO_TARGET.values(),
    calendar_api.PERIOD_ENDS_BEFORE_IT_STARTS,
    stats.PERIOD_ENDS_BEFORE_IT_STARTS,
    calendar_api.PERIOD_TOO_LONG,
    activities.NOT_FOUND,
)

SESSIONS = (
    *(sentence for by_reason in model.REASONS_BY_SPORT.values() for sentence in by_reason.values()),
    *matched.WORK_UNMEASURED.values(),
    *matched.CEILING_UNCHECKED.values(),
    *matched.PACE_READ.values(),
    *focus.AFTER_TEST.values(),
    plan.NO_SUCH_SESSION,
    answers.NOT_EDITED_OUTSIDE,
    answers.NOT_SENT_FROM_HERE,
)

RACE_DAY = (
    race.HEART_RATE_LAGS,
    race.RIDE_NEEDS_A_DURATION,
    race.SWIM_NEEDS_A_DISTANCE,
    *race.MISSING.values(),
    *decide_race.PUBLISHED_SENTENCES.values(),
    race_event.NO_RANGE,
    race_event.NO_PACE,
    race_day.BASIS,
    race_day.NO_RACE_DAY,
)

SENTENCES = tuple(dict.fromkeys((*CALENDAR, *SESSIONS, *RACE_DAY)))
