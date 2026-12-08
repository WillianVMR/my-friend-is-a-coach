"""The preview of a change to a week (spec 12.2, step 11 of stage 3).

A made-up week of the made-up file of three sports (`tests.methodology.documents`),
in its base phase, from Monday 23 to Sunday 29 November 2026. Every session is
written out by hand with a load of its own (the preview reads a load, it never
works one out), and every figure of a side is worked out by hand beside its test.

Each day has two windows for any sport, 06:00 to 08:00 and 17:00 to 20:00.
"""

import dataclasses
import hashlib
import math
from datetime import date, time
from typing import Any
from uuid import UUID

import pytest

from app.athlete.availability import Limits, Window
from app.athlete.week import Week, week_of
from app.editing.commands import Held
from app.editing.preview import Checked, changed, preview, side, token
from app.methodology.loader import LoadedMethodology, load_file
from app.planner.model import PlannedRepeat, PlannedSession, PlannedStep, Snapshot
from app.planner.targets import resolve
from app.planner.zones import TimeInZones
from app.validation.violation import Where, violation
from app.validation.week import WeekContext
from tests.methodology.documents import three_sports, write

MONDAY = date(2026, 11, 23)
TUESDAY = date(2026, 11, 24)
WEDNESDAY = date(2026, 11, 25)
THURSDAY = date(2026, 11, 26)
SATURDAY = date(2026, 11, 28)
SUNDAY = date(2026, 11, 29)
WEEK = week_of(MONDAY)

SNAPSHOT = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=100.0)
WINDOWS = {
    day: (Window(time(6, 0), time(8, 0), None), Window(time(17, 0), time(20, 0), None))
    for day in WEEK.days
}
FITNESS_BEFORE = 40.0
FATIGUE_BEFORE = 50.0

TOLERANCE = 1e-9


@pytest.fixture(scope="module")
def three(tmp_path_factory: pytest.TempPathFactory) -> LoadedMethodology:
    return load_file(write(tmp_path_factory.mktemp("three_sports"), three_sports()))


@pytest.fixture(scope="module")
def checked(three: LoadedMethodology) -> Checked:
    return Checked(
        context=WeekContext(
            methodology=three,
            windows=WINDOWS,
            limits=Limits(max_sessions_per_day=2, weekly_minutes_max=None),
            fitness_before=FITNESS_BEFORE,
        ),
        week=WEEK,
        phase="base",
        fatigue_before=FATIGUE_BEFORE,
        sports=("bike", "run", "swim"),
    )


def step(seconds: int, anchor: str, low: float, high: float, kind: str = "work") -> PlannedStep:
    """A step whose resolved target is what `resolve` gives against `SNAPSHOT`, as the
    week builder stores one: the numbers of each step are worked out by hand in
    `test_the_made_up_steps_are_resolved_against_the_snapshot`."""
    resolved = resolve(anchor, (low, high), SNAPSHOT)  # type: ignore[arg-type]
    assert resolved is not None
    return PlannedStep(
        kind=kind,  # type: ignore[arg-type]
        seconds=seconds,
        anchor=anchor,  # type: ignore[arg-type]
        range=(low, high),
        power_equivalent=None,
        resolved=resolved,
    )


def session(
    day: date,
    start: time,
    sport: str,
    environment: str,
    steps: tuple[PlannedStep | PlannedRepeat, ...],
    load: float,
    *,
    template_id: str = "made_up",
    key: bool = False,
    reason: str = "fill",
    category: str = "low",
) -> PlannedSession:
    return PlannedSession(
        day=day,
        start=start,
        sport=sport,  # type: ignore[arg-type]
        environment=environment,  # type: ignore[arg-type]
        template_id=template_id,
        level=None,
        key=key,
        reason=reason,  # type: ignore[arg-type]
        category=category,  # type: ignore[arg-type]
        steps=steps,
        load=load,
        snapshot=SNAPSHOT,
    )


def held(number: int, planned: PlannedSession, status: str = "planned") -> Held:
    return Held(
        id=UUID(int=number),
        session=planned,
        title="A made-up title",
        origin="engine",
        locked=False,
        status=status,  # type: ignore[arg-type]
    )


