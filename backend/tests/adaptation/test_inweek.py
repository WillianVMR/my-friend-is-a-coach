"""The rules that adapt the week under way (`app.adaptation.inweek`; spec 13.2, step 8 of
stage 4).

The week is the made-up plain week of the week builder's tests (`tests.editing.
test_regenerate`): the Polarized file's build phase, Monday 23 to Sunday 29 November
2026, the usual windows (Monday and Wednesday 18:00 to 20:00, Tuesday and Thursday
06:00 to 08:00, no Friday, Saturday 08:00 to 13:00, Sunday 08:00 to 11:00) and
preferences (easy rides outdoors), an FTP of 250 W:

    1  Monday     18:00  short intervals, level 1   70 min  key
    2  Tuesday    06:00  easy ride outdoors         105 min
    3  Wednesday  18:00  long intervals, level 0    65 min  key
    4  Saturday   08:00  easy ride outdoors         230 min  long
    5  Sunday     08:00  easy ride outdoors         110 min

The judge is the editor itself (`apply` and `preview`), as the read hands it in, unless
a test says it stands in for it to try the order of the rules alone. Every expected
command is worked out by hand beside it.
"""

import dataclasses
from collections.abc import Mapping, Sequence
from datetime import date, time
from uuid import UUID

from app.adaptation.inweek import (
    CHANGE_RULE,
    CHANGE_SENTENCES,
    NOTE_RULE,
    NOTE_SENTENCES,
    RULES,
    Adaptation,
    Judge,
    Proposal,
    WeekNow,
    adapt,
    easy_template,
    is_made_up,
)
from app.athlete.availability import Window
from app.editing.commands import (
    AddSession,
    Command,
    Editing,
    Held,
    MoveSession,
    RegenerateWeek,
    ReplaceSession,
    SkipSession,
    apply,
)
from app.editing.preview import Checked, preview
from app.methodology.benchmark_rides import shipped
from app.planner.model import PlannedSession
from app.planner.sessions import benchmark_session
from app.planner.written import build, parse_session
from tests.editing.test_regenerate import an_id, plain
from tests.planner.plans import SNAPSHOT
from tests.planner.week_inputs import (
    LONG,
    OUTDOORS,
    SHORT,
    USUAL,
    USUAL_WISHES,
    context_of,
    inputs,
    polarized,
    window,
)
from tests.validation.weeks import (
    FRIDAY,
    MONDAY,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    WEEK,
)

EARLY = time(5, 0)


def week_now(
    today: date,
    *,
    held: tuple[Held, ...] | None = None,
    windows: Mapping[date, Sequence[Window]] = USUAL,
    red: bool = False,
    trained: Sequence[int] = (),
    now: time = EARLY,
    made_up: bool = False,
) -> WeekNow:
    given = inputs(windows=windows)
    return WeekNow(
        held=plain() if held is None else held,
        editing=Editing(
            week=WEEK,
            today=today,
            methodology=polarized(),
            phase="build",
            snapshot=SNAPSHOT,
            sports=("bike",),
            rebuild=given,
            trained=frozenset(an_id(number) for number in trained),
            # As the read fills it: the standing sessions of days gone by not trained.
            not_done=frozenset(
                one.id
                for one in (plain() if held is None else held)
                if one.id is not None
                and one.status == "planned"
                and one.session.day < today
                and one.id.int not in trained
            ),
        ),
        windows=given.windows,
        now=now,
        red=red,
        preferences=USUAL_WISHES,
        made_up=made_up,
    )


def editor(week: WeekNow) -> Judge:
    """The editor as the judge: applied without a refusal, and nothing new in its preview."""
    checked = Checked(
        context=context_of(inputs(windows=week.windows)),
        week=WEEK,
        phase="build",
        fatigue_before=60.0,
        sports=("bike",),
    )

    def passes(commands: Sequence[Command]) -> bool:
        after = apply(week.held, commands, week.editing)
        if not isinstance(after, tuple):
            return False
        return not any(preview(week.held, after, checked).new)

    return passes


def every_change_passes(commands: Sequence[Command]) -> bool:
    """A stand-in judge, to try the order of the rules apart from the editor's."""
    return True


def adapted(week: WeekNow, passes: Judge | None = None) -> Adaptation:
    return adapt(week, editor(week) if passes is None else passes)


