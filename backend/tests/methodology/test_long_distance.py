"""What a file is meant for, a key template's distance and its long mark (long distance, stage 3).

`meant_for: {discipline: triathlon, formats: [half, full]}` says what a file is
meant for; a key template may carry `distance: half`, a format the file is meant
for, and `long: true`, marking a ride or a run as its sport's long session. A plan
takes one group of a phase's key templates (`key_templates_for`): those of its
distance where the phase has some, else those with none. These tests hold the
schema's fields, their cross-checks for each group a plan can take, and the
selection; no shipped file carries any of them. Each refusal changes one thing in a
valid made-up file and expects the exact lines, naming the file and the field at
fault; where the reason is Pydantic's wording, the file and the path are checked.
Every sentence is written out here rather than taken from the module.
"""

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any, get_args

import pytest

from app.athlete import goals
from app.methodology import schema
from app.methodology.loader import INSTALLED_DIR, load_file
from app.methodology.schema import KeyTemplate, MeantFor, cross_checks, key_templates_for
from tests.methodology.documents import FILE_NAME, document, ftp, refusal, three_sports, write
from tests.methodology.test_double_days import second_tempo

Change = Callable[[dict[str, Any]], object]

NOT_MEANT_FOR = (
    "a key template has a distance only in a file meant for a triathlon of that format "
    "(meant_for.formats)"
)
SWIM_NEVER_LONG = "a swim is never called long: only a bike or a run key template is"
NONE_WITHOUT_A_DISTANCE = (
    "a plan with no distance takes the key templates with no distance, and this list has none"
)
LONG_BESIDE_DOUBLE_DAYS = (
    "a double day takes threshold templates by its own rule, so in a file with double "
    "days (key_sessions.double_days) a key template of category moderate is not marked long"
)
LONG_IS_TRUE = "long is written true, or left out"
ONLY_A_TRIATHLON = "only a triathlon has formats"
FORMAT_TWICE = "a format is named twice"


def long_twice(sport: str) -> str:
    return (
        f"a plan takes at most one {sport} key template marked long, "
        f"and an earlier {sport} template it takes with this one is marked long"
    )


def fewer_than_two(sport: str, distance: str | None = None) -> str:
    if distance is None:
        return (
            "a double day of one sport holds that sport's two threshold templates, "
            f"and this file has fewer than two {sport} key templates of category moderate"
        )
    return (
        "a double day of one sport holds that sport's two threshold templates, "
        f"and the key templates a plan of the distance {distance} takes hold fewer "
        f"than two {sport} templates of category moderate"
    )


def key(data: dict[str, Any], index: int) -> dict[str, Any]:
    template: dict[str, Any] = data["key_sessions"]["templates"][index]
    return template


def keys(data: dict[str, Any]) -> list[dict[str, Any]]:
    templates: list[dict[str, Any]] = data["key_sessions"]["templates"]
    return templates


def of_distance(template: dict[str, Any], distance: str, suffix: str) -> dict[str, Any]:
    """A copy of a template with its own id, for a plan of `distance`."""
    family = copy.deepcopy(template)
    family["id"] = f"{template['id']}_{suffix}"
    family["distance"] = distance
    return family


def half_and_full() -> dict[str, Any]:
    """`three_sports()` meant for a half or a full distance triathlon, with a half family.

    Key templates: the four of `three_sports()` with no distance (0 the bike's
    intervals, 1 the bike's tempo, 2 the run's repeats, 3 the swim's sets), then
    a copy of the bike's tempo (4) and of the run's repeats (5) for the half.
    """
    data = three_sports()
    data["meant_for"] = {"discipline": "triathlon", "formats": ["half", "full"]}
    keys(data).extend(
        [of_distance(key(data, 1), "half", "half"), of_distance(key(data, 2), "half", "half")]
    )
    return data


def changed(change: Change, start: Callable[[], dict[str, Any]] = half_and_full) -> dict[str, Any]:
    data = start()
    change(data)
    return data


