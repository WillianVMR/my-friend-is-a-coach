"""The real-call check's question of the week under way (`python -m app.chat.check --sessions`,
after the sessions question; the coach may change the week under way, 2026-12-15), on
stand-ins only.

No test here reaches a model provider: each gives `run_check` the stand-in of
`tests/chat/standin.py`, answering with made-up events, and the command's real settings and
real provider are refused by a fixture of the sessions question's tests. The drafts are
judged by the tool's own engine on the check's made-up week, held in memory: no database
either. Every session, id, reason and count is made up.
"""

import io
import json
from collections.abc import Mapping

from app.chat import check
from app.chat.check import (
    UNDER_WAY_QUESTION,
    UNDER_WAY_RUN_DAY,
    UNDER_WAY_SESSIONS,
    UNDER_WAY_TODAY,
    run_check,
    under_way_week,
    under_way_week_read,
)
from app.chat.contract import JSON, ChatProvider, Text, ToolCall
from app.chat.tools import TOOLS
from app.chat.tools.propose_sessions import ProposeSessionsResult
from app.chat.tools.week import WeekResult
from app.editing.preview import reading_of
from app.methodology.loader import LoadedMethodology
from app.planner import written
from tests.chat.standin import Script, StandIn
from tests.chat.test_check import Clock, settings_of
from tests.chat.test_check_sessions import (
    FIRST,
    FRIDAY_RUN,
    OPTIONS_CALL,
    READ_USAGE,
    READS,
    SHORTENED,
    THREE_RIDES,
    UNDER_WAY_HEADING,
    WEEK_CALL,
    calls,
    draft,
    easy,
    installed,
    no_real_provider,
    replies,
    results_sent,
    step,
)

__all__ = ["installed", "no_real_provider"]

# The sessions question held: its reads, a draft that stands and a reply.
SESSIONS_HELD: tuple[Script, ...] = (READS, calls(draft(1)), replies("Made-up reply."))
# The first call of the question of the week under way, after the first question's two and
# the sessions question's three; the call sent the week read, and the one sent the first
# draft's result.
FIRST_UNDER_WAY = 6
WEEK_SENT = FIRST_UNDER_WAY + 1
DRAFT_SENT = FIRST_UNDER_WAY + 2
# Monday's made-up ride, before today.
MONDAY_RIDE = str(UNDER_WAY_SESSIONS[0][0])


def shorten(number: int, **changes: JSON) -> ToolCall:
    """The draft the athlete asked for: Friday's run taken away and a run of 15 minutes in
    its place."""
    asked: dict[str, JSON] = {
        "week": "under_way",
        "remove_all": False,
        "remove": [FRIDAY_RUN],
        "add": [SHORTENED],
    }
    return draft(number, **{**asked, **changes})


def run(
    *script: Script,
    installed: Mapping[str, LoadedMethodology],
    before: tuple[Script, ...] = (*FIRST, *SESSIONS_HELD),
) -> tuple[StandIn, int, list[str]]:
    """The check on the stand-in, and its lines from the heading of the question of the week
    under way."""
    provider = StandIn((*before, *script))

    def build(_settings: object) -> ChatProvider:
        return provider

    out = io.StringIO()
    status = run_check(
        settings_of(),
        build,
        out=out,
        monotonic=Clock(100.0, 107.6),
        methodologies=installed,
        scenario="sessions",
    )
    lines = out.getvalue().splitlines()
    heading = next(
        (at for at, line in enumerate(lines) if line.startswith(UNDER_WAY_HEADING)), None
    )
    return provider, status, [] if heading is None else lines[heading:]


def sent_draft(provider: StandIn, call: int) -> ProposeSessionsResult:
    (result,) = results_sent(provider, call)
    assert not result.is_error, result.content
    return ProposeSessionsResult.model_validate_json(result.content)


# --- the made-up week ----------------------------------------------------------------------------


