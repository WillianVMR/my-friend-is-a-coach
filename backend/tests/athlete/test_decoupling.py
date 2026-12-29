"""How far power over heart rate fell in a steady ride, each value worked out by hand.

Every ride is made up. Most are 50 minutes at one sample a second: 600 s of warm-up, left
out, then 2,400 s, so a half is 1,200 s. That is exactly the least kept, so a ride meant to
hold a missing second is made longer.
"""

import math

import pytest

from app.athlete.decoupling import (
    COOL_DOWN_SECONDS,
    DEFAULTS,
    HALVES_APART_MAX,
    KEPT_SECONDS_MIN,
    MISSING_SHARE_MAX,
    VARIABILITY_MAX,
    WARM_UP_SECONDS,
    Half,
    Limits,
    NotMeasured,
    Steady,
    assess,
)
from app.athlete.power import normalized_power

NAN = math.nan
WARM_UP = 600
HALF = 1200


def seconds(count: int, start: float = 0.0) -> list[float]:
    return [start + one for one in range(count)]


def in_halves(warm_up: float, first: float, second: float, half: int = HALF) -> list[float]:
    """600 s of warm-up at one value, then two halves at one value each."""
    return [warm_up] * WARM_UP + [first] * half + [second] * half


RIDE = WARM_UP + 2 * HALF
TIME = seconds(RIDE)
STEADY_POWER = [200.0] * RIDE
DRIFTING = in_halves(120.0, 140.0, 147.0)


def measured(found: Steady | NotMeasured) -> Steady:
    assert isinstance(found, Steady), found
    return found


# --- what is measured -----------------------------------------------------------------------------


def test_the_heart_rate_that_rose_against_the_same_power() -> None:
    """200/140 then 200/147: the ratio falls by 1 - 140/147 = 1/21 of itself, 4.76%."""
    found = measured(assess(TIME, STEADY_POWER, DRIFTING))

    assert found.decoupling_percent == pytest.approx((1 - 140 / 147) * 100)
    assert found.decoupling_percent == pytest.approx(100 / 21)
    assert (found.first, found.second) == (Half(200.0, 140.0), Half(200.0, 147.0))
    # The stretch goes to the end of the second that the last sample stands for.
    assert (found.starts_at, found.ends_at) == (600.0, 3000.0)


def test_the_whole_is_over_exactly_the_seconds_of_both_halves() -> None:
    """2,401 s kept: the middle one, at 200 bpm, is in no half. (140 + 147) / 2 = 143.5."""
    heart_rate = [120.0] * WARM_UP + [140.0] * HALF + [200.0] + [147.0] * HALF
    power = [200.0] * (WARM_UP + HALF + 1) + [204.0] * HALF

    found = measured(assess(seconds(RIDE + 1), power, heart_rate))

    assert found.whole == Half(202.0, 143.5)


def test_a_heart_rate_that_fell_is_below_zero() -> None:
    """200/150 then 200/144: 1 - 150/144 = -1/24, -4.17%."""
    found = measured(assess(TIME, STEADY_POWER, in_halves(120.0, 150.0, 144.0)))

    assert found.decoupling_percent == pytest.approx(-100 / 24)


def test_power_that_fell_at_the_same_heart_rate_counts_as_much() -> None:
    """200/140 then 196/140: 1 - 196/200 = 2%. The means are plain ones."""
    found = measured(assess(TIME, in_halves(90.0, 200.0, 196.0), [140.0] * RIDE))

    assert found.decoupling_percent == pytest.approx(2.0)
    assert (found.first.power, found.second.power) == (200.0, 196.0)


def test_nothing_of_the_warm_up_is_read() -> None:
    """Neither its power, nor its heart rate, nor a hole in it."""
    power = [NAN] * 300 + [700.0] * 300 + STEADY_POWER[WARM_UP:]
    heart_rate = [NAN] * WARM_UP + DRIFTING[WARM_UP:]

    assert assess(TIME, power, heart_rate) == assess(TIME, STEADY_POWER, DRIFTING)


