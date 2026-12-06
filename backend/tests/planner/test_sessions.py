"""Sessions made from the templates of a methodology file (spec 9.2, 10.2 items 4 and 7).

Every threshold is made up: an FTP of 250 W and an LTHR of 160 bpm unless a test
says otherwise. The made-up file is `tests.methodology.documents`; the shipped
one is the Polarized file. Every expected number is worked out by hand beside it.
"""

from datetime import date, time

import pytest

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import FillTemplate, KeyTemplate
from app.planner.load import planned_load
from app.planner.model import PlannedRepeat, PlannedSession, PlannedStep, Snapshot, flat_steps
from app.planner.sessions import anchors, can_resolve, fill_session, key_session
from tests.methodology.documents import document, three_sports, write

FTP = 250.0
LTHR = 160.0
BOTH = Snapshot(ftp=FTP, lthr=LTHR)
NO_FTP = Snapshot(ftp=None, lthr=LTHR)
NO_LTHR = Snapshot(ftp=FTP, lthr=None)
NEITHER = Snapshot(ftp=None, lthr=None)

DAY = date(2026, 11, 25)
START = time(18, 0)

TOLERANCE = 1e-9  # as in test_load: the load carries the float error of a rolling sum


@pytest.fixture(scope="module")
def made_up(tmp_path_factory: pytest.TempPathFactory) -> LoadedMethodology:
    return load_file(write(tmp_path_factory.mktemp("made_up"), document()))


@pytest.fixture(scope="module")
def three(tmp_path_factory: pytest.TempPathFactory) -> LoadedMethodology:
    return load_file(write(tmp_path_factory.mktemp("three_sports"), three_sports()))


@pytest.fixture(scope="module")
def polarized() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "polarized_80_20.yaml")


def key_template(loaded: LoadedMethodology, template_id: str) -> KeyTemplate:
    (found,) = [t for t in loaded.methodology.key_sessions.templates if t.id == template_id]
    return found


def fill_template(loaded: LoadedMethodology, template_id: str) -> FillTemplate:
    (found,) = [t for t in loaded.methodology.fill_sessions.templates if t.id == template_id]
    return found


def plain(item: PlannedStep | PlannedRepeat) -> PlannedStep:
    assert isinstance(item, PlannedStep)
    return item


def a_repeat(item: PlannedStep | PlannedRepeat) -> PlannedRepeat:
    assert isinstance(item, PlannedRepeat)
    return item


def key(template: KeyTemplate, level: int | None, snapshot: Snapshot = BOTH) -> PlannedSession:
    return key_session(template, level, day=DAY, start=START, snapshot=snapshot)


def fill(
    template: FillTemplate, seconds: int, snapshot: Snapshot = BOTH, *, long: bool = False
) -> PlannedSession:
    return fill_session(template, seconds, day=DAY, start=START, snapshot=snapshot, long=long)


# A key template outdoors by heart rate, which neither file has: low, so that
# loading would accept it (spec 10.5).
OUTDOOR_KEY = KeyTemplate.model_validate(
    {
        "id": "bike_made_up_outdoor_key",
        "name": "Made-up key ride outdoors",
        "description": "An invented key ride outside, by heart rate.",
        "sport": "bike",
        "environment": "outdoor",
        "category": "low",
        "steps": [
            {
                "type": "work",
                "duration": "1h",
                "target": {"anchor": "lthr", "range": [0.7, 0.8], "power_equivalent": [0.55, 0.65]},
            }
        ],
    }
)


# --- a key session from the made-up file -----------------------------------------------------


def test_a_key_session_takes_its_levels_counts_and_durations(made_up: LoadedMethodology) -> None:
    intervals = key_template(made_up, "bike_made_up_intervals")

    first = key(intervals, 0)
    second = key(intervals, 1)

    # Level 0: reps 3, work 3m. 10 min + 3 x (3 min + 2 min) + 5 min = 30 min = 1,800 s.
    assert a_repeat(first.steps[1]).count == 3
    assert [one.seconds for one in a_repeat(first.steps[1]).steps] == [180, 120]
    assert first.seconds == 1_800
    # Level 1: reps 4, work 3m30s. 10 + 4 x (3.5 + 2) + 5 = 37 min = 2,220 s.
    assert a_repeat(second.steps[1]).count == 4
    assert [one.seconds for one in a_repeat(second.steps[1]).steps] == [210, 120]
    assert second.seconds == 2_220


