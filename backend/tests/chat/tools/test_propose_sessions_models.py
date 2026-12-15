"""The shapes of the tool `propose_sessions` (step C4 of the coach): its arguments are
strict and close for a provider's strict mode, and its result holds a draft or a refusal.
Every value is made up."""

import json
from typing import Any

import pytest
from pydantic import ValidationError

from app.chat.contract import closed_schema
from app.chat.tools.propose_sessions import (
    ProposeSessionsArguments,
    ProposeSessionsResult,
    WrittenRepeat,
    WrittenStep,
)


def a_step(**changed: Any) -> dict[str, Any]:
    return {
        "kind": "work",
        "seconds": 480,
        "metres": None,
        "anchor": "ftp",
        "range": [0.95, 1.0],
        "power_equivalent": None,
        **changed,
    }


def a_session(**changed: Any) -> dict[str, Any]:
    return {
        "day": "2027-01-12",
        "start": "18:00",
        "sport": "bike",
        "environment": "trainer",
        "title": "Over-unders",
        "purpose": "Time just under and at threshold.",
        "long": False,
        "steps": [
            a_step(kind="warmup", seconds=900, range=[0.55, 0.75]),
            {"repeat": 3, "steps": [a_step(), a_step(kind="recovery", range=[0.5, 0.6])]},
            a_step(kind="cooldown", seconds=600, range=[0.5, 0.65]),
        ],
        **changed,
    }


def arguments(**changed: Any) -> dict[str, Any]:
    return {
        "remove_all": False,
        "remove": ["01940000-0000-7000-8000-000000000001"],
        "add": [a_session()],
        "why": "A made-up reason in plain words.",
        **changed,
    }


def test_the_arguments_close_for_a_strict_provider() -> None:
    schema = closed_schema(ProposeSessionsArguments)

    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"week", "remove_all", "remove", "add", "why"}
    assert schema["properties"]["week"]["enum"] == ["generate", "under_way"]
    session = schema["$defs"]["WrittenSession"]
    # A default is left out: every field is required, `long` included.
    assert "long" in session["required"]
    assert schema["$defs"]["WrittenStep"]["additionalProperties"] is False


def test_a_week_of_steps_and_repeats_is_read() -> None:
    swim = a_session(
        sport="swim",
        environment="pool",
        steps=[a_step(seconds=None, metres=400, anchor="css", range=[-2, 0])],
    )
    read = ProposeSessionsArguments.model_validate(arguments(add=[a_session(), swim]))

    first = read.add[0].steps
    assert isinstance(first[0], WrittenStep)
    assert isinstance(first[1], WrittenRepeat)
    assert first[1].repeat == 3
    assert read.add[1].steps[0] == WrittenStep(
        kind="work", seconds=None, metres=400, anchor="css", range=[-2, 0], power_equivalent=None
    )


def test_long_is_false_when_not_given() -> None:
    session = a_session()
    del session["long"]

    assert ProposeSessionsArguments.model_validate(arguments(add=[session])).add[0].long is False


def test_a_call_stored_before_the_week_was_an_argument_reads_as_the_week_generate_makes() -> None:
    # A call of the tool as stored before `week` was added: no key (R141).
    stored = arguments()
    assert "week" not in stored

    # As the loop and the conversation's read validate a stored call.
    read = ProposeSessionsArguments.model_validate_json(json.dumps(stored), strict=True)
    assert read.week == "generate"
    assert ProposeSessionsArguments.model_validate(arguments(week="under_way")).week == "under_way"
    with pytest.raises(ValidationError):
        ProposeSessionsArguments.model_validate(arguments(week="next"))


@pytest.mark.parametrize(
    "add",
    [
        # A field the shape does not have.
        [a_session(template="bike_long_intervals")],
        [a_session(steps=[a_step(level=1)])],
        # A repeat inside a repeat.
        [a_session(steps=[{"repeat": 2, "steps": [{"repeat": 2, "steps": [a_step()]}]}])],
        # An anchor and a sport the engine does not know.
        [a_session(steps=[a_step(anchor="max_hr")])],
        [a_session(sport="other")],
    ],
)
def test_what_the_shape_cannot_hold_is_refused(add: list[dict[str, Any]]) -> None:
    with pytest.raises(ValidationError):
        ProposeSessionsArguments.model_validate(arguments(add=add))


def test_a_result_holds_a_refusal_or_a_draft() -> None:
    refused = ProposeSessionsResult.model_validate(
        {
            "week_start": "2027-01-11",
            "week_end": "2027-01-17",
            "why": "A made-up reason.",
            "refused": {
                "case": "overlap",
                "sentence": "Two sessions overlap in time.",
                "where": "add[1].start",
            },
            "draft": None,
        }
    )
    assert refused.refused is not None
    assert refused.draft is None

    with pytest.raises(ValidationError):
        ProposeSessionsResult.model_validate(
            {
                **refused.model_dump(mode="json"),
                "refused": {"case": "no_such_case", "sentence": "Made up.", "where": None},
            }
        )
