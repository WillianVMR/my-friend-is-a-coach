"""Which load an activity brings (spec 8.9), and which thresholds a load of ours uses (spec 8.5).

Every number is made up.
"""

from datetime import UTC, date, datetime

import pytest

from app.athlete.compute import MODEL_VERSION
from app.athlete.load import (
    Brought,
    LoadFtp,
    LoadHeartRates,
    LoadPace,
    ZoneLthr,
    heart_rate_sport,
    load_brought,
    load_ftp,
    load_heart_rates,
    load_pace,
    zone_lthr,
)
from app.athlete.thresholds import Confirmed

DAY = date(2026, 6, 10)


def ftp(value: float, valid_from: date, confirmed_on: date) -> Confirmed:
    return Confirmed(
        value=value,
        valid_from=valid_from,
        source="manual",
        confirmed_at=datetime(confirmed_on.year, confirmed_on.month, confirmed_on.day, tzinfo=UTC),
    )


def test_our_load_is_brought_when_the_current_formulas_produced_it() -> None:
    brought = load_brought(
        sport="bike",
        ours=61.5,
        model_version=MODEL_VERSION,
        intervals=64,
        pace_source=None,
        hr_source=None,
    )

    assert brought == Brought(load=61.5, source="ours")


def test_without_a_load_of_ours_intervals_icus_is_brought() -> None:
    # Looked at by the current formulas, which found no power to compute from.
    brought = load_brought(
        sport="bike",
        ours=None,
        model_version=MODEL_VERSION,
        intervals=40,
        pace_source=None,
        hr_source=None,
    )

    assert brought == Brought(load=40.0, source="intervals")
    assert isinstance(brought.load, float)


def test_a_load_from_older_formulas_gives_way_to_intervals_icus() -> None:
    brought = load_brought(
        sport="bike",
        ours=61.5,
        model_version=MODEL_VERSION - 1,
        intervals=64,
        pace_source=None,
        hr_source=None,
    )

    assert brought == Brought(load=64.0, source="intervals")


def test_a_load_from_older_formulas_is_not_brought_on_its_own() -> None:
    assert (
        load_brought(
            sport="bike",
            ours=61.5,
            model_version=MODEL_VERSION - 1,
            intervals=None,
            pace_source=None,
            hr_source=None,
        )
        is None
    )


def test_an_activity_with_no_load_from_either_side_brings_none() -> None:
    assert (
        load_brought(
            sport="bike",
            ours=None,
            model_version=None,
            intervals=None,
            pace_source=None,
            hr_source=None,
        )
        is None
    )


@pytest.mark.parametrize("sport", ["run", "swim"])
@pytest.mark.parametrize("version", [None, MODEL_VERSION - 1, MODEL_VERSION])
def test_a_load_of_ours_on_the_athletes_own_threshold_is_brought_whatever_the_formulas_version(
    sport: str, version: int | None
) -> None:
    # It needs no streams, so nothing waits for them to be computed.
    assert load_brought(
        sport=sport,
        ours=55.0,
        model_version=version,
        intervals=40,
        pace_source="ours",
        hr_source=None,
    ) == Brought(load=55.0, source="ours")


def test_a_swim_on_the_athletes_css_brings_ours() -> None:
    assert load_brought(
        sport="swim",
        ours=55.0,
        model_version=None,
        intervals=40,
        pace_source="ours",
        hr_source=None,
    ) == Brought(load=55.0, source="ours")


@pytest.mark.parametrize("sport", ["run", "swim"])
@pytest.mark.parametrize("version", [None, MODEL_VERSION])
def test_a_load_of_ours_on_intervals_icus_threshold_gives_way_to_intervals_icus(
    sport: str, version: int | None
) -> None:
    # Stored and compared, never counted (the athlete's decision of 2026-12-07).
    assert load_brought(
        sport=sport,
        ours=55.0,
        model_version=version,
        intervals=40,
        pace_source="intervals",
        hr_source=None,
    ) == Brought(load=40.0, source="intervals")


def test_a_swim_on_intervals_icus_css_with_no_load_of_theirs_brings_none() -> None:
    assert (
        load_brought(
            sport="swim",
            ours=55.0,
            model_version=None,
            intervals=None,
            pace_source="intervals",
            hr_source=None,
        )
        is None
    )


