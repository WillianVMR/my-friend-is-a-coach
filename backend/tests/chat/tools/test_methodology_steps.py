"""The steps `get_methodology` gives with each template (step C4 of the coach): in the shape of a
step the coach writes, the first and the last level's values, a fill template's length and
target, and a template a phase repeats given its steps once.

Read from the shipped files and the made-up `document()`. Pure: no database.
"""

from pathlib import Path
from typing import Any

import pytest

from app.chat.numbers import Support, unsupported
from app.chat.tools.methodology import GET_METHODOLOGY, methodology_result
from app.methodology.loader import INSTALLED_DIR, load_file
from app.methodology.schema import KeyTemplate
from tests.methodology.documents import FILE_NAME, document, write

SHIPPED = ("polarized_80_20.yaml", "pyramidal.yaml", "norwegian.yaml", "long_distance.yaml")


def every_template(result: dict[str, Any]) -> list[dict[str, Any]]:
    """The file's templates, then each phase's own, in the answer's order."""
    return [
        *result["templates"],
        *(one for phase in result["phases"] for one in phase["key_templates"] or []),
    ]


def every_step(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [inner for one in steps for inner in one.get("steps", [one])]


@pytest.mark.parametrize("file_name", SHIPPED)
def test_a_key_template_is_given_its_steps_once_and_a_fill_template_its_fill(
    file_name: str,
) -> None:
    result = methodology_result(load_file(INSTALLED_DIR / file_name)).model_dump(mode="json")
    # A template is known by its name and its distance: Long distance has two templates of
    # one name, one of them for the full distance.
    given: list[tuple[str, str | None]] = []

    for one in every_template(result):
        if one["kind"] == "fill":
            assert one["fill"] is not None, one["name"]
            assert one["steps"] is None, one["name"]
            assert one["level_count"] is None, one["name"]
            continue
        assert one["fill"] is None, one["name"]
        if one["steps"] is None:
            # A phase's template given earlier in the answer, under the same name and distance.
            assert (one["name"], one["distance"]) in given, one["name"]
            assert one["level_count"] is None, one["name"]
            assert one["first_level"] is None, one["name"]
            continue
        assert (one["name"], one["distance"]) not in given, one["name"]
        given.append((one["name"], one["distance"]))
    assert given


@pytest.mark.parametrize("file_name", SHIPPED)
def test_every_step_is_in_the_shape_the_coach_writes(file_name: str) -> None:
    """A step has one length, its own seconds, a level's or, against css, metres; a power
    equivalent exactly against lthr; a repeat its own count or a level's; and every level
    value a step or a repeat names is in the first and in the last level."""
    result = methodology_result(load_file(INSTALLED_DIR / file_name)).model_dump(mode="json")

    for one in every_template(result):
        if one["steps"] is None:
            continue
        names = {value["name"] for value in one["first_level"] or []}
        assert names == {value["name"] for value in one["last_level"] or []}, one["name"]
        for value in [*(one["first_level"] or []), *(one["last_level"] or [])]:
            assert ("count" in value) != ("seconds" in value), (one["name"], value)
        for item in one["steps"]:
            if "steps" in item:
                assert ("repeat" in item) != ("repeat_of_level" in item), one["name"]
                if "repeat_of_level" in item:
                    assert item["repeat_of_level"] in names, one["name"]
        for step in every_step(one["steps"]):
            lengths = [key for key in ("seconds", "seconds_of_level", "metres") if key in step]
            assert len(lengths) == 1, (one["name"], step)
            assert "metres" not in step or step["anchor"] == "css", (one["name"], step)
            assert ("power_equivalent" in step) == (step["anchor"] == "lthr"), (one["name"], step)
            if "seconds_of_level" in step:
                assert step["seconds_of_level"] in names, (one["name"], step)
            assert step["kind"] in ("warmup", "work", "recovery", "cooldown")
            low, high = step["range"]
            assert low <= high, (one["name"], step)


@pytest.mark.parametrize("file_name", SHIPPED)
def test_the_first_and_the_last_level_are_the_files(file_name: str) -> None:
    loaded = load_file(INSTALLED_DIR / file_name)
    result = methodology_result(loaded)
    raw = {
        one.name: one
        for templates in (
            loaded.methodology.key_sessions.templates,
            *(phase.key_sessions.templates for phase in loaded.phases.values()),
        )
        for one in templates
    }

    for one in result.templates + [
        each for phase in result.phases for each in phase.key_templates or []
    ]:
        own = raw.get(one.name)
        if not isinstance(own, KeyTemplate) or own.levels is None or one.steps is None:
            continue
        assert one.level_count == len(own.levels)
        assert one.first_level is not None
        assert one.last_level is not None
        # The same values in the same order, a duration in seconds.
        for given, index in ((one.first_level, 0), (one.last_level, len(own.levels) - 1)):
            assert {
                value.name: value.seconds if value.count is None else value.count for value in given
            } == own.level_values(index)
            assert [value.name for value in given] == list(own.level_values(index))


def test_the_numbers_of_the_steps_support_a_reply(tmp_path: Path) -> None:
    """Worked out by hand from `document()`: the repeats' first level is 3 of 3m (180 s) and
    the last 4 of 3m30s (210 s), at 1.0 to 1.1 of FTP with 2m (120 s) between, after 10m
    (600 s) at 0.5 to 0.6; the easy ride outdoors is 1h to 3h at 0.7 to 0.8 of LTHR, which
    stands for 0.55 to 0.7 of FTP.

    The number check reads a share as a percent only from zero to one, so 1.1 is not 110%:
    a share above one is said as the tool gives it."""
    write(tmp_path, document())
    support = Support()
    support.add_result(methodology_result(load_file(tmp_path / FILE_NAME)).model_dump_json())
    reply = (
        "Its repeats go from 3 of 3 minutes to 4 of 3:30 at 1.0 to 1.1 of FTP, with 2"
        " minutes between, after 10 minutes at 50 to 60%. The easy ride outdoors lasts 1 to"
        " 3 hours at 70 to 80% of LTHR, which stands for 55 to 70% of FTP."
    )

    assert unsupported(reply, support) == ()
    assert unsupported("At 100 to 110% of FTP.", support) == ("110",)


def test_the_description_says_the_steps_are_examples_not_a_menu() -> None:
    description = GET_METHODOLOGY.description

    assert "examples of the methodology's intensities to learn from, not a menu" in description
    assert "the shape of a step you write with propose_sessions" in description
    for field in ("steps", "first_level", "last_level", "level_count", "fill"):
        assert f"`{field}`" in description, field
    for field in ("repeat_of_level", "seconds_of_level"):
        assert f"`{field}`" in description, field
