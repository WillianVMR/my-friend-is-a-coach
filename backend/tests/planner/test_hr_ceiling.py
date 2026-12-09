"""The heart rate ceiling in the plan (spec 9.5, the Norwegian step of stage 3).

A key template with `hr_ceiling: {below_lthr: N}` gives each work step of its
session the ceiling: N, and the LTHR of the session's sport less N in beats per
minute when the snapshot holds that LTHR. Worked out at Generate, stored with the
session and read back. Every file here is made up (`tests.planner.hr_ceilings`),
and so is every threshold; each expected value is worked out beside it.
"""

import uuid
from dataclasses import replace
from datetime import date, time
from typing import Any

import pytest

from app.methodology.loader import LoadedMethodology
from app.methodology.schema import KeyTemplate, Sport
from app.planner.load import planned_load
from app.planner.model import (
    PlannedHrCeiling,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    Snapshot,
    flat_steps,
)
from app.planner.plan import MadePlan, make_plan
from app.planner.reads import reads_run_lthr
from app.planner.sessions import can_resolve, fill_session, key_session
from app.planner.stored import (
    parameters,
    snapshot_from_json,
    snapshot_to_json,
    steps_from_json,
    steps_to_json,
)
from app.planner.stored import (
    reads_run_lthr as copy_reads_run_lthr,
)
from app.planner.targets import hr_ceiling_beats
from app.planner.zones import time_in_zones
from app.publishing.events import event_for, sent_hash
from app.publishing.text import workout_text
from tests.methodology.documents import three_sports
from tests.planner.hr_ceilings import (
    POLARIZED_FILE,
    PYRAMIDAL_FILE,
    ceilinged,
    loaded,
    shipped,
    with_hr_ceilings,
)
from tests.planner.plans import lthr_step, step
from tests.planner.test_plan import BUILD_MONDAY, reference_inputs

DAY = date(2027, 1, 20)
START = time(18, 0)
# A made-up athlete: FTP 250 W, the bike's LTHR 160 bpm, the run's 170 bpm, a
# threshold pace of 4:30/km (270 s/km) and a CSS of 1:45/100 m (105 s).
EVERY = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=105.0, run_lthr=170.0)
CEILING = PlannedHrCeiling(below_lthr=5, beats=155)


def made_up(below: int | None = 5) -> LoadedMethodology:
    """The made-up file of the three sports, with a ceiling `below` LTHR on its key
    templates of the bike and the run, or none."""
    data = three_sports()
    if below is not None:
        data = with_hr_ceilings(data, below)
    return loaded(data, "made_up.yaml")


def template(methodology: LoadedMethodology, template_id: str) -> KeyTemplate:
    return next(
        one for one in methodology.methodology.key_sessions.templates if one.id == template_id
    )


# --- the model --------------------------------------------------------------------------------


def test_a_ceiling_holds_its_beats_below_lthr_and_its_beats_or_none() -> None:
    assert PlannedHrCeiling(below_lthr=1, beats=None).beats is None
    assert PlannedHrCeiling(below_lthr=5, beats=155) == CEILING


@pytest.mark.parametrize("below", [0, -5, 5.0, True, None])
def test_a_ceiling_refuses_beats_below_lthr_that_are_not_a_whole_number_from_one(
    below: Any,
) -> None:
    with pytest.raises(ValueError, match="whole number of beats below LTHR"):
        PlannedHrCeiling(below_lthr=below, beats=155)


@pytest.mark.parametrize("beats", [155.0, True, "155"])
def test_a_ceiling_refuses_beats_that_are_not_a_whole_number(beats: Any) -> None:
    with pytest.raises(ValueError, match="beats are a whole number"):
        PlannedHrCeiling(below_lthr=5, beats=beats)


