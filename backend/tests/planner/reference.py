"""The reference weeks (spec 11.3): the plans of sixteen made-up athletes, eight on the
Polarized file, two on the Pyramidal file, four on the Norwegian file and two on the Long
distance file.

Everything about the athletes is invented; nothing is taken from a real athlete.

The cyclist (`CYCLIST`), planned for the bike alone:

- Thresholds: an FTP of 250 W and an LTHR of 160 bpm.
- The weekly template of windows, each for any sport: Monday none; Tuesday,
  Wednesday and Thursday 06:00 to 07:30; Friday 06:00 to 07:00; Saturday 07:00
  to 12:00; Sunday 07:00 to 10:00.
- At most 2 sessions a day and 10 hours a week.
- The long ride on Saturday, Monday to rest, easy rides outdoors.
- Short intervals at level 2 (the third), long intervals at level 1 (the
  second).
- An A event on Sunday 28 March 2027; the first week starts on Monday 4
  January 2027, so the plan has 12 weeks, the event's the last. The completed
  load of the last build week before the plan is 350, and the fitness on the
  day before it 50.

The triathlete (`TRIATHLETE`), planned for the bike, the run and the swim:

- Thresholds: an FTP of 250 W and an LTHR of 160 bpm, as the cyclist's; a
  threshold pace of 4:30 per km (270 s/km) and a CSS of 1:45 per 100 m (105 s
  per 100 m).
- The weekly template: Monday none; Tuesday 06:00 to 07:30 for any sport and
  18:30 to 19:30 for the swim only; Wednesday 06:00 to 07:30 for any sport;
  Thursday 06:00 to 07:30 for any sport and 18:30 to 19:30 for the swim only;
  Friday 06:00 to 07:00, Saturday 07:00 to 12:00 and Sunday 07:00 to 10:00,
  each for any sport.
- At most 2 sessions a day and 12 hours a week.
- The long ride on Saturday, the long run on Wednesday, Monday to rest, easy
  rides outdoors.
- The bike's short intervals at level 2 and long intervals at level 1, as the
  cyclist's; the run's and the swim's key templates at their first level.
- The cyclist's calendar: the same event, the same first week, so the same 12
  weeks. The completed load of the last build week before the plan is 450, and
  the fitness on the day before it 60.

The triathlete with a brick (`BRICK_TRIATHLETE`), there to show a brick as the
week builder places it: the triathlete exactly as she is, with one more
preference, a brick of bike then run on Saturday, her long ride's day.

These three are planned with the Polarized file (`polarized_80_20.yaml`). The
cyclist on Pyramidal (`PYRAMIDAL_CYCLIST`) and the triathlete on Pyramidal
(`PYRAMIDAL_TRIATHLETE`) are the cyclist and the triathlete exactly, the same
windows, limits, preferences, thresholds, event, reference load and fitness,
planned with the Pyramidal file (`pyramidal.yaml`), but for their levels: the
levels above name only Polarized's templates, so these athletes name none, and
every key template of the Pyramidal file stands at its first level. The cyclist
on Norwegian (`NORWEGIAN_CYCLIST`) and the triathlete on Norwegian
(`NORWEGIAN_TRIATHLETE`) are the same two planned with the Norwegian file
(`norwegian.yaml`), with no levels either, and with one made-up number more for the
triathlete alone: a run's LTHR of 170 bpm in her snapshot, which the file's heart
rate ceiling on its threshold runs is worked out from (the bike's stays 160). Which
file an athlete is planned with is `Athlete.file`, read through `methodology_of`.

Two more on Norwegian name double threshold days (`Athlete.doubles`; double-threshold
days, stage 3). The cyclist with double days (`NORWEGIAN_DOUBLE_CYCLIST`) is the
cyclist on Norwegian with a second window on Tuesday and on Thursday, 17:30 to 19:00,
for any sport, and double days on Tuesday and Thursday. The triathlete with double
days (`NORWEGIAN_DOUBLE_TRIATHLETE`) is the triathlete on Norwegian exactly, with
double days on Tuesday and Thursday.

The triathlete with events (`EVENTS_TRIATHLETE`, step 15 of stage 3, part 2) is
the triathlete exactly as she is, on the Polarized file, with two made-up events
before her A event (`Athlete.events`, none for the seven others): a C event on
Sunday 7 February 2027 and a B event on Saturday 6 March 2027 with 3 lighter
days, Wednesday 3 to Friday 5 March. In production an event cannot yet stand
beside an A event in force (step 17); the planner takes a list of events, and
she is given one.

Two more are planned with the Long distance file (`long_distance.yaml`; long distance,
stage 3), each for a triathlon of a named distance (`Athlete.distance`), which the
ceilings and every week of the plan read, as a generated plan's weeks read it. The
triathlete for a half distance (`LONG_DISTANCE_HALF_TRIATHLETE`) is the triathlete
exactly, with no levels, for a half distance A event. The triathlete for a full
distance (`LONG_DISTANCE_FULL_TRIATHLETE`) is the same for a full distance A event,
with her Wednesday window 06:00 to 08:00 in place of 06:00 to 07:30: the full's long
key run lasts 1 h 45 min at its first level, and her long run's day is Wednesday. The
file's build lasts 4 weeks, its peak 8 and its taper 2, so their plans start earlier
than the others' (`Athlete.first_monday`): on Monday 9 November 2026, 20 weeks before
the event's, so every phase has its whole length, the base taking the 6 weeks left.

The triathlete with a marker goal (`MARKER_TRIATHLETE`, step 16 of stage 3, part 2)
is the triathlete exactly as she is, on the Polarized file, with no event at all
and a made-up marker goal for the FTP (`Athlete.goal`, none for the others but the
triathlete with an A event and a marker goal):
its day Sunday 28 February 2027, so its test week is the week of Monday 22
February, and a block of 8 weeks, so the block is the eight weeks from Monday 4
January. Her test is the shipped `bike_ftp_test_20`, read through the loader
(`threshold_tests`, the shipped tests' file). Her outline runs from 4 January
through the test week, every week a base week with the bike as its focus, the
places counted back so that the test week is the cycle's last place, a recovery
week (`OutlineInputs.goal`); each of her weeks takes its focus
(`app.planner.focus.focus_of`) and the test week its test (`focus.holds_test`),
as a generated plan's week does, and no week takes an A event.

The triathlete with a season of two A events (`SEASON_TRIATHLETE`, step 17 of stage 3,
part 1) is the triathlete exactly as she is, on the Polarized file, with one more A
event, already run on Sunday 3 January 2027, the day before `FIRST_MONDAY`
(`Athlete.events`), besides her A event on `EVENT_DAY`; she has no B or C event and no
marker goal. Her plan's first week comes after an A event, so it is a recovery week
(`app.planner.events.after_an_a_event`, the athlete's pick 3 of 2026-12-10), and the
rest of her outline counts back from `EVENT_DAY` as the triathlete's does. The outline
takes that event (`OutlineInputs.events`) and every week takes it before her A event,
as a generated plan's events reach from the Monday before its first week.

The triathlete with an A event and a marker goal (`MARKER_EVENT_TRIATHLETE`, step 17 of
stage 3, part 2) is the triathlete exactly as she is, on the Polarized file, with her A
event on `EVENT_DAY` and, beside it (`Athlete.beside_event`), a made-up marker goal for
the FTP: its day Sunday 21 February 2027, so its test week is the week of Monday 15
February, a recovery week of her build phase, and a block of 6 weeks, from Monday 11
January, two weeks of her base and four of her build phase. Her outline is the
triathlete's, counted back from the event, its phases split where the focus begins and
ends (`OutlineInputs` with both `event_day` and `goal`); each of her weeks takes its
focus by `app.planner.focus.focus_beside_event` and its test only when
`focus.asks_test` says so, both with the outline week's phase, as a generated plan's
week does, and every week takes her A event.

The triathlete with a benchmark series (`BENCHMARK_TRIATHLETE`, step B4) is the
triathlete exactly as she is, on the Polarized file, but for one made-up number: the
completed load of her last build week before the plan is 150, a third of the
triathlete's 450, so her weeks are small. A benchmark series runs on her own FTP of
250 W (`Athlete.benchmark`, none for the others; `benchmark_of`, the shipped ride read
through the loader), so each of her recovery weeks, those of 18 January and 15
February, is asked for the benchmark ride (`app.planner.benchmarks.wished`), as a
generated plan's week is. The first, whose one key session is the lighter, holds the
ride; the second has no room for it and is planned without it (the checker's ruling F:
an honest small week). No reference load leaves the ride out of her first recovery
week and holds it in her second.

Each plan is built in order with the code that exists, and nothing here works
out a number of its own:

1. the ceilings of the phases from the weekly template, for the athlete's
   sports (`ceilings`, spec 10.2);
2. the outline with those ceilings (`build_outline`, spec 10.1, 10.2);
3. each week of the outline in order (`build_week`, spec 10.2, 10.3), for the
   athlete's sports: its windows are the template's for each planned day, the
   event's day having none; the snapshot and the levels are the same every
   week; the fitness before a week is the one the outline carries to it, from
   the fitness before the plan, stepped by `fitness_after` over `spread_week` of
   each earlier week's target, as `build_outline` steps it; the week before is
   the week built just before it, none for the first; and the week's brief is
   `week_brief(None, ...)` of the athlete's preferences and that week before,
   as a generated plan's is (the week brief, stage 3): the bricks every second
   week, none in the first; the double days the week wishes are
   `wished(athlete.doubles, kind)` of its kind, as `make_plan` asks them: the
   athlete's in a build week, none in a recovery or a taper week; and every week
   takes the athlete's events, then the A event as an event of priority A
   (`EVENTS`), as a generated plan's weeks do (`events_of`). The outline takes the
   athlete's events (`OutlineInputs.events`), and a B or a C event's day
   has no windows, as the store closes it (`closed_days`). An athlete with a
   marker goal and no A event: her outline takes the goal in place of it, and her
   weeks take their focus and, in the test week, the test, and no A event. An athlete
   with a marker goal beside her A event: her outline takes both, and her weeks take
   the A event, their focus (`focus.focus_beside_event`) and, when the week asks it
   (`focus.asks_test`), the test. An athlete with a benchmark series: each week that
   wishes the benchmark ride (`benchmarks.wished`, by its kind, its phase, her sports,
   her events and her goal) is asked for it, as `make_plan` asks.

Three of each plan's weeks are its reference weeks: the last build week of the
build phase that a recovery week follows, that recovery week, and the event's
week. An athlete with B or C events has one more for every other week whose days
hold one of their days or a lighter day (`events`), in the plan's order. An athlete with
a distance has more: the first four weeks of the peak and the first week of the taper
(`taper`). The file's cycle of build and recovery weeks is counted back from the taper,
so its peak opens on the recovery week after the build phase's last build week, which
keeps its name (`recovery`), and the peak's next three are `peak`. An athlete with a
marker goal has three of her own in their place: the block's first build week
(`focus`), its first recovery week before the test week (`focus_recovery`) and the
test week (`test`); an athlete with a marker goal beside her A event keeps the three
and has one more, the week after the goal's test week (`after_block`). An athlete whose
plan's first week comes after an A event has two more before her three: that week
(`after_event`) and the week after it (`next`). An athlete with a benchmark series has
one more: the plan's first recovery week (`first_recovery`), asked for the ride as her
`recovery` week is.

`fixture` gives them as plain data, ready for JSON, with no number rounded. A
week planned for the bike alone keeps the form of stage 2, byte for byte; a
week of other sports adds each session's `sport`, writes a step against CSS
with its `offset` in place of `fraction`, and a step by distance with its
`metres`; a work step with a heart rate ceiling adds `hr_ceiling`, with its
`below_lthr` and `beats` as the stored form has them, and a step without one
writes nothing of it; a session that is a leg of a brick adds `brick`, its place
among the legs, and a session that is no leg writes nothing of it; nothing marks a
session of a double day, which is worked out from what its day holds; a week the outline
weighed by its events writes its `weights`, and any other week nothing of them; a week with
a focus writes its `focus`, the sport, and the test week its `test`, the test's id, and any
other week nothing of them; a week of an athlete with a distance writes its `distance`, and
any other nothing of it; a week asked for the benchmark ride writes its `benchmark`, the
FTP of its series (`ftp`) and whether it holds the ride (`held`), and any other week
nothing of it, while nothing marks the ride itself, which is known by its template's id.
The cyclist's weeks are in `reference_weeks.json`, the
triathlete's in
`reference_triathlon_weeks.json`, the triathlete with a brick's in
`reference_brick_weeks.json`, the cyclist on Pyramidal's in
`reference_pyramidal_weeks.json` and the triathlete on Pyramidal's in
`reference_pyramidal_triathlon_weeks.json`, the cyclist on Norwegian's in
`reference_norwegian_weeks.json` and the triathlete on Norwegian's in
`reference_norwegian_triathlon_weeks.json`, the cyclist with double days' in
`reference_norwegian_double_weeks.json`, the triathlete with double days' in
`reference_norwegian_double_triathlon_weeks.json`, the two on Long distance's in
`reference_long_distance_half_weeks.json` and `reference_long_distance_full_weeks.json`,
the triathlete with events' in `reference_events_weeks.json`, the triathlete with a
marker goal's in `reference_marker_weeks.json`, the triathlete with a season of two A
events' in `reference_season_weeks.json`, the triathlete with an A event and a marker
goal's in `reference_marker_event_weeks.json` and the triathlete with a benchmark series'
in `reference_benchmark_weeks.json`. `--show` says a leg as a leg, each week
the bricks asked of it that it left out (`app.planner.bricks.left_out`) when there are
any, each week that wishes double days the ones it holds and the ones it left out
(`app.planner.doubles.double_days`, `left_out`), a session's heart rate ceiling once,
after its steps, when it has one, and for a week weighed by its events each B or C
event, its lighter days and the week's share of its usual target (`events_ratio`), for a
week with a focus its focus and, in the test week, the test's day or that it was left out
(`app.planner.focus.TEST_LEFT_OUT`), a test session being named by the test's name, and
for an athlete with a distance the plan's distance in her heading and, beside a key
session of a template marked long, that it is its sport's long session, and for a week
that comes after an A event that event and what the week is for it, and for a week asked
for the benchmark ride where the ride stands or that it was left out
(`app.planner.benchmarks.LEFT_OUT`), in its lines and in its line of the whole plan. Run
from `backend/`:

    uv run python -m tests.planner.reference --write   # writes the sixteen files anew
    uv run python -m tests.planner.reference --show    # prints the weeks for a person to read
"""

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, time, timedelta
from functools import cache
from pathlib import Path
from typing import Any