def test_a_key_session_keeps_the_steps_kinds_and_resolves_each_target(
    made_up: LoadedMethodology,
) -> None:
    planned = key(key_template(made_up, "bike_made_up_intervals"), 0)
    repeated = a_repeat(planned.steps[1])

    assert len(planned.steps) == 3
    warmup, cooldown = plain(planned.steps[0]), plain(planned.steps[2])
    work, recovery = repeated.steps
    assert [warmup.kind, work.kind, recovery.kind, cooldown.kind] == [
        "warmup",
        "work",
        "recovery",
        "cooldown",
    ]
    # 250 x 0.5 = 125 and 250 x 0.6 = 150.
    assert (warmup.anchor, warmup.range, warmup.resolved) == ("ftp", (0.5, 0.6), (125, 150))
    # 250 x 1.0 = 250 and 250 x 1.1 = 275.
    assert (work.range, work.resolved) == ((1.0, 1.1), (250, 275))
    # 250 x 0.4 = 100 and 250 x 0.5 = 125.
    assert (recovery.range, recovery.resolved) == ((0.4, 0.5), (100, 125))
    assert all(one.power_equivalent is None for one in flat_steps(planned.steps))


def test_a_key_session_is_a_key_session_of_its_template(made_up: LoadedMethodology) -> None:
    planned = key(key_template(made_up, "bike_made_up_intervals"), 1)

    assert planned.key is True
    assert planned.reason == "key"
    assert planned.template_id == "bike_made_up_intervals"
    assert (planned.sport, planned.environment, planned.category) == ("bike", "trainer", "high")
    assert planned.level == 1
    assert (planned.day, planned.start, planned.snapshot) == (DAY, START, BOTH)


def test_a_key_session_without_levels_has_no_level(made_up: LoadedMethodology) -> None:
    planned = key(key_template(made_up, "bike_made_up_tempo"), None)

    # 10 min + 20 min + 5 min = 35 min = 2,100 s.
    assert planned.seconds == 2_100
    assert planned.level is None
    assert planned.category == "moderate"


def test_a_key_sessions_load_is_the_planned_load_of_its_steps(made_up: LoadedMethodology) -> None:
    # The planned load itself is worked out by hand in test_load.
    planned = key(key_template(made_up, "bike_made_up_tempo"), None)

    assert planned.load == planned_load(planned.sport, planned.steps, planned.snapshot)
    assert planned.load > 0


def test_a_key_session_at_lthr_carries_its_power_equivalent() -> None:
    planned = key(OUTDOOR_KEY, None)
    (step,) = flat_steps(planned.steps)

    # 160 x 0.7 = 112 and 160 x 0.8 = 128.
    assert (step.anchor, step.range, step.resolved) == ("lthr", (0.7, 0.8), (112, 128))
    assert step.power_equivalent == (0.55, 0.65)
    # 1 h at the middle of [0.55, 0.65], 0.60: 1 x 0.36 x 100 = 36.0.
    assert planned.load == pytest.approx(36.0, rel=TOLERANCE)


# --- what a key session refuses --------------------------------------------------------------


def test_a_template_without_levels_refuses_a_level(made_up: LoadedMethodology) -> None:
    with pytest.raises(ValueError, match="no levels"):
        key(key_template(made_up, "bike_made_up_tempo"), 0)


def test_a_template_with_levels_needs_a_level(made_up: LoadedMethodology) -> None:
    with pytest.raises(ValueError, match="needs a level"):
        key(key_template(made_up, "bike_made_up_intervals"), None)


@pytest.mark.parametrize("level", [-1, 2, True])
def test_a_template_refuses_a_level_outside_its_levels(
    made_up: LoadedMethodology, level: int
) -> None:
    # The made-up intervals have two levels, 0 and 1; True is no index.
    with pytest.raises(ValueError, match="no level"):
        key(key_template(made_up, "bike_made_up_intervals"), level)


@pytest.mark.parametrize("snapshot", [NO_FTP, NEITHER])
def test_a_key_session_by_power_refuses_a_snapshot_without_an_ftp(
    made_up: LoadedMethodology, snapshot: Snapshot
) -> None:
    with pytest.raises(ValueError, match="ftp"):
        key(key_template(made_up, "bike_made_up_tempo"), None, snapshot)