# Monday 05:00, a swim of 1,800 s at CSS + 8 to 12 s (middle 10 s, slower than
# CSS + 6 s: low), load 20. It starts before the morning window: outside_window.
SWIM = held(1, session(MONDAY, time(5, 0), "swim", "pool", (step(1_800, "css", 8, 12),), 20.0))
# Tuesday 18:00, a run of 2,400 s at 0.65 to 0.75 of threshold speed (middle
# 0.70, up to 0.88: low), load 30.
RUN = held(
    2,
    session(
        TUESDAY, time(18, 0), "run", "treadmill", (step(2_400, "threshold_pace", 0.65, 0.75),), 30.0
    ),
)
# Wednesday 07:00, the key ride, load 60: a warm-up of 600 s at 0.5 to 0.6 of FTP
# (low), three times 300 s at 1.05 to 1.15 (middle 1.10, above 1.00: high) and
# 300 s at 0.5 to 0.6 (low), a cool-down of 600 s (low). 600 + 3 x 600 + 600 =
# 3,000 s: 900 high, 2,100 low.
KEY = held(
    3,
    session(
        WEDNESDAY,
        time(7, 0),
        "bike",
        "trainer",
        (
            step(600, "ftp", 0.5, 0.6, "warmup"),
            PlannedRepeat(
                count=3,
                steps=(
                    step(300, "ftp", 1.05, 1.15),
                    step(300, "ftp", 0.5, 0.6, "recovery"),
                ),
            ),
            step(600, "ftp", 0.5, 0.6, "cooldown"),
        ),
        60.0,
        key=True,
        reason="key",
        category="high",
    ),
)
# Thursday 18:00, an easy ride of 3,600 s, load 40: skipped, listed, adds nothing.
SKIPPED = held(
    4,
    session(THURSDAY, time(18, 0), "bike", "trainer", (step(3_600, "ftp", 0.6, 0.7),), 40.0),
    "skipped",
)
# Saturday 06:00, the long ride of 5,400 s at 0.6 to 0.7 of FTP (low), load 70.
LONG = held(
    5,
    session(
        SATURDAY,
        time(6, 0),
        "bike",
        "outdoor",
        (step(5_400, "ftp", 0.6, 0.7),),
        70.0,
        reason="long",
    ),
)
# Sunday 07:00, a run of 1,800 s at 0.90 to 0.96 of threshold speed (middle
# 0.93, above 0.88 and up to 1.00: moderate), load 25.
STEADY = held(
    6,
    session(
        SUNDAY, time(7, 0), "run", "outdoor", (step(1_800, "threshold_pace", 0.9, 0.96),), 25.0
    ),
)
# Sunday 18:00, an easy ride of 3,600 s, load 40: deleted, shown nowhere.
DELETED = held(
    7,
    session(SUNDAY, time(18, 0), "bike", "trainer", (step(3_600, "ftp", 0.6, 0.7),), 40.0),
    "deleted",
)

# Given out of order: the side lists them by day and start.
GIVEN = (LONG, DELETED, RUN, SKIPPED, SWIM, STEADY, KEY)


def _resolved(held: Held) -> list[tuple[int, int]]:
    return [
        one.resolved
        for item in held.session.steps
        for one in (item.steps if isinstance(item, PlannedRepeat) else (item,))
    ]


def test_the_made_up_steps_are_resolved_against_the_snapshot() -> None:
    # Against SNAPSHOT (FTP 250, threshold pace 270 s/km, CSS 100 s/100 m), each
    # end to the nearest whole number, a half going up (spec 10.2 step 7):
    # CSS + 8 and + 12 = 108, 112; 270 / 0.75 = 360 and 270 / 0.65 = 415.38 -> 415;
    # 250 x 0.5 = 125, x 0.6 = 150, x 1.05 = 262.5 -> 263, x 1.15 = 287.5 -> 288,
    # x 0.7 = 175; 270 / 0.96 = 281.25 -> 281 and 270 / 0.9 = 300.
    assert _resolved(SWIM) == [(108, 112)]
    assert _resolved(RUN) == [(360, 415)]
    assert _resolved(KEY) == [(125, 150), (263, 288), (125, 150), (125, 150)]
    assert _resolved(SKIPPED) == [(150, 175)]
    assert _resolved(LONG) == [(150, 175)]
    assert _resolved(STEADY) == [(281, 300)]