from app.athlete.availability import DAY_NAMES, WEEKDAYS, Limits, Weekday, Window
from app.athlete.bricks import BRICKS, BrickKind
from app.athlete.preferences import Preferences
from app.athlete.week import week_of
from app.methodology.benchmark_rides import shipped as shipped_benchmarks
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import NamedFormat, PhaseName, Sport
from app.methodology.threshold_tests import (
    LoadedThresholdTests,
    ThresholdTest,
    load_threshold_tests,
)
from app.planner import benchmarks, focus
from app.planner.bricks import left_out
from app.planner.ceiling import ceilings
from app.planner.doubles import double_days, wished
from app.planner.doubles import left_out as doubles_left_out
from app.planner.events import after_an_a_event, closed_days, light_days
from app.planner.fill import SHARES
from app.planner.model import (
    EventDay,
    Item,
    MarkerGoalRead,
    PlannedHrCeiling,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    Snapshot,
    flat_steps,
)
from app.planner.outline import (
    Outline,
    OutlineInputs,
    OutlineWeek,
    build_outline,
    events_ratio,
    fitness_after,
    spread_week,
)
from app.planner.plan import week_brief
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from app.planner.zones import ZONES, time_in_zones
from app.publishing.text import PACE_UNITS, pace_text
from app.validation.week import WeekContext, long_key_ids
from tests.planner.templates import template_of

POLARIZED_FILE = "polarized_80_20.yaml"
PYRAMIDAL_FILE = "pyramidal.yaml"
NORWEGIAN_FILE = "norwegian.yaml"
LONG_DISTANCE_FILE = "long_distance.yaml"

FIXTURE = Path(__file__).with_name("reference_weeks.json")
TRIATHLON_FIXTURE = Path(__file__).with_name("reference_triathlon_weeks.json")
BRICK_FIXTURE = Path(__file__).with_name("reference_brick_weeks.json")
PYRAMIDAL_FIXTURE = Path(__file__).with_name("reference_pyramidal_weeks.json")
PYRAMIDAL_TRIATHLON_FIXTURE = Path(__file__).with_name("reference_pyramidal_triathlon_weeks.json")
NORWEGIAN_FIXTURE = Path(__file__).with_name("reference_norwegian_weeks.json")
NORWEGIAN_TRIATHLON_FIXTURE = Path(__file__).with_name("reference_norwegian_triathlon_weeks.json")
NORWEGIAN_DOUBLE_FIXTURE = Path(__file__).with_name("reference_norwegian_double_weeks.json")
NORWEGIAN_DOUBLE_TRIATHLON_FIXTURE = Path(__file__).with_name(
    "reference_norwegian_double_triathlon_weeks.json"
)
LONG_DISTANCE_HALF_FIXTURE = Path(__file__).with_name("reference_long_distance_half_weeks.json")
LONG_DISTANCE_FULL_FIXTURE = Path(__file__).with_name("reference_long_distance_full_weeks.json")
EVENTS_FIXTURE = Path(__file__).with_name("reference_events_weeks.json")
MARKER_FIXTURE = Path(__file__).with_name("reference_marker_weeks.json")
SEASON_FIXTURE = Path(__file__).with_name("reference_season_weeks.json")
MARKER_EVENT_FIXTURE = Path(__file__).with_name("reference_marker_event_weeks.json")
BENCHMARK_FIXTURE = Path(__file__).with_name("reference_benchmark_weeks.json")

