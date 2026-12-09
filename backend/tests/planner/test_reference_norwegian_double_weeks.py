"""The reference weeks of the two made-up athletes with double threshold days on Norwegian
(spec 11.3, R77; double-threshold days, stage 3): `tests.planner.reference`,
`NORWEGIAN_DOUBLE_CYCLIST` and `NORWEGIAN_DOUBLE_TRIATHLETE`.

The cyclist with double days is the cyclist on Norwegian with a second window on
Tuesday and on Thursday, 17:30 to 19:00 for any sport; the triathlete with double days
is the triathlete on Norwegian exactly. Both name Tuesday and Thursday.

The shipped Norwegian file (version 2) plans double days with `per_week_max` 2 and
`hours_between_min` 6, and `per_week.max` 3 key sessions a week. What is fixed in code:
a double day's sessions at their template's first level, double days in build weeks
only (`wished`). Every fact below is worked out from the athletes, the file and those
rules, not read from what the plans built; which weeks hold two, one or no double day
is pinned by the fixtures alone.
"""

import json
from dataclasses import replace
from datetime import date, time
from pathlib import Path

import pytest

from app.athlete.availability import WEEKDAYS, Window
from app.planner.doubles import double_days
from app.planner.model import PlannedSession
from app.planner.week import BuiltWeek
from app.validation.week import validate_week
from tests.planner.reference import (
    NORWEGIAN_CYCLIST,
    NORWEGIAN_DOUBLE_CYCLIST,
    NORWEGIAN_DOUBLE_FIXTURE,
    NORWEGIAN_DOUBLE_TRIATHLETE,
    NORWEGIAN_DOUBLE_TRIATHLON_FIXTURE,
    NORWEGIAN_TRIATHLETE,
    Athlete,
    Planned,
    context_of,
    fixture,
    methodology_of,
    plan,
)
from tests.planner.test_reference_weeks import differences

HOUR = 3_600
# The file's block (`norwegian.yaml`): at most 2 double days a week, 6 hours from the
# end of a day's first session to the start of its second; at most 3 key sessions a
# week, which W-KEYS counts in days, a double day once.
PER_WEEK_MAX = 2
HOURS_BETWEEN_MIN = 6
KEY_DAYS_MAX = 3

ATHLETES = (NORWEGIAN_DOUBLE_CYCLIST, NORWEGIAN_DOUBLE_TRIATHLETE)
BY_NAME = pytest.mark.parametrize("athlete", ATHLETES, ids=["cyclist", "triathlete"])


def built_of(planned: Planned) -> BuiltWeek:
    assert isinstance(planned.answer, BuiltWeek), planned.answer
    return planned.answer


def sessions_of(planned: Planned) -> tuple[PlannedSession, ...]:
    return built_of(planned).week.sessions


def doubles_of(
    athlete: Athlete, planned: Planned
) -> dict[date, tuple[PlannedSession, PlannedSession]]:
    phase = methodology_of(athlete).phase(planned.outline_week.phase)
    return dict(double_days(sessions_of(planned), phase))


# --- the athletes ------------------------------------------------------------------------


def test_the_cyclist_with_double_days_is_the_cyclist_on_norwegian_with_two_evening_windows() -> (
    None
):
    athlete = NORWEGIAN_DOUBLE_CYCLIST
    evening = Window(start=time(17, 30), end=time(19, 0), sports=None)
    assert athlete.doubles == ("tue", "thu")
    assert athlete.template == {
        **NORWEGIAN_CYCLIST.template,
        "tue": (*NORWEGIAN_CYCLIST.template["tue"], evening),
        "thu": (*NORWEGIAN_CYCLIST.template["thu"], evening),
    }
    # The cyclist on Norwegian had one window on each of those days.
    assert len(NORWEGIAN_CYCLIST.template["tue"]) == len(NORWEGIAN_CYCLIST.template["thu"]) == 1
    # Everything else is the cyclist on Norwegian's.
    assert (
        replace(
            athlete,
            name=NORWEGIAN_CYCLIST.name,
            fixture=NORWEGIAN_CYCLIST.fixture,
            doubles=(),
            template=NORWEGIAN_CYCLIST.template,
        ).__dict__
        == NORWEGIAN_CYCLIST.__dict__
    )
    assert NORWEGIAN_CYCLIST.doubles == ()


def test_the_triathlete_with_double_days_is_the_triathlete_on_norwegian_exactly() -> None:
    athlete = NORWEGIAN_DOUBLE_TRIATHLETE
    assert athlete.doubles == ("tue", "thu")
    assert (
        replace(
            athlete,
            name=NORWEGIAN_TRIATHLETE.name,
            fixture=NORWEGIAN_TRIATHLETE.fixture,
            doubles=(),
        ).__dict__
        == NORWEGIAN_TRIATHLETE.__dict__
    )
    assert NORWEGIAN_TRIATHLETE.doubles == ()