def test_the_made_up_week_breaks_three_rules_and_no_target(checked: Checked) -> None:
    # Low's share is above its max (worked out below), the swim starts before the
    # morning window, and the long ride outdoors is by power, not heart rate.
    # Every target is the snapshot's, so S-TARGET finds nothing.
    found = side(GIVEN, checked).violations

    assert [(one.invariant, one.case, one.where) for one in found] == [
        ("W-DIST", "low_above_max", Where(week_first_day=MONDAY)),
        outside(MONDAY, time(5, 0)),
        (
            "S-ENV",
            "outdoor_not_by_heart_rate",
            Where(week_first_day=MONDAY, day=SATURDAY, start=time(6, 0)),
        ),
    ]


def test_a_side_lists_every_session_not_deleted_by_day_and_start(checked: Checked) -> None:
    assert side(GIVEN, checked).sessions == (SWIM, RUN, KEY, SKIPPED, LONG, STEADY)


def test_sessions_on_one_day_and_start_keep_the_order_given(checked: Checked) -> None:
    one = held(11, dataclasses.replace(RUN.session, day=THURSDAY))
    other = held(12, dataclasses.replace(STEADY.session, day=THURSDAY, start=time(18, 0)))
    later = held(13, dataclasses.replace(STEADY.session, day=THURSDAY, start=time(19, 0)))

    assert side((later, other, one), checked).sessions == (other, one, later)
    assert side((later, one, other), checked).sessions == (one, other, later)


def test_a_side_adds_up_the_sessions_that_stand(checked: Checked) -> None:
    found = side(GIVEN, checked)

    # Standing: the swim, the run, the key ride, the long ride and the steady run.
    # 20 + 30 + 60 + 70 + 25 = 205; 1,800 + 2,400 + 3,000 + 5,400 + 1,800 = 14,400 s.
    assert found.load == pytest.approx(205.0, abs=TOLERANCE)
    assert found.seconds == 14_400
    # Bike 3,000 + 5,400 = 8,400 s, 60 + 70 = 130, 8,400 / 14,400 = 7 / 12; run
    # 2,400 + 1,800 = 4,200 s, 30 + 25 = 55, 4,200 / 14,400 = 7 / 24; swim 1,800 s,
    # 20, 1,800 / 14,400 = 1 / 8.
    assert [(one.sport, one.seconds, one.load) for one in found.by_sport] == [
        ("bike", 8_400, 130.0),
        ("run", 4_200, 55.0),
        ("swim", 1_800, 20.0),
    ]
    assert [one.share for one in found.by_sport] == pytest.approx(
        [7 / 12, 7 / 24, 1 / 8], abs=TOLERANCE
    )


def test_a_side_has_the_seconds_in_each_zone_against_the_phase(checked: Checked) -> None:
    found = side(GIVEN, checked)

    # Low: the swim 1,800, the run 2,400, the key ride's 2,100, the long ride 5,400
    # = 11,700. Moderate: the steady run's 1,800. High: the key ride's 900.
    assert found.zones == TimeInZones(low=11_700, moderate=1_800, high=900)
    # Shares of 14,400 s: 11,700 / 14,400 = 0.8125, 1,800 / 14,400 = 0.125, 900 /
    # 14,400 = 0.0625. The base phase of the file sets low's target to 0.75 and
    # moderate's to 0.15, its bounds kept from the file: low 0.6 to 0.8, moderate
    # 0.1 to 0.3, high 0.1 within 0.05 to 0.2. The week is 4 h, not under the short
    # week's 3 h, so no tolerance: low's 0.8125 is above its 0.8.
    assert found.shares is not None
    assert [(one.zone, one.seconds) for one in found.shares] == [
        ("low", 11_700),
        ("moderate", 1_800),
        ("high", 900),
    ]
    assert [one.share for one in found.shares] == pytest.approx([0.8125, 0.125, 0.0625])
    assert [one.target for one in found.shares] == pytest.approx([0.75, 0.15, 0.1])
    assert [one.min for one in found.shares] == pytest.approx([0.6, 0.1, 0.05])
    assert [one.max for one in found.shares] == pytest.approx([0.8, 0.3, 0.2])
    assert [one.verdict for one in found.shares] == ["above_max", "within", "within"]


