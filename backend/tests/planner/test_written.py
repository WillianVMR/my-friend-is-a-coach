"""A session the coach writes, and the week as a draft would leave it (step C4 of the coach).

Every number is made up, and each expected value is worked out from the definitions:
an FTP of 250 W, an LTHR of 160 bpm, a threshold pace of 300 s/km and a CSS of
100 s/100 m.
"""

import math
from dataclasses import replace
from datetime import date, time
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from app.athlete.week import week_of
from app.editing.commands import Held, Status
from app.methodology.loader import load_installed
from app.methodology.schema import (
    PHASE_NAMES,
    AnyTarget,
    FillTemplate,
    KeyTemplate,
    Repeat,
    Step,
)
from app.planner.model import PlannedStep, Snapshot, StepKind, Written
from app.planner.written import (
    SENTENCES,
    RefusalCase,
    Refused,
    WrittenRefusal,
    WrittenRepeat,
    WrittenSession,
    WrittenStep,
    WrittenWeek,
    build,
    category_of,
    parse_session,
    session_json,
    week_as_written,
)

SNAPSHOT = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=300.0, css=100.0)
# A week from Monday 14 to Sunday 20 December 2026; "today" is its Wednesday.
MONDAY = date(2026, 12, 14)
WEEK = week_of(MONDAY)
TODAY = date(2026, 12, 16)
FRIDAY = date(2026, 12, 18)
FILES = Path(__file__).resolve().parents[2] / "app" / "methodology" / "files"


def ride(**changes: Any) -> dict[str, Any]:
    """A ride on the trainer as the coach would send it: 10 min warm-up, 4 x (8 min at 95 to
    105% and 2 min easy), 10 min cool-down, an hour in all."""
    value: dict[str, Any] = {
        "day": FRIDAY.isoformat(),
        "start": "18:00",
        "sport": "bike",
        "environment": "trainer",
        "title": "Threshold fours",
        "purpose": "Time at threshold, as the athlete asked.",
        "steps": [
            {"kind": "warmup", "seconds": 600, "anchor": "ftp", "range": [0.55, 0.65]},
            {
                "repeat": 4,
                "steps": [
                    {"kind": "work", "seconds": 480, "anchor": "ftp", "range": [0.95, 1.05]},
                    {"kind": "recovery", "seconds": 120, "anchor": "ftp", "range": [0.5, 0.6]},
                ],
            },
            {"kind": "cooldown", "seconds": 600, "anchor": "ftp", "range": [0.5, 0.6]},
        ],
    }
    value.update(changes)
    return value


def run(**changes: Any) -> dict[str, Any]:
    """An easy hour's run at 80 to 90% of threshold speed."""
    value: dict[str, Any] = {
        "day": FRIDAY.isoformat(),
        "start": "07:00",
        "sport": "run",
        "environment": "outdoor",
        "title": "Easy run",
        "purpose": "Easy aerobic running.",
        "steps": [
            {"kind": "work", "seconds": 3600, "anchor": "threshold_pace", "range": [0.8, 0.9]}
        ],
    }
    value.update(changes)
    return value


def swim(**changes: Any) -> dict[str, Any]:
    """400 m at CSS + 2 to 6 s per 100 m."""
    value: dict[str, Any] = {
        "day": FRIDAY.isoformat(),
        "start": "12:00",
        "sport": "swim",
        "environment": "pool",
        "title": "Steady 400",
        "purpose": "Steady swimming.",
        "steps": [{"kind": "work", "metres": 400, "anchor": "css", "range": [2, 6]}],
    }
    value.update(changes)
    return value


def refusal_of(value: dict[str, Any]) -> WrittenRefusal:
    with pytest.raises(Refused) as refused:
        parse_session(value)
    return refused.value.refusal


# --- the shapes -----------------------------------------------------------------------------


def test_a_session_reads_back_equal_from_its_json() -> None:
    for value in (ride(), run(long=True), swim()):
        one = parse_session(value)
        assert parse_session(session_json(one)) == one


