"""The sentences of step 2 of the languages: the refusals every screen can meet.

Each is imported from the module that raises it, finished, as the application sends it.
"""

from app.api import athlete, auth, intervals, intervals_key, sync
from app.auth import session
from app.ingestion.sync import AnotherAthletesKey

SENTENCES = (
    intervals.NOT_CONNECTED,
    intervals.KEY_REFUSED,
    intervals.RATE_LIMITED,
    intervals.UNREACHABLE,
    intervals_key.BAD_LENGTH,
    intervals_key.CANNOT_STORE,
    intervals_key.NOT_ACCEPTED,
    intervals_key.ANOTHER_ATHLETES,
    athlete.NO_ATHLETE,
    sync.SYNC_RUNNING,
    sync.STREAMS_RUNNING,
    sync.LAPS_RUNNING,
    AnotherAthletesKey.sentence,
    session.NOT_LOGGED_IN,
    auth.WRONG_LOGIN,
    auth.TOO_MANY_ATTEMPTS,
    auth.PASSWORD_LENGTH,
    auth.NAME_LENGTH,
)
