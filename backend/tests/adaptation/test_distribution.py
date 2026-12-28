"""The training done in the three zones, by week (spec 4.3 and 11.4). Every value is made up."""

import math
from collections.abc import Sequence
from datetime import date, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.adaptation.distribution import (
    REASONS,
    SCOPES,
    THIN_UNDER,
    Aim,
    AimZone,
    Counted,
    Done,
    Figures,
    FourWeeks,
    LeftOut,
    OtherSports,
    Reason,
    Shares,
    View,
    WeekDistribution,
    WeekPlan,
    aim_of,
    by_week,
    counted_or_why,
    four_weeks,
    shares_of,
    sports_present,
)
from app.adaptation.intensity import ZoneSeconds
from app.athlete.availability import SPORTS
from app.athlete.load import Source
from app.athlete.week import Week, weeks_ending
from app.planner.zones import TimeInZones
from tests.planner import reference

# A week in the middle of November 2026, and the four that end with it.
MONDAY = date(2026, 11, 23)
SUNDAY = date(2026, 11, 29)
WEEK = Week(first_day=MONDAY, last_day=SUNDAY)
FOUR_WEEKS = weeks_ending(MONDAY, 4)

NONE = Figures(
    low=0.0, moderate=0.0, high=0.0, of_seconds=0, activities=0, on_intervals=0, left_out=()
)


def counted(low: float, moderate: float, high: float, source: Source = "ours") -> Counted:
    return Counted(ZoneSeconds(low=low, moderate=moderate, high=high), source)


def done(
    day: date,
    sport: str,
    seconds: int | None,
    power_pace: Counted | Reason,
    heart_rate: Counted | Reason = "no_heart_rate",
) -> Done:
    return Done(day=day, sport=sport, seconds=seconds, power_pace=power_pace, heart_rate=heart_rate)


def other(day: date, seconds: int | None) -> Done:
    """An hour of strength, say: in no view."""
    return Done(day=day, sport="other", seconds=seconds, power_pace=None, heart_rate=None)


def aim(low: float, moderate: float, high: float, *, widest: float = 1.0) -> Aim:
    return Aim(
        zones=(
            AimZone("low", low, 0.0, widest),
            AimZone("moderate", moderate, 0.0, widest),
            AimZone("high", high, 0.0, widest),
        )
    )


def one_week(*activities: Done) -> WeekDistribution:
    (found,) = by_week([WEEK], activities, {})
    return found


# --- a week -----------------------------------------------------------------------------------


def test_a_week_of_three_sports_adds_up() -> None:
    found = one_week(
        done(MONDAY, "bike", 3600, counted(3000, 400, 100)),
        done(MONDAY, "run", 1800, counted(1500, 0, 200.5, "intervals")),
        done(SUNDAY, "swim", 1200, counted(600, 300, 0)),
        done(SUNDAY, "bike", 600, counted(500, 0, 50, "intervals")),
    )

    assert found.power_pace == {
        "all": Figures(5600, 700, 350.5, 7200, 4, 2, ()),
        "bike": Figures(3500, 400, 150, 4200, 2, 1, ()),
        "run": Figures(1500, 0, 200.5, 1800, 1, 1, ()),
        "swim": Figures(600, 300, 0, 1200, 1, 0, ()),
    }
    assert found.power_pace["all"].counted_seconds == 6650.5
    assert found.power_pace["swim"].shares == Shares(600 / 900, 300 / 900, 0.0)


def test_the_two_views_never_share_time() -> None:
    found = one_week(done(MONDAY, "bike", 3600, counted(3000, 0, 600), counted(3300, 200, 0)))

    assert found.power_pace["all"] == Figures(3000, 0, 600, 3600, 1, 0, ())
    assert found.heart_rate["all"] == Figures(3300, 200, 0, 3600, 1, 0, ())