def test_a_parsed_ride_holds_what_the_coach_wrote() -> None:
    one = parse_session(ride())
    assert one.day == FRIDAY
    assert one.start == time(18, 0)
    assert one.long is False
    assert isinstance(one.steps[1], WrittenRepeat)
    assert one.steps[1].repeat == 4
    assert one.steps[1].steps[0] == WrittenStep(
        kind="work", anchor="ftp", range=(0.95, 1.05), seconds=480
    )


def _with_step(step: dict[str, Any], at: int = 0) -> dict[str, Any]:
    value = ride()
    value["steps"][at] = step
    return value


def _repeat_of(*steps: dict[str, Any], count: int = 2) -> dict[str, Any]:
    return {"repeat": count, "steps": list(steps)}


EASY = {"kind": "work", "seconds": 600, "anchor": "ftp", "range": [0.55, 0.65]}


@pytest.mark.parametrize(
    ("value", "where"),
    [
        (ride(day="2026-12-32"), "day"),
        (ride(start="18:00:30"), "start"),
        (ride(start="6:00"), "start"),
        (ride(start="24:00"), "start"),
        (ride(sport="row"), "sport"),
        (ride(environment="pool"), "environment"),
        (ride(title=""), "title"),
        (ride(title="x" * 61), "title"),
        (ride(title="one\ntwo"), "title"),
        (ride(purpose="y" * 241), "purpose"),
        (ride(long="yes"), "long"),
        (ride(steps=[]), "steps"),
        (ride(steps=[EASY] * 31), "steps"),
        (ride(colour="red"), "colour"),
        (_with_step({**EASY, "seconds": 0}), "steps[0].seconds"),
        (_with_step({**EASY, "seconds": 21_601}), "steps[0].seconds"),
        (_with_step({**EASY, "seconds": 600.0}), "steps[0].seconds"),
        (_with_step({**EASY, "metres": 400}), "steps[0].seconds"),
        (_with_step({"kind": "work", "anchor": "ftp", "range": [0.5, 0.6]}), "steps[0].seconds"),
        (_with_step({**EASY, "kind": "sprint"}), "steps[0].kind"),
        (_with_step({**EASY, "range": [0.7, 0.6]}), "steps[0].range"),
        (_with_step({**EASY, "range": [0, 0.6]}), "steps[0].range"),
        (_with_step({**EASY, "range": [0.5]}), "steps[0].range"),
        (_with_step({**EASY, "power_equivalent": [0.5, 0.6]}), "steps[0].power_equivalent"),
        (_with_step({**EASY, "watts": 200}), "steps[0]"),
        (_with_step(_repeat_of(EASY, count=1)), "steps[0].repeat"),
        (_with_step(_repeat_of(EASY, count=61)), "steps[0].repeat"),
        (_with_step(_repeat_of(*[EASY] * 11)), "steps[0].steps"),
        (_with_step(_repeat_of(_repeat_of(EASY))), "steps[0].steps[0].repeat"),
        (_with_step(_repeat_of({**EASY, "seconds": -1})), "steps[0].steps[0].seconds"),
        # Two anchor kinds in one session: the workout text writes one.
        (
            _with_step(
                {
                    "kind": "work",
                    "seconds": 600,
                    "anchor": "lthr",
                    "range": [0.7, 0.8],
                    "power_equivalent": [0.55, 0.65],
                },
                at=2,
            ),
            "steps[2].anchor",
        ),
        (
            run(steps=[{"kind": "work", "seconds": 600, "anchor": "css", "range": [2, 6]}]),
            "steps[0].anchor",
        ),
        (
            run(
                steps=[{"kind": "work", "metres": 400, "anchor": "threshold_pace", "range": [1, 1]}]
            ),
            "steps[0].metres",
        ),
        (
            swim(steps=[{"kind": "work", "metres": 24, "anchor": "css", "range": [2, 6]}]),
            "steps[0].metres",
        ),
        (
            swim(steps=[{"kind": "work", "metres": 10_001, "anchor": "css", "range": [2, 6]}]),
            "steps[0].metres",
        ),
        (
            ride(
                steps=[
                    {"kind": "work", "seconds": 600, "anchor": "lthr", "range": [0.7, 0.8]},
                ]
            ),
            "steps[0].power_equivalent",
        ),
        # Two six-hour steps: longer than ten hours.
        (ride(steps=[{**EASY, "seconds": 21_600}, {**EASY, "seconds": 21_600}]), "steps"),
    ],
)
def test_a_shape_the_engine_cannot_read_is_refused_where_it_is(
    value: dict[str, Any], where: str
) -> None:
    refusal = refusal_of(value)
    assert refusal.case == "not_a_shape"
    assert refusal.where == where
    assert refusal.sentence == "A session is not in the shape the engine reads."


