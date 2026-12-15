"""The real-call check's sessions question (`python -m app.chat.check --sessions`, step C4 of
the coach), on stand-ins only.

No test here reaches a model provider: each gives `run_check` the stand-in of
`tests/chat/standin.py`, answering with made-up events. The command's real settings and
real provider are refused by a fixture of this module. The drafts are judged by the tool's
own engine on the check's made-up week, which is held in memory: no database either. Every
session, reason and count is made up.
"""

import io
import json
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

from app.chat import check
from app.chat.check import (
    MADE_UP_OPTIONS,
    MADE_UP_WEEK_READ,
    NO_METHODOLOGY,
    OPTIONS_RESULT,
    SESSIONS_QUESTION,
    SESSIONS_WINDOWS,
    UNDER_WAY_NOT_ASKED,
    WEEK_READ_RESULT,
    run_check,
    sessions_week,
)
from app.chat.contract import (
    JSON,
    Alive,
    ChatProvider,
    Event,
    Text,
    TextPiece,
    ToolCall,
    ToolCallReady,
    ToolResult,
    Usage,
)
from app.chat.tools import TOOLS
from app.chat.tools.propose_sessions import NOT_PLANNED, ProposeSessionsResult
from app.chat.tools.week import WeekResult
from app.methodology.loader import Installed, LoadedMethodology
from app.settings import Settings
from tests.chat.standin import Script, StandIn, end
from tests.chat.test_check import (
    CALL,
    Clock,
    asks_the_tool,
    installed_in,
    says,
    settings_of,
)

READ_USAGE = Usage(
    input_tokens=9000, output_tokens=200, cache_read_tokens=0, cache_write_tokens=8800
)
DRAFT_USAGE = Usage(
    input_tokens=9500, output_tokens=900, cache_read_tokens=8800, cache_write_tokens=400
)
REPLY_USAGE = Usage(
    input_tokens=300, output_tokens=150, cache_read_tokens=9200, cache_write_tokens=100
)
NATIVE: JSON = [{"type": "text", "text": "Made up."}]
MADE_UP_REASON = "Made-up reason marker: easy riding around one harder day."
MADE_UP_REPLY = "Made-up reply marker"
STOOD = "The last draft that stood:"
OF_THREE = "of the 3 days the made-up athlete can train"

WEEK_CALL = ToolCall(id="toolu_made_up_week", name="get_week", arguments={"day": "2027-03-01"})
OPTIONS_CALL = ToolCall(id="toolu_made_up_options", name="get_brief_options", arguments={})


@pytest.fixture(autouse=True)
def no_real_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test of this module may take the command's real settings or real provider."""

    def refuse(*_args: object, **_kwargs: object) -> None:
        pytest.fail("a test reached the check's real settings or real provider")

    monkeypatch.setattr(check, "get_settings", refuse)
    monkeypatch.setattr(check, "configured_provider", refuse)


@pytest.fixture
def installed(tmp_path: Path) -> Mapping[str, LoadedMethodology]:
    return installed_in(tmp_path, ("made_up", "Made-up method", True))


def step(seconds: int, low: float, high: float, kind: str = "work") -> dict[str, JSON]:
    return {
        "kind": kind,
        "seconds": seconds,
        "metres": None,
        "anchor": "ftp",
        "range": [low, high],
        "power_equivalent": None,
    }


def ride(day: str, start: str, *steps: dict[str, JSON], long: bool = False) -> dict[str, JSON]:
    return {
        "day": day,
        "start": start,
        "sport": "bike",
        "environment": "trainer",
        "title": "Made-up ride",
        "purpose": "Made-up purpose marker.",
        "long": long,
        "steps": list(steps),
    }


def easy(day: str, start: str, seconds: int = 3600) -> dict[str, JSON]:
    return ride(day, start, step(seconds, 0.55, 0.7))


# The made-up athlete's three days, inside their windows: Tuesday 06:00, Thursday 18:00 and
# Saturday 08:00; the Thursday one harder.
THREE_RIDES: list[JSON] = [
    easy("2027-03-02", "06:00", 3600),
    ride(
        "2027-03-04",
        "18:00",
        step(900, 0.55, 0.7, "warmup"),
        {"repeat": 3, "steps": [step(480, 0.95, 1.0), step(240, 0.5, 0.6, "recovery")]},
        step(600, 0.5, 0.6, "cooldown"),
    ),
    easy("2027-03-06", "08:00", 10800),
]


