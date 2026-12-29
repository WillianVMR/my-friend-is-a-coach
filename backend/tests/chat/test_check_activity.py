"""The real-call check's activity question (`python -m app.chat.check --activity`, pull request
4 of the check-in), on stand-ins only.

No test here reaches a model provider: each gives `run_check` the stand-in of
`tests/chat/standin.py`, answering with made-up events, and the command's real settings and
real provider are refused by a fixture of the sessions question's tests. The ride and what is
said of it are made up and held in memory: no database either.
"""

import io
import json
from collections.abc import Mapping

import pytest

from app.chat import check
from app.chat.check import (
    ACTIVITY_ABOUT,
    ACTIVITY_HELD,
    ACTIVITY_NOT_ASKED,
    ACTIVITY_QUESTION,
    ACTIVITY_RESULT,
    MADE_UP_ACTIVITY,
    run_check,
)
from app.chat.contract import ChatProvider, ProviderOverloaded, Text, ToolCall
from app.chat.shown import about_line
from app.chat.tools.activity import ActivityResult, CheckInSaid
from app.methodology.loader import LoadedMethodology
from tests.chat.standin import Script, StandIn
from tests.chat.test_check import CALL, Clock, asks_the_tool, says, settings_of
from tests.chat.test_check_sessions import (
    FIRST,
    READ_USAGE,
    calls,
    installed,
    no_real_provider,
    replies,
    results_sent,
)

__all__ = ["installed", "no_real_provider"]

HEADING = "Activity question:"
# The call that sent the question, after the first question's two calls, and the one that
# sent the activity read.
ASKED = 3
ACTIVITY_SENT = 4
ACTIVITY_CALL = ToolCall(
    id="toolu_made_up_activity",
    name="get_activity",
    arguments={"activity_id": str(ACTIVITY_ABOUT.id)},
)
SUPPORTED = (
    "Made-up reply: you rode an hour at 200 W for a load of 70, and called it 9 out of 10 and"
    " felt weak. What lay behind the bad night?"
)


def run(
    *script: Script,
    installed: Mapping[str, LoadedMethodology],
    first: tuple[Script, ...] = FIRST,
) -> tuple[StandIn, int, list[str]]:
    """The check on the stand-in, and what it printed."""
    provider = StandIn((*first, *script))

    def build(_settings: object) -> ChatProvider:
        return provider

    out = io.StringIO()
    status = run_check(
        settings_of(),
        build,
        out=out,
        monotonic=Clock(100.0, 107.6),
        methodologies=installed,
        scenario="activity",
    )
    return provider, status, out.getvalue().splitlines()


# --- the made-up activity -------------------------------------------------------------------------


def test_the_made_up_ride_is_the_tools_own_model_and_holds_what_was_said_of_it() -> None:
    assert ActivityResult.model_validate_json(ACTIVITY_RESULT, strict=True) == MADE_UP_ACTIVITY
    assert MADE_UP_ACTIVITY.check_in == CheckInSaid(
        effort=9, effort_min=1, effort_max=10, feel="weak", reasons=["tired", "slept_badly"]
    )


def test_the_question_opens_with_the_applications_line_and_says_it_is_invented() -> None:
    assert ACTIVITY_QUESTION.startswith(f"{about_line(ACTIVITY_ABOUT)}\n\n")
    assert "invented data only" in ACTIVITY_QUESTION
    assert '"How did this one go, and how did I feel?"' in ACTIVITY_QUESTION


# --- the question, on the stand-in ----------------------------------------------------------------


def test_the_activity_read_and_a_reply_from_it_hold_and_are_reported_as_counts(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, lines = run(
        calls(ACTIVITY_CALL, usage=READ_USAGE), replies(SUPPORTED), installed=installed
    )

    heading = next(at for at, line in enumerate(lines) if line.startswith(HEADING))
    assert [
        line
        for line in lines[heading:]
        if line.startswith(("Calls made", "get_activity called", "The", "A tool"))
    ] == [
        "Calls made: 2",
        "get_activity called: yes",
        "The reply's numbers all supported: yes",
        "The reply says the effort: yes",
        "A tool called twice in one answer: no",
        ACTIVITY_HELD,
    ]
    (question,) = provider.calls[ASKED - 1].messages
    assert question.parts == (Text(ACTIVITY_QUESTION),)
    (sent,) = results_sent(provider, ACTIVITY_SENT)
    assert (sent.is_error, sent.content) == (False, ACTIVITY_RESULT)
    assert status == 0
    # Never the model's text, a value of an argument or of the result.
    printed = "\n".join(lines)
    for kept in ("Made-up reply", str(ACTIVITY_ABOUT.id), ACTIVITY_ABOUT.title, "slept_badly"):
        assert kept not in printed


def test_a_reply_without_the_effort_or_with_an_invented_number_fails_nothing(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    # 9.5 and 90 are not the effort.
    _, status, lines = run(
        calls(ACTIVITY_CALL),
        replies("Made-up reply: it was 9.5 of something, and 90 of another."),
        installed=installed,
    )

    assert "The reply's numbers all supported: no" in lines
    assert "The reply says the effort: no" in lines
    assert lines[-1] == ACTIVITY_HELD
    assert status == 0


def test_a_reply_without_reading_the_activity_does_not_hold(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    _, status, lines = run(replies("Made-up reply."), installed=installed)

    assert "get_activity called: no" in lines
    assert lines[-1].endswith("get_activity was not called.")
    assert status == 1


def test_a_provider_that_fails_does_not_hold(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    _, status, lines = run(calls(ACTIVITY_CALL), ProviderOverloaded(), installed=installed)

    assert "Calls made: 2" in lines
    assert "The reply's numbers all supported: not known" in lines
    assert "The reply says the effort: not known" in lines
    assert lines[-1].endswith("in the activity question: the provider failed.")
    assert status == 1


def test_another_tool_is_answered_with_an_error_and_runs_nothing(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    other = ToolCall(id="toolu_made_up_other", name="get_week", arguments={"day": "2027-03-01"})
    provider, status, _ = run(
        calls(other), calls(ACTIVITY_CALL), replies(SUPPORTED), installed=installed
    )

    (answered,) = results_sent(provider, ACTIVITY_SENT)
    assert answered.is_error
    assert json.loads(answered.content) == {"error": "This check runs only get_activity"}
    assert status == 0


def test_an_answer_that_never_ends_with_text_does_not_hold(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    _, status, lines = run(*(calls(ACTIVITY_CALL) for _ in range(4)), installed=installed)

    assert "Calls made: 4" in lines
    assert lines[-1].endswith("the last answer did not end with text.")
    assert status == 1


def test_a_first_question_that_failed_asks_no_activity_question(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, lines = run(
        installed=installed, first=(asks_the_tool(CALL), says("The number is 41."))
    )

    assert lines[-1] == ACTIVITY_NOT_ASKED
    assert len(provider.calls) == 2
    assert status == 1


def test_main_takes_the_activity_flag(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    asked: list[str] = []

    def recorded(*_args: object, scenario: str, **_kwargs: object) -> int:
        asked.append(scenario)
        return 0

    monkeypatch.setattr(check, "get_settings", settings_of)
    monkeypatch.setattr(check, "run_check", recorded)

    assert check.main(["--activity"]) == 0
    assert check.main(["--activity", "--report"]) == 2
    assert check.main(["--other"]) == 2
    assert asked == ["activity"]
    assert "--activity" in capsys.readouterr().err
