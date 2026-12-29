"""What the server says on Statistics: why no aim stands beside the time done in the zones
(step C of done intensity), what is said of any night among the recovery signals (step D),
and why no critical power is shown. The two of a methodology's file that changed or is gone,
and what readiness says too, are the Calendar's, listed in `tests/words/calendar.py`; why
there is no critical speed is Settings' too, in `tests/words/settings_one.py`.
"""

from app.api import stats_weeks
from app.athlete import ftp, recovery

SENTENCES = (
    stats_weeks.NO_AIM["no_plan"],
    stats_weeks.NOT_ONE_AIM,
    stats_weeks.HEART_RATE_NO_AIM,
    recovery.SLEEP_FLAGGED_ON_A_NIGHT,
    recovery.TOO_FEW_RECENT,
    ftp.NO_CRITICAL_POWER,
)
