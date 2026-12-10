"""Properties of the long key session in the week builder (long distance, stage 3, piece
3), over made-up inputs.

The examples come from the week strategies (`sports_week_inputs`, `bricks_week_inputs`,
`brief_week_inputs`, `doubles_week_inputs` and `kept_week_inputs`, with events near the
week where they draw them); every number in them is made up. The long mark is laid on
the drawn file (`long_laid`): one key template of the bike and one of the run, the
first or the second of its sport in each group, marked `long`, all else the same. The
cases worked out by hand are in `test_week_long.py`. That a week whose phase marks
nothing is built byte for byte as before was measured on drawn weeks against the
builder before the piece; the first property says the same of a mark the week never
reads.
"""

from collections import Counter
from dataclasses import replace

from hypothesis import assume, given
from hypothesis import strategies as st

from app.planner.distance import planned_phase
from app.planner.doubles import double_days
from app.planner.model import PlannedWeek
from app.planner.schedule import finding
from app.planner.week import SENTENCES, BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import is_long, long_key_ids, long_sports, validate_week
from tests.planner.test_week_brief_properties import narrowed_context
from tests.strategies import (
    bricks_week_inputs,
    brief_week_inputs,
    doubles_week_inputs,
    kept_week_inputs,
    long_laid,
    sports_week_inputs,
    week_inputs,
)


def marked(inputs: WeekInputs, at: int) -> WeekInputs:
    """The inputs on the drawn file with the bike's and the run's template number `at`
    marked long. A brief drawn against the file with nothing marked may ask a template
    now marked long beside a long session's length of its sport, which no checked brief
    asks: such an example is set aside."""
    methodology = long_laid(inputs.methodology, at=at)
    brief = inputs.brief
    if brief is not None and brief.keys is not None and brief.long is not None:
        phase = planned_phase(methodology, inputs.week.phase, inputs.distance)
        templates = {one.id: one for one in phase.key_sessions.templates}
        asked = {
            templates[one.template].sport for one in brief.keys if templates[one.template].long
        }
        assume(not asked & set(brief.long))
    return replace(inputs, methodology=methodology)


def week_strategies(events: bool) -> st.SearchStrategy[WeekInputs]:
    if events:
        return st.one_of(sports_week_inputs(events=True), bricks_week_inputs(events=True))
    return st.one_of(
        sports_week_inputs(),
        bricks_week_inputs(),
        brief_week_inputs(),
        doubles_week_inputs(),
    )


@given(week_inputs(), st.integers(0, 1))
def test_a_mark_on_a_sport_the_week_does_not_plan_changes_nothing(
    inputs: WeekInputs, at: int
) -> None:
    # A week of the bike alone reads no run template: the run's mark is never read.
    laid = replace(inputs, methodology=long_laid(inputs.methodology, at=at, sports=("run",)))
    assert build_week(laid) == build_week(inputs)


def _passes_every_check_with_one_long_session_a_sport(inputs: WeekInputs) -> None:
    answer = build_week(inputs)

    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, Refusal):
        assert answer.sentence == SENTENCES[answer.case]
        return
    context = narrowed_context(inputs)
    alone = PlannedWeek(
        inputs.week.week,
        inputs.week.phase,
        tuple(sorted(inputs.kept, key=lambda one: (one.day, one.start_seconds))),
    )
    baseline = {finding(one) for one in validate_week(alone, context)}
    assert {finding(one) for one in validate_week(answer.week, context)} <= baseline
    # At most one long session a sport: an easy one called long or a long key session,
    # never both, beyond what the kept sessions hold alone. The double days are set
    # aside: their templates are chosen by their own rule (R2 of double-threshold days),
    # which may put a template marked long on two double days of one week (an open
    # point of the piece); a sport whose double days hold its long session takes no
    # other long session.
    phase = inputs.methodology.phase(inputs.week.phase)
    ids = long_key_ids(phase)
    of_doubles = {one for pair in double_days(answer.week.sessions, phase).values() for one in pair}
    held = Counter(
        one.sport
        for one in answer.week.sessions
        if is_long(one, ids) and one not in of_doubles and one not in inputs.kept
    )
    already = long_sports((*inputs.kept, *of_doubles), ids)
    for sport, times in held.items():
        assert times <= (0 if sport in already else 1)


@given(week_strategies(events=False), st.integers(0, 1))
def test_a_week_with_a_long_key_template_passes_every_check_with_one_long_session_a_sport(
    inputs: WeekInputs, at: int
) -> None:
    _passes_every_check_with_one_long_session_a_sport(marked(inputs, at))


@given(week_strategies(events=True), st.integers(0, 1))
def test_with_events_a_week_with_a_long_key_template_passes_every_check(
    inputs: WeekInputs, at: int
) -> None:
    _passes_every_check_with_one_long_session_a_sport(marked(inputs, at))


@given(kept_week_inputs(), st.integers(0, 1))
def test_around_kept_sessions_a_week_with_a_long_key_template_adds_no_violation(
    inputs: WeekInputs, at: int
) -> None:
    _passes_every_check_with_one_long_session_a_sport(marked(inputs, at))


def _never_refused_only_for_the_mark(inputs: WeekInputs, at: int) -> None:
    alone = build_week(inputs)
    if isinstance(alone, Refusal):
        return
    laid = marked(inputs, at)
    # A brief that asks a template now marked long twice is set aside: its second gives
    # way (a week holds one long key session a sport at most), so that week is another
    # week than the one without the mark, which may pass where the other does not (an
    # open point of the piece).
    brief = laid.brief
    if brief is not None and brief.keys is not None:
        phase = planned_phase(laid.methodology, laid.week.phase, laid.distance)
        marked_ids = long_key_ids(phase)
        asked = Counter(one.template for one in brief.keys if one.template in marked_ids)
        assume(all(times == 1 for times in asked.values()))
    answer = build_week(laid)
    assert isinstance(answer, BuiltWeek), answer


@given(week_strategies(events=False), st.integers(0, 1))
def test_a_week_built_with_the_mark_off_is_built_with_it_on(inputs: WeekInputs, at: int) -> None:
    # L4: a long key session that fits nowhere gives way to its sport's next template
    # not marked long before a count is given up.
    _never_refused_only_for_the_mark(inputs, at)


@given(week_strategies(events=True), st.integers(0, 1))
def test_with_events_a_week_built_with_the_mark_off_is_built_with_it_on(
    inputs: WeekInputs, at: int
) -> None:
    _never_refused_only_for_the_mark(inputs, at)