def test_each_limit_is_inside() -> None:
    longest = ride(
        title="x" * 60,
        purpose="y" * 240,
        steps=[{**EASY, "seconds": 21_600}, {**EASY, "seconds": 14_400}],
    )
    assert parse_session(longest).title == "x" * 60
    sixty = _repeat_of(*[{**EASY, "seconds": 60}] * 10, count=60)
    assert parse_session(ride(steps=[sixty])).steps[0]
    assert parse_session(ride(steps=[EASY] * 30))
    edges = swim(
        steps=[
            {"kind": "work", "metres": 25, "anchor": "css", "range": [-3, 0]},
            {"kind": "work", "metres": 10_000, "anchor": "css", "range": [2, 6]},
        ]
    )
    assert parse_session(edges)


def test_the_sentences_are_the_contracts() -> None:
    assert SENTENCES == {
        "not_a_shape": "A session is not in the shape the engine reads.",
        "no_threshold": "A session needs a threshold that is not set.",
        "target_out_of_bounds": "A target is outside what the engine accepts.",
        "outside_the_week": "A session is outside the week.",
        "past_day": "A session is on a day that has passed.",
        "overlap": "Two sessions overlap in time.",
        "no_such_session": "A session to remove is not in the week.",
        "locked_session": "A session to remove is locked.",
        "trained_session": "A session to remove was already trained.",
        "changes_nothing": "The draft changes nothing.",
    }


# --- build ----------------------------------------------------------------------------------


def test_a_ride_is_built_with_its_targets_in_watts_and_its_category_from_its_work() -> None:
    built = build(parse_session(ride()), snapshot=SNAPSHOT)
    assert built.template_id is None
    assert built.level is None
    assert built.written == Written("Threshold fours", "Time at threshold, as the athlete asked.")
    warmup, fours, cooldown = built.steps
    assert isinstance(warmup, PlannedStep)
    # 250 x 0.55 = 137.5, a half going up; 250 x 0.65 = 162.5.
    assert warmup.resolved == (138, 163)
    assert not isinstance(fours, PlannedStep)
    assert fours.count == 4
    assert [one.resolved for one in fours.steps] == [(238, 263), (125, 150)]
    assert isinstance(cooldown, PlannedStep)
    assert built.seconds == 3_600
    # The work's middle is 100% of FTP: moderate, so key.
    assert (built.category, built.key, built.reason) == ("moderate", True, "key")
    assert built.snapshot == SNAPSHOT


def test_an_easy_run_is_built_with_its_paces_and_its_load() -> None:
    built = build(parse_session(run()), snapshot=SNAPSHOT)
    (only,) = built.steps
    assert isinstance(only, PlannedStep)
    # 300 / 0.9 = 333.3 and 300 / 0.8 = 375 seconds a kilometre, the faster first.
    assert only.resolved == (333, 375)
    # An hour at a middle of 85% of threshold speed: 1 x 0.85^2 x 100.
    assert built.load == pytest.approx(72.25)
    assert (built.category, built.key, built.reason) == ("low", False, "fill")


def test_a_long_session_that_is_not_key_has_the_reason_long() -> None:
    built = build(parse_session(run(long=True)), snapshot=SNAPSHOT)
    assert (built.key, built.reason) == (False, "long")


def test_a_long_session_that_is_key_has_the_reason_key() -> None:
    built = build(parse_session(ride(long=True)), snapshot=SNAPSHOT)
    assert (built.key, built.reason) == (True, "key")