# --- the names held equal to the goals' ---------------------------------------------------


def test_the_disciplines_are_the_goals_own() -> None:
    assert get_args(schema.Discipline) == get_args(goals.Discipline)


def test_the_named_formats_are_the_goals_own_in_their_order() -> None:
    assert tuple(goals.FORMATS) == schema.NAMED_FORMATS
    assert get_args(schema.NamedFormat) == get_args(goals.NamedFormat)
    assert "custom" not in schema.NAMED_FORMATS


# --- what a file is meant for ---------------------------------------------------------------


def test_a_file_meant_for_a_half_or_a_full_loads_with_its_block(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, half_and_full()))

    assert loaded.methodology.meant_for == MeantFor(
        discipline="triathlon", formats=("half", "full")
    )


def test_the_yaml_text_of_the_block_loads(tmp_path: Path) -> None:
    # The form a file writes, a flow mapping on one line: the made-up file is
    # written out, then the block put in as text after the sports.
    path = write(tmp_path, three_sports())
    text = path.read_text(encoding="utf-8")
    sports = "sports:\n- bike\n- run\n- swim\n"
    assert text.count(sports) == 1
    path.write_text(
        text.replace(
            sports, f"{sports}meant_for: {{discipline: triathlon, formats: [half, full]}}\n"
        ),
        encoding="utf-8",
    )

    assert load_file(path).methodology.meant_for == MeantFor(
        discipline="triathlon", formats=("half", "full")
    )


def test_a_file_without_the_block_is_meant_for_anything(tmp_path: Path) -> None:
    assert load_file(write(tmp_path, three_sports())).methodology.meant_for is None


def test_a_merged_phase_keeps_the_files_block(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, half_and_full()))

    assert loaded.phase("base").meant_for == loaded.methodology.meant_for


SAID: list[tuple[dict[str, Any], str]] = [
    ({"discipline": "cycling"}, "Meant for a cycling event."),
    ({"discipline": "running"}, "Meant for a running event."),
    ({"discipline": "swimming"}, "Meant for a swimming event."),
    ({"discipline": "triathlon"}, "Meant for a triathlon."),
    ({"discipline": "triathlon", "formats": ["sprint"]}, "Meant for a sprint distance triathlon."),
    (
        {"discipline": "triathlon", "formats": ["olympic"]},
        "Meant for an Olympic distance triathlon.",
    ),
    ({"discipline": "triathlon", "formats": ["half"]}, "Meant for a half distance triathlon."),
    ({"discipline": "triathlon", "formats": ["full"]}, "Meant for a full distance triathlon."),
    (
        {"discipline": "triathlon", "formats": ["half", "full"]},
        "Meant for a half or a full distance triathlon.",
    ),
    (
        # Said in the order of the formats, however the file lists them.
        {"discipline": "triathlon", "formats": ["full", "half"]},
        "Meant for a half or a full distance triathlon.",
    ),
    (
        {"discipline": "triathlon", "formats": ["half", "sprint", "olympic"]},
        "Meant for a sprint, an Olympic or a half distance triathlon.",
    ),
    (
        {"discipline": "triathlon", "formats": ["full", "half", "olympic", "sprint"]},
        "Meant for a sprint, an Olympic, a half or a full distance triathlon.",
    ),
]


@pytest.mark.parametrize(("block", "sentence"), SAID, ids=[sentence for _, sentence in SAID])
def test_the_block_says_itself_in_one_sentence(block: dict[str, Any], sentence: str) -> None:
    assert MeantFor.model_validate(block).describe() == sentence


def test_the_block_cannot_be_changed() -> None:
    meant_for = MeantFor(discipline="triathlon")

    with pytest.raises(ValueError, match="frozen"):
        meant_for.discipline = "running"  # type: ignore[misc]  # the assignment is what is tested


