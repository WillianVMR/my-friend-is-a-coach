"""The most load a week of each phase can carry: `app.planner.ceiling`.

The made-up file of `tests.methodology.documents`, and a made-up athlete who
rides easy on the trainer and has no LTHR: an FTP of 250 W and nothing else, so
the file's outdoor ride, by heart rate, is never used and one easy-ride
template is in play. The long ride on Saturday, Friday to rest. Every window is
invented. Levels name nothing, so the intervals stand at their first level.

What the made-up file gives, read from the file (spec 9.3); the loads come from
the functions that make the sessions (`key_session`, `fill_session`), which
have tests of their own:

- intervals at level 0: a 10 min warm-up, 3 x (3 min work + 2 min easy), a 5
  min cool-down: 30 min, 21 low and 9 high. Load 31.760...
- intervals at level 1: 4 x (3 min 30 s work + 2 min easy): 37 min, 23 low and
  14 high. Load 43.127...
- tempo: a 10 min warm-up, 20 min moderate, a 5 min cool-down: 35 min, 15 low
  and 20 moderate. Load 33.997... It is heavier than the intervals at level 0,
  and second in the file.
- the easy ride indoors: 45 min to 1 h 30 min, a steady 0.6 of FTP, all low: an
  hour's load is 0.6^2 x 100 = 36.
- every phase: low 60% to 80%, moderate 10% to 30%, high 5% to 20%; a week
  under 3 h is short and its zones may miss by 20 min; the base one key
  session, the others one or two; a long ride of at most 40% of the week once
  the week has three rides of the bike or more (1 / 0.4 = 2.5, up to 3); 36 h
  between key sessions; two sessions a day; a ramp of at most 4.

What the week builder does is its own (`app.planner.week`) and the comments
only follow it: the key sessions placed hardest first, at the earliest window
that keeps the rules, the first pass leaving Friday and Saturday free; the easy
riding searched from what the slots hold down by five minutes to the first
amount the checks pass; the long ride's slot first (Saturday's when it has
one, else the largest), then the largest slot of each other day without a key
session; the long ride as long as its most, the others' leasts and the long
ride's share allow, the rest handed out five minutes at a time to the shortest.
What the ceiling decides is worked out by hand: which starts and counts are
tried and which gives the most.

The distribution, worked out once for every test below, with K the key
sessions' minutes and E the easy riding's, the week T = K + E:
- a week of 3 h or more must have moderate at least 10% and high at least 5%,
  so a week with no moderate (intervals alone) or no high (tempo alone) must be
  short, under 180 min;
- in a short week low may be at most 80% of T + 20 min. With the intervals at
  level 0 alone, 21 + E <= 0.8 (30 + E) + 20, so E <= 115; with tempo alone,
  15 + E <= 0.8 (35 + E) + 20, so E <= 165; with both (65 min, 36 low, 20
  moderate, 9 high), 36 + E <= 0.8 (65 + E) + 20, so E <= 180;
- with both, a week of 180 min or more would need low 36 + E <= 0.8 (65 + E),
  E <= 80, which is under 115: so it too must be short.
"""

from dataclasses import replace
from datetime import date, time
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from app.athlete.availability import Limits, Weekday, Window
from app.athlete.preferences import Preferences
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PHASE_NAMES, PhaseName, Sport
from app.planner.ceiling import (
    CEILING_MONDAY,
    ceiling_inputs,
    ceilings,
    ceilings_on,
    heaviest,
    why_empty,
)
from app.planner.model import Snapshot
from app.planner.outline import OutlineWeek
from app.planner.sessions import fill_session, key_session
from app.planner.week import (
    BuiltWeek,
    Refusal,
    RefusalCase,
    WeekInputs,
    build_week,
    key_cycle,
    weeks_by_count,
)
from tests.planner.week_inputs import polarized
from tests.validation.weeks import DAYS, MONDAY, PACES, WEEK, methodology, set_rule

# The builder's week runs from Monday 23 to Sunday 29 November 2026
# (`tests.validation.weeks`).

