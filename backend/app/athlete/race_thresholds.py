"""The thresholds a race day reads (spec 10.6; step B2 of stage 5).

The race-day route (`app.api.race_day`) and the publish of a race day's legs
(`app.publishing.legs`) read them the same way, from here: every threshold in force on the
athlete's today, whatever the event.
"""

import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.athlete.availability import Sport
from app.athlete.thresholds import Kind, confirmed, in_force
from app.planner.model import Snapshot


def thresholds_today(session: Session, athlete_id: uuid.UUID, today: date) -> Snapshot:
    """Every threshold a race day reads, in force on `today`, each None when none is
    confirmed for it: the bike's FTP and LTHR, the run's threshold pace and LTHR, the
    swim's CSS. Read for every sport, whatever the event: a race day is no plan, and a leg
    says which of them it lacks."""

    def held(sport: Sport, kind: Kind) -> float | None:
        value = in_force(by_sport[sport].get(kind, []), today)
        return None if value is None else value.value

    by_sport = {sport: confirmed(session, athlete_id, sport) for sport in ("bike", "run", "swim")}
    return Snapshot(
        ftp=held("bike", "ftp"),
        lthr=held("bike", "lthr"),
        threshold_pace=held("run", "threshold_pace"),
        css=held("swim", "css"),
        run_lthr=held("run", "lthr"),
    )