def test_a_work_step_at_ftp_or_threshold_pace_may_have_a_ceiling() -> None:
    assert step(hr_ceiling=CEILING).hr_ceiling == CEILING
    run = PlannedStep(
        kind="work",
        seconds=180,
        anchor="threshold_pace",
        range=(1.0, 1.05),
        power_equivalent=None,
        resolved=(257, 270),
        hr_ceiling=PlannedHrCeiling(below_lthr=5, beats=None),
    )
    assert run.hr_ceiling == PlannedHrCeiling(below_lthr=5, beats=None)
    # None by default, and a step without one is equal to one made before the field.
    assert step().hr_ceiling is None


@pytest.mark.parametrize("kind", ["warmup", "recovery", "cooldown"])
def test_a_step_that_is_not_work_refuses_a_ceiling(kind: Any) -> None:
    with pytest.raises(ValueError, match="only a work step has a heart rate ceiling"):
        step(kind=kind, hr_ceiling=CEILING)


def test_a_step_at_lthr_refuses_a_ceiling() -> None:
    with pytest.raises(ValueError, match="css or lthr has no heart rate ceiling"):
        PlannedStep(
            kind="work",
            seconds=600,
            anchor="lthr",
            range=(0.7, 0.8),
            power_equivalent=(0.55, 0.65),
            resolved=(112, 128),
            hr_ceiling=CEILING,
        )


def test_a_step_at_css_refuses_a_ceiling() -> None:
    with pytest.raises(ValueError, match="css or lthr has no heart rate ceiling"):
        PlannedStep(
            kind="work",
            seconds=100,
            anchor="css",
            range=(-2.0, 0.0),
            power_equivalent=None,
            resolved=(103, 105),
            hr_ceiling=CEILING,
        )


def test_a_step_refuses_a_ceiling_that_is_not_one() -> None:
    with pytest.raises(ValueError, match="is a PlannedHrCeiling"):
        step(hr_ceiling={"below_lthr": 5, "beats": 155})  # type: ignore[arg-type]


def test_a_snapshot_may_hold_the_runs_lthr_and_holds_none_unless_given() -> None:
    assert Snapshot(ftp=250.0, lthr=160.0).run_lthr is None
    assert Snapshot(ftp=None, lthr=None, run_lthr=170.0).run_lthr == 170.0
    assert Snapshot(ftp=250.0, lthr=160.0) == Snapshot(ftp=250.0, lthr=160.0, run_lthr=None)


@pytest.mark.parametrize("value", [0.0, -170.0, float("nan"), float("inf"), True])
def test_a_snapshot_refuses_a_runs_lthr_that_is_not_a_positive_number(value: float) -> None:
    with pytest.raises(ValueError, match="run_lthr"):
        Snapshot(ftp=250.0, lthr=160.0, run_lthr=value)


# --- worked out ---------------------------------------------------------------------------


def test_a_rides_ceiling_is_the_bikes_lthr_less_its_beats() -> None:
    # 160 - 5 = 155, against the bike's LTHR and not the run's 170.
    assert hr_ceiling_beats("bike", 5, EVERY) == 155


def test_a_runs_ceiling_is_the_runs_lthr_less_its_beats() -> None:
    # 170 - 5 = 165, against the run's LTHR and not the bike's 160.
    assert hr_ceiling_beats("run", 5, EVERY) == 165


def test_a_ceiling_on_a_half_goes_up_and_below_it_goes_down() -> None:
    # An LTHR may be stored as a float: 160.5 - 5 = 155.5 -> 156, a half going up;
    # 170.4 - 3 = 167.4 -> 167.
    assert hr_ceiling_beats("bike", 5, Snapshot(ftp=None, lthr=160.5)) == 156
    assert hr_ceiling_beats("run", 3, Snapshot(ftp=None, lthr=None, run_lthr=170.4)) == 167