def found(answer: Adaptation) -> list[tuple[str, int | None]]:
    """Each finding as (note, the number of its session)."""
    return [
        (one.case, None if one.session is None or one.session.id is None else one.session.id.int)
        for one in answer.found
    ]


def with_set(week: tuple[Held, ...], number: int, **values: object) -> tuple[Held, ...]:
    return tuple(
        dataclasses.replace(one, **values) if one.id == an_id(number) else one  # type: ignore[arg-type]
        for one in week
    )


def written_key(week: tuple[Held, ...], number: int) -> tuple[Held, ...]:
    """The week with the key session numbered replaced by a hard hour and five minutes the
    coach wrote at its slot (step C4): high, so a key session, with no template."""
    given = week[number - 1].session
    session = build(
        parse_session(
            {
                "day": given.day.isoformat(),
                "start": given.start.strftime("%H:%M"),
                "sport": "bike",
                "environment": "trainer",
                "title": "Coach's hard hour",
                "purpose": "Made up.",
                "steps": [
                    {"kind": "work", "seconds": 3_900, "anchor": "ftp", "range": [1.0, 1.05]}
                ],
            }
        ),
        snapshot=SNAPSHOT,
    )
    assert session.key
    return with_set(week, number, session=session, title="Coach's hard hour", origin="coach")


def a_benchmark(day: date, start: time, ftp: int) -> PlannedSession:
    """The benchmark ride of a series on `ftp`, made up, on the week's other thresholds."""
    on_the_series = dataclasses.replace(SNAPSHOT, ftp=float(ftp))
    return benchmark_session(shipped().ride, on_the_series, day=day, start=start)


def without(day: date) -> dict[date, list[Window]]:
    return {**USUAL, day: []}


# --- the closed list --------------------------------------------------------------------------


def test_every_id_has_its_rule_and_one_sentence_holding_no_number() -> None:
    assert set(NOTE_RULE) == set(NOTE_SENTENCES)
    assert set(CHANGE_RULE) == set(CHANGE_SENTENCES)
    assert set(NOTE_RULE.values()) == set(CHANGE_RULE.values()) == set(RULES)
    for sentence in (*NOTE_SENTENCES.values(), *CHANGE_SENTENCES.values()):
        assert not any(character.isdigit() for character in sentence)
        assert sentence.endswith(".")


# --- nothing to adapt ------------------------------------------------------------------------


def test_a_week_not_begun_with_readiness_not_red_has_nothing_to_adapt() -> None:
    answer = adapted(week_now(MONDAY))

    assert answer == Adaptation(found=(), proposal=None, waiting=())


# --- (a) a session on a closed day -----------------------------------------------------------


def test_a_session_on_a_day_closed_since_makes_the_week_again() -> None:
    # Tuesday's window gone, today the Monday: Tuesday's easy ride stands on a day with
    # no window. The week is made again, alone.
    answer = adapted(week_now(MONDAY, windows=without(TUESDAY)))

    assert found(answer) == [("on_closed_day", 2)]
    assert answer.proposal == Proposal("make_again", (RegenerateWeek(),))
    assert answer.waiting == ()


def test_a_locked_or_a_trained_session_on_a_closed_day_stays_and_is_named() -> None:
    locked = adapted(
        week_now(MONDAY, held=with_set(plain(), 2, locked=True), windows=without(TUESDAY))
    )
    trained = adapted(week_now(TUESDAY, windows=without(TUESDAY), trained=(1, 2)))

    assert (found(locked), locked.proposal) == ([("locked_on_closed_day", 2)], None)
    assert (found(trained), trained.proposal) == ([("trained_on_closed_day", 2)], None)


def test_a_closed_day_gone_by_is_not_looked_at() -> None:
    # Today the Wednesday, Monday's session trained: Tuesday is gone.
    answer = adapted(week_now(WEDNESDAY, windows=without(TUESDAY), trained=(1,)))

    assert answer == Adaptation(found=(), proposal=None, waiting=())


# --- (b) readiness red ------------------------------------------------------------------------


def test_red_moves_todays_key_session_to_the_day_after() -> None:
    # Today the Wednesday, Monday's session trained. The long intervals (65 min) go to
    # Thursday's window at 06:00 (2 h), 60 h after Monday's key session ends at 19:10.
    answer = adapted(week_now(WEDNESDAY, red=True, trained=(1,)))

    assert found(answer) == [("red_next_key", 3)]
    assert answer.proposal == Proposal(
        "move_key", (MoveSession(session=an_id(3), day=THURSDAY, start=time(6, 0)),)
    )