def test_an_odd_count_leaves_the_middle_second_out() -> None:
    """2,401 kept: 1,200, the one in the middle at 180 bpm, 1,200."""
    heart_rate = [120.0] * WARM_UP + [140.0] * HALF + [180.0] + [147.0] * HALF
    found = measured(assess(seconds(RIDE + 1), [200.0] * (RIDE + 1), heart_rate))

    assert (found.first.heart_rate, found.second.heart_rate) == (140.0, 147.0)


def test_a_pause_is_no_time_and_the_span_is_on_the_clock() -> None:
    """Five minutes stopped after 1,000 s: the same seconds, the end five minutes later."""
    time = [one if one < 1000 else one + 300 for one in TIME]
    paused = measured(assess(time, STEADY_POWER, DRIFTING))
    whole = measured(assess(TIME, STEADY_POWER, DRIFTING))

    assert paused.decoupling_percent == whole.decoupling_percent
    assert (paused.starts_at, paused.ends_at) == (600.0, 3300.0)


def test_a_pause_in_the_warm_up_does_not_shorten_it() -> None:
    """The warm-up is 600 s recorded: with 300 s stopped inside it, it ends at 900."""
    time = [one if one < 100 else one + 300 for one in TIME]
    found = measured(assess(time, STEADY_POWER, DRIFTING))

    assert (found.starts_at, found.ends_at) == (900.0, 3300.0)
    assert found.first.heart_rate == 140.0


def test_a_sample_stands_for_the_seconds_to_the_next_one() -> None:
    """One sample every 5 s, the last standing for one second: 600 s of warm-up are the first
    120 samples, and 481 more stand for 480 x 5 + 1 = 2,401 s. The middle second is the first
    of the 241st, at 144 bpm, and its four others are in the second half."""
    time = [5.0 * one for one in range(601)]
    heart_rate = [100.0] * 120 + [140.0] * 240 + [144.0] + [150.0] * 240
    found = measured(assess(time, [200.0] * 601, heart_rate))

    # The second half: 4 s at 144, 239 x 5 = 1,195 s and the last one at 150.
    assert found.first.heart_rate == 140.0
    assert found.second.heart_rate == pytest.approx((4 * 144 + 1196 * 150) / 1200)
    assert (found.starts_at, found.ends_at) == (600.0, 3001.0)


def test_zero_watts_is_a_reading() -> None:
    """12 s of 2,400 without a pedal stroke, 6 in each half: means of 200 x 1194/1200."""
    power = list(STEADY_POWER)
    for start in (700, 2000):
        power[start : start + 6] = [0.0] * 6
    found = measured(assess(TIME, power, DRIFTING))

    assert found.first.power == pytest.approx(199.0)
    assert found.second.power == pytest.approx(199.0)


@pytest.mark.parametrize(
    ("power", "heart_rate"),
    [
        (NAN, 140.0),
        (-1.0, 140.0),
        (2000.1, 140.0),
        (math.inf, 140.0),
        (200.0, NAN),
        (200.0, 29.9),
        (200.0, math.inf),
    ],
)
def test_a_second_with_no_reading_of_either_is_left_out_whole(
    power: float, heart_rate: float
) -> None:
    """2,402 s of which two are no reading, one in each half."""
    watts = [200.0] * (RIDE + 2)
    beats = [140.0] * (RIDE + 2)
    for at in (700, 2500):
        watts[at], beats[at] = power, heart_rate

    found = measured(assess(seconds(RIDE + 2), watts, beats))

    assert (found.first, found.second) == (Half(200.0, 140.0), Half(200.0, 140.0))
    assert found.decoupling_percent == 0.0


def test_a_heart_rate_on_the_floor_and_a_power_on_the_ceiling_are_readings() -> None:
    assert isinstance(assess(TIME, STEADY_POWER, [30.0] * RIDE), Steady)
    assert isinstance(assess(TIME, [2000.0] * RIDE, [140.0] * RIDE), Steady)