def test_without_the_sports_lthr_there_is_no_ceiling_in_beats() -> None:
    # The run's LTHR alone says nothing of a ride, and the bike's nothing of a run.
    assert hr_ceiling_beats("bike", 5, Snapshot(ftp=250.0, lthr=None, run_lthr=170.0)) is None
    assert hr_ceiling_beats("run", 5, Snapshot(ftp=250.0, lthr=160.0)) is None


def test_a_swim_has_no_ceiling() -> None:
    with pytest.raises(ValueError, match="a swim has no heart rate ceiling"):
        hr_ceiling_beats("swim", 5, EVERY)


# --- a session ----------------------------------------------------------------------------


def test_every_work_step_of_a_ride_with_a_ceiling_has_it_and_no_other_step_does() -> None:
    # Level 0 of the made-up intervals: a warmup, 3 x (3 minutes of work, 2 of
    # recovery), a cooldown; 160 - 5 = 155 bpm on the work steps.
    made = key_session(
        template(made_up(), "bike_made_up_intervals"), 0, day=DAY, start=START, snapshot=EVERY
    )
    warmup, intervals, cooldown = made.steps
    assert isinstance(warmup, PlannedStep)
    assert isinstance(cooldown, PlannedStep)
    assert isinstance(intervals, PlannedRepeat)
    work, recovery = intervals.steps
    assert work.kind == "work"
    assert work.hr_ceiling == PlannedHrCeiling(below_lthr=5, beats=155)
    assert (warmup.hr_ceiling, recovery.hr_ceiling, cooldown.hr_ceiling) == (None, None, None)


def test_a_work_step_outside_a_repeat_has_it_too() -> None:
    # The made-up tempo: one 20-minute work step between a warmup and a cooldown.
    made = key_session(
        template(made_up(), "bike_made_up_tempo"), None, day=DAY, start=START, snapshot=EVERY
    )
    assert [one.hr_ceiling for one in flat_steps(made.steps)] == [
        None,
        PlannedHrCeiling(below_lthr=5, beats=155),
        None,
    ]


def test_a_runs_work_steps_have_the_runs_ceiling() -> None:
    # Level 0 of the made-up run repeats: 4 x (3 minutes of work, 2 of recovery);
    # 170 - 5 = 165 bpm against the run's LTHR.
    made = key_session(
        template(made_up(), "run_made_up_repeats"), 0, day=DAY, start=START, snapshot=EVERY
    )
    ceilings = [(one.kind, one.hr_ceiling) for one in flat_steps(made.steps)]
    assert ceilings == [
        ("warmup", None),
        *[("work", PlannedHrCeiling(5, 165)), ("recovery", None)] * 4,
        ("cooldown", None),
    ]


def test_without_the_sports_lthr_the_session_is_still_made_with_no_beats() -> None:
    no_run_lthr = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0)
    run = template(made_up(), "run_made_up_repeats")
    assert can_resolve(run, no_run_lthr)
    made = key_session(run, 0, day=DAY, start=START, snapshot=no_run_lthr)
    works = [one for one in flat_steps(made.steps) if one.kind == "work"]
    assert {one.hr_ceiling for one in works} == {PlannedHrCeiling(below_lthr=5, beats=None)}
    ride = template(made_up(), "bike_made_up_tempo")
    no_lthr = Snapshot(ftp=250.0, lthr=None)
    assert can_resolve(ride, no_lthr)
    made = key_session(ride, None, day=DAY, start=START, snapshot=no_lthr)
    assert flat_steps(made.steps)[1].hr_ceiling == PlannedHrCeiling(below_lthr=5, beats=None)


@pytest.mark.parametrize(
    ("template_id", "level"),
    [("bike_made_up_intervals", 1), ("bike_made_up_tempo", None), ("run_made_up_repeats", 1)],
)
def test_a_ceiling_changes_nothing_of_a_session_but_its_work_steps_ceiling(
    template_id: str, level: int | None
) -> None:
    without = key_session(
        template(made_up(None), template_id), level, day=DAY, start=START, snapshot=EVERY
    )
    with_one = key_session(
        template(made_up(), template_id), level, day=DAY, start=START, snapshot=EVERY
    )
    assert all(one.hr_ceiling is None for one in flat_steps(without.steps))
    assert _without_ceilings(with_one) == without
    assert with_one != without


