"""The week builder across sports (step 9 of stage 3): `WeekInputs.sports`, the
thresholds by sport, the cycle of key templates and where a week starts in it.

The shipped Polarized file's build phase and the usual week of
`tests.planner.week_inputs` unless a test says otherwise. Its key templates, in
the file's order: bike_short_intervals, bike_long_intervals,
run_short_intervals, run_long_intervals, swim_short_intervals,
swim_long_intervals; at most two key sessions a week, two of the bike, one run
and one swim. The tests here pin the key sessions as made (`CountWeek.keys`),
which come before anything is placed; the easy sessions across sports and whole
weeks of several sports are in `test_week_easy_sports.py`.
"""

from datetime import date, time
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.athlete.preferences import Preferences
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import Sport
from app.planner.model import PlannedSession, Snapshot
from app.planner.sessions import key_session
from app.planner.week import (
    SENTENCES,
    CountWeek,
    Refusal,
    WeekInputs,
    build_week,
    key_cycle,
    needed_templates,
    weeks_by_count,
)
from tests.methodology.documents import write
from tests.planner.templates import template_of
from tests.planner.week_inputs import (
    INDOORS,
    LONG,
    OUTDOORS,
    SHORT,
    USUAL,
    USUAL_WISHES,
    inputs,
    polarized,
    window,
)
from tests.validation.weeks import (
    BEFORE,
    MONDAY,
    PACES,
    three_sport_methodology,
)

RUN_SHORT = "run_short_intervals"
RUN_LONG = "run_long_intervals"
SWIM_SHORT = "swim_short_intervals"
SWIM_LONG = "swim_long_intervals"
RUN_OUTDOORS = "run_endurance_outdoor"
RUN_TREADMILL = "run_endurance_treadmill"
SWIM_POOL = "swim_endurance_pool"

EVERY: tuple[Sport, ...] = ("bike", "run", "swim")

# The days of the week before.
BEFORE_TUESDAY, BEFORE_THURSDAY, BEFORE_SATURDAY = BEFORE[1], BEFORE[3], BEFORE[5]

NO_FTP = "A week cannot be planned without an FTP."
NO_LTHR = "Easy rides outdoors and sessions by heart rate cannot be planned without an LTHR."
NO_PACE = "A week with runs cannot be planned without a threshold pace."
NO_CSS = "A week with swims cannot be planned without a CSS."
NO_WINDOW = "No window of the week is long enough for a key session."
CANNOT_BE_PLACED = (
    "The week's windows cannot hold the key sessions the methodology asks for "
    "and keep its rules between them."
)


def keyed(template_id: str, day: date, start: time = time(18, 0)) -> PlannedSession:
    """A key session of the shipped file's template of that id, as a week before holds it."""
    (template,) = [
        one for one in polarized().phase("build").key_sessions.templates if one.id == template_id
    ]
    level = None if template.levels is None else 0
    return key_session(template, level, day=day, start=start, snapshot=PACES)


def by_count(given: WeekInputs, *, first: int | None = None) -> dict[int, CountWeek]:
    answer = weeks_by_count(given, target=None, judge_ramp=False, first=first)
    assert not isinstance(answer, Refusal), answer
    return {one.count: one for one in answer}


def made(one: CountWeek) -> list[str]:
    """The templates of a count's key sessions, in the order made."""
    return [template_of(session) for session in one.keys]


def shipped_changed(tmp_path: Path, change: Any) -> LoadedMethodology:
    """The shipped file's document, changed, loaded."""
    data: dict[str, Any] = yaml.safe_load(
        (INSTALLED_DIR / "polarized_80_20.yaml").read_text(encoding="utf-8")
    )
    change(data)
    return load_file(write(tmp_path, data, "polarized_80_20.yaml"))


# --- the sports a week is planned for ------------------------------------------------------


def test_a_week_is_planned_for_the_bike_alone_unless_told_otherwise() -> None:
    assert inputs().sports == ("bike",)


@pytest.mark.parametrize(
    "sports", [("bike",), ("run",), ("swim",), ("bike", "swim"), ("run", "swim"), EVERY]
)
def test_one_or_more_sports_each_once_in_order_are_accepted(sports: tuple[Sport, ...]) -> None:
    assert inputs(sports=sports).sports == sports