MEANT_WORDED: list[tuple[str, object, str]] = [
    (
        "a discipline the application does not have",
        {"discipline": "rowing"},
        "meant_for.discipline",
    ),
    ("no discipline", {"formats": ["half"]}, "meant_for.discipline"),
    (
        "a custom format",
        {"discipline": "triathlon", "formats": ["custom"]},
        "meant_for.formats[0]",
    ),
    ("formats as text", {"discipline": "triathlon", "formats": "half"}, "meant_for.formats"),
    ("a block that is text", "triathlon", "meant_for"),
]


@pytest.mark.parametrize(
    ("block", "path"),
    [(block, path) for _, block, path in MEANT_WORDED],
    ids=[name for name, _, _ in MEANT_WORDED],
)
def test_a_block_that_cannot_be_is_refused_at_its_field(
    tmp_path: Path, block: object, path: str
) -> None:
    data = three_sports()
    data["meant_for"] = block

    [line] = refusal(tmp_path, data)

    assert line.startswith(f"{FILE_NAME}: {path}: ")


MEANT_EXPLAINED: list[tuple[str, object, str]] = [
    ("a block of null", None, "meant_for: is empty"),
    (
        "formats of null",
        {"discipline": "triathlon", "formats": None},
        "meant_for.formats: is empty",
    ),
    (
        "no formats in the list",
        {"discipline": "triathlon", "formats": []},
        "meant_for.formats: is empty",
    ),
    (
        "a format named twice",
        {"discipline": "triathlon", "formats": ["half", "full", "half"]},
        f"meant_for.formats: {FORMAT_TWICE}",
    ),
    (
        "formats of a cycling event",
        {"discipline": "cycling", "formats": ["half"]},
        f"meant_for: {ONLY_A_TRIATHLON}",
    ),
    (
        "formats of a running event",
        {"discipline": "running", "formats": ["sprint", "olympic"]},
        f"meant_for: {ONLY_A_TRIATHLON}",
    ),
    (
        "a key the block does not have",
        {"discipline": "triathlon", "distance": "half"},
        "meant_for.distance: is not a field here",
    ),
]


@pytest.mark.parametrize(
    ("block", "line"),
    [(block, line) for _, block, line in MEANT_EXPLAINED],
    ids=[name for name, _, _ in MEANT_EXPLAINED],
)
def test_a_refusal_of_the_block_names_the_file_the_path_and_the_reason(
    tmp_path: Path, block: object, line: str
) -> None:
    data = three_sports()
    data["meant_for"] = block

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: {line}"]


def test_a_phase_cannot_say_what_the_file_is_meant_for(tmp_path: Path) -> None:
    data = three_sports()
    data["phases"]["base"]["meant_for"] = {"discipline": "triathlon"}

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: phases.base.meant_for: is not a field here"]


# --- a key template's distance ----------------------------------------------------------------


def test_the_family_carries_its_distance_and_the_rest_none(tmp_path: Path) -> None:
    templates = load_file(write(tmp_path, half_and_full())).methodology.key_sessions.templates

    assert [one.distance for one in templates] == [None, None, None, None, "half", "half"]


def test_every_named_format_may_be_a_distance(tmp_path: Path) -> None:
    data = three_sports()
    data["meant_for"] = {
        "discipline": "triathlon",
        "formats": ["sprint", "olympic", "half", "full"],
    }
    for index, distance in enumerate(("sprint", "olympic", "half", "full")):
        keys(data).append(of_distance(key(data, 1), distance, str(index)))

    templates = load_file(write(tmp_path, data)).methodology.key_sessions.templates

    assert [one.distance for one in templates[4:]] == ["sprint", "olympic", "half", "full"]


DISTANCE_WORDED: list[tuple[str, object]] = [
    ("a custom distance", "custom"),
    ("a distance the application does not have", "ironman"),
    ("a distance as a number", 70.3),
    ("a distance as true", True),
]


@pytest.mark.parametrize(
    "distance", [distance for _, distance in DISTANCE_WORDED], ids=[n for n, _ in DISTANCE_WORDED]
)
def test_a_distance_that_cannot_be_is_refused_at_its_field(
    tmp_path: Path, distance: object
) -> None:
    [line] = refusal(tmp_path, changed(lambda data: key(data, 4).update(distance=distance)))

    assert line.startswith(f"{FILE_NAME}: key_sessions.templates[4].distance: ")


