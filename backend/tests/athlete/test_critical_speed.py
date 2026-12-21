"""The threshold pace proposed from critical speed, on made-up efforts (spec 8.3)."""

from datetime import date, timedelta

import pytest

from app.athlete.critical_speed import (
    LONGEST_AT_LEAST,
    MARGIN_SHARE,
    MAY_BE_TAKEN,
    MINIMUM_DURATIONS,
    NO_FIT_SENTENCES,
    NO_FITS,
    SHORTEST_AT_MOST,
    WAY,
    DistanceCurve,
    RunCurves,
    RunEffort,
    assess,
    assess_on,
    best_efforts,
    curves_for,
    fit,
    fit_or_why,
    in_last_90_days,
    pace_of,
)

DAY = date(2026, 6, 30)


def line(speed: float, d_prime: float, seconds: tuple[int, ...]) -> list[RunEffort]:
    """Efforts that lie on distance = speed x t + D' exactly."""
    return [RunEffort(s, speed * s + d_prime, DAY) for s in seconds]


THREE_TO_THIRTY = (180, 240, 300, 360, 420, 480, 600, 720, 900, 1200, 1500, 1800)


def test_the_fit_of_efforts_on_a_line_gives_its_slope_and_intercept() -> None:
    found = fit(line(4.0, 120.0, THREE_TO_THIRTY))

    assert found is not None
    assert found.critical_speed == pytest.approx(4.0)
    assert found.d_prime == pytest.approx(120.0)
    assert [e.seconds for e in found.efforts] == list(THREE_TO_THIRTY)


def test_the_fit_is_least_squares_every_duration_weighing_the_same() -> None:
    # Three points off a line, the mean distance 7100 / 3: the slope is
    # (-300 x -3200 / 3 + 300 x 3100 / 3) / (2 x 300^2) = 3.5.
    efforts = [
        RunEffort(300, 1300.0, DAY),
        RunEffort(600, 2400.0, DAY),
        RunEffort(900, 3400.0, DAY),
    ]

    found = fit(efforts)

    assert found is not None
    assert found.critical_speed == pytest.approx(3.5)
    assert found.d_prime == pytest.approx(7100 / 3 - 3.5 * 600)


def test_durations_outside_three_to_thirty_minutes_are_left_out() -> None:
    efforts = [
        RunEffort(120, 9999.0, DAY),
        *line(4.0, 0.0, (180, 600, 900)),
        RunEffort(2400, 1.0, DAY),
    ]

    found = fit(efforts)

    assert found is not None
    assert [e.seconds for e in found.efforts] == [180, 600, 900]
    assert found.critical_speed == pytest.approx(4.0)


@pytest.mark.parametrize(
    "seconds",
    [
        (180, 900),  # two durations
        (420, 600, 900),  # the shortest above six minutes
        (180, 300, 720),  # the longest under fifteen minutes
        (),
    ],
)
def test_no_fit_stands_without_enough_durations_or_their_spread(seconds: tuple[int, ...]) -> None:
    assert fit(line(4.0, 100.0, seconds)) is None


def test_the_limits_are_reached_at_their_ends() -> None:
    assert fit(line(4.0, 100.0, (360, 600, 900))) is not None


def test_a_critical_speed_that_is_not_above_zero_is_no_fit() -> None:
    assert fit(line(0.0, 500.0, (180, 600, 900))) is None
    assert fit(line(-1.0, 5000.0, (180, 600, 900))) is None


def test_the_pace_is_whole_seconds_per_km_a_half_going_to_the_slower() -> None:
    assert pace_of(4.0) == 250
    assert pace_of(1000 / 312.5) == 313
    assert pace_of(1000 / 312.4) == 312
    assert pace_of(1000 / 312.6) == 313


@pytest.mark.parametrize(
    ("pace", "verdict"),
    [
        (244, "faster"),  # 2.4% faster
        (245, "in_line"),  # exactly 2% faster
        (250, "in_line"),
        (255, "in_line"),  # exactly 2% slower
        (256, "slower"),
    ],
)
def test_only_a_pace_more_than_two_percent_faster_is_a_proposal(pace: int, verdict: str) -> None:
    found = assess(line(1000 / pace, 100.0, THREE_TO_THIRTY), 250)

    assert found.pace == pace
    assert found.verdict == verdict
    assert found.share == pytest.approx((pace - 250) / 250)


def test_without_a_pace_in_force_the_pace_is_a_candidate_and_without_a_fit_there_is_none() -> None:
    assert assess(line(4.0, 100.0, THREE_TO_THIRTY), None).verdict == "candidate"
    assert assess(line(4.0, 100.0, THREE_TO_THIRTY), None).pace == 250
    nothing = assess(line(4.0, 100.0, (180, 900)), 250)
    assert (nothing.fit, nothing.pace, nothing.verdict) == (None, None, "no_fit")