@pytest.mark.parametrize(
    "sports",
    [
        (),
        ("rowing",),
        ("bike", "rowing"),
        (1,),
        ("bike", "bike"),
        ("run", "run", "swim"),
        ("run", "bike"),
        ("swim", "run"),
        ("bike", "swim", "run"),
        ["bike"],
        "bike",
    ],
)
def test_sports_that_are_none_unknown_twice_or_out_of_order_are_refused(sports: Any) -> None:
    with pytest.raises(ValueError, match="a week's sports are one or more of bike, run and swim"):
        inputs(sports=sports)


# --- the templates a week needs ------------------------------------------------------------


def test_a_week_of_every_sport_needs_the_key_templates_then_the_easy_ones_of_each() -> None:
    # Key templates in the file's order; then the ride where the athlete prefers,
    # both runs (outdoors and on the treadmill) and the swim in the pool, not the
    # one in open water.
    phase = polarized().phase("build")

    assert [one.id for one in needed_templates(phase, USUAL_WISHES, EVERY)] == [
        SHORT,
        LONG,
        RUN_SHORT,
        RUN_LONG,
        SWIM_SHORT,
        SWIM_LONG,
        OUTDOORS,
        RUN_OUTDOORS,
        RUN_TREADMILL,
        SWIM_POOL,
    ]


def test_a_week_needs_only_the_templates_of_its_own_sports() -> None:
    phase = polarized().phase("build")
    indoors = Preferences(long_ride_day="sat", rest_day="fri", easy_rides="trainer")

    assert [one.id for one in needed_templates(phase, USUAL_WISHES, ("run",))] == [
        RUN_SHORT,
        RUN_LONG,
        RUN_OUTDOORS,
        RUN_TREADMILL,
    ]
    assert [one.id for one in needed_templates(phase, USUAL_WISHES, ("swim",))] == [
        SWIM_SHORT,
        SWIM_LONG,
        SWIM_POOL,
    ]
    assert [one.id for one in needed_templates(phase, indoors, ("bike", "swim"))] == [
        SHORT,
        LONG,
        SWIM_SHORT,
        SWIM_LONG,
        INDOORS,
        SWIM_POOL,
    ]


# --- the thresholds by sport ---------------------------------------------------------------


def refusal(case: Any, sentence: str) -> Refusal:
    return Refusal(case, sentence, ())


def test_the_two_new_sentences_hold_no_number_and_stand_after_the_lthrs() -> None:
    cases = list(SENTENCES)

    assert SENTENCES["no_threshold_pace"] == NO_PACE
    assert SENTENCES["no_css"] == NO_CSS
    assert cases.index("no_lthr") + 1 == cases.index("no_threshold_pace")
    assert cases.index("no_threshold_pace") + 1 == cases.index("no_css")
    assert cases.index("no_css") + 1 == cases.index("no_window_for_a_key_session")


def test_a_week_with_runs_and_no_threshold_pace_is_refused() -> None:
    no_pace = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=None, css=100.0)

    assert build_week(inputs(snapshot=no_pace, sports=("bike", "run"))) == refusal(
        "no_threshold_pace", NO_PACE
    )
    assert build_week(inputs(snapshot=no_pace, sports=("run",))) == refusal(
        "no_threshold_pace", NO_PACE
    )


def test_a_week_with_swims_and_no_css_is_refused() -> None:
    no_css = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=None)

    assert build_week(inputs(snapshot=no_css, sports=EVERY)) == refusal("no_css", NO_CSS)
    assert build_week(inputs(snapshot=no_css, sports=("swim",))) == refusal("no_css", NO_CSS)


def test_with_every_threshold_missing_the_refusals_come_ftp_lthr_pace_css() -> None:
    # Easy rides outdoors, by heart rate, so a week with the bike needs the LTHR.
    every = inputs(sports=EVERY).sports
    snapshots = [
        (Snapshot(ftp=None, lthr=None), "no_ftp", NO_FTP),
        (Snapshot(ftp=250.0, lthr=None), "no_lthr", NO_LTHR),
        (Snapshot(ftp=250.0, lthr=160.0), "no_threshold_pace", NO_PACE),
        (Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0), "no_css", NO_CSS),
    ]

    for snapshot, case, sentence in snapshots:
        assert build_week(inputs(snapshot=snapshot, sports=every)) == refusal(case, sentence)