INTERVALS = "bike_made_up_intervals"
TEMPO = "bike_made_up_tempo"
TRAINER = "bike_made_up_easy_trainer"

NO_LTHR = Snapshot(ftp=250.0, lthr=None)
ON_THE_TRAINER = Preferences(long_ride_day="sat", rest_day="fri", easy_rides="trainer")
NO_LIMIT = Limits(max_sessions_per_day=2, weekly_minutes_max=None)

Template = dict[Weekday, list[Window]]


def window(start: time, end: time) -> Window:
    return Window(start=start, end=end, sports=None)


# Small windows, each for any sport:
#   Monday     18:00 to 19:00    60 min
#   Wednesday  18:00 to 19:00    60 min
#   Saturday   08:00 to 09:30    90 min
#   Sunday     08:00 to 09:30    90 min
SMALL: Template = {
    "mon": [window(time(18, 0), time(19, 0))],
    "wed": [window(time(18, 0), time(19, 0))],
    "sat": [window(time(8, 0), time(9, 30))],
    "sun": [window(time(8, 0), time(9, 30))],
}

# Two windows of 90 min, Monday and Wednesday 18:00 to 19:30.
TWO: Template = {
    "mon": [window(time(18, 0), time(19, 30))],
    "wed": [window(time(18, 0), time(19, 30))],
}


def ceilings_of(
    loaded: LoadedMethodology,
    template: Template,
    *,
    limits: Limits = NO_LIMIT,
    snapshot: Snapshot = NO_LTHR,
    levels: dict[str, int] | None = None,
) -> dict[PhaseName, float]:
    return ceilings(
        methodology=loaded,
        template=template,
        limits=limits,
        preferences=ON_THE_TRAINER,
        snapshot=snapshot,
        levels=levels if levels is not None else {},
    )


def key_load(loaded: LoadedMethodology, template_id: str, level: int | None) -> float:
    """The planned load of a key session of the file, from `key_session`."""
    template = next(
        one for one in loaded.phase("build").key_sessions.templates if one.id == template_id
    )
    return key_session(template, level, day=MONDAY, start=time(0), snapshot=NO_LTHR).load


def easy_load(loaded: LoadedMethodology, minutes: int) -> float:
    """The planned load of an easy ride indoors of the file, from `fill_session`."""
    template = next(
        one for one in loaded.phase("build").fill_sessions.templates if one.id == TRAINER
    )
    return fill_session(template, minutes * 60, day=MONDAY, start=time(0), snapshot=NO_LTHR).load


# --- by hand ------------------------------------------------------------------------------


def test_the_ceilings_of_the_small_windows(tmp_path: Path) -> None:
    # The build, the peak and the taper of the made-up file are alike: one or
    # two key sessions. Starts: 0, the intervals, and 1, tempo. Counts: 2, 1.
    #
    # Two key sessions, from either start: tempo and the intervals. Tempo, the
    # heavier, goes first to Monday 18:00; the intervals to Wednesday 18:00,
    # 48 h later. The slots: Saturday 90, Sunday 90 (Monday's and
    # Wednesday's windows hold the key sessions). E is at most 110 (T = 175,
    # short): from 115 on T is 180 or more, which fails (above). 110 is laid
    # out as two rides: four rides of the bike, so none above 40% of 175 = 70;
    # Saturday 110 - 45 = 65, Sunday 45. One ride alone holds at most 70.
    #   Monday     18:00  tempo                     35 min  33.997
    #   Wednesday  18:00  intervals, level 0        30 min  31.760
    #   Saturday   08:00  easy ride, the long ride  65 min  39.0
    #   Sunday     08:00  easy ride                 45 min  27.0
    #   load 33.997 + 31.760 + 39 + 27 = 131.757
    # One key session, on Monday 18:00; the slots Saturday 90, Sunday 90 and
    # Wednesday 60.
    #   The intervals: E at most 115 (above), and under 150 for a short week.
    #   115 cannot be laid out: one ride holds at most 90; two, three rides of
    #   the bike, at most 40% of 145 = 58 -> 55 each, 110; three rides need
    #   45 + 45 beside the long ride's 25, under its least. 110 is Saturday 55
    #   and Sunday 55 (40% of 140 = 56). Load 31.760 + 66 = 97.760.
    #   Tempo: E at most 165 (above), and under 145 for a short week: 140,
    #   Saturday 70 and Sunday 70 (40% of 175 = 70). Load 33.997 + 84 = 117.997.
    # So the build's, the peak's and the taper's ceiling is 131.757, two key
    # sessions; the base allows one: tempo's 117.997.
    loaded = methodology(tmp_path)

    found = ceilings_of(loaded, SMALL)

    two_keys = (
        key_load(loaded, TEMPO, None)
        + key_load(loaded, INTERVALS, 0)
        + easy_load(loaded, 65)
        + easy_load(loaded, 45)
    )
    tempo_alone = key_load(loaded, TEMPO, None) + easy_load(loaded, 70) + easy_load(loaded, 70)
    assert found == pytest.approx(
        {"base": tempo_alone, "build": two_keys, "peak": two_keys, "taper": two_keys}, abs=1e-9
    )
    assert two_keys == pytest.approx(131.757, abs=1e-3)
    assert tempo_alone == pytest.approx(117.997, abs=1e-3)