MINUTE = 60

SNAPSHOT = Snapshot(ftp=250.0, lthr=160.0)


def _window(start: time, end: time, sports: tuple[str, ...] | None = None) -> Window:
    return Window(start=start, end=end, sports=sports)


TEMPLATE: dict[Weekday, tuple[Window, ...]] = {
    "mon": (),
    "tue": (_window(time(6, 0), time(7, 30)),),
    "wed": (_window(time(6, 0), time(7, 30)),),
    "thu": (_window(time(6, 0), time(7, 30)),),
    "fri": (_window(time(6, 0), time(7, 0)),),
    "sat": (_window(time(7, 0), time(12, 0)),),
    "sun": (_window(time(7, 0), time(10, 0)),),
}
# 10 hours a week is 600 minutes.
LIMITS = Limits(max_sessions_per_day=2, weekly_minutes_max=600)
PREFERENCES = Preferences(long_ride_day="sat", rest_day="mon", easy_rides="outdoor")
# Indexes of the levels: the third of the short intervals, the second of the long.
LEVELS: dict[str, int] = {"bike_short_intervals": 2, "bike_long_intervals": 1}

FIRST_MONDAY = date(2027, 1, 4)
EVENT_DAY = date(2027, 3, 28)
# The A event as every week of a plan takes it (`app.planner.plan.events_of`): its day
# is a hard day for the days beside it (step 15 of stage 3, part 2).
EVENTS = (EventDay(day=EVENT_DAY, priority="A"),)
REFERENCE_LOAD = 350.0
FITNESS = 50.0

# The triathlete's: the cyclist's FTP and LTHR, a threshold pace of 4:30 per km
# and a CSS of 1:45 per 100 m.
TRIATHLON_SNAPSHOT = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=105.0)
SWIM_ONLY: tuple[str, ...] = ("swim",)
TRIATHLON_TEMPLATE: dict[Weekday, tuple[Window, ...]] = {
    "mon": (),
    "tue": (_window(time(6, 0), time(7, 30)), _window(time(18, 30), time(19, 30), SWIM_ONLY)),
    "wed": (_window(time(6, 0), time(7, 30)),),
    "thu": (_window(time(6, 0), time(7, 30)), _window(time(18, 30), time(19, 30), SWIM_ONLY)),
    "fri": (_window(time(6, 0), time(7, 0)),),
    "sat": (_window(time(7, 0), time(12, 0)),),
    "sun": (_window(time(7, 0), time(10, 0)),),
}
# 12 hours a week is 720 minutes.
TRIATHLON_LIMITS = Limits(max_sessions_per_day=2, weekly_minutes_max=720)
TRIATHLON_PREFERENCES = Preferences(
    long_ride_day="sat", rest_day="mon", easy_rides="outdoor", long_run_day="wed"
)
# The bike's levels as the cyclist's; the run's and the swim's key templates are
# not named, so each stands at its first level.
TRIATHLON_LEVELS: dict[str, int] = LEVELS
TRIATHLON_SPORTS: tuple[Sport, ...] = ("bike", "run", "swim")
TRIATHLON_REFERENCE_LOAD = 450.0
TRIATHLON_FITNESS = 60.0

# The triathlete's preferences with a brick of bike then run on Saturday, her
# long ride's day.
BRICK_PREFERENCES = replace(TRIATHLON_PREFERENCES, bricks=(("sat", "bike_run"),))

# The triathlete with events' two made-up events before her A event: a C event on
# Sunday 7 February 2027 and a B event on Saturday 6 March 2027 with 3 lighter days,
# Wednesday 3 to Friday 5 March.
C_EVENT_DAY = date(2027, 2, 7)
B_EVENT_DAY = date(2027, 3, 6)
B_LIGHT_DAYS = 3
TRIATHLON_EVENTS = (
    EventDay(day=C_EVENT_DAY, priority="C"),
    EventDay(day=B_EVENT_DAY, priority="B", light_days=B_LIGHT_DAYS),
)

# The triathlete with a marker goal's made-up goal: the FTP, its day Sunday 28 February
# 2027, so its test week is the week of Monday 22 February, and a block of 8 weeks, so
# the block's first day is Monday 4 January, `FIRST_MONDAY`.
MARKER_DAY = date(2027, 2, 28)
MARKER_FOCUS_WEEKS = 8
MARKER_GOAL = MarkerGoalRead(
    marker="ftp", sport="bike", day=MARKER_DAY, focus_weeks=MARKER_FOCUS_WEEKS
)

# The triathlete with a season of two A events' first one, already run: Sunday 3 January
# 2027, the day before `FIRST_MONDAY`.
SEASON_A_EVENT_DAY = date(2027, 1, 3)
SEASON_EVENTS = (EventDay(day=SEASON_A_EVENT_DAY, priority="A"),)

# The triathlete with an A event and a marker goal's made-up goal: the FTP, its day Sunday
# 21 February 2027, so its test week is the week of Monday 15 February, and a block of 6
# weeks, so the block's first day is Monday 11 January.
MARKER_EVENT_DAY = date(2027, 2, 21)
MARKER_EVENT_FOCUS_WEEKS = 6
MARKER_EVENT_GOAL = MarkerGoalRead(
    marker="ftp", sport="bike", day=MARKER_EVENT_DAY, focus_weeks=MARKER_EVENT_FOCUS_WEEKS
)


# Identity is what tells two athletes apart: `plan` is cached by athlete.
@dataclass(frozen=True, eq=False)
class Athlete:
    """A made-up athlete whose plan gives reference weeks: what the plan is built from,
    and the file its reference weeks are stored in. Each has its event on `EVENT_DAY`,
    and starts on `FIRST_MONDAY` unless it names another Monday (`first_monday`). The
    methodology is named here (`file`) and never held: every step reads it through
    `methodology_of`, which reads the Polarized file through `polarized`, so a test may
    put another file in its place."""

    name: str
    snapshot: Snapshot
    template: dict[Weekday, tuple[Window, ...]]
    limits: Limits
    preferences: Preferences
    levels: dict[str, int]
    sports: tuple[Sport, ...]
    reference_load: float
    fitness: float
    fixture: Path
    # The name of the methodology file in `INSTALLED_DIR` the athlete is planned with.
    file: str = POLARIZED_FILE
    # The weekdays the athlete names for double threshold days, in weekday order; none
    # by default. A week wishes them by its kind (`wished`).
    doubles: tuple[Weekday, ...] = ()
    # Her events, by day, besides the A event on `EVENT_DAY` every athlete has: B and C
    # events for the triathlete with events, an A event before the plan for the
    # triathlete with a season of two A events, none for the others.
    events: tuple[EventDay, ...] = ()
    # Her marker goal, none but for the triathlete with a marker goal and the triathlete
    # with an A event and a marker goal.
    goal: MarkerGoalRead | None = None
    # Whether her marker goal stands beside her A event on `EVENT_DAY`: True for the
    # triathlete with an A event and a marker goal alone. False with a goal, her plan has
    # no A event and runs to the goal's test week in place of `EVENT_DAY`.
    beside_event: bool = False
    # The named distance of her A event, a triathlon's, which the ceilings and every week
    # read (`WeekInputs.distance`); none but for the two on Long distance.
    distance: NamedFormat | None = None
    # The Monday of the plan's first week; None for `FIRST_MONDAY`.
    first_monday: date | None = None
    # The FTP of her running benchmark series, in whole watts; None, for all but the
    # triathlete with a benchmark series, with no series running. A week is asked for
    # the shipped ride on it when it wishes one (`benchmark_of`, `benchmarks.wished`).
    benchmark: int | None = None


