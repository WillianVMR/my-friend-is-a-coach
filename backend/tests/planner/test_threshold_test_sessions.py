"""The session of a threshold test (`app.planner.sessions.test_session`, `can_make_test`;
step 16 of stage 3, part 2).

The three shipped tests (`app/methodology/tests/threshold_tests.yaml`), made on a
made-up snapshot: an FTP of 250 W, an LTHR of 160 bpm, a threshold pace of 270 s/km
and a CSS of 100 s/100 m (`PACES`). What each comes to is worked out by hand from the
file:

- `bike_ftp_test_20`: 20 min + 3 x (1 + 1) min + 5 + 5 + 10 + 20 + 15 min = 81 min;
  its all-out 5 minutes at 1.06 to 1.20 of FTP, 265 to 300 W, and its 20-minute time
  trial at 1.05 to 1.10 of FTP, 262.5 to 275 W, the half going up: 263 to 275 W.
- `run_threshold_test_30`: 10 + 10 + 20 + 10 min = 50 min; the two parts of the time
  trial at 1.00 to 1.03 of the threshold pace, 270 / 1.03 = 262.1 to 270 / 1.00: 262
  to 270 s/km, the faster end first.
- `swim_css_test`: 300 + 4 x (25 + 25) + 4 x 100 + 400 + 200 + 100 m = 1,600 m, and
  8 minutes easy between the two time trials. Each step by distance takes its metres
  at the middle of its offsets from the CSS: the warm-up at 111 s/100 m, 333 s; each
  25 m fast at 97.5, 24.375 s, 24 s, each 25 m easy at 111, 27.75 s, 28 s; each 100 m
  at 97.5 s, the half going up, 98 s; the 400 m at 96, 384 s; the 200 m at 94.5,
  189 s; the cool-down at 111, 111 s. In all 333 + 4 x 52 + 4 x 98 + 384 + 480 + 189
  + 111 = 2,097 s. The 400 m time trial at CSS - 6 to CSS - 2, 94 to 98 s/100 m; the
  200 m at CSS - 8 to CSS - 3, 92 to 97 s/100 m.
"""

from dataclasses import replace
from datetime import date, time

import pytest

from app.athlete.markers import Marker
from app.methodology.threshold_tests import ThresholdTest, load_threshold_tests
from app.planner import sessions
from app.planner.load import planned_load
from app.planner.model import PlannedRepeat, PlannedSession, PlannedStep, Snapshot, flat_steps
from tests.validation.weeks import PACES

DAY = date(2027, 2, 26)
START = time(7, 0)
MINUTE = 60


def shipped(marker: Marker) -> ThresholdTest:
    return load_threshold_tests().by_marker[marker]


def made(marker: Marker, snapshot: Snapshot = PACES) -> PlannedSession:
    return sessions.test_session(shipped(marker), day=DAY, start=START, snapshot=snapshot)


def work(steps: tuple[PlannedStep, ...]) -> list[PlannedStep]:
    return [one for one in steps if one.kind == "work"]


@pytest.mark.parametrize("marker", ["ftp", "threshold_pace", "css"])
def test_a_test_session_is_a_key_session_of_category_high_named_by_the_test(
    marker: Marker,
) -> None:
    test = shipped(marker)
    session = made(marker)

    assert session.template_id == test.id
    assert (session.sport, session.environment) == (test.sport, test.environment)
    assert (session.day, session.start) == (DAY, START)
    assert session.level is None
    assert session.key is True
    assert session.reason == "key"
    assert session.category == "high"
    assert session.brick is None
    assert session.snapshot == PACES
    assert session.load == planned_load(test.sport, session.steps, PACES)
    # A test holds no heart rate ceiling.
    assert all(one.hr_ceiling is None for one in flat_steps(session.steps))


def test_the_ftp_test_lasts_81_minutes_and_its_efforts_are_resolved_on_the_ftp() -> None:
    session = made("ftp")

    assert session.seconds == 81 * MINUTE
    efforts = work(flat_steps(session.steps))
    # Three fast minutes in the repeat, the 5 minutes all out, the time trial.
    assert [one.seconds for one in efforts] == [MINUTE, MINUTE, MINUTE, 5 * MINUTE, 20 * MINUTE]
    assert efforts[3].resolved == (265, 300)
    assert efforts[4].resolved == (263, 275)
    # The repeat stays a repeat of three.
    repeats = [one for one in session.steps if isinstance(one, PlannedRepeat)]
    assert [one.count for one in repeats] == [3]


def test_the_run_test_lasts_50_minutes_and_its_time_trial_is_on_the_threshold_pace() -> None:
    session = made("threshold_pace")

    assert session.seconds == 50 * MINUTE
    trial = work(flat_steps(session.steps))
    assert [one.seconds for one in trial] == [10 * MINUTE, 20 * MINUTE]
    assert [one.resolved for one in trial] == [(262, 270), (262, 270)]


def test_the_swim_test_is_1600_metres_and_8_minutes() -> None:
    session = made("css")
    steps = flat_steps(session.steps)

    assert sum(one.metres or 0 for one in steps) == 1_600
    timed = [one for one in steps if one.metres is None]
    assert [one.seconds for one in timed] == [8 * MINUTE]
    assert session.seconds == 2_097
    trials = [one for one in steps if one.metres in (400, 200)]
    assert [(one.metres, one.seconds, one.resolved) for one in trials] == [
        (400, 384, (94, 98)),
        (200, 189, (92, 97)),
    ]


@pytest.mark.parametrize(
    ("marker", "without"),
    [
        ("ftp", {"ftp": None}),
        ("threshold_pace", {"threshold_pace": None}),
        ("css", {"css": None}),
    ],
)
def test_a_test_cannot_be_made_without_its_threshold(
    marker: Marker, without: dict[str, None]
) -> None:
    snapshot = replace(PACES, **without)

    assert not sessions.can_make_test(shipped(marker), snapshot)
    with pytest.raises(ValueError, match=f"the test {shipped(marker).id} has a target"):
        made(marker, snapshot)


@pytest.mark.parametrize("marker", ["ftp", "threshold_pace", "css"])
def test_a_test_needs_no_threshold_but_its_own(marker: Marker) -> None:
    # The marker is the snapshot's field of its threshold.
    nothing = Snapshot(ftp=None, lthr=None)
    alone = replace(nothing, **{marker: getattr(PACES, marker)})

    assert sessions.can_make_test(shipped(marker), alone)
    assert made(marker, alone).template_id == shipped(marker).id


def test_a_swim_test_needs_a_pace_above_zero_at_the_middle_of_its_offsets() -> None:
    # A CSS of 5 s/100 m: the 200 m trial's middle, CSS - 5.5, is not above zero.
    assert not sessions.can_make_test(shipped("css"), replace(PACES, css=5.0))
    with pytest.raises(ValueError, match="no pace above zero"):
        made("css", replace(PACES, css=5.0))


@pytest.mark.parametrize("marker", ["ftp", "threshold_pace", "css"])
def test_a_test_session_is_set_on_other_thresholds_as_any_session(marker: Marker) -> None:
    other = Snapshot(ftp=300.0, lthr=170.0, threshold_pace=240.0, css=90.0)
    session = made(marker)

    assert sessions.can_set(session, other)
    assert sessions.on_thresholds(session, other) == made(marker, other)
    without = replace(other, **{marker: None})
    assert not sessions.can_set(session, without)