def test_red_moves_it_two_days_later_when_the_day_after_has_no_window_that_fits() -> None:
    # Thursday's window takes a run alone; Friday has one from 06:00 to 08:00.
    windows = {
        **USUAL,
        THURSDAY: [window(time(6, 0), time(8, 0), "run")],
        FRIDAY: [window(time(6, 0), time(8, 0))],
    }

    answer = adapted(week_now(WEDNESDAY, windows=windows, red=True, trained=(1,)))

    assert answer.proposal == Proposal(
        "move_key", (MoveSession(session=an_id(3), day=FRIDAY, start=time(6, 0)),)
    )


def test_red_eases_the_key_session_when_no_day_passes() -> None:
    # Today the Monday. Tuesday 06:00 is 36 h before Wednesday's key session (W-SPACING
    # asks 48 h): passed over. Wednesday's window holds the long intervals at 18:00: the
    # two would overlap. So the short intervals (70 min) become an easy ride outdoors,
    # the athlete's preferred way, whose bounds (1 h to 5 h) hold 70 min.
    week = week_now(MONDAY, red=True)

    answer = adapted(week)

    assert found(answer) == [("red_next_key", 1)]
    assert answer.proposal == Proposal(
        "ease_key", (ReplaceSession(session=an_id(1), template=OUTDOORS, level=None),)
    )
    template = easy_template(week, week.held[0])
    assert template is not None
    assert template.id == OUTDOORS


def test_red_takes_tomorrows_key_session_when_today_has_none() -> None:
    # Today the Tuesday, Monday's session trained: tomorrow's long intervals are next,
    # and move to Thursday at 06:00.
    answer = adapted(week_now(TUESDAY, red=True, trained=(1,)))

    assert found(answer) == [("red_next_key", 3)]
    assert answer.proposal == Proposal(
        "move_key", (MoveSession(session=an_id(3), day=THURSDAY, start=time(6, 0)),)
    )


def test_red_leaves_a_locked_or_a_trained_key_session_and_takes_the_next() -> None:
    locked = adapted(week_now(MONDAY, held=with_set(plain(), 1, locked=True), red=True))
    trained = adapted(week_now(MONDAY, red=True, trained=(1,)))

    # Nothing else of today or tomorrow is a key session.
    assert (found(locked), locked.proposal) == ([("red_key_locked", 1)], None)
    assert (found(trained), trained.proposal) == ([("red_key_trained", 1)], None)


def test_red_moves_a_key_session_the_coach_wrote() -> None:
    # The checker's correction of ruling 3: a written key session is the next one too.
    week = written_key(plain(), 3)

    answer = adapted(week_now(WEDNESDAY, held=week, red=True, trained=(1,)))

    assert answer.proposal == Proposal(
        "move_key", (MoveSession(session=an_id(3), day=THURSDAY, start=time(6, 0)),)
    )


def test_red_leaves_a_key_session_the_coach_wrote_that_cannot_move() -> None:
    # Today the Monday, as in the eased case: no day passes, and a written session has
    # no template to ease it from.
    answer = adapted(week_now(MONDAY, held=written_key(plain(), 1), red=True))

    assert found(answer) == [("red_next_key", 1), ("red_key_written", 1)]
    assert answer.proposal is None


def test_red_leaves_a_key_session_that_can_neither_move_nor_be_eased() -> None:
    # As in the eased case, with a judge that refuses every change.
    answer = adapted(week_now(MONDAY, red=True), lambda commands: False)

    assert found(answer) == [("red_next_key", 1), ("red_key_stays", 1)]
    assert answer.proposal is None


def test_red_with_no_key_session_today_or_tomorrow_says_so() -> None:
    answer = adapted(week_now(THURSDAY, red=True, trained=(1, 3)))

    assert (found(answer), answer.proposal) == ([("red_no_key", None)], None)


# --- (c) a key session not done --------------------------------------------------------------


def _wednesday_skipped() -> tuple[Held, ...]:
    return with_set(plain(), 3, status="skipped")


SKIP_MONDAY = SkipSession(session=an_id(1))


