"""What a methodology file must hold, field by field (spec 9.2).

Each refusal changes one thing in a valid made-up file and expects one line,
naming the file and the path to the field. Where the reason is ours, the whole
line is checked; where it is Pydantic's wording, the file and the path are.
"""

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.methodology.duration import NOT_A_DURATION, NOT_LONGER_THAN_ZERO, WRITTEN_WITH_UNITS
from app.methodology.errors import MethodologyError
from app.methodology.loader import load_file
from app.methodology.primitives import (
    KeyBikePowerSessionsOnTrainer,
    Ladder,
    MaxFitnessRampPerWeek,
    MaxHardDaysInRow,
    MaxSessionsPerDay,
    MinHoursBetweenKeySessions,
    RecoveryWeekEvery,
    StepCycle,
)
from tests.methodology.documents import FILE_NAME, document, ftp, lthr, refusal, write

Change = Callable[[dict[str, Any]], object]


def key(data: dict[str, Any], index: int = 0) -> dict[str, Any]:
    template: dict[str, Any] = data["key_sessions"]["templates"][index]
    return template


def fill(data: dict[str, Any], index: int = 0) -> dict[str, Any]:
    template: dict[str, Any] = data["fill_sessions"]["templates"][index]
    return template


def zones(data: dict[str, Any]) -> dict[str, Any]:
    found: dict[str, Any] = data["intensity_distribution"]["zones"]
    return found


def weekly(data: dict[str, Any]) -> dict[str, Any]:
    found: dict[str, Any] = data["progression"]["weekly_load"]
    return found


def a_taper(factors: list[float], weeks: int | None = None) -> dict[str, Any]:
    return {
        "strategy": "taper",
        "params": {
            "weeks": len(factors) if weeks is None else weeks,
            "volume_factors": factors,
            "keep_intensity": True,
        },
    }


def changed(change: Change) -> dict[str, Any]:
    data = document()
    change(data)
    return data


# --- the usual case ---------------------------------------------------------------------


def test_a_complete_file_loads(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, document()))

    methodology = loaded.methodology
    assert loaded.file_name == FILE_NAME
    assert methodology.id == "made_up"
    assert methodology.version == 1
    assert methodology.sports == ("bike",)
    assert [source.year for source in methodology.sources] == [2001, None]
    assert methodology.intensity_distribution.zones.low.target == 0.7
    assert methodology.intensity_distribution.short_week.under == 3 * 3600
    assert methodology.intensity_distribution.short_week.tolerance == 20 * 60
    assert methodology.key_sessions.per_sport_max == {"bike": 2}
    assert [template.id for template in methodology.key_sessions.templates] == [
        "bike_made_up_intervals",
        "bike_made_up_tempo",
    ]
    assert methodology.fill_sessions.templates[0].duration.min == 45 * 60
    assert methodology.fill_sessions.templates[0].duration.max == 90 * 60
    assert methodology.fill_sessions.long_session["bike"].max_share_of_week == 0.4
    weekly_load = methodology.progression.weekly_load
    assert isinstance(weekly_load, StepCycle)
    assert weekly_load.params.build_weeks == 2
    assert [type(constraint) for constraint in methodology.constraints] == [
        MaxHardDaysInRow,
        MinHoursBetweenKeySessions,
        MaxFitnessRampPerWeek,
        MaxSessionsPerDay,
        KeyBikePowerSessionsOnTrainer,
        RecoveryWeekEvery,
    ]
    assert isinstance(methodology.key_sessions.templates[0].progression, Ladder)
    assert methodology.key_sessions.templates[1].progression is None


def test_a_constraint_is_found_by_its_kind(tmp_path: Path) -> None:
    methodology = load_file(write(tmp_path, document())).methodology

    assert methodology.constraint(RecoveryWeekEvery) == RecoveryWeekEvery(
        rule="recovery_week_every", value=3
    )
    data = document()
    data["constraints"] = []
    bare = load_file(write(tmp_path, data)).methodology
    assert bare.constraint(RecoveryWeekEvery) is None