DISTANCE_EXPLAINED: list[tuple[str, Change, list[str]]] = [
    (
        "a distance of null",
        lambda data: key(data, 4).update(distance=None),
        ["key_sessions.templates[4].distance: is empty"],
    ),
    (
        "a distance on a fill template",
        lambda data: data["fill_sessions"]["templates"][0].update(distance="half"),
        ["fill_sessions.templates[0].distance: is not a field here"],
    ),
    (
        "a distance the file is not meant for",
        lambda data: key(data, 5).update(distance="olympic"),
        [f"key_sessions.templates[5].distance: {NOT_MEANT_FOR}"],
    ),
    (
        # Both templates of the family, in their order.
        "a distance in a file meant for anything",
        lambda data: data.pop("meant_for"),
        [
            f"key_sessions.templates[4].distance: {NOT_MEANT_FOR}",
            f"key_sessions.templates[5].distance: {NOT_MEANT_FOR}",
        ],
    ),
    (
        "a distance in a file meant for a triathlon of no format",
        lambda data: data["meant_for"].pop("formats"),
        [
            f"key_sessions.templates[4].distance: {NOT_MEANT_FOR}",
            f"key_sessions.templates[5].distance: {NOT_MEANT_FOR}",
        ],
    ),
    (
        "a distance in a file meant for a running event",
        lambda data: data.update(meant_for={"discipline": "running"}),
        [
            f"key_sessions.templates[4].distance: {NOT_MEANT_FOR}",
            f"key_sessions.templates[5].distance: {NOT_MEANT_FOR}",
        ],
    ),
    (
        "every template of a distance, none left for a plan with none",
        lambda data: [one.update(distance="full") for one in keys(data)[:4]],
        [f"key_sessions.templates: {NONE_WITHOUT_A_DISTANCE}"],
    ),
]


@pytest.mark.parametrize(
    ("change", "lines"),
    [(change, lines) for _, change, lines in DISTANCE_EXPLAINED],
    ids=[name for name, _, _ in DISTANCE_EXPLAINED],
)
def test_a_distance_where_it_cannot_be_is_refused(
    tmp_path: Path, change: Change, lines: list[str]
) -> None:
    assert refusal(tmp_path, changed(change)) == [f"{FILE_NAME}: {line}" for line in lines]


def test_a_file_meant_for_formats_with_no_distance_anywhere_loads(tmp_path: Path) -> None:
    # Every format falls back on the templates with no distance: one group.
    data = three_sports()
    data["meant_for"] = {"discipline": "triathlon", "formats": ["half", "full"]}

    loaded = load_file(write(tmp_path, data))

    assert loaded.reads_a_distance() is False


def test_ids_stay_unique_across_the_groups(tmp_path: Path) -> None:
    data = half_and_full()
    key(data, 4)["id"] = key(data, 1)["id"]

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: key_sessions.templates[4].id: another template has this id"
    ]


# --- the long mark ------------------------------------------------------------------------------


def test_a_ride_and_a_run_marked_long_load_with_their_marks(tmp_path: Path) -> None:
    data = half_and_full()
    key(data, 1)["long"] = True
    key(data, 2)["long"] = True

    templates = load_file(write(tmp_path, data)).methodology.key_sessions.templates

    assert [one.long for one in templates] == [None, True, True, None, None, None]


def test_one_long_ride_in_each_group_loads(tmp_path: Path) -> None:
    # The groups share no template: a long ride with no distance and a long
    # ride of the half are each the one of their group.
    data = half_and_full()
    key(data, 1)["long"] = True
    key(data, 4)["long"] = True
    key(data, 5)["long"] = True

    templates = load_file(write(tmp_path, data)).methodology.key_sessions.templates

    assert [one.long for one in templates] == [None, True, None, None, True, True]


