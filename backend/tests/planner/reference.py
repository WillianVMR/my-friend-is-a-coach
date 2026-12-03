"""The reference weeks (spec 11.3): the plan of one made-up cyclist on the Polarized file.

Everything about the cyclist is invented; nothing is taken from a real athlete.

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

The plan is built in order with the code that exists, and nothing here works
out a number of its own:

1. the ceilings of the phases from the weekly template (`ceilings`, spec 10.2);
2. the outline with those ceilings (`build_outline`, spec 10.1, 10.2);
3. each week of the outline in order (`build_week`, spec 10.2, 10.3): its
   windows are the template's for each planned day, the event's day having
   none; the snapshot and the levels are the same every week; the fitness
   before a week is the one the outline carries to it, from the fitness before
   the plan, stepped by `fitness_after` over `spread` of each earlier week's
   target, as `build_outline` steps it; the week before is the week built just
   before it, none for the first.

Three of those weeks are the reference weeks: the last build week of the build
phase that a recovery week follows, that recovery week, and the event's week.

`fixture` gives them as plain data, ready for JSON, with no number rounded.
Run from `backend/`:

    uv run python -m tests.planner.reference --write   # writes reference_weeks.json anew
    uv run python -m tests.planner.reference --show    # prints the weeks for a person to read
"""

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from functools import cache
from pathlib import Path
from typing import Any

from app.athlete.availability import DAY_NAMES, WEEKDAYS, Limits, Weekday, Window
from app.athlete.preferences import Preferences
from app.athlete.week import week_of
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import PhaseName
from app.planner.ceiling import ceilings
from app.planner.model import Item, PlannedRepeat, PlannedSession, PlannedStep, Snapshot
from app.planner.outline import (
    Outline,
    OutlineInputs,
    OutlineWeek,
    build_outline,
    fitness_after,
    spread,
)
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from app.planner.zones import ZONES, time_in_zones
from app.validation.week import WeekContext

FIXTURE = Path(__file__).with_name("reference_weeks.json")

MINUTE = 60

SNAPSHOT = Snapshot(ftp=250.0, lthr=160.0)


def _window(start: time, end: time) -> Window:
    return Window(start=start, end=end, sports=None)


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
REFERENCE_LOAD = 350.0
FITNESS = 50.0


@cache
def polarized() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "polarized_80_20.yaml")


@dataclass(frozen=True)
class Planned:
    """One week of the plan: the outline's week, what it was built from and what came of it.

    `which` names a reference week (`build`, `recovery` or `event`), None for
    the others. `ceiling` is the ceiling of the week's phase.
    """

    which: str | None
    outline_week: OutlineWeek
    ceiling: float
    fitness_before: float
    inputs: WeekInputs
    answer: BuiltWeek | Refusal


def phase_ceilings() -> dict[PhaseName, float]:
    """The ceiling of each phase, from the weekly template (spec 10.2)."""
    return ceilings(
        methodology=polarized(),
        template=TEMPLATE,
        limits=LIMITS,
        preferences=PREFERENCES,
        snapshot=SNAPSHOT,
        levels=LEVELS,
    )


def outline(ceilings_by_phase: dict[PhaseName, float]) -> Outline:
    return build_outline(
        OutlineInputs(
            methodology=polarized(),
            first_week=week_of(FIRST_MONDAY),
            event_day=EVENT_DAY,
            reference_load=REFERENCE_LOAD,
            fitness=FITNESS,
            ceilings=ceilings_by_phase,
        )
    )


def windows_of(week: OutlineWeek) -> dict[date, tuple[Window, ...]]:
    """The template's windows for each planned day of the week; none for a day not planned."""
    return {
        day: TEMPLATE[WEEKDAYS[at]] if at < week.planned_days else ()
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
    )


def _which(weeks: Sequence[OutlineWeek]) -> dict[int, str]:
    """The indexes of the three reference weeks among the outline's weeks."""
    found: dict[int, str] = {}
    for index in range(len(weeks) - 1):
        one, after = weeks[index], weeks[index + 1]
        if one.phase == "build" and one.kind == "build" and after.kind == "recovery":
            found = {index: "build", index + 1: "recovery"}
    if not found:
        raise ValueError("the outline has no build week of the build phase before a recovery week")
    found[len(weeks) - 1] = "event"
    return found


