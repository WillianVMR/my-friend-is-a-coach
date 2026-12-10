"""The week after an A event is a recovery week (step 17 of stage 3, the athlete's pick 3 of
2026-12-10), unless it is a taper week of the next A event's plan.

Every outline starts on Monday 4 January 2027, week 0 (`tests.planner.outlines`), so
the week before it runs from Monday 28 December 2026 to Sunday 3 January 2027. The
shipped Polarized file has a cycle of 3 build weeks and 1 recovery week, each build
week 6% above the last build week and a recovery week at 65% of it; its taper is two
weeks at 65% then 45% of the last build week; it has no peak and a build of 7 weeks.
The reference load is 300 and the fitness 60, so the ramp's most stays above every
week's progression (each test says so by `set_by`), and every target below is worked
out by hand from those factors:

- a recovery week after the reference load: 300 x 0.65 = 195;
- build weeks from it: 300 x 1.06 = 318, 318 x 1.06 = 337.08, 337.08 x 1.06 = 357.3048;
- a recovery week after 318: 206.7; after 337.08: 219.102; after 357.3048: 232.24812.
"""

from dataclasses import replace
from datetime import date

import pytest

from app.methodology.loader import INSTALLED_DIR, load_file
from app.planner.events import after_an_a_event
from app.planner.model import EventDay, MarkerGoalRead
from app.planner.outline import FirstWeek, OutlineInputs, build_outline, first_week
from app.validation.outline import validate_outline
from tests.planner.outlines import as_rows, monday, sunday, targets, week

POLARIZED = load_file(INSTALLED_DIR / "polarized_80_20.yaml")
REFERENCE = 300.0
FITNESS = 60.0

# The A event of the week before week 0: Sunday 3 January 2027.
A_BEFORE = EventDay(day=date(2027, 1, 3), priority="A")


def given(
    *events: EventDay,
    event_day: date | None = None,
    first_position: int = 0,
    goal: MarkerGoalRead | None = None,
    first_target: float | None = None,
) -> OutlineInputs:
    return OutlineInputs(
        methodology=POLARIZED,
        first_week=week(0),
        event_day=event_day,
        reference_load=REFERENCE,
        fitness=FITNESS,
        first_position=first_position,
        first_target=first_target,
        events=events,
        goal=goal,
    )


# --- whether a week comes after an A event ---------------------------------------------------


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 12, 27), False),  # Sunday two weeks before: not in the seven days
        (date(2026, 12, 28), True),  # Monday of the week before
        (date(2027, 1, 3), True),  # Sunday of the week before
        (date(2027, 1, 4), False),  # the week's own Monday
        (date(2027, 1, 10), False),  # the week's own Sunday
    ],
)
def test_a_week_comes_after_an_a_event_in_the_seven_days_before_its_monday(
    day: date, expected: bool
) -> None:
    assert after_an_a_event((EventDay(day, "A"),), week(0)) is expected


@pytest.mark.parametrize("priority", ["B", "C"])
def test_a_b_or_a_c_event_in_the_week_before_is_not_an_a_event(priority: str) -> None:
    light = 3 if priority == "B" else 0
    assert not after_an_a_event((EventDay(date(2027, 1, 3), priority, light),), week(0))  # type: ignore[arg-type]


def test_no_event_is_no_a_event_before() -> None:
    assert not after_an_a_event((), week(0))


# --- no event ahead and no goal --------------------------------------------------------------


def test_after_an_a_event_the_first_week_is_a_recovery_week_and_the_next_the_first_build() -> None:
    # The place a plan with no event gives it: the cycle's last, 3 (`first_position`).
    built = build_outline(given(A_BEFORE, first_position=3))

    assert [one.kind for one in built.weeks] == [
        "recovery",
        "build",
        "build",
        "build",
        "recovery",
        "build",
        "build",
        "build",
    ]
    assert all(one.set_by == "progression" for one in built.weeks)
    assert targets(built)[:5] == pytest.approx([195.0, 318.0, 337.08, 357.3048, 232.24812])
    assert validate_outline(built, POLARIZED, FITNESS) == []


def test_after_an_a_event_the_first_week_is_recovery_whatever_its_counted_place() -> None:
    # First place 0, a build place: the week is a recovery week all the same, and the
    # weeks after keep their counted places 1, 2 (build) and 3 (recovery), then 0.
    built = build_outline(given(A_BEFORE, first_position=0))

    assert [one.kind for one in built.weeks[:5]] == [
        "recovery",
        "build",
        "build",
        "recovery",
        "build",
    ]
    assert targets(built)[:5] == pytest.approx([195.0, 318.0, 337.08, 219.102, 357.3048])
    assert validate_outline(built, POLARIZED, FITNESS) == []


def test_the_first_week_says_a_recovery_week_after_an_a_event() -> None:
    # In a recovery week the most a brief may ask is its own target.
    assert first_week(given(A_BEFORE)) == FirstWeek(
        kind="recovery", planned_days=7, target=195.0, set_by="progression", most=195.0
    )


# --- an A event ahead ------------------------------------------------------------------------


