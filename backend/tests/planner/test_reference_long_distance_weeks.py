"""The reference weeks of the two triathletes on Long distance (spec 11.3; long distance,
stage 3): `tests.planner.reference`, `LONG_DISTANCE_HALF_TRIATHLETE` and
`LONG_DISTANCE_FULL_TRIATHLETE`.

Both are the made-up triathlete, planned with the Long distance file
(`long_distance.yaml`) with no levels named, so every key template stands at its
first level, each for a triathlon of a named distance: the half and the full. The
full's athlete has her Wednesday window 06:00 to 08:00 in place of 06:00 to 07:30,
since the full's long key run lasts 1 h 45 min at its first level and her long
run's day is Wednesday.

The file's taper lasts 2 weeks, its peak 8 and its build 4, so their plans start on
Monday 9 November 2026, 20 weeks before the event's week of 22 March 2027, and the
base takes the 6 weeks left. Its cycle is 3 build weeks and 1 recovery week, counted
back from the taper: the week n weeks before the taper is a recovery week when n is
a multiple of 4. So the peak (n = 8 to 1) opens on a recovery week, n = 8, and so does
the build phase, n = 12; the base holds the recovery week n = 16. The build week before
a recovery week that the reference weeks start from is the build phase's last, 11
January, and its recovery week is the peak's first, 18 January. Their reference weeks
are that build week, that recovery week, the peak's next three weeks (so the peak's
first four weeks are all among them), the taper's first week and the event's week.

Every fact below is worked out from the athletes, the file and the rules, or, where
it says so, pinned by hand from the weeks the athlete reviews.
"""

import json
from datetime import date, time
from functools import cache
from typing import Any

import pytest

from app.methodology.schema import KeyTemplate
from app.planner.model import PlannedSession
from app.planner.week import BuiltWeek
from app.validation.week import ON_THE_BOUND, is_long, long_key_ids, validate_week
from tests.planner.reference import (
    ATHLETES,
    EVENT_DAY,
    LONG_DISTANCE_FIRST_MONDAY,
    LONG_DISTANCE_FULL_FIXTURE,
    LONG_DISTANCE_FULL_TRIATHLETE,
    LONG_DISTANCE_HALF_FIXTURE,
    LONG_DISTANCE_HALF_TRIATHLETE,
    TRIATHLETE,
    Athlete,
    Planned,
    context_of,
    fixture,
    methodology_of,
    plan,
    reference_weeks,
)
from tests.planner.test_reference_weeks import differences

MINUTE = 60
BOTH = (LONG_DISTANCE_HALF_TRIATHLETE, LONG_DISTANCE_FULL_TRIATHLETE)
BY_DISTANCE = pytest.mark.parametrize("athlete", BOTH, ids=["half", "full"])
FIXTURES = {
    LONG_DISTANCE_HALF_TRIATHLETE: LONG_DISTANCE_HALF_FIXTURE,
    LONG_DISTANCE_FULL_TRIATHLETE: LONG_DISTANCE_FULL_FIXTURE,
}

# The outline's 20 weeks by the rule above: phase and kind, from 9 November 2026.
OUTLINE = (
    *(("base", kind) for kind in ("build", "build", "recovery", "build", "build", "build")),
    *(("build", kind) for kind in ("recovery", "build", "build", "build")),
    *(("peak", kind) for kind in ("recovery", "build", "build", "build") * 2),
    ("taper", "taper"),
    ("taper", "taper"),
)
REFERENCE_WEEKS = [
    ("build", date(2027, 1, 11), "build", "build"),
    ("recovery", date(2027, 1, 18), "peak", "recovery"),
    ("peak", date(2027, 1, 25), "peak", "build"),
    ("peak", date(2027, 2, 1), "peak", "build"),
    ("peak", date(2027, 2, 8), "peak", "build"),
    ("taper", date(2027, 3, 15), "taper", "taper"),
    ("event", date(2027, 3, 22), "taper", "taper"),
]

