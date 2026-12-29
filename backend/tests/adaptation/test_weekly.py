"""The weekly adaptation rules, pure (`app.adaptation.weekly`, spec 13.2; step 5 of stage 4).

Every load, session and level here is made up, and every expected value is worked out by
hand from the rules. The week to be made starts on Monday 18 January 2027; the week
judged is the week of Monday 11 January.
"""

import uuid
from collections.abc import Mapping, Sequence
from datetime import date, time, timedelta
from typing import Any, get_args

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.adaptation.weekly import (
    ABOVE,
    BASIS_SENTENCES,
    BELOW,
    BELOW_RANGE_HOLDS,
    COUNTS_SENTENCE,
    EFFORT_HOLDS,
    EFFORT_SENTENCE,
    LEVEL_SENTENCES,
    LOAD_UNJUDGED,
    OUTCOME_COUNTS,
    OUTCOME_SENTENCES,
    PROPOSAL_RULE_OF,
    PROPOSAL_SENTENCES,
    RUN_WEEKS,
    Adaptation,
    BasisRule,
    Climb,
    CssProposal,
    Found,
    KeySession,
    LevelRule,
    LoadUnjudged,
    Outcome,
    PaceProposal,
    Proposal,
    ProposalRule,
    adapt,
    climbs_of,
    last_planned,
    outcome_of,
    runs_of,
    standing_level,
    week_load,
)
from app.athlete.check_in import EFFORT_MAX
from app.athlete.ftp import Basis as FtpBasis
from app.athlete.week import Week, week_of
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.primitives import Ladder
from tests.planner import reference

WEEK = week_of(date(2027, 1, 18))
JUDGED = week_of(date(2027, 1, 11))
MON, SAT, SUN = JUDGED.first_day, date(2027, 1, 16), JUDGED.last_day


def ladder(advance_after: int = 2, *, hold_on_miss: bool = True) -> Ladder:
    """A made-up ladder, not a file's."""
    return Ladder.model_validate(
        {
            "strategy": "ladder",
            "params": {"advance_after": advance_after, "hold_on_miss": hold_on_miss},
        }
    )


# Two made-up templates: "a" of three levels, "b" of two.
CLIMBS = {"a": Climb(levels=3, ladder=ladder()), "b": Climb(levels=2, ladder=ladder())}

_ids = iter(range(1, 10_000))


def key(template_id: str, level: int | None, day: date, at: str = "07:00") -> KeySession:
    return KeySession(
        id=uuid.UUID(int=next(_ids)),
        template_id=template_id,
        level=level,
        day=day,
        start=time.fromisoformat(at),
    )


def weeks_back(weeks: int, weekday: int = 1) -> date:
    """A day `weeks` weeks before the week to be made, on `weekday` (0 is Monday)."""
    return WEEK.first_day - timedelta(weeks=weeks) + timedelta(days=weekday)


def adapted(
    history: Sequence[KeySession] = (),
    found: Mapping[uuid.UUID, Found] | None = None,
    *,
    target: float | None = 300.0,
    done: Mapping[date, float] | None = None,
    series_last_day: date | None = SUN,
    planned: Mapping[date, float] | None = None,
    set_in_a_brief: Sequence[date] = (),
    cycle_weeks: int = 4,
    climbs: Mapping[str, Climb] = CLIMBS,
    proposal: Proposal | None = None,
    run_proposal: PaceProposal | None = None,
    swim_proposal: CssProposal | None = None,
) -> Adaptation:
    return adapt(
        WEEK,
        target=target,
        done={MON: 300.0} if done is None else done,
        series_last_day=series_last_day,
        planned=planned or {},
        set_in_a_brief=set_in_a_brief,
        cycle_weeks=cycle_weeks,
        history=history,
        found=found or {},
        climbs=climbs,
        proposal=proposal,
        run_proposal=run_proposal,
        swim_proposal=swim_proposal,
    )