CYCLIST = Athlete(
    name="cyclist",
    snapshot=SNAPSHOT,
    template=TEMPLATE,
    limits=LIMITS,
    preferences=PREFERENCES,
    levels=LEVELS,
    sports=("bike",),
    reference_load=REFERENCE_LOAD,
    fitness=FITNESS,
    fixture=FIXTURE,
)
TRIATHLETE = Athlete(
    name="triathlete",
    snapshot=TRIATHLON_SNAPSHOT,
    template=TRIATHLON_TEMPLATE,
    limits=TRIATHLON_LIMITS,
    preferences=TRIATHLON_PREFERENCES,
    levels=TRIATHLON_LEVELS,
    sports=TRIATHLON_SPORTS,
    reference_load=TRIATHLON_REFERENCE_LOAD,
    fitness=TRIATHLON_FITNESS,
    fixture=TRIATHLON_FIXTURE,
)
BRICK_TRIATHLETE = Athlete(
    name="triathlete with a brick",
    snapshot=TRIATHLON_SNAPSHOT,
    template=TRIATHLON_TEMPLATE,
    limits=TRIATHLON_LIMITS,
    preferences=BRICK_PREFERENCES,
    levels=TRIATHLON_LEVELS,
    sports=TRIATHLON_SPORTS,
    reference_load=TRIATHLON_REFERENCE_LOAD,
    fitness=TRIATHLON_FITNESS,
    fixture=BRICK_FIXTURE,
)
# The cyclist and the triathlete exactly, planned with the Pyramidal file. The levels
# of the two above name only Polarized's templates, so these name none: every key
# template stands at its first level.
PYRAMIDAL_CYCLIST = replace(
    CYCLIST,
    name="cyclist on Pyramidal",
    levels={},
    fixture=PYRAMIDAL_FIXTURE,
    file=PYRAMIDAL_FILE,
)
PYRAMIDAL_TRIATHLETE = replace(
    TRIATHLETE,
    name="triathlete on Pyramidal",
    levels={},
    fixture=PYRAMIDAL_TRIATHLON_FIXTURE,
    file=PYRAMIDAL_FILE,
)
# The cyclist and the triathlete exactly, planned with the Norwegian file and no levels,
# as on Pyramidal. The triathlete's snapshot alone holds a made-up run's LTHR of 170 bpm,
# from which the file's heart rate ceiling on her threshold runs is worked out; the
# cyclist plans no run, so his snapshot is the cyclist's.
NORWEGIAN_RUN_LTHR = 170.0
NORWEGIAN_CYCLIST = replace(
    CYCLIST,
    name="cyclist on Norwegian",
    levels={},
    fixture=NORWEGIAN_FIXTURE,
    file=NORWEGIAN_FILE,
)
NORWEGIAN_TRIATHLETE = replace(
    TRIATHLETE,
    name="triathlete on Norwegian",
    snapshot=replace(TRIATHLON_SNAPSHOT, run_lthr=NORWEGIAN_RUN_LTHR),
    levels={},
    fixture=NORWEGIAN_TRIATHLON_FIXTURE,
    file=NORWEGIAN_FILE,
)
# The cyclist on Norwegian with a second window on Tuesday and on Thursday, 17:30 to
# 19:00 for any sport, and double days on those two days.
DOUBLE_DAYS: tuple[Weekday, ...] = ("tue", "thu")
EVENING = _window(time(17, 30), time(19, 0))
NORWEGIAN_DOUBLE_CYCLIST = replace(
    NORWEGIAN_CYCLIST,
    name="cyclist with double days on Norwegian",
    template={
        **TEMPLATE,
        "tue": (*TEMPLATE["tue"], EVENING),
        "thu": (*TEMPLATE["thu"], EVENING),
    },
    fixture=NORWEGIAN_DOUBLE_FIXTURE,
    doubles=DOUBLE_DAYS,
)
# The triathlete on Norwegian exactly, with double days on Tuesday and Thursday.
NORWEGIAN_DOUBLE_TRIATHLETE = replace(
    NORWEGIAN_TRIATHLETE,
    name="triathlete with double days on Norwegian",
    fixture=NORWEGIAN_DOUBLE_TRIATHLON_FIXTURE,
    doubles=DOUBLE_DAYS,
)
# The triathlete exactly, with a C event and a B event before her A event (step 15 of
# stage 3, part 2). In production an event cannot yet stand beside an A event in force
# (step 17); the planner takes a list of events, which is what she is given.
EVENTS_TRIATHLETE = replace(
    TRIATHLETE,
    name="triathlete with events",
    fixture=EVENTS_FIXTURE,
    events=TRIATHLON_EVENTS,
)
# The triathlete exactly, planned with the Long distance file and no levels, for a half
# distance A event, over 20 weeks so that every phase of the file has its whole length.
LONG_DISTANCE_FIRST_MONDAY = date(2026, 11, 9)
LONG_DISTANCE_HALF_TRIATHLETE = replace(
    TRIATHLETE,
    name="triathlete for a half distance on Long distance",
    levels={},
    fixture=LONG_DISTANCE_HALF_FIXTURE,
    file=LONG_DISTANCE_FILE,
    distance="half",
    first_monday=LONG_DISTANCE_FIRST_MONDAY,
)
# The same for a full distance A event, with her Wednesday window 06:00 to 08:00 in place
# of 06:00 to 07:30: the full's long key run lasts 1 h 45 min at its first level, and her
# long run's day is Wednesday.
LONG_DISTANCE_FULL_TRIATHLETE = replace(
    LONG_DISTANCE_HALF_TRIATHLETE,
    name="triathlete for a full distance on Long distance",
    template={**TRIATHLON_TEMPLATE, "wed": (_window(time(6, 0), time(8, 0)),)},
    fixture=LONG_DISTANCE_FULL_FIXTURE,
    distance="full",
)
# The triathlete exactly, with no event at all and a marker goal for the FTP (step 16 of
# stage 3, part 2).
MARKER_TRIATHLETE = replace(
    TRIATHLETE,
    name="triathlete with a marker goal",
    fixture=MARKER_FIXTURE,
    goal=MARKER_GOAL,
)
# The triathlete exactly, with an A event already run the day before her plan's first
# week (step 17 of stage 3, part 1), so her first week comes after an A event.
SEASON_TRIATHLETE = replace(
    TRIATHLETE,
    name="triathlete with a season of two A events",
    fixture=SEASON_FIXTURE,
    events=SEASON_EVENTS,
)
# The triathlete exactly, with her A event and a marker goal for the FTP beside it (step 17
# of stage 3, part 2), whose block lies in her base and build phases.
MARKER_EVENT_TRIATHLETE = replace(
    TRIATHLETE,
    name="triathlete with an A event and a marker goal",
    fixture=MARKER_EVENT_FIXTURE,
    goal=MARKER_EVENT_GOAL,
    beside_event=True,
)
# The triathlete exactly, but for her reference load, with a benchmark series running on
# her own FTP (step B4): every recovery week of hers is asked for the benchmark ride.
# Her reference load is made up small, 150 where the triathlete's is 450, so that one of
# her two recovery weeks has no room for the ride (the checker's ruling F: an honest
# small week). No load leaves it out of the first and holds it in the second: the first
# one's key session is the lighter of the two, so it is the first that holds the ride
# and the second that is planned without it.
BENCHMARK_FTP = 250
BENCHMARK_REFERENCE_LOAD = 150.0
BENCHMARK_TRIATHLETE = replace(
    TRIATHLETE,
    name="triathlete with a benchmark series",
    reference_load=BENCHMARK_REFERENCE_LOAD,
    fixture=BENCHMARK_FIXTURE,
    benchmark=BENCHMARK_FTP,
)
ATHLETES: tuple[Athlete, ...] = (
    CYCLIST,
    TRIATHLETE,
    BRICK_TRIATHLETE,
    PYRAMIDAL_CYCLIST,
    PYRAMIDAL_TRIATHLETE,
    NORWEGIAN_CYCLIST,
    NORWEGIAN_TRIATHLETE,
    NORWEGIAN_DOUBLE_CYCLIST,
    NORWEGIAN_DOUBLE_TRIATHLETE,
    LONG_DISTANCE_HALF_TRIATHLETE,
    LONG_DISTANCE_FULL_TRIATHLETE,
    EVENTS_TRIATHLETE,
    MARKER_TRIATHLETE,
    SEASON_TRIATHLETE,
    MARKER_EVENT_TRIATHLETE,
    BENCHMARK_TRIATHLETE,
)


@cache
def polarized() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / POLARIZED_FILE)


@cache
def _installed(file: str) -> LoadedMethodology:
    return load_file(INSTALLED_DIR / file)


def methodology_of(athlete: Athlete) -> LoadedMethodology:
    """The file the athlete is planned with: the Polarized one through `polarized`, so a
    test that puts another file in its place changes every athlete planned with it."""
    return polarized() if athlete.file == POLARIZED_FILE else _installed(athlete.file)


@cache
def threshold_tests() -> LoadedThresholdTests:
    """The shipped threshold tests, read through the loader."""
    return load_threshold_tests()