# Where each fixture week's long key session stands, pinned by hand from the weeks: its
# template and its day. The half's long key ride stands on Sunday in the week of 1
# February, not on Saturday, her long ride's day: the week before ends with a key
# session on Sunday, and with the ride held to Saturday only two key sessions fit (the
# measurement M4, point 1). The full's long key run fits her Wednesday window of 2 hours.
LONG_KEYS: dict[Athlete, dict[date, tuple[tuple[str, date], ...]]] = {
    LONG_DISTANCE_HALF_TRIATHLETE: {
        date(2027, 1, 11): (),
        date(2027, 1, 18): (("bike_half_durability", date(2027, 1, 23)),),
        date(2027, 1, 25): (("run_half_durability", date(2027, 1, 27)),),
        date(2027, 2, 1): (("bike_half_durability", date(2027, 2, 7)),),
        date(2027, 2, 8): (("run_half_durability", date(2027, 2, 10)),),
        date(2027, 3, 15): (),
        date(2027, 3, 22): (),
    },
    LONG_DISTANCE_FULL_TRIATHLETE: {
        date(2027, 1, 11): (),
        date(2027, 1, 18): (("bike_full_durability", date(2027, 1, 23)),),
        date(2027, 1, 25): (("run_full_durability", date(2027, 1, 27)),),
        date(2027, 2, 1): (("bike_full_durability", date(2027, 2, 6)),),
        date(2027, 2, 8): (("run_full_durability", date(2027, 2, 10)),),
        date(2027, 3, 15): (),
        date(2027, 3, 22): (),
    },
}
# The weekdays of her long ride and her long run: Saturday and Wednesday.
LONG_DAYS = {"bike": 5, "run": 2}

# The keys a session of a week of several sports writes, of which a step's own keys
# are not among: nothing new for a long key session.
SESSION_KEYS = {
    "date",
    "weekday",
    "start",
    "sport",
    "template_id",
    "level",
    "environment",
    "minutes",
    "reason",
    "load",
    "steps",
}


@cache
def weeks(athlete: Athlete) -> tuple[Planned, ...]:
    return reference_weeks(athlete)


def built_of(planned: Planned) -> BuiltWeek:
    assert isinstance(planned.answer, BuiltWeek), planned.answer
    return planned.answer


def sessions_of(planned: Planned) -> tuple[PlannedSession, ...]:
    return built_of(planned).week.sessions


def template_of(athlete: Athlete, planned: Planned, session: PlannedSession) -> KeyTemplate:
    phase = methodology_of(athlete).phase(planned.outline_week.phase)
    return next(one for one in phase.key_sessions.templates if one.id == session.template_id)


def stored(athlete: Athlete) -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads(FIXTURES[athlete].read_text(encoding="utf-8"))
    return data


def _seconds(moment: time) -> int:
    return moment.hour * 3_600 + moment.minute * 60


# --- the athletes ------------------------------------------------------------------------


def test_the_half_athlete_is_the_triathlete_on_long_distance_with_no_levels() -> None:
    athlete = LONG_DISTANCE_HALF_TRIATHLETE
    assert methodology_of(athlete).methodology.id == "long_distance"
    assert athlete.levels == {}
    assert athlete.distance == "half"
    assert athlete.first_monday == LONG_DISTANCE_FIRST_MONDAY == date(2026, 11, 9)
    for field in (
        "snapshot",
        "template",
        "limits",
        "preferences",
        "sports",
        "reference_load",
        "fitness",
        "doubles",
        "events",
    ):
        assert getattr(athlete, field) == getattr(TRIATHLETE, field), field


def test_the_full_athlete_is_the_half_athlete_for_a_full_with_a_longer_wednesday() -> None:
    half, full = LONG_DISTANCE_HALF_TRIATHLETE, LONG_DISTANCE_FULL_TRIATHLETE
    assert full.distance == "full"
    for field in (
        "snapshot",
        "limits",
        "preferences",
        "levels",
        "sports",
        "reference_load",
        "fitness",
        "file",
        "first_monday",
        "doubles",
        "events",
    ):
        assert getattr(full, field) == getattr(half, field), field
    assert {day: windows for day, windows in full.template.items() if day != "wed"} == {
        day: windows for day, windows in half.template.items() if day != "wed"
    }
    (wednesday,) = full.template["wed"]
    assert (wednesday.start, wednesday.end, wednesday.sports) == (time(6, 0), time(8, 0), None)
    # Her long run's day is Wednesday, and the full's long key run lasts 105 minutes
    # at its first level, longer than the triathlete's 90 minutes on that day.
    assert full.preferences.long_run_day == "wed"
    (run_long,) = (
        one
        for one in methodology_of(full).phase("peak").key_sessions.templates
        if one.id == "run_full_durability"
    )
    assert run_long.long