def test_each_reason_is_counted_with_its_time_in_the_fixed_order() -> None:
    assert REASONS[0] == "no_recording"
    in_view = [reason for reason in REASONS if reason != "no_heart_rate"]
    # Each reason leaves out one activity more than the one before it, the last given first.
    activities = [
        done(MONDAY, "bike", 60, reason)
        for at, reason in reversed(list(enumerate(in_view, start=1)))
        for _ in range(at)
    ]

    found = one_week(*activities)

    assert found.power_pace["bike"].left_out == tuple(
        LeftOut(reason, at, 60 * at) for at, reason in enumerate(in_view, start=1)
    )
    assert found.heart_rate["bike"].left_out == (LeftOut("no_heart_rate", 28, 28 * 60),)
    assert found.power_pace["run"].left_out == ()


def test_an_activity_with_no_time_is_counted_and_adds_none() -> None:
    found = one_week(done(MONDAY, "run", None, "no_pace"))

    assert found.power_pace["run"] == Figures(0, 0, 0, 0, 0, 0, (LeftOut("no_pace", 1, 0),))
    assert not found.power_pace["run"].thin


@pytest.mark.parametrize(
    ("seconds", "thin"), [(2400.0, False), (2399.5, True), (3000.0, False), (0.0, True)]
)
def test_a_scope_is_thin_under_four_fifths(seconds: float, thin: bool) -> None:
    assert THIN_UNDER == 0.8
    # 2,400 is four fifths of 3,000.
    figures = Figures(seconds, 0, 0, 3000, 1, 0, ())

    assert figures.thin is thin


def test_one_sport_may_be_thin_and_the_week_not() -> None:
    found = one_week(
        done(MONDAY, "bike", 9000, counted(9000, 0, 0)), done(MONDAY, "run", 1000, "no_pace")
    )

    assert {scope: figures.thin for scope, figures in found.power_pace.items()} == {
        "all": False,
        "bike": False,
        "run": True,
        "swim": False,
    }


def test_a_week_with_nothing_counted_has_no_shares() -> None:
    found = one_week(done(MONDAY, "bike", 3600, "no_power", "no_threshold"))

    for view in (found.power_pace, found.heart_rate):
        assert view["all"].counted_seconds == 0
        assert view["all"].shares is None
        assert view["all"].thin


def test_a_week_with_no_activity() -> None:
    found = one_week()

    assert found == WeekDistribution(
        week=WEEK,
        other=OtherSports(0, 0),
        power_pace=dict.fromkeys(SCOPES, NONE),
        heart_rate=dict.fromkeys(SCOPES, NONE),
        planned={},
        aim="no_plan",
        done=(),
    )
    assert not NONE.thin
    assert NONE.shares is None


def test_other_sports_are_counted_apart_and_in_no_view() -> None:
    found = one_week(
        other(MONDAY, 2700), other(SUNDAY, None), done(SUNDAY, "bike", 600, "no_power")
    )

    assert found.other == OtherSports(activities=2, seconds=2700)
    assert found.power_pace["all"].of_seconds == 600
    assert sports_present([found]) == ["bike"]


def test_an_activity_is_of_the_week_of_its_day_and_of_none_outside() -> None:
    before = FOUR_WEEKS[-2]
    found = by_week(
        [before, WEEK],
        [
            done(before.last_day, "bike", 100, "no_power"),
            done(MONDAY, "bike", 200, "no_power"),
            done(SUNDAY + timedelta(days=1), "bike", 400, "no_power"),
        ],
        {},
    )

    assert [week.power_pace["all"].of_seconds for week in found] == [100, 200]


def test_a_view_has_an_answer_for_each_of_the_three_sports_and_no_other() -> None:
    with pytest.raises(ValueError, match="both views"):
        Done(MONDAY, "bike", 60, power_pace="no_power", heart_rate=None)
    with pytest.raises(ValueError, match="both views"):
        Done(MONDAY, "other", 60, power_pace=None, heart_rate="no_heart_rate")


def test_no_seconds_in_any_zone_is_nothing_counted() -> None:
    assert counted_or_why(ZoneSeconds(0, 0, 0), "ours") == "nothing_counted"
    assert counted_or_why(ZoneSeconds(0, 0.5, 0), "intervals") == counted(0, 0.5, 0, "intervals")


