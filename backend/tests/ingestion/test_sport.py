import pytest

from app.athlete.fitness import FITNESS_SHARE
from app.ingestion.sport import clean_text, is_strength, is_virtual, sport_of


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
    ("activity_type", "strength"),
    [("WeightTraining", True), ("Pilates", False), ("Yoga", False), ("Ride", False), (None, False)],
)
def test_strength_is_weight_training_alone(activity_type: str | None, strength: bool) -> None:
    assert is_strength(activity_type) is strength


@pytest.mark.parametrize(
    ("activity_type", "virtual"),
    [
        ("VirtualRide", True),
        ("VirtualRun", True),
        # One we never saw, by the rule and not by a list.
        ("VirtualRow", True),
        ("Ride", False),
        ("Swim", False),
        ("NotVirtual", False),
        ("", False),
        (None, False),
    ],
)
def test_a_virtual_road_is_told_by_how_the_type_starts(
    activity_type: str | None, virtual: bool
) -> None:
    assert is_virtual(activity_type) is virtual


def test_every_type_the_fitness_rule_names_is_strength_and_stays_another_sport() -> None:
    """Fitness keeps a constant of its own; the two cannot drift apart unseen."""
    assert FITNESS_SHARE
    assert all(is_strength(name) and sport_of(name) == "other" for name in FITNESS_SHARE)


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