@pytest.mark.parametrize("sport", ["run", "swim"])
def test_a_run_or_a_swim_without_a_load_of_ours_brings_intervals_icus(sport: str) -> None:
    assert load_brought(
        sport=sport, ours=None, model_version=None, intervals=40, pace_source=None, hr_source=None
    ) == Brought(load=40.0, source="intervals")


def test_a_rides_load_still_waits_for_the_current_formulas() -> None:
    assert load_brought(
        sport="bike", ours=55.0, model_version=None, intervals=40, pace_source=None, hr_source=None
    ) == Brought(load=40.0, source="intervals")


def test_a_rides_load_on_intervals_icus_ftp_is_still_brought() -> None:
    # A ride's threshold source is its FTP's, which `load_brought` does not
    # look at: ours on Intervals.icu's FTP counts, as before.
    assert load_brought(
        sport="bike",
        ours=61.5,
        model_version=MODEL_VERSION,
        intervals=64,
        pace_source=None,
        hr_source=None,
    ) == Brought(load=61.5, source="ours")


# --- which FTP a ride's load uses -----------------------------------------------------------


def test_without_a_confirmed_ftp_the_load_uses_intervals_icus() -> None:
    assert load_ftp([], DAY, intervals=231) == LoadFtp(ftp=231, source="intervals")


def test_a_confirmed_ftp_holds_from_its_first_day_on() -> None:
    confirmed = [ftp(244, valid_from=DAY, confirmed_on=DAY)]

    assert load_ftp(confirmed, DAY, intervals=231) == LoadFtp(ftp=244, source="ours")
    assert load_ftp(confirmed, date(2026, 9, 1), intervals=231) == LoadFtp(ftp=244, source="ours")
    assert load_ftp(confirmed, date(2026, 6, 9), intervals=231) == LoadFtp(
        ftp=231, source="intervals"
    )


def test_each_ride_gets_the_ftp_in_force_on_its_day() -> None:
    confirmed = [
        ftp(238, valid_from=date(2026, 3, 1), confirmed_on=date(2026, 3, 1)),
        ftp(252, valid_from=date(2026, 5, 1), confirmed_on=date(2026, 5, 1)),
    ]

    assert load_ftp(confirmed, date(2026, 4, 30), intervals=231) == LoadFtp(ftp=238, source="ours")
    assert load_ftp(confirmed, date(2026, 5, 1), intervals=231) == LoadFtp(ftp=252, source="ours")


def test_a_value_confirmed_later_for_an_earlier_day_reaches_the_rides_from_that_day() -> None:
    # It goes by the first day a value holds from, not by when it was confirmed.
    confirmed = [
        ftp(252, valid_from=date(2026, 5, 1), confirmed_on=date(2026, 5, 1)),
        ftp(238, valid_from=date(2026, 3, 1), confirmed_on=date(2026, 6, 1)),
    ]

    assert load_ftp(confirmed, date(2026, 2, 28), intervals=231) == LoadFtp(
        ftp=231, source="intervals"
    )
    assert load_ftp(confirmed, date(2026, 3, 1), intervals=231) == LoadFtp(ftp=238, source="ours")
    assert load_ftp(confirmed, date(2026, 5, 1), intervals=231) == LoadFtp(ftp=252, source="ours")


def test_of_two_values_for_the_same_first_day_the_one_confirmed_last_is_used() -> None:
    confirmed = [
        ftp(245, valid_from=date(2026, 5, 1), confirmed_on=date(2026, 5, 1)),
        ftp(254, valid_from=date(2026, 5, 1), confirmed_on=date(2026, 5, 2)),
    ]

    assert load_ftp(confirmed, DAY, intervals=231) == LoadFtp(ftp=254, source="ours")


def test_the_athletes_ftp_is_used_although_intervals_icu_recorded_none() -> None:
    confirmed = [ftp(244, valid_from=DAY, confirmed_on=DAY)]

    assert load_ftp(confirmed, DAY, intervals=None) == LoadFtp(ftp=244, source="ours")
    assert load_ftp(confirmed, DAY, intervals=0) == LoadFtp(ftp=244, source="ours")