def test_the_largest_is_taken_over_the_starts(tmp_path: Path) -> None:
    # The base: one key session a week, so each start gives one week. The two
    # windows: the key session on Monday 18:00, Wednesday a slot of 90, one
    # ride of 90 (two rides of the bike: no share to keep).
    #   Start 0, the intervals at level 0: T = 120, short, low 21 + 90 = 111
    #   at most 0.8 x 120 + 20 = 116. Load 31.760 + 54 = 85.760.
    #   Start 1, tempo: T = 125, low 15 + 90 = 105 at most 120. Load 33.997 +
    #   54 = 87.997.
    # The second template is the heavier, and its week is the ceiling.
    loaded = methodology(tmp_path)

    found = ceilings_of(loaded, TWO)

    assert found["base"] == pytest.approx(
        key_load(loaded, TEMPO, None) + easy_load(loaded, 90), abs=1e-9
    )
    assert found["base"] == pytest.approx(87.997, abs=1e-3)


def test_with_the_first_template_the_heavier_its_week_is_the_ceiling(tmp_path: Path) -> None:
    # The intervals at level 1, 43.127, are heavier than tempo: start 0. T =
    # 37 + 90 = 127, low 23 + 90 = 113 at most 0.8 x 127 + 20 = 121.6, high 14
    # at most 0.2 x 127 + 20. Load 43.127 + 54 = 97.127.
    loaded = methodology(tmp_path)

    found = ceilings_of(loaded, TWO, levels={INTERVALS: 1})

    assert found["base"] == pytest.approx(
        key_load(loaded, INTERVALS, 1) + easy_load(loaded, 90), abs=1e-9
    )


def test_the_largest_is_taken_over_the_counts(tmp_path: Path) -> None:
    # The build, the two windows. Two key sessions take both windows: tempo on
    # Monday, the intervals on Wednesday, no slot left. 65 min, short: low 36
    # at most 0.8 x 65 + 20, moderate 20 at most 0.3 x 65 + 20, high 9 at least
    # 0.05 x 65 - 20. Load 33.997 + 31.760 = 65.757.
    # One key session leaves Wednesday for a ride of 90: 85.760 or 87.997
    # (above). The week of fewer key sessions carries more.
    loaded = methodology(tmp_path)

    found = ceilings_of(loaded, TWO)

    assert found["build"] == pytest.approx(
        key_load(loaded, TEMPO, None) + easy_load(loaded, 90), abs=1e-9
    )
    assert found["build"] > key_load(loaded, TEMPO, None) + key_load(loaded, INTERVALS, 0)