def test_a_second_with_no_place_on_the_clock_is_no_reading() -> None:
    """The sample before it cannot reach it either, so it stands for its own second."""
    time = seconds(RIDE + 2)
    time[1000] = NAN
    time[2500] = NAN
    found = measured(assess(time, [200.0] * (RIDE + 2), [140.0] * (RIDE + 2)))

    assert (found.starts_at, found.ends_at) == (600.0, 3002.0)


# --- the cool-down, which only the check leaves out -----------------------------------------------

COOL_DOWN = 600


def test_low_power_at_the_end_is_not_steady_until_it_is_left_out() -> None:
    """600 s more at 100 W and 110 bpm. Of the 3,000 s after the warm-up the first 1,500 are
    at 200 W, the others 900 at 200 and 600 at 100, a mean of 160: 20% apart. Without them it
    is the ride of 4.76% again, its span ending where they start."""
    time = seconds(RIDE + COOL_DOWN)
    power = STEADY_POWER + [100.0] * COOL_DOWN
    heart_rate = DRIFTING + [110.0] * COOL_DOWN

    assert assess(time, power, heart_rate) == NotMeasured("not_steady")
    found = measured(
        assess(time, power, heart_rate, limits=Limits(cool_down_seconds=COOL_DOWN)),
    )
    assert found.decoupling_percent == pytest.approx(100 / 21)
    assert (found.starts_at, found.ends_at) == (600.0, 3000.0)


def test_nothing_of_the_cool_down_is_read_nor_a_flag_in_it() -> None:
    time = seconds(RIDE + COOL_DOWN)
    limits = Limits(cool_down_seconds=COOL_DOWN)
    power = STEADY_POWER + [NAN] * COOL_DOWN
    heart_rate = DRIFTING + [NAN] * COOL_DOWN

    for flagged, holes in (((3000.0, 3100.0), False), ((2999.0, 3100.0), True)):
        found = assess(time, power, heart_rate, flagged=[flagged], limits=limits)
        assert found == (NotMeasured("holes") if holes else assess(TIME, STEADY_POWER, DRIFTING))


def test_a_pause_in_the_cool_down_does_not_shorten_it() -> None:
    """600 s recorded, with 300 s stopped after the first 100 of them."""
    time = [one if one < 3100 else one + 300 for one in seconds(RIDE + COOL_DOWN)]
    found = assess(
        time,
        STEADY_POWER + [100.0] * COOL_DOWN,
        DRIFTING + [110.0] * COOL_DOWN,
        limits=Limits(cool_down_seconds=COOL_DOWN),
    )

    assert found == assess(TIME, STEADY_POWER, DRIFTING)


@pytest.mark.parametrize("cool_down", [2400, 2401, 3000, 3001, 10_000])
def test_a_cool_down_as_long_as_what_is_left_is_too_short(cool_down: int) -> None:
    """2,400 s are left after the warm-up, of 3,000. Nothing else is asked of the ride."""
    limits = Limits(600, 0, 1.0, math.inf, math.inf, cool_down)

    assert assess(TIME, STEADY_POWER, DRIFTING, limits=limits) == NotMeasured("too_short")


@pytest.mark.parametrize("limits", [Limits(warm_up_seconds=-1), Limits(cool_down_seconds=-1)])
def test_a_negative_length_is_the_callers_fault(limits: Limits) -> None:
    with pytest.raises(ValueError, match="not negative"):
        assess(TIME, STEADY_POWER, DRIFTING, limits=limits)


# --- holes ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(("missing", "case"), [(300, None), (301, "holes")])
def test_a_tenth_of_the_stretch_may_be_missing(missing: int, case: str | None) -> None:
    """3,000 s of stretch: 300 of them are a tenth."""
    ride = WARM_UP + 3000
    heart_rate = [140.0] * ride
    heart_rate[1000 : 1000 + missing] = [NAN] * missing

    found = assess(seconds(ride), [200.0] * ride, heart_rate)

    assert (found.case if isinstance(found, NotMeasured) else None) == case


