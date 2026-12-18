"""The coach's tools (spec 15; step C1 of the coach). A tool reads; three may draft (the
draft of a week's brief, step C3 of the coach, of a week's sessions, step C4, and of a
change through the editor's commands, step 9 of stage 4); none stores. Since step 10 of
stage 4 one more reads the weekly adaptation report, and since step B2 of stage 5 one
reads an event's race day.

`TOOLS` holds them in a fixed order, so what a provider is told about them is
the same bytes on every request.
"""

from app.chat.tool import Registry
from app.chat.tools.activity import GET_ACTIVITY
from app.chat.tools.adaptation_report import GET_ADAPTATION_REPORT
from app.chat.tools.athlete_state import GET_ATHLETE_STATE
from app.chat.tools.brief_options import GET_BRIEF_OPTIONS
from app.chat.tools.load_history import GET_LOAD_HISTORY
from app.chat.tools.methodology import GET_METHODOLOGY
from app.chat.tools.plan import GET_PLAN
from app.chat.tools.planned_session import GET_PLANNED_SESSION
from app.chat.tools.propose_brief import PROPOSE_BRIEF
from app.chat.tools.propose_changes import PROPOSE_CHANGES
from app.chat.tools.propose_sessions import PROPOSE_SESSIONS
from app.chat.tools.race_day import GET_RACE_DAY
from app.chat.tools.week import GET_WEEK

TOOLS = Registry(
    [
        GET_ATHLETE_STATE,
        GET_WEEK,
        GET_PLANNED_SESSION,
        GET_PLAN,
        GET_ACTIVITY,
        GET_ADAPTATION_REPORT,
        GET_LOAD_HISTORY,
        GET_METHODOLOGY,
        GET_BRIEF_OPTIONS,
        GET_RACE_DAY,
        PROPOSE_BRIEF,
        PROPOSE_SESSIONS,
        PROPOSE_CHANGES,
    ]
)
