"""The week's checks that read events: W-KEYS, W-HARDROW and W-EVENT (step 15 of stage 3).

The made-up file asks for 1 to 2 key sessions a week in the build phase, as
the shipped files do, at most 2 of them on the bike, and holds at most 2 hard
days in a row unless a test changes it. Every number and day is made up, and
each expected answer is worked out from the rule by hand.
"""

from dataclasses import replace
from datetime import date, time, timedelta
from pathlib import Path

import pytest

from app.methodology.loader import LoadedMethodology
from app.planner.fill import _fit
from app.planner.model import EventDay, PlannedSession
from app.validation.week import easy_least
from tests.validation.weeks import (
    BEFORE,
    FRIDAY,
    MONDAY,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    by_heart_rate,
    check,
    context,
    high,
    key_ride,
    low,
    methodology,
    planned,
    ride,
    run,
    set_rule,
)


def an(day: date, priority: str = "C", light_days: int = 0) -> EventDay:
    return EventDay(day=day, priority=priority, light_days=light_days)  # type: ignore[arg-type]


# --- the context ------------------------------------------------------------------------


def test_a_context_has_no_events_unless_told(tmp_path: Path) -> None:
    assert context(methodology(tmp_path)).events == ()


def test_a_context_refuses_events_that_are_not_a_tuple_of_event_days(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="tuple of EventDay"):
        context(methodology(tmp_path), events=[an(THURSDAY)])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="tuple of EventDay"):
        context(methodology(tmp_path), events=(THURSDAY,))  # type: ignore[arg-type]


# --- W-KEYS -----------------------------------------------------------------------------


def test_a_c_events_week_with_no_key_session_passes(tmp_path: Path) -> None:
    # 0 key sessions and the C event: 1, the least.
    week = planned()

    assert check(week, context(methodology(tmp_path), events=(an(THURSDAY),)), "W-KEYS") == []


def test_a_c_events_week_with_one_key_session_passes(tmp_path: Path) -> None:
    # 1 key session and the C event: 2, the most.
    week = planned(key_ride(MONDAY))

    assert check(week, context(methodology(tmp_path), events=(an(THURSDAY),)), "W-KEYS") == []


def test_a_c_events_week_with_two_key_sessions_has_one_too_many(tmp_path: Path) -> None:
    # 2 key sessions and the C event: 3, over the most of 2. On the bike there
    # are 2, the bike's most, so no case of the sport.
    week = planned(key_ride(MONDAY), key_ride(WEDNESDAY))

    assert check(week, context(methodology(tmp_path), events=(an(THURSDAY),)), "W-KEYS") == [
        ("above_max", None, None, 3, 2)
    ]


def test_a_b_event_counts_as_a_c_event_does(tmp_path: Path) -> None:
    week = planned(key_ride(MONDAY), key_ride(WEDNESDAY))
    events = (an(THURSDAY, "B", 3),)

    assert check(week, context(methodology(tmp_path), events=events), "W-KEYS") == [
        ("above_max", None, None, 3, 2)
    ]


def test_an_a_event_near_a_week_of_two_key_sessions_is_as_without_it(tmp_path: Path) -> None:
    week = planned(key_ride(MONDAY), key_ride(WEDNESDAY))

    assert check(week, context(methodology(tmp_path), events=(an(THURSDAY, "A"),)), "W-KEYS") == []
    assert check(week, context(methodology(tmp_path), events=(an(SUNDAY, "A"),)), "W-KEYS") == []


def test_an_a_event_does_not_count_toward_the_least(tmp_path: Path) -> None:
    # No key session and an A event: 0, under the least of 1, as without it.
    week = planned()

    assert check(week, context(methodology(tmp_path), events=(an(THURSDAY, "A"),)), "W-KEYS") == [
        ("below_min", None, None, 0, 1)
    ]


def test_only_the_events_on_the_weeks_days_are_counted(tmp_path: Path) -> None:
    # A C event on the Sunday before and one on the Monday after count for
    # nothing here: 0 key sessions, under the least.
    week = planned()
    events = (an(BEFORE[6]), an(SUNDAY + timedelta(days=1)))

    assert check(week, context(methodology(tmp_path), events=events), "W-KEYS") == [
        ("below_min", None, None, 0, 1)
    ]