@pytest.mark.parametrize(
    ("stretch", "holes"),
    [
        # Whole in the warm-up, to its last second.
        ((100.0, 300.0), False),
        ((100.0, 599.0), False),
        # Its end is the stretch's first second.
        ((100.0, 600.0), True),
        ((1000.0, 1020.0), True),
        # The stretch's last second, and what starts where it has ended.
        ((2999.0, 2999.0), True),
        ((3000.0, 3010.0), False),
    ],
)
def test_a_flagged_stretch_counts_where_it_meets_the_steady_one(
    stretch: tuple[float, float], holes: bool
) -> None:
    found = assess(TIME, STEADY_POWER, DRIFTING, flagged=[stretch])

    assert found == (NotMeasured("holes") if holes else assess(TIME, STEADY_POWER, DRIFTING))


def test_a_flagged_stretch_is_on_the_clock_as_the_steady_one_is() -> None:
    """With 300 s stopped in the warm-up the steady stretch starts at 900."""
    time = [one if one < 100 else one + 300 for one in TIME]

    assert isinstance(assess(time, STEADY_POWER, DRIFTING, flagged=[(700.0, 899.0)]), Steady)
    assert assess(time, STEADY_POWER, DRIFTING, flagged=[(700.0, 900.0)]) == NotMeasured("holes")


# --- too short ------------------------------------------------------------------------------------


@pytest.mark.parametrize("ride", [0, 1, 599, 600])
def test_nothing_after_the_warm_up_is_too_short(ride: int) -> None:
    """Whatever is flagged: no stretch is there for it to meet."""
    found = assess(seconds(ride), [200.0] * ride, [140.0] * ride, flagged=[(0.0, 600.0)])

    assert found == NotMeasured("too_short")


def test_forty_minutes_kept_are_enough_and_a_second_less_is_not() -> None:
    assert isinstance(assess(TIME, STEADY_POWER, DRIFTING), Steady)
    assert assess(TIME[:-1], STEADY_POWER[:-1], DRIFTING[:-1]) == NotMeasured("too_short")


def test_the_seconds_kept_are_what_is_counted_not_the_stretch() -> None:
    """2,400 s of stretch, one of them with no heart rate."""
    heart_rate = [*DRIFTING[:-1], NAN]

    assert assess(TIME, STEADY_POWER, heart_rate) == NotMeasured("too_short")


def test_holes_are_said_before_a_short_ride() -> None:
    """100 s of stretch, 11 of them missing."""
    ride = WARM_UP + 100
    heart_rate = [140.0] * (ride - 11) + [NAN] * 11

    assert assess(seconds(ride), [200.0] * ride, heart_rate) == NotMeasured("holes")


# --- not steady -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("second", "steady"), [(210.0, True), (210.1, False), (190.0, True), (189.9, False)]
)
def test_the_halves_may_be_a_twentieth_apart(second: float, steady: bool) -> None:
    """5% of 200 W is 10 W, either way."""
    found = assess(TIME, in_halves(200.0, 200.0, second), [140.0] * RIDE)

    assert isinstance(found, Steady) if steady else found == NotMeasured("not_steady")


@pytest.mark.parametrize("second", [0.0, 100.0])
def test_a_first_half_of_no_power_is_not_steady(second: float) -> None:
    found = assess(TIME, in_halves(200.0, 0.0, second), [140.0] * RIDE)

    assert found == NotMeasured("not_steady")


def uneven(high: float, low: float) -> list[float]:
    """A warm-up, then two minutes at one power and two at another, ten times over: the
    halves hold five of each, so their means are the same."""
    return [200.0] * WARM_UP + ([high] * 120 + [low] * 120) * 10