def test_the_best_of_the_runs_at_each_duration_a_tie_going_to_the_later() -> None:
    earlier, later = DAY - timedelta(days=3), DAY
    curves = [
        DistanceCurve(earlier, {180: 800.0, 600: 2000.0}),
        DistanceCurve(later, {180: 800.0, 600: 1900.0, 900: 2700.0}),
    ]

    assert best_efforts(curves) == [
        RunEffort(180, 800.0, later),
        RunEffort(600, 2000.0, earlier),
        RunEffort(900, 2700.0, later),
    ]


def test_the_period_is_the_last_90_days_ending_today() -> None:
    curves = [DistanceCurve(DAY - timedelta(days=n), {180: 1.0}) for n in (0, 89, 90)]

    assert [c.day for c in in_last_90_days(curves, DAY)] == [DAY, DAY - timedelta(days=89)]


def run(
    *,
    indoor: bool | None = False,
    factor: float | None = 1.0,
    flat: dict[int, float] | None = None,
    day: date = DAY,
) -> RunCurves:
    return RunCurves(day, indoor, factor, {180: 700.0}, flat)


def test_recorded_efforts_count_on_outdoor_runs_flat_enough_both_ends_included() -> None:
    runs = [
        run(factor=0.98),
        run(factor=1.02),
        run(factor=0.9799),
        run(factor=1.0201),
        run(factor=None),
        run(indoor=True),
        run(indoor=None),
    ]

    chosen = curves_for("recorded_flat", runs)

    assert len(chosen) == 3
    assert all(c.best == {180: 700.0} for c in chosen)


def test_flat_equivalent_efforts_count_on_every_outdoor_run_that_has_them() -> None:
    runs = [
        run(factor=1.4, flat={180: 900.0}),
        run(factor=None, flat=None),
        run(indoor=True, flat={180: 950.0}),
        run(indoor=None, flat={180: 920.0}),
    ]

    assert [c.best for c in curves_for("flat_equivalent", runs)] == [{180: 900.0}, {180: 920.0}]


def test_a_day_is_assessed_from_its_own_90_days() -> None:
    def curve(speed: float) -> dict[int, float]:
        return {s: speed * s for s in THREE_TO_THIRTY}

    runs = [
        RunCurves(DAY - timedelta(days=120), False, 1.0, curve(5.0), curve(5.0)),
        RunCurves(DAY - timedelta(days=10), False, 1.0, curve(4.0), curve(4.0)),
        RunCurves(DAY - timedelta(days=5), False, 1.3, curve(3.0), curve(4.5)),
    ]

    recorded = assess_on("recorded_flat", runs, DAY, 260)
    flat = assess_on("flat_equivalent", runs, DAY, 260)

    assert (recorded.pace, recorded.verdict) == (250, "faster")
    assert (flat.pace, flat.verdict) == (222, "faster")
    assert assess_on("recorded_flat", runs, DAY - timedelta(days=11), 260).verdict == "no_fit"


@pytest.mark.parametrize(
    ("efforts", "case"),
    [
        ([], "no_efforts"),
        (line(4.0, 100.0, (180, 900)), "too_few_durations"),
        # Fewer durations comes first, whatever else holds.
        (line(4.0, 100.0, (420, 600)), "too_few_durations"),
        (line(4.0, 100.0, (420, 600, 900)), "shortest_too_long"),
        # The shortest comes before the longest.
        (line(4.0, 100.0, (420, 480, 600)), "shortest_too_long"),
        (line(4.0, 100.0, (180, 300, 720)), "longest_too_short"),
        (line(0.0, 540.0, (180, 600, 900)), "not_above_zero"),
    ],
)
def test_a_day_without_a_fit_says_why_under_the_first_reason(
    efforts: list[RunEffort], case: str
) -> None:
    assert fit_or_why(efforts) == case
    found = assess(efforts, 250)
    assert (found.verdict, found.no_fit, found.fit) == ("no_fit", case, None)


def test_an_assessment_with_a_fit_has_no_reason() -> None:
    assert assess(line(4.0, 100.0, THREE_TO_THIRTY), 250).no_fit is None
    assert assess(line(4.0, 100.0, THREE_TO_THIRTY), None).no_fit is None


def test_every_case_of_no_fit_has_its_own_fixed_sentence_naming_no_value() -> None:
    assert set(NO_FIT_SENTENCES) == set(NO_FITS)
    assert len(set(NO_FIT_SENTENCES.values())) == len(NO_FITS)
    # The limits as the sentences name them: 3 durations, 6 and 15 minutes.
    assert (MINIMUM_DURATIONS, SHORTEST_AT_MOST, LONGEST_AT_LEAST) == (3, 360, 900)
    assert "fewer than 3 of the durations" in NO_FIT_SENTENCES["too_few_durations"]
    assert "longer than 6 minutes" in NO_FIT_SENTENCES["shortest_too_long"]
    assert "lasts 15 minutes" in NO_FIT_SENTENCES["longest_too_short"]


def test_the_athletes_way_is_hill_corrected_on_every_outdoor_run() -> None:
    # Decided by the athlete on 2026-12-21.
    assert WAY == "flat_equivalent"


def test_only_a_faster_pace_or_a_candidate_may_be_taken() -> None:
    assert MAY_BE_TAKEN == ("candidate", "faster")
    assert MARGIN_SHARE == 0.02