def arguments(**changes: JSON) -> dict[str, JSON]:
    written: dict[str, JSON] = {
        "remove_all": True,
        "remove": [],
        "add": THREE_RIDES,
        "why": MADE_UP_REASON,
    }
    return {**written, **changes}


def draft(number: int, **changes: JSON) -> ToolCall:
    return ToolCall(
        id=f"toolu_made_up_sessions_{number}",
        name="propose_sessions",
        arguments=arguments(**changes),
    )


def calls(*made: ToolCall, usage: Usage = DRAFT_USAGE) -> list[Event]:
    return [
        Alive(),
        *(ToolCallReady(one) for one in made),
        end("tool_use", usage=usage, native=NATIVE),
    ]


def replies(*pieces: str) -> list[Event]:
    return [*(TextPiece(piece) for piece in pieces), end("end", usage=REPLY_USAGE, native=NATIVE)]


# The first question held, then the reads, a draft and a reply.
FIRST: tuple[Script, ...] = (asks_the_tool(CALL), says("The number is 42."))
READS = calls(WEEK_CALL, OPTIONS_CALL, usage=READ_USAGE)
# The question of the week under way, asked after a sessions question that held, holding: the
# week read, a draft that shortens the made-up Friday run, and a reply
# (`tests/chat/test_check_under_way.py`).
FRIDAY_RUN = "01970000-0000-7000-8000-000000000004"
SHORTENED: dict[str, JSON] = {
    **ride(
        "2027-03-05",
        "07:00",
        {**step(900, 0.75, 0.8), "anchor": "threshold_pace"},
    ),
    "sport": "run",
    "environment": "outdoor",
}
THEN: tuple[Script, ...] = (
    calls(WEEK_CALL, usage=READ_USAGE),
    calls(draft(1, week="under_way", remove_all=False, remove=[FRIDAY_RUN], add=[SHORTENED])),
    replies("Made-up reply."),
)
UNDER_WAY_HEADING = "Week under way question:"


def run(
    *script: Script,
    installed: Mapping[str, LoadedMethodology],
    first: tuple[Script, ...] = FIRST,
    then: tuple[Script, ...] = THEN,
) -> tuple[StandIn, int, list[str]]:
    """The check on the stand-in, and its lines up to the question of the week under way,
    which `then` answers when it is asked."""
    provider = StandIn((*first, *script, *then))
    build: Callable[[Settings], ChatProvider] = lambda _settings: provider  # noqa: E731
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
    return provider, status, lines if heading is None else lines[:heading]


def sessions_of(lines: list[str]) -> list[str]:
    """The lines of the sessions question, from its heading to the end."""
    return lines[
        lines.index(next(line for line in lines if line.startswith("Sessions question:"))) :
    ]


def results_sent(provider: StandIn, call: int) -> tuple[ToolResult, ...]:
    """The tool results the call numbered `call` (from 1) was sent last."""
    return provider.calls[call - 1].messages[-1].tool_results


def the_lines(lines: list[str], *starts: str) -> list[str]:
    return [line for line in lines if line.startswith(starts)]


# --- the made-up data ---------------------------------------------------------------------------


def test_the_made_up_week_read_is_the_tool_s_own_model_and_the_options_week() -> None:
    week = WeekResult.model_validate_json(WEEK_READ_RESULT)

    assert week == MADE_UP_WEEK_READ
    assert (week.first_day, week.last_day) == (MADE_UP_OPTIONS.week_start, MADE_UP_OPTIONS.week_end)
    assert all(not day.planned and not day.done for day in week.days)
    assert week.planned is None


def test_the_days_the_athlete_can_train_are_the_options_days_and_windows() -> None:
    assert sorted(SESSIONS_WINDOWS) == [one.date for one in MADE_UP_OPTIONS.days]
    tuesday = SESSIONS_WINDOWS[MADE_UP_OPTIONS.days[0].date]
    assert [(one.start.isoformat("minutes"), one.end.isoformat("minutes")) for one in tuesday] == [
        ("06:00", "07:30")
    ]


