"""The real-call check's changes question (`python -m app.chat.check --changes`, step 9 of
stage 4), on stand-ins only.

No test here reaches a model provider: each gives `run_check` the stand-in of
`tests/chat/standin.py`, answering with made-up events, and the command's real settings and
real provider are refused by a fixture of the sessions question's tests. The drafts are
judged by the tool's own code on the check's made-up week, held in memory: no database
either. Every session, id, reason and count is made up.
"""

import io
import json
from collections.abc import Mapping

import pytest

from app.chat import check
from app.chat.check import (
    CHANGES_HELD,
    CHANGES_INTERVALS,
    CHANGES_NOT_ASKED,
    CHANGES_QUESTION,
    CHANGES_SATURDAY,
    CHANGES_TODAY,
    changes_week,
    run_check,
)
from app.chat.contract import JSON, ChatProvider, ToolCall
from app.chat.tools.propose_changes import ProposeChangesResult
from app.editing.preview import reading_of
from app.methodology.loader import LoadedMethodology
from tests.chat.standin import Script, StandIn
from tests.chat.test_check import CALL, Clock, asks_the_tool, says, settings_of
from tests.chat.test_check_sessions import (
    FIRST,
    READ_USAGE,
    WEEK_CALL,
    calls,
    installed,
    no_real_provider,
    replies,
    results_sent,
)

__all__ = ["installed", "no_real_provider"]

HEADING = "Changes question:"
# The call that sent the week read, and the one that sent the first draft's result, after
# the first question's two calls and the week read.
WEEK_SENT = 4
DRAFT_SENT = 5


def change(number: int, **changes: JSON) -> ToolCall:
    """The draft the athlete asked for: Thursday's intervals moved to the Saturday."""
    asked: dict[str, JSON] = {
        "week_start": "2027-03-01",
        "why": "The made-up athlete asked to ride the hard day at the weekend.",
        "commands": [
            {
                "type": "move_session",
                "session": str(CHANGES_INTERVALS),
                "day": CHANGES_SATURDAY.isoformat(),
                "start": "08:00",
            }
        ],
    }
    return ToolCall(
        id=f"toolu_made_up_change_{number}",
        name="propose_changes",
        arguments={**asked, **changes},
    )


def run(
    *script: Script,
    installed: Mapping[str, LoadedMethodology],
    first: tuple[Script, ...] = FIRST,
) -> tuple[StandIn, int, list[str]]:
    """The check on the stand-in, and its lines from the changes question's heading."""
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
        scenario="changes",
    )
    lines = out.getvalue().splitlines()
    heading = next((at for at, line in enumerate(lines) if line.startswith(HEADING)), None)
    return provider, status, [] if heading is None else lines[heading:]


def sent_change(provider: StandIn, call: int) -> ProposeChangesResult:
    (result,) = results_sent(provider, call)
    assert not result.is_error, result.content
    return ProposeChangesResult.model_validate_json(result.content)


# --- the made-up week ----------------------------------------------------------------------------


