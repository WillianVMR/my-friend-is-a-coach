"""A made-up methodology file for tests, and ways to write one and see it refused.

Every name and number here is invented; none is a recommendation. The file is
complete for what this step reads: a test changes one thing in it and expects
that one thing to be refused.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

from app.methodology.errors import MethodologyError
from app.methodology.loader import load_file

FILE_NAME = "made_up.yaml"


def ftp(lo: float, hi: float) -> dict[str, Any]:
    return {"anchor": "ftp", "range": [lo, hi]}


def lthr(lo: float, hi: float, power_lo: float, power_hi: float) -> dict[str, Any]:
    return {"anchor": "lthr", "range": [lo, hi], "power_equivalent": [power_lo, power_hi]}


def document() -> dict[str, Any]:
    """A valid file, as the data YAML reads from it."""
    return {
        "schema_version": 1,
        "id": "made_up",
        "name": "Made-up method",
        "version": 1,
        "summary": "An invented methodology, for tests only.",
        "sports": ["bike"],
        "sources": [
            {
                "title": "An invented book",
                "author": "A. Nobody",
                "year": 2001,
                "url": "https://example.org/invented",
                "supports": "the shares of the three zones",
            },
            {"title": "An invented article", "author": "B. Nobody", "supports": "the rest"},
        ],
        "intensity_distribution": {
            "basis": "time_in_zone",
            "scope": "week",
            "zones": {
                "low": {"target": 0.7, "min": 0.6, "max": 0.8},
                "moderate": {"target": 0.2, "min": 0.1, "max": 0.3},
                "high": {"target": 0.1, "min": 0.05, "max": 0.2},
            },
            "short_week": {"under": "3h", "tolerance": "20m"},
        },
        "key_sessions": {
            "per_week": {"min": 1, "max": 2},
            "per_sport_max": {"bike": 2},
            "templates": [
                {
                    "id": "bike_made_up_intervals",
                    "name": "Made-up intervals",
                    "description": "Invented repeats, longer at each level.",
                    "sport": "bike",
                    "environment": "trainer",
                    "category": "high",
                    "steps": [
                        {"type": "warmup", "duration": "10m", "target": ftp(0.5, 0.6)},
                        {
                            "type": "repeat",
                            "count": {"level": "reps"},
                            "steps": [
                                {
                                    "type": "work",
                                    "duration": {"level": "work"},
                                    "target": ftp(1.0, 1.1),
                                },
                                {"type": "recovery", "duration": "2m", "target": ftp(0.4, 0.5)},
                            ],
                        },
                        {"type": "cooldown", "duration": "5m", "target": ftp(0.5, 0.6)},
                    ],
                    "levels": [{"reps": 3, "work": "3m"}, {"reps": 4, "work": "3m30s"}],
                    "progression": {
                        "strategy": "ladder",
                        "params": {"advance_after": 2, "hold_on_miss": True},
                    },
                },
                {
                    "id": "bike_made_up_tempo",
                    "name": "Made-up tempo",
                    "description": "One invented block at a steady effort.",
                    "sport": "bike",
                    "environment": "trainer",
                    "category": "moderate",
                    "steps": [
                        {"type": "warmup", "duration": "10m", "target": ftp(0.5, 0.6)},
                        {"type": "work", "duration": "20m", "target": ftp(0.8, 0.9)},
                        {"type": "cooldown", "duration": "5m", "target": ftp(0.5, 0.6)},
                    ],
                },
            ],
        },
        "fill_sessions": {
            "templates": [
                {
                    "id": "bike_made_up_easy_trainer",
                    "name": "Made-up easy ride indoors",
                    "description": "An invented easy ride on the trainer.",
                    "sport": "bike",
                    "environment": "trainer",
                    "category": "low",
                    "duration": {"min": "45m", "max": "1h30m"},
                    "target": ftp(0.5, 0.7),
                },
                {
                    "id": "bike_made_up_easy_outdoor",
                    "name": "Made-up easy ride outdoors",
                    "description": "An invented easy ride outside, by heart rate.",
                    "sport": "bike",
                    "environment": "outdoor",
                    "category": "low",
                    "duration": {"min": "1h", "max": "3h"},
                    "target": lthr(0.7, 0.8, 0.55, 0.7),
                },
            ],
            "long_session": {"bike": {"max_share_of_week": 0.4}},
        },
        "progression": {
            "weekly_load": {
                "strategy": "step_cycle",
                "params": {
                    "build_weeks": 2,
                    "recovery_weeks": 1,
                    "increase": 0.05,
                    "recovery_factor": 0.7,
                },
            }
        },
        "phases": {
            "base": {
                "intensity_distribution": {
                    "zones": {"low": {"target": 0.75}, "moderate": {"target": 0.15}}
                },
                "key_sessions": {"per_week": {"min": 1, "max": 1}},
            }
        },
        "constraints": [
            {"rule": "max_hard_days_in_row", "value": 2},
            {"rule": "min_hours_between_key_sessions", "value": 36},
            {"rule": "max_fitness_ramp_per_week", "value": 4},
            {"rule": "max_sessions_per_day", "value": 2},
            {"rule": "key_bike_power_sessions_on_trainer"},
            {"rule": "recovery_week_every", "value": 3},
        ],
    }


class _NoAliases(yaml.SafeDumper):
    # A methodology file holds no anchor or alias, so an object a test uses
    # twice is written out twice.
    def ignore_aliases(self, data: object) -> bool:
        return True


def write(directory: Path, data: object, name: str = FILE_NAME) -> Path:
    path = directory / name
    path.write_text(yaml.dump(data, Dumper=_NoAliases, sort_keys=False), encoding="utf-8")
    return path


def refusal(directory: Path, data: object, name: str = FILE_NAME) -> list[str]:
    """The lines of the error a file holding `data` is refused with."""
    path = write(directory, data, name)
    with pytest.raises(MethodologyError) as refused:
        load_file(path)
    return list(refused.value.lines)