def test_a_week_without_the_bike_needs_no_ftp_and_no_lthr() -> None:
    # A run alone, no FTP and no LTHR: not refused for a threshold. One key
    # session at most (the run's most is one), the least one: count 1, the
    # file's first run template.
    nothing_of_the_bike = Snapshot(ftp=None, lthr=None, threshold_pace=270.0)

    found = by_count(inputs(snapshot=nothing_of_the_bike, sports=("run",)))

    assert list(found) == [1]
    assert made(found[1]) == [RUN_SHORT]


def test_a_week_without_the_run_needs_no_threshold_pace_and_without_the_swim_no_css() -> None:
    bike_and_swim = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=None, css=100.0)
    bike_and_run = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=None)

    assert not isinstance(
        weeks_by_count(
            inputs(snapshot=bike_and_swim, sports=("bike", "swim")),
            target=None,
            judge_ramp=False,
            first=None,
        ),
        Refusal,
    )
    assert not isinstance(
        weeks_by_count(
            inputs(snapshot=bike_and_run, sports=("bike", "run")),
            target=None,
            judge_ramp=False,
            first=None,
        ),
        Refusal,
    )


def test_the_bike_alone_is_refused_as_before() -> None:
    # A snapshot of no threshold pace and no CSS: nothing of the run or the swim
    # is asked of a week of the bike alone.
    assert build_week(inputs(snapshot=Snapshot(ftp=None, lthr=160.0))) == refusal("no_ftp", NO_FTP)
    assert build_week(inputs(snapshot=Snapshot(ftp=250.0, lthr=None))) == refusal(
        "no_lthr", NO_LTHR
    )
    assert not isinstance(build_week(inputs(snapshot=Snapshot(ftp=250.0, lthr=160.0))), Refusal)


# --- the cycle of key templates ------------------------------------------------------------


def test_the_cycle_of_every_sport_goes_round_the_sports_a_template_each() -> None:
    phase = polarized().phase("build")

    assert [one.id for one in key_cycle(phase, EVERY)] == [
        SHORT,
        RUN_SHORT,
        SWIM_SHORT,
        LONG,
        RUN_LONG,
        SWIM_LONG,
    ]


def test_the_cycle_of_one_sport_is_its_templates_in_the_files_order() -> None:
    phase = polarized().phase("build")

    assert [one.id for one in key_cycle(phase, ("bike",))] == [SHORT, LONG]
    assert [one.id for one in key_cycle(phase, ("run",))] == [RUN_SHORT, RUN_LONG]
    assert [one.id for one in key_cycle(phase, ("bike", "swim"))] == [
        SHORT,
        SWIM_SHORT,
        LONG,
        SWIM_LONG,
    ]


def test_a_sport_with_fewer_templates_repeats_them_in_the_cycle(tmp_path: Path) -> None:
    # The made-up file of three sports: two bike templates, one run, one swim.
    # The least common multiple of 2, 1 and 1 is 2: two rounds, the run's and
    # the swim's one template in each.
    phase = three_sport_methodology(tmp_path).phase("build")
    bike = [one.id for one in phase.key_sessions.templates if one.sport == "bike"]
    assert len(bike) == 2

    cycle = [one.id for one in key_cycle(phase, EVERY)]

    assert cycle == [
        bike[0],
        "run_made_up_repeats",
        "swim_made_up_sets",
        bike[1],
        "run_made_up_repeats",
        "swim_made_up_sets",
    ]


def test_no_planned_sport_with_a_key_template_is_an_empty_cycle(tmp_path: Path) -> None:
    # The shipped file with the run's key templates taken out.
    def no_key_runs(data: dict[str, Any]) -> None:
        templates = data["key_sessions"]["templates"]
        data["key_sessions"]["templates"] = [one for one in templates if one["sport"] != "run"]

    phase = shipped_changed(tmp_path, no_key_runs).phase("build")

    assert key_cycle(phase, ("run",)) == ()
    assert [one.id for one in key_cycle(phase, ("bike", "run"))] == [SHORT, LONG]


