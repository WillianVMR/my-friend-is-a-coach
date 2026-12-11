"""What a methodology file must keep across its blocks (spec 9.2 and 10.5).

Each refusal changes one thing in a valid made-up file and expects the exact
line, naming the file and the field at fault.
"""

from pathlib import Path
from typing import Any

import pytest

from app.methodology.duration import NOT_A_DURATION, WRITTEN_WITH_UNITS
from app.methodology.errors import Problem
from app.methodology.loader import load_file
from app.methodology.primitives import RecoveryWeekEvery
from app.methodology.schema import Step, cross_checks
from tests.methodology.documents import FILE_NAME, document, ftp, lthr, refusal, write
from tests.methodology.test_schema import Change, a_taper, changed, fill, key, weekly

LADDER = {"strategy": "ladder", "params": {"advance_after": 2, "hold_on_miss": True}}
ON_TRAINER = "key_bike_power_sessions_on_trainer"
POWER = "a key bike session above low intensity has power targets, against ftp (" + ON_TRAINER + ")"
# Spec 14.3 and R46, written out here rather than taken from the module.
ONE_KIND = "one target kind per workout: its steps are all against one anchor (spec 14.3)"


def without(data: dict[str, Any], rule: str) -> list[dict[str, Any]]:
    """Take a rule out of the file's constraints; the constraints left."""
    data["constraints"] = [item for item in data["constraints"] if item["rule"] != rule]
    left: list[dict[str, Any]] = data["constraints"]
    return left


def outdoors(template: dict[str, Any], category: str = "low") -> dict[str, Any]:
    """Make a template an outdoor ride by heart rate."""
    template.update(environment="outdoor", category=category)
    for step in template["steps"]:
        step["target"] = lthr(0.6, 0.7, 0.5, 0.6)
    return template


def test_the_id_is_the_files_name(tmp_path: Path) -> None:
    data = document()
    data["id"] = "another_name"

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: id: is not the file's name without .yaml"]


