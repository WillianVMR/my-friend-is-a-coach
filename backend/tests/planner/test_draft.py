"""A week drafted: what Generate would answer, read without storing (step C3 of the coach).

`draft_week` reads what Generate reads for the week Generate makes now, makes
the plan in memory and judges it as `generate` does (`what_generate_answers`),
taking no lock and storing nothing. Every row here is made up, as in
`tests.planner.test_store`, whose athletes and helpers it uses.
"""

import uuid
from datetime import date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.inputs import Refused
from app.athlete.week import week_of
from app.db.base import Base
from app.db.models import Athlete, Plan
from app.editing.commands import SkipSession
from app.planner.brief import WeekBrief
from app.planner.plan import BriefBy, BriefRefusal, MadePlan, make_plan
from app.planner.store import (
    ALREADY_BEGUN,
    ALREADY_PLANNED,
    HOLDS_LOCKED,
    Draft,
    GenerateAnswer,
    asked_reading,
    draft_week,
    generate,
    what_generate_answers,
)
from app.planner.week import Refusal
from tests.planner.test_store import (
    A_BRIEF,
    A_BRIEF_REFUSED,
    INSTALLED,
    MONDAY,
    MONDAY_NOW,
    NOW,
    TODAY,
    WHY,
    a_ready_athlete,
    a_threshold,
    an_athlete,
    an_override,
    changed_by_hand,
    generated,
    listed_rows,
    lock_one,
    synced,
)
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

# An hour after `NOW`, the same day: what is drafted and generated after a setup.
LATER = NOW + timedelta(hours=1)


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    """Every row of every table, to hold that nothing was written."""
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


def drafted(
    engine: Engine,
    athlete_id: uuid.UUID,
    now: datetime = LATER,
    *,
    brief: WeekBrief | None = A_BRIEF,
    why: str | None = WHY,
    by: BriefBy = "coach",
) -> Draft:
    """The week drafted now, in a session that is closed without a commit."""
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        return draft_week(
            session, athlete, INSTALLED, shipped_threshold_tests(), now, brief=brief, why=why, by=by
        )


def what_generate_did(
    engine: Engine, athlete_id: uuid.UUID, now: datetime, *, week_start: date, replace: bool
) -> tuple[str, uuid.UUID | None]:
    """What `generate` did with `A_BRIEF` filled by the coach: ("answers", the plan) when
    it answered a plan already stored, ("stores", the plan) when it stored one, or its
    refusal's sentence and None."""
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, athlete_id)
        before = set(session.scalars(select(Plan.id)))
        try:
            plan = generate(
                session,
                athlete,
                INSTALLED,
                shipped_threshold_tests(),
                now,
                week_start=week_start,
                replace=replace,
                brief=A_BRIEF,
                why=WHY,
                by="coach",
            )
        except Refused as refused:
            return refused.sentence, None
        return ("answers" if plan.id in before else "stores"), plan.id


def what_the_answer_says(answer: GenerateAnswer, replace: bool) -> tuple[str, uuid.UUID | None]:
    """What `generate` does by the judgement, in its order: the stored plan answers, then
    the sentence in the way, then `ALREADY_PLANNED` unless `replace`, else it stores."""
    if answer.stored is not None:
        return "answers", answer.stored.id
    if answer.in_the_way is not None:
        return answer.in_the_way, None
    if answer.planned and not replace:
        return ALREADY_PLANNED, None
    return "stores", None


# --- the weeks ----------------------------------------------------------------------------