@cache
def plan() -> tuple[Planned, ...]:
    """Every week of the plan, in order, each built from the one before.

    A week the builder refuses is a ValueError naming its Monday and the case:
    a reference is built from a plan with no refusal.
    """
    by_phase = phase_ceilings()
    weeks = outline(by_phase).weeks
    which = _which(weeks)
    fitness = FITNESS
    before: tuple[PlannedSession, ...] = ()
    planned: list[Planned] = []
    for index, week in enumerate(weeks):
        inputs = WeekInputs(
            methodology=polarized(),
            week=week,
            windows=windows_of(week),
            limits=LIMITS,
            preferences=PREFERENCES,
            snapshot=SNAPSHOT,
            levels=LEVELS,
            fitness_before=fitness,
            before=before,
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
        fitness = fitness_after(fitness, spread(week.target_load, week.planned_days))
        before = answer.week.sessions
    return tuple(planned)


def reference_weeks() -> tuple[Planned, ...]:
    """The three reference weeks, in the plan's order: build, recovery, event."""
    return tuple(one for one in plan() if one.which is not None)


def _built(planned: Planned) -> BuiltWeek:
    # `plan` refuses a plan with a refusal in it.
    if not isinstance(planned.answer, BuiltWeek):
        raise ValueError("a week of the plan is refused")
    return planned.answer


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
    return {
        "kind": item.kind,
        "seconds": item.seconds,
        "anchor": item.anchor,
        "fraction": list(item.fraction),
        "power_equivalent": (
            None if item.power_equivalent is None else list(item.power_equivalent)
        ),
        "resolved": list(item.resolved),
    }


def _session_data(one: PlannedSession) -> dict[str, Any]:
    return {
        "date": one.day.isoformat(),
        "weekday": DAY_NAMES[WEEKDAYS[one.day.weekday()]],
        "start": one.start.strftime("%H:%M"),
        "template_id": one.template_id,
        "level": one.level,
        "environment": one.environment,
        "minutes": _minutes(one.seconds),
        "reason": one.reason,
        "load": one.load,
        "steps": [_step_data(item) for item in one.steps],
    }


def _week_data(planned: Planned) -> dict[str, Any]:
    week = planned.outline_week
    built = _built(planned)
    sessions = built.week.sessions
    in_zones = [time_in_zones(one.steps) for one in sessions]
    total = sum(one.total for one in in_zones)
    seconds = {zone: sum(one.seconds(zone) for one in in_zones) for zone in ZONES}
    return {
        "which": planned.which,
        "monday": week.week.first_day.isoformat(),
        "phase": week.phase,
        "kind": week.kind,
        "planned_days": week.planned_days,
        "target_load": week.target_load,
        "set_by": week.set_by,
        "ceiling": planned.ceiling,
        "fitness_before": planned.fitness_before,
        "load": built.load,
        "limited_by": built.limited_by,
        "above_target": built.above_target,
        "minutes": _minutes(total),
        "zone_minutes": {zone: _minutes(seconds[zone]) for zone in ZONES},
        "zone_shares": {zone: seconds[zone] / total if total else 0.0 for zone in ZONES},
        "sessions": [_session_data(one) for one in sessions],
    }


def fixture() -> list[dict[str, Any]]:
    """The three reference weeks as plain data: strings, whole numbers, floats, booleans,
    None, lists and dicts with keys in a fixed order."""
    return [_week_data(one) for one in reference_weeks()]


def fixture_text() -> str:
    """The fixture as written to its file: indented, a newline at the end."""
    return json.dumps(fixture(), indent=2) + "\n"


# --- for a person to read -----------------------------------------------------------------


def _length(seconds: int) -> str:
    minutes, rest = divmod(seconds, MINUTE)
    if rest == 0:
        return f"{minutes} min"
    if minutes == 0:
        return f"{rest} s"
    return f"{minutes} min {rest} s"


def _step_text(step: PlannedStep) -> str:
    unit = "W" if step.anchor == "ftp" else "bpm"
    low, high = step.resolved
    return f"{_length(step.seconds)} at {low} to {high} {unit}"


def described_item(item: Item) -> str:
    """A step or a repeat in words: `20 min at 140 to 188 W`, `3 x (8 min at ..., 2 min at ...)`."""
    if isinstance(item, PlannedRepeat):
        return f"{item.count} x ({', '.join(_step_text(one) for one in item.steps)})"
    return _step_text(item)


def _day(day: date) -> str:
    return f"{day.strftime('%a')} {day.day} {day.strftime('%b')}"


def _names() -> dict[str, str]:
    names: dict[str, str] = {}
    for phase in ("base", "build", "peak", "taper"):
        merged = polarized().phase(phase)
        for key in merged.key_sessions.templates:
            names[key.id] = key.name
        for fill in merged.fill_sessions.templates:
            names[fill.id] = fill.name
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
    lines = [
        f"{(planned.which or '').capitalize()} week, {_day(week.week.first_day)} to "
        f"{_day(last_planned)} {last_planned.year}: {week.phase} phase, {week.kind} week; "
        f"target {week.target_load:.1f} ({week.set_by}), load {built.load:.1f}{marked}; "
        f"easy riding stopped by {built.limited_by}; {_minutes(total)} min; {shares}"
    ]
    names = _names()
    for one in sessions:
        level = "" if one.level is None else f", level {one.level}"
        lines.append(
            f"  {_day(one.day)} {one.start.strftime('%H:%M')}  {names[one.template_id]}{level}"
            f"  {_minutes(one.seconds)} min  {one.reason}  load {one.load:.1f}"
        )
        lines.extend(f"      {described_item(item)}" for item in one.steps)
    return lines


def _plan_line(planned: Planned) -> str:
    week = planned.outline_week
    built = _built(planned)
    sessions = built.week.sessions
    keys = sum(one.key for one in sessions)
    easy = [one.seconds for one in sessions if not one.key]
    longest = f"{_minutes(max(easy))} min" if easy else "none"
    marked = "  above target" if built.above_target else ""
    return (
        f"{week.week.first_day}  {week.phase:<5}  {week.kind:<8}  {week.planned_days} days  "
        f"target {week.target_load:.1f} ({week.set_by})  load {built.load:.1f}  "
        f"{keys} key, {len(easy)} easy  "
        f"{_minutes(sum(one.seconds for one in sessions))} min  longest easy {longest}  "
        f"limited by {built.limited_by}{marked}"
    )


def shown() -> str:
    """The three weeks, then the whole plan a line a week; loads to one decimal, shares to
    tenths of a percent."""
    lines: list[str] = []
    for planned in reference_weeks():
        lines.extend(_week_lines(planned))
        lines.append("")
    lines.append("The whole plan:")
    lines.extend(_plan_line(one) for one in plan())
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="The reference weeks (spec 11.3).")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--write", action="store_true", help="write the fixture file anew")
    what.add_argument("--show", action="store_true", help="print the weeks for a person")
    arguments = parser.parse_args(argv)
    if arguments.write:
        FIXTURE.write_text(fixture_text(), encoding="utf-8")
    else:
        print(shown(), end="")


if __name__ == "__main__":
    main()