def done_as_planned(**work: object) -> Found:
    return Found(kind="done_as_planned", **work)  # type: ignore[arg-type]


DONE = Found(kind="done_as_planned")
PARTIAL = Found(kind="partial")
EXCEEDED = Found(kind="exceeded")
MISSED = Found(kind="missed")


def climbed(
    kinds: Sequence[Found | None], *, level: int | None = 1, climbs: Mapping[str, Climb] = CLIMBS
) -> Adaptation:
    """Template "a" at `level`, one session a week at it, oldest first, the last in the week
    judged, each known as `kinds` says (None: not known)."""
    history = [key("a", level, weeks_back(len(kinds) - index)) for index, _ in enumerate(kinds)]
    found = {one.id: kind for one, kind in zip(history, kinds, strict=True) if kind is not None}
    return adapted(history, found, climbs=climbs)


# --- 1. the week's load ---------------------------------------------------------------------


def judged(
    target: float | None, done: float, series_last_day: date | None = SUN
) -> tuple[str | None, str | None, float | None]:
    # The load done is split over Monday and Saturday; a day outside the week is not read.
    loads = {MON: done / 2, SAT: done / 2, SUN + timedelta(days=1): 999.0, MON - timedelta(1): 9.0}
    found = week_load(JUDGED, target=target, done=loads, series_last_day=series_last_day)
    return found.verdict, found.unjudged, found.ratio


def test_a_week_on_target_is_within() -> None:
    assert judged(300.0, 300.0) == ("within", None, 1.0)


@pytest.mark.parametrize(
    ("done", "verdict"),
    [
        # 170 of 200 is exactly 85%, 230 of 200 exactly 115%: both ends within.
        (170.0, "within"),
        (230.0, "within"),
        # 169 is 84.5%, below; 231 is 115.5%, above.
        (169.0, "below"),
        (231.0, "above"),
    ],
)
def test_both_ends_are_within_and_just_past_them_is_not(done: float, verdict: str) -> None:
    assert judged(200.0, done)[0] == verdict


def test_the_ends_are_the_constants() -> None:
    assert (BELOW, ABOVE, BELOW_RANGE_HOLDS, RUN_WEEKS) == (0.85, 1.15, 0.5, 12)


def test_the_load_done_is_the_sum_of_the_weeks_seven_days() -> None:
    found = week_load(
        JUDGED,
        target=300.0,
        done={MON: 100.0, SAT: 50.5, SUN: 0.25, SUN + timedelta(days=1): 1000.0},
        series_last_day=SUN + timedelta(days=1),
    )
    assert (found.target, found.done) == (300.0, 150.75)


def test_a_target_of_zero_is_not_judged() -> None:
    assert judged(0.0, 50.0) == (None, "no_target", None)


def test_a_week_not_generated_is_not_judged() -> None:
    assert judged(None, 50.0) == (None, "not_generated", None)


@pytest.mark.parametrize("last_day", [SAT, None])
def test_a_series_that_does_not_hold_the_sunday_is_not_judged(last_day: date | None) -> None:
    found = week_load(JUDGED, target=300.0, done={MON: 300.0}, series_last_day=last_day)
    assert (found.verdict, found.unjudged, found.done, found.ratio) == (
        None,
        "series_short",
        None,
        None,
    )


def test_a_week_not_generated_is_said_before_a_short_series() -> None:
    assert judged(None, 50.0, SAT)[1] == "not_generated"


def test_a_week_judged_is_a_week_of_the_calendar() -> None:
    with pytest.raises(ValueError, match="Monday"):
        week_load(
            Week(SAT, SAT + timedelta(days=6)),
            target=1.0,
            done={},
            series_last_day=None,
        )


# --- 2. what the next week builds on --------------------------------------------------------