def test_without_an_ftp_from_either_side_the_load_has_none() -> None:
    assert load_ftp([], DAY, intervals=None) is None
    # Intervals.icu's zero is no FTP, and nor is anything below it.
    assert load_ftp([], DAY, intervals=0) is None
    assert load_ftp([], DAY, intervals=-5) is None
    # A value that holds only from a later day is none for this one.
    assert (
        load_ftp([ftp(244, valid_from=date(2026, 7, 1), confirmed_on=DAY)], DAY, intervals=None)
        is None
    )


def test_the_athletes_ftp_comes_back_as_whole_watts() -> None:
    # A confirmed value is stored as a float.
    found = load_ftp([ftp(244.0, valid_from=DAY, confirmed_on=DAY)], DAY, intervals=None)

    assert found is not None
    assert found.ftp == 244
    assert isinstance(found.ftp, int)


# --- which threshold pace a run's or a swim's load uses ------------------------------------


def test_without_a_confirmed_threshold_a_run_uses_intervals_icus_speed_as_a_pace() -> None:
    # 4 m/s is 1000 / 4 = 250 seconds per kilometre.
    assert load_pace("run", [], DAY, intervals=4.0) == LoadPace(pace=250.0, source="intervals")


def test_without_a_confirmed_css_a_swim_uses_intervals_icus_speed_as_a_pace() -> None:
    # 1.2 m/s is 100 / 1.2 = 83.33... seconds per 100 m, unrounded.
    assert load_pace("swim", [], DAY, intervals=1.2) == LoadPace(pace=100 / 1.2, source="intervals")


@pytest.mark.parametrize("sport", ["run", "swim"])
def test_the_athletes_threshold_in_force_on_the_day_is_used(sport: str) -> None:
    confirmed = [
        ftp(245, valid_from=date(2026, 3, 1), confirmed_on=date(2026, 3, 1)),
        # Confirmed later, for an earlier first day: it reaches the days from then on.
        ftp(250, valid_from=date(2026, 2, 1), confirmed_on=date(2026, 6, 1)),
    ]

    assert load_pace(sport, confirmed, date(2026, 1, 31), intervals=4.0) == LoadPace(
        pace=(1000 if sport == "run" else 100) / 4.0, source="intervals"
    )
    assert load_pace(sport, confirmed, date(2026, 2, 1), intervals=4.0) == LoadPace(
        pace=250.0, source="ours"
    )
    assert load_pace(sport, confirmed, DAY, intervals=None) == LoadPace(pace=245.0, source="ours")


@pytest.mark.parametrize("sport", ["run", "swim"])
@pytest.mark.parametrize("intervals", [None, 0.0, -1.5])
def test_without_a_threshold_from_either_side_there_is_none(
    sport: str, intervals: float | None
) -> None:
    assert load_pace(sport, [], DAY, intervals=intervals) is None


@pytest.mark.parametrize("sport", ["bike", "other"])
def test_no_other_sport_has_a_threshold_pace(sport: str) -> None:
    assert load_pace(sport, [ftp(245, DAY, DAY)], DAY, intervals=4.0) is None


# --- a heart-rate load ---------------------------------------------------------------------------


@pytest.mark.parametrize("sport", ["bike", "run", "swim", "other"])
def test_a_heart_rate_load_of_ours_on_the_athletes_own_heart_rates_is_brought(sport: str) -> None:
    assert load_brought(
        sport=sport,
        ours=80.0,
        model_version=MODEL_VERSION,
        intervals=70,
        pace_source=None,
        hr_source="ours",
    ) == Brought(load=80.0, source="ours")


@pytest.mark.parametrize("sport", ["bike", "run", "swim", "other"])
def test_a_heart_rate_load_on_intervals_icus_heart_rates_gives_way_to_intervals_icus(
    sport: str,
) -> None:
    assert load_brought(
        sport=sport,
        ours=80.0,
        model_version=MODEL_VERSION,
        intervals=70,
        pace_source=None,
        hr_source="intervals",
    ) == Brought(load=70.0, source="intervals")