@pytest.mark.parametrize("snapshot", [NO_LTHR, NEITHER])
def test_a_key_session_by_heart_rate_refuses_a_snapshot_without_an_lthr(
    snapshot: Snapshot,
) -> None:
    with pytest.raises(ValueError, match="lthr"):
        key(OUTDOOR_KEY, None, snapshot)


def test_a_key_session_by_power_needs_no_lthr(made_up: LoadedMethodology) -> None:
    assert key(key_template(made_up, "bike_made_up_tempo"), None, NO_LTHR).snapshot == NO_LTHR


# --- a fill session --------------------------------------------------------------------------


def test_a_fill_session_is_one_work_step_at_its_templates_target(
    made_up: LoadedMethodology,
) -> None:
    planned = fill(fill_template(made_up, "bike_made_up_easy_trainer"), 3_600)
    (step,) = planned.steps

    # 250 x 0.5 = 125 and 250 x 0.7 = 175.
    assert step == PlannedStep(
        kind="work",
        seconds=3_600,
        anchor="ftp",
        range=(0.5, 0.7),
        power_equivalent=None,
        resolved=(125, 175),
    )
    assert (planned.key, planned.reason, planned.level) == (False, "fill", None)
    assert (planned.category, planned.environment) == ("low", "trainer")
    assert planned.template_id == "bike_made_up_easy_trainer"
    # 1 h at the middle of [0.5, 0.7], 0.6: 1 x 0.36 x 100 = 36.0.
    assert planned.load == pytest.approx(36.0, rel=TOLERANCE)


def test_a_long_fill_session_is_the_weeks_long_ride(made_up: LoadedMethodology) -> None:
    planned = fill(fill_template(made_up, "bike_made_up_easy_trainer"), 3_600, long=True)

    assert (planned.key, planned.reason) == (False, "long")


def test_a_fill_session_does_not_check_its_length_against_the_template(
    made_up: LoadedMethodology,
) -> None:
    # The made-up template runs 45 min to 1 h 30 min; 10 min and 4 h are the validator's.
    template = fill_template(made_up, "bike_made_up_easy_trainer")

    assert fill(template, 600).seconds == 600
    assert fill(template, 14_400).seconds == 14_400


@pytest.mark.parametrize("seconds", [0, -60])
def test_a_fill_session_refuses_no_time_as_a_step_does(
    made_up: LoadedMethodology, seconds: int
) -> None:
    with pytest.raises(ValueError, match="second"):
        fill(fill_template(made_up, "bike_made_up_easy_trainer"), seconds)


@pytest.mark.parametrize("snapshot", [NO_FTP, NEITHER])
def test_a_fill_session_by_power_refuses_a_snapshot_without_an_ftp(
    made_up: LoadedMethodology, snapshot: Snapshot
) -> None:
    with pytest.raises(ValueError, match="ftp"):
        fill(fill_template(made_up, "bike_made_up_easy_trainer"), 3_600, snapshot)


@pytest.mark.parametrize("snapshot", [NO_LTHR, NEITHER])
def test_a_fill_session_by_heart_rate_refuses_a_snapshot_without_an_lthr(
    made_up: LoadedMethodology, snapshot: Snapshot
) -> None:
    with pytest.raises(ValueError, match="lthr"):
        fill(fill_template(made_up, "bike_made_up_easy_outdoor"), 3_600, snapshot)


def test_a_fill_session_by_heart_rate_needs_no_ftp(made_up: LoadedMethodology) -> None:
    planned = fill(fill_template(made_up, "bike_made_up_easy_outdoor"), 3_600, NO_FTP)
    (step,) = planned.steps

    # 160 x 0.7 = 112 and 160 x 0.8 = 128; the power it stands for is [0.55, 0.7].
    assert (plain(step).resolved, plain(step).power_equivalent) == ((112, 128), (0.55, 0.7))


# --- the shipped file ------------------------------------------------------------------------


