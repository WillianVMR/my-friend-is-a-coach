"""The real-call check's report question (`python -m app.chat.check --report`, step 10 of
stage 4), on stand-ins only.

No test here reaches a model provider: each gives `run_check` the stand-in of
`tests/chat/standin.py`, answering with made-up events, and the command's real settings and
real provider are refused by a fixture of the sessions question's tests. The report is made
up and held in memory: no database either.
"""

import io
import json
from collections.abc import Mapping

import pytest

from app.adaptation.weekly import BASIS_SENTENCES, LEVEL_SENTENCES
from app.chat import check
from app.chat.check import (
    MADE_UP_REPORT,
    REPORT_HELD,
    REPORT_NOT_ASKED,
    REPORT_QUESTION,
    REPORT_RESULT,
    run_check,
)
from app.chat.contract import ChatProvider, ToolCall
from app.chat.tools.adaptation_report import AdaptationReportResult, ReportTemplate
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

HEADING = "Report question:"
# The call that sent the report read, after the first question's two calls and the read.
REPORT_SENT = 4
REPORT_CALL = ToolCall(
    id="toolu_made_up_report", name="get_adaptation_report", arguments={"week": None}
)
# A reply of the made-up report's own numbers: 360 of 300, the ratio 1.2 as 120%, and the
# basis rule's sentence, which says 115%.
SUPPORTED = (
    "Made-up reply: you did 360 of a target of 300, 120% of it, above 115%, so the next build"
    " week holds its load; the short intervals counted 2 of 2 and move to their next level."
)


def run(
    *script: Script,
    installed: Mapping[str, LoadedMethodology],
    first: tuple[Script, ...] = FIRST,
) -> tuple[StandIn, int, list[str]]:
    """The check on the stand-in, and its lines from the report question's heading."""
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
        scenario="report",
    )
    lines = out.getvalue().splitlines()
    heading = next((at for at, line in enumerate(lines) if line.startswith(HEADING)), None)
    return provider, status, [] if heading is None else lines[heading:]


# --- the made-up report ---------------------------------------------------------------------------


def test_the_made_up_report_is_the_tools_own_model_above_its_target_with_a_template_advancing() -> (
    None
):
    assert AdaptationReportResult.model_validate_json(REPORT_RESULT) == MADE_UP_REPORT
    load = MADE_UP_REPORT.load
    assert (load.target, load.done, load.ratio, load.verdict) == (300.0, 360.0, 1.2, "above")
    basis, template = MADE_UP_REPORT.changes
    assert (basis.rule, basis.sentence) == ("raise_held", BASIS_SENTENCES["raise_held"])
    assert (template.rule, template.sentence) == ("advances", LEVEL_SENTENCES["advances"])
    assert isinstance(template, ReportTemplate)
    assert template.name == "Made-up short intervals"
    assert [one.kind for one in MADE_UP_REPORT.sessions] == [
        "done_as_planned",
        "exceeded",
        "missed",
    ]
    assert len(MADE_UP_REPORT.unplanned) == 1


def test_the_question_says_it_is_invented_and_quotes_the_athlete() -> None:
    assert "invented data only" in REPORT_QUESTION
    assert '"How did last week go?"' in REPORT_QUESTION


# --- the question, on the stand-in ---------------------------------------------------------------


def test_the_report_read_and_a_reply_from_it_hold_and_are_reported_as_counts(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, lines = run(
        calls(REPORT_CALL, usage=READ_USAGE),
        replies(SUPPORTED),
        installed=installed,
    )

    assert lines[0].startswith("Report question: the coach's instructions with ")
    assert [
        line
        for line in lines
        if line.startswith(("Calls made", "get_adaptation_report", "The", "A tool"))
    ] == [
        "Calls made: 2",
        "get_adaptation_report called: yes",
        "The reply's numbers all supported: yes",
        "A tool called twice in one answer: no",
        REPORT_HELD,
    ]
    (sent,) = results_sent(provider, REPORT_SENT)
    assert (sent.is_error, sent.content) == (False, REPORT_RESULT)
    assert status == 0
    # Never the model's text.
    assert not [line for line in lines if "Made-up reply" in line]


def test_an_invented_number_is_printed_as_not_supported_and_fails_nothing(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    _, status, lines = run(
        calls(REPORT_CALL, usage=READ_USAGE),
        replies("Made-up reply: next week aims at 380."),
        installed=installed,
    )

    assert "The reply's numbers all supported: no" in lines
    assert not [line for line in lines if "380" in line]
    assert status == 0


def test_a_reply_without_reading_the_report_does_not_hold(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    _, status, lines = run(replies("Made-up reply."), installed=installed)

    assert "get_adaptation_report called: no" in lines
    assert lines[-1].endswith("get_adaptation_report was not called.")
    assert status == 1


def test_another_tool_is_answered_with_an_error_and_runs_nothing(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    other = ToolCall(id="toolu_made_up_other", name="get_week", arguments={"day": "2027-03-01"})
    provider, status, _ = run(
        calls(other),
        calls(REPORT_CALL),
        replies(SUPPORTED),
        installed=installed,
    )

    (answered,) = results_sent(provider, REPORT_SENT)
    assert answered.is_error
    assert json.loads(answered.content) == {"error": "This check runs only get_adaptation_report"}
    assert status == 0


def test_an_answer_that_never_ends_with_text_does_not_hold(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    _, status, lines = run(
        *(calls(REPORT_CALL) for _ in range(4)),
        installed=installed,
    )

    assert "Calls made: 4" in lines
    assert "The reply's numbers all supported: not known" in lines
    assert lines[-1].endswith("the last answer did not end with text.")
    assert status == 1


def test_a_first_question_that_failed_asks_no_report_question(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider = StandIn((asks_the_tool(CALL), says("The number is 41.")))

    def build(_settings: object) -> ChatProvider:
        return provider

    out = io.StringIO()
    status = run_check(
        settings_of(),
        build,
        out=out,
        monotonic=Clock(100.0, 107.6),
        methodologies=installed,
        scenario="report",
    )

    assert out.getvalue().splitlines()[-1] == REPORT_NOT_ASKED
    assert len(provider.calls) == 2
    assert status == 1


def test_main_takes_the_report_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def recorded(*_args: object, scenario: str, **_kwargs: object) -> int:
        asked.append(scenario)
        return 0

    monkeypatch.setattr(check, "get_settings", settings_of)
    monkeypatch.setattr(check, "run_check", recorded)

    assert check.main(["--report"]) == 0
    assert check.main(["--report", "--changes"]) == 2
    assert asked == ["report"]