def test_a_swim_by_distance_takes_the_seconds_of_its_metres_at_its_pace() -> None:
    built = build(parse_session(swim()), snapshot=SNAPSHOT)
    (only,) = built.steps
    assert isinstance(only, PlannedStep)
    # At CSS + 4 s, 104 s a 100 m: 400 m in 416 s; targets 102 to 106 s a 100 m.
    assert (only.metres, only.seconds, only.resolved) == (400, 416, (102, 106))
    # The speed over the CSS speed is 100 / 104, for 416 s.
    assert built.load == pytest.approx(416 / 3_600 * (100 / 104) ** 3 * 100)
    # From CSS + 6 s to CSS is moderate.
    assert (built.category, built.key) == ("moderate", True)


def test_a_session_with_no_work_step_is_low() -> None:
    value = ride(steps=[{**EASY, "kind": "warmup", "range": [1.1, 1.2]}])
    assert build(parse_session(value), snapshot=SNAPSHOT).category == "low"


def test_a_session_of_high_work_is_high() -> None:
    value = ride(steps=[{**EASY, "range": [1.1, 1.2]}])
    built = build(parse_session(value), snapshot=SNAPSHOT)
    assert (built.category, built.key) == ("high", True)


def test_a_ride_by_heart_rate_reads_its_power_equivalent_for_its_load() -> None:
    value = ride(
        environment="outdoor",
        steps=[
            {
                "kind": "work",
                "seconds": 3_600,
                "anchor": "lthr",
                "range": [0.7, 0.8],
                "power_equivalent": [0.55, 0.65],
            }
        ],
    )
    built = build(parse_session(value), snapshot=SNAPSHOT)
    (only,) = built.steps
    assert isinstance(only, PlannedStep)
    # 160 x 0.7 = 112 and 160 x 0.8 = 128 beats a minute.
    assert only.resolved == (112, 128)
    # An hour at an even 60% of FTP: 1 x 0.6^2 x 100.
    assert built.load == pytest.approx(36.0)
    # 75% of LTHR is under 90%: low.
    assert built.category == "low"


def _build_refusal(value: dict[str, Any], snapshot: Snapshot = SNAPSHOT) -> WrittenRefusal:
    with pytest.raises(Refused) as refused:
        build(parse_session(value), snapshot=snapshot)
    return refused.value.refusal


def test_a_step_whose_threshold_is_not_set_is_refused() -> None:
    refusal = _build_refusal(ride(), Snapshot(ftp=None, lthr=160.0))
    assert refusal == WrittenRefusal("no_threshold", "steps[0].anchor")
    assert refusal.sentence == "A session needs a threshold that is not set."
    assert _build_refusal(swim(), Snapshot(ftp=250.0, lthr=None)) == WrittenRefusal(
        "no_threshold", "steps[0].anchor"
    )


def test_a_target_outside_the_sane_bounds_is_refused() -> None:
    # 250 x 8.1 = 2,025 W, above the 2,000 W S-TARGET allows.
    too_hard = ride(steps=[EASY, _repeat_of({**EASY, "range": [7.0, 8.1]})])
    assert _build_refusal(too_hard) == WrittenRefusal(
        "target_out_of_bounds", "steps[1].steps[0].range"
    )
    # CSS - 61 s is 39 s a 100 m, faster than the 40 s S-TARGET allows.
    too_fast = swim(steps=[{"kind": "work", "seconds": 60, "anchor": "css", "range": [-61, -60]}])
    assert _build_refusal(too_fast).case == "target_out_of_bounds"
    # 2,000 W itself is inside.
    assert build(parse_session(ride(steps=[{**EASY, "range": [8.0, 8.0]}])), snapshot=SNAPSHOT)


def test_a_swim_by_distance_longer_than_ten_hours_is_refused_when_built() -> None:
    # Four of 10,000 m at 104 s a 100 m: 41,600 s.
    value = swim(steps=[{"kind": "work", "metres": 10_000, "anchor": "css", "range": [2, 6]}] * 4)
    assert _build_refusal(value) == WrittenRefusal("not_a_shape", "steps")


# --- the category rule against the methodology's templates -----------------------------------