@BY_NAME
def test_both_are_planned_with_the_shipped_norwegian_file_and_its_double_days(
    athlete: Athlete,
) -> None:
    block = methodology_of(athlete).methodology.key_sessions.double_days
    assert methodology_of(athlete).methodology.id == "norwegian"
    assert block is not None
    assert (block.per_week_max, block.hours_between_min) == (PER_WEEK_MAX, HOURS_BETWEEN_MIN)


@BY_NAME
def test_a_build_week_wishes_the_athletes_days_and_any_other_week_none(athlete: Athlete) -> None:
    for one in plan(athlete):
        expected = athlete.doubles if one.outline_week.kind == "build" else ()
        assert one.inputs.doubles == expected


# --- the plans ---------------------------------------------------------------------------


@BY_NAME
def test_every_week_of_the_plan_passes_every_check(athlete: Athlete) -> None:
    # `plan` raises on a refused week, so none of the 12 is refused.
    planned = plan(athlete)
    assert len(planned) == 12
    for one in planned:
        assert validate_week(built_of(one).week, context_of(one.inputs)) == []


@BY_NAME
def test_double_days_only_in_build_weeks_and_only_on_tuesday_and_thursday(
    athlete: Athlete,
) -> None:
    for one in plan(athlete):
        found = doubles_of(athlete, one)
        if one.outline_week.kind != "build":
            assert found == {}, one.outline_week.week.first_day
        assert {WEEKDAYS[day.weekday()] for day in found} <= {"tue", "thu"}


@BY_NAME
def test_each_double_day_holds_two_threshold_sessions_at_their_first_level_6_hours_apart(
    athlete: Athlete,
) -> None:
    for one in plan(athlete):
        for day, (first, second) in doubles_of(athlete, one).items():
            # Both key sessions of category moderate, by `double_days` itself.
            assert first.key
            assert second.key
            assert first.category == second.category == "moderate"
            # The first level is the index 0: every threshold template has levels.
            assert first.level == second.level == 0, day
            # From the end of the first to the start of the second: at least 6 hours.
            assert second.start_seconds - first.end_seconds >= HOURS_BETWEEN_MIN * HOUR, day
            # Nothing else on the day.
            assert [s for s in sessions_of(one) if s.day == day] in (
                [first, second],
                [second, first],
            )


@BY_NAME
def test_no_week_holds_more_than_three_key_days_nor_two_double_days(athlete: Athlete) -> None:
    for one in plan(athlete):
        key_days = {session.day for session in sessions_of(one) if session.key}
        assert len(key_days) <= KEY_DAYS_MAX
        assert len(doubles_of(athlete, one)) <= PER_WEEK_MAX


@BY_NAME
def test_a_week_with_a_double_day_and_single_key_sessions_holds_a_high_one(
    athlete: Athlete,
) -> None:
    for one in plan(athlete):
        found = doubles_of(athlete, one)
        if not found:
            continue
        singles = [s for s in sessions_of(one) if s.key and s.day not in found]
        if singles:
            assert any(s.category == "high" for s in singles), one.outline_week.week.first_day


def test_some_build_week_of_each_athlete_holds_a_double_day() -> None:
    # Not which weeks, nor how many: only that the plans hold double days at all.
    for athlete in ATHLETES:
        assert any(doubles_of(athlete, one) for one in plan(athlete)), athlete.name


# --- the stored files --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("athlete", "path"),
    [
        (NORWEGIAN_DOUBLE_CYCLIST, NORWEGIAN_DOUBLE_FIXTURE),
        (NORWEGIAN_DOUBLE_TRIATHLETE, NORWEGIAN_DOUBLE_TRIATHLON_FIXTURE),
    ],
    ids=["cyclist", "triathlete"],
)
def test_the_plan_built_anew_equals_the_stored_file(athlete: Athlete, path: Path) -> None:
    # The file is written by `python -m tests.planner.reference --write`; a
    # difference fails until it is written anew on purpose, with the reason
    # in the commit message (spec 11.3).
    text = path.read_text(encoding="utf-8")
    stored = json.loads(text)
    assert differences(stored, fixture(athlete)) == []
    # In the form `--write` writes: indented by two, a newline at the end.
    assert text == json.dumps(stored, indent=2) + "\n"


def test_a_stored_session_writes_nothing_new_for_a_double_day() -> None:
    # No session carries a mark: the keys are those every reference week has.
    keys = {
        "date",
        "weekday",
        "start",
        "sport",
        "template_id",
        "level",
        "environment",
        "minutes",
        "reason",
        "load",
        "steps",
    }
    for path in (NORWEGIAN_DOUBLE_FIXTURE, NORWEGIAN_DOUBLE_TRIATHLON_FIXTURE):
        for week in json.loads(path.read_text(encoding="utf-8")):
            for session in week["sessions"]:
                assert set(session) <= keys