def test_two_events_in_the_week_count_as_two(tmp_path: Path) -> None:
    # A C event on Tuesday and a B event on Thursday, with no key session: 2, the most.
    week = planned()
    events = (an(TUESDAY), an(THURSDAY, "B", 1))

    assert check(week, context(methodology(tmp_path), events=events), "W-KEYS") == []


def test_events_alone_above_the_most_are_not_reported_in_a_week_of_no_key_session(
    tmp_path: Path,
) -> None:
    # Three C events and no key session: 3, over the most of 2, but the week has no
    # key session it could give up, so nothing is reported (the checker's ruling).
    week = planned()
    events = (an(MONDAY), an(WEDNESDAY), an(FRIDAY))

    assert check(week, context(methodology(tmp_path), events=events), "W-KEYS") == []


def test_events_above_the_most_are_reported_once_the_week_holds_a_key_session(
    tmp_path: Path,
) -> None:
    # Two C events and one key session: 3, over the most of 2.
    week = planned(key_ride(SUNDAY))
    events = (an(MONDAY), an(WEDNESDAY))

    assert check(week, context(methodology(tmp_path), events=events), "W-KEYS") == [
        ("above_max", None, None, 3, 2)
    ]


def test_the_least_still_holds_only_in_a_week_of_seven_planned_days(tmp_path: Path) -> None:
    week = planned()

    assert check(week, context(methodology(tmp_path), planned_days=4), "W-KEYS") == []


def test_the_per_sport_most_reads_no_event(tmp_path: Path) -> None:
    # Three key rides over the bike's most of 2 and the C event: the overall
    # count is 4 over 2, the bike's 3 over 2, events left out.
    week = planned(key_ride(MONDAY), key_ride(WEDNESDAY), key_ride(SUNDAY))

    assert check(week, context(methodology(tmp_path), events=(an(THURSDAY),)), "W-KEYS") == [
        ("above_max", None, None, 4, 2),
        ("bike_above_max", None, None, 3, 2),
    ]


# --- W-HARDROW --------------------------------------------------------------------------


def most_in_row(tmp_path: Path, value: int = 1) -> LoadedMethodology:
    return methodology(tmp_path, lambda data: set_rule(data, "max_hard_days_in_row", value))


def hard(day: date) -> PlannedSession:
    return ride(high(), day=day, key=True, category="high")


def easy(day: date) -> PlannedSession:
    return ride(low(), day=day)


NEXT_MONDAY = SUNDAY + timedelta(days=1)
SUNDAY_BEFORE = BEFORE[6]
BESIDE = "too_many_beside_event"


def test_a_hard_session_the_day_before_an_event_in_the_week_is_reported_there(
    tmp_path: Path,
) -> None:
    # Saturday hard, the event on Sunday: a run of 2 over 1. Sunday, beyond the
    # most, holds no hard session, so the run is reported at its last day in the
    # week that does: Saturday.
    week = planned(hard(SATURDAY))
    ctx = context(most_in_row(tmp_path), events=(an(SUNDAY),))

    assert check(week, ctx, "W-HARDROW") == [(BESIDE, SATURDAY, None, 2, 1)]


def test_a_hard_session_the_day_after_an_event_is_reported_there(tmp_path: Path) -> None:
    # The event on Saturday, Sunday hard: Sunday is beyond the most and hard.
    week = planned(hard(SUNDAY))
    ctx = context(most_in_row(tmp_path), events=(an(SATURDAY),))

    assert check(week, ctx, "W-HARDROW") == [(BESIDE, SUNDAY, None, 2, 1)]


def test_an_event_after_the_week_makes_its_sunday_one_too_many(tmp_path: Path) -> None:
    # Sunday hard, the event on the next Monday: the run's day beyond the most
    # is after the week, so it is reported at Sunday.
    week = planned(hard(SUNDAY))
    ctx = context(most_in_row(tmp_path), events=(an(NEXT_MONDAY),))

    assert check(week, ctx, "W-HARDROW") == [(BESIDE, SUNDAY, None, 2, 1)]