def test_of(athlete: Athlete) -> ThresholdTest | None:
    """The athlete's marker goal's test, from the shipped tests' file; None with no goal."""
    return None if athlete.goal is None else threshold_tests().by_marker[athlete.goal.marker]


# A name that starts with `test_` is collected by pytest wherever it is imported.
test_of.__test__ = False  # type: ignore[attr-defined]


def benchmark_of(athlete: Athlete) -> benchmarks.Asked | None:
    """The benchmark of the athlete's running series, as a plan is asked for it
    (`PlanInputs.benchmark`): the shipped ride, read through the loader, and the FTP of
    her series; None with no series running."""
    if athlete.benchmark is None:
        return None
    return (shipped_benchmarks().ride, athlete.benchmark)


def event_day_of(athlete: Athlete) -> date | None:
    """The day of the athlete's A event: `EVENT_DAY`, but None for an athlete with a marker
    goal that does not stand beside her event (`Athlete.beside_event`), whose plan runs to
    the goal's test week."""
    return None if athlete.goal is not None and not athlete.beside_event else EVENT_DAY


def events_of(athlete: Athlete) -> tuple[EventDay, ...]:
    """The events every week of the athlete's plan takes: her events, then the A event
    (`EVENTS`), as a generated plan's weeks take them (`events_of`); with a marker goal and
    no A event (`event_day_of`) her B and C events alone."""
    return athlete.events if event_day_of(athlete) is None else (*athlete.events, *EVENTS)


@dataclass(frozen=True)
class Planned:
    """One week of the plan: the outline's week, what it was built from and what came of it.

    `which` names a reference week (`build`, `recovery`, `event`, `events`, `peak` or
    `taper`, `after_event` or `next` after an A event, `focus`, `focus_recovery` or
    `test` with a marker goal and no A event, `after_block` with a marker goal beside
    an A event, and `first_recovery` with a benchmark series), None for the others.
    `ceiling` is the ceiling of the week's phase.
    """

    which: str | None
    outline_week: OutlineWeek
    ceiling: float
    fitness_before: float
    inputs: WeekInputs
    answer: BuiltWeek | Refusal


def phase_ceilings(athlete: Athlete = CYCLIST) -> dict[PhaseName, float]:
    """The ceiling of each phase, from the weekly template, for the athlete's sports
    (spec 10.2)."""
    return ceilings(
        methodology=methodology_of(athlete),
        template=athlete.template,
        limits=athlete.limits,
        preferences=athlete.preferences,
        snapshot=athlete.snapshot,
        levels=athlete.levels,
        sports=athlete.sports,
        distance=athlete.distance,
    )


def first_monday_of(athlete: Athlete) -> date:
    """The Monday of the athlete's first week: hers, else `FIRST_MONDAY`."""
    return FIRST_MONDAY if athlete.first_monday is None else athlete.first_monday


def outline(ceilings_by_phase: dict[PhaseName, float], athlete: Athlete = CYCLIST) -> Outline:
    return build_outline(
        OutlineInputs(
            methodology=methodology_of(athlete),
            first_week=week_of(first_monday_of(athlete)),
            # With a marker goal and no A event the outline runs to its test week; beside
            # her A event it is the event's, its phases split where the focus begins and ends.
            event_day=event_day_of(athlete),
            reference_load=athlete.reference_load,
            fitness=athlete.fitness,
            ceilings=ceilings_by_phase,
            events=athlete.events,
            goal=athlete.goal,
        )
    )


def windows_of(week: OutlineWeek, athlete: Athlete = CYCLIST) -> dict[date, tuple[Window, ...]]:
    """The template's windows for each planned day of the week; none for a day not planned,
    nor for the day of a B or a C event, which is closed (as `app.planner.store` closes it)."""
    closed = closed_days(athlete.events)
    return {
        day: athlete.template[WEEKDAYS[at]] if at < week.planned_days and day not in closed else ()
        for at, day in enumerate(week.week.days)
    }


def context_of(inputs: WeekInputs) -> WeekContext:
    """What a week is checked against, as the builder checks it: its planned days' windows."""
    days = inputs.week.week.days[: inputs.week.planned_days]
    return WeekContext(
        methodology=inputs.methodology,
        windows={day: tuple(inputs.windows.get(day, ())) for day in days},
        limits=inputs.limits,
        fitness_before=inputs.fitness_before,
        before=inputs.before,
        planned_days=inputs.week.planned_days,
        events=inputs.events,
    )


def _which(weeks: Sequence[OutlineWeek], athlete: Athlete = CYCLIST) -> dict[int, str]:
    """The indexes of the reference weeks among the outline's weeks: the three, and for an
    athlete with B or C events every other week whose days hold one of their days or a
    lighter day (`events`), and for an athlete with a distance the first four weeks of the
    peak (`peak`, but for one already named) and the first week of the taper (`taper`),
    and for an athlete whose first week comes after an A event that week (`after_event`)
    and the week after it (`next`). For an athlete with a marker goal and no A event her
    own three instead (`_goal_which`); for one with a marker goal beside her A event the
    week after the goal's test week too (`after_block`); for one with a benchmark series
    the plan's first recovery week too (`first_recovery`), which is asked for the ride
    as her `recovery` week is."""
    if athlete.goal is not None and not athlete.beside_event:
        return _goal_which(weeks, athlete.goal)
    found: dict[int, str] = {}
    for index in range(len(weeks) - 1):
        one, after = weeks[index], weeks[index + 1]
        if one.phase == "build" and one.kind == "build" and after.kind == "recovery":
            found = {index: "build", index + 1: "recovery"}
    if not found:
        raise ValueError("the outline has no build week of the build phase before a recovery week")
    found[len(weeks) - 1] = "event"
    touched = closed_days(athlete.events) | light_days(athlete.events)
    for index, week in enumerate(weeks):
        if index not in found and touched.intersection(week.week.days):
            found[index] = "events"
    if athlete.distance is not None:
        # For these athletes the recovery week found above is the peak's first: the cycle
        # of build and recovery weeks is counted back from the taper, and the file's peak
        # of 8 weeks opens on a recovery week. That week keeps its name (`recovery`), and
        # the peak's next three are `peak`.
        peak = [index for index, week in enumerate(weeks) if week.phase == "peak"][:PEAK_WEEKS]
        taper = [index for index, week in enumerate(weeks) if week.phase == "taper"][:1]
        if len(peak) < PEAK_WEEKS or not taper or taper[0] in found:
            raise ValueError("the outline has no four peak weeks and a taper week")
        found.update({index: "peak" for index in peak if index not in found})
        found.update(dict.fromkeys(taper, "taper"))
    if after_an_a_event(athlete.events, weeks[0].week):
        if 0 in found or 1 in found:
            raise ValueError("the first two weeks after an A event are already reference weeks")
        found.update({0: "after_event", 1: "next"})
    if athlete.goal is not None:
        # Beside her A event: the week after the goal's test week, the first after its block.
        monday = focus.test_week(athlete.goal).first_day + timedelta(days=7)
        indexes = [index for index, week in enumerate(weeks) if week.week.first_day == monday]
        if not indexes or indexes[0] in found:
            raise ValueError("the week after the goal's block is not a week of its own")
        found[indexes[0]] = "after_block"
    if athlete.benchmark is not None:
        # The first recovery week of the plan, a smaller week than the one named above.
        first = next(index for index, week in enumerate(weeks) if week.kind == "recovery")
        if first in found:
            raise ValueError("the plan's first recovery week is already a reference week")
        found[first] = "first_recovery"
    return dict(sorted(found.items()))


# How many of the peak's first weeks are reference weeks of an athlete with a distance.
PEAK_WEEKS = 4


def _goal_which(weeks: Sequence[OutlineWeek], goal: MarkerGoalRead) -> dict[int, str]:
    """The reference weeks of an athlete with a marker goal: the first build week with the
    goal's focus (`focus`), the first recovery week with it before the test week
    (`focus_recovery`) and the test week (`test`)."""
    found: dict[int, str] = {}
    for index, week in enumerate(weeks):
        if focus.holds_test(goal, week.week):
            found[index] = "test"
        elif focus.focus_of(goal, week.week) is None:
            continue
        elif week.kind == "build" and "focus" not in found.values():
            found[index] = "focus"
        elif week.kind == "recovery" and "focus_recovery" not in found.values():
            found[index] = "focus_recovery"
    if sorted(found.values()) != ["focus", "focus_recovery", "test"]:
        raise ValueError("the outline has no focus build week, focus recovery week or test week")
    return dict(sorted(found.items()))