def test_the_ramp_does_not_bind(tmp_path: Path) -> None:
    # A ramp of at most 0.1. At a fitness of 0 a week's gain is at least a
    # day's load times a (1 - a)^6 = 0.0204 (spec 8.6, a = 1 - e^(-1/42)), and
    # every week holds a key session of 31.760 or more: a gain of 0.648 or
    # more. So no week with a target passes, but the ceilings are those of the
    # file's own ramp (the first test).
    loaded = methodology(tmp_path, lambda data: set_rule(data, "max_fitness_ramp_per_week", 0.1))
    usual = methodology(tmp_path)

    found = ceilings_of(loaded, SMALL)

    assert found == pytest.approx(ceilings_of(usual, SMALL), abs=1e-9)
    assert found["build"] == pytest.approx(131.757, abs=1e-3)
    refused = build_week(
        WeekInputs(
            methodology=loaded,
            week=OutlineWeek(WEEK, "build", "build", 7, 1_000.0, "progression"),
            windows=dated(SMALL),
            limits=NO_LIMIT,
            preferences=ON_THE_TRAINER,
            snapshot=NO_LTHR,
            levels={},
            fitness_before=0.0,
        )
    )
    assert isinstance(refused, Refusal)
    assert refused.case == "no_week_passes"
    assert "W-RAMP" in refused.broken


def test_the_weekly_hours_bind(tmp_path: Path) -> None:
    # At most 2 h, 120 min. Two key sessions, 65 min, leave 55: the top. 55 and
    # 50 cannot be laid out (one ride at most 40% of 120 or 115, 45; two need
    # the long ride's least beside 45); 45 is one ride over 40% of 110 = 44;
    # under 45 no ride. No easy riding: 65.757 (above).
    # One key session: the intervals leave 90, one ride on Saturday (two rides
    # of the bike, no share), T = 120: low 111 at most 116. Load 31.760 + 54
    # = 85.760. Tempo leaves 85: Saturday 85, T = 120, low 100. Load 33.997 +
    # 51 = 84.997. The ceiling: 85.760, the intervals' week.
    loaded = methodology(tmp_path)

    found = ceilings_of(
        loaded, SMALL, limits=Limits(max_sessions_per_day=2, weekly_minutes_max=120)
    )

    assert found["build"] == pytest.approx(
        key_load(loaded, INTERVALS, 0) + easy_load(loaded, 90), abs=1e-9
    )
    assert found["build"] == pytest.approx(85.760, abs=1e-3)


def test_a_phase_with_other_bounds_has_its_own_ceiling(tmp_path: Path) -> None:
    # The first test: the base allows one key session, 117.997; the build two,
    # 131.757.
    found = ceilings_of(methodology(tmp_path), SMALL)

    assert found["base"] == pytest.approx(117.997, abs=1e-3)
    assert found["build"] == pytest.approx(131.757, abs=1e-3)


# --- nothing builds ---------------------------------------------------------------------


def test_no_window_gives_no_load_in_any_phase(tmp_path: Path) -> None:
    found = ceilings_of(methodology(tmp_path), {})

    assert found == dict.fromkeys(PHASE_NAMES, 0.0)


def test_no_ftp_gives_no_load_in_any_phase(tmp_path: Path) -> None:
    found = ceilings_of(methodology(tmp_path), SMALL, snapshot=Snapshot(ftp=None, lthr=None))

    assert found == dict.fromkeys(PHASE_NAMES, 0.0)


# --- the answer ---------------------------------------------------------------------------


def test_every_phase_in_order(tmp_path: Path) -> None:
    found = ceilings_of(methodology(tmp_path), SMALL)

    assert list(found) == list(PHASE_NAMES)


def test_the_monday_does_not_change_the_answer(tmp_path: Path) -> None:
    loaded = methodology(tmp_path)
    given: dict[str, Any] = {
        "methodology": loaded,
        "template": SMALL,
        "limits": NO_LIMIT,
        "preferences": ON_THE_TRAINER,
        "snapshot": NO_LTHR,
        "levels": {},
    }

    one = ceilings_on(date(2027, 3, 1), **given)
    other = ceilings_on(date(2031, 10, 6), **given)

    assert date(2027, 3, 1).weekday() == date(2031, 10, 6).weekday() == 0
    assert one == other
    assert one["build"] == pytest.approx(131.757, abs=1e-3)
    assert ceilings(**given) == one
    assert CEILING_MONDAY.weekday() == 0