@pytest.mark.parametrize(
    "value", [False, 1, "true", "yes"], ids=["false", "one", "true as text", "yes as text"]
)
def test_a_long_mark_other_than_true_is_refused(tmp_path: Path, value: object) -> None:
    assert refusal(tmp_path, changed(lambda data: key(data, 1).update(long=value))) == [
        f"{FILE_NAME}: key_sessions.templates[1].long: {LONG_IS_TRUE}"
    ]


def marked(data: dict[str, Any], *indices: int, adding: int) -> None:
    """Add a copy of key template `adding` for the half, last, then mark `indices` long."""
    keys(data).append(of_distance(key(data, adding), "half", "again"))
    for index in indices:
        key(data, index)["long"] = True


LONG_EXPLAINED: list[tuple[str, Change, list[str]]] = [
    (
        "a long mark of null",
        lambda data: key(data, 1).update(long=None),
        ["key_sessions.templates[1].long: is empty"],
    ),
    (
        "a long mark on a fill template",
        lambda data: data["fill_sessions"]["templates"][0].update(long=True),
        ["fill_sessions.templates[0].long: is not a field here"],
    ),
    (
        "a swim marked long",
        lambda data: key(data, 3).update(long=True),
        [f"key_sessions.templates[3].long: {SWIM_NEVER_LONG}"],
    ),
    (
        "two rides marked long with no distance",
        lambda data: (key(data, 0).update(long=True), key(data, 1).update(long=True)),
        [f"key_sessions.templates[1].long: {long_twice('bike')}"],
    ),
    (
        "two runs marked long of the half",
        lambda data: marked(data, 5, 6, adding=2),
        [f"key_sessions.templates[6].long: {long_twice('run')}"],
    ),
    (
        # Each group reports its own second mark.
        "two long rides in each group",
        lambda data: marked(data, 0, 1, 4, 6, adding=0),
        [
            f"key_sessions.templates[1].long: {long_twice('bike')}",
            f"key_sessions.templates[6].long: {long_twice('bike')}",
        ],
    ),
]


@pytest.mark.parametrize(
    ("change", "lines"),
    [(change, lines) for _, change, lines in LONG_EXPLAINED],
    ids=[name for name, _, _ in LONG_EXPLAINED],
)
def test_a_long_mark_where_it_cannot_be_is_refused(
    tmp_path: Path, change: Change, lines: list[str]
) -> None:
    assert refusal(tmp_path, changed(change)) == [f"{FILE_NAME}: {line}" for line in lines]


def test_a_long_mark_in_a_file_meant_for_anything_is_checked_as_one_group(
    tmp_path: Path,
) -> None:
    data = three_sports()
    key(data, 0)["long"] = True
    key(data, 1)["long"] = True

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: key_sessions.templates[1].long: {long_twice('bike')}"
    ]


# --- double days, for each group ----------------------------------------------------------------


def with_double_days(data: dict[str, Any]) -> dict[str, Any]:
    """Two bike threshold templates and the block, on a file of the bike alone."""
    keys(data).append(second_tempo())
    data["key_sessions"]["double_days"] = {"per_week_max": 1, "hours_between_min": 6}
    return data


def a_half_ride_family(data: dict[str, Any], count: int) -> dict[str, Any]:
    """Meant for a half or a full, with `count` copies of the bike's tempo for the half."""
    data["meant_for"] = {"discipline": "triathlon", "formats": ["half", "full"]}
    keys(data).extend(of_distance(key(data, 1), "half", f"half_{n}") for n in range(count))
    return data


def test_double_days_hold_in_a_family_of_two_threshold_rides(tmp_path: Path) -> None:
    load_file(write(tmp_path, a_half_ride_family(with_double_days(document()), 2)))


def test_double_days_need_two_threshold_rides_in_the_family(tmp_path: Path) -> None:
    # The full has no family and takes the group with no distance, which holds two.
    data = a_half_ride_family(with_double_days(document()), 1)

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: key_sessions.double_days: {fewer_than_two('bike', 'half')}"
    ]