@cache
def plan(athlete: Athlete = CYCLIST) -> tuple[Planned, ...]:
    """Every week of the athlete's plan, the cyclist's unless told otherwise, in order,
    each built from the one before.

    A week the builder refuses is a ValueError naming its Monday and the case:
    a reference is built from a plan with no refusal.
    """
    by_phase = phase_ceilings(athlete)
    weeks = outline(by_phase, athlete).weeks
    which = _which(weeks, athlete)
    event_day = event_day_of(athlete)
    fitness = athlete.fitness
    # None for the first week: no generated week comes before it.
    before: tuple[PlannedSession, ...] | None = None
    planned: list[Planned] = []
    for index, week in enumerate(weeks):
        inputs = WeekInputs(
            methodology=methodology_of(athlete),
            week=week,
            windows=windows_of(week, athlete),
            limits=athlete.limits,
            preferences=athlete.preferences,
            snapshot=athlete.snapshot,
            levels=athlete.levels,
            fitness_before=fitness,
            before=() if before is None else before,
            sports=athlete.sports,
            brief=week_brief(None, athlete.preferences, before),
            doubles=wished(athlete.doubles, week.kind),
            # Her B and C events, then the A event, as a generated plan's weeks take them
            # (`events_of`): the A event alone for an athlete with none, and none with a
            # marker goal and no A event.
            events=events_of(athlete),
            # With a marker goal the week's focus and, when the week asks it, the test, as a
            # generated plan's week takes them (`focus_beside_event` and `asks_test` with
            # the outline week's phase, `focus_of` and `holds_test` exactly with no A
            # event); None with no goal.
            focus=(
                None
                if athlete.goal is None
                else focus.focus_beside_event(athlete.goal, week.week, week.phase, event_day)
            ),
            test=(
                test_of(athlete)
                if athlete.goal is not None
                and focus.asks_test(athlete.goal, week.week, week.phase, event_day)
                else None
            ),
            distance=athlete.distance,
            # With a benchmark series the ride, in a week that wishes it, as a generated
            # plan's week is asked for it (`benchmark_asked`); None with no series.
            benchmark=benchmarks.wished(
                benchmark_of(athlete),
                kind=week.kind,
                phase=week.phase,
                week=week.week,
                sports=athlete.sports,
                events=events_of(athlete),
                goal=athlete.goal,
            ),
        )
        answer = build_week(inputs)
        if isinstance(answer, Refusal):
            raise ValueError(f"the week of {week.week.first_day} is refused: {answer.case}")
        planned.append(
            Planned(
                which=which.get(index),
                outline_week=week,
                ceiling=by_phase.get(week.phase, 0.0),
                fitness_before=fitness,
                inputs=inputs,
                answer=answer,
            )
        )
        fitness = fitness_after(fitness, spread_week(week))
        before = answer.week.sessions
    return tuple(planned)


def reference_weeks(athlete: Athlete = CYCLIST) -> tuple[Planned, ...]:
    """The reference weeks, in the plan's order: build, recovery, event, and the weeks with
    events of an athlete who has B or C events, each in its place."""
    return tuple(one for one in plan(athlete) if one.which is not None)


def _built(planned: Planned) -> BuiltWeek:
    # `plan` refuses a plan with a refusal in it.
    if not isinstance(planned.answer, BuiltWeek):
        raise ValueError("a week of the plan is refused")
    return planned.answer


def _bike_alone(planned: Planned) -> bool:
    """Whether the week is planned for the bike alone, whose form is stage 2's."""
    return planned.inputs.sports == ("bike",)


def _minutes(seconds: int) -> int | float:
    """Minutes, whole when the seconds are whole minutes."""
    return seconds // MINUTE if seconds % MINUTE == 0 else seconds / MINUTE


def _step_data(item: Item) -> dict[str, Any]:
    if isinstance(item, PlannedRepeat):
        return {
            "kind": "repeat",
            "count": item.count,
            "steps": [_step_data(one) for one in item.steps],
        }
    # A step against CSS is an offset, not a fraction; a ride's step keeps stage 2's keys.
    data: dict[str, Any] = {
        "kind": item.kind,
        "seconds": item.seconds,
        "anchor": item.anchor,
        ("offset" if item.anchor == "css" else "fraction"): list(item.range),
        "power_equivalent": (
            None if item.power_equivalent is None else list(item.power_equivalent)
        ),
        "resolved": list(item.resolved),
    }
    if item.metres is not None:
        data["metres"] = item.metres
    # A step with a heart rate ceiling writes it as the stored form does; one without
    # writes nothing of it.
    if item.hr_ceiling is not None:
        data["hr_ceiling"] = {
            "below_lthr": item.hr_ceiling.below_lthr,
            "beats": item.hr_ceiling.beats,
        }
    return data


def _session_data(one: PlannedSession, bike_alone: bool) -> dict[str, Any]:
    sport: dict[str, Any] = {} if bike_alone else {"sport": one.sport}
    # A leg writes its place; a session that is no leg writes nothing of it.
    brick: dict[str, Any] = {} if one.brick is None else {"brick": one.brick}
    return {
        "date": one.day.isoformat(),
        "weekday": DAY_NAMES[WEEKDAYS[one.day.weekday()]],
        "start": one.start.strftime("%H:%M"),
        **sport,
        "template_id": one.template_id,
        "level": one.level,
        "environment": one.environment,
        "minutes": _minutes(one.seconds),
        "reason": one.reason,
        "load": one.load,
        "steps": [_step_data(item) for item in one.steps],
        **brick,
    }


def _week_data(planned: Planned) -> dict[str, Any]:
    week = planned.outline_week
    built = _built(planned)
    sessions = built.week.sessions
    in_zones = [time_in_zones(one.steps) for one in sessions]
    total = sum(one.total for one in in_zones)
    seconds = {zone: sum(one.seconds(zone) for one in in_zones) for zone in ZONES}
    bike_alone = _bike_alone(planned)
    return {
        "which": planned.which,
        "monday": week.week.first_day.isoformat(),
        "phase": week.phase,
        "kind": week.kind,
        # A week of an athlete with a distance writes it; any other writes nothing of it.
        **({} if planned.inputs.distance is None else {"distance": planned.inputs.distance}),
        "planned_days": week.planned_days,
        "target_load": week.target_load,
        "set_by": week.set_by,
        # A week weighed by its events writes its weights; any other writes nothing of them.
        **({} if week.weights is None else {"weights": list(week.weights)}),
        # A week with a focus writes it, and the test week its test's id; any other week
        # writes nothing of them.
        **({} if planned.inputs.focus is None else {"focus": planned.inputs.focus}),
        **({} if planned.inputs.test is None else {"test": planned.inputs.test.id}),
        # A week asked for the benchmark ride writes the FTP of its series and whether it
        # holds the ride; any other week writes nothing of it.
        **(
            {}
            if planned.inputs.benchmark is None
            else {
                "benchmark": {
                    "ftp": planned.inputs.benchmark[1],
                    "held": not benchmarks.left_out(planned.inputs.benchmark, sessions),
                }
            }
        ),
        "ceiling": planned.ceiling,
        "fitness_before": planned.fitness_before,
        "load": built.load,
        "limited_by": built.limited_by,
        "above_target": built.above_target,
        "minutes": _minutes(total),
        "zone_minutes": {zone: _minutes(seconds[zone]) for zone in ZONES},
        "zone_shares": {zone: seconds[zone] / total if total else 0.0 for zone in ZONES},
        "sessions": [_session_data(one, bike_alone) for one in sessions],
    }


def fixture(athlete: Athlete = CYCLIST) -> list[dict[str, Any]]:
    """The three reference weeks as plain data: strings, whole numbers, floats, booleans,
    None, lists and dicts with keys in a fixed order."""
    return [_week_data(one) for one in reference_weeks(athlete)]


def fixture_text(athlete: Athlete = CYCLIST) -> str:
    """The fixture as written to its file: indented, a newline at the end."""
    return json.dumps(fixture(athlete), indent=2) + "\n"


# --- for a person to read -----------------------------------------------------------------


def _length(seconds: int) -> str:
    minutes, rest = divmod(seconds, MINUTE)
    if rest == 0:
        return f"{minutes} min"
    if minutes == 0:
        return f"{rest} s"
    return f"{minutes} min {rest} s"


def _read_minutes(seconds: int) -> str:
    """Minutes for a person, to one decimal, a whole number of them without one: `587.7`,
    `544.3`, `60`. The triathlete's lines use it; the cyclist's keep `_minutes` as before."""
    shown = f"{seconds / MINUTE:.1f}"
    return shown.removesuffix(".0")


