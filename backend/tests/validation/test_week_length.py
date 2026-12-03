"""A fill template's duration bounds: S-LENGTH (spec 9.2, 11.1).

The made-up file (`tests.methodology.documents`) has two fill templates: an
easy ride on the trainer, `bike_made_up_easy_trainer`, of 45 min to 1 h 30 min,
and one outdoors, `bike_made_up_easy_outdoor`, of 1 h to 3 h. Every number is
made up.
"""

from dataclasses import replace
from datetime import time
from pathlib import Path
from typing import Any

import pytest

from app.planner.model import PlannedSession
from tests.methodology.documents import ftp
from tests.validation.weeks import (
    HOUR,
    TUESDAY,
    by_heart_rate,
    check,
    context,
    high,
    low,
    methodology,
    planned,
    ride,
)

SIX = time(6, 0)
TRAINER = "bike_made_up_easy_trainer"


def of(template_id: str, session: PlannedSession) -> PlannedSession:
    return replace(session, template_id=template_id)


@pytest.mark.parametrize("seconds", [2_700, 5_400])  # 45 min and 1 h 30 min
def test_a_session_exactly_on_its_templates_least_or_most_passes(
    tmp_path: Path, seconds: int
) -> None:
    week = planned(of(TRAINER, ride(low(seconds), day=TUESDAY)))

    assert check(week, context(methodology(tmp_path)), "S-LENGTH") == []


def test_a_session_one_second_under_its_templates_least_is_too_short(tmp_path: Path) -> None:
    # 45 min less a second is 2,699 s, 2,699 / 60 min; the least 2,700 / 60 = 45 min.
    week = planned(of(TRAINER, ride(low(2_699), day=TUESDAY)))

    assert check(week, context(methodology(tmp_path)), "S-LENGTH") == [
        ("below_min", TUESDAY, SIX, 2_699 / 60, 45.0)
    ]


def test_a_session_one_second_over_its_templates_most_is_too_long(tmp_path: Path) -> None:
    # 1 h 30 min and a second is 5,401 s, 5,401 / 60 min; the most 5,400 / 60 = 90 min.
    week = planned(of(TRAINER, ride(low(5_401), day=TUESDAY)))

    assert check(week, context(methodology(tmp_path)), "S-LENGTH") == [
        ("above_max", TUESDAY, SIX, 5_401 / 60, 90.0)
    ]


def test_each_session_is_held_to_its_own_template(tmp_path: Path) -> None:
    # 50 min outdoors is under that template's 1 h, and within the trainer's
    # 45 min to 1 h 30 min: 3,000 / 60 = 50 min, the least 3,600 / 60 = 60 min.
    week = planned(
        of(
            "bike_made_up_easy_outdoor",
            ride(by_heart_rate(3_000), day=TUESDAY, environment="outdoor"),
        )
    )

    assert check(week, context(methodology(tmp_path)), "S-LENGTH") == [
        ("below_min", TUESDAY, SIX, 3_000 / 60, 60.0)
    ]


@pytest.mark.parametrize("seconds", [60, 5 * HOUR])
def test_a_session_of_another_template_is_not_checked_whatever_its_length(
    tmp_path: Path, seconds: int
) -> None:
    week = planned(
        # A session made by hand, of a template the file does not have.
        ride(low(seconds), day=TUESDAY),
        # A key session, of a key template of the file.
        of(
            "bike_made_up_intervals",
            ride(high(seconds), day=TUESDAY, start=time(18, 0), key=True, category="high"),
        ),
    )

    assert check(week, context(methodology(tmp_path)), "S-LENGTH") == []


def test_the_bounds_are_the_weeks_own_phases(tmp_path: Path) -> None:
    # The build phase replaces the fill templates with one trainer ride of
    # 30 min to 1 h, under the same id. 40 min, 2,400 / 60 min, is within the
    # build's bounds and under the base's least of 45 min.
    def build_shortens_it(data: dict[str, Any]) -> None:
        data["phases"]["build"] = {
            "weeks": 2,
            "fill_sessions": {
                "templates": [
                    {
                        "id": TRAINER,
                        "name": "Made-up short ride indoors",
                        "description": "An invented short ride on the trainer.",
                        "sport": "bike",
                        "environment": "trainer",
                        "category": "low",
                        "duration": {"min": "30m", "max": "1h"},
                        "target": ftp(0.5, 0.7),
                    }
                ]
            },
        }

    loaded = methodology(tmp_path, build_shortens_it)
    session = of(TRAINER, ride(low(2_400), day=TUESDAY))

    assert check(planned(session, phase="build"), context(loaded), "S-LENGTH") == []
    assert check(planned(session, phase="base"), context(loaded), "S-LENGTH") == [
        ("below_min", TUESDAY, SIX, 2_400 / 60, 45.0)
    ]