@pytest.mark.parametrize(
    ("done", "target", "rule", "held"),
    [
        (360.0, 300.0, "raise_held", True),
        (300.0, 300.0, "builds_as_planned", False),
        (200.0, 300.0, "builds_on_done", False),
        (200.0, None, "load_not_judged", False),
    ],
)
def test_the_raise_is_held_only_after_a_week_above(
    done: float, target: float | None, rule: BasisRule, held: bool
) -> None:
    basis = adapted(target=target, done={MON: done}).basis
    assert (basis.rule, basis.raise_held) == (rule, held)
    assert basis.sentence == BASIS_SENTENCES[rule]


def test_below_changes_no_number_the_reference_is_the_load_done() -> None:
    # The four weeks before: 21 December 400, 28 December 250, 4 January 280, and the week
    # judged, 11 January, 200 of a target of 300. The reference is the heaviest done: 400,
    # from the week of 21 December; nothing planned counts where the series holds the day.
    done = {
        date(2026, 12, 22): 400.0,
        date(2026, 12, 29): 250.0,
        date(2027, 1, 5): 280.0,
        date(2027, 1, 12): 200.0,
    }
    found = adapted(done=done, planned={date(2027, 1, 12): 900.0})
    assert found.load.verdict == "below"
    assert (found.basis.reference_load, found.basis.reference_monday) == (
        400.0,
        date(2026, 12, 21),
    )


def test_a_week_set_in_a_brief_stops_the_look_back_as_today() -> None:
    done = {date(2026, 12, 22): 400.0, date(2027, 1, 5): 280.0, date(2027, 1, 12): 200.0}
    found = adapted(done=done, set_in_a_brief=[date(2027, 1, 4)])
    # 11 and 4 January only: 280, from the week of 4 January.
    assert (found.basis.reference_load, found.basis.reference_monday) == (
        280.0,
        date(2027, 1, 4),
    )


# --- 3. each key template's level -----------------------------------------------------------


def only(adaptation: Adaptation) -> tuple[int, int, int, int, LevelRule]:
    (one,) = adaptation.templates
    return one.level, one.counted, one.needed, one.after, one.rule


def test_two_done_advance() -> None:
    assert only(climbed([DONE, DONE])) == (1, 2, 2, 2, "advances")


def test_done_then_partial_holds_at_one_of_two() -> None:
    assert only(climbed([DONE, PARTIAL])) == (1, 1, 2, 1, "holds")


def test_done_missed_done_advances() -> None:
    found = climbed([DONE, MISSED, DONE])
    assert only(found) == (1, 2, 2, 2, "advances")
    assert [one.outcome for one in found.templates[0].run] == ["done", "missed", "done"]


def test_partial_partial_holds_at_none_of_two() -> None:
    assert only(climbed([PARTIAL, PARTIAL])) == (1, 0, 2, 1, "holds")


def test_a_session_exceeded_counts() -> None:
    assert only(climbed([EXCEEDED, DONE])) == (1, 2, 2, 2, "advances")


def test_a_session_over_the_ceiling_does_not_count() -> None:
    found = climbed([done_as_planned(over_ceiling=True), DONE])
    assert only(found) == (1, 1, 2, 1, "holds")
    assert found.templates[0].run[0].outcome == "over_ceiling"


@pytest.mark.parametrize("channel", ["power", "pace"])
def test_more_than_half_below_the_range_does_not_count_and_exactly_half_does(
    channel: str,
) -> None:
    more = done_as_planned(channel=channel, found=600, below=301)
    half = done_as_planned(channel=channel, found=600, below=300)
    assert only(climbed([more, DONE])) == (1, 1, 2, 1, "holds")
    assert only(climbed([half, DONE])) == (1, 2, 2, 2, "advances")


def test_below_the_range_on_heart_rate_is_not_read() -> None:
    lagging = done_as_planned(channel="heart_rate", found=600, below=600)
    assert only(climbed([lagging, DONE])) == (1, 2, 2, 2, "advances")


