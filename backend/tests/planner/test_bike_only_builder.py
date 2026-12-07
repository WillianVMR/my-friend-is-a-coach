"""The week builder keeps to the bike in a file of three sports (steps 6 and 7 of stage 3).

The shipped Polarized file holds runs and swims since step 7 of stage 3 (spec
9.3), and the week builder plans the bike alone by default; since step 9 it
plans runs and swims only for a week planned with them (`WeekInputs.sports`),
and the reference cyclist's weeks are planned for the bike alone. So a file of
three sports must plan the same weeks as its bike alone: the reference cyclist
(spec 11.3, `tests.planner.reference`) on the shipped file, with its run and
swim templates and `per_sport_max` naming the three sports, gets every week of
the plan that the same file narrowed to the bike gives. Its run fill is
outdoors, as the cyclist's easy rides are, so the builder meets it.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from tests.methodology.documents import write
from tests.planner import reference

FILE = "polarized_80_20.yaml"


def bike_alone() -> dict[str, Any]:
    """The shipped file's document with its runs and swims taken out."""
    data: dict[str, Any] = yaml.safe_load((INSTALLED_DIR / FILE).read_text(encoding="utf-8"))
    data["sports"] = ["bike"]
    data["key_sessions"]["per_sport_max"] = {"bike": data["key_sessions"]["per_sport_max"]["bike"]}
    for block in ("key_sessions", "fill_sessions"):
        data[block]["templates"] = [t for t in data[block]["templates"] if t["sport"] == "bike"]
    data["fill_sessions"]["long_session"] = {"bike": data["fill_sessions"]["long_session"]["bike"]}
    return data


def test_the_shipped_file_of_three_sports_plans_the_reference_cyclists_weeks_as_its_bike_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shipped = reference.polarized().methodology
    assert shipped.sports == ("bike", "run", "swim")
    assert {t.sport for t in shipped.key_sessions.templates} == {"bike", "run", "swim"}
    assert {t.sport for t in shipped.fill_sessions.templates} == {"bike", "run", "swim"}
    assert set(shipped.key_sessions.per_sport_max) == {"bike", "run", "swim"}
    three_sports = [reference._week_data(one) for one in reference.plan()]

    narrowed = load_file(write(tmp_path, bike_alone(), FILE))
    assert narrowed.methodology.sports == ("bike",)
    assert narrowed.methodology.key_sessions.per_week == shipped.key_sessions.per_week

    def the_bike_alone() -> LoadedMethodology:
        return narrowed

    # Every step of the reference plan reads the file through `polarized`;
    # the plan is built anew, past its cache.
    monkeypatch.setattr(reference, "polarized", the_bike_alone)
    planned = reference.plan.__wrapped__()

    assert all(one.inputs.methodology is narrowed for one in planned)
    # Sessions, loads, what limited the easy riding, the targets and the
    # ceilings: every week alike.
    assert [reference._week_data(one) for one in planned] == three_sports
    assert all(
        session.sport == "bike"
        for one in reference.plan()
        for session in reference._built(one).week.sessions
    )