def test_the_made_up_week_is_planned_and_under_way_with_its_ids(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    read = under_way_week(installed["made_up"])

    assert not read.unmade
    assert read.editing.today == UNDER_WAY_TODAY
    assert read.editing.week.first_day < UNDER_WAY_TODAY <= read.editing.week.last_day
    assert [one.id for one in read.held] == [one_id for one_id, _ in UNDER_WAY_SESSIONS]
    assert read.read == reading_of(read.held)
    # Two sessions before today, the coach's, none locked.
    assert len([one for one in read.held if one.session.day < UNDER_WAY_TODAY]) == 2
    assert all(one.origin == "coach" and not one.locked for one in read.held)
    (friday,) = [one for one in read.held if one.session.day == UNDER_WAY_RUN_DAY]
    assert (friday.session.sport, friday.session.seconds) == ("run", 2400)


def test_get_week_is_answered_with_the_made_up_week_by_the_tools_own_model(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    read = under_way_week(installed["made_up"])

    week = WeekResult.model_validate_json(under_way_week_read(read).model_dump_json())

    assert week.today == UNDER_WAY_TODAY
    assert week.planned is not None
    assert week.planned.sessions == 5
    planned = [one for day in week.days for one in day.planned]
    assert [one.id for one in planned] == [one_id for one_id, _ in UNDER_WAY_SESSIONS]
    assert all(one.written and one.origin == "coach" for one in planned)
    (friday,) = [one for day in week.days if day.day == UNDER_WAY_RUN_DAY for one in day.planned]
    assert (str(friday.id), friday.sport, friday.seconds) == (FRIDAY_RUN, "run", 2400)


def test_the_question_says_it_is_invented_and_quotes_the_athlete() -> None:
    assert "invented data only" in UNDER_WAY_QUESTION
    assert "Shorten my run this Friday to 15 minutes." in UNDER_WAY_QUESTION


# --- the question, on the stand-in ---------------------------------------------------------------


def test_the_run_shortened_in_the_week_under_way_holds_and_is_reported_as_counts(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, lines = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(shorten(1)),
        replies("Made-up reply: Friday's run is shorter now."),
        installed=installed,
    )

    assert lines[0].startswith(
        "Week under way question: the coach's instructions with the coach notes of made_up, "
    )
    assert [
        line
        for line in lines
        if line.startswith(("Calls made", "propose_sessions", "Drafts", "Before", "The last draft"))
    ] == [
        "Calls made: 3",
        "propose_sessions called: yes",
        "Drafts: 1",
        "Drafts by the week asked: the week under way 1",
        "Before one for the week under way stood: 0 (none)",
        "The last draft that stood is for the week under way: yes",
    ]
    assert "Friday's run in the last that stood is the length asked: yes" in lines
    assert "The days before today in it as they were: yes" in lines
    assert "A tool called twice in one answer: no" in lines
    assert lines[-1] == "The question of the week under way held as the adapter expects."
    assert status == 0
    # The week read is the made-up week; the draft is the engine's own answer on it.
    (week,) = results_sent(provider, WEEK_SENT)
    assert WeekResult.model_validate_json(week.content).today == UNDER_WAY_TODAY
    made = sent_draft(provider, DRAFT_SENT)
    assert made.refused is None
    assert made.draft is not None
    assert [one.id for one in made.draft.removed] == [UNDER_WAY_SESSIONS[3][0]]
    (run_now,) = [one for one in made.draft.sessions if one.day == UNDER_WAY_RUN_DAY]
    assert (run_now.id, run_now.length_seconds) == (None, 900)


def test_a_draft_for_the_coming_week_is_judged_there_and_counted(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, lines = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(shorten(1, week="generate")),
        calls(shorten(2)),
        replies("Made-up reply."),
        installed=installed,
    )

    # The coming week holds none of this week's sessions.
    refused = sent_draft(provider, DRAFT_SENT)
    assert refused.refused is not None
    assert refused.refused.case == "no_such_session"
    assert refused.week_start.isoformat() == "2027-03-08"
    assert "Drafts by the week asked: the week Generate makes 1, the week under way 1" in lines
    assert (
        "Before one for the week under way stood: 1 (no_such_session, the week Generate makes 1)"
        in lines
    )
    assert status == 0


def test_a_draft_that_stood_for_the_coming_week_does_not_hold(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    coming: dict[str, JSON] = {**SHORTENED, "day": "2027-03-12"}
    _, status, lines = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(shorten(1, week="generate", remove=[], add=[coming])),
        replies("Made-up reply."),
        installed=installed,
    )

    assert "Before one for the week under way stood: 1 (stood, the week Generate makes 1)" in lines
    assert "The last draft that stood is for the week under way: no" in lines
    assert lines[-1] == (
        "Not as the adapter expects in the question of the week under way: no draft for the"
        " week under way was the last that stood."
    )
    assert status == 1


def test_a_run_of_another_length_does_not_hold(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    paced: dict[str, JSON] = {**step(1200, 0.75, 0.8), "anchor": "threshold_pace"}
    longer: dict[str, JSON] = {**SHORTENED, "steps": [paced]}
    _, status, lines = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(shorten(1, add=[longer])),
        replies("Made-up reply."),
        installed=installed,
    )

    assert "Friday's run in the last that stood is the length asked: no" in lines
    assert lines[-1] == (
        "Not as the adapter expects in the question of the week under way: Friday's run is"
        " not the length asked."
    )
    assert status == 1


def test_a_day_before_today_cannot_change_the_engine_refuses_it(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, lines = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(shorten(1, remove=[MONDAY_RIDE, FRIDAY_RUN])),
        calls(shorten(2, remove_all=True, add=[SHORTENED])),
        replies("Made-up reply."),
        installed=installed,
    )

    refused = sent_draft(provider, DRAFT_SENT)
    assert refused.refused is not None
    assert (refused.refused.case, refused.refused.where) == ("past_day", "remove[0]")
    assert refused.refused.sentence == written.SENTENCES["past_day"]
    # A whole new week from today on keeps the days that passed.
    assert "The days before today in it as they were: yes" in lines
    assert "Before one for the week under way stood: 1 (past_day, the week under way 1)" in lines
    assert status == 0


def test_another_tool_is_answered_with_an_error_and_runs_nothing(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, _ = run(
        calls(WEEK_CALL, OPTIONS_CALL, usage=READ_USAGE),
        calls(shorten(1)),
        replies("Made-up reply."),
        installed=installed,
    )

    week, options = results_sent(provider, WEEK_SENT)
    assert not week.is_error
    assert options.is_error
    assert json.loads(options.content) == {
        "error": "This check runs only get_week and propose_sessions"
    }
    assert status == 0


def test_the_question_sends_the_instructions_the_real_tools_and_the_ceiling(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, _, _ = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(shorten(1)),
        replies("Made-up reply."),
        installed=installed,
    )

    asked = provider.calls[FIRST_UNDER_WAY - 1]
    assert asked.tools == TOOLS.specs
    assert asked.max_output_tokens == settings_of().coach_max_output_tokens
    assert asked.messages[0].parts == (Text(UNDER_WAY_QUESTION),)


def test_nothing_of_the_arguments_the_reason_or_the_text_is_printed(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    _, status, lines = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(shorten(1)),
        replies("Made-up reply marker after."),
        installed=installed,
    )

    printed = "\n".join(lines)
    for secret in (
        "Made-up reply marker",
        "Made-up reason marker",
        "Made-up purpose marker",
        "Made-up ride",
        FRIDAY_RUN,
        "07:00",
    ):
        assert secret not in printed
    assert status == 0


def test_an_answer_still_asking_for_a_tool_at_the_last_call_does_not_hold(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    script = [
        calls(WEEK_CALL, usage=READ_USAGE),
        *(calls(shorten(number, add="not a list")) for number in range(1, 6)),
    ]
    provider, status, lines = run(*script, installed=installed)

    assert len(provider.calls) == FIRST_UNDER_WAY - 1 + check.UNDER_WAY_CALLS
    assert "Calls made: 6" in lines
    # The draft of the last call is never answered.
    assert "Before one for the week under way stood: 4 (the schema, no week read 4)" in lines
    assert status == 1


def test_a_sessions_question_that_did_not_hold_asks_no_question_of_the_week_under_way(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    outside = {**easy("2027-03-02", "06:00"), "day": "2027-03-09"}
    provider, status, lines = run(
        installed=installed,
        before=(*FIRST, READS, calls(draft(1, add=[outside])), replies("Made-up reply.")),
    )

    assert lines == []
    assert len(provider.calls) == 5
    assert status == 1


def test_the_sessions_question_before_it_is_unchanged(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, _ = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(shorten(1)),
        replies("Made-up reply."),
        installed=installed,
    )

    # The sessions question's draft, sent back in its third call.
    stood = sent_draft(provider, 5)
    assert stood.draft is not None
    assert len(stood.draft.sessions) == len(THREE_RIDES)
    assert status == 0
