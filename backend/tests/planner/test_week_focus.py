"""The week builder reads a focus and a test (step 16 of stage 3, part 2): `WeekInputs.focus`
and `WeekInputs.test`, the choice of a count's templates with a focus (the athlete's picks
1 and 4, rulings 6, 7 and 14), and the test week (picks 2 and 4, rulings 4 and 14).

The week is `tests.validation.weeks`' (Monday 23 to Sunday 29 November 2026), its
thresholds `PACES` (an FTP of 250 W, an LTHR of 160 bpm, 270 s/km, 100 s/100 m). The
files' bounds read for the focus, from the shipped files:

- Polarized, every phase: one to two key sessions a week, at most two of the bike, one
  of the run and one of the swim; key templates in the file's order bike short, bike
  long, run short, run long, swim short, swim long.
- Norwegian, every phase: one to three a week, at most three of the bike, two of the
  run and two of the swim; key templates bike 8 min, bike 12 min, bike VO2, run VO2,
  run 6 min, run 3 min, swim 100 s, swim VO2, swim 200 s.

With a focus, the focus sport's templates are one rotation and the other sports' cycle
another (rounds of each sport's templates in turn, as `key_cycle` makes it), each carried
on from the week before by its own `_first_after`.
"""

from dataclasses import replace
from datetime import date, time
from types import MappingProxyType

import pytest

from app.athlete.availability import Window
from app.athlete.preferences import Preferences
from app.athlete.week import week_of
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import Methodology, Sport
from app.methodology.threshold_tests import ThresholdTest, load_threshold_tests
from app.planner import focus, sessions
from app.planner.brief import KeyChoice, WeekBrief
from app.planner.model import PlannedSession
from app.planner.outline import OutlineWeek
from app.planner.schedule import place_keys
from app.planner.week import (
    BuiltWeek,
    CountWeek,
    Refusal,
    WeekInputs,
    build_week,
    key_cycle,
    weeks_by_count,
)
from app.validation.week import validate_week
from tests.planner import reference
from tests.planner.week_inputs import built, context_of, inputs, polarized, window
from tests.validation.weeks import BEFORE, DAYS, PACES, SATURDAY, SUNDAY, WEDNESDAY

MINUTE = 60
EVERY: tuple[Sport, ...] = ("bike", "run", "swim")
TESTS = load_threshold_tests().by_marker
FTP_TEST = TESTS["ftp"]


def norwegian() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "norwegian.yaml")


def week_of_sports(
    methodology: LoadedMethodology | None = None,
    *,
    sports: tuple[Sport, ...] = EVERY,
    focus_on: Sport | None = None,
    before: tuple[PlannedSession, ...] = (),
) -> WeekInputs:
    made = inputs(methodology, snapshot=PACES, sports=sports, levels={}, before=before)
    return replace(made, focus=focus_on)


def keys_of(given: WeekInputs, count: int) -> list[str]:
    """The templates the count chose, in the order chosen (`CountWeek.keys`)."""
    answer = weeks_by_count(given, target=None, judge_ramp=False, first=None)
    assert not isinstance(answer, Refusal)
    found: dict[int, CountWeek] = {one.count: one for one in answer}
    return [one.template_id for one in found[count].keys]


def key_before(methodology: LoadedMethodology, template_id: str, at: int) -> PlannedSession:
    """A key session of the template on day `at` of the week before, at 06:00."""
    template = next(
        one for one in methodology.phase("build").key_sessions.templates if one.id == template_id
    )
    level = None if template.levels is None else 0
    return sessions.key_session(template, level, day=BEFORE[at], start=time(6), snapshot=PACES)


# --- the inputs ----------------------------------------------------------------------------


def test_the_focus_and_the_test_are_none_by_default() -> None:
    made = inputs()
    assert (made.focus, made.test) == (None, None)


def test_a_focus_that_is_not_among_the_weeks_sports_is_refused() -> None:
    with pytest.raises(ValueError, match="focus is one of its sports"):
        replace(inputs(), focus="run")


def test_a_test_of_a_sport_not_planned_is_refused() -> None:
    with pytest.raises(ValueError, match="test is of one of its sports"):
        replace(inputs(), test=TESTS["css"])


