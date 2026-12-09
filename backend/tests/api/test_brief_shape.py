"""The shape of a week's brief, judged without HTTP (`app.api.plan.brief_of`; step C3 of the coach).

Generate's route turns a refusal into its 422 (`tests.api.test_plan`); the
coach's tool will turn it into its own refusal. Every brief here is made up.
"""

from typing import Any

import pytest

from app.api.plan import (
    DAY_WITHOUT_SPORT,
    NOT_A_BRIEF,
    WHY_MOST,
    WHY_TOO_LONG,
    BriefSent,
    BriefShapeRefused,
    brief_of,
)
from app.planner.brief import KeyChoice, WeekBrief


def sent(**fields: Any) -> BriefSent:
    return BriefSent.model_validate(fields)


def refused(brief: BriefSent) -> str:
    with pytest.raises(BriefShapeRefused) as caught:
        brief_of(brief)
    assert str(caught.value) == caught.value.sentence
    return caught.value.sentence


def test_no_brief_and_a_brief_that_sets_nothing_are_none_and_drop_the_reason() -> None:
    assert brief_of(None) == (None, None)
    assert brief_of(sent(why="A made-up reason")) == (None, None)


def test_a_brief_is_put_in_order_and_its_reason_kept() -> None:
    brief, why = brief_of(
        sent(
            load=300,
            split={"run": 20.0, "bike": 80},
            bricks=[{"day": "sat", "kind": "bike_run"}, {"day": "tue", "kind": "swim_bike"}],
            days={"wed": ["swim", "bike"]},
            keys=[{"template": "bike_long_intervals", "level": 1}, {"template": "run_tempo"}],
            long={"bike": 7_200},
            why="A made-up reason",
        )
    )

    assert brief == WeekBrief(
        load=300.0,
        split={"bike": 80, "run": 20},
        bricks=(("tue", "swim_bike"), ("sat", "bike_run")),
        days={"wed": ("bike", "swim")},
        keys=(KeyChoice("bike_long_intervals", 1), KeyChoice("run_tempo")),
        long={"bike": 7_200},
    )
    assert why == "A made-up reason"


def test_a_reason_of_spaces_is_none_and_one_of_the_most_characters_is_kept() -> None:
    assert brief_of(sent(load=300, why="   ")) == (WeekBrief(load=300.0), None)
    assert brief_of(sent(load=300, why="a" * WHY_MOST))[1] == "a" * WHY_MOST


@pytest.mark.parametrize(
    ("fields", "sentence"),
    [
        ({"days": {"tue": []}}, DAY_WITHOUT_SPORT),
        # A day with no sport is checked first, before a split that cannot be.
        ({"days": {"tue": []}, "split": {"bike": 50.5, "run": 49.5}}, DAY_WITHOUT_SPORT),
        ({"split": {"bike": 50.5, "run": 49.5}}, NOT_A_BRIEF),
        ({"split": {"bike": float("inf")}}, NOT_A_BRIEF),
        ({"load": -1}, NOT_A_BRIEF),
        (
            {"bricks": [{"day": "sat", "kind": "bike_run"}, {"day": "sat", "kind": "swim_run"}]},
            NOT_A_BRIEF,
        ),
        ({"days": {"tue": ["bike", "bike"]}}, NOT_A_BRIEF),
        ({"keys": [{"template": "bike_long_intervals", "level": -1}]}, NOT_A_BRIEF),
        ({"long": {"bike": 0}}, NOT_A_BRIEF),
        ({"load": 300, "why": "a" * (WHY_MOST + 1)}, WHY_TOO_LONG),
        # The brief is judged before its reason.
        ({"load": -1, "why": "a" * (WHY_MOST + 1)}, NOT_A_BRIEF),
    ],
)
def test_a_brief_that_cannot_be_is_refused_with_its_sentence_in_order(
    fields: dict[str, Any], sentence: str
) -> None:
    assert refused(sent(**fields)) == sentence