def test_the_others_name_no_distance_and_start_on_the_first_monday() -> None:
    # After the two with double days and before the triathlete with events, the
    # triathlete with a marker goal, the triathlete with a season of two A events, the
    # triathlete with an A event and a marker goal and the triathlete with a benchmark
    # series (step B4).
    assert len(ATHLETES) == 16
    assert ATHLETES[-5].name == "triathlete with events"
    assert ATHLETES[-4].name == "triathlete with a marker goal"
    assert ATHLETES[-3].name == "triathlete with a season of two A events"
    assert ATHLETES[-2].name == "triathlete with an A event and a marker goal"
    assert ATHLETES[-1].name == "triathlete with a benchmark series"
    assert ATHLETES[-7:-5] == BOTH
    for athlete in ATHLETES:
        if athlete not in BOTH:
            assert athlete.distance is None
            assert athlete.first_monday is None


# --- the plan ----------------------------------------------------------------------------


@BY_DISTANCE
def test_the_outline_has_every_phase_whole_and_the_cycle_counted_back(athlete: Athlete) -> None:
    planned = plan(athlete)
    assert len(planned) == 20
    assert planned[0].outline_week.week.first_day == LONG_DISTANCE_FIRST_MONDAY
    assert planned[-1].outline_week.week.first_day == date(2027, 3, 22)
    assert tuple((one.outline_week.phase, one.outline_week.kind) for one in planned) == OUTLINE
    assert [one.outline_week.planned_days for one in planned] == [7] * 19 + [6]


@BY_DISTANCE
def test_the_reference_weeks_are_the_three_the_peaks_first_four_and_the_tapers_first(
    athlete: Athlete,
) -> None:
    assert [
        (one.which, one.outline_week.week.first_day, one.outline_week.phase, one.outline_week.kind)
        for one in weeks(athlete)
    ] == REFERENCE_WEEKS


@BY_DISTANCE
def test_every_week_is_planned_with_the_file_and_the_distance_for_the_three_sports(
    athlete: Athlete,
) -> None:
    for one in plan(athlete):
        assert one.inputs.methodology is methodology_of(athlete)
        assert one.inputs.sports == ("bike", "run", "swim")
        assert one.inputs.distance == athlete.distance


@BY_DISTANCE
def test_every_week_of_the_plan_passes_the_checks_in_the_context_it_was_built_in(
    athlete: Athlete,
) -> None:
    # `plan` raises on a refused week, so none of the 20 is refused.
    for one in plan(athlete):
        assert validate_week(built_of(one).week, context_of(one.inputs)) == []


@BY_DISTANCE
def test_in_the_peak_and_the_taper_every_key_session_is_of_the_plans_family_and_none_high(
    athlete: Athlete,
) -> None:
    found = 0
    for planned in plan(athlete):
        if planned.outline_week.phase not in ("peak", "taper"):
            continue
        for one in sessions_of(planned):
            if one.key:
                template = template_of(athlete, planned, one)
                assert template.distance == athlete.distance, (one.day, one.template_id)
                assert template.category != "high", (one.day, one.template_id)
                found += 1
    assert found > 0


@BY_DISTANCE
def test_before_the_peak_every_key_session_is_of_the_general_templates(athlete: Athlete) -> None:
    for planned in plan(athlete):
        if planned.outline_week.phase in ("base", "build"):
            for one in sessions_of(planned):
                if one.key:
                    assert template_of(athlete, planned, one).distance is None


