"""How many planned sessions were done as planned, by week (spec 4.3). Every value is made up."""

import uuid
from collections.abc import Sequence
from datetime import date, time, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.adaptation.compliance import Counts, FourWeeks, WeekCompliance, by_week, four_weeks
from app.adaptation.matching import (
    ActivityMatch,
    Done,
    MatchClass,
    Matching,
    Pair,
    Planned,
    SessionMatch,
)
from app.athlete.week import Week, weeks_ending

# A week in the middle of November 2026, and the four that end with it.
MONDAY = date(2026, 11, 23)
SUNDAY = date(2026, 11, 29)
WEEK = Week(first_day=MONDAY, last_day=SUNDAY)
FOUR_WEEKS = weeks_ending(MONDAY, 4)

ZEROS = Counts(planned=0, done_as_planned=0, partial=0, exceeded=0, missed=0, open=0)

# What a planned session can be answered: a session is never unplanned.
SESSION_KINDS: tuple[MatchClass | None, ...] = (
    "done_as_planned",
    "partial",
    "exceeded",
    "missed",
    None,
)


def session(day: date, kind: MatchClass | None, *, key: bool = False) -> SessionMatch:
    """A planned ride with its class, and its pair when the class is one of a pair."""
    planned = Planned(
        id=uuid.uuid4(), sport="bike", day=day, start=time(7), seconds=3600, load=50.0, key=key
    )
    pair = (
        None
        if kind is None or kind == "missed"
        else Pair(
            planned_id=planned.id,
            done_id=uuid.uuid4(),
            time_ratio=1.0,
            load_ratio=1.0,
            adjacent=False,
            kind=kind,
        )
    )
    return SessionMatch(planned=planned, pair=pair, kind=kind)


def activity(day: date, *, unplanned: bool) -> ActivityMatch:
    done = Done(id=uuid.uuid4(), sport="bike", day=day, start=time(7), seconds=3600, load=50.0)
    return ActivityMatch(done=done, pair=None, unplanned=unplanned)


def matching(
    sessions: Sequence[SessionMatch] = (), activities: Sequence[ActivityMatch] = ()
) -> Matching:
    return Matching(sessions=tuple(sessions), activities=tuple(activities))


# --- a week -----------------------------------------------------------------------------------


def test_a_week_counts_each_class() -> None:
    (found,) = by_week(
        [WEEK],
        matching(
            [session(MONDAY + timedelta(days=at), kind) for at, kind in enumerate(SESSION_KINDS)]
        ),
        {MONDAY},
    )

    assert found.week == WEEK
    assert found.sessions == Counts(
        planned=5, done_as_planned=1, partial=1, exceeded=1, missed=1, open=1
    )
    assert found.sessions.judged == 4
    assert found.sessions.share == 0.25


def test_key_sessions_are_counted_apart() -> None:
    (found,) = by_week(
        [WEEK],
        matching(
            [
                session(MONDAY, "done_as_planned", key=True),
                session(MONDAY, "partial"),
                session(SUNDAY, "missed", key=True),
            ]
        ),
        {MONDAY},
    )

    assert found.sessions == Counts(
        planned=3, done_as_planned=1, partial=1, exceeded=0, missed=1, open=0
    )
    assert found.key == Counts(
        planned=2, done_as_planned=1, partial=0, exceeded=0, missed=1, open=0
    )


def test_exceeded_is_not_done_as_planned() -> None:
    (found,) = by_week(
        [WEEK],
        matching([session(MONDAY, "exceeded"), session(SUNDAY, "done_as_planned")]),
        {MONDAY},
    )

    assert found.sessions is not None
    assert found.sessions.share == 0.5


def test_a_week_no_plan_generated_has_no_counts() -> None:
    (found,) = by_week([WEEK], matching([], [activity(MONDAY, unplanned=False)]), set())

    assert found == WeekCompliance(week=WEEK, sessions=None, key=None, unplanned=0)


def test_a_generated_week_with_no_session_is_zeros() -> None:
    (found,) = by_week([WEEK], matching(), {MONDAY})

    assert found == WeekCompliance(week=WEEK, sessions=ZEROS, key=ZEROS, unplanned=0)
    assert ZEROS.judged == 0
    assert ZEROS.share is None