def test_no_work_found_is_not_below_the_range() -> None:
    assert outcome_of(done_as_planned(channel="power", found=0, below=0)) == "done"


def test_a_session_exceeded_below_the_range_does_not_count() -> None:
    assert outcome_of(Found(kind="exceeded", channel="pace", found=10, below=6)) == "below_range"


def test_a_session_not_judged_is_left_out() -> None:
    # Unpaired and not yet missed, or paired with no class: no verdict.
    found = climbed([DONE, None, Found(kind=None), DONE])
    assert only(found) == (1, 2, 2, 2, "advances")
    assert [one.outcome for one in found.templates[0].run] == [
        "done",
        "not_judged",
        "not_judged",
        "done",
    ]
    assert [one.counts for one in found.templates[0].run] == [True, None, None, True]


@pytest.mark.parametrize(
    ("found", "outcome"),
    [
        # In the order of precedence.
        (Found(kind="missed", over_ceiling=True), "missed"),
        (Found(kind="partial", over_ceiling=True, channel="power", found=10, below=9), "partial"),
        (
            Found(kind="done_as_planned", over_ceiling=True, channel="power", found=10, below=9),
            "over_ceiling",
        ),
        (Found(kind="done_as_planned", channel="power", found=10, below=9), "below_range"),
        # An effort of 9 or 10 comes after all of those, and before what counts.
        (Found(kind="missed", effort=9), "missed"),
        (Found(kind="partial", effort=10), "partial"),
        (Found(kind="done_as_planned", over_ceiling=True, effort=9), "over_ceiling"),
        (Found(kind="exceeded", over_ceiling=True, effort=10), "over_ceiling"),
        (
            Found(kind="done_as_planned", channel="power", found=10, below=9, effort=9),
            "below_range",
        ),
        (Found(kind="done_as_planned", effort=9), "rated_hard"),
        (Found(kind="done_as_planned", effort=10), "rated_hard"),
        (Found(kind="exceeded", effort=9), "rated_hard"),
        (Found(kind="exceeded", effort=10), "rated_hard"),
        # Half of the work below its range is not below range.
        (Found(kind="exceeded", channel="pace", found=10, below=5, effort=9), "rated_hard"),
        (Found(kind="done_as_planned", effort=8), "done"),
        (Found(kind="exceeded", effort=8), "exceeded"),
        (Found(kind="done_as_planned", effort=1), "done"),
        (Found(kind="done_as_planned"), "done"),
        (Found(kind="exceeded"), "exceeded"),
        (Found(kind=None, effort=10), "not_judged"),
        # No class: not judged, whatever its work says (ruling 5).
        (Found(kind=None, over_ceiling=True), "not_judged"),
        (None, "not_judged"),
    ],
)
def test_the_outcomes_order_of_precedence(found: Found | None, outcome: Outcome) -> None:
    assert outcome_of(found) == outcome


@given(
    kind=st.sampled_from([None, "unplanned", "missed", "partial", "done_as_planned", "exceeded"]),
    channel=st.sampled_from([None, "power", "pace", "heart_rate"]),
    laid=st.integers(0, 40).flatmap(lambda n: st.tuples(st.just(n), st.integers(0, n))),
    over_ceiling=st.booleans(),
    effort=st.sampled_from([None, *range(1, EFFORT_HOLDS)]),
)
def test_with_no_effort_or_a_lower_one_an_outcome_is_what_it_was_before_efforts_were_read(
    kind: Any, channel: Any, laid: tuple[int, int], over_ceiling: bool, effort: int | None
) -> None:
    found, below = laid
    if kind in (None, "unplanned"):
        before = "not_judged"
    elif kind in ("missed", "partial"):
        before = kind
    elif over_ceiling:
        before = "over_ceiling"
    elif channel in ("power", "pace") and below * 2 > found:
        before = "below_range"
    else:
        before = "done" if kind == "done_as_planned" else "exceeded"

    assert (
        outcome_of(
            Found(
                kind=kind,
                channel=channel,
                found=found,
                below=below,
                over_ceiling=over_ceiling,
                effort=effort,
            )
        )
        == before
    )