def test_a_fill_session_never_has_a_ceiling() -> None:
    fill = made_up().methodology.fill_sessions.templates[0]
    made = fill_session(fill, 3_600, day=DAY, start=START, snapshot=EVERY)
    assert all(one.hr_ceiling is None for one in flat_steps(made.steps))


def _without_ceilings(session: PlannedSession) -> PlannedSession:
    def plain(one: PlannedStep) -> PlannedStep:
        return replace(one, hr_ceiling=None)

    return replace(
        session,
        steps=tuple(
            PlannedRepeat(one.count, tuple(plain(each) for each in one.steps))
            if isinstance(one, PlannedRepeat)
            else plain(one)
            for one in session.steps
        ),
    )


# --- what must not read a ceiling ----------------------------------------------------------


@pytest.mark.parametrize(
    ("template_id", "level"),
    [("bike_made_up_intervals", 0), ("bike_made_up_tempo", None), ("run_made_up_repeats", 0)],
)
def test_load_zones_text_and_event_hash_are_the_same_with_and_without_a_ceiling(
    template_id: str, level: int | None
) -> None:
    without = key_session(
        template(made_up(None), template_id), level, day=DAY, start=START, snapshot=EVERY
    )
    with_one = key_session(
        template(made_up(), template_id), level, day=DAY, start=START, snapshot=EVERY
    )
    assert planned_load(with_one.sport, with_one.steps, EVERY) == without.load
    assert with_one.load == without.load
    assert time_in_zones(with_one.steps) == time_in_zones(without.steps)
    assert workout_text(with_one) == workout_text(without)
    session_id = uuid.UUID(int=7)
    sent_with = event_for(session_id, "A made-up title", with_one)
    sent_without = event_for(session_id, "A made-up title", without)
    assert sent_with is not None
    assert sent_without is not None
    assert sent_with == sent_without
    assert sent_hash(sent_with) == sent_hash(sent_without)


# --- stored ---------------------------------------------------------------------------------


def test_a_step_with_a_ceiling_is_stored_with_one_more_key_and_read_back() -> None:
    one = step(hr_ceiling=CEILING)
    stored = steps_to_json([one])
    assert stored == [
        {
            "kind": "work",
            "seconds": 600,
            "anchor": "ftp",
            "fraction": [0.55, 0.65],
            "power_equivalent": None,
            "resolved": [138, 163],
            "hr_ceiling": {"below_lthr": 5, "beats": 155},
        }
    ]
    assert steps_from_json(stored) == (one,)


def test_a_ceiling_with_no_beats_is_stored_with_null_beats() -> None:
    one = step(hr_ceiling=PlannedHrCeiling(below_lthr=3, beats=None))
    stored = steps_to_json([PlannedRepeat(2, (one, step(kind="recovery")))])
    assert stored[0]["steps"][0]["hr_ceiling"] == {"below_lthr": 3, "beats": None}
    assert "hr_ceiling" not in stored[0]["steps"][1]
    assert steps_from_json(stored) == (PlannedRepeat(2, (one, step(kind="recovery"))),)


def test_a_step_without_a_ceiling_is_stored_exactly_as_before() -> None:
    assert steps_to_json([step(), lthr_step()]) == [
        {
            "kind": "work",
            "seconds": 600,
            "anchor": "ftp",
            "fraction": [0.55, 0.65],
            "power_equivalent": None,
            "resolved": [138, 163],
        },
        {
            "kind": "work",
            "seconds": 600,
            "anchor": "lthr",
            "fraction": [0.70, 0.80],
            "power_equivalent": [0.55, 0.65],
            "resolved": [112, 128],
        },
    ]