@BY_DISTANCE
def test_every_key_session_stands_at_its_first_level(athlete: Athlete) -> None:
    for planned in plan(athlete):
        for one in sessions_of(planned):
            if one.key:
                assert one.level == 0, (one.day, one.template_id)


@BY_DISTANCE
def test_at_most_one_long_session_a_sport_a_week(athlete: Athlete) -> None:
    for planned in plan(athlete):
        ids = long_key_ids(methodology_of(athlete).phase(planned.outline_week.phase))
        for sport in athlete.sports:
            longs = [
                one for one in sessions_of(planned) if one.sport == sport and is_long(one, ids)
            ]
            assert len(longs) <= 1, (planned.outline_week.week.first_day, sport)


@BY_DISTANCE
def test_where_each_fixture_weeks_long_key_session_stands(athlete: Athlete) -> None:
    on_long_day = []
    for planned in weeks(athlete):
        monday = planned.outline_week.week.first_day
        ids = long_key_ids(methodology_of(athlete).phase(planned.outline_week.phase))
        found = tuple(
            (one.template_id, one.day)
            for one in sessions_of(planned)
            if one.key and one.template_id in ids
        )
        assert found == LONG_KEYS[athlete][monday], monday
        for one in sessions_of(planned):
            if one.key and one.template_id in ids:
                on_long_day.append(one.day.weekday() == LONG_DAYS[one.sport])
    # The half's long key ride of the week of 1 February is the one off its long day.
    if athlete is LONG_DISTANCE_HALF_TRIATHLETE:
        assert on_long_day == [True, True, False, True]
    else:
        assert on_long_day == [True, True, True, True]


@BY_DISTANCE
def test_no_session_on_a_monday_nor_on_the_events_day(athlete: Athlete) -> None:
    for planned in plan(athlete):
        for one in sessions_of(planned):
            assert one.day.weekday() != 0
            assert one.day != EVENT_DAY


@BY_DISTANCE
def test_every_session_starts_a_window_of_its_weekday_that_allows_its_sport_and_fits_in_it(
    athlete: Athlete,
) -> None:
    weekdays = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    for planned in plan(athlete):
        for one in sessions_of(planned):
            windows = athlete.template[weekdays[one.day.weekday()]]  # type: ignore[index]
            assert any(
                window.start == one.start
                and one.end_seconds <= _seconds(window.end)
                and (window.sports is None or one.sport in window.sports)
                for window in windows
            ), (one.day, one.start, one.sport, one.seconds)


@BY_DISTANCE
def test_the_planned_minutes_are_at_most_twelve_hours_and_the_load_at_most_the_target(
    athlete: Athlete,
) -> None:
    for planned in plan(athlete):
        built = built_of(planned)
        assert sum(one.seconds for one in sessions_of(planned)) <= 720 * MINUTE
        if not built.above_target:
            assert built.load <= planned.outline_week.target_load + ON_THE_BOUND


# --- the stored files --------------------------------------------------------------------


@BY_DISTANCE
def test_the_plan_built_anew_equals_the_stored_file(athlete: Athlete) -> None:
    # The file is written by `python -m tests.planner.reference --write`; a
    # difference fails until it is written anew on purpose, with the reason
    # in the commit message (spec 11.3).
    text = FIXTURES[athlete].read_text(encoding="utf-8")
    data = json.loads(text)
    assert differences(data, fixture(athlete)) == []
    assert text == json.dumps(data, indent=2) + "\n"


@BY_DISTANCE
def test_the_stored_file_writes_the_distance_on_every_week_and_nothing_new_on_a_session(
    athlete: Athlete,
) -> None:
    data = stored(athlete)
    assert [week["which"] for week in data] == [which for which, *_ in REFERENCE_WEEKS]
    for week in data:
        assert week["distance"] == athlete.distance
        assert list(week)[:5] == ["which", "monday", "phase", "kind", "distance"]
        for session in week["sessions"]:
            assert set(session) == SESSION_KEYS


def test_no_other_stored_file_writes_a_distance() -> None:
    for athlete in ATHLETES:
        if athlete in BOTH:
            continue
        for week in json.loads(athlete.fixture.read_text(encoding="utf-8")):
            assert "distance" not in week