def test_an_event_before_the_week_makes_its_monday_one_too_many(tmp_path: Path) -> None:
    week = planned(hard(MONDAY))
    ctx = context(most_in_row(tmp_path), events=(an(SUNDAY_BEFORE),))

    assert check(week, ctx, "W-HARDROW") == [(BESIDE, MONDAY, None, 2, 1)]


def test_an_event_before_the_week_and_nothing_hard_on_its_monday_is_no_run(
    tmp_path: Path,
) -> None:
    week = planned(easy(MONDAY), hard(TUESDAY))
    ctx = context(most_in_row(tmp_path), events=(an(SUNDAY_BEFORE),))

    assert check(week, ctx, "W-HARDROW") == []


def test_a_run_with_no_hard_session_in_the_week_is_not_reported(tmp_path: Path) -> None:
    # Rule 3: the Sunday before hard, the event on Monday, nothing hard in the
    # week. A run of 2 over 1, but no session of the week could change it.
    week = planned(easy(TUESDAY))
    ctx = context(most_in_row(tmp_path), before=[hard(SUNDAY_BEFORE)], events=(an(MONDAY),))

    assert check(week, ctx, "W-HARDROW") == []


def test_a_hard_session_on_each_side_of_an_event_over_a_most_of_two(tmp_path: Path) -> None:
    # Tuesday hard, the event on Wednesday, Thursday hard: a run of 3 over 2,
    # whose day beyond the most is Thursday, the day after the event.
    week = planned(hard(TUESDAY), hard(THURSDAY))
    ctx = context(most_in_row(tmp_path, 2), events=(an(WEDNESDAY),))

    assert check(week, ctx, "W-HARDROW") == [(BESIDE, THURSDAY, None, 3, 2)]


def test_low_sessions_beside_an_event_are_never_reported(tmp_path: Path) -> None:
    week = planned(easy(SATURDAY), easy(MONDAY))
    ctx = context(
        most_in_row(tmp_path), before=[easy(SUNDAY_BEFORE)], events=(an(SUNDAY), an(TUESDAY))
    )

    assert check(week, ctx, "W-HARDROW") == []


@pytest.mark.parametrize("priority", ["A", "B", "C"])
def test_every_events_day_is_a_hard_day(tmp_path: Path, priority: str) -> None:
    week = planned(hard(SATURDAY))
    light = 3 if priority == "B" else 0
    ctx = context(most_in_row(tmp_path), events=(an(SUNDAY, priority, light),))

    assert check(week, ctx, "W-HARDROW") == [(BESIDE, SATURDAY, None, 2, 1)]


def test_a_run_with_no_events_day_keeps_its_case_beside_an_event(tmp_path: Path) -> None:
    # Monday and Tuesday hard, a run of 2 over 1 at Tuesday; the event on
    # Saturday is in no run with a hard session.
    week = planned(hard(MONDAY), hard(TUESDAY))
    ctx = context(most_in_row(tmp_path), events=(an(SATURDAY),))

    assert check(week, ctx, "W-HARDROW") == [("too_many_in_row", TUESDAY, None, 2, 1)]


def test_without_events_a_run_is_reported_only_by_the_rule_before_events(
    tmp_path: Path,
) -> None:
    # Without events every hard day holds a hard session of the week before or
    # the week, so a run that reaches the week reaches it before its days beyond
    # the most end, and is reported at the first of them (rule 1, the rule
    # before events). A run wholly in the week before holds no hard session of
    # the week, rule 3, and never was reported. Rule 2 never applies.
    # Wednesday to Friday of the week before: 3 over 1, wholly before, not
    # reported. The Sunday before to Tuesday: 3 over 1, at Monday, its second day.
    before = [hard(BEFORE[2]), hard(BEFORE[3]), hard(BEFORE[4]), hard(SUNDAY_BEFORE)]
    week = planned(hard(MONDAY), hard(TUESDAY))

    assert check(week, context(most_in_row(tmp_path), before=before), "W-HARDROW") == [
        ("too_many_in_row", MONDAY, None, 3, 1)
    ]