def test_a_key_session_not_done_is_skipped_and_added_on_the_first_empty_day_that_passes() -> None:
    # Today the Thursday at 05:00. Monday's short intervals were not done; Wednesday's
    # were skipped by the athlete. Thursday is empty and its window starts at 06:00,
    # still ahead: Monday's session is marked skipped and the short intervals at level 1
    # are added on Thursday at 06:00.
    answer = adapted(week_now(THURSDAY, held=_wednesday_skipped()))

    assert found(answer) == [("not_done", 1)]
    assert answer.proposal == Proposal(
        "add_missed",
        (
            SKIP_MONDAY,
            AddSession(day=THURSDAY, start=time(6, 0), template=SHORT, level=1, seconds=None),
        ),
    )


def test_todays_window_already_begun_is_passed_over_for_a_day_with_one_easy_ride() -> None:
    # The same at 07:00: Thursday's window began at 06:00. Friday has no window.
    # Saturday's only session is the long ride, never replaced (a ruling of the checker
    # during step 8 of stage 4). Sunday's only session is an easy ride, not locked, not
    # trained: it is replaced by the short intervals at level 1.
    answer = adapted(week_now(THURSDAY, held=_wednesday_skipped(), now=time(7, 0)))

    assert answer.proposal == Proposal(
        "replace_easy",
        (SKIP_MONDAY, ReplaceSession(session=an_id(5), template=SHORT, level=1)),
    )


def test_the_long_session_is_never_replaced() -> None:
    # As above with Sunday's easy ride locked: Saturday's long ride, the only session of
    # its day, easy, of the same sport, not locked, not trained, still does not take the
    # short intervals, and no other day does.
    week = with_set(_wednesday_skipped(), 5, locked=True)

    answer = adapted(week_now(THURSDAY, held=week, now=time(7, 0)), every_change_passes)

    assert (found(answer), answer.proposal) == ([("not_done_no_day", 1)], None)


def test_a_day_that_breaks_a_rule_is_passed_over() -> None:
    # Today the Tuesday at 05:00, the whole week standing, Monday's session not done.
    # Tuesday's only session is an easy ride at 06:00, but intervals there would end
    # 36 h before Wednesday's long intervals (W-SPACING asks 48 h); Wednesday holds a
    # key session; Thursday 06:00 is 12 h after Wednesday's; Friday has no window;
    # Saturday's long ride is never replaced; and on Sunday the editor marks W-LONG
    # above its most. So it is dropped.
    answer = adapted(week_now(TUESDAY))

    assert (found(answer), answer.proposal) == ([("not_done_no_day", 1)], None)


def test_a_key_session_not_done_is_dropped_when_no_day_is_left() -> None:
    # Today the Sunday at 09:00: Sunday's only session began at 08:00. Nothing is
    # skipped: nothing changes for a session dropped.
    answer = adapted(week_now(SUNDAY, now=time(9, 0), trained=(3,)))

    assert (found(answer), answer.proposal) == ([("not_done_no_day", 1)], None)


def not_long(week: tuple[Held, ...], number: int) -> tuple[Held, ...]:
    """The week with the session numbered an easy one that is not the long session."""
    given = week[number - 1]
    return with_set(week, number, session=dataclasses.replace(given.session, reason="fill"))


def test_an_easy_session_that_is_not_the_long_one_is_replaced() -> None:
    # As in the test of the long session, with Saturday's ride an easy one that is not
    # the long session: it takes the short intervals (the stand-in judge passes all).
    week = with_set(not_long(_wednesday_skipped(), 4), 5, locked=True)

    answer = adapted(week_now(THURSDAY, held=week, now=time(7, 0)), every_change_passes)

    assert answer.proposal == Proposal(
        "replace_easy",
        (SKIP_MONDAY, ReplaceSession(session=an_id(4), template=SHORT, level=1)),
    )


def test_the_benchmark_ride_is_never_replaced() -> None:
    # Saturday's ride is the benchmark, easy, not long and not locked: Sunday's easy ride
    # takes the short intervals.
    week = with_set(_wednesday_skipped(), 4, session=a_benchmark(SATURDAY, time(8, 0), 230))

    answer = adapted(week_now(THURSDAY, held=week, now=time(7, 0)), every_change_passes)

    assert answer.proposal == Proposal(
        "replace_easy",
        (SKIP_MONDAY, ReplaceSession(session=an_id(5), template=SHORT, level=1)),
    )


