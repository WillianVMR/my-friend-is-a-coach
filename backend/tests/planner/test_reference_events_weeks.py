"""The reference weeks of the triathlete with events (spec 11.3): `tests.planner.reference`,
`EVENTS_TRIATHLETE`.

She is the triathlete exactly as she is (`test_reference_triathlon_weeks.py`),
with two made-up events before her A event on Sunday 28 March 2027: a C event
on Sunday 7 February and a B event on Saturday 6 March with 3 lighter days,
Wednesday 3 to Friday 5 March (step 15 of stage 3, part 2).

Her calendar is the triathlete's (`test_reference_weeks.py`): the base 4 to 18
January, the build 25 January to 8 March, the taper 15 and 22 March. The week of
1 February (n = 6 counted back from the taper, place (3 - 6) mod 4 = 1) and the
week of 1 March (n = 2, place 1) are build weeks of the build phase: neither is
a taper week nor the A event's. Her reference weeks are the triathlete's three
and those two, in the plan's order.

What the athlete decided on 2026-12-08, read from the file and worked out by
hand:

- a B or a C event's day is closed: no session on 7 February nor on 6 March;
- a B event's lighter days hold no key session and no leg of a brick, no
  session on them is the week's long ride or long run, and every session on
  them lasts its easy template's least;
- a B or a C event stands for one of its week's key sessions;
- every event's day is a hard day, so the days beside each hold no hard session;
- a week's target weighs its days: a planned day 1, a lighter day the file's last
  taper factor (0.45 in the Polarized file), a B or C event's day 0. The week of
  the C event weighs 6 of 7 days, so it aims at 6/7 of the same week without
  it; the week of the B event weighs 1 + 1 + 3 x 0.45 + 0 + 1 = 4.35, so 4.35/7.
"""

import json
from dataclasses import replace
from datetime import date, timedelta
from functools import cache
from typing import Any

from app.planner.model import PlannedSession
from app.planner.week import BuiltWeek, build_week
from app.planner.zones import time_in_zones
from app.validation.week import ON_THE_BOUND, validate_week
from tests.planner.reference import (
    B_EVENT_DAY,
    C_EVENT_DAY,
    EVENT_DAY,
    EVENTS,
    EVENTS_FIXTURE,
    EVENTS_TRIATHLETE,
    TRIATHLETE,
    Planned,
    context_of,
    fixture,
    plan,
    polarized,
    reference_weeks,
    windows_of,
)
from tests.planner.test_reference_weeks import differences

MINUTE = 60
C_WEEK = date(2027, 2, 1)
B_WEEK = date(2027, 3, 1)
LIGHTER_DAYS = (date(2027, 3, 3), date(2027, 3, 4), date(2027, 3, 5))
# The least of each easy template of the Polarized file, `duration.min` in its YAML, each
# already a whole number of five-minute steps.
LEAST_MINUTES = {
    "bike_endurance_outdoor": 60,
    "run_endurance_outdoor": 30,
    "swim_endurance_pool": 30,
}


@cache
def weeks() -> tuple[Planned, ...]:
    return reference_weeks(EVENTS_TRIATHLETE)


def built_of(planned: Planned) -> BuiltWeek:
    assert isinstance(planned.answer, BuiltWeek), planned.answer
    return planned.answer


def sessions_of(planned: Planned) -> tuple[PlannedSession, ...]:
    return built_of(planned).week.sessions


def stored() -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads(EVENTS_FIXTURE.read_text(encoding="utf-8"))
    return data


def stored_week(monday: date) -> dict[str, Any]:
    return next(one for one in stored() if one["monday"] == monday.isoformat())


def planned_week(athlete_plan: tuple[Planned, ...], monday: date) -> Planned:
    return next(one for one in athlete_plan if one.outline_week.week.first_day == monday)


def test_she_is_the_triathlete_with_a_c_event_and_a_b_event_with_three_lighter_days() -> None:
    for field in (
        "snapshot",
        "template",
        "limits",
        "preferences",
        "levels",
        "sports",
        "reference_load",
        "fitness",
        "file",
    ):
        assert getattr(EVENTS_TRIATHLETE, field) == getattr(TRIATHLETE, field), field
    assert [(one.day, one.priority, one.light_days) for one in EVENTS_TRIATHLETE.events] == [
        (date(2027, 2, 7), "C", 0),
        (date(2027, 3, 6), "B", 3),
    ]
    assert C_EVENT_DAY.weekday() == 6
    assert B_EVENT_DAY.weekday() == 5
    # The seven others have none.
    assert TRIATHLETE.events == ()


def test_her_weeks_are_the_triathletes_three_and_the_two_with_events() -> None:
    assert [
        (one.which, one.outline_week.week.first_day, one.outline_week.phase, one.outline_week.kind)
        for one in weeks()
    ] == [
        ("events", C_WEEK, "build", "build"),
        ("build", date(2027, 2, 8), "build", "build"),
        ("recovery", date(2027, 2, 15), "build", "recovery"),
        ("events", B_WEEK, "build", "build"),
        ("event", date(2027, 3, 22), "taper", "taper"),
    ]
    triathletes = [
        (one.which, one.outline_week.week.first_day) for one in reference_weeks(TRIATHLETE)
    ]
    assert [
        (one.which, one.outline_week.week.first_day) for one in weeks() if one.which != "events"
    ] == triathletes


def test_every_week_of_her_plan_passes_the_checks_with_her_events() -> None:
    for one in plan(EVENTS_TRIATHLETE):
        assert one.inputs.events == (*EVENTS_TRIATHLETE.events, *EVENTS)
        assert validate_week(built_of(one).week, context_of(one.inputs)) == []


