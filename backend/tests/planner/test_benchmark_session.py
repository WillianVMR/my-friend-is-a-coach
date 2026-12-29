"""The session of the benchmark ride (`app.planner.sessions.benchmark_session`; step B2).

The shipped ride on a made-up series' FTP of 230 W, among a week's thresholds with an FTP
of 250 W. Worked out by hand from the file, a half going up:

- the warm-up, 10 min at 50 to 60%: 115 to 138 W;
- the steady part, 60 min at 70%: 161 W;
- the cool-down, 5 min at 45 to 55%: 103.5 and 126.5, 104 to 127 W;
- 75 min in all, 4,500 s;
- its load, near (600 x 0.55^4 + 3,600 x 0.70^4 + 300 x 0.50^4) / 4,500 = 0.20845, whose
  square root is 0.45656, x 1.25 h x 100 = 57.07; the 30-second average moves it a little.
"""

from dataclasses import replace
from datetime import date, time

import pytest

from app.methodology.benchmark_rides import shipped
from app.planner.model import PlannedSession, PlannedStep, Snapshot
from app.planner.plan import title_of
from app.planner.sessions import benchmark_session
from app.planner.written import category_of
from app.validation.week import is_long
from tests.planner.week_inputs import polarized
from tests.validation.weeks import PACES

DAY = date(2027, 2, 26)
START = time(7, 0)
ON_THE_SERIES = replace(PACES, ftp=230.0)


def made(snapshot: Snapshot = ON_THE_SERIES) -> PlannedSession:
    return benchmark_session(shipped().ride, snapshot, day=DAY, start=START)


def test_its_steps_are_on_the_series_ftp() -> None:
    session = made()

    assert PACES.ftp == 250.0
    assert session.steps == (
        PlannedStep("warmup", 600, "ftp", (0.50, 0.60), None, (115, 138)),
        PlannedStep("work", 3_600, "ftp", (0.70, 0.70), None, (161, 161)),
        PlannedStep("cooldown", 300, "ftp", (0.45, 0.55), None, (104, 127)),
    )
    assert session.seconds == 4_500
    assert session.snapshot == ON_THE_SERIES
    assert session.load == pytest.approx(57.07, rel=2e-3)
    # A ride's load reads no threshold: the same on any FTP.
    assert session.load == made(PACES).load


def test_it_is_an_easy_ride_on_the_trainer_with_no_level() -> None:
    session = made()

    assert session.template_id == "benchmark_ride"
    assert (session.day, session.start) == (DAY, START)
    assert (session.sport, session.environment) == ("bike", "trainer")
    assert (session.key, session.level, session.reason) == (False, None, "fill")
    assert (session.brick, session.written) == (None, None)
    # Low, by the rule every session the coach writes is given its category with.
    assert session.category == category_of(session.steps) == "low"
    assert not is_long(session, ())


def test_it_is_titled_with_its_files_name() -> None:
    assert title_of(polarized(), made()) == "Benchmark ride"


def test_it_cannot_be_made_without_an_ftp() -> None:
    with pytest.raises(ValueError, match="the benchmark benchmark_ride has a target against ftp"):
        made(replace(PACES, ftp=None))