def test_two_sessions_rated_9_hold_a_level_that_two_rated_8_raise() -> None:
    hard = climbed([done_as_planned(effort=9), done_as_planned(effort=9)])
    assert only(hard) == (1, 0, 2, 1, "holds")
    assert [one.outcome for one in hard.templates[0].run] == ["rated_hard", "rated_hard"]
    assert [one.counts for one in hard.templates[0].run] == [False, False]
    assert hard.levels() == {"a": 1}

    easier = climbed([done_as_planned(effort=8), done_as_planned(effort=8)])
    assert only(easier) == (1, 2, 2, 2, "advances")
    # One rated 9 between two that count takes nothing from them.
    assert only(climbed([DONE, done_as_planned(effort=9), DONE])) == (1, 2, 2, 2, "advances")


@pytest.mark.parametrize(
    "file",
    [
        reference.POLARIZED_FILE,
        reference.PYRAMIDAL_FILE,
        reference.NORWEGIAN_FILE,
        reference.LONG_DISTANCE_FILE,
    ],
)
def test_an_effort_of_9_holds_every_level_of_a_shipped_file_that_an_8_raises(file: str) -> None:
    climbs = climbs_of(load_file(INSTALLED_DIR / file))
    assert climbs
    for template_id, climb in climbs.items():
        needed = climb.ladder.params.advance_after
        for level in range(climb.levels - 1):
            history = [key(template_id, level, weeks_back(needed - n)) for n in range(needed)]
            for effort, after, rule in ((9, level, "holds"), (8, level + 1, "advances")):
                found = adapted(
                    history,
                    {one.id: done_as_planned(effort=effort) for one in history},
                    climbs=climbs,
                )
                (one,) = found.templates
                assert (one.template_id, one.after, one.rule) == (template_id, after, rule)


def test_the_top_level_stays() -> None:
    assert only(climbed([DONE, DONE], level=2)) == (2, 2, 2, 2, "at_top")


def test_a_level_past_the_last_stands_at_the_last_as_the_builder_takes_it() -> None:
    assert only(climbed([DONE, DONE], level=7)) == (2, 2, 2, 2, "at_top")


def test_a_level_of_none_stands_at_the_first() -> None:
    assert only(climbed([DONE, DONE], level=None)) == (0, 2, 2, 1, "advances")


def test_levels_of_none_and_zero_are_one_run_at_the_first() -> None:
    # None, 0, None: each stands at level 0 (a level stored as none through an edit), so
    # the three are one run, and two done of them advance.
    history = [
        key("a", None, weeks_back(3)),
        key("a", 0, weeks_back(2)),
        key("a", None, weeks_back(1)),
    ]
    found = adapted(history, {history[0].id: PARTIAL, history[1].id: DONE, history[2].id: DONE})
    assert [one.id for one in found.templates[0].run] == [one.id for one in history]
    assert only(found) == (0, 2, 2, 1, "advances")


def test_two_levels_past_the_last_are_one_run_at_the_last() -> None:
    # "a" has three levels, 0 to 2: 5 and 7 both stand at 2.
    history = [key("a", 5, weeks_back(2)), key("a", 7, weeks_back(1))]
    found = adapted(history, {one.id: DONE for one in history})
    assert [one.id for one in found.templates[0].run] == [one.id for one in history]
    assert only(found) == (2, 2, 2, 2, "at_top")


def test_a_level_is_read_as_the_builder_takes_it() -> None:
    assert [standing_level(one, 3) for one in (None, 0, 1, 2, 3, 9)] == [0, 0, 1, 2, 2, 2]


