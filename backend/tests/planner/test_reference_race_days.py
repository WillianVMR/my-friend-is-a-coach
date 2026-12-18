"""The reference race days (step B1 of stage 5): `tests.planner.race_days`.

The fixture holds what `race_day` gave for eight made-up events of one made-up athlete,
as the athlete is to read them. A change to the file of numbers or to `race_day` that
moves one of them fails here: write the fixture anew (`race_days.py --write`) only with
the change reviewed.
"""

import json

from tests.planner.race_days import CASES, FIXTURE, fixture_text, shown, stored


def test_the_race_days_are_the_fixtures() -> None:
    assert json.loads(fixture_text()) == stored()


def test_the_fixture_holds_every_case_by_name() -> None:
    assert [one["name"] for one in stored()] == [name for name, _ in CASES]
    assert FIXTURE.name == "reference_race_days.json"


def test_the_tables_for_a_person_hold_every_case() -> None:
    text = shown()

    for name, _ in CASES:
        assert f"## {name}" in text
    assert "accepted by the athlete on 2026-12-18" in text