# --- the plan and its aim ---------------------------------------------------------------------


def test_what_was_planned_is_by_sport_and_a_scope_with_none_is_left_out() -> None:
    (found,) = by_week(
        [WEEK],
        [],
        {
            MONDAY: WeekPlan(
                by_sport={
                    "run": TimeInZones(1000, 200, 0),
                    "bike": TimeInZones(3000, 0, 600),
                    "swim": TimeInZones(0, 0, 0),
                },
                aim=aim(0.8, 0.1, 0.1),
            )
        },
    )

    assert list(found.planned.items()) == [
        ("all", TimeInZones(4000, 200, 600)),
        ("bike", TimeInZones(3000, 0, 600)),
        ("run", TimeInZones(1000, 200, 0)),
    ]
    assert found.aim == aim(0.8, 0.1, 0.1)


def test_a_generated_week_with_nothing_planned_keeps_its_aim() -> None:
    (found,) = by_week([WEEK], [], {MONDAY: WeekPlan(by_sport={}, aim=aim(0.8, 0.1, 0.1))})

    assert found.planned == {}
    assert found.aim == aim(0.8, 0.1, 0.1)


def test_the_aim_is_the_phases_and_its_marks_are_where_its_split_falls() -> None:
    # The shipped file's base distribution, as `polarized_80_20.yaml` writes it, one bar
    # split after low and after low and moderate.
    distribution = reference.polarized().methodology.intensity_distribution

    found = aim_of(distribution)

    assert found.zones == (
        AimZone("low", 0.93, 0.85, 0.97),
        AimZone("moderate", 0.0, 0.0, 0.05),
        AimZone("high", 0.07, 0.03, 0.15),
    )
    assert found.marks == (0.93, 0.93)
    assert aim(0.8, 0.15, 0.05).marks == (0.8, math.fsum([0.8, 0.15]))


# --- four weeks -------------------------------------------------------------------------------


def test_four_weeks_add_the_weeks_up_and_not_their_shares() -> None:
    first, second, _, last = FOUR_WEEKS
    found = by_week(
        FOUR_WEEKS,
        [
            done(first.first_day, "bike", 1000, counted(0, 0, 900.5)),
            done(second.first_day, "bike", 8000, counted(8000, 0, 0, "intervals")),
            done(last.last_day, "run", 1000, "no_pace"),
        ],
        {
            first.first_day: WeekPlan({"bike": TimeInZones(100, 0, 0)}, "changed"),
            last.first_day: WeekPlan({"bike": TimeInZones(0, 50, 10)}, "gone"),
        },
    )

    four = four_weeks(found, 3)

    assert four.power_pace["all"] == Figures(
        8000, 0, 900.5, 10_000, 2, 1, (LeftOut("no_pace", 1, 1000),)
    )
    # The last week alone is thin, and the four together are not.
    assert found[3].power_pace["all"].thin
    assert not four.power_pace["all"].thin
    assert four.power_pace["all"].shares == Shares(8000 / 8900.5, 0.0, 900.5 / 8900.5)
    assert four.planned == {
        "all": TimeInZones(100, 50, 10),
        "bike": TimeInZones(100, 50, 10),
    }
    assert four.aim is None


def aims(*each: Aim | None) -> FourWeeks:
    found = by_week(
        FOUR_WEEKS,
        [],
        {
            week.first_day: WeekPlan({}, one)
            for week, one in zip(FOUR_WEEKS, each, strict=True)
            if one is not None
        },
    )
    return four_weeks(found, 3)


def test_four_weeks_have_the_aim_they_all_share() -> None:
    same = [aim(0.8, 0.1, 0.1) for _ in range(4)]

    assert aims(*same).aim == same[0]
    # One week with no plan, one with another target, one with another range alone.
    assert aims(*same[:3], None).aim is None
    assert aims(aim(0.9, 0.0, 0.1), *same[1:]).aim is None
    assert aims(*same[:3], aim(0.8, 0.1, 0.1, widest=0.9)).aim is None
    assert aims(None, None, None, None).aim is None