def test_a_level_set_by_hand_or_in_a_brief_starts_a_new_run() -> None:
    # Two done at level 1, then one at level 2, set by hand: the run is that one alone.
    history = [
        key("a", 1, weeks_back(3)),
        key("a", 1, weeks_back(2)),
        key("a", 2, weeks_back(1)),
    ]
    found = adapted(history, {one.id: DONE for one in history})
    assert only(found) == (2, 1, 2, 2, "at_top")
    assert [one.id for one in found.templates[0].run] == [history[2].id]
    # Lowered by hand to 0 after two at 1: the run at 0 is the last alone, and holds.
    lowered = [*history[:2], key("a", 0, weeks_back(1))]
    found = adapted(lowered, {one.id: DONE for one in lowered})
    assert only(found) == (0, 1, 2, 0, "holds")


def test_a_session_older_than_twelve_weeks_is_left_out_of_the_run() -> None:
    # Monday 26 October 2026 is 12 weeks before 18 January 2027 and is read; the Sunday
    # before it is not.
    oldest = key("a", 1, WEEK.first_day - timedelta(weeks=RUN_WEEKS, days=1))
    first = key("a", 1, WEEK.first_day - timedelta(weeks=RUN_WEEKS))
    last = key("a", 1, weeks_back(1))
    found = adapted([oldest, first, last], {one.id: DONE for one in (oldest, first, last)})
    assert [one.id for one in found.templates[0].run] == [first.id, last.id]
    assert only(found) == (1, 2, 2, 2, "advances")
    # With only the oldest, the template is answered with an empty run, at its level.
    alone = adapted([oldest], {oldest.id: DONE})
    assert only(alone) == (1, 0, 2, 1, "holds")
    assert alone.templates[0].run == ()


def test_a_session_of_the_week_to_be_made_or_later_is_not_read() -> None:
    inside = key("a", 1, weeks_back(1))
    later = key("a", 2, WEEK.first_day)
    found = adapted([inside, later], {inside.id: DONE, later.id: DONE})
    assert only(found) == (1, 1, 2, 1, "holds")


def test_the_latest_by_day_start_and_id_gives_the_level() -> None:
    # Two on the same day: the later start, at level 2, is the latest, whatever the order given.
    early = key("a", 1, weeks_back(1), "07:00")
    late = key("a", 2, weeks_back(1), "18:00")
    found = adapted([late, early], {early.id: DONE, late.id: DONE})
    assert only(found) == (2, 1, 2, 2, "at_top")


def test_a_template_never_planned_is_not_in_the_answer() -> None:
    found = adapted([key("a", 1, weeks_back(1))])
    assert [one.template_id for one in found.templates] == ["a"]


def test_a_template_without_a_climb_is_not_in_the_answer_but_keeps_its_level() -> None:
    history = [key("a", 1, weeks_back(1)), key("c", 2, weeks_back(1), "09:00")]
    found = adapted(history, {one.id: DONE for one in history})
    assert [one.template_id for one in found.templates] == ["a"]
    assert found.levels() == {"a": 1, "c": 2}


def test_a_ladder_without_hold_on_miss_counts_every_session_judged() -> None:
    counting = {"a": Climb(levels=3, ladder=ladder(hold_on_miss=False))}
    found = climbed([MISSED, None, PARTIAL], climbs=counting)
    assert only(found) == (1, 2, 2, 2, "advances")
    assert only(climbed([MISSED, None], climbs=counting)) == (1, 1, 2, 1, "holds")


def test_a_ladder_of_three_needs_three() -> None:
    three = {"a": Climb(levels=3, ladder=ladder(3))}
    assert only(climbed([DONE, DONE], climbs=three)) == (1, 2, 3, 1, "holds")
    assert only(climbed([DONE, DONE, DONE], climbs=three)) == (1, 3, 3, 2, "advances")