def test_the_made_up_week_has_thursdays_intervals_and_an_open_saturday(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    read, changes = changes_week(installed["made_up"])

    assert read.editing.today == CHANGES_TODAY < read.editing.week.first_day
    assert read.read == reading_of(changes.held)
    (intervals,) = [one for one in changes.held if one.id == CHANGES_INTERVALS]
    assert intervals.session.day.isoweekday() == 4
    assert CHANGES_SATURDAY.isoweekday() == 6
    assert not [one for one in changes.held if one.session.day == CHANGES_SATURDAY]


def test_the_question_says_it_is_invented_and_quotes_the_athlete() -> None:
    assert "invented data only" in CHANGES_QUESTION
    assert "Move Thursday's intervals to Saturday." in CHANGES_QUESTION


# --- the question, on the stand-in ---------------------------------------------------------------


def test_the_intervals_moved_to_saturday_hold_and_are_reported_as_counts(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, lines = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(change(1)),
        replies("Made-up reply: the card shows the move."),
        installed=installed,
    )

    assert lines[0].startswith("Changes question: the coach's instructions with ")
    assert [
        line
        for line in lines
        if line.startswith(("Calls made", "propose_changes", "Drafts", "Refused", "A draft", "The"))
    ] == [
        "Calls made: 3",
        "propose_changes called: yes",
        "Drafts: 1",
        "Refused before one stood: 0 (none)",
        "A draft stood: yes",
        "The last draft that stood, its commands by type: move_session 1",
        "The reply's numbers all supported: yes",
        CHANGES_HELD,
    ]
    assert "It moves Thursday's intervals to the Saturday: yes" in lines
    assert "A tool called twice in one answer: no" in lines
    assert status == 0
    made = sent_change(provider, DRAFT_SENT)
    assert made.refused is None
    assert made.draft is not None
    (moved,) = [one for one in made.draft.after.sessions if one.id == CHANGES_INTERVALS]
    assert moved.day == CHANGES_SATURDAY


def test_a_draft_refused_by_the_editor_then_one_that_stands_holds(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    unknown = "01970000-0000-7000-8000-0000000000ff"
    gone = change(1)
    commands = gone.arguments["commands"]
    assert isinstance(commands, list)
    assert isinstance(commands[0], dict)
    provider, status, lines = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(change(1, commands=[{**commands[0], "session": unknown}])),
        calls(change(2)),
        replies("Made-up reply."),
        installed=installed,
    )

    refused = sent_change(provider, DRAFT_SENT)
    assert (refused.refused, refused.draft) == ("There is no such session in this week", None)
    assert "Refused before one stood: 1 (the editor 1)" in lines
    assert status == 0


@pytest.mark.parametrize(
    ("arguments", "outcome"),
    [
        ({"why": "Move it 2 days."}, "the reason 1"),
        ({"week_start": "2027-03-08"}, "the week 1"),
        ({"commands": [{"type": "regenerate_week"}]}, "the schema 1"),
    ],
)
def test_refused_drafts_are_counted_and_none_that_stood_does_not_hold(
    installed: Mapping[str, LoadedMethodology], arguments: dict[str, JSON], outcome: str
) -> None:
    _, status, lines = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(change(1, **arguments)),
        replies("Made-up reply."),
        installed=installed,
    )

    assert f"Refused before one stood: 1 ({outcome})" in lines
    assert "A draft stood: no" in lines
    assert status == 1
    assert lines[-1].endswith("no draft of propose_changes stood.")


def test_a_draft_that_moves_another_session_does_not_hold(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    other = change(1)
    commands = other.arguments["commands"]
    assert isinstance(commands, list)
    assert isinstance(commands[0], dict)
    _, status, lines = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(change(1, commands=[{**commands[0], "day": "2027-03-07"}])),
        replies("Made-up reply."),
        installed=installed,
    )

    assert "It moves Thursday's intervals to the Saturday: no" in lines
    assert status == 1


def test_another_tool_is_answered_with_an_error_and_runs_nothing(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    other = ToolCall(id="toolu_made_up_other", name="propose_sessions", arguments={})
    provider, status, _ = run(
        calls(other),
        calls(change(1)),
        replies("Made-up reply."),
        installed=installed,
    )

    (answered,) = results_sent(provider, WEEK_SENT)
    assert answered.is_error
    assert json.loads(answered.content) == {
        "error": "This check runs only get_week and propose_changes"
    }
    assert status == 0


def test_a_second_draft_in_one_answer_is_answered_one_brief(
    installed: Mapping[str, LoadedMethodology],
) -> None:
    provider, status, lines = run(
        calls(WEEK_CALL, usage=READ_USAGE),
        calls(change(1), change(2)),
        replies("Made-up reply."),
        installed=installed,
    )

    second = results_sent(provider, DRAFT_SENT)[1]
    assert second.is_error
    assert json.loads(second.content) == {"error": "One brief at a time"}
    assert "Drafts: 1" in lines
    assert "A tool called twice in one answer: yes" in lines
    assert status == 0


def test_a_first_question_that_failed_asks_no_changes_question(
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
        scenario="changes",
    )

    assert out.getvalue().splitlines()[-1] == CHANGES_NOT_ASKED
    assert len(provider.calls) == 2
    assert status == 1


def test_main_takes_the_changes_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def recorded(*_args: object, scenario: str, **_kwargs: object) -> int:
        asked.append(scenario)
        return 0

    monkeypatch.setattr(check, "get_settings", settings_of)
    monkeypatch.setattr(check, "run_check", recorded)

    assert check.main(["--changes"]) == 0
    assert check.main(["--changes", "--sessions"]) == 2
    assert asked == ["changes"]