def test_a_day_that_is_not_a_monday_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Monday"):
        ceilings_on(
            date(2027, 3, 2),
            methodology=methodology(tmp_path),
            template=SMALL,
            limits=NO_LIMIT,
            preferences=ON_THE_TRAINER,
            snapshot=NO_LTHR,
            levels={},
        )


def test_the_same_inputs_give_an_equal_answer(tmp_path: Path) -> None:
    loaded = methodology(tmp_path)

    assert ceilings_of(loaded, SMALL) == ceilings_of(loaded, SMALL)


def test_the_target_the_week_carries_is_not_read(tmp_path: Path) -> None:
    # The ceiling's week carries a target of 0.0, kind and set_by of no
    # meaning: the target is given as None. Another target, kind and set_by
    # give the same heaviest week.
    given = ceiling_inputs(
        "build",
        monday=CEILING_MONDAY,
        methodology=methodology(tmp_path),
        template=SMALL,
        limits=NO_LIMIT,
        preferences=ON_THE_TRAINER,
        snapshot=NO_LTHR,
        levels={},
    )
    other = replace(
        given, week=replace(given.week, target_load=40.0, kind="recovery", set_by="ramp")
    )

    assert given.week.target_load == 0.0
    assert heaviest(other) == heaviest(given)
    assert heaviest(given) == pytest.approx(131.757, abs=1e-3)


# --- against the builder ------------------------------------------------------------------


def dated(template: Template) -> dict[date, list[Window]]:
    """The template's windows on the days of the week of 23 November 2026."""
    names: list[Weekday] = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    return {day: template.get(name, []) for day, name in zip(DAYS, names, strict=True)}


@pytest.mark.parametrize("target", [1_000.0, 100.0, 10.0])
@pytest.mark.parametrize("fitness", [0.0, 20.0, 40.0])
def test_a_week_the_builder_makes_is_never_heavier_than_its_ceiling(
    tmp_path: Path, target: float, fitness: float
) -> None:
    # The build's ceiling with the small windows is 131.757 (the first test).
    # A target of 1,000 is far above it; 100 is under it; 10 is under every
    # key session, so a week is marked above its target.
    loaded = methodology(tmp_path)
    ceiling = ceilings_of(loaded, SMALL)["build"]

    answer = build_week(
        WeekInputs(
            methodology=loaded,
            week=OutlineWeek(WEEK, "build", "build", 7, target, "progression"),
            windows=dated(SMALL),
            limits=NO_LIMIT,
            preferences=ON_THE_TRAINER,
            snapshot=NO_LTHR,
            levels={},
            fitness_before=fitness,
        )
    )

    assert isinstance(answer, BuiltWeek), answer
    assert answer.load <= ceiling + 1e-9
    assert answer.above_target is (target == 10.0)


# --- why a ceiling is 0 -------------------------------------------------------------------

# Windows of 20 minutes, each for any sport, on every weekday: shorter than the
# made-up file's shortest key session, the intervals at level 0 (10 + 3 x (3 +
# 2) + 5 = 30 min), and than the least of its easy ride indoors, 45 min.
TOO_SHORT: Template = {
    name: [window(time(18, 0), time(18, 20))]
    for name in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
}


def why_empty_of(
    loaded: LoadedMethodology,
    phase: PhaseName,
    template: Template,
    *,
    snapshot: Snapshot = NO_LTHR,
) -> Refusal | None:
    return why_empty(
        phase,
        methodology=loaded,
        template=template,
        limits=NO_LIMIT,
        preferences=ON_THE_TRAINER,
        snapshot=snapshot,
        levels={},
    )