def _step_text(step: PlannedStep) -> str:
    low, high = step.resolved
    unit = PACE_UNITS.get(step.anchor)
    if unit is not None:
        # A pace as the workout text writes it, the faster end (the smaller number) first.
        length = _length(step.seconds) if step.metres is None else f"{step.metres} m"
        return f"{length} at {pace_text(low, unit)} to {pace_text(high, unit)}"
    unit = "W" if step.anchor == "ftp" else "bpm"
    return f"{_length(step.seconds)} at {low} to {high} {unit}"


def described_item(item: Item) -> str:
    """A step or a repeat in words: `20 min at 140 to 188 W`, `3 x (8 min at ..., 2 min at ...)`;
    a pace `4 min at 4:05/km to 4:20/km`, a swim step by distance `100 m at 1:41/100m to
    1:44/100m`."""
    if isinstance(item, PlannedRepeat):
        return f"{item.count} x ({', '.join(_step_text(one) for one in item.steps)})"
    return _step_text(item)


def _day(day: date) -> str:
    return f"{day.strftime('%a')} {day.day} {day.strftime('%b')}"


def _names(methodology: LoadedMethodology) -> dict[str, str]:
    names: dict[str, str] = {}
    for phase in ("base", "build", "peak", "taper"):
        merged = methodology.phase(phase)
        for key in merged.key_sessions.templates:
            names[key.id] = key.name
        for fill in merged.fill_sessions.templates:
            names[fill.id] = fill.name
    # A test session is named by its test's id, which no template of an installed file has.
    for test in threshold_tests().file.tests:
        names[test.id] = test.name
    # So is a benchmark ride, by its benchmark's id.
    for ride in shipped_benchmarks().file.benchmarks:
        names[ride.id] = ride.name
    return names


def _week_lines(planned: Planned) -> list[str]:
    week = planned.outline_week
    built = _built(planned)
    sessions = built.week.sessions
    in_zones = [time_in_zones(one.steps) for one in sessions]
    total = sum(one.total for one in in_zones)
    shares = ", ".join(
        f"{zone} {sum(one.seconds(zone) for one in in_zones) / total:.1%}" for zone in ZONES
    )
    last_planned = week.week.first_day + timedelta(days=week.planned_days - 1)
    marked = ", above target" if built.above_target else ""
    bike_alone = _bike_alone(planned)
    stopped = "easy riding" if bike_alone else "easy sessions"
    week_minutes = _minutes(total) if bike_alone else _read_minutes(total)
    # `focus_recovery` is said `Focus recovery`, `after_block` `After block`.
    which = (planned.which or "").replace("_", " ").capitalize()
    lines = [
        f"{which} week, {_day(week.week.first_day)} to "
        f"{_day(last_planned)} {last_planned.year}: {week.phase} phase, {week.kind} week; "
        f"target {week.target_load:.1f} ({week.set_by}), load {built.load:.1f}{marked}; "
        f"{stopped} stopped by {built.limited_by}; {week_minutes} min; {shares}"
    ]
    if not bike_alone:
        lines.append(f"  By sport: {_by_sport(planned)}")
    lines.extend(f"  {words}" for words in _events_lines(planned))
    lines.extend(f"  {words}" for words in _after_event_lines(planned))
    inputs = planned.inputs
    kinds = dict(inputs.preferences.bricks)
    missing = left_out(
        _bricks_asked(inputs),
        week.week,
        week.planned_days,
        inputs.preferences.rest_day,
        inputs.sports,
        sessions,
    )
    if missing:
        lines.append(
            "  Bricks left out: "
            + "; ".join(f"{_day(day)} ({_kind_words(kind)})" for day, kind in missing)
        )
    if inputs.doubles:
        lines.append(f"  Double days: {_doubles_words(planned)}")
    lines.extend(f"  {words}" for words in _focus_lines(planned))
    lines.extend(f"  {words}" for words in _benchmark_lines(planned))
    names = _names(inputs.methodology)
    long_ids = long_key_ids(inputs.methodology.phase(week.phase))
    for one in sessions:
        level = "" if one.level is None else f", level {one.level}"
        if one.key and one.template_id in long_ids:
            level += f", the {one.sport}'s long session"
        if one.brick is not None:
            kind = kinds[WEEKDAYS[one.day.weekday()]]
            level += f", brick, leg {one.brick} of {len(BRICKS[kind])}: {_kind_words(kind)}"
        if bike_alone:
            lines.append(
                f"  {_day(one.day)} {one.start.strftime('%H:%M')}  {names[template_of(one)]}{level}"
                f"  {_minutes(one.seconds)} min  {one.reason}  load {one.load:.1f}"
            )
        else:
            lines.append(
                f"  {_day(one.day)} {one.start.strftime('%H:%M')}  {one.sport:<4}  "
                f"{names[template_of(one)]}{level} ({template_of(one)}, {one.environment})"
                f"  {_read_minutes(one.seconds)} min  {one.reason}  load {one.load:.1f}"
            )
        lines.extend(f"      {described_item(item)}" for item in one.steps)
        lines.extend(f"      {words}" for words in _hr_ceiling_lines(one))
    return lines


def _hr_ceiling_lines(one: PlannedSession) -> list[str]:
    """A session's heart rate ceilings in words, once for each one its steps hold, in the
    order its steps first hold it: `heart rate at or below 155 bpm on the work steps (5
    below LTHR)`. None for a session with no ceiling, so the lines of a file without one
    are as they were."""
    found: list[PlannedHrCeiling] = []
    for step in flat_steps(one.steps):
        if step.hr_ceiling is not None and step.hr_ceiling not in found:
            found.append(step.hr_ceiling)
    lines = []
    for ceiling in found:
        at = "no LTHR to work it out from" if ceiling.beats is None else f"{ceiling.beats} bpm"
        lines.append(
            f"heart rate at or below {at} on the work steps ({ceiling.below_lthr} below LTHR)"
        )
    return lines


def _focus_lines(planned: Planned) -> list[str]:
    """A week's focus in words, and in the test week where its test stands or that it was
    left out: `Focus: bike`, `Test: FTP test, 20 minutes on Sat 27 Feb at 07:00`, or the
    sentence of a test left out (`focus.TEST_LEFT_OUT`). None for a week with no focus,
    so the lines of an athlete with no marker goal are as they were."""
    inputs = planned.inputs
    if inputs.focus is None:
        return []
    lines = [f"Focus: {inputs.focus}"]
    test = inputs.test
    if test is not None:
        held = [one for one in _built(planned).week.sessions if one.template_id == test.id]
        if held:
            lines.extend(
                f"Test: {test.name} on {_day(one.day)} at {one.start.strftime('%H:%M')}"
                for one in held
            )
        else:
            lines.append(f"Test: {focus.TEST_LEFT_OUT}")
    return lines


def _benchmark_lines(planned: Planned) -> list[str]:
    """For a week asked for the benchmark ride, where the ride stands or that it was left
    out: `Benchmark ride: Sun 21 Feb at 07:00, on the series' FTP of 250 W`, or the
    sentence of a ride left out (`benchmarks.LEFT_OUT`). None for a week not asked, so
    the lines of an athlete with no series are as they were."""
    asked = planned.inputs.benchmark
    if asked is None:
        return []
    held = benchmarks.rides(_built(planned).week.sessions)
    if not held:
        return [f"Benchmark ride: {benchmarks.LEFT_OUT}"]
    return [
        f"Benchmark ride: {_day(one.day)} at {one.start.strftime('%H:%M')}, on the series' "
        f"FTP of {asked[1]} W"
        for one in held
    ]


def _after_event_lines(planned: Planned) -> list[str]:
    """For a week that comes after an A event (`after_an_a_event`), that event and what the
    week is for it: `After the A event on Sun 3 Jan: a recovery week`, or a taper week,
    which it stays. None for any other week, so the lines of an athlete with no A event
    before her plan are as they were."""
    week = planned.outline_week
    if not after_an_a_event(planned.inputs.events, week.week):
        return []
    monday = week.week.first_day
    days = [
        one.day
        for one in planned.inputs.events
        if one.priority == "A" and monday - timedelta(days=7) <= one.day < monday
    ]
    return [f"After the A event on {_day(day)}: a {week.kind} week" for day in days]


def _doubles_words(planned: Planned) -> str:
    """The double days a week wished, each held or left out: `Tue 9 Feb held; Thu 11 Feb
    left out`. Said only for a week that wishes some, so the lines of an athlete who
    names none are as they were."""
    inputs = planned.inputs
    sessions = _built(planned).week.sessions
    phase = inputs.methodology.phase(planned.outline_week.phase)
    # Every wished day is held (`double_days`) or left out (`left_out`), never both.
    held = {WEEKDAYS[day.weekday()] for day in double_days(sessions, phase)}
    missing = doubles_left_out(inputs.doubles, sessions, phase)
    days = dict(zip(WEEKDAYS, planned.outline_week.week.days, strict=True))
    return "; ".join(
        f"{_day(days[one])} {'left out' if one in missing else 'held'}"
        for one in inputs.doubles
        if one in held or one in missing
    )