# --- W-EVENT ----------------------------------------------------------------------------

# A B event on Thursday with three lighter days: Monday, Tuesday and Wednesday.
B_ON_THURSDAY = (an(THURSDAY, "B", 3),)
EASY_TRAINER = "bike_made_up_easy_trainer"  # 45m to 1h30m in the made-up file
EASY_OUTDOOR = "bike_made_up_easy_outdoor"  # 1h to 3h


def easy_ride(day: date, seconds: int, *, start: time = time(6, 0)) -> PlannedSession:
    """An easy ride of the made-up file's trainer template, of `seconds`."""
    return replace(ride(low(seconds), day=day, start=start), template_id=EASY_TRAINER)


def test_a_key_session_on_a_lighter_day_is_reported_at_it(tmp_path: Path) -> None:
    week = planned(key_ride(TUESDAY), key_ride(FRIDAY))
    ctx = context(methodology(tmp_path), events=B_ON_THURSDAY)

    assert check(week, ctx, "W-EVENT") == [("key_on_light_day", TUESDAY, time(6, 0), None, None)]


def test_a_brick_on_a_lighter_day_is_reported_once_at_its_first_leg(tmp_path: Path) -> None:
    # A ride from 07:00 to 08:00 then a run from 08:00 to 09:00 on Wednesday:
    # once, at the ride, the first leg by start.
    legs = (
        replace(ride(day=WEDNESDAY, start=time(7, 0)), brick=1),
        replace(run(day=WEDNESDAY, start=time(8, 0)), brick=2),
    )
    week = planned(*legs)
    ctx = context(methodology(tmp_path), events=B_ON_THURSDAY)

    assert check(week, ctx, "W-EVENT") == [
        ("brick_on_light_day", WEDNESDAY, time(7, 0), None, None)
    ]


def test_a_key_leg_on_a_lighter_day_is_a_key_session_there_and_its_day_a_brick(
    tmp_path: Path,
) -> None:
    # The run leg is key: it is reported as a key session, and its day once as a
    # brick at the first leg; neither leg is held to a length.
    legs = (
        replace(easy_ride(MONDAY, 5_400, start=time(7, 0)), brick=1),
        replace(run(day=MONDAY, start=time(8, 30), key=True), brick=2),
    )
    week = planned(*legs)
    ctx = context(methodology(tmp_path), events=B_ON_THURSDAY)

    assert check(week, ctx, "W-EVENT") == [
        ("brick_on_light_day", MONDAY, time(7, 0), None, None),
        ("key_on_light_day", MONDAY, time(8, 30), None, None),
    ]


def test_an_easy_session_at_its_templates_least_passes(tmp_path: Path) -> None:
    # 45 minutes, 2,700 s, a multiple of five minutes: the least is 2,700 s.
    week = planned(easy_ride(MONDAY, 2_700), easy_ride(TUESDAY, 2_700))

    assert check(week, context(methodology(tmp_path), events=B_ON_THURSDAY), "W-EVENT") == []


def test_an_easy_session_longer_than_its_least_is_reported_by_its_seconds(tmp_path: Path) -> None:
    # 50 minutes on Tuesday against a least of 45: 3,000 s over 2,700 s. A
    # long ride is held to it too, and an outdoor ride to its own least, 1h.
    week = planned(
        easy_ride(TUESDAY, 3_000),
        replace(
            ride(by_heart_rate(3_900), day=WEDNESDAY, environment="outdoor", reason="long"),
            template_id=EASY_OUTDOOR,
        ),
    )
    ctx = context(methodology(tmp_path), events=B_ON_THURSDAY)

    assert check(week, ctx, "W-EVENT") == [
        ("longer_than_least", TUESDAY, time(6, 0), 3_000, 2_700),
        ("longer_than_least", WEDNESDAY, time(6, 0), 3_900, 3_600),
    ]


