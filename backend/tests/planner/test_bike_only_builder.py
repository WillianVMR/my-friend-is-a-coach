"""The week builder keeps to the bike in a file of three sports (step 6 of stage 3).

The methodology file may now hold runs and swims (spec 9.2), and the plan's
model holds no session of theirs yet. Until it does, a file of three sports
must plan the same weeks as its bike alone: the reference cyclist (spec 11.3,
`tests.planner.reference`) on the Polarized file widened with a run and a swim
key template, a run and a swim fill template, and `per_sport_max` naming the
three sports with `per_week` unchanged, gets every week of the plan the
Polarized file gives. Every number of the run and the swim is invented.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from tests.methodology.documents import css, threshold_pace, write
from tests.planner import reference

FILE = "polarized_80_20.yaml"


def widened() -> dict[str, Any]:
    """The Polarized file's document with a run and a swim beside the bike."""
    data: dict[str, Any] = yaml.safe_load((INSTALLED_DIR / FILE).read_text(encoding="utf-8"))
    data["sports"] = ["bike", "run", "swim"]
    data["key_sessions"]["per_sport_max"] = {"bike": 2, "run": 1, "swim": 1}
    data["key_sessions"]["templates"].extend(
        [
            {
                "id": "run_made_up_tempo",
                "name": "Made-up tempo run",
                "description": "An invented steady run.",
                "sport": "run",
                "environment": "outdoor",
                "category": "moderate",
                "steps": [
                    {"type": "warmup", "duration": "10m", "target": threshold_pace(0.7, 0.8)},
                    {"type": "work", "duration": "20m", "target": threshold_pace(0.9, 0.95)},
                    {"type": "cooldown", "duration": "10m", "target": threshold_pace(0.7, 0.8)},
                ],
            },
            {
                "id": "swim_made_up_sets",
                "name": "Made-up swim sets",
                "description": "Invented sets in the pool, by distance.",
                "sport": "swim",
                "environment": "pool",
                "category": "high",
                "steps": [
                    {"type": "warmup", "distance_m": 400, "target": css(6, 10)},
                    {
                        "type": "repeat",
                        "count": 8,
                        "steps": [
                            {"type": "work", "distance_m": 100, "target": css(-3, 0)},
                            {"type": "recovery", "duration": "20s", "target": css(10, 15)},
                        ],
                    },
                    {"type": "cooldown", "distance_m": 200, "target": css(8, 12)},
                ],
            },
        ]
    )
    data["fill_sessions"]["templates"].extend(
        [
            {
                # Outdoors, as the cyclist's easy rides are, so the builder meets it.
                "id": "run_made_up_easy",
                "name": "Made-up easy run",
                "description": "An invented easy run outside.",
                "sport": "run",
                "environment": "outdoor",
                "category": "low",
                "duration": {"min": "30m", "max": "1h"},
                "target": threshold_pace(0.65, 0.75),
            },
            {
                "id": "swim_made_up_easy",
                "name": "Made-up easy swim",
                "description": "An invented easy swim in the pool.",
                "sport": "swim",
                "environment": "pool",
                "category": "low",
                "duration": {"min": "20m", "max": "45m"},
                "target": css(5, 10),
            },
        ]
    )
    return data


def test_a_file_of_three_sports_plans_the_reference_cyclists_weeks_as_the_bike_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    loaded = load_file(write(tmp_path, widened(), FILE))
    assert loaded.methodology.sports == ("bike", "run", "swim")
    assert loaded.methodology.key_sessions.per_week == (
        reference.polarized().methodology.key_sessions.per_week
    )
    bike_alone = [reference._week_data(one) for one in reference.plan()]

    def three_sports() -> LoadedMethodology:
        return loaded

    # Every step of the reference plan reads the file through `polarized`;
    # the plan is built anew, past its cache.
    monkeypatch.setattr(reference, "polarized", three_sports)
    planned = reference.plan.__wrapped__()

    assert all(one.inputs.methodology is loaded for one in planned)
    # Sessions, loads, what limited the easy riding, the targets and the
    # ceilings: every week alike.
    assert [reference._week_data(one) for one in planned] == bike_alone
    assert all(
        session.sport == "bike"
        for one in planned
        for session in reference._built(one).week.sessions
    )