def test_a_test_beside_a_focus_that_is_not_its_sport_is_refused() -> None:
    made = inputs(snapshot=PACES, sports=EVERY)
    with pytest.raises(ValueError, match="test is of its focus"):
        replace(made, focus="run", test=FTP_TEST)
    # Its own sport, or no focus, is taken.
    assert replace(made, focus="bike", test=FTP_TEST).test == FTP_TEST
    assert replace(made, test=FTP_TEST).focus is None


def test_a_test_that_is_not_a_threshold_test_is_refused() -> None:
    with pytest.raises(ValueError, match="test is a ThresholdTest"):
        replace(inputs(), test="bike_ftp_test_20")  # type: ignore[arg-type]


def test_a_first_given_with_a_focus_is_refused() -> None:
    given = week_of_sports(focus_on="bike")
    with pytest.raises(ValueError, match="takes no first"):
        weeks_by_count(given, target=None, judge_ramp=False, first=0)


# --- the focus -----------------------------------------------------------------------------


def test_a_bike_focus_on_polarized_takes_one_ride_and_one_other_over_four_weeks() -> None:
    # Count 2 shares one to the bike (its most two) and one to the others (run and
    # swim, one each). The bike's rotation: short, long. The others' cycle: run short,
    # swim short, run long, swim long. Each goes on from the week before.
    methodology = polarized()
    first = week_of_sports(focus_on="bike")
    assert keys_of(first, 2) == ["bike_short_intervals", "run_short_intervals"]

    # The week before held the bike's short intervals and the run's short intervals:
    # the bike goes on to its long ones, the others to the place after the run's.
    second = week_of_sports(
        focus_on="bike",
        before=(
            key_before(methodology, "bike_short_intervals", 1),
            key_before(methodology, "run_short_intervals", 3),
        ),
    )
    assert keys_of(second, 2) == ["bike_long_intervals", "swim_short_intervals"]

    third = week_of_sports(
        focus_on="bike",
        before=(
            key_before(methodology, "bike_long_intervals", 1),
            key_before(methodology, "swim_short_intervals", 3),
        ),
    )
    assert keys_of(third, 2) == ["bike_short_intervals", "run_long_intervals"]

    fourth = week_of_sports(
        focus_on="bike",
        before=(
            key_before(methodology, "bike_short_intervals", 1),
            key_before(methodology, "run_long_intervals", 3),
        ),
    )
    assert keys_of(fourth, 2) == ["bike_long_intervals", "swim_long_intervals"]


def test_a_run_focus_on_polarized_takes_its_one_run_and_one_other() -> None:
    # The run's most is one: count 2 is one run and one of the others, whose cycle
    # (bike, swim) is bike short, swim short, bike long, swim long.
    methodology = polarized()
    assert keys_of(week_of_sports(focus_on="run"), 2) == [
        "run_short_intervals",
        "bike_short_intervals",
    ]
    second = week_of_sports(
        focus_on="run",
        before=(
            key_before(methodology, "run_short_intervals", 1),
            key_before(methodology, "bike_short_intervals", 3),
        ),
    )
    assert keys_of(second, 2) == ["run_long_intervals", "swim_short_intervals"]


def test_a_week_of_one_key_session_gives_it_to_the_focus_sport() -> None:
    assert keys_of(week_of_sports(focus_on="bike"), 1) == ["bike_short_intervals"]
    assert keys_of(week_of_sports(focus_on="run"), 1) == ["run_short_intervals"]
    assert keys_of(week_of_sports(focus_on="swim"), 1) == ["swim_short_intervals"]


def test_a_bike_focus_on_norwegian_takes_two_rides_of_three() -> None:
    # Count 3: two to the bike (half rounded up, within its three) and one to the
    # others, whose cycle (run, swim) begins with the run's VO2 intervals. In turn:
    # the bike's first, the others' first, the bike's second.
    assert keys_of(week_of_sports(norwegian(), focus_on="bike"), 3) == [
        "bike_threshold_8min",
        "run_vo2_intervals",
        "bike_threshold_12min",
    ]


def test_the_focus_changes_nothing_for_an_athlete_of_one_sport() -> None:
    alone = inputs(snapshot=PACES)
    assert build_week(replace(alone, focus="bike")) == build_week(alone)
    assert keys_of(replace(alone, focus="bike"), 2) == keys_of(alone, 2)