def test_a_phase_whose_windows_hold_no_key_session_says_so(tmp_path: Path) -> None:
    # The build asks for one or two key sessions, and no window of 20 minutes
    # holds the shortest of them, 30 minutes: no count has a week, and the
    # least, one, cannot be placed with no window as long as it.
    loaded = methodology(tmp_path)
    assert ceilings_of(loaded, TOO_SHORT)["build"] == 0.0

    answer = why_empty_of(loaded, "build", TOO_SHORT)

    assert answer == Refusal(
        case="no_window_for_a_key_session",
        sentence="No window of the week is long enough for a key session.",
        broken=(),
    )


def test_a_phase_with_no_ftp_says_so(tmp_path: Path) -> None:
    # The small windows build a week of 131.757 in the build with an FTP (the
    # first test); with none every week is refused for it, before anything else.
    loaded = methodology(tmp_path)
    no_ftp = Snapshot(ftp=None, lthr=None)
    assert ceilings_of(loaded, SMALL, snapshot=no_ftp)["build"] == 0.0

    answer = why_empty_of(loaded, "build", SMALL, snapshot=no_ftp)

    assert answer == Refusal(
        case="no_ftp", sentence="A week cannot be planned without an FTP.", broken=()
    )


def test_a_phase_whose_only_week_is_empty_has_no_refusal(tmp_path: Path) -> None:
    # A base that asks for no key session (a least and a most of 0, with the
    # bike's most at 0 too) and windows of 20 minutes, where no easy ride of 45
    # minutes or more fits: the one count tried is 0, the slots hold nothing,
    # and the week of no session passes every check (W-DIST has no time to
    # judge, W-KEYS asks for none). Its load is 0, so the ceiling is 0.0, but
    # the builder makes a week: there is no refusal to give.
    def no_keys_in_the_base(data: dict[str, Any]) -> None:
        data["phases"]["base"]["key_sessions"] = {
            "per_week": {"min": 0, "max": 0},
            "per_sport_max": {"bike": 0},
        }

    loaded = methodology(tmp_path, no_keys_in_the_base)
    assert ceilings_of(loaded, TOO_SHORT)["base"] == 0.0

    answer = why_empty_of(loaded, "base", TOO_SHORT)

    assert answer is None
    week = build_week(
        ceiling_inputs(
            "base",
            monday=CEILING_MONDAY,
            methodology=loaded,
            template=TOO_SHORT,
            limits=NO_LIMIT,
            preferences=ON_THE_TRAINER,
            snapshot=NO_LTHR,
            levels={},
        )
    )
    assert isinstance(week, BuiltWeek)
    assert week.week.sessions == ()
    # The build of the same file still asks for a key session, and says why
    # it has none.
    build = why_empty_of(loaded, "build", TOO_SHORT)
    assert build is not None
    assert build.case == "no_window_for_a_key_session"


def test_a_phase_with_a_week_above_zero_answers_none(tmp_path: Path) -> None:
    # Meant for a phase whose ceiling is 0.0; asked about one that builds a
    # week of 131.757 (the first test), it answers None and does not raise.
    assert why_empty_of(methodology(tmp_path), "build", SMALL) is None


# --- several sports (step 9 of stage 3) ----------------------------------------------------

# The shipped Polarized file, an athlete with every threshold (`PACES`: an FTP of
# 250 W, an LTHR of 160 bpm, a threshold pace of 270 s/km and a CSS of 100 s/100 m),
# Monday to rest, the long ride on Saturday, easy rides outdoors, no weekly limit.
# One window a day, each for any sport:
#   Tuesday to Friday  06:00 to 07:30    90 min
#   Saturday           08:00 to 12:00   240 min
#   Sunday             08:00 to 11:00   180 min
EVERY: tuple[Sport, ...] = ("bike", "run", "swim")
SIX_WINDOWS: Template = {
    "tue": [window(time(6, 0), time(7, 30))],
    "wed": [window(time(6, 0), time(7, 30))],
    "thu": [window(time(6, 0), time(7, 30))],
    "fri": [window(time(6, 0), time(7, 30))],
    "sat": [window(time(8, 0), time(12, 0))],
    "sun": [window(time(8, 0), time(11, 0))],
}
TRIATHLETE_WISHES = Preferences(long_ride_day="sat", rest_day="mon", easy_rides="outdoor")


