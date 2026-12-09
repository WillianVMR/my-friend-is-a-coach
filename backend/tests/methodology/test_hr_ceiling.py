"""A key template's heart rate ceiling (spec 9.5, the Norwegian step of stage 3).

`hr_ceiling: {below_lthr: 5}` holds every work step of the template at or below
the LTHR of its sport less 5 beats. This step teaches the schema the field and
nothing more: no shipped file carries one. Each refusal changes one thing in a
valid made-up file and expects the exact lines, naming the file and the field
at fault; where the reason is Pydantic's wording, the file and the path are
checked. Every sentence is written out here rather than taken from the module.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.methodology.loader import INSTALLED_DIR, load_file
from app.methodology.schema import HrCeiling, cross_checks
from tests.methodology.documents import (
    FILE_NAME,
    document,
    lthr,
    refusal,
    three_sports,
    write,
)

Change = Callable[[dict[str, Any]], object]

SWIM = "a swim template has no heart rate ceiling"
HR_TARGETS = "a template with heart rate targets has no heart rate ceiling"
NO_WORK = "a heart rate ceiling is held on work steps, and this template has none"

# Where the templates are in `three_sports`: the bike's intervals on the
# trainer, with their work step inside a repeat, the bike's tempo, with its
# work step outside one, the run's repeats and the swim's sets.
BIKE_KEY = "key_sessions.templates[0]"
TEMPO_KEY = "key_sessions.templates[1]"
RUN_KEY = "key_sessions.templates[2]"
SWIM_KEY = "key_sessions.templates[3]"

CEILING = {"below_lthr": 5}


def key(data: dict[str, Any], index: int) -> dict[str, Any]:
    template: dict[str, Any] = data["key_sessions"]["templates"][index]
    return template


def with_ceiling(template: dict[str, Any], ceiling: object = None) -> dict[str, Any]:
    """Give a template a heart rate ceiling, 5 beats below LTHR unless another is given."""
    template["hr_ceiling"] = dict(CEILING) if ceiling is None else ceiling
    return template


def changed(change: Change) -> dict[str, Any]:
    data = three_sports()
    change(data)
    return data


def no_work(template: dict[str, Any]) -> dict[str, Any]:
    """Make every work step of a template, inside a repeat or not, a recovery step."""
    for step in template["steps"]:
        for inner in step["steps"] if step["type"] == "repeat" else [step]:
            if inner["type"] == "work":
                inner["type"] = "recovery"
    return template


def outdoors(template: dict[str, Any]) -> dict[str, Any]:
    """Make a bike template an easy ride outdoors by heart rate, its steps kept."""
    template.update(environment="outdoor", category="low")
    for step in template["steps"]:
        step["target"] = lthr(0.6, 0.7, 0.5, 0.6)
    return template


def a_ride_and_a_run_with_ceilings() -> dict[str, Any]:
    data = three_sports()
    with_ceiling(key(data, 0))
    with_ceiling(key(data, 2), {"below_lthr": 3})
    return data


# --- the usual case ---------------------------------------------------------------------


def test_a_ride_and_a_run_with_work_steps_carry_their_ceilings(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, a_ride_and_a_run_with_ceilings()))

    assert [one.hr_ceiling for one in loaded.methodology.key_sessions.templates] == [
        HrCeiling(below_lthr=5),
        None,
        HrCeiling(below_lthr=3),
        None,
    ]


def test_the_yaml_text_of_a_ceiling_loads(tmp_path: Path) -> None:
    # The form a file writes, in a flow mapping on one line: the made-up file
    # is written out first, then the ride's ceiling put in as text.
    path = write(tmp_path, three_sports())
    text = path.read_text(encoding="utf-8")
    first = "  - id: bike_made_up_intervals\n"
    assert text.count(first) == 1
    path.write_text(
        text.replace(first, f"{first}    hr_ceiling: {{below_lthr: 5}}\n"), encoding="utf-8"
    )

    templates = load_file(path).methodology.key_sessions.templates

    assert templates[0].hr_ceiling == HrCeiling(below_lthr=5)
    assert [one.hr_ceiling for one in templates[1:]] == [None, None, None]


def test_a_template_without_a_ceiling_has_none(tmp_path: Path) -> None:
    templates = load_file(write(tmp_path, three_sports())).methodology.key_sessions.templates

    assert all(one.hr_ceiling is None for one in templates)


def test_a_ceiling_on_a_work_step_outside_a_repeat_holds(tmp_path: Path) -> None:
    # The tempo's one work step is not in a repeat.
    data = changed(lambda data: with_ceiling(key(data, 1), {"below_lthr": 1}))

    tempo = load_file(write(tmp_path, data)).methodology.key_sessions.templates[1]

    assert tempo.hr_ceiling == HrCeiling(below_lthr=1)


@pytest.mark.parametrize(
    ("beats", "sentence"),
    [
        (1, "A heart rate ceiling on every work step: 1 beat below LTHR."),
        (5, "A heart rate ceiling on every work step: 5 beats below LTHR."),
    ],
)
def test_a_ceiling_says_itself_in_one_sentence(beats: int, sentence: str) -> None:
    assert HrCeiling(below_lthr=beats).describe() == sentence


def test_the_ceiling_cannot_be_changed() -> None:
    ceiling = HrCeiling(below_lthr=5)

    with pytest.raises(ValueError, match="frozen"):
        ceiling.below_lthr = 6  # type: ignore[misc]  # the assignment is what is tested


# --- refusals of the field itself -------------------------------------------------------

WORDED: list[tuple[str, object, str]] = [
    ("zero beats", {"below_lthr": 0}, f"{BIKE_KEY}.hr_ceiling.below_lthr"),
    ("a negative number of beats", {"below_lthr": -5}, f"{BIKE_KEY}.hr_ceiling.below_lthr"),
    ("a fraction of a beat", {"below_lthr": 4.5}, f"{BIKE_KEY}.hr_ceiling.below_lthr"),
    ("a whole number written as a float", {"below_lthr": 5.0}, f"{BIKE_KEY}.hr_ceiling.below_lthr"),
    ("beats as text", {"below_lthr": "5"}, f"{BIKE_KEY}.hr_ceiling.below_lthr"),
    ("beats as true", {"below_lthr": True}, f"{BIKE_KEY}.hr_ceiling.below_lthr"),
    ("beats as null", {"below_lthr": None}, f"{BIKE_KEY}.hr_ceiling.below_lthr"),
    ("no beats", {}, f"{BIKE_KEY}.hr_ceiling.below_lthr"),
    ("a ceiling that is a number", 5, f"{BIKE_KEY}.hr_ceiling"),
]


@pytest.mark.parametrize(
    ("ceiling", "path"),
    [(ceiling, path) for _, ceiling, path in WORDED],
    ids=[name for name, _, _ in WORDED],
)
def test_a_ceiling_that_cannot_be_is_refused_at_its_field(
    tmp_path: Path, ceiling: object, path: str
) -> None:
    [line] = refusal(tmp_path, changed(lambda data: with_ceiling(key(data, 0), ceiling)))

    assert line.startswith(f"{FILE_NAME}: {path}: ")


EXPLAINED: list[tuple[str, Change, str]] = [
    (
        "a ceiling of null",
        lambda data: key(data, 0).update(hr_ceiling=None),
        f"{BIKE_KEY}.hr_ceiling: is empty",
    ),
    (
        "a key the ceiling does not have",
        lambda data: with_ceiling(key(data, 0), {"below_lthr": 5, "above_lthr": 2}),
        f"{BIKE_KEY}.hr_ceiling.above_lthr: is not a field here",
    ),
    (
        "a ceiling on a fill template",
        lambda data: with_ceiling(data["fill_sessions"]["templates"][0]),
        "fill_sessions.templates[0].hr_ceiling: is not a field here",
    ),
]


@pytest.mark.parametrize(
    ("change", "line"),
    [(change, line) for _, change, line in EXPLAINED],
    ids=[name for name, _, _ in EXPLAINED],
)
def test_a_refusal_names_the_file_the_path_and_the_reason(
    tmp_path: Path, change: Change, line: str
) -> None:
    assert refusal(tmp_path, changed(change)) == [f"{FILE_NAME}: {line}"]


# --- the cross-checks -------------------------------------------------------------------

CROSS: list[tuple[str, Change, list[str]]] = [
    (
        "a ceiling on a swim",
        lambda data: with_ceiling(key(data, 3)),
        [f"{SWIM_KEY}.hr_ceiling: {SWIM}"],
    ),
    (
        # The swim is said alone: nothing more of a swim's ceiling.
        "a ceiling on a swim with no work step",
        lambda data: with_ceiling(no_work(key(data, 3))),
        [f"{SWIM_KEY}.hr_ceiling: {SWIM}"],
    ),
    (
        "a ceiling on a ride by heart rate",
        lambda data: with_ceiling(outdoors(key(data, 1))),
        [f"{TEMPO_KEY}.hr_ceiling: {HR_TARGETS}"],
    ),
    (
        "a ceiling on a ride with no work step",
        lambda data: with_ceiling(no_work(key(data, 1))),
        [f"{TEMPO_KEY}.hr_ceiling: {NO_WORK}"],
    ),
    (
        "a ceiling on a run with no work step, inside its repeat or not",
        lambda data: with_ceiling(no_work(key(data, 2))),
        [f"{RUN_KEY}.hr_ceiling: {NO_WORK}"],
    ),
    (
        # Both, in the order of the checks: the heart rate targets first.
        "a ceiling on a ride by heart rate with no work step",
        lambda data: with_ceiling(no_work(outdoors(key(data, 1)))),
        [f"{TEMPO_KEY}.hr_ceiling: {HR_TARGETS}", f"{TEMPO_KEY}.hr_ceiling: {NO_WORK}"],
    ),
]


@pytest.mark.parametrize(
    ("change", "lines"),
    [(change, lines) for _, change, lines in CROSS],
    ids=[name for name, _, _ in CROSS],
)
def test_a_ceiling_where_it_cannot_hold_is_refused(
    tmp_path: Path, change: Change, lines: list[str]
) -> None:
    assert refusal(tmp_path, changed(change)) == [f"{FILE_NAME}: {line}" for line in lines]


def test_the_rides_by_heart_rate_and_with_no_work_pass_without_a_ceiling(tmp_path: Path) -> None:
    # What the cross-checks refuse above is the ceiling, not the template.
    data = three_sports()
    outdoors(key(data, 1))
    no_work(key(data, 2))
    no_work(key(data, 3))

    assert load_file(write(tmp_path, data)).methodology.key_sessions.templates[1].hr_ceiling is None


def test_the_ceilings_problems_are_listed_with_every_other(tmp_path: Path) -> None:
    # Two ceilings at fault and a problem of another check, all at once, in
    # the order of the templates.
    data = three_sports()
    with_ceiling(key(data, 3))
    with_ceiling(no_work(key(data, 1)))
    data["fill_sessions"]["templates"][0]["id"] = key(data, 0)["id"]

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: {TEMPO_KEY}.hr_ceiling: {NO_WORK}",
        f"{FILE_NAME}: {SWIM_KEY}.hr_ceiling: {SWIM}",
        f"{FILE_NAME}: fill_sessions.templates[0].id: another template has this id",
    ]


# --- a phase ------------------------------------------------------------------------------


def test_a_merged_phase_keeps_the_bases_ceiling(tmp_path: Path) -> None:
    # The made-up base phase changes the shares and the key sessions a week,
    # and names no template: its templates are the base's, ceilings and all.
    loaded = load_file(write(tmp_path, a_ride_and_a_run_with_ceilings()))

    base = loaded.phase("base")
    assert "base" in loaded.phases
    assert base.key_sessions.per_week.max == 1
    assert base.key_sessions.templates == loaded.methodology.key_sessions.templates
    assert [one.hr_ceiling for one in base.key_sessions.templates] == [
        HrCeiling(below_lthr=5),
        None,
        HrCeiling(below_lthr=3),
        None,
    ]
    assert cross_checks(base, "base") == []


def test_a_phase_that_writes_its_templates_is_held_to_the_ceilings_checks(
    tmp_path: Path,
) -> None:
    # A phase cannot change one template: `templates` is a list, replaced
    # whole, so a phase that writes it writes every template with its own
    # ceiling or none, and the merged phase is checked like the file.
    data = three_sports()
    written = three_sports()
    phase_templates = [with_ceiling(key(written, 0)), with_ceiling(key(written, 3))]
    data["phases"]["peak"] = {"weeks": 1, "key_sessions": {"templates": phase_templates}}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.peak(merged).key_sessions.templates[1].hr_ceiling: {SWIM}"
    ]


def test_a_phase_that_writes_its_templates_without_a_ceiling_has_none(tmp_path: Path) -> None:
    data = a_ride_and_a_run_with_ceilings()
    tempo = document()["key_sessions"]["templates"][1]
    data["phases"]["peak"] = {"weeks": 1, "key_sessions": {"templates": [tempo]}}

    loaded = load_file(write(tmp_path, data))

    assert [one.hr_ceiling for one in loaded.phase("peak").key_sessions.templates] == [None]
    assert loaded.methodology.key_sessions.templates[0].hr_ceiling == HrCeiling(below_lthr=5)


# --- the shipped files --------------------------------------------------------------------


# The Norwegian file carries ceilings on four templates, held in `test_norwegian.py`.
@pytest.mark.parametrize("name", ["polarized_80_20.yaml", "pyramidal.yaml"])
def test_polarized_and_pyramidal_carry_no_ceiling(name: str) -> None:
    loaded = load_file(INSTALLED_DIR / name)

    for methodology in (loaded.methodology, *loaded.phases.values()):
        assert all(one.hr_ceiling is None for one in methodology.key_sessions.templates)