def test_double_days_need_two_threshold_rides_with_no_distance(tmp_path: Path) -> None:
    data = a_half_ride_family(with_double_days(document()), 2)
    key(data, 1)["category"] = "high"

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: key_sessions.double_days: {fewer_than_two('bike')}"
    ]


def test_double_days_are_checked_on_the_whole_list_without_a_distance(tmp_path: Path) -> None:
    # As before this step: a file with no distance has one group.
    data = with_double_days(document())
    key(data, 1)["category"] = "high"

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: key_sessions.double_days: {fewer_than_two('bike')}"
    ]


# --- no long threshold template beside double days ----------------------------------------------
#
# A double day takes threshold templates by its own rule, so one marked long could stand on
# two double days of one week (a ruling of the checker, piece 4). In `with_double_days`,
# template 0 is the bike's intervals (high), 1 the bike's tempo and 2 the second tempo
# (both moderate).


def test_a_long_threshold_ride_beside_double_days_is_refused(tmp_path: Path) -> None:
    data = with_double_days(document())
    key(data, 1)["long"] = True

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: key_sessions.templates[1].long: {LONG_BESIDE_DOUBLE_DAYS}"
    ]


def test_a_long_high_ride_beside_double_days_loads(tmp_path: Path) -> None:
    data = with_double_days(document())
    key(data, 0)["long"] = True

    templates = load_file(write(tmp_path, data)).methodology.key_sessions.templates

    assert [one.long for one in templates] == [True, None, None]


def test_a_long_threshold_ride_with_no_double_days_loads(tmp_path: Path) -> None:
    data = document()
    key(data, 1)["long"] = True

    templates = load_file(write(tmp_path, data)).methodology.key_sessions.templates

    assert [one.long for one in templates] == [None, True]


def test_a_long_threshold_ride_of_a_phase_beside_the_files_double_days_is_refused(
    tmp_path: Path,
) -> None:
    # A merged phase carries the file's block, so its own templates are held to it.
    data = with_double_days(document())
    peak = copy.deepcopy(keys(data))
    peak[2]["long"] = True
    data["phases"]["peak"] = {"weeks": 1, "key_sessions": {"templates": peak}}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.peak(merged).key_sessions.templates[2].long: "
        f"{LONG_BESIDE_DOUBLE_DAYS}"
    ]


# --- the key templates a plan takes ---------------------------------------------------------


def template(name: str, distance: str | None = None) -> KeyTemplate:
    """A made-up key ride on the trainer, named by its id, with its distance or none."""
    data: dict[str, Any] = {
        "id": name,
        "name": name,
        "description": "An invented ride.",
        "sport": "bike",
        "environment": "trainer",
        "category": "moderate",
        "steps": [{"type": "work", "duration": "20m", "target": ftp(0.8, 0.9)}],
    }
    if distance is not None:
        data["distance"] = distance
    return KeyTemplate.model_validate(data)


# General, half, general, full, half: the order a file might write them in.
MIXED = (
    template("a"),
    template("b", "half"),
    template("c"),
    template("d", "full"),
    template("e", "half"),
)


def ids(templates: tuple[KeyTemplate, ...]) -> list[str]:
    return [one.id for one in templates]


def test_a_plan_with_no_distance_takes_the_templates_with_none() -> None:
    assert ids(key_templates_for(MIXED, None)) == ["a", "c"]


def test_a_plan_with_a_distance_takes_its_family_in_order_and_no_other() -> None:
    assert ids(key_templates_for(MIXED, "half")) == ["b", "e"]
    assert ids(key_templates_for(MIXED, "full")) == ["d"]


def test_a_plan_with_a_distance_this_phase_has_none_of_takes_the_templates_with_none() -> None:
    assert ids(key_templates_for(MIXED, "olympic")) == ["a", "c"]
    assert ids(key_templates_for(MIXED, "sprint")) == ["a", "c"]