def test_durations_in_steps_are_seconds_and_level_references_stay_names(tmp_path: Path) -> None:
    template = load_file(write(tmp_path, document())).methodology.key_sessions.templates[0]

    warmup, repeat, _ = template.steps
    assert warmup.type == "warmup"
    assert warmup.duration == 600
    assert repeat.type == "repeat"
    assert repeat.count.level == "reps"  # type: ignore[union-attr]  # checked by the line above
    assert repeat.steps[0].duration.level == "work"  # type: ignore[union-attr]  # same


def test_a_level_gives_its_counts_and_its_durations_in_seconds(tmp_path: Path) -> None:
    template = load_file(write(tmp_path, document())).methodology.key_sessions.templates[0]

    assert template.level_values(0) == {"reps": 3, "work": 180}
    assert template.level_values(1) == {"reps": 4, "work": 210}


def test_an_outdoor_target_holds_its_power_equivalent(tmp_path: Path) -> None:
    target = load_file(write(tmp_path, document())).methodology.fill_sessions.templates[1].target

    assert target.anchor == "lthr"
    assert target.range == (0.7, 0.8)
    assert target.power_equivalent == (0.55, 0.7)


def test_the_hash_is_the_sha256_of_the_bytes_read(tmp_path: Path) -> None:
    path = write(tmp_path, document())

    assert load_file(path).sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_hash_changes_with_any_byte(tmp_path: Path) -> None:
    path = write(tmp_path, document())
    before = load_file(path).sha256
    path.write_bytes(path.read_bytes() + b"# a comment\n")

    assert load_file(path).sha256 != before


def test_the_model_is_frozen(tmp_path: Path) -> None:
    methodology = load_file(write(tmp_path, document())).methodology

    with pytest.raises(ValueError, match="frozen"):
        methodology.name = "Another"  # type: ignore[misc]  # the assignment is what is tested


# --- refusals whose reason is ours ------------------------------------------------------