def _without_key_templates_of(loaded: LoadedMethodology, sport: Sport) -> LoadedMethodology:
    """The file with no key template of `sport` in any merged phase."""

    def less(block: Methodology) -> Methodology:
        templates = tuple(one for one in block.key_sessions.templates if one.sport != sport)
        key_sessions = block.key_sessions.model_copy(update={"templates": templates})
        return block.model_copy(update={"key_sessions": key_sessions})

    return replace(
        loaded,
        phases=MappingProxyType({name: less(one) for name, one in loaded.phases.items()}),
    )


def test_the_focus_changes_nothing_for_a_sport_with_no_key_template_in_the_phase() -> None:
    no_key_run = _without_key_templates_of(polarized(), "run")
    assert key_cycle(no_key_run.phase("build"), EVERY)  # the bike and the swim keep theirs
    plain = week_of_sports(no_key_run)
    leaning = replace(plain, focus="run")
    assert build_week(leaning) == build_week(plain)
    for count in (1, 2):
        assert keys_of(leaning, count) == keys_of(plain, count)


def test_a_briefs_key_sessions_win_over_the_focus() -> None:
    brief = WeekBrief(keys=(KeyChoice("run_short_intervals"), KeyChoice("swim_long_intervals")))
    plain = replace(week_of_sports(), brief=brief)
    leaning = replace(plain, focus="bike")
    assert keys_of(leaning, 2) == ["run_short_intervals", "swim_long_intervals"]
    assert build_week(leaning) == build_week(plain)


def test_a_kept_key_session_counts_within_the_focus_choice() -> None:
    # Count 2 with a bike focus chooses the bike's short and the run's short; a kept run
    # short on Wednesday is one of them, so the count adds the ride alone.
    plain = week_of_sports(focus_on="bike")
    run = next(
        one
        for one in polarized().phase("build").key_sessions.templates
        if one.id == "run_short_intervals"
    )
    kept = sessions.key_session(run, 0, day=WEDNESDAY, start=time(18), snapshot=PACES)
    assert keys_of(replace(plain, kept=(kept,)), 2) == ["bike_short_intervals"]


# --- the test week -------------------------------------------------------------------------

# The cyclist of the test week: a window from 06:00 to 09:00 every day, any sport, the
# rest day Monday, the long ride Saturday, the Polarized file's base, a recovery week.
EVERY_DAY: dict[date, list[Window]] = {day: [window(time(6, 0), time(9, 0))] for day in DAYS}
WISHES = Preferences(long_ride_day="sat", rest_day="mon", easy_rides="outdoor")


def a_test_week(
    windows: dict[date, list[Window]] = EVERY_DAY,
    *,
    test: ThresholdTest | None = FTP_TEST,
    kept: tuple[PlannedSession, ...] = (),
    target: float = 250.0,
) -> WeekInputs:
    made = inputs(
        target=target,
        windows=windows,
        preferences=WISHES,
        snapshot=PACES,
        levels={},
        phase="base",
    )
    return replace(made, week=replace(made.week, kind="recovery"), test=test, kept=kept)


def held_tests(week: BuiltWeek, test: ThresholdTest = FTP_TEST) -> list[PlannedSession]:
    return [one for one in week.week.sessions if one.template_id == test.id]


def test_the_test_is_the_weeks_one_key_session_on_the_latest_day_the_first_pass_allows() -> None:
    # The first pass leaves the rest day (Monday) and the long ride's day (Saturday)
    # free: Tuesday to Friday and Sunday. Tried from the last, the test goes to Sunday.
    given = a_test_week()
    week = built(build_week(given), given)
    tests = held_tests(week)

    assert [(one.day, one.start) for one in tests] == [(SUNDAY, time(6, 0))]
    assert [one.template_id for one in week.week.sessions if one.key] == [FTP_TEST.id]
    assert tests[0].seconds == 81 * MINUTE
    assert focus.test_held(week.week.sessions, FTP_TEST)


def test_a_sunday_too_short_for_the_test_sends_it_to_the_day_before_in_the_first_pass() -> None:
    # Sunday's window lasts an hour, short of 81 minutes. Saturday is the long ride's
    # day, left out of the first pass, so the day before Sunday in it is Friday.
    windows = {**EVERY_DAY, SUNDAY: [window(time(6, 0), time(7, 0))]}
    given = a_test_week(windows)
    week = built(build_week(given), given)

    assert [one.day for one in held_tests(week)] == [DAYS[4]]