def test_four_weeks_are_the_week_and_the_three_before_it() -> None:
    weeks = weeks_ending(MONDAY, 5)
    found = by_week(
        weeks,
        [done(week.first_day, "run", 10**at, "no_pace") for at, week in enumerate(weeks)],
        {},
    )

    assert [four_weeks(found, at).power_pace["all"].of_seconds for at in (3, 4)] == [1111, 11110]


def test_four_weeks_need_three_weeks_before() -> None:
    with pytest.raises(ValueError, match="three weeks before"):
        four_weeks(by_week(FOUR_WEEKS, [], {}), 2)


# --- whatever the activities ------------------------------------------------------------------

# Halves of a second, so that every sum is exact.
_halves = st.integers(0, 7200).map(lambda one: one / 2)
_answers = st.one_of(
    st.sampled_from(REASONS),
    st.builds(counted, _halves, _halves, _halves, st.sampled_from(["ours", "intervals"])),
)
_activities = st.lists(
    st.builds(
        done,
        st.integers(0, 27).map(lambda at: FOUR_WEEKS[0].first_day + timedelta(days=at)),
        st.sampled_from(SPORTS),
        st.one_of(st.none(), st.integers(0, 20_000)),
        _answers,
        _answers,
    ),
    max_size=12,
)


def added(each: Sequence[Figures]) -> Figures:
    """Figures added up, one by one."""
    return Figures(
        low=sum(one.low for one in each),
        moderate=sum(one.moderate for one in each),
        high=sum(one.high for one in each),
        of_seconds=sum(one.of_seconds for one in each),
        activities=sum(one.activities for one in each),
        on_intervals=sum(one.on_intervals for one in each),
        left_out=tuple(
            LeftOut(reason, sum(one.activities for one in held), sum(one.seconds for one in held))
            for reason in REASONS
            if (held := [one for part in each for one in part.left_out if one.reason == reason])
        ),
    )


@given(_activities)
def test_the_zones_add_up_and_all_is_the_three_sports(activities: list[Done]) -> None:
    for week in by_week(FOUR_WEEKS, activities, {}):
        for view in (week.power_pace, week.heart_rate):
            for figures in view.values():
                assert figures.counted_seconds == figures.low + figures.moderate + figures.high
                shares = figures.shares
                assert (shares is None) == (figures.counted_seconds == 0)
                if shares is not None:
                    assert shares.low + shares.moderate + shares.high == pytest.approx(1)
            assert view["all"] == added([view[sport] for sport in SPORTS])


@given(_activities)
def test_four_weeks_are_the_sum_of_their_weeks(activities: list[Done]) -> None:
    found = by_week(FOUR_WEEKS, activities, {})
    four = four_weeks(found, 3)

    for scope in SCOPES:
        assert four.power_pace[scope] == added([week.power_pace[scope] for week in found])
        assert four.heart_rate[scope] == added([week.heart_rate[scope] for week in found])


@given(_activities, _answers)
def test_a_view_never_holds_another_views_time(
    activities: list[Done], answer: Counted | Reason
) -> None:
    """Whatever the heart rate says, the view of power and pace is the same; and so back."""

    def views(given: Sequence[Done]) -> tuple[list[View], list[View]]:
        found = by_week(FOUR_WEEKS, given, {})
        return [one.power_pace for one in found], [one.heart_rate for one in found]

    power_pace, heart_rate = views(activities)
    other_heart = [
        done(one.day, one.sport, one.seconds, _held(one.power_pace), answer) for one in activities
    ]
    other_power = [
        done(one.day, one.sport, one.seconds, answer, _held(one.heart_rate)) for one in activities
    ]

    assert views(other_heart)[0] == power_pace
    assert views(other_power)[1] == heart_rate


def _held(answer: Counted | Reason | None) -> Counted | Reason:
    assert answer is not None
    return answer


def test_no_time_has_no_shares() -> None:
    assert shares_of(0, 0, 0) is None