def _stored_with(ceiling: Any) -> list[dict[str, Any]]:
    stored = steps_to_json([step()])
    stored[0]["hr_ceiling"] = ceiling
    return stored


@pytest.mark.parametrize(
    "ceiling",
    [
        None,
        5,
        [5, 155],
        {"below_lthr": 5},
        {"beats": 155},
        {"below_lthr": 5, "beats": 155, "more": 1},
        {"below_lthr": 5.0, "beats": 155},
        {"below_lthr": "5", "beats": 155},
        {"below_lthr": True, "beats": 155},
        {"below_lthr": 0, "beats": 155},
        {"below_lthr": 5, "beats": 155.0},
        {"below_lthr": 5, "beats": "155"},
        {"below_lthr": 5, "beats": False},
    ],
)
def test_a_stored_ceiling_of_any_other_shape_is_refused(ceiling: Any) -> None:
    with pytest.raises(ValueError, match=r"heart rate ceiling"):
        steps_from_json(_stored_with(ceiling))


def test_a_stored_ceiling_on_a_step_that_cannot_have_one_is_refused() -> None:
    recovery = steps_to_json([step(kind="recovery")])
    recovery[0]["hr_ceiling"] = {"below_lthr": 5, "beats": 155}
    with pytest.raises(ValueError, match="only a work step"):
        steps_from_json(recovery)
    at_lthr = steps_to_json([lthr_step()])
    at_lthr[0]["hr_ceiling"] = {"below_lthr": 5, "beats": 155}
    with pytest.raises(ValueError, match="css or lthr"):
        steps_from_json(at_lthr)
    at_css = [
        {
            "kind": "work",
            "seconds": 100,
            "anchor": "css",
            "offset": [-2.0, 0.0],
            "power_equivalent": None,
            "resolved": [103, 105],
            "hr_ceiling": {"below_lthr": 5, "beats": 155},
        }
    ]
    with pytest.raises(ValueError, match="css or lthr"):
        steps_from_json(at_css)


def test_a_snapshot_with_the_runs_lthr_is_stored_with_it_and_read_back() -> None:
    stored = snapshot_to_json(EVERY)
    assert stored == {
        "ftp": 250.0,
        "lthr": 160.0,
        "threshold_pace": 270.0,
        "css": 105.0,
        "run_lthr": 170.0,
    }
    assert snapshot_from_json(stored) == EVERY
    alone = Snapshot(ftp=None, lthr=None, run_lthr=170.0)
    assert snapshot_to_json(alone) == {"ftp": None, "lthr": None, "run_lthr": 170.0}
    assert snapshot_from_json(snapshot_to_json(alone)) == alone


def test_a_snapshot_without_the_runs_lthr_is_stored_exactly_as_before() -> None:
    assert snapshot_to_json(Snapshot(ftp=250.0, lthr=160.0)) == {"ftp": 250.0, "lthr": 160.0}
    assert snapshot_to_json(Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=105.0)) == {
        "ftp": 250.0,
        "lthr": 160.0,
        "threshold_pace": 270.0,
        "css": 105.0,
    }


@pytest.mark.parametrize("value", [None, "170", True, float("nan"), 0.0])
def test_a_stored_runs_lthr_that_is_not_a_positive_number_is_refused(value: Any) -> None:
    with pytest.raises(ValueError, match="run_lthr"):
        snapshot_from_json({"ftp": 250.0, "lthr": 160.0, "run_lthr": value})


def test_a_copy_says_the_plan_read_the_runs_lthr_only_with_true() -> None:
    assert copy_reads_run_lthr({}) is False
    assert copy_reads_run_lthr({"reads_run_lthr": True}) is True
    for value in (False, None, 1, "true", [True]):
        with pytest.raises(ValueError, match="with true"):
            copy_reads_run_lthr({"reads_run_lthr": value})