def test_the_least_is_the_templates_shortest_rounded_up_to_five_minutes(tmp_path: Path) -> None:
    # A least of 47 minutes is planned as 50: 3,000 s passes, 3,300 s does not.
    def at_47(data: dict[str, object]) -> None:
        data["fill_sessions"]["templates"][0]["duration"]["min"] = "47m"  # type: ignore[index]

    loaded = methodology(tmp_path, at_47)
    template = loaded.phase("build").fill_sessions.templates[0]
    week = planned(easy_ride(MONDAY, 3_000), easy_ride(TUESDAY, 3_300))

    assert template.id == EASY_TRAINER
    assert easy_least(template) == 3_000
    # The builder gives a slot of it the same least, in a window of two hours.
    assert _fit(7_200, [template]) == (template, 3_000, 5_400)
    assert check(week, context(loaded, events=B_ON_THURSDAY), "W-EVENT") == [
        ("longer_than_least", TUESDAY, time(6, 0), 3_300, 3_000)
    ]


def test_a_session_of_no_fill_template_of_the_phase_is_held_to_no_length(tmp_path: Path) -> None:
    # `made_up_ride` is no template of the file; the trainer template's id on an
    # outdoor ride is not that template either.
    week = planned(
        ride(low(7_200), day=MONDAY),
        replace(
            ride(by_heart_rate(7_200), day=TUESDAY, environment="outdoor"),
            template_id=EASY_TRAINER,
        ),
    )

    assert check(week, context(methodology(tmp_path), events=B_ON_THURSDAY), "W-EVENT") == []


def test_days_that_are_not_lighter_days_are_not_judged(tmp_path: Path) -> None:
    # Thursday is the event's own day (S-WINDOW's, when it has no window),
    # Friday to Sunday are after it.
    week = planned(
        key_ride(THURSDAY),
        easy_ride(FRIDAY, 5_400),
        replace(ride(day=SATURDAY, start=time(7, 0)), brick=1),
        replace(run(day=SATURDAY, start=time(8, 0)), brick=2),
        key_ride(SUNDAY),
    )

    assert check(week, context(methodology(tmp_path), events=B_ON_THURSDAY), "W-EVENT") == []


def test_lighter_days_in_the_week_before_judge_nothing_of_this_week(tmp_path: Path) -> None:
    # A B event on Monday with three lighter days: Friday to Sunday of the week before.
    week = planned(key_ride(TUESDAY), easy_ride(WEDNESDAY, 5_400))
    ctx = context(methodology(tmp_path), events=(an(MONDAY, "B", 3),))

    assert check(week, ctx, "W-EVENT") == []


def test_lighter_days_of_a_b_event_next_week_reach_into_this_week(tmp_path: Path) -> None:
    # A B event on the next Tuesday with three lighter days: Saturday, Sunday
    # and the next Monday.
    week = planned(key_ride(FRIDAY), key_ride(SUNDAY))
    ctx = context(methodology(tmp_path), events=(an(SUNDAY + timedelta(days=2), "B", 3),))

    assert check(week, ctx, "W-EVENT") == [("key_on_light_day", SUNDAY, time(6, 0), None, None)]


@pytest.mark.parametrize("priority", ["A", "C"])
def test_an_a_or_a_c_event_has_no_lighter_days(tmp_path: Path, priority: str) -> None:
    week = planned(key_ride(TUESDAY), easy_ride(WEDNESDAY, 5_400))
    ctx = context(methodology(tmp_path), events=(an(THURSDAY, priority),))

    assert check(week, ctx, "W-EVENT") == []


# --- the week after an A event (step 17 of stage 3) ----------------------------------------
# The athlete's answer of 2026-12-10, "No key session that week": a week that comes
# after an A event, one in the seven days before its Monday, needs no key session
# (W-KEYS) and holds none (W-EVENT's `key_after_a_event`).

# An A event on the Sunday before the week, and on the Saturday before it.
A_LAST_SUNDAY = (an(BEFORE[6], "A"),)
A_LAST_MONDAY = (an(BEFORE[0], "A"),)