@pytest.mark.parametrize("sport", ["bike", "run", "swim", "other"])
@pytest.mark.parametrize("version", [None, MODEL_VERSION - 1])
def test_a_heart_rate_load_from_older_formulas_gives_way_to_intervals_icus(
    sport: str, version: int | None
) -> None:
    # Unlike a load from pace, it is worked out from a stream.
    assert load_brought(
        sport=sport,
        ours=80.0,
        model_version=version,
        intervals=70,
        pace_source=None,
        hr_source="ours",
    ) == Brought(load=70.0, source="intervals")


def hr(value: float) -> Confirmed:
    return ftp(value, valid_from=date(2026, 3, 1), confirmed_on=date(2026, 3, 1))


@pytest.mark.parametrize(
    ("sport", "whose"),
    [("bike", "bike"), ("run", "run"), ("swim", "swim"), ("other", "bike")],
)
def test_whose_heart_rates_a_sport_reads(sport: str, whose: str) -> None:
    assert heart_rate_sport(sport) == whose


def test_the_athletes_pair_is_used_where_both_hold() -> None:
    assert load_heart_rates(
        [hr(160)], [hr(190)], DAY, intervals_lthr=150.0, intervals_max_hr=185.0, rest=48
    ) == LoadHeartRates(lthr=160.0, max_hr=190.0, rest=48.0, source="ours")


def test_before_the_athletes_pair_holds_intervals_icus_is_used() -> None:
    assert load_heart_rates(
        [hr(160)],
        [hr(190)],
        date(2026, 2, 28),
        intervals_lthr=150.0,
        intervals_max_hr=185.0,
        rest=48,
    ) == LoadHeartRates(lthr=150.0, max_hr=185.0, rest=48.0, source="intervals")


@pytest.mark.parametrize(
    ("lthr", "max_hr"), [([hr(160)], []), ([], [hr(190)])], ids=["only LTHR", "only maximum"]
)
def test_never_one_of_each_side(lthr: list[Confirmed], max_hr: list[Confirmed]) -> None:
    assert load_heart_rates(
        lthr, max_hr, DAY, intervals_lthr=150.0, intervals_max_hr=185.0, rest=48
    ) == LoadHeartRates(lthr=150.0, max_hr=185.0, rest=48.0, source="intervals")
    assert (
        load_heart_rates(lthr, max_hr, DAY, intervals_lthr=150.0, intervals_max_hr=None, rest=48)
        is None
    )


@pytest.mark.parametrize(
    ("intervals_lthr", "intervals_max_hr"),
    [(None, 185.0), (150.0, None), (0.0, 185.0), (150.0, -1.0), (float("nan"), 185.0)],
)
def test_intervals_icus_pair_must_be_whole_and_above_zero(
    intervals_lthr: float | None, intervals_max_hr: float | None
) -> None:
    assert (
        load_heart_rates(
            [],
            [],
            DAY,
            intervals_lthr=intervals_lthr,
            intervals_max_hr=intervals_max_hr,
            rest=48,
        )
        is None
    )


def test_without_a_resting_heart_rate_there_are_none() -> None:
    assert (
        load_heart_rates(
            [hr(160)], [hr(190)], DAY, intervals_lthr=150.0, intervals_max_hr=185.0, rest=None
        )
        is None
    )


def test_a_zone_is_read_against_the_athletes_lthr_of_the_day() -> None:
    held = [hr(160), ftp(165, valid_from=date(2026, 6, 11), confirmed_on=date(2026, 6, 11))]

    # No maximum and no resting heart rate is asked for.
    assert zone_lthr(held, DAY, intervals_lthr=150.0) == ZoneLthr(lthr=160.0, source="ours")
    assert zone_lthr(held, date(2026, 6, 11), intervals_lthr=None) == ZoneLthr(
        lthr=165.0, source="ours"
    )


def test_before_the_athletes_lthr_holds_a_zone_is_read_against_intervals_icus() -> None:
    assert zone_lthr([hr(160)], date(2026, 2, 28), intervals_lthr=150.0) == ZoneLthr(
        lthr=150.0, source="intervals"
    )


@pytest.mark.parametrize("intervals", [None, 0.0, -1.0, float("nan"), float("inf")])
def test_with_no_lthr_from_either_side_there_is_none_for_a_zone(intervals: float | None) -> None:
    assert zone_lthr([], DAY, intervals_lthr=intervals) is None