EXPLAINED: list[tuple[str, Change, str]] = [
    (
        "an id that is not lower case",
        lambda data: data.update(id="Made-Up"),
        "id: an id is lower-case letters, digits and _, starting with a letter",
    ),
    (
        "the reserved id",
        lambda data: data.update(id="chosen"),
        "id: chosen is reserved by a route and cannot be an id",
    ),
    ("an empty name", lambda data: data.update(name="  "), "name: is empty"),
    ("a missing summary", lambda data: data.pop("summary"), "summary: is required"),
    ("no sport", lambda data: data.update(sports=[]), "sports: is empty"),
    (
        "a sport named twice",
        lambda data: data.update(sports=["bike", "bike"]),
        "sports: a sport is named twice",
    ),
    ("no source", lambda data: data.update(sources=[]), "sources: is empty"),
    (
        "a source that says what it backs in no words",
        lambda data: data["sources"][1].update(supports=""),
        "sources[1].supports: is empty",
    ),
    (
        "a source's address that is not http",
        lambda data: data["sources"][0].update(url="ftp://example.org/invented"),
        "sources[0].url: an address starts with http:// or https://",
    ),
    (
        "a field a source does not have",
        lambda data: data["sources"][0].update(publisher="Nobody"),
        "sources[0].publisher: is not a field here",
    ),
    (
        "a field the file does not have",
        lambda data: data.update(coach="Nobody"),
        "coach: is not a field here",
    ),
    (
        "a zone whose least share is above its target",
        lambda data: zones(data)["low"].update(min=0.75),
        "intensity_distribution.zones.low: a zone's shares are min <= target <= max",
    ),
    (
        "a zone whose target is above its most share",
        lambda data: zones(data)["high"].update(max=0.08),
        "intensity_distribution.zones.high: a zone's shares are min <= target <= max",
    ),
    (
        "targets that sum to more than 1",
        lambda data: zones(data)["high"].update(target=0.15),
        "intensity_distribution.zones: the targets sum to 1.05, not 1",
    ),
    (
        "a short week given as a bare number",
        lambda data: data["intensity_distribution"]["short_week"].update(under=180),
        f"intensity_distribution.short_week.under: {WRITTEN_WITH_UNITS}",
    ),
    (
        "a duration of zero",
        lambda data: data["intensity_distribution"]["short_week"].update(tolerance="0m"),
        f"intensity_distribution.short_week.tolerance: {NOT_LONGER_THAN_ZERO}",
    ),
    (
        "a duration that is not one",
        lambda data: data["intensity_distribution"]["short_week"].update(tolerance="20 m"),
        f"intensity_distribution.short_week.tolerance: {NOT_A_DURATION}",
    ),
    (
        "a missing short week",
        lambda data: data["intensity_distribution"].pop("short_week"),
        "intensity_distribution.short_week: is required",
    ),
    (
        "more key sessions at least than at most",
        lambda data: data["key_sessions"]["per_week"].update(min=3, max=2),
        "key_sessions.per_week: min is more than max",
    ),
    (
        "a weekly most that the sports cannot reach",
        lambda data: data["key_sessions"].update(per_week={"min": 1, "max": 3}),
        "key_sessions: per_week.max is 3, and per_sport_max adds up to 2",
    ),
    (
        "no key template",
        lambda data: data["key_sessions"].update(templates=[]),
        "key_sessions.templates: is empty",
    ),
    (
        "a template with no description",
        lambda data: key(data).pop("description"),
        "key_sessions.templates[0].description: is required",
    ),
    (
        "a template with no steps",
        lambda data: key(data, 1).update(steps=[]),
        "key_sessions.templates[1].steps: is empty",
    ),
    (
        "a step of no known type",
        lambda data: key(data, 1)["steps"][1].update(type="sprint"),
        "key_sessions.templates[1].steps[1]: "
        "a step's type is warmup, work, recovery, cooldown or repeat",
    ),
    (
        "a step's duration as a bare number",
        lambda data: key(data, 1)["steps"][1].update(duration=20),
        f"key_sessions.templates[1].steps[1].duration: {WRITTEN_WITH_UNITS}",
    ),
    (
        "a step's duration as a fraction of an hour",
        lambda data: key(data, 1)["steps"][1].update(duration="0.5h"),
        f"key_sessions.templates[1].steps[1].duration: {NOT_A_DURATION}",
    ),
    (
        "a repeat inside a repeat",
        lambda data: key(data)["steps"][1]["steps"].append(
            {"type": "repeat", "count": 2, "steps": [key(data)["steps"][0]]}
        ),
        "key_sessions.templates[0].steps[1].steps[2]: a repeat cannot hold another repeat",
    ),
    (
        "a repeat with nothing in it",
        lambda data: key(data)["steps"][1].update(steps=[]),
        "key_sessions.templates[0].steps[1].steps: is empty",
    ),
    (
        "a level reference with a field it does not have",
        lambda data: key(data)["steps"][1].update(count={"level": "reps", "of": "work"}),
        "key_sessions.templates[0].steps[1].count.of: is not a field here",
    ),
    (
        "a target against no known anchor",
        lambda data: key(data, 1)["steps"][1].update(target={"anchor": "hr", "range": [1, 2]}),
        "key_sessions.templates[1].steps[1].target: "
        "a target's anchor is ftp, lthr, threshold_pace or css",
    ),
    (
        "a target whose range runs downwards",
        lambda data: key(data, 1)["steps"][1].update(target=ftp(0.9, 0.8)),
        "key_sessions.templates[1].steps[1].target.range: the low end is above the high end",
    ),
    (
        "an lthr target with no power equivalent",
        lambda data: fill(data, 1).update(target={"anchor": "lthr", "range": [0.7, 0.8]}),
        "fill_sessions.templates[1].target.power_equivalent: is required",
    ),
    (
        "an lthr target whose power equivalent runs downwards",
        lambda data: fill(data, 1).update(target=lthr(0.7, 0.8, 0.7, 0.55)),
        "fill_sessions.templates[1].target.power_equivalent: the low end is above the high end",
    ),
    (
        "an ftp target with a power equivalent",
        lambda data: fill(data).update(target={**ftp(0.5, 0.7), "power_equivalent": [0.5, 0.7]}),
        "fill_sessions.templates[0].target.power_equivalent: is not a field here",
    ),
    (
        "a fill duration whose least is above its most",
        lambda data: fill(data).update(duration={"min": "2h", "max": "1h"}),
        "fill_sessions.templates[0].duration: min is longer than max",
    ),
    (
        "no fill template",
        lambda data: data["fill_sessions"].update(templates=[]),
        "fill_sessions.templates: is empty",
    ),
    ("a missing progression", lambda data: data.pop("progression"), "progression: is required"),
    (
        "a progression with no weekly load",
        lambda data: data.update(progression={}),
        "progression.weekly_load: is required",
    ),
    (
        "a progression of something other than the weekly load",
        lambda data: data["progression"].update(monthly_load=weekly(data)),
        "progression.monthly_load: is not a field here",
    ),
    (
        "a load progression not built",
        lambda data: weekly(data).update(strategy="linear", params={"increase": 0.05}),
        "progression.weekly_load: a load progression's strategy is step_cycle or taper",
    ),
    (
        "a load progression with no strategy",
        lambda data: weekly(data).pop("strategy"),
        "progression.weekly_load: a load progression's strategy is step_cycle or taper",
    ),
    (
        "a step cycle's parameter it does not have",
        lambda data: weekly(data)["params"].update(weeks=2),
        "progression.weekly_load.params.weeks: is not a field here",
    ),
    (
        "a step cycle with no recovery factor",
        lambda data: weekly(data)["params"].pop("recovery_factor"),
        "progression.weekly_load.params.recovery_factor: is required",
    ),
    (
        "a taper whose factors do not fall",
        lambda data: data["progression"].update(weekly_load=a_taper([0.6, 0.7])),
        "progression.weekly_load.params.volume_factors: "
        "each factor is below the one before (B-TAPER)",
    ),
    (
        "a taper with a factor for each week but one",
        lambda data: data["progression"].update(weekly_load=a_taper([0.6], weeks=2)),
        "progression.weekly_load.params.volume_factors: there are 1 factors for 2 weeks",
    ),
    (
        "a missing list of constraints",
        lambda data: data.pop("constraints"),
        "constraints: is required",
    ),
    (
        "a constraint not built",
        lambda data: data["constraints"].append({"rule": "long_run_not_after_long_ride"}),
        "constraints[6]: a constraint's rule is max_hard_days_in_row, "
        "min_hours_between_key_sessions, max_fitness_ramp_per_week, max_sessions_per_day, "
        "key_bike_power_sessions_on_trainer or recovery_week_every",
    ),
    (
        "a value on a constraint that takes none",
        lambda data: data["constraints"][4].update(value=1),
        "constraints[4].value: is not a field here",
    ),
    (
        "a constraint with no value",
        lambda data: data["constraints"][0].pop("value"),
        "constraints[0].value: is required",
    ),
    (
        "a template progression not built",
        lambda data: key(data).update(
            progression={"strategy": "extend_duration", "params": {"step": "5m"}}
        ),
        "key_sessions.templates[0].progression: a template progression's strategy is ladder",
    ),
    (
        "a ladder's parameter it does not have",
        lambda data: key(data)["progression"]["params"].update(cap=5),
        "key_sessions.templates[0].progression.params.cap: is not a field here",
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


# --- refusals in Pydantic's words: the file and the path are checked ---------------------

WORDED: list[tuple[str, Change, str]] = [
    ("schema version 2", lambda data: data.update(schema_version=2), "schema_version"),
    ("version 0", lambda data: data.update(version=0), "version"),
    ("a version as text", lambda data: data.update(version="1"), "version"),
    ("a sport no file can have", lambda data: data.update(sports=["rowing"]), "sports[0]"),
    ("a year as text", lambda data: data["sources"][0].update(year="2001"), "sources[0].year"),
    (
        "a basis not built yet",
        lambda data: data["intensity_distribution"].update(basis="session_count"),
        "intensity_distribution.basis",
    ),
    (
        "a share above 1",
        lambda data: zones(data)["low"].update(max=1.2),
        "intensity_distribution.zones.low.max",
    ),
    (
        "a share as text",
        lambda data: zones(data)["low"].update(min="0.6"),
        "intensity_distribution.zones.low.min",
    ),
    (
        "a negative least of key sessions",
        lambda data: data["key_sessions"]["per_week"].update(min=-1),
        "key_sessions.per_week.min",
    ),
    (
        "a negative most for a sport",
        lambda data: data["key_sessions"].update(per_sport_max={"bike": -1}),
        "key_sessions.per_sport_max.bike",
    ),
    (
        "a most for a sport no file can have",
        lambda data: data["key_sessions"].update(per_sport_max={"bike": 2, "rowing": 1}),
        "key_sessions.per_sport_max.rowing",
    ),
    (
        "an environment no sport has",
        lambda data: key(data).update(environment="any"),
        "key_sessions.templates[0].environment",
    ),
    (
        "a category that is not a zone",
        lambda data: key(data).update(category="hard"),
        "key_sessions.templates[0].category",
    ),
    (
        "a count of zero",
        lambda data: key(data)["steps"][1].update(count=0),
        "key_sessions.templates[0].steps[1].count",
    ),
    (
        "a count as true",
        lambda data: key(data)["steps"][1].update(count=True),
        "key_sessions.templates[0].steps[1].count",
    ),
    (
        "a range with a zero at its low end",
        lambda data: key(data, 1)["steps"][1].update(target=ftp(0, 0.8)),
        "key_sessions.templates[1].steps[1].target.range[0]",
    ),
    (
        "a range of three numbers",
        lambda data: key(data, 1)["steps"][1].update(
            target={"anchor": "ftp", "range": [0.7, 0.8, 0.9]}
        ),
        "key_sessions.templates[1].steps[1].target.range",
    ),
    (
        "a fill template that is not low",
        lambda data: fill(data).update(category="high"),
        "fill_sessions.templates[0].category",
    ),
    (
        "a long session share of zero",
        lambda data: data["fill_sessions"]["long_session"]["bike"].update(max_share_of_week=0),
        "fill_sessions.long_session.bike.max_share_of_week",
    ),
    (
        "a step cycle that does not grow",
        lambda data: weekly(data)["params"].update(increase=0),
        "progression.weekly_load.params.increase",
    ),
    (
        "a step cycle of no build week",
        lambda data: weekly(data)["params"].update(build_weeks=0),
        "progression.weekly_load.params.build_weeks",
    ),
    (
        "a taper factor of 1",
        lambda data: data["progression"].update(weekly_load=a_taper([1.0, 0.5])),
        "progression.weekly_load.params.volume_factors[0]",
    ),
    (
        "three sessions on a day",
        lambda data: data["constraints"][3].update(value=3),
        "constraints[3].value",
    ),
    (
        "a recovery week every week",
        lambda data: data["constraints"][5].update(value=1),
        "constraints[5].value",
    ),
    (
        "a ramp given as text",
        lambda data: data["constraints"][2].update(value="4"),
        "constraints[2].value",
    ),
    (
        "a ladder that advances after no session",
        lambda data: key(data)["progression"]["params"].update(advance_after=0),
        "key_sessions.templates[0].progression.params.advance_after",
    ),
    (
        "a long session share above 1",
        lambda data: data["fill_sessions"]["long_session"]["bike"].update(max_share_of_week=1.2),
        "fill_sessions.long_session.bike.max_share_of_week",
    ),
]


@pytest.mark.parametrize(
    ("change", "path"),
    [(change, path) for _, change, path in WORDED],
    ids=[name for name, _, _ in WORDED],
)
def test_a_refusal_in_pydantics_words_names_the_file_and_the_path(
    tmp_path: Path, change: Change, path: str
) -> None:
    [line] = refusal(tmp_path, changed(change))

    assert line.startswith(f"{FILE_NAME}: {path}: ")


def test_every_problem_is_listed_one_per_line(tmp_path: Path) -> None:
    data = document()
    data.pop("summary")
    data["version"] = 0
    key(data, 1)["steps"][0].update(duration=10)

    lines = refusal(tmp_path, data)

    assert len(lines) == 3
    assert f"{FILE_NAME}: summary: is required" in lines
    assert (
        f"{FILE_NAME}: key_sessions.templates[1].steps[0].duration: {WRITTEN_WITH_UNITS}" in lines
    )
    assert any(line.startswith(f"{FILE_NAME}: version: ") for line in lines)


def test_yaml_reading_1_30_as_a_number_is_refused_as_a_bare_number(tmp_path: Path) -> None:
    path = write(tmp_path, document())
    text = path.read_text(encoding="utf-8").replace("under: 3h", "under: 1:30")
    path.write_text(text, encoding="utf-8")

    with pytest.raises(MethodologyError) as refused:
        load_file(path)

    assert str(refused.value) == (
        f"{FILE_NAME}: intensity_distribution.short_week.under: {WRITTEN_WITH_UNITS}"
    )
