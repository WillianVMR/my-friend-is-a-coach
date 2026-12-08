"""A made-up generated week stored for the tests of editing (step 11 of stage 3).

The athlete lives in São Paulo, three hours behind UTC all year. It is Wednesday
13 January 2027 at 12:00 there (`NOW`), and the week generated runs from Monday
the 18th to Sunday the 24th, made with the shipped Polarized file in its build
phase, for the bike alone, with an FTP of 250 W and an LTHR of 160. Its five
sessions are made by the planner's own `key_session` and `fill_session` and
stored as Generate stores them (`tests.api.made_up_plans.store_planned`): the
fixture is a week as Generate writes it, and every number a test expects of an
edit is worked out by hand beside the test.

The weekly template: no window on Monday, 17:00 to 20:00 from Tuesday to Friday,
07:00 to 12:00 on Saturday and 07:00 to 10:00 on Sunday. No limits are stored
(the defaults hold), no series, no event, no week before.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.availability import WEEKDAYS, Weekday, Window
from app.db.models import Athlete, AvailabilityWindow, DailyLoad
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import FillTemplate, KeyTemplate
from app.planner.model import PlannedSession, Snapshot
from app.planner.sessions import fill_session, key_session
from tests.api.made_up_plans import store_planned
from tests.planner import reference

SAO_PAULO = "America/Sao_Paulo"
NOW = datetime(2027, 1, 13, 15, 0, tzinfo=UTC)
TODAY = date(2027, 1, 13)
MONDAY = date(2027, 1, 18)
TUESDAY = date(2027, 1, 19)
WEDNESDAY = date(2027, 1, 20)
THURSDAY = date(2027, 1, 21)
FRIDAY = date(2027, 1, 22)
SATURDAY = date(2027, 1, 23)
SUNDAY = date(2027, 1, 24)
MADE_AT = datetime(2027, 1, 13, 14, 0, tzinfo=UTC)

SNAPSHOT = Snapshot(ftp=250.0, lthr=160.0)
# The plan's copy of the inputs, as far as anything that edits reads it.
PARAMETERS = {"snapshot": {"ftp": 250.0, "lthr": 160.0}, "event": None, "first_position": 0}

EVENING = Window(start=time(17, 0), end=time(20, 0), sports=None)
TEMPLATE: dict[Weekday, tuple[Window, ...]] = {
    "mon": (),
    "tue": (EVENING,),
    "wed": (EVENING,),
    "thu": (EVENING,),
    "fri": (EVENING,),
    "sat": (Window(start=time(7, 0), end=time(12, 0), sports=None),),
    "sun": (Window(start=time(7, 0), end=time(10, 0), sports=None),),
}


def polarized() -> LoadedMethodology:
    return reference.polarized()


def _key(template_id: str) -> KeyTemplate:
    (found,) = [
        one for one in polarized().phase("build").key_sessions.templates if one.id == template_id
    ]
    return found


def _fill(template_id: str) -> FillTemplate:
    (found,) = [
        one for one in polarized().phase("build").fill_sessions.templates if one.id == template_id
    ]
    return found


def sessions() -> list[PlannedSession]:
    """The week's five sessions, in the order stored:

    - Tuesday 17:30, long intervals at their first level: 20 + 3 x (8 + 2) + 15 = 65 min;
    - Wednesday 17:30, an easy ride indoors of 3,600 s at 0.56 to 0.75 of FTP;
    - Thursday 17:30, short intervals at their first level: 20 + 4 x (4 + 3) + 15 = 63 min;
    - Saturday 07:30, the long ride outdoors, 10,800 s by heart rate;
    - Sunday 07:30, an easy ride outdoors of 5,400 s.
    """
    return [
        key_session(
            _key("bike_long_intervals"), 0, day=TUESDAY, start=time(17, 30), snapshot=SNAPSHOT
        ),
        fill_session(
            _fill("bike_endurance_trainer"),
            3_600,
            day=WEDNESDAY,
            start=time(17, 30),
            snapshot=SNAPSHOT,
        ),
        key_session(
            _key("bike_short_intervals"), 0, day=THURSDAY, start=time(17, 30), snapshot=SNAPSHOT
        ),
        fill_session(
            _fill("bike_endurance_outdoor"),
            10_800,
            day=SATURDAY,
            start=time(7, 30),
            snapshot=SNAPSHOT,
            long=True,
        ),
        fill_session(
            _fill("bike_endurance_outdoor"),
            5_400,
            day=SUNDAY,
            start=time(7, 30),
            snapshot=SNAPSHOT,
        ),
    ]


@dataclass(frozen=True)
class StoredWeek:
    """The athlete and the ids of the week's sessions, by their names."""

    athlete_id: uuid.UUID
    long_intervals: uuid.UUID
    easy_indoors: uuid.UUID
    short_intervals: uuid.UUID
    long_ride: uuid.UUID
    easy_outdoors: uuid.UUID

    @property
    def ids(self) -> list[uuid.UUID]:
        return [
            self.long_intervals,
            self.easy_indoors,
            self.short_intervals,
            self.long_ride,
            self.easy_outdoors,
        ]


def an_athlete(engine: Engine) -> uuid.UUID:
    """The athlete with the weekly template."""
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete", timezone=SAO_PAULO)
        session.add(athlete)
        session.flush()
        for weekday in WEEKDAYS:
            for one in TEMPLATE[weekday]:
                session.add(
                    AvailabilityWindow(
                        athlete_id=athlete.id,
                        weekday=weekday,
                        start_time=one.start,
                        end_time=one.end,
                        sports=None,
                    )
                )
        return athlete.id


def a_stored_week(engine: Engine) -> StoredWeek:
    """The athlete and the generated week from Monday the 18th."""
    athlete_id = an_athlete(engine)
    ids = store_planned(
        engine,
        athlete_id,
        MONDAY,
        sessions(),
        polarized(),
        made_at=MADE_AT,
        parameters=dict(PARAMETERS),
    )
    return StoredWeek(athlete_id, *ids)


def a_series_day(engine: Engine, athlete_id: uuid.UUID, day: date, fitness: float) -> None:
    """A day of the bike's series and of all sports', with `fitness` and a fatigue of 0,
    or that day's fitness set again, as a sync's rebuild of the series would."""
    with Session(engine) as session, session.begin():
        for sport in ("bike", "all"):
            row = session.scalars(
                select(DailyLoad).where(
                    DailyLoad.athlete_id == athlete_id,
                    DailyLoad.local_date == day,
                    DailyLoad.sport == sport,
                )
            ).first()
            if row is None:
                session.add(
                    DailyLoad(
                        athlete_id=athlete_id,
                        local_date=day,
                        sport=sport,
                        load=0.0,
                        fitness_load=0.0,
                        fitness=fitness,
                        fatigue=0.0,
                        form=fitness,
                    )
                )
            else:
                row.fitness = fitness
                row.form = fitness
