"""Properties of the commands that edit a week (spec 12.1, step 11 of stage 3).

Drawn by `tests.strategies.edit_cases`: a week with legs of bricks and every sport,
its sessions' flags and statuses, a today in or around it, and one to four commands,
some naming sessions and templates that exist and some that do not.
"""

from hypothesis import given

from app.editing.commands import SENTENCES, AddSession, Refusal, apply
from tests.strategies import EditCase, edit_cases


@given(edit_cases())
def test_apply_answers_and_never_raises(case: EditCase) -> None:
    answer = apply(case.sessions, case.commands, case.editing)

    if isinstance(answer, Refusal):
        assert answer.case in SENTENCES
        assert 0 <= answer.at < max(len(case.commands), 1)
        return
    week = case.editing.week
    stored = case.sessions
    added = sum(isinstance(command, AddSession) for command in case.commands)
    assert len(answer) == len(stored) + added
    # Every session given is there once, in its order, with its id.
    assert [one.id for one in answer[: len(stored)]] == [one.id for one in stored]
    assert all(one.id is None for one in answer[len(stored) :])
    for before, after in zip(stored, answer, strict=False):
        if before.session.day < case.editing.today or before.status == "deleted":
            assert after == before
    for one in answer:
        assert week.first_day <= one.session.day <= week.last_day
    assert answer != stored


@given(edit_cases())
def test_apply_is_the_same_on_the_same_inputs(case: EditCase) -> None:
    assert apply(case.sessions, case.commands, case.editing) == apply(
        case.sessions, case.commands, case.editing
    )