def test_a_side_projects_fitness_fatigue_and_form_to_the_sunday(checked: Checked) -> None:
    found = side(GIVEN, checked)

    # Spec 8.6: x_t = x_{t-1} + (load_t - x_{t-1}) * k, k = 1 - e^(-1/42) for
    # fitness and 1 - e^(-1/7) for fatigue, form = fitness - fatigue of the day.
    # Day loads Monday to Sunday: 20, 30, 60, 0 (the skipped ride), 0, 70, 25.
    # Unrolled over seven days, x_7 = x_0 r^7 + sum of load_i k r^(7 - i), r = 1 - k.
    loads = [20.0, 30.0, 60.0, 0.0, 0.0, 70.0, 25.0]

    def unrolled(start: float, days: int) -> float:
        k = 1 - math.exp(-1 / days)
        r = 1 - k
        return start * r**7 + sum(load * k * r ** (6 - i) for i, load in enumerate(loads))

    # Worked out by hand: k = 0.0235283133 and 0.1331221002; fitness from 40 is
    # 38.3737153777, fatigue from 50 is 37.3955872856, form 0.9781280921.
    assert unrolled(FITNESS_BEFORE, 42) == pytest.approx(38.3737153777, abs=1e-9)
    assert unrolled(FATIGUE_BEFORE, 7) == pytest.approx(37.3955872856, abs=1e-9)
    assert found.fitness == pytest.approx(unrolled(FITNESS_BEFORE, 42), abs=TOLERANCE)
    assert found.fatigue == pytest.approx(unrolled(FATIGUE_BEFORE, 7), abs=TOLERANCE)
    assert found.form == pytest.approx(0.9781280921, abs=1e-9)
    assert found.form == found.fitness - found.fatigue


def test_a_week_with_nothing_standing_decays(checked: Checked) -> None:
    found = side((SKIPPED, DELETED), checked)

    # No load: 40 e^(-7/42) = 33.8592689956 and 50 e^(-1) = 18.3939720586.
    assert found.load == 0.0
    assert found.seconds == 0
    # Each of the plan's sports, at zeros.
    assert [(one.sport, one.seconds, one.load, one.share) for one in found.by_sport] == [
        ("bike", 0, 0.0, 0.0),
        ("run", 0, 0.0, 0.0),
        ("swim", 0, 0.0, 0.0),
    ]
    assert found.zones == TimeInZones(low=0, moderate=0, high=0)
    assert found.shares is None
    assert found.fitness == pytest.approx(33.8592689956, abs=1e-9)
    assert found.fatigue == pytest.approx(18.3939720586, abs=1e-9)
    assert found.sessions == (SKIPPED,)
    assert all(one.where.start is None for one in found.violations)


def outside(day: date, start: time) -> tuple[str, str, Where]:
    return ("S-WINDOW", "outside_window", Where(week_first_day=MONDAY, day=day, start=start))


def test_a_rule_broken_by_the_change_is_new_and_one_broken_before_is_not(
    checked: Checked,
) -> None:
    # The run moved from Tuesday 18:00 to Tuesday 12:00, between the two windows.
    moved = dataclasses.replace(RUN, session=dataclasses.replace(RUN.session, start=time(12, 0)))
    after = tuple(moved if one is RUN else one for one in GIVEN)

    found = preview(GIVEN, after, checked)

    marked: dict[tuple[str, str, Where], bool] = {
        (one.invariant, one.case, one.where): new
        for one, new in zip(found.after.violations, found.new, strict=True)
    }
    assert marked[outside(TUESDAY, time(12, 0))] is True
    # The swim at 05:00 was outside its windows before the change too.
    assert marked[outside(MONDAY, time(5, 0))] is False
    before = {(one.invariant, one.case, one.where) for one in found.before.violations}
    assert outside(MONDAY, time(5, 0)) in before
    assert outside(TUESDAY, time(12, 0)) not in before
    # Moving the run changes no sum.
    assert found.after.load == found.before.load


def test_the_same_week_on_both_sides_marks_nothing_new(checked: Checked) -> None:
    found = preview(GIVEN, GIVEN, checked)

    assert found.before == found.after
    assert not any(found.new)


@pytest.mark.parametrize("fatigue", [-0.01, math.nan, math.inf, -math.inf, True, "1"])
def test_the_fatigue_before_the_week_is_a_finite_number_from_0(
    checked: Checked, fatigue: Any
) -> None:
    with pytest.raises(ValueError, match="fatigue before the week"):
        dataclasses.replace(checked, fatigue_before=fatigue)


def test_a_checked_week_runs_from_a_monday(checked: Checked) -> None:
    with pytest.raises(ValueError, match="Monday"):
        dataclasses.replace(checked, week=Week(first_day=TUESDAY, last_day=SUNDAY))