def not_planned(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_ready_athlete(session).id


def planned_with_the_same_brief(engine: Engine) -> uuid.UUID:
    athlete_id = not_planned(engine)
    generated(engine, athlete_id, brief=A_BRIEF, why=WHY)
    return athlete_id


def planned_and_changed_since(engine: Engine) -> uuid.UUID:
    """Planned with the brief, then a new FTP from today: the plan made would differ."""
    athlete_id = planned_with_the_same_brief(engine)
    with Session(engine) as session, session.begin():
        a_threshold(session, session.get_one(Athlete, athlete_id), "ftp", 260.0, TODAY)
    return athlete_id


def planned_and_edited(engine: Engine) -> uuid.UUID:
    """Planned with the brief, then its first session skipped by hand."""
    athlete_id = planned_with_the_same_brief(engine)
    changed_by_hand(engine, athlete_id, [SkipSession(listed_rows(engine, athlete_id)[0].id)])
    return athlete_id


def holding_a_locked_session(engine: Engine) -> uuid.UUID:
    """Planned with the brief and changed since, its first session locked by hand."""
    athlete_id = planned_and_changed_since(engine)
    with Session(engine) as session:
        (plan_id,) = session.scalars(select(Plan.id))
    lock_one(engine, plan_id)
    return athlete_id


WEEKS = {
    "not planned": (not_planned, GenerateAnswer(None, None, planned=False, edited=False)),
    "planned with the same brief": (planned_with_the_same_brief, None),
    "planned, changed since": (
        planned_and_changed_since,
        GenerateAnswer(None, None, planned=True, edited=False),
    ),
    "planned and edited": (
        planned_and_edited,
        GenerateAnswer(None, None, planned=True, edited=True),
    ),
    "holding a locked session": (
        holding_a_locked_session,
        GenerateAnswer(None, HOLDS_LOCKED, planned=True, edited=True),
    ),
}


@pytest.mark.parametrize("replace", [False, True])
@pytest.mark.parametrize("week", list(WEEKS))
def test_the_drafts_judgement_names_what_generate_then_does(
    engine: Engine, week: str, replace: bool
) -> None:
    setup, expected = WEEKS[week]
    athlete_id = setup(engine)
    tables = every_table(engine)

    draft = drafted(engine, athlete_id)

    assert every_table(engine) == tables
    assert draft.week == week_of(MONDAY)
    assert isinstance(draft.made, MadePlan)
    assert draft.made.inputs.brief_by == "coach"
    assert draft.answer is not None
    if expected is None:
        # The same brief on a week not edited: the plan stored answers.
        assert draft.answer.stored is not None
        assert (draft.answer.in_the_way, draft.answer.planned, draft.answer.edited) == (
            None,
            True,
            False,
        )
    else:
        assert draft.answer == expected
    said = what_the_answer_says(draft.answer, replace)

    done = what_generate_did(engine, athlete_id, LATER, week_start=MONDAY, replace=replace)

    if said[0] == "stores":
        assert done[0] == "stores"
    else:
        assert done == said


def test_a_week_begun_is_judged_as_generate_refuses_it(engine: Engine) -> None:
    # The week Generate makes now is never planned and begun: on a Monday whose week
    # is planned it is the next week. The judgement still says it for the week a
    # Generate names, as `generate` asks it.
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        synced(session, athlete, MONDAY_NOW)
        athlete_id = athlete.id
    generated(engine, athlete_id, MONDAY_NOW, week_start=MONDAY)
    with Session(engine) as session, session.begin():
        a_threshold(session, session.get_one(Athlete, athlete_id), "ftp", 260.0, TODAY)
    later = MONDAY_NOW + timedelta(hours=1)
    tables = every_table(engine)

    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        reading, inputs = asked_reading(
            session, athlete, INSTALLED, shipped_threshold_tests(), MONDAY, MONDAY
        )
        made = make_plan(inputs)
        assert isinstance(made, MadePlan)
        answer = what_generate_answers(session, athlete_id, reading, made)

    assert every_table(engine) == tables
    assert answer == GenerateAnswer(None, ALREADY_BEGUN, planned=True, edited=False)
    for replace in (False, True):
        assert what_generate_did(engine, athlete_id, later, week_start=MONDAY, replace=replace) == (
            ALREADY_BEGUN,
            None,
        )
    # The draft on that Monday is of the next week.
    assert drafted(engine, athlete_id, later).week == week_of(MONDAY + timedelta(days=7))


def test_a_refused_brief_comes_back_as_a_value(engine: Engine) -> None:
    athlete_id = not_planned(engine)
    tables = every_table(engine)

    draft = drafted(engine, athlete_id, brief=A_BRIEF_REFUSED)

    assert every_table(engine) == tables
    assert draft.made == BriefRefusal("split_not_the_sports")
    assert draft.answer is None
    assert draft.week == week_of(MONDAY)


def test_a_refused_week_comes_back_as_a_value(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        # Every day of the week the athlete cannot train: no window for a key session.
        for day in week_of(MONDAY).days:
            an_override(session, athlete, day, [])
        athlete_id = athlete.id
    tables = every_table(engine)

    draft = drafted(engine, athlete_id, brief=WeekBrief(split={"bike": 100}))

    assert every_table(engine) == tables
    assert isinstance(draft.made, Refusal)
    assert draft.made.sentence == "No window of the week is long enough for a key session."
    assert draft.answer is None


def test_what_is_missing_is_refused_as_generate_refuses_it(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id
    tables = every_table(engine)

    with pytest.raises(Refused) as caught:
        drafted(engine, athlete_id)

    assert caught.value.sentence.endswith("No methodology is chosen.")
    assert every_table(engine) == tables


def test_a_draft_with_no_brief_is_the_week_as_the_methodology_fills_it(engine: Engine) -> None:
    athlete_id = not_planned(engine)

    draft = drafted(engine, athlete_id, brief=None, why=None)

    assert isinstance(draft.made, MadePlan)
    assert draft.made.inputs.brief is None
    assert draft.answer == GenerateAnswer(None, None, planned=False, edited=False)