def _as_steps(template: KeyTemplate | FillTemplate) -> list[PlannedStep]:
    """The template's steps with what the category reads: kind, anchor and range."""
    targets: list[tuple[StepKind, AnyTarget]]
    if isinstance(template, FillTemplate):
        targets = [("work", template.target)]
    else:
        flat: list[Step] = []
        for item in template.steps:
            flat.extend(item.steps if isinstance(item, Repeat) else (item,))
        targets = [(one.type, one.target) for one in flat]
    return [
        PlannedStep(
            kind=kind,
            seconds=1,
            anchor=target.anchor,
            range=target.range,
            power_equivalent=getattr(target, "power_equivalent", None),
            resolved=(1, 1),
        )
        for kind, target in targets
    ]


def test_the_category_rule_gives_every_template_of_the_four_files_its_own_category() -> None:
    installed = load_installed(FILES)
    assert len(installed) == 4
    seen: dict[tuple[str, str, str, str], KeyTemplate | FillTemplate] = {}
    for methodology_id, loaded in installed.items():
        for phase in PHASE_NAMES:
            merged = loaded.phase(phase)
            templates: list[KeyTemplate | FillTemplate] = [
                *merged.key_sessions.templates,
                *merged.fill_sessions.templates,
            ]
            for one in templates:
                seen[(methodology_id, phase, one.id, one.environment)] = one
    differ = [key for key, one in seen.items() if category_of(_as_steps(one)) != one.category]
    assert differ == []
    distinct = {(key[0], key[2], key[3]) for key in seen}
    # 61 distinct templates, 37 key and 24 fill, as the rule's comment says.
    assert len(distinct) == 61
    keys = {(k[0], k[2], k[3]) for k, one in seen.items() if isinstance(one, KeyTemplate)}
    assert len(keys) == 37


# --- the week as written --------------------------------------------------------------------

ONE = UUID(int=1)
TWO = UUID(int=2)
THREE = UUID(int=3)


def _held(
    session_id: UUID | None,
    day: date,
    start: time,
    *,
    locked: bool = False,
    status: Status = "planned",
) -> Held:
    built = build(
        parse_session(run(day=day.isoformat(), start=start.strftime("%H:%M"))), snapshot=SNAPSHOT
    )
    return Held(
        id=session_id,
        session=built,
        title="Easy run",
        origin="coach",
        locked=locked,
        status=status,
    )


def _week(
    held: list[Held],
    remove: list[UUID] = [],  # noqa: B006
    add: list[dict[str, Any]] = [],  # noqa: B006
    *,
    remove_all: bool = False,
    trained: frozenset[UUID] = frozenset(),
) -> WrittenWeek[Held] | WrittenRefusal:
    return week_as_written(
        held,
        remove,
        [parse_session(one) for one in add],
        remove_all=remove_all,
        week=WEEK,
        today=TODAY,
        snapshot=SNAPSHOT,
        trained=trained,
    )


def test_a_single_change_removes_one_and_adds_one() -> None:
    held = [_held(ONE, FRIDAY, time(7, 0)), _held(TWO, date(2026, 12, 19), time(7, 0))]
    answer = _week(held, [ONE], [ride()])
    assert isinstance(answer, WrittenWeek)
    assert [one.id for one in answer.removed] == [ONE]
    assert [one.id for one in answer.stays] == [TWO]
    assert [one.written.title if one.written else None for one in answer.added] == [
        "Threshold fours"
    ]
    assert [one.day for one in answer.sessions] == [FRIDAY, date(2026, 12, 19)]


def test_remove_all_leaves_locked_and_past_sessions_without_an_error() -> None:
    held = [
        _held(ONE, date(2026, 12, 15), time(7, 0)),
        _held(TWO, FRIDAY, time(7, 0), locked=True),
        _held(THREE, date(2026, 12, 19), time(7, 0)),
        _held(UUID(int=4), date(2026, 12, 20), time(7, 0), status="deleted"),
    ]
    answer = _week(held, add=[ride(day="2026-12-17")], remove_all=True)
    assert isinstance(answer, WrittenWeek)
    assert [one.id for one in answer.removed] == [THREE]
    assert [one.id for one in answer.stays] == [ONE, TWO]