CROSS: list[tuple[str, Change, list[str]]] = [
    (
        "a template id used twice",
        lambda data: fill(data).update(id=key(data)["id"]),
        ["fill_sessions.templates[0].id: another template has this id"],
    ),
    (
        "a step that refers to a level, with no levels",
        lambda data: (key(data).pop("levels"), key(data).pop("progression")),
        ["key_sessions.templates[0].levels: is required when a step refers to a level"],
    ),
    (
        "levels that no step refers to",
        lambda data: key(data, 1).update(levels=[{"reps": 1}, {"reps": 2}], progression=LADDER),
        ["key_sessions.templates[1].levels: no step refers to a level"],
    ),
    (
        "a progression with no levels",
        lambda data: key(data, 1).update(progression=LADDER),
        ["key_sessions.templates[1].progression: only a template with levels has a progression"],
    ),
    (
        "levels with no progression",
        lambda data: key(data).pop("progression"),
        ["key_sessions.templates[0].progression: is required with levels"],
    ),
    (
        "a single level",
        lambda data: key(data).update(levels=[{"reps": 3, "work": "3m"}]),
        ["key_sessions.templates[0].levels: a template climbs through at least two levels"],
    ),
    (
        "a level with other names than the first",
        lambda data: key(data)["levels"][1].pop("work"),
        ["key_sessions.templates[0].levels[1]: does not have the same names as levels[0]"],
    ),
    (
        "a step that refers to a level no level holds",
        lambda data: key(data)["steps"][0].update(duration={"level": "warm"}),
        ["key_sessions.templates[0].steps[0].duration: no level holds warm"],
    ),
    (
        "a name in the levels no step refers to",
        lambda data: [level.update(extra="1m") for level in key(data)["levels"]],
        ["key_sessions.templates[0].levels[0].extra: no step refers to this level"],
    ),
    (
        "a count of zero in a level",
        lambda data: key(data)["levels"][1].update(reps=0),
        ["key_sessions.templates[0].levels[1].reps: a count is a whole number of at least 1"],
    ),
    (
        "a count as text in a level",
        lambda data: key(data)["levels"][0].update(reps="4"),
        ["key_sessions.templates[0].levels[0].reps: a count is a whole number of at least 1"],
    ),
    (
        "a duration as a bare number in a level",
        lambda data: key(data)["levels"][0].update(work=3),
        [f"key_sessions.templates[0].levels[0].work: {WRITTEN_WITH_UNITS}"],
    ),
    (
        "a duration that is not one in a level",
        lambda data: key(data)["levels"][1].update(work="3 m"),
        [f"key_sessions.templates[0].levels[1].work: {NOT_A_DURATION}"],
    ),
    (
        "a level used as a count and as a duration",
        lambda data: key(data)["steps"][1]["steps"][1].update(duration={"level": "reps"}),
        [
            "key_sessions.templates[0].steps[1].steps[1].duration: "
            "the level reps is used as a count and as a duration"
        ],
    ),
    (
        "a level that holds a fraction",
        lambda data: key(data)["levels"][0].update(reps=3.5),
        ["key_sessions.templates[0].levels[0].reps: a level holds whole numbers and durations"],
    ),
    (
        "an outdoor key template that is not low",
        lambda data: (outdoors(key(data, 1), category="moderate"), without(data, ON_TRAINER)),
        ["key_sessions.templates[1].category: an outdoor ride is low intensity (spec 10.5)"],
    ),
    (
        "an outdoor key template that is not low, with power sessions on the trainer",
        lambda data: outdoors(key(data, 1), category="moderate"),
        [
            "key_sessions.templates[1].category: an outdoor ride is low intensity (spec 10.5)",
            "key_sessions.templates[1].environment: a key bike session above low intensity "
            f"is on the trainer ({ON_TRAINER})",
            f"key_sessions.templates[1].steps[0].target: {POWER}",
            f"key_sessions.templates[1].steps[1].target: {POWER}",
            f"key_sessions.templates[1].steps[2].target: {POWER}",
        ],
    ),
    (
        "a key template on the trainer by heart rate, with power sessions on the trainer",
        lambda data: key(data, 1)["steps"][1].update(target=lthr(0.8, 0.9, 0.75, 0.85)),
        [
            f"key_sessions.templates[1].steps[1].target: {POWER}",
            # Its other steps are by power: two kinds in one workout.
            f"key_sessions.templates[1]: {ONE_KIND}",
        ],
    ),
    (
        "a heart rate step inside a repeat, with power sessions on the trainer",
        lambda data: key(data)["steps"][1]["steps"][1].update(target=lthr(0.5, 0.6, 0.4, 0.5)),
        [
            f"key_sessions.templates[0].steps[1].steps[1].target: {POWER}",
            f"key_sessions.templates[0]: {ONE_KIND}",
        ],
    ),
    (
        "as many build weeks as the weeks between recoveries",
        lambda data: weekly(data)["params"].update(build_weeks=3),
        [
            "progression.weekly_load.params.build_weeks: a recovery week at least every 3 weeks "
            "leaves room for at most 2 build weeks (recovery_week_every)"
        ],
    ),
    (
        "more build weeks than the weeks between recoveries",
        lambda data: (
            weekly(data)["params"].update(build_weeks=5),
            data["constraints"][5].update(value=2),
        ),
        [
            "progression.weekly_load.params.build_weeks: a recovery week at least every 2 weeks "
            "leaves room for at most 1 build week (recovery_week_every)"
        ],
    ),
    (
        "an outdoor key template with a power target",
        lambda data: (
            outdoors(key(data, 1)),
            key(data, 1)["steps"][1].update(target=ftp(0.6, 0.7)),
        ),
        [
            "key_sessions.templates[1].steps[1].target: "
            "an outdoor ride has heart rate targets, against lthr (spec 10.5)",
            f"key_sessions.templates[1]: {ONE_KIND}",
        ],
    ),
    (
        "a power target inside a repeat of an outdoor key template",
        lambda data: (
            key(data).update(environment="outdoor", category="low"),
            [
                step.update(target=lthr(0.6, 0.7, 0.5, 0.6))
                for step in (key(data)["steps"][0], key(data)["steps"][2])
            ],
            key(data)["steps"][1]["steps"][1].update(target=lthr(0.6, 0.7, 0.5, 0.6)),
        ),
        [
            "key_sessions.templates[0].steps[1].steps[0].target: "
            "an outdoor ride has heart rate targets, against lthr (spec 10.5)",
            f"key_sessions.templates[0]: {ONE_KIND}",
        ],
    ),
    (
        "a rule named twice",
        lambda data: data["constraints"].insert(3, {"rule": "max_hard_days_in_row", "value": 1}),
        ["constraints[3].rule: another constraint names this rule"],
    ),
    (
        "a rule named three times",
        lambda data: data["constraints"].extend(
            [
                {"rule": "max_sessions_per_day", "value": 1},
                {"rule": "max_sessions_per_day", "value": 2},
            ]
        ),
        [
            "constraints[6].rule: another constraint names this rule",
            "constraints[7].rule: another constraint names this rule",
        ],
    ),
    (
        "an outdoor fill template with a power target",
        lambda data: fill(data, 1).update(target=ftp(0.5, 0.7)),
        [
            "fill_sessions.templates[1].target: "
            "an outdoor ride has heart rate targets, against lthr (spec 10.5)"
        ],
    ),
    (
        # Nothing refused this before (R46): low, on the trainer, with the rule.
        "a low key template on the trainer by power and by heart rate",
        lambda data: (
            key(data, 1).update(category="low"),
            key(data, 1)["steps"][1].update(target=lthr(0.6, 0.7, 0.5, 0.6)),
        ),
        [f"key_sessions.templates[1]: {ONE_KIND}"],
    ),
    (
        "a key template by power with a heart rate step inside a repeat, without the rule",
        lambda data: (
            key(data)["steps"][1]["steps"][1].update(target=lthr(0.5, 0.6, 0.4, 0.5)),
            without(data, ON_TRAINER),
        ),
        [f"key_sessions.templates[0]: {ONE_KIND}"],
    ),
    (
        "a template with many steps of each kind is refused once",
        lambda data: (
            key(data).update(category="low"),
            key(data)["steps"][0].update(target=lthr(0.5, 0.6, 0.4, 0.5)),
            key(data)["steps"][1]["steps"][1].update(target=lthr(0.5, 0.6, 0.4, 0.5)),
        ),
        [f"key_sessions.templates[0]: {ONE_KIND}"],
    ),
]


