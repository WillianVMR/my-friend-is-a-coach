"""Which load an activity brings (spec 8.9), and which FTP a ride's load uses (spec 8.5).

Every number is made up.
"""

from datetime import UTC, date, datetime

from app.athlete.compute import MODEL_VERSION
from app.athlete.load import Brought, LoadFtp, load_brought, load_ftp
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
    brought = load_brought(ours=61.5, model_version=MODEL_VERSION, intervals=64)

    assert brought == Brought(load=61.5, source="ours")


def test_without_a_load_of_ours_intervals_icus_is_brought() -> None:
    # Looked at by the current formulas, which found no power to compute from.
    brought = load_brought(ours=None, model_version=MODEL_VERSION, intervals=40)

    assert brought == Brought(load=40.0, source="intervals")
    assert isinstance(brought.load, float)


def test_a_load_from_older_formulas_gives_way_to_intervals_icus() -> None:
    brought = load_brought(ours=61.5, model_version=MODEL_VERSION - 1, intervals=64)

    assert brought == Brought(load=64.0, source="intervals")


def test_a_load_from_older_formulas_is_not_brought_on_its_own() -> None:
    assert load_brought(ours=61.5, model_version=MODEL_VERSION - 1, intervals=None) is None


def test_an_activity_with_no_load_from_either_side_brings_none() -> None:
    assert load_brought(ours=None, model_version=None, intervals=None) is None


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
