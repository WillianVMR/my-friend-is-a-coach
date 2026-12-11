"""Made-up athletes for the tests of the week builder (`app.planner.week`).

Every window, limit, preference, threshold, target and fitness is invented. The
week runs from Monday 23 to Sunday 29 November 2026 (`tests.validation.weeks`),
the thresholds are an FTP of 250 W and an LTHR of 160 bpm (`tests.planner.plans`).

The usual week of windows, each for any sport:

    Monday     18:00 to 20:00   2 h
    Tuesday    06:00 to 08:00   2 h
    Wednesday  18:00 to 20:00   2 h
    Thursday   06:00 to 08:00   2 h
    Friday     none
    Saturday   08:00 to 13:00   5 h
    Sunday     08:00 to 11:00   3 h

and the usual preferences: the long ride on Saturday, Friday to rest, easy rides
outdoors.

What the shipped Polarized file gives, read from the file (spec 9.3); the
lengths and loads of its sessions come from the functions that make them
(`key_session`, `fill_session`), which have tests of their own:

- short intervals at level 1: a 20 min warm-up, 5 x (4 min above FTP + 3 min
  easy), a 15 min cool-down: 70 min, 20 of them high. Load 82.276...
- long intervals at level 0: a 20 min warm-up, 3 x (8 min above FTP + 2 min
  easy), a 15 min cool-down: 65 min, 24 of them high. Load 76.794...
- both easy rides hold 0.56 to 0.75 of FTP, the outdoor one as its power
  equivalent: a steady 0.655 of FTP, so an hour's load is 0.655^2 x 100 =
  42.9025, and a ride's load grows in proportion to its length. Indoors 45 min
  to 2 h, outdoors 1 h to 5 h.
- the build phase is the file's own blocks: low 85% to 97% aiming at 93%,
  moderate at most 5% aiming at 0%, high 3% to 15% aiming at 7%; a week under
  4 h is short and its zones may miss by 15 min; one or two key sessions; a long
  ride of at most 40% of the week; 48 h between key sessions, one hard day in a
  row, a gain of fitness of at most 5, two sessions a day.
"""

from collections.abc import Iterator, Mapping, Sequence
from datetime import date, time
from functools import cache

from app.athlete.availability import Limits, Window
from app.athlete.preferences import Preferences
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import KeyTemplate, PhaseName, Sport
from app.planner.model import EventDay, PlannedSession, PlannedWeek, Snapshot
from app.planner.outline import OutlineWeek
from app.planner.sessions import fill_session, key_session
from app.planner.week import BuiltWeek, Refusal, WeekInputs
from app.validation.week import WeekContext, validate_week
from tests.planner.plans import SNAPSHOT
from tests.planner.templates import template_of
from tests.validation.weeks import (
    DAYS,
    MONDAY,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    WEEK,
)

MINUTE = 60

SHORT = "bike_short_intervals"
LONG = "bike_long_intervals"
INDOORS = "bike_endurance_trainer"
OUTDOORS = "bike_endurance_outdoor"


@cache
def polarized() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "polarized_80_20.yaml")


def window(start: time, end: time, *sports: str) -> Window:
    return Window(start=start, end=end, sports=sports or None)


USUAL: dict[date, list[Window]] = {
    MONDAY: [window(time(18, 0), time(20, 0))],
    TUESDAY: [window(time(6, 0), time(8, 0))],
    WEDNESDAY: [window(time(18, 0), time(20, 0))],
    THURSDAY: [window(time(6, 0), time(8, 0))],
    SATURDAY: [window(time(8, 0), time(13, 0))],
    SUNDAY: [window(time(8, 0), time(11, 0))],
}

USUAL_WISHES = Preferences(long_ride_day="sat", rest_day="fri", easy_rides="outdoor")
NO_LIMIT = Limits(max_sessions_per_day=2, weekly_minutes_max=None)
USUAL_LEVELS: dict[str, int] = {SHORT: 1, LONG: 0}


def outline_week(
    target: float, *, phase: PhaseName = "build", planned_days: int = 7
) -> OutlineWeek:
    return OutlineWeek(
        week=WEEK,
        phase=phase,
        kind="build",
        planned_days=planned_days,
        target_load=target,
        set_by="progression",
    )