def test_the_levels_taken_are_the_last_planned_with_each_advance() -> None:
    history = [
        key("a", 1, weeks_back(2)),
        key("a", 1, weeks_back(1)),
        key("b", 0, weeks_back(2), "09:00"),
        key("b", 0, weeks_back(1), "09:00"),
        key("c", 3, weeks_back(1), "12:00"),
        key("d", 0, weeks_back(1), "13:00"),
    ]
    found = adapted(history, {one.id: DONE for one in history})
    assert found.last_planned == {"a": 1, "c": 3}
    # "a" from 1 to 2 and "b" from 0 to 1; "c" as last planned; "d" at 0 left out.
    assert found.levels() == {"a": 2, "b": 1, "c": 3}


def test_with_no_advance_the_levels_taken_are_the_last_planned() -> None:
    history = [
        key("a", 1, weeks_back(2)),
        key("a", 1, weeks_back(1)),
        key("b", 1, weeks_back(1), "09:00"),
        key("c", 3, weeks_back(1), "12:00"),
    ]
    found = adapted(history, {history[0].id: DONE, history[1].id: PARTIAL})
    assert [one.rule for one in found.templates] == ["holds", "at_top"]
    assert found.levels() == found.last_planned == last_planned(history, WEEK)


def test_a_level_never_goes_down() -> None:
    for kinds in ([MISSED, MISSED], [PARTIAL], [None], []):
        for one in climbed(kinds, level=1).templates:
            assert one.after >= one.level


def test_runs_name_the_sessions_whose_outcomes_are_read() -> None:
    history = [key("a", 1, weeks_back(2)), key("b", 0, weeks_back(1)), key("x", 4, weeks_back(1))]
    runs = runs_of(history, WEEK, CLIMBS)
    assert {template: [one.id for one in run.sessions] for template, run in runs.items()} == {
        "a": [history[0].id],
        "b": [history[1].id],
    }


# --- the templates of a file ----------------------------------------------------------------


def test_the_templates_of_a_file_with_a_ladder_are_its_key_templates_with_levels() -> None:
    polarized = reference.polarized()
    climbs = climbs_of(polarized)
    assert sorted(climbs) == sorted(
        one.id for one in polarized.methodology.key_sessions.templates if one.levels
    )
    # The bike's short intervals: five levels, two completed sessions to move on.
    short = climbs["bike_short_intervals"]
    assert (short.levels, short.ladder.params.advance_after, short.ladder.params.hold_on_miss) == (
        5,
        2,
        True,
    )


def test_a_template_without_levels_or_without_a_ladder_is_not_climbed() -> None:
    loaded = reference.polarized()
    base = loaded.methodology
    first, second, *rest = base.key_sessions.templates
    templates = (
        first.model_copy(update={"progression": None}),
        second.model_copy(update={"levels": None, "progression": None}),
        *rest,
    )
    made_up = LoadedMethodology(
        methodology=base.model_copy(
            update={"key_sessions": base.key_sessions.model_copy(update={"templates": templates})}
        ),
        sha256="0" * 64,
        file_name="made_up.yaml",
    )
    climbs = climbs_of(made_up)
    assert first.id not in climbs
    assert second.id not in climbs
    assert sorted(climbs) == sorted(one.id for one in rest)
    # A session of such a template is not in the answer, and keeps its level.
    history = [key(first.id, 2, weeks_back(1)), key(rest[0].id, 1, weeks_back(1), "09:00")]
    found = adapted(history, {one.id: DONE for one in history}, climbs=climbs)
    assert [one.template_id for one in found.templates] == [rest[0].id]
    assert found.levels()[first.id] == 2


# --- 4. the proposal ------------------------------------------------------------------------


def test_the_proposal_is_handed_in() -> None:
    assert adapted().proposal is None
    assert adapted().proposal_rule == "no_proposal"
    standing = Proposal(value=262, in_force=250.0, basis="twenty_minutes")
    assert adapted(proposal=standing).proposal == standing
    assert adapted(proposal=standing).proposal_rule == "proposal_stands"


