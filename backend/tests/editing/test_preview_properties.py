"""Properties of the preview of a change (spec 12.2, step 11 of stage 3).

Drawn by `tests.strategies.preview_cases`: a week with legs of bricks and every
sport, each session with an id and a drawn origin, lock and status, and what it is
checked against.
"""

import dataclasses
import math
from collections.abc import Sequence
from datetime import time, timedelta
from typing import get_args
from uuid import UUID

from hypothesis import assume, given

from app.athlete.fitness import FITNESS_DAYS
from app.editing.commands import Held, Status
from app.editing.preview import preview, side, token
from app.methodology.schema import ENVIRONMENTS
from app.planner.model import PlannedRepeat, PlannedSession, Snapshot
from app.validation.violation import Violation, Where
from tests.planner.templates import template_of
from tests.strategies import PreviewCase, preview_cases

TOLERANCE = 1e-9
PLAN = UUID(int=7)
_STATUSES: tuple[Status, ...] = get_args(Status)
_CATEGORIES = ("low", "moderate", "high")


def standing(case: PreviewCase) -> list[PlannedSession]:
    return [one.session for one in case.sessions if one.status == "planned"]


@given(preview_cases())
def test_a_side_adds_up_the_sessions_that_stand(case: PreviewCase) -> None:
    found = side(case.sessions, case.checked)
    stand = standing(case)

    assert found.load == math.fsum(one.load for one in stand)
    assert found.seconds == sum(one.seconds for one in stand)
    assert sum(one.seconds for one in found.by_sport) == found.seconds
    assert [one.sport for one in found.by_sport] == list(case.checked.sports)
    assert all(
        one.seconds == 0
        for one in found.by_sport
        if not any(each.sport == one.sport for each in stand)
    )
    assert found.zones.total == found.seconds
    assert [one.id for one in found.sessions] == [
        one.id
        for one in sorted(
            (one for one in case.sessions if one.status != "deleted"),
            key=lambda one: (one.session.day, one.session.start),
        )
    ]


@given(preview_cases())
def test_a_week_with_nothing_standing_only_decays(case: PreviewCase) -> None:
    nothing = tuple(
        dataclasses.replace(one, status="skipped" if one.status == "planned" else one.status)
        for one in case.sessions
    )
    found = side(nothing, case.checked)
    before = case.checked.context.fitness_before

    assert found.load == 0.0
    assert found.seconds == 0
    assert [(one.sport, one.seconds, one.load) for one in found.by_sport] == [
        (sport, 0, 0.0) for sport in case.checked.sports
    ]
    assert found.shares is None
    # No violation is of a session: none has a start.
    assert all(one.where.start is None for one in found.violations)
    # Seven days of no load: x e^(-7/42), never above where it started.
    assert found.fitness <= before + TOLERANCE
    assert math.isclose(found.fitness, before * math.exp(-7 / FITNESS_DAYS), abs_tol=TOLERANCE)


@given(preview_cases())
def test_the_same_week_on_both_sides_marks_nothing_new(case: PreviewCase) -> None:
    found = preview(case.sessions, case.sessions, case.checked)

    assert found.before == found.after
    assert len(found.new) == len(found.after.violations)
    assert not any(found.new)


def _keys(violations: Sequence[Violation]) -> list[tuple[str, str, Where]]:
    return [(one.invariant, one.case, one.where) for one in violations]


@given(preview_cases())
def test_the_token_does_not_follow_what_the_week_is_checked_against(case: PreviewCase) -> None:
    # Another fatigue and fitness before the week: what the training done moves.
    other = dataclasses.replace(
        case.checked,
        context=dataclasses.replace(
            case.checked.context, fitness_before=case.checked.context.fitness_before + 37.5
        ),
        fatigue_before=case.checked.fatigue_before + 12.25,
    )
    one = side(case.sessions, case.checked).violations
    two = side(case.sessions, other).violations

    same = token(PLAN, None, case.sessions, one) == token(PLAN, None, case.sessions, two)
    # Only which rules are broken where reaches the token, never what they measured.
    assert same == (_keys(one) == _keys(two))
    only_fatigue = dataclasses.replace(case.checked, fatigue_before=other.fatigue_before)
    assert token(PLAN, None, case.sessions, one) == token(
        PLAN, None, case.sessions, side(case.sessions, only_fatigue).violations
    )