def inputs(
    methodology: LoadedMethodology | None = None,
    *,
    target: float = 480.0,
    windows: Mapping[date, Sequence[Window]] = USUAL,
    limits: Limits = NO_LIMIT,
    preferences: Preferences = USUAL_WISHES,
    snapshot: Snapshot = SNAPSHOT,
    levels: Mapping[str, int] = USUAL_LEVELS,
    fitness: float = 60.0,
    before: Sequence[PlannedSession] = (),
    planned_days: int = 7,
    phase: PhaseName = "build",
    sports: tuple[Sport, ...] = ("bike",),
    events: tuple[EventDay, ...] = (),
) -> WeekInputs:
    """The Polarized file's build phase, the usual week and the bike alone unless told
    otherwise."""
    return WeekInputs(
        methodology=methodology if methodology is not None else polarized(),
        week=outline_week(target, phase=phase, planned_days=planned_days),
        windows=windows,
        limits=limits,
        preferences=preferences,
        snapshot=snapshot,
        levels=levels,
        fitness_before=fitness,
        before=before,
        sports=sports,
        events=events,
    )


def context_of(given: WeekInputs) -> WeekContext:
    """What the week is checked against: the windows of its planned days only."""
    days = DAYS[: given.week.planned_days]
    return WeekContext(
        methodology=given.methodology,
        windows={day: given.windows.get(day, ()) for day in days},
        limits=given.limits,
        fitness_before=given.fitness_before,
        before=given.before,
        planned_days=given.week.planned_days,
        events=given.events,
    )


def built(answer: BuiltWeek | Refusal, given: WeekInputs) -> BuiltWeek:
    """The answer, checked to be a week that the validator finds nothing in."""
    assert isinstance(answer, BuiltWeek), answer
    assert validate_week(answer.week, context_of(given)) == []
    return answer


Described = tuple[date, time, str, int | None, int, str]


def described(week: PlannedWeek) -> list[Described]:
    """Each session as (day, start, template, level, minutes, reason), in the week's order."""
    return [
        (one.day, one.start, template_of(one), one.level, one.seconds // MINUTE, one.reason)
        for one in week.sessions
    ]


def key_template(methodology: LoadedMethodology, template_id: str) -> KeyTemplate:
    return next(
        one for one in methodology.phase("build").key_sessions.templates if one.id == template_id
    )


def key_load(
    template_id: str, level: int | None, methodology: LoadedMethodology | None = None
) -> float:
    """The planned load of a key session, from `key_session`."""
    chosen = methodology if methodology is not None else polarized()
    return key_session(
        key_template(chosen, template_id), level, day=MONDAY, start=time(0), snapshot=SNAPSHOT
    ).load


def key_at(
    template_id: str,
    level: int | None,
    day: date,
    start: time,
    methodology: LoadedMethodology | None = None,
) -> PlannedSession:
    """A key session of the file's template, on a day and at a start, as a week before holds it."""
    chosen = methodology if methodology is not None else polarized()
    return key_session(
        key_template(chosen, template_id), level, day=day, start=start, snapshot=SNAPSHOT
    )


def easy_load(minutes: int, template_id: str = OUTDOORS) -> float:
    """The planned load of an easy ride of the Polarized file, from `fill_session`."""
    template = next(
        one for one in polarized().phase("build").fill_sessions.templates if one.id == template_id
    )
    return fill_session(
        template, minutes * MINUTE, day=MONDAY, start=time(0), snapshot=SNAPSHOT
    ).load


class Recorded(Mapping[date, Sequence[Window]]):
    """Windows that remember which days were asked for, and whether they were walked through."""

    def __init__(self, windows: Mapping[date, Sequence[Window]]) -> None:
        self._windows = dict(windows)
        self.asked: set[date] = set()
        self.walked = False

    def __getitem__(self, day: date) -> Sequence[Window]:
        self.asked.add(day)
        return self._windows[day]

    def __iter__(self) -> Iterator[date]:
        self.walked = True
        return iter(self._windows)

    def __len__(self) -> int:
        self.walked = True
        return len(self._windows)