def _events_lines(planned: Planned) -> list[str]:
    """A week's B and C events in words, and its share of its usual target, for a week the
    outline weighed by them (`weights`): `C event on Sun 7 Feb: its day closed, it stands
    for a key session`, `B event on Sat 6 Mar: ...; 3 lighter days before it, in this week
    Wed 3 Mar, ...`, then `Target: 85.7% of the week's usual target, by what its days weigh
    (...)`, the share being `events_ratio`. None for any other week, so the
    lines of an athlete with no event besides her A event are as they were."""
    week = planned.outline_week
    if week.weights is None:
        return []
    days = week.week.days
    events = planned.inputs.events
    lighter = light_days(events)
    lines = []
    for one in events:
        if one.priority == "A":
            continue
        # Its own lighter days that fall in this week.
        first = one.day - timedelta(days=one.light_days)
        held = [day for day in sorted(lighter) if first <= day < one.day and day in days]
        said = f"{one.priority} event on {_day(one.day)}"
        if one.day in days:
            said += ": its day closed, it stands for a key session"
        else:
            said += ", outside this week"
        if one.priority == "B":
            said += (
                f"; {one.light_days} lighter days before it, in this week "
                + (", ".join(_day(day) for day in held) if held else "none")
                + " (no key session, no brick, every session at its least)"
            )
        if one.day in days or held:
            lines.append(said)
    weighed = ", ".join(
        f"{_day(day)} {weight:g}" for day, weight in zip(days, week.weights, strict=True)
    )
    lines.append(
        f"Target: {events_ratio(week.planned_days, week.weights):.1%} of the week's usual "
        f"target, by what its days weigh ({weighed})"
    )
    return lines


def _bricks_asked(inputs: WeekInputs) -> tuple[tuple[Weekday, BrickKind], ...]:
    """The bricks the week was asked to hold: its brief's, which `plan` always fills for an
    athlete with a brick day, else the preferences', which are then none."""
    brief = inputs.brief
    if brief is not None and brief.bricks is not None:
        return brief.bricks
    return inputs.preferences.bricks


def _kind_words(kind: BrickKind) -> str:
    """A kind of brick in words, its legs in race order: `bike, then run`."""
    return ", then ".join(BRICKS[kind])


def _by_sport(planned: Planned) -> str:
    """Each planned sport's minutes and share of the week's time, beside its default share
    (`SHARES`), rescaled over the planned sports."""
    sessions = _built(planned).week.sessions
    total = sum(one.seconds for one in sessions)
    sports = planned.inputs.sports
    shares = sum(SHARES[sport] for sport in sports)
    parts = []
    for sport in sports:
        seconds = sum(one.seconds for one in sessions if one.sport == sport)
        share = seconds / total if total else 0.0
        default = SHARES[sport] / shares
        parts.append(f"{sport} {_read_minutes(seconds)} min, {share:.1%} (default {default:.0%})")
    return "; ".join(parts)


def _plan_line(planned: Planned) -> str:
    week = planned.outline_week
    built = _built(planned)
    sessions = built.week.sessions
    keys = sum(one.key for one in sessions)
    easy = [one.seconds for one in sessions if not one.key]
    longest = f"{_minutes(max(easy))} min" if easy else "none"
    marked = "  above target" if built.above_target else ""
    marked += _benchmark_words(planned)
    return (
        f"{week.week.first_day}  {week.phase:<5}  {week.kind:<8}  {week.planned_days} days  "
        f"target {week.target_load:.1f} ({week.set_by})  load {built.load:.1f}  "
        f"{keys} key, {len(easy)} easy  "
        f"{_minutes(sum(one.seconds for one in sessions))} min  longest easy {longest}  "
        f"limited by {built.limited_by}{marked}"
    )


def _benchmark_words(planned: Planned) -> str:
    """For the plan's line of a week asked for the benchmark ride, whether it holds it:
    `  benchmark: held` or `  benchmark: left out`. Nothing for a week not asked."""
    asked = planned.inputs.benchmark
    if asked is None:
        return ""
    sessions = _built(planned).week.sessions
    return f"  benchmark: {'left out' if benchmarks.left_out(asked, sessions) else 'held'}"


def _sports_plan_line(planned: Planned) -> str:
    """A week of several sports in one line, with its key templates in order of day."""
    week = planned.outline_week
    built = _built(planned)
    sessions = built.week.sessions
    keys = ", ".join(template_of(one) for one in sessions if one.key) or "none"
    marked = "  above target" if built.above_target else ""
    # A week weighed by its events says its share of its usual target; any other, nothing.
    weighed = (
        ""
        if week.weights is None
        else f"  events: {events_ratio(week.planned_days, week.weights):.1%} of usual target"
    )
    # A week with a focus says it, and the test week its test, held or not; any other,
    # nothing.
    inputs = planned.inputs
    if inputs.focus is not None:
        weighed += f"  focus: {inputs.focus}"
    if inputs.test is not None:
        held = focus.test_held(sessions, inputs.test)
        weighed += f"  test: {inputs.test.id}{'' if held else ' left out'}"
    # A week that comes after an A event says so; any other, nothing.
    if after_an_a_event(inputs.events, week.week):
        weighed += "  after an A event"
    weighed += _benchmark_words(planned)
    return (
        f"{week.week.first_day}  {week.phase:<5}  {week.kind:<8}  {week.planned_days} days  "
        f"target {week.target_load:.1f} ({week.set_by})  load {built.load:.1f}  "
        f"{_read_minutes(sum(one.seconds for one in sessions))} min  "
        f"limited by {built.limited_by}{marked}  keys: {keys}{weighed}"
    )


def shown(athlete: Athlete = CYCLIST) -> str:
    """The athlete's reference weeks, then the whole plan a line a week; loads to one decimal,
    shares to tenths of a percent."""
    lines: list[str] = []
    for planned in reference_weeks(athlete):
        lines.extend(_week_lines(planned))
        lines.append("")
    lines.append("The whole plan:")
    line = _plan_line if athlete.sports == ("bike",) else _sports_plan_line
    lines.extend(line(one) for one in plan(athlete))
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="The reference weeks (spec 11.3).")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--write", action="store_true", help="write the sixteen fixture files anew")
    what.add_argument("--show", action="store_true", help="print the weeks for a person")
    arguments = parser.parse_args(argv)
    if arguments.write:
        for athlete in ATHLETES:
            athlete.fixture.write_text(fixture_text(athlete), encoding="utf-8")
    else:
        print(shown(CYCLIST), end="")
        print()
        print("The triathlete:")
        print()
        print(shown(TRIATHLETE), end="")
        print()
        print("The triathlete with a brick:")
        print()
        print(shown(BRICK_TRIATHLETE), end="")
        print()
        print("The cyclist on Pyramidal:")
        print()
        print(shown(PYRAMIDAL_CYCLIST), end="")
        print()
        print("The triathlete on Pyramidal:")
        print()
        print(shown(PYRAMIDAL_TRIATHLETE), end="")
        print()
        print("The cyclist on Norwegian:")
        print()
        print(shown(NORWEGIAN_CYCLIST), end="")
        print()
        print("The triathlete on Norwegian:")
        print()
        print(shown(NORWEGIAN_TRIATHLETE), end="")
        print()
        print("The cyclist with double days on Norwegian:")
        print()
        print(shown(NORWEGIAN_DOUBLE_CYCLIST), end="")
        print()
        print("The triathlete with double days on Norwegian:")
        print()
        print(shown(NORWEGIAN_DOUBLE_TRIATHLETE), end="")
        print()
        print("The triathlete on Long distance, for a half distance triathlon:")
        print()
        print(shown(LONG_DISTANCE_HALF_TRIATHLETE), end="")
        print()
        print("The triathlete on Long distance, for a full distance triathlon:")
        print()
        print(shown(LONG_DISTANCE_FULL_TRIATHLETE), end="")
        print()
        print("The triathlete with events:")
        print()
        print(shown(EVENTS_TRIATHLETE), end="")
        print()
        print("The triathlete with a marker goal:")
        print()
        print(shown(MARKER_TRIATHLETE), end="")
        print()
        print("The triathlete with a season of two A events:")
        print()
        print(shown(SEASON_TRIATHLETE), end="")
        print()
        print("The triathlete with an A event and a marker goal:")
        print()
        print(shown(MARKER_EVENT_TRIATHLETE), end="")
        print()
        print("The triathlete with a benchmark series:")
        print()
        print(shown(BENCHMARK_TRIATHLETE), end="")


if __name__ == "__main__":
    main()