# The fields a token holds, each changed one way that a session may hold.
_FIELDS = (
    "id",
    "day",
    "start",
    "title",
    "origin",
    "locked",
    "status",
    "environment",
    "template_id",
    "level",
    "key",
    "reason",
    "category",
    "steps",
    "load",
    "snapshot",
    "brick",
)


def _changed_session(one: PlannedSession, field: str) -> PlannedSession:
    match field:
        case "day":
            return dataclasses.replace(one, day=one.day + timedelta(days=1))
        case "start":
            seconds = (one.start_seconds + 1) % 86_400
            return dataclasses.replace(
                one, start=time(seconds // 3_600, seconds % 3_600 // 60, seconds % 60)
            )
        case "environment":
            (other,) = ENVIRONMENTS[one.sport] - {one.environment}
            return dataclasses.replace(one, environment=other)
        case "template_id":
            return dataclasses.replace(one, template_id=template_of(one) + "_other")
        case "level":
            return dataclasses.replace(one, level=0 if one.level is None else one.level + 1)
        case "key":
            return dataclasses.replace(one, key=not one.key, reason="fill" if one.key else "key")
        case "reason":
            if one.key:
                return dataclasses.replace(one, key=False, reason="long")
            return dataclasses.replace(one, reason="fill" if one.reason == "long" else "long")
        case "category":
            index = _CATEGORIES.index(one.category)
            return dataclasses.replace(one, category=_CATEGORIES[(index + 1) % 3])  # type: ignore[arg-type]
        case "steps":
            first = one.steps[0]
            if isinstance(first, PlannedRepeat):
                item: object = dataclasses.replace(first, count=first.count + 1)
            else:
                item = dataclasses.replace(first, seconds=first.seconds + 1)
            return dataclasses.replace(one, steps=(item, *one.steps[1:]))  # type: ignore[arg-type]
        case "load":
            return dataclasses.replace(one, load=one.load + 1.0)
        case "snapshot":
            ftp = one.snapshot.ftp
            snapshot: Snapshot = dataclasses.replace(
                one.snapshot, ftp=250.0 if ftp is None else ftp + 1.0
            )
            return dataclasses.replace(one, snapshot=snapshot)
        case _:
            assert field == "brick"
            return dataclasses.replace(one, brick=1 if one.brick is None else one.brick % 3 + 1)


def _changed(held: Held, field: str) -> Held:
    match field:
        case "id":
            return dataclasses.replace(held, id=UUID(int=10_000))
        case "title":
            return dataclasses.replace(held, title=held.title + " again")
        case "origin":
            return dataclasses.replace(
                held, origin="manual" if held.origin == "engine" else "engine"
            )
        case "locked":
            return dataclasses.replace(held, locked=not held.locked)
        case "status":
            index = _STATUSES.index(held.status)
            return dataclasses.replace(held, status=_STATUSES[(index + 1) % 3])
        case _:
            return dataclasses.replace(held, session=_changed_session(held.session, field))


@given(preview_cases())
def test_one_field_changed_changes_the_token(case: PreviewCase) -> None:
    assume(case.sessions)
    field = _FIELDS[case.field % len(_FIELDS)]
    at = case.session % len(case.sessions)
    changed = list(case.sessions)
    changed[at] = _changed(changed[at], field)
    violations = side(case.sessions, case.checked).violations

    assert token(PLAN, None, case.sessions, violations) != token(PLAN, None, changed, violations)