# --- how many and which --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sports", "counts"),
    [
        # At most 2 a week; the sports' mosts add up to 2 + 1 + 1, 1 + 1, 1, 1.
        (EVERY, [2, 1]),
        (("run", "swim"), [2, 1]),
        # The run's most alone is 1, and the least is 1.
        (("run",), [1]),
        (("swim",), [1]),
        (("bike",), [2, 1]),
    ],
)
def test_the_most_is_the_weeks_or_the_sports_mosts_added_up(
    sports: tuple[Sport, ...], counts: list[int]
) -> None:
    found = by_count(inputs(snapshot=PACES, sports=sports))

    assert list(found) == counts


def test_a_sport_planned_without_key_templates_adds_nothing_to_the_most(tmp_path: Path) -> None:
    # No key run in the file: a week of the run alone has a most of 0, under the
    # least of 1, so only 0 is tried, with no key session.
    def no_key_runs(data: dict[str, Any]) -> None:
        templates = data["key_sessions"]["templates"]
        data["key_sessions"]["templates"] = [one for one in templates if one["sport"] != "run"]

    loaded = shipped_changed(tmp_path, no_key_runs)

    found = by_count(inputs(loaded, snapshot=PACES, sports=("run",)))

    assert list(found) == [0]
    assert found[0].keys == ()


def test_the_weeks_go_round_the_cycle_two_sports_at_a_time() -> None:
    # Two key sessions a week of every sport. No week before: the cycle's first
    # two. Each next week goes on after the run of places the week before took,
    # whatever the days its sessions stood on.
    first = by_count(inputs(snapshot=PACES, sports=EVERY))
    assert made(first[2]) == [SHORT, RUN_SHORT]
    assert made(first[1]) == [SHORT]

    weeks = [
        # The week before's two, on days opposite to their order in the cycle.
        ((RUN_SHORT, BEFORE_TUESDAY), (SHORT, BEFORE_THURSDAY), [SWIM_SHORT, LONG]),
        ((SWIM_SHORT, BEFORE_THURSDAY), (LONG, BEFORE_TUESDAY), [RUN_LONG, SWIM_LONG]),
        ((RUN_LONG, BEFORE_TUESDAY), (SWIM_LONG, BEFORE_SATURDAY), [SHORT, RUN_SHORT]),
    ]
    for (one, one_day), (other, other_day), expected in weeks:
        before = (keyed(one, one_day), keyed(other, other_day))

        found = by_count(inputs(snapshot=PACES, sports=EVERY, before=before))

        assert made(found[2]) == expected


def test_a_week_before_of_the_bike_alone_falls_back_to_its_latest_session() -> None:
    # The week before held both bike templates, places 0 and 3 of the cycle of
    # every sport: two ends, so the place after the latest by day. The long ones
    # on Thursday: place 4, the long run, then the long swim. The short ones on
    # Thursday: place 1, the short run, then the short swim.
    long_last = (keyed(SHORT, BEFORE_TUESDAY), keyed(LONG, BEFORE_THURSDAY))
    short_last = (keyed(LONG, BEFORE_TUESDAY), keyed(SHORT, BEFORE_THURSDAY))

    assert made(by_count(inputs(snapshot=PACES, sports=EVERY, before=long_last))[2]) == [
        RUN_LONG,
        SWIM_LONG,
    ]
    assert made(by_count(inputs(snapshot=PACES, sports=EVERY, before=short_last))[2]) == [
        RUN_SHORT,
        SWIM_SHORT,
    ]


def test_a_week_before_of_the_whole_cycle_falls_back_to_its_latest_session() -> None:
    # Every place of the cycle taken: no end. The latest is the short swim on
    # Saturday, place 2: the week starts at place 3, the long ride.
    before = tuple(
        keyed(one, day)
        for one, day in [
            (SHORT, BEFORE[0]),
            (RUN_SHORT, BEFORE[1]),
            (LONG, BEFORE[2]),
            (RUN_LONG, BEFORE[3]),
            (SWIM_LONG, BEFORE[4]),
            (SWIM_SHORT, BEFORE[5]),
        ]
    )

    found = by_count(inputs(snapshot=PACES, sports=EVERY, before=before))

    assert made(found[2]) == [LONG, RUN_LONG]