# --- what Generate reads -------------------------------------------------------------------

BIKE: tuple[Sport, ...] = ("bike",)
RUN: tuple[Sport, ...] = ("run",)
BIKE_AND_SWIM: tuple[Sport, ...] = ("bike", "swim")
EVERY_SPORT: tuple[Sport, ...] = ("bike", "run", "swim")


def test_a_plan_without_the_run_reads_no_runs_lthr() -> None:
    methodology = ceilinged()
    assert reads_run_lthr(methodology, BIKE) is False
    assert reads_run_lthr(methodology, BIKE_AND_SWIM) is False


@pytest.mark.parametrize("file", [POLARIZED_FILE, PYRAMIDAL_FILE])
def test_a_file_without_a_runs_ceiling_reads_no_runs_lthr(file: str) -> None:
    assert reads_run_lthr(loaded(shipped(file), file), EVERY_SPORT) is False
    # A ceiling on the bike's templates alone is read against the bike's LTHR.
    assert reads_run_lthr(ceilinged(file, sports=BIKE), EVERY_SPORT) is False


@pytest.mark.parametrize("file", [POLARIZED_FILE, PYRAMIDAL_FILE])
def test_a_file_with_a_runs_ceiling_reads_the_runs_lthr_for_a_plan_with_the_run(
    file: str,
) -> None:
    assert reads_run_lthr(ceilinged(file), RUN) is True
    assert reads_run_lthr(ceilinged(file, sports=RUN), EVERY_SPORT) is True


def test_a_runs_ceiling_in_one_phase_alone_is_read() -> None:
    # The base's run templates have none; the build names its own templates, the
    # base's with a ceiling on the run's, which replace the base's in that phase.
    data = three_sports()
    build_templates = with_hr_ceilings(three_sports(), 5, ("run",))["key_sessions"]["templates"]
    data["phases"]["build"] = {"weeks": 4, "key_sessions": {"templates": build_templates}}
    methodology = loaded(data, "made_up.yaml")
    assert all(one.hr_ceiling is None for one in methodology.phase("base").key_sessions.templates)
    assert reads_run_lthr(methodology, RUN) is True


# --- the copy of the inputs ---------------------------------------------------------------


def _copy_of(methodology: LoadedMethodology, sports: tuple[Sport, ...]) -> dict[str, Any]:
    inputs = reference_inputs(BUILD_MONDAY)
    snapshot = replace(inputs.snapshot, threshold_pace=270.0) if "run" in sports else None
    answer = make_plan(
        replace(
            inputs,
            methodology=methodology,
            sports=sports,
            snapshot=snapshot or inputs.snapshot,
        )
    )
    assert isinstance(answer, MadePlan), answer
    return parameters(answer)


def test_the_copy_says_the_plan_read_the_runs_lthr_only_when_it_did() -> None:
    # The reference cyclist, planned with the run too on the file with a run's
    # ceiling: the plan reads the run's LTHR, though none is in its snapshot.
    read = _copy_of(ceilinged(), ("bike", "run"))
    assert read["reads_run_lthr"] is True
    assert copy_reads_run_lthr(read) is True
    assert "run_lthr" not in read["snapshot"]
    # The same on the shipped file, and the bike alone on the file with ceilings.
    assert "reads_run_lthr" not in _copy_of(
        loaded(shipped(POLARIZED_FILE), POLARIZED_FILE), ("bike", "run")
    )
    assert "reads_run_lthr" not in _copy_of(ceilinged(), ("bike",))


def test_a_bike_plans_copy_on_a_file_with_ceilings_is_the_copy_without_them() -> None:
    # Nothing of the copy follows from a ceiling but whether the run's LTHR is read.
    assert _copy_of(ceilinged(), ("bike",)) == _copy_of(
        loaded(shipped(POLARIZED_FILE), POLARIZED_FILE), ("bike",)
    )