def test_a_proposal_from_shorter_efforts_has_its_own_rule() -> None:
    standing = Proposal(value=262, in_force=250.0, basis="shorter_efforts")
    assert adapted(proposal=standing).proposal_rule == "shorter_proposal_stands"
    assert PROPOSAL_SENTENCES["shorter_proposal_stands"] != PROPOSAL_SENTENCES["proposal_stands"]


def test_each_basis_has_its_rule_and_each_rule_that_stands_its_basis() -> None:
    assert set(PROPOSAL_RULE_OF) == set(get_args(FtpBasis))
    assert set(PROPOSAL_RULE_OF.values()) == set(get_args(ProposalRule)) - {"no_proposal"}


def test_the_run_and_swim_proposals_are_handed_in_with_their_rules_and_sentences() -> None:
    # Step A6 of stage 5: none by default, each as handed in, the bike's untouched.
    assert (adapted().run_proposal, adapted().swim_proposal) == (None, None)
    pace = PaceProposal(value=278, in_force=285)
    css = CssProposal(value=99.5, in_force=104.5)
    found = adapted(run_proposal=pace, swim_proposal=css)
    assert (found.run_proposal, found.swim_proposal, found.proposal) == (pace, css, None)
    assert (pace.rule, css.rule) == ("pace_proposal_stands", "css_proposal_stands")
    # The contract's fixed sentences, word for word.
    assert pace.sentence == (
        "A threshold pace proposal stands, from your best run efforts. Only you confirm a"
        " threshold."
    )
    assert css.sentence == (
        "A CSS proposal stands, from your fastest 400 m and 200 m laps. Only you confirm a"
        " threshold."
    )


# --- the sentences --------------------------------------------------------------------------


def test_every_rule_and_outcome_has_its_one_sentence() -> None:
    assert set(BASIS_SENTENCES) == set(get_args(BasisRule))
    assert set(LEVEL_SENTENCES) == set(get_args(LevelRule))
    assert set(PROPOSAL_SENTENCES) == set(get_args(ProposalRule))
    assert set(LOAD_UNJUDGED) == set(get_args(LoadUnjudged))
    assert set(OUTCOME_SENTENCES) == set(OUTCOME_COUNTS) == set(get_args(Outcome))
    # The order of precedence is the order of the outcomes.
    assert list(OUTCOME_COUNTS) == list(get_args(Outcome))


def test_a_sentence_holds_no_number_but_the_constants() -> None:
    sentences = [
        *BASIS_SENTENCES.values(),
        *LEVEL_SENTENCES.values(),
        COUNTS_SENTENCE,
        EFFORT_SENTENCE,
        *PROPOSAL_SENTENCES.values(),
        *LOAD_UNJUDGED.values(),
        *OUTCOME_SENTENCES.values(),
    ]
    numbers = {"85%", "115%", "50%", "9", "10"}
    for sentence in sentences:
        for word in sentence.replace(".", " ").replace(",", " ").split():
            if any(character.isdigit() for character in word):
                assert word in numbers, sentence
    assert "85%" in BASIS_SENTENCES["builds_on_done"]
    assert "115%" in BASIS_SENTENCES["raise_held"]
    assert "50%" in OUTCOME_SENTENCES["below_range"]


def test_the_sentences_of_an_effort_are_these_words() -> None:
    """ "9 or 10" is right only while the rule starts one below the top of the scale: with
    either number changed, these words must be written again, with their translations."""
    assert EFFORT_HOLDS + 1 == EFFORT_MAX
    assert OUTCOME_SENTENCES["rated_hard"] == "Rated 9 or 10 for effort: it does not count."
    assert COUNTS_SENTENCE == (
        "A session counts when it was done as planned or exceeded, unless most of its work was"
        " below target, it went over its heart rate ceiling or you rated its effort 9 or 10."
    )
    assert EFFORT_SENTENCE == (
        "Rated 9 or 10 for effort, so this session does not count towards the next level."
    )