def test_the_weeks_with_events_are_weighed_by_hand() -> None:
    # The Polarized file's last taper factor is 0.45: a lighter day weighs it.
    assert polarized().phase("taper").progression.weekly_load.last_factor() == 0.45  # type: ignore[union-attr]
    c_week = stored_week(C_WEEK)
    b_week = stored_week(B_WEEK)
    assert c_week["weights"] == [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.0]
    assert b_week["weights"] == [1.0, 1.0, 0.45, 0.45, 0.45, 0.0, 1.0]


def test_the_c_events_week_aims_at_six_sevenths_of_the_triathletes_same_week() -> None:
    # The weeks before it are the triathlete's, so her week of 1 February without its C
    # event is the triathlete's week of 1 February.
    without = planned_week(plan(TRIATHLETE), C_WEEK).outline_week
    target = stored_week(C_WEEK)["target_load"]
    assert abs(target - without.target_load * 6 / 7) <= ON_THE_BOUND


def test_a_week_without_events_writes_no_weights() -> None:
    for week in stored():
        if week["which"] != "events":
            assert "weights" not in week


def test_no_session_on_the_c_nor_the_b_events_day() -> None:
    days = {session["date"] for week in stored() for session in week["sessions"]}
    assert C_EVENT_DAY.isoformat() not in days
    assert B_EVENT_DAY.isoformat() not in days
    assert EVENT_DAY.isoformat() not in days


def test_the_lighter_days_hold_no_key_session_no_leg_and_every_session_at_its_least() -> None:
    lighter = {day.isoformat() for day in LIGHTER_DAYS}
    on_them = [session for session in stored_week(B_WEEK)["sessions"] if session["date"] in lighter]
    # The plan does hold sessions on them: the rule is not met by an empty week.
    assert on_them
    for session in on_them:
        assert session["reason"] != "key", session
        # Never the week's long ride or long run (ruling 18).
        assert session["reason"] != "long", session
        assert "brick" not in session, session
        assert session["minutes"] == LEAST_MINUTES[session["template_id"]], session


def test_the_least_by_hand_is_the_files() -> None:
    fills = {one.id: one for one in polarized().phase("build").fill_sessions.templates}
    for template_id, minutes in LEAST_MINUTES.items():
        assert fills[template_id].duration.min == minutes * MINUTE


def _keys(sessions: tuple[PlannedSession, ...]) -> int:
    return sum(one.key for one in sessions)


def _without_events(planned: Planned, target: float) -> BuiltWeek:
    """The same week built with no B or C event: the A event alone, the template's windows
    on every planned day, no weights and `target` as its target."""
    inputs = planned.inputs
    week = replace(planned.outline_week, weights=None, target_load=target)
    answer = build_week(
        replace(inputs, week=week, windows=windows_of(week, TRIATHLETE), events=EVENTS)
    )
    assert isinstance(answer, BuiltWeek), answer
    return answer


def test_the_c_events_week_holds_one_key_session_fewer_than_the_same_week_without_it() -> None:
    planned = planned_week(plan(EVENTS_TRIATHLETE), C_WEEK)
    without = planned_week(plan(TRIATHLETE), C_WEEK)
    # The same week with no event is the triathlete's, built anew from her inputs.
    plain = _without_events(planned, without.outline_week.target_load)
    assert plain == without.answer
    assert _keys(plain.week.sessions) == 2
    assert _keys(sessions_of(planned)) == 1
    stored_keys = [one for one in stored_week(C_WEEK)["sessions"] if one["reason"] == "key"]
    assert len(stored_keys) == 1


def test_the_b_events_week_holds_one_key_session_fewer_than_the_same_week_without_it() -> None:
    planned = planned_week(plan(EVENTS_TRIATHLETE), B_WEEK)
    # Without its B event the week weighs 7 days, not 4.35.
    plain = _without_events(planned, planned.outline_week.target_load * 7 / 4.35)
    assert _keys(plain.week.sessions) == 2
    assert _keys(sessions_of(planned)) == 1


def _hard(one: PlannedSession) -> bool:
    zones = time_in_zones(one.steps)
    return zones.moderate + zones.high > 0


def test_no_hard_session_on_the_day_before_or_after_any_events_day() -> None:
    # Every session of her reference weeks is the stored file's (the comparison below).
    beside = {
        day + timedelta(days=step)
        for day in (C_EVENT_DAY, B_EVENT_DAY, EVENT_DAY)
        for step in (-1, 1)
    }
    sessions = [one for planned in plan(EVENTS_TRIATHLETE) for one in sessions_of(planned)]
    assert not [one for one in sessions if one.day in beside and _hard(one)]
    # The days beside the events hold sessions, and a key session is hard.
    assert any(one.day in beside for one in sessions)
    assert all(_hard(one) for one in sessions if one.key)


# --- the stored file ---------------------------------------------------------------------


def test_the_plan_built_anew_equals_the_stored_file() -> None:
    # The file is written by `python -m tests.planner.reference --write`; a
    # difference fails until it is written anew on purpose, with the reason
    # in the commit message (spec 11.3).
    text = EVENTS_FIXTURE.read_text(encoding="utf-8")
    assert differences(json.loads(text), fixture(EVENTS_TRIATHLETE)) == []
    # In the form `--write` writes: indented by two, a newline at the end.
    assert text == json.dumps(json.loads(text), indent=2) + "\n"