def triathlete_ceilings(
    snapshot: Snapshot, sports: tuple[Sport, ...] | None = None
) -> dict[PhaseName, float]:
    """The ceilings of the triathlete, with `sports` given only when not None."""
    if sports is None:
        return ceilings(
            methodology=polarized(),
            template=SIX_WINDOWS,
            limits=NO_LIMIT,
            preferences=TRIATHLETE_WISHES,
            snapshot=snapshot,
            levels={},
        )
    return ceilings(
        methodology=polarized(),
        template=SIX_WINDOWS,
        limits=NO_LIMIT,
        preferences=TRIATHLETE_WISHES,
        snapshot=snapshot,
        levels={},
        sports=sports,
    )


def triathlete_week(phase: PhaseName, snapshot: Snapshot, sports: tuple[Sport, ...]) -> WeekInputs:
    return ceiling_inputs(
        phase,
        monday=CEILING_MONDAY,
        methodology=polarized(),
        template=SIX_WINDOWS,
        limits=NO_LIMIT,
        preferences=TRIATHLETE_WISHES,
        snapshot=snapshot,
        levels={},
        sports=sports,
    )


def heaviest_week(phase: PhaseName, sports: tuple[Sport, ...], snapshot: Snapshot) -> BuiltWeek:
    """The heaviest week `weeks_by_count` builds over every start of the cycle and every
    count, worked out here apart from `heaviest`."""
    given = triathlete_week(phase, snapshot, sports)
    weeks = []
    for first in range(len(key_cycle(given.methodology.phase(phase), sports))):
        answer = weeks_by_count(given, target=None, judge_ramp=False, first=first)
        assert not isinstance(answer, Refusal)
        weeks += [one.built for one in answer if one.built is not None]
    return max(weeks, key=lambda one: one.load)