@pytest.mark.parametrize(
    ("change", "lines"),
    [(change, lines) for _, change, lines in CROSS],
    ids=[name for name, _, _ in CROSS],
)
def test_a_cross_check_names_the_field_at_fault(
    tmp_path: Path, change: Change, lines: list[str]
) -> None:
    assert refusal(tmp_path, changed(change)) == [f"{FILE_NAME}: {line}" for line in lines]


def test_every_problem_across_the_file_is_listed(tmp_path: Path) -> None:
    data = document()
    data["id"] = "another_name"
    key(data).pop("progression")
    fill(data, 1)["target"] = ftp(0.5, 0.7)

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: id: is not the file's name without .yaml",
        f"{FILE_NAME}: key_sessions.templates[0].progression: is required with levels",
        f"{FILE_NAME}: fill_sessions.templates[1].target: "
        "an outdoor ride has heart rate targets, against lthr (spec 10.5)",
    ]


def test_a_sport_outside_the_files_sports_is_refused_wherever_it_is_named(
    tmp_path: Path,
) -> None:
    # With the bike the only sport built, a file cannot name a sport outside
    # its list; a methodology with no sport at all, made past validation,
    # shows the check is there for when a second sport comes.
    methodology = load_file(write(tmp_path, document())).methodology

    def without() -> list[Problem]:
        return cross_checks(methodology.model_copy(update={"sports": ()}))

    assert [problem.where for problem in without()] == [
        "key_sessions.per_sport_max.bike",
        "fill_sessions.long_session.bike",
        "key_sessions.templates[0].sport",
        "key_sessions.templates[1].sport",
        "fill_sessions.templates[0].sport",
        "fill_sessions.templates[1].sport",
    ]
    assert {problem.reason for problem in without()} == {"is not a sport of this file"}


def test_a_valid_file_has_no_cross_check_problem(tmp_path: Path) -> None:
    assert cross_checks(load_file(write(tmp_path, document())).methodology) == []


def test_a_key_template_by_heart_rate_on_the_trainer_is_allowed_without_the_rule(
    tmp_path: Path,
) -> None:
    # Every step by heart rate, as a workout has one target kind (spec 14.3, R46).
    data = document()
    without(data, ON_TRAINER)
    by_heart_rate(key(data, 1), work=lthr(0.8, 0.9, 0.75, 0.85))

    assert load_file(write(tmp_path, data)).methodology.constraint(RecoveryWeekEvery) is not None


def test_a_low_key_template_by_heart_rate_on_the_trainer_is_allowed_with_the_rule(
    tmp_path: Path,
) -> None:
    data = document()
    key(data, 1)["category"] = "low"
    by_heart_rate(key(data, 1), work=lthr(0.6, 0.7, 0.5, 0.6))

    load_file(write(tmp_path, data))


def test_a_low_key_ride_outdoors_by_heart_rate_is_allowed_with_the_rule(tmp_path: Path) -> None:
    # Decision 3 of the long distance step's numbers: no rule changes. A key
    # ride above low outdoors stays refused (CROSS, above).
    data = document()
    outdoors(key(data, 1))

    tempo = load_file(write(tmp_path, data)).methodology.key_sessions.templates[1]

    assert (tempo.environment, tempo.category) == ("outdoor", "low")
    assert [step.target.anchor for step in tempo.steps if isinstance(step, Step)] == ["lthr"] * 3


def by_heart_rate(template: dict[str, Any], work: dict[str, Any]) -> None:
    """Put the tempo template's three steps against LTHR: `work` for its middle one."""
    template["steps"][0]["target"] = lthr(0.6, 0.7, 0.5, 0.6)
    template["steps"][1]["target"] = work
    template["steps"][2]["target"] = lthr(0.6, 0.7, 0.5, 0.6)


def test_many_build_weeks_are_allowed_without_a_recovery_rule(tmp_path: Path) -> None:
    data = document()
    without(data, "recovery_week_every")
    weekly(data)["params"]["build_weeks"] = 8

    load_file(write(tmp_path, data))


def test_the_files_own_load_progression_is_a_step_cycle(tmp_path: Path) -> None:
    # A taper belongs to the taper phase only; the recovery rule, which the
    # file names, adds nothing about a taper.
    data = document()
    data["progression"]["weekly_load"] = a_taper([0.7, 0.5, 0.3])

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: progression.weekly_load.strategy: "
        "outside the taper phase the load progression is a step_cycle: "
        "a taper belongs to the taper phase only"
    ]
