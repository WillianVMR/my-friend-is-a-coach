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
    # Its fields left out stay out: a file writes no null in their place.
    both = KeyTemplate.model_validate(
        {
            **OUTDOOR_KEY.model_dump(mode="json", exclude_none=True),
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


# --- a run and a swim ---------------------------------------------------------------------------

# A threshold pace of 270 s/km and a CSS of 100 s/100 m, made up, with the bike's too.
RUN_AND_SWIM = Snapshot(ftp=FTP, lthr=LTHR, threshold_pace=270.0, css=100.0)
NO_PACE = Snapshot(ftp=FTP, lthr=LTHR, css=100.0)
NO_CSS = Snapshot(ftp=FTP, lthr=LTHR, threshold_pace=270.0)


def test_a_run_key_session_at_its_first_level(three: LoadedMethodology) -> None:
    planned = key(key_template(three, "run_made_up_repeats"), 0, RUN_AND_SWIM)
    warmup, repeated, cooldown = planned.steps
    work, recovery = a_repeat(repeated).steps

    assert (planned.sport, planned.environment, planned.category) == ("run", "outdoor", "high")
    assert (planned.key, planned.reason, planned.level) == (True, "key", 0)
    # 15 min, 4 x (3 min + 2 min), 10 min: the repeat stays a repeat of 4.
    assert a_repeat(repeated).count == 4
    assert [plain(warmup).seconds, work.seconds, recovery.seconds, plain(cooldown).seconds] == [
        900,
        180,
        120,
        600,
    ]
    # 900 + 4 x 300 + 600 = 2,700 s.
    assert planned.seconds == 2_700
    # Paces in s/km, the faster end first, threshold pace / fraction:
    # warm-up and cool-down (0.7, 0.8): 270 / 0.8 = 337.5, up to 338; 270 / 0.7 = 385.71, to 386.
    # work (1.0, 1.05): 270 / 1.05 = 257.14, to 257; 270 / 1.0 = 270.
    # recovery (0.6, 0.7): 270 / 0.7 = 385.71, to 386; 270 / 0.6 = 450.
    assert (plain(warmup).anchor, plain(warmup).range, plain(warmup).resolved) == (
        "threshold_pace",
        (0.7, 0.8),
        (338, 386),
    )
    assert (work.range, work.resolved) == ((1.0, 1.05), (257, 270))
    assert (recovery.range, recovery.resolved) == ((0.6, 0.7), (386, 450))
    assert plain(cooldown).resolved == (338, 386)
    assert all(
        one.power_equivalent is None and one.metres is None for one in flat_steps(planned.steps)
    )
    # Seconds x middle: 900 x 0.75 + 4 x 180 x 1.025 + 4 x 120 x 0.65 + 600 x 0.75
    # = 675 + 738 + 312 + 450 = 2,175; mean = 2,175 / 2,700 = 29 / 36 = 0.80555...
    # Load = 2,700 / 3,600 x (29 / 36)^2 x 100 = 0.75 x 841 / 1,296 x 100
    #      = 21,025 / 432 = 48.6689814...
    assert planned.load == pytest.approx(21_025 / 432, rel=TOLERANCE)


def test_a_run_key_session_at_its_second_level(three: LoadedMethodology) -> None:
    planned = key(key_template(three, "run_made_up_repeats"), 1, RUN_AND_SWIM)

    # Level 1: reps 5. 900 + 5 x 300 + 600 = 3,000 s.
    assert a_repeat(planned.steps[1]).count == 5
    assert planned.seconds == 3_000
    # Seconds x middle: 675 + 5 x 184.5 + 5 x 78 + 450 = 675 + 922.5 + 390 + 450 = 2,437.5;
    # mean = 2,437.5 / 3,000 = 0.8125 = 13 / 16.
    # Load = 3,000 / 3,600 x 169 / 256 x 100 = 5/6 x 66.015625 = 55.0130208...
    assert planned.load == pytest.approx(5 / 6 * 169 / 256 * 100, rel=TOLERANCE)


def test_a_swim_key_session_of_steps_by_distance_and_by_time(three: LoadedMethodology) -> None:
    planned = key(key_template(three, "swim_made_up_sets"), None, RUN_AND_SWIM)
    warmup, repeated, cooldown = planned.steps
    work, recovery = a_repeat(repeated).steps

    assert (planned.sport, planned.environment, planned.category) == ("swim", "pool", "moderate")
    assert (planned.level, a_repeat(repeated).count) == (None, 4)
    # By distance: 400 m at CSS + (6, 10), middle 8: 400 x 108 / 100 = 432 s;
    # 200 m at CSS + (-2, 2), middle 0: 200 x 100 / 100 = 200 s.
    assert (plain(warmup).metres, plain(warmup).seconds) == (400, 432)
    assert (work.metres, work.seconds) == (200, 200)
    # By time: 30 s and 5 min = 300 s, no metres.
    assert (recovery.metres, recovery.seconds) == (None, 30)
    assert (plain(cooldown).metres, plain(cooldown).seconds) == (None, 300)
    # 432 + 4 x (200 + 30) + 300 = 1,652 s.
    assert planned.seconds == 1_652
    # Paces in s/100 m, CSS + each offset: 106-110, 98-102, 110-115, 108-112.
    assert (plain(warmup).anchor, plain(warmup).range, plain(warmup).resolved) == (
        "css",
        (6, 10),
        (106, 110),
    )
    assert (work.range, work.resolved) == ((-2, 2), (98, 102))
    assert (recovery.range, recovery.resolved) == ((10, 15), (110, 115))
    assert (plain(cooldown).range, plain(cooldown).resolved) == ((8, 12), (108, 112))
    # Metres: 400 + 4 x 200 + 4 x (100 x 30 / 112.5) + 100 x 300 / 110
    #       = 1,200 + 320 / 3 + 3,000 / 11 = 52,120 / 33 = 1,579.3939... in 1,652 s.
    # Ratio = 52,120 / 33 / 1,652 x 100 / 100 = 0.9560496...; cubed 0.8738588...
    # Load = 1,652 / 3,600 x 0.8738588... x 100 = 40.1004101...
    expected = 1_652 / 3_600 * (52_120 / 33 / 1_652) ** 3 * 100
    assert planned.load == pytest.approx(expected, rel=TOLERANCE)
    assert expected == pytest.approx(40.1004101, rel=1e-8)


def test_a_run_fill_session(three: LoadedMethodology) -> None:
    planned = fill(fill_template(three, "run_made_up_easy"), 1_800, RUN_AND_SWIM)
    (step,) = planned.steps

    # 270 / 0.75 = 360; 270 / 0.65 = 415.38, to 415.
    assert step == PlannedStep(
        kind="work",
        seconds=1_800,
        anchor="threshold_pace",
        range=(0.65, 0.75),
        power_equivalent=None,
        resolved=(360, 415),
    )
    assert (planned.sport, planned.environment, planned.reason) == ("run", "treadmill", "fill")
    # Half an hour at the middle 0.70: 0.5 x 0.49 x 100 = 24.5.
    assert planned.load == pytest.approx(24.5, rel=TOLERANCE)


def test_a_swim_fill_session(three: LoadedMethodology) -> None:
    planned = fill(fill_template(three, "swim_made_up_easy"), 1_800, RUN_AND_SWIM, long=True)
    (step,) = planned.steps

    # 100 + 5 = 105; 100 + 10 = 110. By time, so no metres.
    assert step == PlannedStep(
        kind="work",
        seconds=1_800,
        anchor="css",
        range=(5, 10),
        power_equivalent=None,
        resolved=(105, 110),
    )
    assert (planned.sport, planned.environment, planned.reason) == ("swim", "open_water", "long")
    # Pace 100 + 7.5 = 107.5: ratio = 100 / 107.5 = 40 / 43; cubed 64,000 / 79,507.
    # Load = 0.5 x 64,000 / 79,507 x 100 = 3,200,000 / 79,507 = 40.2480284...
    assert planned.load == pytest.approx(3_200_000 / 79_507, rel=TOLERANCE)


# Made up: a swim whose target leaves no pace above zero against a CSS of 50,
# (-60, -50), middle -55; and one of a single metre, which at a CSS of 0.5
# takes 1 x 0.5 / 100 = 0.005 s, to 0.
TOO_FAST_KEY = KeyTemplate.model_validate(
    {
        "id": "swim_made_up_too_fast",
        "name": "Made-up swim too fast",
        "description": "An invented swim faster than any pace.",
        "sport": "swim",
        "environment": "pool",
        "category": "high",
        "steps": [
            {"type": "work", "duration": "1m", "target": {"anchor": "css", "range": [-60, -50]}}
        ],
    }
)
TOO_FAST_FILL = FillTemplate.model_validate(
    {
        "id": "swim_made_up_too_fast_easy",
        "name": "Made-up easy swim too fast",
        "description": "An invented easy swim faster than any pace.",
        "sport": "swim",
        "environment": "pool",
        "category": "low",
        "duration": {"min": "20m", "max": "45m"},
        "target": {"anchor": "css", "range": [-60, -50]},
    }
)
ONE_METRE = KeyTemplate.model_validate(
    {
        "id": "swim_made_up_one_metre",
        "name": "Made-up swim of one metre",
        "description": "An invented swim of a single metre.",
        "sport": "swim",
        "environment": "pool",
        "category": "low",
        "steps": [{"type": "work", "distance_m": 1, "target": {"anchor": "css", "range": [0, 0]}}],
    }
)
SLOW_CSS = Snapshot(ftp=None, lthr=None, css=50.0)
TINY_CSS = Snapshot(ftp=None, lthr=None, css=0.5)


@pytest.mark.parametrize("snapshot", [NO_PACE, BOTH, NEITHER])
def test_a_run_refuses_a_snapshot_without_a_threshold_pace(
    three: LoadedMethodology, snapshot: Snapshot
) -> None:
    assert can_resolve(key_template(three, "run_made_up_repeats"), snapshot) is False
    with pytest.raises(ValueError, match="threshold_pace"):
        key(key_template(three, "run_made_up_repeats"), 0, snapshot)
    with pytest.raises(ValueError, match="threshold_pace"):
        fill(fill_template(three, "run_made_up_easy"), 1_800, snapshot)


@pytest.mark.parametrize("snapshot", [NO_CSS, BOTH, NEITHER])
def test_a_swim_refuses_a_snapshot_without_a_css(
    three: LoadedMethodology, snapshot: Snapshot
) -> None:
    assert can_resolve(key_template(three, "swim_made_up_sets"), snapshot) is False
    with pytest.raises(ValueError, match="css"):
        key(key_template(three, "swim_made_up_sets"), None, snapshot)
    with pytest.raises(ValueError, match="css"):
        fill(fill_template(three, "swim_made_up_easy"), 1_800, snapshot)


@pytest.mark.parametrize("css", [50.0, 55.0])
def test_a_swim_refuses_an_offset_that_leaves_no_pace_above_zero(css: float) -> None:
    # Middle of (-60, -50) is -55: a pace of 50 - 55 = -5, or 55 - 55 = 0, s/100 m.
    snapshot = Snapshot(ftp=None, lthr=None, css=css)

    assert can_resolve(TOO_FAST_KEY, snapshot) is False
    assert can_resolve(TOO_FAST_FILL, snapshot) is False
    with pytest.raises(ValueError, match="no pace above zero"):
        key(TOO_FAST_KEY, None, snapshot)
    with pytest.raises(ValueError, match="no pace above zero"):
        fill(TOO_FAST_FILL, 1_800, snapshot)


def test_a_swim_with_a_pace_just_above_zero_is_made() -> None:
    # CSS 56: 56 - 55 = 1 s/100 m. Resolved 56 - 60 = -4 to 56 - 50 = 6; 60 s by time.
    planned = key(TOO_FAST_KEY, None, Snapshot(ftp=None, lthr=None, css=56.0))

    assert plain(planned.steps[0]).resolved == (-4, 6)
    assert planned.seconds == 60


def test_a_swim_refuses_a_step_by_distance_that_would_last_no_second() -> None:
    assert can_resolve(ONE_METRE, TINY_CSS) is False
    with pytest.raises(ValueError, match="less than a second"):
        key(ONE_METRE, None, TINY_CSS)
    # At a CSS of 50, one metre takes 1 x 50 / 100 = 0.5 s, a half, up to 1 s.
    planned = key(ONE_METRE, None, SLOW_CSS)
    assert (plain(planned.steps[0]).metres, planned.seconds) == (1, 1)


def test_run_and_swim_sessions_raise_exactly_when_a_snapshot_cannot_resolve(
    three: LoadedMethodology,
) -> None:
    templates: list[tuple[KeyTemplate | FillTemplate, int | None]] = [
        (key_template(three, "run_made_up_repeats"), 0),
        (key_template(three, "run_made_up_repeats"), 1),
        (key_template(three, "swim_made_up_sets"), None),
        (key_template(three, "bike_made_up_intervals"), 0),
        (TOO_FAST_KEY, None),
        (ONE_METRE, None),
        (TOO_FAST_FILL, None),
        *((t, None) for t in three.methodology.fill_sessions.templates),
    ]
    snapshots = (RUN_AND_SWIM, NO_PACE, NO_CSS, BOTH, NEITHER, SLOW_CSS, TINY_CSS)
    for template, level in templates:
        for snapshot in snapshots:
            try:
                if isinstance(template, KeyTemplate):
                    key(template, level, snapshot)
                else:
                    fill(template, 1_800, snapshot)
            except ValueError:
                raised = True
            else:
                raised = False
            assert raised is not can_resolve(template, snapshot), (template.id, snapshot)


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