def test_a_checked_week_has_a_phase(checked: Checked) -> None:
    with pytest.raises(ValueError, match="phase"):
        dataclasses.replace(checked, phase="race")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "sports", [(), ("run", "bike"), ("bike", "bike"), ("bike", "ski"), ("swim", "run")]
)
def test_a_checked_week_plans_its_sports_once_each_in_order(
    checked: Checked, sports: tuple[str, ...]
) -> None:
    with pytest.raises(ValueError, match="one sport or more"):
        dataclasses.replace(checked, sports=sports)  # type: ignore[arg-type]


def test_a_side_lists_only_the_plans_sports(checked: Checked) -> None:
    # A plan of the bike and the run: the week of the bike alone, the long ride,
    # still lists the run, at zeros.
    found = side((LONG,), dataclasses.replace(checked, sports=("bike", "run")))

    assert [(one.sport, one.seconds, one.load, one.share) for one in found.by_sport] == [
        ("bike", 5_400, 70.0, 1.0),
        ("run", 0, 0.0, 0.0),
    ]


# --- the sessions a change touches ------------------------------------------------------------

# The listed sessions before a change: GIVEN by day and start, the deleted one left
# out, as `side` lists them (held by test_a_side_lists_every_session_...).
LISTED = (SWIM, RUN, KEY, SKIPPED, LONG, STEADY)


def _instead(old: Held, new: Held) -> tuple[Held, ...]:
    return tuple(new if one is old else one for one in LISTED)


def test_a_move_marks_its_session_on_each_side() -> None:
    moved = dataclasses.replace(RUN, session=dataclasses.replace(RUN.session, start=time(12, 0)))
    after = _instead(RUN, moved)

    assert changed(LISTED, after) == (False, True, False, False, False, False)
    assert changed(after, LISTED) == (False, True, False, False, False, False)


def test_a_swap_marks_both_sessions() -> None:
    # The run and the steady run trade day and start.
    run = dataclasses.replace(
        RUN, session=dataclasses.replace(RUN.session, day=SUNDAY, start=time(7, 0))
    )
    steady = dataclasses.replace(
        STEADY, session=dataclasses.replace(STEADY.session, day=TUESDAY, start=time(18, 0))
    )
    after = (SWIM, steady, KEY, SKIPPED, LONG, run)

    assert changed(LISTED, after) == (False, True, False, False, False, True)
    assert changed(after, LISTED) == (False, True, False, False, False, True)


def test_a_delete_marks_its_session_before_and_lists_nothing_after() -> None:
    # The deleted run is no longer listed after the change.
    after = (SWIM, KEY, SKIPPED, LONG, STEADY)

    assert changed(LISTED, after) == (False, True, False, False, False, False)
    assert changed(after, LISTED) == (False, False, False, False, False)


def test_an_add_marks_one_session_after_and_nothing_before() -> None:
    added = Held(
        id=None,
        session=dataclasses.replace(RUN.session, day=THURSDAY, start=time(7, 0)),
        title="A made-up title",
        origin="manual",
        locked=True,
        status="planned",
    )
    after = (*LISTED[:3], added, *LISTED[3:])

    assert changed(LISTED, after) == (False,) * 6
    assert changed(after, LISTED) == (False, False, False, True, False, False, False)


def test_a_lock_and_a_skip_mark_their_session() -> None:
    locked = _instead(KEY, dataclasses.replace(KEY, locked=True))
    skipped = _instead(LONG, dataclasses.replace(LONG, status="skipped"))

    assert changed(LISTED, locked) == (False, False, True, False, False, False)
    assert changed(locked, LISTED) == (False, False, True, False, False, False)
    assert changed(LISTED, skipped) == (False, False, False, False, True, False)
    assert changed(skipped, LISTED) == (False, False, False, False, True, False)


def test_an_untouched_week_marks_nothing() -> None:
    assert changed(LISTED, LISTED) == (False,) * 6
    assert changed((), ()) == ()


# --- the token ------------------------------------------------------------------------------