def test_a_list_with_no_distance_is_taken_whole_by_every_plan() -> None:
    general = (template("a"), template("b"), template("c"))

    for distance in (None, "sprint", "olympic", "half", "full"):
        assert key_templates_for(general, distance) == general


def test_an_empty_list_gives_nothing() -> None:
    assert key_templates_for((), "half") == ()
    assert key_templates_for((), None) == ()


# --- a phase ----------------------------------------------------------------------------------


def test_a_merged_phase_carries_the_bases_distances_and_marks(tmp_path: Path) -> None:
    data = half_and_full()
    key(data, 1)["long"] = True

    loaded = load_file(write(tmp_path, data))

    base = loaded.phase("base")
    assert "base" in loaded.phases
    assert base.key_sessions.templates == loaded.methodology.key_sessions.templates
    assert cross_checks(base, "base") == []


def test_a_phase_that_writes_its_templates_carries_its_own(tmp_path: Path) -> None:
    data = half_and_full()
    written = half_and_full()
    peak = [key(written, 0), of_distance(key(written, 0), "full", "full")]
    peak[1]["long"] = True
    data["phases"]["peak"] = {"weeks": 1, "key_sessions": {"templates": peak}}

    loaded = load_file(write(tmp_path, data))

    templates = loaded.phase("peak").key_sessions.templates
    assert [(one.distance, one.long) for one in templates] == [(None, None), ("full", True)]
    assert ids(key_templates_for(templates, "full")) == ["bike_made_up_intervals_full"]
    assert ids(key_templates_for(templates, "half")) == ["bike_made_up_intervals"]


def test_a_phase_that_writes_its_templates_is_held_to_the_groups_checks(tmp_path: Path) -> None:
    data = half_and_full()
    written = half_and_full()
    peak = [key(written, 4), key(written, 0), key(written, 1)]
    peak[1]["long"] = True
    peak[2]["long"] = True
    data["phases"]["peak"] = {"weeks": 1, "key_sessions": {"templates": peak}}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.peak(merged).key_sessions.templates[2].long: {long_twice('bike')}"
    ]


def test_a_phase_whose_templates_all_carry_a_distance_is_refused(tmp_path: Path) -> None:
    data = half_and_full()
    written = half_and_full()
    data["phases"]["peak"] = {"weeks": 1, "key_sessions": {"templates": [key(written, 4)]}}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.peak(merged).key_sessions.templates: {NONE_WITHOUT_A_DISTANCE}"
    ]


# --- whether a file reads a distance ------------------------------------------------------------


def test_a_file_with_a_family_reads_a_distance(tmp_path: Path) -> None:
    assert load_file(write(tmp_path, half_and_full())).reads_a_distance() is True


def test_a_file_with_no_distance_reads_none(tmp_path: Path) -> None:
    assert load_file(write(tmp_path, three_sports())).reads_a_distance() is False


def test_a_distance_in_one_phase_alone_is_read(tmp_path: Path) -> None:
    data = three_sports()
    data["meant_for"] = {"discipline": "triathlon", "formats": ["full"]}
    written = three_sports()
    peak = [key(written, 0), of_distance(key(written, 0), "full", "full")]
    data["phases"]["peak"] = {"weeks": 1, "key_sessions": {"templates": peak}}

    loaded = load_file(write(tmp_path, data))

    assert all(one.distance is None for one in loaded.methodology.key_sessions.templates)
    assert loaded.reads_a_distance() is True


# --- the shipped files ----------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["polarized_80_20.yaml", "pyramidal.yaml", "norwegian.yaml"])
def test_the_shipped_files_say_no_meant_for_no_distance_and_no_long_mark(name: str) -> None:
    loaded = load_file(INSTALLED_DIR / name)

    for methodology in (loaded.methodology, *loaded.phases.values()):
        assert methodology.meant_for is None
        assert all(one.distance is None for one in methodology.key_sessions.templates)
        assert all(one.long is None for one in methodology.key_sessions.templates)
    assert loaded.reads_a_distance() is False