@pytest.mark.parametrize("events", [A_LAST_SUNDAY, A_LAST_MONDAY])
def test_after_an_a_event_a_week_of_no_key_session_passes_both(
    tmp_path: Path, events: tuple[EventDay, ...]
) -> None:
    # 0 key sessions, under the least of 1, and not reported: the week needs none.
    week = planned(easy_ride(TUESDAY, 3_600))
    ctx = context(methodology(tmp_path), events=events)

    assert check(week, ctx, "W-KEYS") == []
    assert check(week, ctx, "W-EVENT") == []


def test_after_an_a_event_each_key_session_is_reported_at_it(tmp_path: Path) -> None:
    # Two key rides: one case at each, in time order, and no below_min.
    week = planned(key_ride(FRIDAY), key_ride(TUESDAY))
    ctx = context(methodology(tmp_path), events=A_LAST_SUNDAY)

    assert check(week, ctx, "W-EVENT") == [
        ("key_after_a_event", TUESDAY, time(6, 0), None, None),
        ("key_after_a_event", FRIDAY, time(6, 0), None, None),
    ]
    assert check(week, ctx, "W-KEYS") == []


def test_after_an_a_event_the_most_still_holds(tmp_path: Path) -> None:
    # Three key rides: 3, over the most of 2, and the bike's most of 2.
    week = planned(key_ride(MONDAY), key_ride(WEDNESDAY), key_ride(FRIDAY))
    ctx = context(methodology(tmp_path), events=A_LAST_SUNDAY)

    assert check(week, ctx, "W-KEYS") == [
        ("above_max", None, None, 3, 2),
        ("bike_above_max", None, None, 3, 2),
    ]
    assert [one[0] for one in check(week, ctx, "W-EVENT")] == ["key_after_a_event"] * 3


def test_after_an_a_event_a_key_session_on_a_lighter_day_is_reported_both_ways(
    tmp_path: Path,
) -> None:
    week = planned(key_ride(TUESDAY))
    ctx = context(methodology(tmp_path), events=(*A_LAST_SUNDAY, *B_ON_THURSDAY))

    assert check(week, ctx, "W-EVENT") == [
        ("key_on_light_day", TUESDAY, time(6, 0), None, None),
        ("key_after_a_event", TUESDAY, time(6, 0), None, None),
    ]


def test_an_a_event_two_weeks_before_changes_nothing(tmp_path: Path) -> None:
    # The Sunday of the week before the week before: not in the seven days before Monday.
    events = (an(BEFORE[6] - timedelta(days=7), "A"),)
    ctx = context(methodology(tmp_path), events=events)

    assert check(planned(), ctx, "W-KEYS") == [("below_min", None, None, 0, 1)]
    assert check(planned(key_ride(TUESDAY)), ctx, "W-EVENT") == []


@pytest.mark.parametrize("priority", ["B", "C"])
def test_a_b_or_c_event_in_the_week_before_changes_nothing(tmp_path: Path, priority: str) -> None:
    ctx = context(methodology(tmp_path), events=(an(BEFORE[6], priority),))

    assert check(planned(), ctx, "W-KEYS") == [("below_min", None, None, 0, 1)]
    assert check(planned(key_ride(TUESDAY)), ctx, "W-EVENT") == []


def test_a_weeks_own_a_event_on_sunday_is_as_before(tmp_path: Path) -> None:
    # Its own A event on Sunday, none before: a key session is no fault, and a
    # week of none is under the least as before.
    ctx = context(methodology(tmp_path), events=(an(SUNDAY, "A"),))

    assert check(planned(key_ride(TUESDAY)), ctx, "W-EVENT") == []
    assert check(planned(key_ride(TUESDAY)), ctx, "W-KEYS") == []
    assert check(planned(), ctx, "W-KEYS") == [("below_min", None, None, 0, 1)]


def test_after_an_a_event_a_taper_week_holds_no_key_session_either(tmp_path: Path) -> None:
    week = planned(key_ride(TUESDAY), phase="taper")
    ctx = context(methodology(tmp_path), events=A_LAST_SUNDAY)

    assert check(week, ctx, "W-EVENT") == [("key_after_a_event", TUESDAY, time(6, 0), None, None)]