PLAN = UUID(int=7)
CHANGE = UUID(int=8)
# The swim alone, with the one violation of its place.
PINNED_SWIM = Held(
    id=UUID(int=1),
    session=dataclasses.replace(
        SWIM.session,
        template_id="swim_made_up_easy",
        snapshot=Snapshot(ftp=None, lthr=None, css=100.0),
    ),
    title="Made-up easy swim",
    origin="engine",
    locked=False,
    status="planned",
)
PINNED_VIOLATION = violation(
    "S-WINDOW", "outside_window", Where(week_first_day=MONDAY, day=MONDAY, start=time(5, 0))
)
# Written by hand: keys sorted, no spaces, the step as `steps_to_json` stores a
# step against CSS and the snapshot as `snapshot_to_json` leaves out a threshold
# pace it does not hold.
PINNED_TEXT = (
    '{"last_change":null,"plan":"00000000-0000-0000-0000-000000000007",'
    '"sessions":[{"day":"2026-11-23","id":"00000000-0000-0000-0000-000000000001",'
    '"locked":false,"origin":"engine","session":{"brick":null,"category":"low",'
    '"environment":"pool","key":false,"level":null,"load":20.0,"reason":"fill",'
    '"snapshot":{"css":100.0,"ftp":null,"lthr":null},"sport":"swim",'
    '"steps":[{"anchor":"css","kind":"work","offset":[8,12],"power_equivalent":null,'
    '"resolved":[108,112],"seconds":1800}],"template_id":"swim_made_up_easy"},'
    '"start":"05:00:00","status":"planned","title":"Made-up easy swim"}],'
    '"violations":[{"case":"outside_window","invariant":"S-WINDOW",'
    '"where":{"day":"2026-11-23","start":"05:00:00","step":null,"week":"2026-11-23"}}]}'
)
PINNED_TOKEN = "3304e7260b49c638f40f20c2356e386762b9363e88c9819cfedf57ba730581cc"


def test_the_token_of_a_fixed_week_is_pinned() -> None:
    assert hashlib.sha256(PINNED_TEXT.encode("utf-8")).hexdigest() == PINNED_TOKEN
    assert token(PLAN, None, (PINNED_SWIM,), (PINNED_VIOLATION,)) == PINNED_TOKEN


def test_a_token_is_64_lowercase_hex_characters() -> None:
    found = token(PLAN, CHANGE, GIVEN, ())
    assert len(found) == 64
    assert set(found) <= set("0123456789abcdef")


def test_every_kind_of_difference_changes_the_token(checked: Checked) -> None:
    violations = side(GIVEN, checked).violations
    base = token(PLAN, None, GIVEN, violations)

    moved = dataclasses.replace(RUN, session=dataclasses.replace(RUN.session, start=time(12, 0)))
    skipped = dataclasses.replace(RUN, status="skipped")
    locked = dataclasses.replace(RUN, locked=True)
    new_violation = violation(
        "S-WINDOW", "outside_window", Where(week_first_day=MONDAY, day=TUESDAY, start=time(12, 0))
    )

    def instead(one: Held) -> tuple[Held, ...]:
        return tuple(one if each is RUN else each for each in GIVEN)

    others = [
        token(PLAN, None, instead(moved), violations),
        token(PLAN, None, instead(skipped), violations),
        token(PLAN, None, instead(locked), violations),
        token(PLAN, None, GIVEN, (*violations, new_violation)),
        token(PLAN, CHANGE, GIVEN, violations),
        token(UUID(int=9), None, GIVEN, violations),
    ]
    assert base not in others
    assert len(set(others)) == len(others)


def test_the_order_of_the_sessions_changes_the_token() -> None:
    assert token(PLAN, None, (SWIM, RUN), ()) != token(PLAN, None, (RUN, SWIM), ())


def test_another_sport_changes_the_token() -> None:
    # The swim's stored form with the run's sport, environment and anchor, every
    # other field kept: each of sport, environment and steps is in the token.
    as_a_run = dataclasses.replace(
        SWIM,
        session=dataclasses.replace(
            SWIM.session,
            sport="run",
            environment="treadmill",
            steps=(step(1_800, "threshold_pace", 0.65, 0.75),),
        ),
    )
    assert token(PLAN, None, (SWIM,), ()) != token(PLAN, None, (as_a_run,), ())


def test_an_added_session_is_named_null() -> None:
    added = dataclasses.replace(SWIM, id=None, origin="manual", locked=True)
    assert token(PLAN, None, (added,), ()) != token(PLAN, None, (SWIM,), ())


def test_a_measured_number_is_not_in_the_token() -> None:
    measured = dataclasses.replace(PINNED_VIOLATION, measured=12.5, bound=3.0)
    assert token(PLAN, None, (PINNED_SWIM,), (measured,)) == PINNED_TOKEN