def test_with_the_next_a_event_far_ahead_the_first_week_is_recovery_the_second_counted() -> None:
    # The next A event on Sunday 18 April 2027, week 15: 16 weeks, the taper weeks 14
    # and 15, the build weeks 7 to 13, the base weeks 0 to 6. Week i before the taper
    # has the place (3 - (14 - i)) mod 4: week 0 place 1 (a build place, made a
    # recovery week), week 1 place 2 (build), week 2 place 3 (recovery), week 3 place 0.
    built = build_outline(given(A_BEFORE, event_day=sunday(15)))

    assert len(built.weeks) == 16
    assert [one.kind for one in built.weeks[:4]] == ["recovery", "build", "recovery", "build"]
    assert all(one.set_by == "progression" for one in built.weeks[:4])
    assert targets(built)[:4] == pytest.approx([195.0, 318.0, 206.7, 337.08])
    assert validate_outline(built, POLARIZED, FITNESS) == []


def test_without_the_a_event_before_the_same_first_week_is_a_build_week() -> None:
    # The same outline with no event before: week 0 at place 1 is a build week of 318.
    built = build_outline(given(event_day=sunday(15)))

    assert [one.kind for one in built.weeks[:4]] == ["build", "build", "recovery", "build"]
    assert targets(built)[:4] == pytest.approx([318.0, 337.08, 219.102, 357.3048])


def test_a_taper_week_of_the_next_a_event_stays_a_taper_week() -> None:
    # The next A event on Sunday 17 January 2027, in the week after week 0: two weeks,
    # both taper, the first at 65% of the reference load, 195, the second 45%, 135.
    built = build_outline(given(A_BEFORE, event_day=sunday(1)))

    assert as_rows(built) == [
        ("taper", "taper", 7, "progression"),
        ("taper", "taper", 6, "progression"),
    ]
    assert targets(built)[0] == pytest.approx(195.0)
    assert targets(built)[1] == pytest.approx(135.0 * 6 / 7)
    assert validate_outline(built, POLARIZED, FITNESS) == []


def test_a_build_week_just_before_the_taper_is_made_a_recovery_week() -> None:
    # The next A event on Sunday 24 January 2027, week 2: week 0 the build phase's one
    # week at place 2 (made a recovery week, 195), weeks 1 and 2 the taper on the last
    # build week, still the reference load: 300 x 0.65 = 195, then 195 x 0.45 / 0.65 = 135.
    built = build_outline(given(A_BEFORE, event_day=sunday(2)))

    assert [(one.phase, one.kind) for one in built.weeks] == [
        ("build", "recovery"),
        ("taper", "taper"),
        ("taper", "taper"),
    ]
    assert targets(built) == pytest.approx([195.0, 195.0, 135.0 * 6 / 7])
    # The first taper week equals the recovery week before it, and B-TAPER does not
    # compare a taper week with a recovery week before it (the checker's ruling,
    # provisional, 2026-12-10): the outline's checks find nothing.
    assert validate_outline(built, POLARIZED, FITNESS) == []


# --- a marker goal read ----------------------------------------------------------------------


def test_with_a_marker_goal_the_first_week_is_recovery_and_the_test_week_still_last() -> None:
    # Test week 7 (Wednesday 24 February 2027), a block of 8 weeks: week i has the place
    # (3 - (7 - i)) mod 4, so week 0 place 0 (made a recovery week), weeks 1 and 2
    # build, week 3 recovery, weeks 4 to 6 build, week 7, the test week, recovery.
    goal = MarkerGoalRead("ftp", "bike", date(2027, 2, 24), 8)
    built = build_outline(given(A_BEFORE, goal=goal))

    assert [one.kind for one in built.weeks] == [
        "recovery",
        "build",
        "build",
        "recovery",
        "build",
        "build",
        "build",
        "recovery",
    ]
    assert all(one.set_by == "progression" for one in built.weeks)
    assert targets(built)[:4] == pytest.approx([195.0, 318.0, 337.08, 219.102])
    assert validate_outline(built, POLARIZED, FITNESS) == []


# --- a brief's load --------------------------------------------------------------------------


def test_a_briefs_load_sets_the_target_and_the_week_stays_a_recovery_week() -> None:
    built = build_outline(given(A_BEFORE, first_position=3, first_target=150.0))

    first = built.weeks[0]
    assert (first.kind, first.set_by) == ("recovery", "brief")
    assert first.target_load == 150.0
    # A recovery week moves no build load: the next week builds on the reference load.
    assert built.weeks[1].kind == "build"
    assert built.weeks[1].target_load == pytest.approx(318.0)


def test_a_brief_may_not_ask_more_than_the_recovery_weeks_own_target() -> None:
    with pytest.raises(ValueError, match="above the most its brief may ask"):
        build_outline(given(A_BEFORE, first_target=196.0))


# --- what changes nothing --------------------------------------------------------------------


def test_an_a_event_two_weeks_before_changes_nothing() -> None:
    earlier = EventDay(day=date(2026, 12, 27), priority="A")
    for first_position in range(4):
        assert build_outline(given(earlier, first_position=first_position)) == build_outline(
            given(first_position=first_position)
        )


@pytest.mark.parametrize(
    "event",
    [EventDay(date(2027, 1, 2), "B", 3), EventDay(date(2027, 1, 3), "C")],
)
def test_a_b_or_a_c_event_in_the_week_before_changes_nothing(event: EventDay) -> None:
    assert build_outline(given(event)) == build_outline(given())
    ahead = replace(given(event), event_day=sunday(15))
    assert build_outline(ahead) == build_outline(given(event_day=sunday(15)))


def test_an_a_event_in_the_first_week_is_the_outlines_own_event_not_one_before() -> None:
    # An A event in week 0 itself is the outline's own event, not one before it.
    built = build_outline(given(EventDay(monday(0), "A"), event_day=monday(0)))
    assert built.weeks[0].kind == "taper"