def test_a_skipped_session_stays_out_of_the_week_sessions() -> None:
    held = [_held(ONE, FRIDAY, time(7, 0), status="skipped")]
    answer = _week(held, add=[ride(day="2026-12-17")])
    assert isinstance(answer, WrittenWeek)
    assert [one.id for one in answer.stays] == [ONE]
    assert len(answer.sessions) == 1


@pytest.mark.parametrize(
    ("remove", "case", "where"),
    [
        ([UUID(int=9)], "no_such_session", "remove[0]"),
        ([UUID(int=4)], "no_such_session", "remove[0]"),
        ([THREE, THREE], "no_such_session", "remove[1]"),
        ([THREE, TWO], "locked_session", "remove[1]"),
        ([ONE], "past_day", "remove[0]"),
    ],
)
def test_a_session_to_remove_must_be_there_unlocked_and_not_passed(
    remove: list[UUID], case: RefusalCase, where: str
) -> None:
    held = [
        _held(ONE, date(2026, 12, 15), time(7, 0)),
        _held(TWO, FRIDAY, time(7, 0), locked=True),
        _held(THREE, date(2026, 12, 19), time(7, 0)),
        _held(UUID(int=4), date(2026, 12, 20), time(7, 0), status="deleted"),
    ]
    assert _week(held, remove, [ride()]) == WrittenRefusal(case, where)


# Step 2 of stage 4 (R265): a session paired with an activity is kept like a day that has
# passed. Today is Wednesday 16 December; a ride this morning carried out TODAY_RIDE.
TODAY_RIDE = UUID(int=5)


def _with_today_ride() -> list[Held]:
    return [
        _held(ONE, date(2026, 12, 15), time(7, 0)),
        _held(TWO, FRIDAY, time(7, 0), locked=True),
        _held(THREE, date(2026, 12, 19), time(7, 0)),
        _held(TODAY_RIDE, TODAY, time(6, 0)),
    ]


def test_a_session_already_trained_is_refused_by_id() -> None:
    answer = _week(_with_today_ride(), [TODAY_RIDE], trained=frozenset({TODAY_RIDE}))
    assert answer == WrittenRefusal("trained_session", "remove[0]")
    assert answer.sentence == "A session to remove was already trained."
    # Not trained, the same session of today goes.
    untrained = _week(_with_today_ride(), [TODAY_RIDE])
    assert isinstance(untrained, WrittenWeek)
    assert [one.id for one in untrained.removed] == [TODAY_RIDE]


@pytest.mark.parametrize(
    ("remove", "case", "where"),
    [
        # Named twice: the first naming is refused before the second is read.
        ([TODAY_RIDE, TODAY_RIDE], "trained_session", "remove[0]"),
        # Locked and trained: locked_session first.
        ([TWO], "locked_session", "remove[0]"),
        # Passed and trained: past_day first.
        ([ONE], "past_day", "remove[0]"),
        # The first id refused is answered, in the order given.
        ([THREE, TODAY_RIDE], "trained_session", "remove[1]"),
        ([TODAY_RIDE, ONE], "trained_session", "remove[0]"),
    ],
)
def test_trained_session_comes_after_past_day_in_the_order(
    remove: list[UUID], case: RefusalCase, where: str
) -> None:
    trained = frozenset({ONE, TWO, TODAY_RIDE})
    assert _week(_with_today_ride(), remove, trained=trained) == WrittenRefusal(case, where)


def test_remove_all_leaves_a_trained_session_without_an_error() -> None:
    answer = _week(
        _with_today_ride(),
        add=[ride(day="2026-12-17")],
        remove_all=True,
        trained=frozenset({TODAY_RIDE}),
    )
    assert isinstance(answer, WrittenWeek)
    assert [one.id for one in answer.removed] == [THREE]
    assert [one.id for one in answer.stays] == [ONE, TWO, TODAY_RIDE]


def test_a_session_added_outside_the_week_or_on_a_past_day_is_refused() -> None:
    assert _week([], add=[ride(), ride(day="2026-12-21")]) == WrittenRefusal(
        "outside_the_week", "add[1].day"
    )
    assert _week([], add=[ride(day="2026-12-13")]) == WrittenRefusal(
        "outside_the_week", "add[0].day"
    )
    assert _week([], add=[ride(day="2026-12-15")]) == WrittenRefusal("past_day", "add[0].day")
    # Today is not passed.
    assert isinstance(_week([], add=[ride(day=TODAY.isoformat())]), WrittenWeek)