def test_unplanned_activities_are_counted_in_their_week() -> None:
    before = FOUR_WEEKS[-2]
    found = by_week(
        [before, WEEK],
        matching(
            [],
            [
                activity(before.last_day, unplanned=True),
                activity(MONDAY, unplanned=True),
                activity(MONDAY, unplanned=False),
                activity(SUNDAY, unplanned=True),
                # Outside every week given.
                activity(SUNDAY + timedelta(days=1), unplanned=True),
            ],
        ),
        {before.first_day, MONDAY},
    )

    assert [one.unplanned for one in found] == [1, 2]


def test_a_session_is_of_the_week_of_its_own_day() -> None:
    before = FOUR_WEEKS[-2]
    found = by_week(
        [before, WEEK],
        matching([session(before.last_day, "missed"), session(MONDAY, "done_as_planned")]),
        {before.first_day, MONDAY},
    )

    assert [one.sessions.share for one in found if one.sessions is not None] == [0.0, 1.0]


def test_counts_that_do_not_add_up_are_refused() -> None:
    with pytest.raises(ValueError, match="add up"):
        Counts(planned=2, done_as_planned=1, partial=0, exceeded=0, missed=0, open=0)


# --- four weeks -------------------------------------------------------------------------------


def test_four_weeks_add_the_counts_and_share_the_sums() -> None:
    first, _, third, last = FOUR_WEEKS
    found = by_week(
        FOUR_WEEKS,
        matching(
            [
                session(first.first_day, "done_as_planned", key=True),
                session(first.last_day, "missed"),
                session(third.first_day, "done_as_planned"),
                session(third.first_day, "done_as_planned"),
                session(third.last_day, "done_as_planned", key=True),
            ],
            [activity(first.first_day, unplanned=True), activity(last.first_day, unplanned=True)],
        ),
        # No plan generated the second week, and the last holds no session.
        {first.first_day, third.first_day, last.first_day},
    )

    four = four_weeks(found, 3)

    assert four == FourWeeks(
        sessions=Counts(planned=5, done_as_planned=4, partial=0, exceeded=0, missed=1, open=0),
        key=Counts(planned=2, done_as_planned=2, partial=0, exceeded=0, missed=0, open=0),
        unplanned=2,
    )
    # Four of five, not the average of one of two and three of three.
    assert four.sessions is not None
    assert four.sessions.share == 0.8


def test_four_weeks_no_plan_generated_have_no_counts() -> None:
    found = by_week(FOUR_WEEKS, matching(), set())

    assert four_weeks(found, 3) == FourWeeks(sessions=None, key=None, unplanned=0)


def test_four_weeks_are_the_week_and_the_three_before_it() -> None:
    weeks = weeks_ending(MONDAY, 5)
    found = by_week(
        weeks,
        matching([session(week.first_day, "missed") for week in weeks]),
        {week.first_day for week in weeks},
    )

    assert [four_weeks(found, index).sessions for index in (3, 4)] == [
        Counts(planned=4, done_as_planned=0, partial=0, exceeded=0, missed=4, open=0)
    ] * 2


def test_four_weeks_need_three_weeks_before() -> None:
    found = by_week(FOUR_WEEKS, matching(), set())

    with pytest.raises(ValueError, match="three weeks before"):
        four_weeks(found, 2)


# --- whatever the sessions --------------------------------------------------------------------

_sessions = st.lists(
    st.builds(
        session,
        st.integers(0, 27).map(lambda at: FOUR_WEEKS[0].first_day + timedelta(days=at)),
        st.sampled_from(SESSION_KINDS),
        key=st.booleans(),
    ),
    max_size=12,
)


@given(sessions=_sessions)
def test_the_counts_add_up_and_a_share_is_a_share(sessions: list[SessionMatch]) -> None:
    found = by_week(FOUR_WEEKS, matching(sessions), {week.first_day for week in FOUR_WEEKS})
    four = four_weeks(found, 3)

    assert four.sessions is not None
    assert four.sessions.planned == len(sessions)
    counts = [four.sessions, four.key, *(week.sessions for week in found)]
    for one in (*counts, *(week.key for week in found)):
        assert one is not None
        assert one.planned == one.judged + one.open
        assert (one.share is None) == (one.judged == 0)
        assert one.share is None or 0 <= one.share <= 1