def test_the_made_up_week_holds_nothing_and_is_unmade(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    read = sessions_week(installed["made_up"])

    assert read.held == ()
    assert read.unmade
    assert read.editing.week.first_day == MADE_UP_OPTIONS.week_start
    assert read.target_load == MADE_UP_OPTIONS.load.methodology


def test_the_question_says_it_is_invented_and_quotes_the_athlete() -> None:
    assert "invented data only" in SESSIONS_QUESTION
    assert "sessions every day I can train" in SESSIONS_QUESTION


# --- the question, on the stand-in ---------------------------------------------------------------


def test_a_draft_refused_then_one_that_stands_holds_and_is_reported_as_counts(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    # A run against threshold pace: the made-up athlete has none, so no_threshold.
    paced = {**step(3600, 0.7, 0.8), "anchor": "threshold_pace"}
    run_first = {
        **ride("2027-03-02", "06:00", paced),
        "sport": "run",
        "environment": "outdoor",
    }
    provider, status, lines = run(
        READS,
        calls(draft(1, add=[run_first])),
        calls(draft(2)),
        replies("Made-up reply: three rides, the harder one on Thursday."),
        installed=installed,
    )

    assert sessions_of(lines)[:2] == [
        sessions_of(lines)[0],
        "The made-up week is judged against made_up",
    ]
    assert sessions_of(lines)[0].startswith(
        "Sessions question: the coach's instructions with the coach notes of made_up, "
    )
    assert the_lines(lines, "Calls made", "propose_sessions", "Drafts", "Refused", "A draft") == [
        "Calls made: 4",
        "propose_sessions called: yes",
        "Drafts: 2",
        "Refused before one stood: 1 (no_threshold 1)",
        "A draft stood: yes",
    ]
    assert f"{STOOD} 3 sessions on 3 days, {OF_THREE}" in lines
    assert "Tokens: input 28300, output 2150" in lines
    assert "The reply's numbers all supported: yes" in lines
    assert "A tool called twice in one answer: no" in lines
    assert lines[-1] == "The sessions question held as the adapter expects."
    assert status == 0
    # The reads are the made-up week and options; the drafts are the engine's own answers.
    assert [one.content for one in results_sent(provider, 4)] == [WEEK_READ_RESULT, OPTIONS_RESULT]
    (refused,) = results_sent(provider, 5)
    found = ProposeSessionsResult.model_validate_json(refused.content)
    assert found.refused is not None
    assert found.refused.case == "no_threshold"
    (stood,) = results_sent(provider, 6)
    made = ProposeSessionsResult.model_validate_json(stood.content)
    assert made.refused is None
    assert made.draft is not None
    assert [one.written for one in made.draft.sessions] == [True, True, True]
    assert [one.id for one in made.draft.sessions] == [None, None, None]
    assert made.draft.removed == []


def test_the_warnings_are_counted_by_rule(installed: Mapping[str, LoadedMethodology]) -> None:
    # Outside every window: Monday at noon, a day the made-up athlete cannot train.
    _, status, lines = run(
        READS,
        calls(draft(1, add=[easy("2027-03-01", "12:00")])),
        replies("Made-up reply."),
        installed=installed,
    )

    (rules,) = the_lines(lines, "Its warnings by rule: ")
    assert rules != "Its warnings by rule: none"
    assert rules.removeprefix("Its warnings by rule: ").startswith("W-")
    assert f"{STOOD} 1 sessions on 1 days, {OF_THREE}" in lines
    assert status == 0


def test_drafts_refused_by_the_schema_and_by_the_reason_are_counted_and_fail_nothing_alone(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, lines = run(
        READS,
        calls(draft(1, add="not a list")),
        calls(draft(2, why="Three rides, 4 hours.")),
        calls(draft(3)),
        replies("Made-up reply."),
        installed=installed,
    )

    assert "Refused before one stood: 2 (the schema 1, the reason 1)" in lines
    assert json.loads(results_sent(provider, 5)[0].content) == {
        "error": "The arguments do not match the tool's schema"
    }
    assert results_sent(provider, 6)[0].is_error
    assert status == 0


def test_no_draft_that_stood_does_not_hold(installed: Mapping[str, LoadedMethodology]) -> None:
    _, status, lines = run(
        READS,
        calls(draft(1, add=[{**easy("2027-03-02", "06:00"), "day": "2027-03-09"}])),
        replies("Made-up reply."),
        installed=installed,
    )

    assert "A draft stood: no" in lines
    assert not the_lines(lines, "The last draft that stood")
    assert lines[-2:] == [
        "Not as the adapter expects in the sessions question: no draft of propose_sessions stood.",
        UNDER_WAY_NOT_ASKED,
    ]
    assert status == 1


def test_no_call_of_the_tool_does_not_hold(installed: Mapping[str, LoadedMethodology]) -> None:
    _, status, lines = run(READS, replies("Made-up reply."), installed=installed)

    assert "propose_sessions called: no" in lines
    assert "Drafts: 0" in lines
    assert "Refused before one stood: 0 (none)" in lines
    assert status == 1


def test_a_draft_for_the_week_under_way_is_refused_as_the_tool_refuses_a_week_never_made(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    # The made-up athlete's day is the Friday before the made-up week: the week under way
    # was never made.
    provider, status, lines = run(
        READS,
        calls(draft(1, week="under_way")),
        calls(draft(2, week="generate")),
        replies("Made-up reply."),
        installed=installed,
    )

    (refused,) = results_sent(provider, 5)
    assert refused.is_error
    assert json.loads(refused.content) == {"error": NOT_PLANNED}
    assert "Refused before one stood: 1 (the week not planned 1)" in lines
    assert "A draft stood: yes" in lines
    assert status == 0


def test_a_second_draft_in_one_answer_is_answered_one_brief_and_said(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, lines = run(
        READS,
        calls(draft(1), draft(2)),
        replies("Made-up reply."),
        installed=installed,
    )

    second = results_sent(provider, 5)[1]
    assert second.is_error
    assert json.loads(second.content) == {"error": "One brief at a time"}
    assert "Drafts: 1" in lines
    assert "A tool called twice in one answer: yes" in lines
    assert status == 0


def test_another_tool_is_answered_with_an_error_and_runs_nothing(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    other = ToolCall(id="toolu_made_up_other", name="get_state", arguments={})
    provider, status, _ = run(
        calls(other),
        calls(draft(1)),
        replies("Made-up reply."),
        installed=installed,
    )

    (answered,) = results_sent(provider, 4)
    assert answered.is_error
    assert json.loads(answered.content) == {
        "error": "This check runs only get_week, get_brief_options and propose_sessions"
    }
    assert status == 0


def test_a_number_the_reply_was_not_given_is_said_and_fails_nothing(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    _, status, lines = run(
        READS,
        calls(draft(1)),
        replies("Made-up reply: 9876 watts on Thursday."),
        installed=installed,
    )

    assert "The reply's numbers all supported: no" in lines
    assert status == 0


def test_an_answer_still_asking_for_a_tool_at_the_last_call_does_not_hold(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    script = [READS, *(calls(draft(number, add="not a list")) for number in range(1, 7))]
    provider, status, lines = run(*script, installed=installed)

    assert len(provider.calls) == 2 + check.SESSIONS_CALLS
    assert "Calls made: 7" in lines
    assert "The reply's numbers all supported: not known" in lines
    assert status == 1


def test_nothing_of_the_arguments_the_reason_or_the_text_is_printed(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    _, status, lines = run(
        [TextPiece(f"{MADE_UP_REPLY} before."), *READS],
        calls(draft(1)),
        replies(f"{MADE_UP_REPLY} after."),
        installed=installed,
    )

    printed = "\n".join(lines)
    for secret in (
        MADE_UP_REPLY,
        MADE_UP_REASON,
        "Made-up purpose marker",
        "Made-up ride",
        "06:00",
    ):
        assert secret not in printed
    assert status == 0


def test_the_question_sends_the_instructions_the_real_tools_and_the_ceiling(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, _, _ = run(READS, calls(draft(1)), replies("Made-up reply."), installed=installed)

    asked = provider.calls[2]
    assert asked.tools == TOOLS.specs
    assert asked.max_output_tokens == settings_of().coach_max_output_tokens
    assert asked.messages[0].parts == (Text(SESSIONS_QUESTION),)


def test_no_methodology_is_said_and_does_not_hold() -> None:
    provider, status, lines = run(READS, installed=Installed([]))

    assert lines[-2:] == [NO_METHODOLOGY, UNDER_WAY_NOT_ASKED]
    assert NO_METHODOLOGY == "The sessions question was not asked: no methodology is installed."
    assert len(provider.calls) == 2
    assert status == 1


def test_a_first_question_that_failed_asks_no_sessions_question(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, lines = run(
        installed=installed, first=(asks_the_tool(CALL), says("The number is 41."))
    )

    assert lines[-1] == "The sessions question was not asked, since the first did not hold."
    assert len(provider.calls) == 2
    assert status == 1


def test_main_takes_only_the_sessions_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def recorded(*_args: object, scenario: str, **_kwargs: object) -> int:
        asked.append(scenario)
        return 0

    monkeypatch.setattr(check, "get_settings", settings_of)
    monkeypatch.setattr(check, "run_check", recorded)

    assert check.main(["--sessions"]) == 0
    assert check.main([]) == 0
    assert check.main(["--other"]) == 2
    assert asked == ["sessions", "brief"]