def test_short_intervals_at_their_first_and_last_level(polarized: LoadedMethodology) -> None:
    intervals = key_template(polarized, "bike_short_intervals")

    first = key(intervals, 0)
    last = key(intervals, 4)

    # Index 0: reps 4, work 4m, rest 3m. 20 min + 4 x (4 + 3) min + 15 min = 63 min = 3,780 s.
    assert a_repeat(first.steps[1]).count == 4
    assert [one.seconds for one in a_repeat(first.steps[1]).steps] == [240, 180]
    assert first.seconds == 3_780
    # Index 4: reps 6, work 5m, rest 2m30s. 20 + 6 x (5 + 2.5) + 15 = 80 min = 4,800 s.
    assert a_repeat(last.steps[1]).count == 6
    assert [one.seconds for one in a_repeat(last.steps[1]).steps] == [300, 150]
    assert last.seconds == 4_800


def test_the_shipped_warm_up_resolves_a_half_going_up(polarized: LoadedMethodology) -> None:
    warmup = plain(key(key_template(polarized, "bike_short_intervals"), 0).steps[0])

    # 0.56 x 250 = 140; 0.75 x 250 = 187.5, a half, up to 188.
    assert (warmup.kind, warmup.seconds, warmup.resolved) == ("warmup", 1_200, (140, 188))


def test_the_shipped_long_intervals_take_their_count_from_the_level(
    polarized: LoadedMethodology,
) -> None:
    planned = key(key_template(polarized, "bike_long_intervals"), 2)

    # Index 2: reps 5. 20 min + 5 x (8 + 2) min + 15 min = 85 min = 5,100 s.
    assert a_repeat(planned.steps[1]).count == 5
    assert planned.seconds == 5_100


def test_the_shipped_outdoor_ride_of_two_hours(polarized: LoadedMethodology) -> None:
    planned = fill(fill_template(polarized, "bike_endurance_outdoor"), 7_200)
    (step,) = planned.steps

    # 0.69 x 160 = 110.4, down to 110; 0.83 x 160 = 132.8, up to 133.
    assert plain(step).resolved == (110, 133)
    assert (plain(step).anchor, plain(step).range) == ("lthr", (0.69, 0.83))
    assert plain(step).power_equivalent == (0.56, 0.75)
    assert (planned.environment, planned.seconds) == ("outdoor", 7_200)
    # 2 h at the middle of [0.56, 0.75], 0.655: 2 x 0.655^2 x 100 = 2 x 42.9025 = 85.805.
    assert planned.load == pytest.approx(85.805, rel=TOLERANCE)


# --- whether a snapshot can resolve a template -----------------------------------------------


@pytest.mark.parametrize(
    ("snapshot", "expected"), [(BOTH, True), (NO_LTHR, True), (NO_FTP, False), (NEITHER, False)]
)
def test_a_template_by_power_needs_the_ftp(
    made_up: LoadedMethodology, snapshot: Snapshot, expected: bool
) -> None:
    assert can_resolve(key_template(made_up, "bike_made_up_intervals"), snapshot) is expected
    assert can_resolve(fill_template(made_up, "bike_made_up_easy_trainer"), snapshot) is expected


@pytest.mark.parametrize(
    ("snapshot", "expected"), [(BOTH, True), (NO_FTP, True), (NO_LTHR, False), (NEITHER, False)]
)
def test_a_template_by_heart_rate_needs_the_lthr(
    made_up: LoadedMethodology, snapshot: Snapshot, expected: bool
) -> None:
    assert can_resolve(OUTDOOR_KEY, snapshot) is expected
    assert can_resolve(fill_template(made_up, "bike_made_up_easy_outdoor"), snapshot) is expected


def test_a_template_of_both_anchors_needs_both() -> None:
    # A warm-up by power, then the hour by heart rate of the outdoor key template.
    both = KeyTemplate.model_validate(
        {
            **OUTDOOR_KEY.model_dump(mode="json"),
            "id": "bike_made_up_both",
            "steps": [
                {
                    "type": "warmup",
                    "duration": "10m",
                    "target": {"anchor": "ftp", "range": [0.5, 0.6]},
                },
                {
                    "type": "work",
                    "duration": "1h",
                    "target": {
                        "anchor": "lthr",
                        "range": [0.7, 0.8],
                        "power_equivalent": [0.55, 0.65],
                    },
                },
            ],
        }
    )

    assert can_resolve(both, BOTH) is True
    for snapshot in (NO_FTP, NO_LTHR, NEITHER):
        assert can_resolve(both, snapshot) is False
        with pytest.raises(ValueError, match="ftp" if snapshot.ftp is None else "lthr"):
            key(both, None, snapshot)

    assert anchors(both) == {"ftp", "lthr"}