def test_a_refusal_of_build_is_named_from_the_draft() -> None:
    lacking: WrittenWeek[Held] | WrittenRefusal = week_as_written(
        [],
        [],
        [parse_session(run()), parse_session(ride())],
        remove_all=False,
        week=WEEK,
        today=TODAY,
        snapshot=replace(SNAPSHOT, ftp=None),
        trained=frozenset(),
    )
    assert lacking == WrittenRefusal("no_threshold", "add[1].steps[0].anchor")


def test_two_added_sessions_that_overlap_are_refused_at_the_later() -> None:
    # The ride runs 18:00 to 19:00; a run at 18:30 overlaps it.
    answer = _week([], add=[ride(), run(start="18:30")])
    assert answer == WrittenRefusal("overlap", "add[1]")
    assert SENTENCES["overlap"] == "Two sessions overlap in time."
    earlier_second = _week([], add=[run(start="18:30"), ride()])
    assert earlier_second == WrittenRefusal("overlap", "add[0]")


def test_one_that_starts_when_the_other_ends_does_not_overlap() -> None:
    assert isinstance(_week([], add=[ride(), run(start="19:00")]), WrittenWeek)


def test_an_added_session_that_overlaps_one_that_stays_is_refused() -> None:
    held = [_held(ONE, FRIDAY, time(17, 30))]
    assert _week(held, add=[ride()]) == WrittenRefusal("overlap", "add[0]")
    # Removed, it is no longer in the way; skipped or deleted, it is not either.
    assert isinstance(_week(held, [ONE], [ride()]), WrittenWeek)
    skipped = [_held(ONE, FRIDAY, time(17, 30), status="skipped")]
    assert isinstance(_week(skipped, add=[ride()]), WrittenWeek)


def test_a_session_across_midnight_overlaps_the_next_morning() -> None:
    late = ride(start="23:30")
    morning = run(day="2026-12-19", start="00:00")
    assert _week([], add=[late, morning]) == WrittenRefusal("overlap", "add[1]")


def test_two_held_sessions_that_overlap_already_are_not_the_drafts() -> None:
    held = [_held(ONE, FRIDAY, time(7, 0)), _held(TWO, FRIDAY, time(7, 30))]
    assert isinstance(_week(held, add=[ride()]), WrittenWeek)


def test_a_draft_that_changes_nothing_is_refused() -> None:
    assert _week([]) == WrittenRefusal("changes_nothing")
    locked = [_held(ONE, FRIDAY, time(7, 0), locked=True)]
    assert _week(locked, remove_all=True) == WrittenRefusal("changes_nothing")
    assert WrittenRefusal("changes_nothing").sentence == "The draft changes nothing."


def test_a_shape_refused_inside_a_session_may_be_named_from_the_draft() -> None:
    with pytest.raises(Refused) as refused:
        parse_session(ride(steps=[{**EASY, "seconds": 0}]))
    assert refused.value.refusal.within("add[3]") == WrittenRefusal(
        "not_a_shape", "add[3].steps[0].seconds"
    )


def test_a_written_session_made_directly_names_its_own_field() -> None:
    with pytest.raises(Refused) as refused:
        WrittenStep(kind="work", anchor="ftp", range=(0.5, 0.6), seconds=0)
    assert refused.value.refusal == WrittenRefusal("not_a_shape", "seconds")
    step = WrittenStep(kind="work", anchor="ftp", range=(0.5, 0.6), seconds=60)
    with pytest.raises(Refused) as whole:
        WrittenSession(
            day=FRIDAY,
            start=time(18, 0),
            sport="run",
            environment="outdoor",
            title="A run",
            purpose="A purpose.",
            steps=(step,),
        )
    assert whole.value.refusal == WrittenRefusal("not_a_shape", "steps[0].anchor")
    assert math.isclose(step.range[0], 0.5)