@pytest.mark.parametrize("phase", PHASE_NAMES)
def test_the_ceiling_of_three_sports_is_their_heaviest_week(phase: PhaseName) -> None:
    found = triathlete_ceilings(PACES, EVERY)
    week = heaviest_week(phase, EVERY, PACES)

    assert found[phase] == week.load
    assert found[phase] == heaviest(triathlete_week(phase, PACES, EVERY))
    # Six windows, one a day from Tuesday to Sunday, and a window is taken once:
    # at most six sessions, and the heaviest week has all six, of the three sports.
    sessions = week.week.sessions
    assert len(sessions) == 6
    assert sorted({one.day.strftime("%a") for one in sessions}) == sorted(
        ["Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    )
    assert {one.sport for one in sessions} == set(EVERY)


def test_the_ceiling_of_the_bike_alone_is_unchanged_by_saying_so() -> None:
    # The bike alone is the default: saying it changes nothing, and its heaviest
    # week holds rides alone.
    alone = triathlete_ceilings(PACES)

    assert triathlete_ceilings(PACES, ("bike",)) == alone
    for phase in PHASE_NAMES:
        week = heaviest_week(phase, ("bike",), PACES)
        assert alone[phase] == week.load
        assert {one.sport for one in week.week.sessions} == {"bike"}


@pytest.mark.parametrize(
    ("sports", "snapshot", "case", "sentence"),
    [
        (
            ("bike", "run"),
            replace(PACES, threshold_pace=None),
            "no_threshold_pace",
            "A week with runs cannot be planned without a threshold pace.",
        ),
        (
            ("swim",),
            replace(PACES, css=None),
            "no_css",
            "A week with swims cannot be planned without a CSS.",
        ),
    ],
)
def test_a_run_or_swim_threshold_missing_is_why_every_ceiling_is_zero(
    sports: tuple[Sport, ...], snapshot: Snapshot, case: RefusalCase, sentence: str
) -> None:
    found = triathlete_ceilings(snapshot, sports)

    assert found == dict.fromkeys(PHASE_NAMES, 0.0)
    for phase in PHASE_NAMES:
        reason = why_empty(
            phase,
            methodology=polarized(),
            template=SIX_WINDOWS,
            limits=NO_LIMIT,
            preferences=TRIATHLETE_WISHES,
            snapshot=snapshot,
            levels={},
            sports=sports,
        )
        assert reason == Refusal(case=case, sentence=sentence, broken=())


# --- the athlete's own split (events, stage 3) ----------------------------------------

# 20 %, 20 % and 60 % of the bike, the run and the swim.
TOWARD_THE_SWIM: dict[Sport, Fraction] = {
    "bike": Fraction(1, 5),
    "run": Fraction(1, 5),
    "swim": Fraction(3, 5),
}


@pytest.mark.parametrize("phase", PHASE_NAMES)
def test_the_ceiling_with_the_athletes_split_is_the_heaviest_week_built_with_it(
    phase: PhaseName,
) -> None:
    # The ceiling's week carries the split, and the ceiling is the heaviest week the
    # builder makes with it, worked out here apart from `heaviest`.
    given = replace(triathlete_week(phase, PACES, EVERY), shares=TOWARD_THE_SWIM)
    weeks = []
    for first in range(len(key_cycle(given.methodology.phase(phase), EVERY))):
        answer = weeks_by_count(given, target=None, judge_ramp=False, first=first)
        assert not isinstance(answer, Refusal)
        weeks += [one.built.load for one in answer if one.built is not None]

    found = ceilings(
        methodology=polarized(),
        template=SIX_WINDOWS,
        limits=NO_LIMIT,
        preferences=TRIATHLETE_WISHES,
        snapshot=PACES,
        levels={},
        sports=EVERY,
        shares=TOWARD_THE_SWIM,
    )

    assert found[phase] == max(weeks)
    assert (
        ceiling_inputs(
            phase,
            monday=CEILING_MONDAY,
            methodology=polarized(),
            template=SIX_WINDOWS,
            limits=NO_LIMIT,
            preferences=TRIATHLETE_WISHES,
            snapshot=PACES,
            levels={},
            sports=EVERY,
            shares=TOWARD_THE_SWIM,
        )
        == given
    )


def test_the_default_shares_as_the_athletes_give_the_ceilings_none_gives() -> None:
    # 50 %, 30 % and 20 % are `SHARES` itself.
    default: dict[Sport, Fraction] = {
        "bike": Fraction(1, 2),
        "run": Fraction(3, 10),
        "swim": Fraction(1, 5),
    }

    assert triathlete_ceilings(PACES, EVERY) == ceilings(
        methodology=polarized(),
        template=SIX_WINDOWS,
        limits=NO_LIMIT,
        preferences=TRIATHLETE_WISHES,
        snapshot=PACES,
        levels={},
        sports=EVERY,
        shares=default,
    )


def test_every_way_into_the_ceilings_holds_the_split_to_the_week() -> None:
    # Shares of the bike and the run alone, for a week of three sports: each function
    # gives them to the week it builds, which refuses them.
    shares: dict[Sport, Fraction] = {"bike": Fraction(1, 2), "run": Fraction(1, 2)}
    rest: dict[str, Any] = {
        "methodology": polarized(),
        "template": SIX_WINDOWS,
        "limits": NO_LIMIT,
        "preferences": TRIATHLETE_WISHES,
        "snapshot": PACES,
        "levels": {},
        "sports": EVERY,
        "shares": shares,
    }
    with pytest.raises(ValueError, match="every sport of the week"):
        ceiling_inputs("build", monday=CEILING_MONDAY, **rest)
    with pytest.raises(ValueError, match="every sport of the week"):
        ceilings(**rest)
    with pytest.raises(ValueError, match="every sport of the week"):
        ceilings_on(CEILING_MONDAY, **rest)
    with pytest.raises(ValueError, match="every sport of the week"):
        why_empty("build", **rest)