def test_the_anchors_of_a_template_are_those_its_targets_use(made_up: LoadedMethodology) -> None:
    # The made-up intervals and the indoor ride are by power, the outdoor key
    # template and the outdoor ride by heart rate, every step of each.
    assert anchors(key_template(made_up, "bike_made_up_intervals")) == {"ftp"}
    assert anchors(fill_template(made_up, "bike_made_up_easy_trainer")) == {"ftp"}
    assert anchors(OUTDOOR_KEY) == {"lthr"}
    assert anchors(fill_template(made_up, "bike_made_up_easy_outdoor")) == {"lthr"}


def test_the_sessions_raise_exactly_when_a_snapshot_cannot_resolve(
    made_up: LoadedMethodology, polarized: LoadedMethodology
) -> None:
    templates: list[tuple[KeyTemplate | FillTemplate, int | None]] = [
        (key_template(made_up, "bike_made_up_intervals"), 0),
        (key_template(made_up, "bike_made_up_tempo"), None),
        (key_template(polarized, "bike_short_intervals"), 0),
        (key_template(polarized, "bike_long_intervals"), 0),
        (OUTDOOR_KEY, None),
        *((t, None) for t in made_up.methodology.fill_sessions.templates),
        *((t, None) for t in polarized.methodology.fill_sessions.templates),
    ]
    for template, level in templates:
        for snapshot in (BOTH, NO_FTP, NO_LTHR, NEITHER):
            try:
                if isinstance(template, KeyTemplate):
                    key(template, level, snapshot)
                else:
                    fill(template, 3_600, snapshot)
            except ValueError:
                raised = True
            else:
                raised = False
            assert raised is not can_resolve(template, snapshot), (template.id, snapshot)


# --- a run or a swim, which the plan's model holds no session of yet ------------------------
# Piece 2 of step 6 of stage 3 replaces what these tests hold.


@pytest.mark.parametrize("template_id", ["run_made_up_repeats", "swim_made_up_sets"])
def test_a_key_session_of_a_run_or_a_swim_is_refused(
    three: LoadedMethodology, template_id: str
) -> None:
    # With every threshold the bike has and a level the template holds.
    template = key_template(three, template_id)
    level = None if template.levels is None else 0

    with pytest.raises(ValueError, match="the plan's model holds no run or swim session yet"):
        key(template, level, BOTH)


@pytest.mark.parametrize("template_id", ["run_made_up_easy", "swim_made_up_easy"])
def test_a_fill_session_of_a_run_or_a_swim_is_refused(
    three: LoadedMethodology, template_id: str
) -> None:
    with pytest.raises(ValueError, match="the plan's model holds no run or swim session yet"):
        fill(fill_template(three, template_id), 1_800, BOTH)


def test_no_snapshot_resolves_a_run_or_a_swim(three: LoadedMethodology) -> None:
    for template in (
        key_template(three, "run_made_up_repeats"),
        key_template(three, "swim_made_up_sets"),
        fill_template(three, "run_made_up_easy"),
        fill_template(three, "swim_made_up_easy"),
    ):
        for snapshot in (BOTH, NO_FTP, NO_LTHR, NEITHER):
            assert can_resolve(template, snapshot) is False, (template.id, snapshot)


def test_the_anchors_of_a_run_and_a_swim_are_their_own(three: LoadedMethodology) -> None:
    assert anchors(key_template(three, "run_made_up_repeats")) == {"threshold_pace"}
    assert anchors(fill_template(three, "run_made_up_easy")) == {"threshold_pace"}
    assert anchors(key_template(three, "swim_made_up_sets")) == {"css"}
    assert anchors(fill_template(three, "swim_made_up_easy")) == {"css"}


def test_the_bike_templates_of_a_file_of_three_sports_still_make_sessions(
    three: LoadedMethodology,
) -> None:
    # 10 min at [0.5, 0.6] of 250 W: 125 to 150 W, as in the bike-only file.
    session = key(key_template(three, "bike_made_up_intervals"), 0)

    assert session.sport == "bike"
    assert plain(session.steps[0]).resolved == (125, 150)