def test_the_variability_of_the_power_between_its_two_sides() -> None:
    """Two minutes at 200 + d and two at 200 - d, a mean of 200. Were the average of 30 s
    always one of the two, the normalized power would be the fourth root of
    ((200 + d)^4 + (200 - d)^4) / 2: over the mean, with x = d / 200,
    the fourth root of 1 + 6x^2 + x^4: 1.0323 for d = 30 and 1.1871 for d = 80. The
    seconds between the two, a quarter of them, bring both a little down."""
    for apart, by_hand in ((30.0, 1.0323), (80.0, 1.1871)):
        ideal = (((200 + apart) ** 4 + (200 - apart) ** 4) / 2) ** 0.25 / 200
        assert ideal == pytest.approx(by_hand, abs=0.0001)

    assert isinstance(assess(TIME, uneven(230.0, 170.0), [140.0] * RIDE), Steady)
    assert assess(TIME, uneven(280.0, 120.0), [140.0] * RIDE) == NotMeasured("not_steady")


def test_a_variability_on_its_bound_is_steady() -> None:
    power = uneven(240.0, 160.0)
    normalized = normalized_power(power[WARM_UP:])
    assert normalized is not None
    on_it = normalized / 200.0

    heart_rate = [140.0] * RIDE
    assert isinstance(assess(TIME, power, heart_rate, limits=Limits(variability_max=on_it)), Steady)
    under = Limits(variability_max=on_it - 1e-6)
    assert assess(TIME, power, heart_rate, limits=under) == NotMeasured("not_steady")


def test_power_in_the_warm_up_does_not_make_a_ride_uneven() -> None:
    power = [100.0, 600.0] * 300 + [200.0] * (2 * HALF)

    assert isinstance(assess(TIME, power, DRIFTING), Steady)


# --- the limits, and the channels -----------------------------------------------------------------


def test_the_limits_are_the_named_ones_unless_told() -> None:
    assert (
        Limits(WARM_UP_SECONDS, KEPT_SECONDS_MIN, MISSING_SHARE_MAX, HALVES_APART_MAX,
               VARIABILITY_MAX, COOL_DOWN_SECONDS)
        == DEFAULTS
        == Limits(600, 2400, 0.10, 0.05, 1.05, 0)
    )  # fmt: skip


def test_other_limits_change_what_is_measured() -> None:
    """With no warm-up the first 1,500 s of 3,000 hold 600 at 120 bpm and 900 at 140, a mean
    of 132; the others 300 at 140 and 1,200 at 147, a mean of 145.6."""
    found = measured(assess(TIME, STEADY_POWER, DRIFTING, limits=Limits(warm_up_seconds=0)))

    assert found.starts_at == 0.0
    assert found.first.heart_rate == pytest.approx(132.0)
    assert found.second.heart_rate == pytest.approx(145.6)
    assert found.decoupling_percent == pytest.approx((1 - 132 / 145.6) * 100)


def test_with_no_least_time_there_must_still_be_two_seconds() -> None:
    none = Limits(warm_up_seconds=0, kept_seconds_min=0, missing_share_max=1.0)

    assert assess([0.0], [200.0], [140.0], limits=none) == NotMeasured("too_short")
    assert assess([0.0, 1.0], [NAN, NAN], [NAN, NAN], limits=none) == NotMeasured("too_short")
    # Too few seconds for a normalized power, which then says nothing.
    found = measured(assess([0.0, 1.0], [200.0, 200.0], [100.0, 125.0], limits=none))
    assert found.decoupling_percent == pytest.approx(20.0)


@pytest.mark.parametrize("short", ["power", "heart_rate"])
def test_channels_of_different_lengths_are_the_callers_fault(short: str) -> None:
    channels = {"power": [200.0] * 3, "heart_rate": [140.0] * 3}
    channels[short].pop()

    with pytest.raises(ValueError, match="as long as its time channel"):
        assess([0.0, 1.0, 2.0], channels["power"], channels["heart_rate"])