def test_with_no_window_long_enough_the_week_is_the_week_without_the_test() -> None:
    # Every window lasts 75 minutes, short of 81: the test cannot be placed.
    short = {day: [window(time(6, 0), time(7, 15))] for day in DAYS}
    given = a_test_week(short)
    answer = build_week(given)

    assert answer == build_week(replace(given, test=None))
    assert isinstance(answer, BuiltWeek)
    assert not focus.test_held(answer.week.sessions, FTP_TEST)


def test_a_test_the_snapshot_cannot_make_is_left_out() -> None:
    # No FTP: the week is refused as without the test, which reads nothing more.
    given = replace(a_test_week(), snapshot=replace(PACES, ftp=None))
    assert build_week(given) == build_week(replace(given, test=None))


def test_a_kept_session_that_is_the_test_is_the_weeks_test() -> None:
    kept = sessions.test_session(FTP_TEST, day=WEDNESDAY, start=time(6, 0), snapshot=PACES)
    given = a_test_week(kept=(kept,))
    answer = build_week(given)

    assert answer == build_week(replace(given, test=None))
    assert isinstance(answer, BuiltWeek)
    assert held_tests(answer) == [kept]


def test_the_test_week_holds_no_double_day() -> None:
    # The Norwegian file plans double days in its build weeks: wished on Tuesday and
    # Thursday, the test week holds its test and no two key sessions on a day.
    made = inputs(
        norwegian(),
        windows=EVERY_DAY,
        preferences=WISHES,
        snapshot=PACES,
        levels={},
        phase="build",
    )
    given = replace(made, doubles=("tue", "thu"), test=FTP_TEST)
    week = built(build_week(given), given)
    assert [one.template_id for one in week.week.sessions if one.key] == [FTP_TEST.id]


def test_latest_first_off_is_the_search_as_before() -> None:
    given = a_test_week()
    test = sessions.test_session(FTP_TEST, day=DAYS[0], start=time(0), snapshot=PACES)
    context = context_of(given)

    def placed(latest: bool | None = None) -> tuple[PlannedSession, ...] | None:
        if latest is None:
            return place_keys(
                (test,),
                week=given.week.week,
                phase=given.week.phase,
                context=context,
                preferences=WISHES,
            )
        return place_keys(
            (test,),
            week=given.week.week,
            phase=given.week.phase,
            context=context,
            preferences=WISHES,
            latest_first=latest,
        )

    # Tuesday is the first day of the first pass, Sunday its last.
    earliest = placed()
    assert placed(False) == earliest
    assert earliest is not None
    assert [one.day for one in earliest] == [DAYS[1]]
    latest = placed(True)
    assert latest is not None
    assert [one.day for one in latest] == [SUNDAY]


# --- each shipped file and each shipped test -----------------------------------------------

TRIATHLETES = (
    reference.TRIATHLETE,
    reference.PYRAMIDAL_TRIATHLETE,
    reference.NORWEGIAN_TRIATHLETE,
)


@pytest.mark.parametrize("athlete", TRIATHLETES, ids=lambda one: one.name)
@pytest.mark.parametrize("marker", ["ftp", "threshold_pace", "css"])
def test_a_test_week_of_the_reference_triathlete_holds_its_test(
    athlete: reference.Athlete, marker: str
) -> None:
    test = TESTS[marker]  # type: ignore[index]
    week = OutlineWeek(
        week=week_of(reference.FIRST_MONDAY),
        phase="base",
        kind="recovery",
        planned_days=7,
        target_load=300.0,
        set_by="progression",
    )
    given = WeekInputs(
        methodology=reference.methodology_of(athlete),
        week=week,
        windows=reference.windows_of(week, athlete),
        limits=athlete.limits,
        preferences=athlete.preferences,
        snapshot=athlete.snapshot,
        levels=athlete.levels,
        fitness_before=athlete.fitness,
        sports=athlete.sports,
        focus=test.sport,
        test=test,
    )
    answer = build_week(given)

    assert isinstance(answer, BuiltWeek), answer
    assert answer.week.sessions
    assert [one.template_id for one in answer.week.sessions if one.key] == [test.id]
    assert focus.test_held(answer.week.sessions, test)
    assert validate_week(answer.week, reference.context_of(given)) == []


def test_the_saturday_long_ride_stays_in_the_cyclists_test_week() -> None:
    given = a_test_week()
    week = built(build_week(given), given)
    assert any(one.reason == "long" and one.day == SATURDAY for one in week.week.sessions)
