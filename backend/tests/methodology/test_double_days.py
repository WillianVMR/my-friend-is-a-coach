"""The `double_days` block of a methodology file (spec 9.5, R77, double-threshold days).

`key_sessions.double_days: {per_week_max: 2, hours_between_min: 6}` says the file
plans double threshold days: two threshold sessions on one day, at most
`per_week_max` such days a week, the second starting at least
`hours_between_min` hours after the first ends. These tests hold the schema's block;
`norwegian.yaml` carries it since its version 2 (`test_norwegian.py`), and the two other
shipped files carry none. Each refusal changes one thing in a valid made-up file and expects
the exact lines, naming the file and the field at fault; where the reason is
Pydantic's wording, the file and the path are checked. Every sentence is written
out here rather than taken from the module.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.methodology.loader import INSTALLED_DIR, load_file
from app.methodology.schema import DoubleDays, cross_checks
from tests.methodology.documents import FILE_NAME, document, ftp, refusal, three_sports, write

Change = Callable[[dict[str, Any]], object]

MORE_THAN_KEYS = (
    "a double day is one of the week's key days, "
    "so there cannot be more of them than key sessions a week"
)
ONE_A_DAY = "allows one session a day, and a double day needs two (key_sessions.double_days)"


def fewer_than_two(sport: str) -> str:
    return (
        "a double day of one sport holds that sport's two threshold templates, "
        f"and this file has fewer than two {sport} key templates of category moderate"
    )


BLOCK = "key_sessions.double_days"


def second_tempo() -> dict[str, Any]:
    """A second made-up bike key template of category moderate."""
    return {
        "id": "bike_made_up_sweet_spot",
        "name": "Made-up sweet spot",
        "description": "Two invented blocks a little under threshold.",
        "sport": "bike",
        "environment": "trainer",
        "category": "moderate",
        "steps": [
            {"type": "warmup", "duration": "10m", "target": ftp(0.5, 0.6)},
            {
                "type": "repeat",
                "count": 2,
                "steps": [
                    {"type": "work", "duration": "12m", "target": ftp(0.85, 0.9)},
                    {"type": "recovery", "duration": "4m", "target": ftp(0.4, 0.5)},
                ],
            },
            {"type": "cooldown", "duration": "5m", "target": ftp(0.5, 0.6)},
        ],
    }


def with_double_days(per_week_max: int = 1, hours_between_min: int = 6) -> dict[str, Any]:
    """`document()`, a file of the bike alone, with two bike threshold templates and the block.

    Its key sessions are at most 2 a week, and 1 in its base phase, so a block of
    1 double day a week passes in the file and in the merged base.
    """
    data = document()
    data["key_sessions"]["templates"].append(second_tempo())
    data["key_sessions"]["double_days"] = {
        "per_week_max": per_week_max,
        "hours_between_min": hours_between_min,
    }
    return data


def changed(change: Change) -> dict[str, Any]:
    data = with_double_days()
    change(data)
    return data


def block(data: dict[str, Any]) -> dict[str, Any]:
    found: dict[str, Any] = data["key_sessions"]["double_days"]
    return found


# --- the usual case ---------------------------------------------------------------------


def test_a_file_with_the_block_loads_with_its_two_numbers(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, with_double_days()))

    assert loaded.methodology.key_sessions.double_days == DoubleDays(
        per_week_max=1, hours_between_min=6
    )


def test_the_yaml_text_of_the_block_loads(tmp_path: Path) -> None:
    # The form a file writes, a flow mapping on one line under key_sessions:
    # the made-up file is written out without the block, then the block put in
    # as text after per_sport_max.
    data = with_double_days()
    del data["key_sessions"]["double_days"]
    path = write(tmp_path, data)
    text = path.read_text(encoding="utf-8")
    after = "  per_sport_max:\n    bike: 2\n"
    assert text.count(after) == 1
    path.write_text(
        text.replace(after, f"{after}  double_days: {{per_week_max: 1, hours_between_min: 6}}\n"),
        encoding="utf-8",
    )

    loaded = load_file(path)

    assert loaded.methodology.key_sessions.double_days == DoubleDays(
        per_week_max=1, hours_between_min=6
    )


def test_a_file_without_the_block_has_none(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, document()))

    assert loaded.methodology.key_sessions.double_days is None
    assert all(one.key_sessions.double_days is None for one in loaded.phases.values())


@pytest.mark.parametrize("hours", [1, 12])
def test_the_hours_from_1_to_12_load(tmp_path: Path, hours: int) -> None:
    loaded = load_file(write(tmp_path, with_double_days(hours_between_min=hours)))

    double_days = loaded.methodology.key_sessions.double_days
    assert double_days is not None
    assert double_days.hours_between_min == hours


@pytest.mark.parametrize(
    ("per_week_max", "hours", "sentence"),
    [
        (
            1,
            1,
            "Double threshold days: two threshold sessions on one day, on the weekdays the "
            "athlete names, in build weeks only, each at its template's first level, the "
            "second starting at least 1 hour after the first ends; at most 1 double day a week.",
        ),
        (
            2,
            6,
            "Double threshold days: two threshold sessions on one day, on the weekdays the "
            "athlete names, in build weeks only, each at its template's first level, the "
            "second starting at least 6 hours after the first ends; at most 2 double days a "
            "week.",
        ),
    ],
)
def test_the_block_says_itself_in_one_sentence(
    per_week_max: int, hours: int, sentence: str
) -> None:
    assert DoubleDays(per_week_max=per_week_max, hours_between_min=hours).describe() == sentence


def test_the_block_cannot_be_changed() -> None:
    double_days = DoubleDays(per_week_max=2, hours_between_min=6)

    with pytest.raises(ValueError, match="frozen"):
        double_days.per_week_max = 3  # type: ignore[misc]  # the assignment is what is tested


# --- refusals of the block itself -------------------------------------------------------

WORDED: list[tuple[str, str, object]] = [
    ("no double days", "per_week_max", 0),
    ("a negative number of double days", "per_week_max", -1),
    ("a fraction of a double day", "per_week_max", 1.5),
    ("double days written as a float", "per_week_max", 1.0),
    ("double days as text", "per_week_max", "1"),
    ("double days as true", "per_week_max", True),
    ("double days as null", "per_week_max", None),
    ("no hours", "hours_between_min", 0),
    ("a negative number of hours", "hours_between_min", -6),
    ("a fraction of an hour", "hours_between_min", 6.5),
    ("hours written as a float", "hours_between_min", 6.0),
    ("hours as text", "hours_between_min", "6"),
    ("hours as true", "hours_between_min", True),
    ("13 hours", "hours_between_min", 13),
]


@pytest.mark.parametrize(
    ("field", "value"),
    [(field, value) for _, field, value in WORDED],
    ids=[name for name, _, _ in WORDED],
)
def test_a_number_that_cannot_be_is_refused_at_its_field(
    tmp_path: Path, field: str, value: object
) -> None:
    [line] = refusal(tmp_path, changed(lambda data: block(data).update({field: value})))

    assert line.startswith(f"{FILE_NAME}: {BLOCK}.{field}: ")


@pytest.mark.parametrize("field", ["per_week_max", "hours_between_min"])
def test_a_missing_number_is_refused(tmp_path: Path, field: str) -> None:
    assert refusal(tmp_path, changed(lambda data: block(data).pop(field))) == [
        f"{FILE_NAME}: {BLOCK}.{field}: is required"
    ]


EXPLAINED: list[tuple[str, Change, str]] = [
    (
        "a block of null",
        lambda data: data["key_sessions"].update(double_days=None),
        f"{BLOCK}: is empty",
    ),
    (
        "a key the block does not have",
        lambda data: block(data).update(per_day_max=2),
        f"{BLOCK}.per_day_max: is not a field here",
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


def test_a_block_that_is_a_number_is_refused_at_its_field(tmp_path: Path) -> None:
    [line] = refusal(tmp_path, changed(lambda data: data["key_sessions"].update(double_days=2)))

    assert line.startswith(f"{FILE_NAME}: {BLOCK}: ")


# --- the cross-checks -------------------------------------------------------------------


def test_more_double_days_than_key_sessions_a_week_is_refused(tmp_path: Path) -> None:
    # 3 double days a week against at most 2 key sessions a week.
    data = with_double_days(per_week_max=3)

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: {BLOCK}.per_week_max: {MORE_THAN_KEYS}"]


def test_as_many_double_days_as_key_sessions_a_week_pass_the_check(tmp_path: Path) -> None:
    # 2 double days against at most 2 key sessions a week: the file holds; the
    # base phase, at most 1 key session a week, is left out for this check.
    data = with_double_days(per_week_max=2)
    del data["phases"]["base"]

    double_days = load_file(write(tmp_path, data)).methodology.key_sessions.double_days

    assert double_days == DoubleDays(per_week_max=2, hours_between_min=6)


def test_a_sport_with_one_threshold_template_is_refused(tmp_path: Path) -> None:
    # `document()` has one bike template of category moderate, the tempo.
    data = document()
    data["key_sessions"]["double_days"] = {"per_week_max": 1, "hours_between_min": 6}

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: {BLOCK}: {fewer_than_two('bike')}"]


def test_each_sport_short_of_two_threshold_templates_is_named(tmp_path: Path) -> None:
    # `three_sports()` has one bike template of category moderate, no run's
    # (its one key run is high) and one swim's: each is said, in the order of
    # the file's sports.
    data = three_sports()
    data["key_sessions"]["double_days"] = {"per_week_max": 1, "hours_between_min": 6}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: {BLOCK}: {fewer_than_two(sport)}" for sport in ("bike", "run", "swim")
    ]


def test_one_session_a_day_is_refused(tmp_path: Path) -> None:
    # `max_sessions_per_day` is the made-up file's fourth constraint.
    data = changed(lambda data: data["constraints"][3].update(value=1))

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: constraints[3].value: {ONE_A_DAY}"]


def test_one_session_a_day_without_the_block_is_not_refused(tmp_path: Path) -> None:
    data = document()
    data["constraints"][3]["value"] = 1

    assert load_file(write(tmp_path, data)).methodology.key_sessions.double_days is None


NEED_SPACING = (
    "a double day is measured as one unit against the hours between key sessions, so a "
    "file with double days names min_hours_between_key_sessions, at least 24 hours"
)


def test_a_file_with_the_block_and_no_hours_between_key_sessions_is_refused(
    tmp_path: Path,
) -> None:
    # `min_hours_between_key_sessions` is the made-up file's second constraint; the
    # base phase writes no constraints, so it says the same at the file's place.
    data = changed(lambda data: data["constraints"].pop(1))

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: {BLOCK}: {NEED_SPACING}"]


def test_23_hours_between_key_sessions_with_the_block_is_refused(tmp_path: Path) -> None:
    data = changed(lambda data: data["constraints"][1].update(value=23))

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: constraints[1].value: {NEED_SPACING}"]


def test_24_hours_between_key_sessions_with_the_block_loads(tmp_path: Path) -> None:
    data = changed(lambda data: data["constraints"][1].update(value=24))

    loaded = load_file(write(tmp_path, data))

    assert loaded.methodology.key_sessions.double_days == DoubleDays(
        per_week_max=1, hours_between_min=6
    )


def test_few_hours_between_key_sessions_without_the_block_are_not_refused(
    tmp_path: Path,
) -> None:
    data = document()
    data["constraints"][1]["value"] = 12

    assert load_file(write(tmp_path, data)).methodology.key_sessions.double_days is None


def test_a_phase_that_drops_the_hours_between_key_sessions_is_refused(tmp_path: Path) -> None:
    # A phase's `constraints` replace the base's list whole: the merged phase is
    # held to the rule as the base is.
    data = with_double_days()
    data["phases"]["peak"] = {
        "weeks": 1,
        "constraints": [
            one for one in data["constraints"] if one["rule"] != "min_hours_between_key_sessions"
        ],
    }

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.peak(merged).{BLOCK}: {NEED_SPACING}",
    ]


def test_the_blocks_problems_are_listed_with_every_other(tmp_path: Path) -> None:
    # All three checks at fault and a problem of another check, at once: the
    # templates' first, then the double days' in the order of their checks.
    data = document()
    data["key_sessions"]["double_days"] = {"per_week_max": 3, "hours_between_min": 6}
    data["constraints"][3]["value"] = 1
    data["fill_sessions"]["templates"][0]["id"] = data["key_sessions"]["templates"][0]["id"]

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: fill_sessions.templates[0].id: another template has this id",
        f"{FILE_NAME}: {BLOCK}.per_week_max: {MORE_THAN_KEYS}",
        f"{FILE_NAME}: {BLOCK}: {fewer_than_two('bike')}",
        f"{FILE_NAME}: constraints[3].value: {ONE_A_DAY}",
    ]


def test_a_file_of_three_sports_with_two_threshold_templates_each_passes(tmp_path: Path) -> None:
    data = three_sports()
    templates = data["key_sessions"]["templates"]
    templates[2]["category"] = "moderate"  # the run's repeats
    second_run = {**templates[2], "id": "run_made_up_tempo", "name": "Made-up run tempo"}
    second_swim = {**templates[3], "id": "swim_made_up_threshold", "name": "Made-up swim set"}
    templates.extend([second_tempo(), second_run, second_swim])
    data["key_sessions"]["per_sport_max"] = {"bike": 2, "run": 2, "swim": 2}
    data["key_sessions"]["double_days"] = {"per_week_max": 1, "hours_between_min": 6}

    loaded = load_file(write(tmp_path, data))

    assert loaded.methodology.key_sessions.double_days == DoubleDays(
        per_week_max=1, hours_between_min=6
    )
    assert cross_checks(loaded.phase("base"), "base") == []


# --- a phase ------------------------------------------------------------------------------


def test_a_merged_phase_carries_the_bases_block(tmp_path: Path) -> None:
    # The made-up base phase changes the key sessions a week and says nothing
    # of double days: its merged view has the file's.
    loaded = load_file(write(tmp_path, with_double_days()))

    base = loaded.phase("base")
    assert "base" in loaded.phases
    assert base.key_sessions.per_week.max == 1
    assert base.key_sessions.double_days == DoubleDays(per_week_max=1, hours_between_min=6)
    assert cross_checks(base, "base") == []


def test_a_phase_that_writes_its_own_block_has_it(tmp_path: Path) -> None:
    data = with_double_days()
    data["phases"]["peak"] = {
        "weeks": 1,
        "key_sessions": {"double_days": {"per_week_max": 2, "hours_between_min": 8}},
    }

    loaded = load_file(write(tmp_path, data))

    assert loaded.phase("peak").key_sessions.double_days == DoubleDays(
        per_week_max=2, hours_between_min=8
    )
    assert loaded.methodology.key_sessions.double_days == DoubleDays(
        per_week_max=1, hours_between_min=6
    )


def test_a_phase_that_writes_one_number_keeps_the_other_of_the_base(tmp_path: Path) -> None:
    # A mapping is merged key by key (`phases.merge`), so a phase may change
    # one of the two numbers and keep the base's other.
    data = with_double_days()
    data["phases"]["peak"] = {"weeks": 1, "key_sessions": {"double_days": {"per_week_max": 2}}}

    loaded = load_file(write(tmp_path, data))

    assert loaded.phase("peak").key_sessions.double_days == DoubleDays(
        per_week_max=2, hours_between_min=6
    )


def test_a_phase_cannot_remove_the_block(tmp_path: Path) -> None:
    data = with_double_days()
    data["phases"]["peak"] = {"weeks": 1, "key_sessions": {"double_days": None}}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.peak(merged).{BLOCK}: is empty",
    ]


def test_a_phase_with_fewer_key_sessions_than_double_days_is_refused(tmp_path: Path) -> None:
    # 2 double days a week hold in the file, at most 2 key sessions a week, and
    # not in its base phase, which lowers that to 1.
    data = with_double_days(per_week_max=2)

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.base(merged).{BLOCK}.per_week_max: {MORE_THAN_KEYS}",
    ]


def test_a_phase_that_writes_its_templates_is_held_to_the_threshold_templates(
    tmp_path: Path,
) -> None:
    # `templates` is a list, replaced whole: a phase that writes one threshold
    # template of the bike breaks the block it carries from the base.
    data = with_double_days()
    tempo = document()["key_sessions"]["templates"][1]
    data["phases"]["peak"] = {"weeks": 1, "key_sessions": {"templates": [tempo]}}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.peak(merged).{BLOCK}: {fewer_than_two('bike')}",
    ]


def test_a_phase_with_one_session_a_day_is_refused(tmp_path: Path) -> None:
    # A phase's `constraints` replace the base's list whole.
    data = with_double_days()
    data["phases"]["peak"] = {
        "weeks": 1,
        "constraints": [
            *data["constraints"][:3],
            {"rule": "max_sessions_per_day", "value": 1},
            *data["constraints"][4:],
        ],
    }

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.peak(merged).constraints[3].value: {ONE_A_DAY}",
    ]


# --- the shipped files --------------------------------------------------------------------


# `norwegian.yaml` carries the block since its version 2 (`test_norwegian.py`).
@pytest.mark.parametrize("name", ["polarized_80_20.yaml", "pyramidal.yaml"])
def test_the_other_shipped_files_carry_no_block(name: str) -> None:
    loaded = load_file(INSTALLED_DIR / name)

    for methodology in (loaded.methodology, *loaded.phases.values()):
        assert methodology.key_sessions.double_days is None
