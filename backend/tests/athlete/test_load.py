"""Which load an activity brings to whatever sums load (spec 8.9). Every number is made up."""

from app.athlete.compute import MODEL_VERSION
from app.athlete.load import Brought, load_brought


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