def test_a_cycle_that_holds_a_template_twice_neither_raises_nor_loops(tmp_path: Path) -> None:
    # The made-up file of three sports, the bike and the run: the cycle is bike
    # 0, run, bike 1, run. The run alone the week before is at places 1 and 3,
    # two ends: the place after its first index, 2, bike 1 and the run. The
    # first bike and the run the week before are places 0, 1 and 3, one end at
    # 1: again place 2.
    loaded = three_sport_methodology(tmp_path)
    phase = loaded.phase("build")
    bike = [one for one in phase.key_sessions.templates if one.sport == "bike"]
    (run,) = [one for one in phase.key_sessions.templates if one.sport == "run"]
    sports: tuple[Sport, ...] = ("bike", "run")
    assert [one.id for one in key_cycle(phase, sports)] == [bike[0].id, run.id, bike[1].id, run.id]

    def made_on(template: Any, day: date) -> PlannedSession:
        level = None if template.levels is None else 0
        return key_session(template, level, day=day, start=time(18, 0), snapshot=PACES)

    run_alone = (made_on(run, BEFORE_THURSDAY),)
    first_and_run = (made_on(bike[0], BEFORE_TUESDAY), made_on(run, BEFORE_THURSDAY))
    for before in (run_alone, first_and_run):
        found = by_count(inputs(loaded, snapshot=PACES, sports=sports, before=before))

        assert made(found[2]) == [bike[1].id, run.id]


def test_a_template_whose_sport_has_its_most_is_passed_over(tmp_path: Path) -> None:
    # Three key sessions a week at most, the bike and the run: the cycle is
    # short ride, short run, long ride, long run. From place 1: the short run,
    # the long ride, then the long run passed over (one run at most), and the
    # short ride.
    def three_a_week(data: dict[str, Any]) -> None:
        data["key_sessions"]["per_week"] = {"min": 1, "max": 3}

    loaded = shipped_changed(tmp_path, three_a_week)

    found = by_count(inputs(loaded, snapshot=PACES, sports=("bike", "run")), first=1)

    assert list(found) == [3, 2, 1]
    assert made(found[3]) == [RUN_SHORT, LONG, SHORT]
    assert made(found[2]) == [RUN_SHORT, LONG]


def test_a_sport_whose_most_is_zero_is_passed_over_all_round(tmp_path: Path) -> None:
    # No key run a week: the run's templates stay in the cycle and are always
    # passed over. Every sport's mosts add up to 2 + 0 + 1.
    def no_runs_a_week(data: dict[str, Any]) -> None:
        data["key_sessions"]["per_sport_max"]["run"] = 0

    loaded = shipped_changed(tmp_path, no_runs_a_week)

    found = by_count(inputs(loaded, snapshot=PACES, sports=EVERY), first=1)

    assert made(found[2]) == [SWIM_SHORT, LONG]


@pytest.mark.parametrize("first", [-1, 6, True])
def test_a_first_place_outside_the_cycle_is_refused(first: Any) -> None:
    # The cycle of every sport has six places, 0 to 5.
    with pytest.raises(ValueError, match="first template"):
        weeks_by_count(
            inputs(snapshot=PACES, sports=EVERY), target=None, judge_ramp=False, first=first
        )


def test_the_caller_may_name_a_place_of_the_cycle() -> None:
    found = by_count(inputs(snapshot=PACES, sports=EVERY), first=5)

    assert made(found[2]) == [SWIM_LONG, SHORT]


# --- key sessions that cannot be placed ----------------------------------------------------


def test_no_window_that_allows_a_key_sessions_sport_is_no_window() -> None:
    # A run alone, and every window of the usual week names the bike alone.
    bike_only = {
        day: [window(one.start, one.end, "bike") for one in of] for day, of in USUAL.items()
    }

    answer = build_week(inputs(windows=bike_only, snapshot=PACES, sports=("run",)))

    assert answer == refusal("no_window_for_a_key_session", NO_WINDOW)


def test_a_window_that_allows_the_run_but_breaks_the_rules_cannot_place_it() -> None:
    # A run alone; Monday 05:00 to 09:00 is the one window, for the run, long
    # enough for the short run. A key ride of the week before on Sunday at
    # 22:00 is 7 h before it: under the 48 h between key sessions and the 24 h
    # from a key ride to a key run.
    windows = {MONDAY: [window(time(5, 0), time(9, 0), "run")]}
    before = (keyed(SHORT, BEFORE[6], time(22, 0)),)

    answer = build_week(inputs(windows=windows, snapshot=PACES, sports=("run",), before=before))

    assert answer == refusal("key_sessions_cannot_be_placed", CANNOT_BE_PLACED)
