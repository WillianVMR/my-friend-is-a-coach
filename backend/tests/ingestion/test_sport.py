import pytest

from app.ingestion.sport import clean_text, sport_of


@pytest.mark.parametrize(
    ("activity_type", "sport"),
    [
        ("Ride", "bike"),
        ("VirtualRide", "bike"),
        ("MountainBikeRide", "bike"),
        ("GravelRide", "bike"),
        ("TrackRide", "bike"),
        ("Cyclocross", "bike"),
        ("Run", "run"),
        ("VirtualRun", "run"),
        ("TrailRun", "run"),
        ("Swim", "swim"),
        ("OpenWaterSwim", "swim"),
        # Everything else still counts for load, under "other".
        ("Pilates", "other"),
        ("Kayaking", "other"),
        ("WeightTraining", "other"),
        ("SomethingIntervalsAddsNextYear", "other"),
    ],
)
def test_activity_types_are_grouped_into_sports(activity_type: str, sport: str) -> None:
    # The groups are the ones Intervals.icu's own sport settings use.
    assert sport_of(activity_type) == sport


@pytest.mark.parametrize(
    ("dirty", "clean"),
    [
        ("Zwift", "Zwift"),
        ("ZWIFT \x1b\x19", "ZWIFT"),
        ("ZWIFT N\x0b", "ZWIFT N"),
        ("Morning\x00 ride", "Morning ride"),
        ("  padded  ", "padded"),
        ("Corrida de manhã", "Corrida de manhã"),
        ("line one\nline two", "line one line two"),
        ("\x1b\x19", None),
        ("", None),
        (None, None),
    ],
)
def test_text_from_devices_is_cleaned(dirty: str | None, clean: str | None) -> None:
    # Spec 7.4: device names arrive with stray control characters.
    assert clean_text(dirty) == clean