def test_the_benchmark_ride_on_a_closed_day_does_not_make_the_week_again() -> None:
    # A week made again keeps it, so nothing is proposed for it alone; locked, it is named
    # as any locked session is.
    week = with_set(plain(), 2, session=a_benchmark(TUESDAY, time(6, 0), 230))
    closed = without(TUESDAY)

    answer = adapted(week_now(MONDAY, held=week, windows=closed))
    locked = adapted(week_now(MONDAY, held=with_set(week, 2, locked=True), windows=closed))

    assert answer == Adaptation(found=(), proposal=None, waiting=())
    assert (found(locked), locked.proposal) == ([("locked_on_closed_day", 2)], None)


def test_a_locked_easy_ride_is_not_replaced() -> None:
    # Saturday's ride, not the long one, is locked: Sunday's easy ride takes the
    # short intervals.
    week = with_set(not_long(_wednesday_skipped(), 4), 4, locked=True)

    answer = adapted(week_now(THURSDAY, held=week, now=time(7, 0)), every_change_passes)

    assert answer.proposal == Proposal(
        "replace_easy",
        (SKIP_MONDAY, ReplaceSession(session=an_id(5), template=SHORT, level=1)),
    )


def test_one_key_session_is_made_up_in_a_week_and_the_other_dropped() -> None:
    # Today the Thursday at 05:00, Monday's and Wednesday's not done. They are tried in
    # the order of the week. Monday's finds no day: Thursday 06:00 is 12 h after
    # Wednesday's session, which still stands, Saturday's long ride is never replaced,
    # and Sunday breaks a rule. Wednesday's, skipped first, is made up on Thursday at
    # 06:00, the first empty day whose window is still ahead.
    answer = adapted(week_now(THURSDAY))

    assert found(answer) == [("not_done_no_day", 1), ("not_done", 3)]
    assert answer.proposal == Proposal(
        "add_missed",
        (
            SkipSession(session=an_id(3)),
            AddSession(day=THURSDAY, start=time(6, 0), template=LONG, level=0, seconds=None),
        ),
    )


def test_a_week_that_made_one_up_already_drops_every_key_session_not_done() -> None:
    answer = adapted(week_now(THURSDAY, made_up=True), every_change_passes)

    assert found(answer) == [("not_done_made_up", 1), ("not_done_made_up", 3)]
    assert answer.proposal is None


def test_a_key_session_the_coach_wrote_is_not_made_up() -> None:
    answer = adapted(
        week_now(THURSDAY, held=written_key(_wednesday_skipped(), 1)), every_change_passes
    )

    assert (found(answer), answer.proposal) == ([("not_done_written", 1)], None)


def test_a_trained_or_a_skipped_key_session_is_not_a_session_not_done() -> None:
    answer = adapted(week_now(THURSDAY, held=_wednesday_skipped(), trained=(1,)))

    assert answer == Adaptation(found=(), proposal=None, waiting=())


# --- the order of the rules -----------------------------------------------------------------


def test_the_first_rule_that_proposes_answers_and_the_later_ones_wait() -> None:
    # Today the Wednesday, Saturday's window gone, readiness red, Monday's key session
    # not done, every change passes: (a) finds Saturday's long ride on a closed day, (b)
    # Wednesday's long intervals, (c) Monday's short intervals. (a) answers.
    windows = {**USUAL, SATURDAY: []}

    answer = adapted(week_now(WEDNESDAY, windows=windows, red=True), every_change_passes)

    assert found(answer) == [("on_closed_day", 4), ("red_next_key", 3), ("not_done", 1)]
    assert answer.proposal == Proposal("make_again", (RegenerateWeek(),))
    assert answer.waiting == ("red_readiness", "key_not_done")


def test_red_answers_before_a_key_session_not_done() -> None:
    answer = adapted(week_now(WEDNESDAY, red=True), every_change_passes)

    assert answer.proposal is not None
    assert answer.proposal.case == "move_key"
    assert answer.waiting == ("key_not_done",)


# --- what was made up ------------------------------------------------------------------------


def test_a_session_is_made_up_by_an_add_or_a_replace_with_a_key_template() -> None:
    keys = [SHORT, LONG]
    session = UUID(int=1)

    assert is_made_up([AddSession(THURSDAY, time(6, 0), SHORT, 1, None)], keys)
    assert is_made_up([ReplaceSession(session, SHORT, 1)], keys)
    assert not is_made_up([ReplaceSession(session, OUTDOORS, None)], keys)
    assert not is_made_up([MoveSession(session, THURSDAY, time(6, 0))], keys)
    assert not is_made_up([RegenerateWeek()], keys)
