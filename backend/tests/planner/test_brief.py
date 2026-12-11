"""The week brief (`app.planner.brief`): its constructors, its limits, its check and its
helpers, each from values written out here. Every number is made up.

The phase is the made-up file of three sports (`tests.methodology.documents`):
key sessions one or two a week, at most two rides, one run and one swim; the
key templates `bike_made_up_intervals` (two levels), `bike_made_up_tempo` (no
levels), `run_made_up_repeats` (two levels) and `swim_made_up_sets` (no
levels); easy rides from 45 minutes (trainer) to 3 hours (outdoors), easy runs
from 30 minutes to an hour, easy swims from 20 to 45 minutes.
"""

import inspect
import math
from collections.abc import Mapping
from dataclasses import replace
from datetime import date, time, timedelta
from fractions import Fraction
from typing import Any

import pytest

from app.athlete.availability import Window
from app.athlete.preferences import (
    BRICK_ON_LONG_RIDE_DAY,
    BRICK_ON_LONG_RUN_DAY,
    BRICK_ON_REST_DAY,
    Preferences,
)
from app.athlete.week import week_of
from app.methodology.loader import load_file
from app.methodology.schema import Methodology, Sport
from app.planner.brief import (
    LEAST_PERCENT,
    SENTENCES,
    STEP_PERCENT,
    BriefLimits,
    KeyChoice,
    WeekBrief,
    above_most,
    allowed,
    bricks_by_default,
    check,
    keys_least,
    keys_most,
    kinds_allowed,
    limits_of,
    load_as_typed,
    long_bounds,
    long_key_sports,
    long_lengths,
    long_planned,
    narrowed,
    on_the_steps,
    shares,
)
from app.planner.model import EventDay, PlannedSession, PlannedStep
from tests.methodology.documents import three_sports, write
from tests.planner.plans import session, step

MONDAY = date(2027, 1, 4)
WEEK = week_of(MONDAY)
ALL: tuple[Sport, ...] = ("bike", "run", "swim")
SEVEN = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

INTERVALS = "bike_made_up_intervals"
TEMPO = "bike_made_up_tempo"
REPEATS = "run_made_up_repeats"
SETS = "swim_made_up_sets"

# Rest on Monday, ride long on Saturday, run long on Thursday, and brick days on
# Monday, Wednesday, Thursday and Saturday. Written without `check` of the
# preferences, which would refuse a brick on the rest day: the brief's check
# must answer for preferences as given.
WISHES = Preferences(
    long_ride_day="sat",
    rest_day="mon",
    easy_rides="trainer",
    long_run_day="thu",
    bricks=(("mon", "bike_run"), ("wed", "bike_run"), ("thu", "swim_run"), ("sat", "bike_run")),
)


@pytest.fixture(scope="module")
def phase(tmp_path_factory: pytest.TempPathFactory) -> Methodology:
    loaded = load_file(write(tmp_path_factory.mktemp("brief"), three_sports()))
    return loaded.phase("build")


def limits(base: Methodology, /, **changed: Any) -> BriefLimits:
    """Seven planned days of the three sports, Friday's windows allowing the bike alone, no
    most load, and `WISHES`; `changed` replaces any of them."""
    given: dict[str, Any] = {
        "load_most": None,
        "sports": ALL,
        "days": {day: ("bike",) if day == "fri" else ALL for day in SEVEN},
        "preferences": WISHES,
        "phase": base,
        "planned_days": 7,
    }
    given.update(changed)
    if "sports" in changed and "days" not in changed:
        given["days"] = {
            day: tuple(one for one in changed["sports"] if day != "fri" or one == "bike")
            for day in SEVEN
        }
    return BriefLimits(**given)


def six_days(phase: Methodology, **changed: Any) -> BriefLimits:
    """Monday to Saturday planned, Sunday not."""
    return limits(
        phase,
        planned_days=6,
        days={day: ("bike",) if day == "fri" else ALL for day in SEVEN[:6]},
        **changed,
    )


def marked_long(phase: Methodology, *ids: str) -> Methodology:
    """The phase with the key templates of `ids` marked `long` (long distance, stage 3)."""
    return with_keys(
        phase,
        templates=tuple(
            one.model_copy(update={"long": True}) if one.id in ids else one
            for one in phase.key_sessions.templates
        ),
    )


def with_keys(phase: Methodology, **changed: Any) -> Methodology:
    """The phase with its key sessions' blocks changed, unchecked, as a test needs them."""
    return phase.model_copy(update={"key_sessions": phase.key_sessions.model_copy(update=changed)})


# --- the constructors -----------------------------------------------------------------------


def test_a_key_choice_names_a_template() -> None:
    for template in ("", "  ", 3, None):
        with pytest.raises(ValueError, match="names a key template"):
            KeyChoice(template)  # type: ignore[arg-type]


def test_a_key_choice_level_is_a_whole_number_from_zero() -> None:
    for level in (-1, 1.0, True, "1"):
        with pytest.raises(ValueError, match="a level is a whole number from 0"):
            KeyChoice(INTERVALS, level)  # type: ignore[arg-type]
    assert KeyChoice(INTERVALS, 0).level == 0
    assert KeyChoice(INTERVALS).level is None


def test_a_brief_with_nothing_set_is_empty() -> None:
    assert WeekBrief().empty
    for one in (
        WeekBrief(load=0.0),
        WeekBrief(split={"bike": 100}),
        WeekBrief(bricks=()),
        WeekBrief(days={}),
        WeekBrief(keys=()),
        WeekBrief(long={}),
    ):
        assert not one.empty


def test_a_load_is_a_finite_number_from_zero() -> None:
    for load in (-1.0, math.inf, math.nan, True, "10"):
        with pytest.raises(ValueError, match="a finite number from 0"):
            WeekBrief(load=load)  # type: ignore[arg-type]
    assert WeekBrief(load=0).load == 0
    assert WeekBrief(load=0.0).load == 0.0


def test_a_split_names_a_sport_or_more() -> None:
    with pytest.raises(ValueError, match="one sport or more"):
        WeekBrief(split={})
    with pytest.raises(ValueError, match="one sport or more"):
        WeekBrief(split=[("bike", 100)])  # type: ignore[arg-type]


def test_a_split_keys_are_sports() -> None:
    with pytest.raises(ValueError, match="keys are sports"):
        WeekBrief(split={"row": 100})  # type: ignore[dict-item]


def test_a_share_is_a_whole_number_from_zero_to_a_hundred() -> None:
    for share in (-5, 105, 50.0, True):
        with pytest.raises(ValueError, match="whole number from 0 to 100"):
            WeekBrief(split={"bike": share})  # type: ignore[dict-item]
    assert WeekBrief(split={"bike": 0}).split == {"bike": 0}
    assert WeekBrief(split={"bike": 100}).split == {"bike": 100}


def test_a_brick_is_a_weekday_and_a_kind() -> None:
    for brick in (("monday", "bike_run"), ("mon", "run_bike"), ("mon",), "mon"):
        with pytest.raises(ValueError, match="a weekday and a kind"):
            WeekBrief(bricks=(brick,))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="a tuple"):
        WeekBrief(bricks=[("mon", "bike_run")])  # type: ignore[arg-type]


def test_a_weekday_holds_one_brick_at_most() -> None:
    with pytest.raises(ValueError, match="one brick at most"):
        WeekBrief(bricks=(("wed", "bike_run"), ("wed", "swim_run")))


def test_bricks_are_in_weekday_order() -> None:
    with pytest.raises(ValueError, match="weekday order"):
        WeekBrief(bricks=(("sat", "bike_run"), ("wed", "bike_run")))
    assert WeekBrief(bricks=(("mon", "bike_run"), ("sun", "swim_run"))).bricks is not None


def test_a_day_of_the_brief_is_a_weekday() -> None:
    with pytest.raises(ValueError, match="is a weekday"):
        WeekBrief(days={"someday": ("bike",)})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match="a mapping"):
        WeekBrief(days=[("mon", ("bike",))])  # type: ignore[arg-type]


def test_a_day_names_sports_each_once_in_order() -> None:
    for sports in ((), ("run", "bike"), ("bike", "bike"), ("row",), ["bike"], "bike"):
        with pytest.raises(ValueError, match="in the order bike, run, swim"):
            WeekBrief(days={"mon": sports})  # type: ignore[dict-item]
    assert WeekBrief(days={"mon": ("bike", "run", "swim")}).days is not None


def test_keys_are_a_tuple_of_key_choices() -> None:
    for keys in ((INTERVALS,), [KeyChoice(INTERVALS)]):
        with pytest.raises(ValueError, match="a tuple of key choices"):
            WeekBrief(keys=keys)  # type: ignore[arg-type]


def test_a_long_session_is_of_a_sport() -> None:
    with pytest.raises(ValueError, match="key is a sport"):
        WeekBrief(long={"row": 3600})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match="a mapping"):
        WeekBrief(long=[("bike", 3600)])  # type: ignore[arg-type]


def test_a_long_session_lasts_whole_seconds_above_zero() -> None:
    for seconds in (0, -300, 3600.0, True):
        with pytest.raises(ValueError, match="whole number of seconds above 0"):
            WeekBrief(long={"bike": seconds})  # type: ignore[dict-item]
    assert WeekBrief(long={"bike": 1}).long == {"bike": 1}


def test_the_limits_hold_sports_in_order(phase: Methodology) -> None:
    for sports in ((), ("run", "bike"), ("bike", "bike"), ["bike"]):
        with pytest.raises(ValueError, match="each once, in that order"):
            limits(phase, sports=sports, days={})


def test_the_limits_hold_zero_to_seven_planned_days(phase: Methodology) -> None:
    for days in (-1, 8, True, 7.0):
        with pytest.raises(ValueError, match="whole number from 0 to 7"):
            limits(phase, planned_days=days)
    assert limits(phase, planned_days=0, days={}).planned_days == 0


# --- the sentences --------------------------------------------------------------------------


def test_every_case_has_a_fixed_sentence_once() -> None:
    assert list(SENTENCES) == [
        "load_above_most",
        "split_not_the_sports",
        "split_not_in_steps",
        "split_share_too_small",
        "split_not_whole",
        "brick_not_on_a_brick_day",
        "brick_sport_not_planned",
        "brick_on_rest_day",
        "brick_on_long_ride_day",
        "brick_on_long_run_day",
        "day_not_planned",
        "day_sport_not_planned",
        "day_sport_not_allowed",
        "no_such_key_session",
        "key_sport_not_planned",
        "too_many_key_sessions",
        "too_few_key_sessions",
        "too_many_of_a_sport",
        "key_has_no_levels",
        "no_such_level",
        "no_long_session",
        "long_not_a_length",
        "long_key_and_length",
    ]
    for sentence in SENTENCES.values():
        assert sentence.strip() == sentence
        assert not sentence.endswith(".")
        assert not any(character.isdigit() for character in sentence)


def test_the_brick_sentences_are_the_preferences_own() -> None:
    assert SENTENCES["brick_on_rest_day"] is BRICK_ON_REST_DAY
    assert SENTENCES["brick_on_long_ride_day"] is BRICK_ON_LONG_RIDE_DAY
    assert SENTENCES["brick_on_long_run_day"] is BRICK_ON_LONG_RUN_DAY


def test_the_values_of_the_split() -> None:
    assert STEP_PERCENT == 5
    assert LEAST_PERCENT == 10


# --- the check, case by case ----------------------------------------------------------------


def test_a_brief_with_nothing_set_passes(phase: Methodology) -> None:
    assert check(WeekBrief(), limits(phase, load_most=0.0)) is None


def test_a_brief_within_every_limit_passes(phase: Methodology) -> None:
    brief = WeekBrief(
        load=100.0,
        split={"bike": 50, "run": 30, "swim": 20},
        bricks=(("wed", "bike_run"), ("thu", "swim_run"), ("sat", "swim_bike_run")),
        days={"tue": ("run", "swim"), "fri": ("bike",)},
        keys=(KeyChoice(INTERVALS, 1), KeyChoice(REPEATS)),
        long={"bike": 10_800, "run": 3_600},
    )
    assert check(brief, limits(phase, load_most=100.0)) is None


def test_the_load_above_the_most_is_refused_only_in_a_week_that_aims_at_nothing(
    phase: Methodology,
) -> None:
    nothing = limits(phase, load_most=0.0, aims_at_nothing=True)

    assert check(WeekBrief(load=1.0), nothing) == "load_above_most"
    assert check(WeekBrief(load=0.001), nothing) == "load_above_most"
    assert check(WeekBrief(load=101.0), limits(phase, load_most=100.0)) is None
    assert check(WeekBrief(load=100.001), limits(phase, load_most=100.0)) is None


def test_the_load_on_the_most_or_with_no_most_passes(phase: Methodology) -> None:
    assert check(WeekBrief(load=100.0), limits(phase, load_most=100.0)) is None
    assert check(WeekBrief(load=100.0 + 1e-10), limits(phase, load_most=100.0)) is None
    assert check(WeekBrief(load=1e9), limits(phase, load_most=None)) is None


# --- a load taken as typed (decided by the athlete on 2026-12-11; whoever filled the brief
# since step C4 of the coach, which removed `check`'s `by_athlete`) --------------------------


def test_the_athletes_load_above_the_most_is_taken_as_typed(phase: Methodology) -> None:
    given = limits(phase, load_most=100.0)

    assert check(WeekBrief(load=101.0), given) is None
    assert check(WeekBrief(load=1e9), given) is None
    assert above_most(given) == "warned"
    assert load_as_typed(WeekBrief(load=101.0), given)


def test_the_check_takes_no_word_of_who_filled_the_brief() -> None:
    # The coach's brief is taken above the most as the athlete's is (step C4 of the
    # coach, contract section 7, closing R240): `check` no longer asks who filled it.
    assert list(inspect.signature(check).parameters) == ["brief", "limits"]


def test_a_load_within_the_most_is_not_taken_as_typed(phase: Methodology) -> None:
    given = limits(phase, load_most=100.0)

    assert not load_as_typed(WeekBrief(load=100.0), given)
    assert not load_as_typed(WeekBrief(load=100.0 + 1e-10), given)
    assert not load_as_typed(WeekBrief(), given)
    assert not load_as_typed(WeekBrief(load=1e9), limits(phase, load_most=None))
    assert above_most(limits(phase, load_most=None)) is None


def test_a_week_that_aims_at_nothing_refuses_the_athletes_load_too(phase: Methodology) -> None:
    given = limits(phase, load_most=0.0, aims_at_nothing=True)

    assert above_most(given) == "refused"
    assert check(WeekBrief(load=1.0), given) == "load_above_most"
    assert check(WeekBrief(load=0.0), given) is None
    assert not load_as_typed(WeekBrief(load=1.0), given)


def test_a_build_week_whose_most_is_nothing_but_aims_at_something_warns(
    phase: Methodology,
) -> None:
    # A ceiling of 0.0 makes the most nothing in a week that still aims at a load.
    given = limits(phase, load_most=0.0)

    assert above_most(given) == "warned"
    assert check(WeekBrief(load=1.0), given) is None


def test_the_athletes_brief_is_checked_past_its_load_as_before(phase: Methodology) -> None:
    given = limits(phase, load_most=100.0)

    assert check(WeekBrief(load=101.0, split={"bike": 100}), given) == "split_not_the_sports"


def test_whether_a_week_aims_at_nothing_is_true_or_false(phase: Methodology) -> None:
    with pytest.raises(ValueError, match="aims at nothing"):
        limits(phase, aims_at_nothing=1)


def test_the_split_names_the_plans_sports(phase: Methodology) -> None:
    assert check(WeekBrief(split={"bike": 50, "run": 50}), limits(phase)) == "split_not_the_sports"
    bike_and_run = limits(phase, sports=("bike", "run"))
    assert (
        check(WeekBrief(split={"bike": 50, "run": 30, "swim": 20}), bike_and_run)
        == "split_not_the_sports"
    )
    assert check(WeekBrief(split={"bike": 60, "run": 40}), bike_and_run) is None


def test_a_share_on_the_steps(phase: Methodology) -> None:
    brief = WeekBrief(split={"bike": 52, "run": 28, "swim": 20})
    assert check(brief, limits(phase)) == "split_not_in_steps"


def test_a_share_below_the_least(phase: Methodology) -> None:
    brief = WeekBrief(split={"bike": 85, "run": 10, "swim": 5})
    assert check(brief, limits(phase)) == "split_share_too_small"
    assert check(WeekBrief(split={"bike": 80, "run": 10, "swim": 10}), limits(phase)) is None


def test_the_shares_add_up_to_the_whole(phase: Methodology) -> None:
    brief = WeekBrief(split={"bike": 50, "run": 30, "swim": 15})
    assert check(brief, limits(phase)) == "split_not_whole"
    brief = WeekBrief(split={"bike": 60, "run": 30, "swim": 20})
    assert check(brief, limits(phase)) == "split_not_whole"


def test_a_split_of_one_sport_is_the_whole(phase: Methodology) -> None:
    bike = limits(phase, sports=("bike",))
    assert check(WeekBrief(split={"bike": 100}), bike) is None


def test_a_brick_on_a_day_that_is_no_brick_day(phase: Methodology) -> None:
    assert (
        check(WeekBrief(bricks=(("tue", "bike_run"),)), limits(phase)) == "brick_not_on_a_brick_day"
    )


def test_a_brick_on_a_brick_day_that_is_not_planned(phase: Methodology) -> None:
    two = limits(phase, planned_days=2, days={"mon": ALL, "tue": ALL})
    assert check(WeekBrief(bricks=(("wed", "bike_run"),)), two) == "brick_not_on_a_brick_day"


def test_a_brick_on_a_brick_day_may_be_another_kind(phase: Methodology) -> None:
    assert check(WeekBrief(bricks=(("wed", "swim_bike"),)), limits(phase)) is None


def test_no_brick_this_week_passes(phase: Methodology) -> None:
    assert check(WeekBrief(bricks=()), limits(phase)) is None


def test_a_brick_of_a_sport_not_planned(phase: Methodology) -> None:
    bike_and_run = limits(phase, sports=("bike", "run"))
    assert (
        check(WeekBrief(bricks=(("wed", "swim_run"),)), bike_and_run) == "brick_sport_not_planned"
    )


def test_a_brick_on_the_rest_day(phase: Methodology) -> None:
    assert check(WeekBrief(bricks=(("mon", "bike_run"),)), limits(phase)) == "brick_on_rest_day"


def test_a_brick_with_no_ride_on_the_long_rides_day(phase: Methodology) -> None:
    assert (
        check(WeekBrief(bricks=(("sat", "swim_run"),)), limits(phase)) == "brick_on_long_ride_day"
    )
    assert check(WeekBrief(bricks=(("sat", "swim_bike"),)), limits(phase)) is None


def test_a_brick_on_the_long_runs_day_that_is_not_a_swim_then_a_run(phase: Methodology) -> None:
    assert check(WeekBrief(bricks=(("thu", "bike_run"),)), limits(phase)) == "brick_on_long_run_day"
    assert check(WeekBrief(bricks=(("thu", "swim_run"),)), limits(phase)) is None


def test_a_day_that_is_not_planned(phase: Methodology) -> None:
    assert check(WeekBrief(days={"sun": ("bike",)}), six_days(phase)) == "day_not_planned"


def test_a_day_with_a_sport_not_planned(phase: Methodology) -> None:
    bike_and_run = limits(phase, sports=("bike", "run"))
    assert check(WeekBrief(days={"tue": ("swim",)}), bike_and_run) == "day_sport_not_planned"


def test_a_day_with_a_sport_its_windows_do_not_allow(phase: Methodology) -> None:
    assert check(WeekBrief(days={"fri": ("run",)}), limits(phase)) == "day_sport_not_allowed"
    no_window = limits(phase, days={**limits(phase).days, "tue": ()})
    assert check(WeekBrief(days={"tue": ("bike",)}), no_window) == "day_sport_not_allowed"


def test_no_such_key_session(phase: Methodology) -> None:
    brief = WeekBrief(keys=(KeyChoice("bike_made_up_easy_trainer"),))
    assert check(brief, limits(phase)) == "no_such_key_session"


def test_a_key_session_of_a_sport_not_planned(phase: Methodology) -> None:
    bike_and_swim = limits(phase, sports=("bike", "swim"))
    assert check(WeekBrief(keys=(KeyChoice(REPEATS),)), bike_and_swim) == "key_sport_not_planned"


def test_too_many_key_sessions(phase: Methodology) -> None:
    brief = WeekBrief(keys=(KeyChoice(INTERVALS), KeyChoice(TEMPO), KeyChoice(REPEATS)))
    assert check(brief, limits(phase)) == "too_many_key_sessions"


def test_too_few_key_sessions_in_a_week_of_seven_planned_days(phase: Methodology) -> None:
    assert check(WeekBrief(keys=()), limits(phase)) == "too_few_key_sessions"


def test_fewer_key_sessions_in_a_shorter_week_pass(phase: Methodology) -> None:
    assert check(WeekBrief(keys=()), six_days(phase)) is None


def test_the_same_template_may_be_asked_twice(phase: Methodology) -> None:
    assert (
        check(WeekBrief(keys=(KeyChoice(INTERVALS), KeyChoice(INTERVALS, 1))), limits(phase))
        is None
    )


def test_too_many_of_a_sport(phase: Methodology) -> None:
    brief = WeekBrief(keys=(KeyChoice(REPEATS), KeyChoice(REPEATS)))
    assert check(brief, limits(phase)) == "too_many_of_a_sport"


def test_a_sport_the_most_by_sport_does_not_name_holds_none(phase: Methodology) -> None:
    no_swim = with_keys(phase, per_sport_max={"bike": 2, "run": 1})
    brief = WeekBrief(keys=(KeyChoice(SETS),))
    assert check(brief, limits(phase, phase=no_swim)) == "too_many_of_a_sport"


def test_a_level_of_a_key_session_without_levels(phase: Methodology) -> None:
    assert check(WeekBrief(keys=(KeyChoice(TEMPO, 0),)), limits(phase)) == "key_has_no_levels"


def test_a_level_past_the_last(phase: Methodology) -> None:
    assert check(WeekBrief(keys=(KeyChoice(INTERVALS, 2),)), limits(phase)) == "no_such_level"
    assert check(WeekBrief(keys=(KeyChoice(INTERVALS, 1),)), limits(phase)) is None
    assert check(WeekBrief(keys=(KeyChoice(INTERVALS, 0),)), limits(phase)) is None


def test_no_long_swim(phase: Methodology) -> None:
    assert check(WeekBrief(long={"swim": 1_800}), limits(phase)) == "no_long_session"


def test_no_long_session_of_a_sport_not_planned(phase: Methodology) -> None:
    bike_and_swim = limits(phase, sports=("bike", "swim"))
    assert check(WeekBrief(long={"run": 1_800}), bike_and_swim) == "no_long_session"


def test_no_long_session_of_a_sport_with_no_easy_template(phase: Methodology) -> None:
    no_easy_run = phase.model_copy(
        update={
            "fill_sessions": phase.fill_sessions.model_copy(
                update={
                    "templates": tuple(
                        one for one in phase.fill_sessions.templates if one.sport != "run"
                    )
                }
            )
        }
    )
    assert check(WeekBrief(long={"run": 1_800}), limits(phase, phase=no_easy_run)) == (
        "no_long_session"
    )


@pytest.mark.parametrize(
    ("long", "expected"),
    [
        # The rides last from 45 minutes (the trainer's least) to 3 hours (the
        # outdoor ride's most), in steps of five minutes.
        ({"bike": 2_700}, None),
        ({"bike": 10_800}, None),
        ({"bike": 2_701}, "long_not_a_length"),
        ({"bike": 2_400}, "long_not_a_length"),
        ({"bike": 11_100}, "long_not_a_length"),
        # The runs from 30 minutes to an hour.
        ({"run": 1_800}, None),
        ({"run": 3_600}, None),
        ({"run": 1_500}, "long_not_a_length"),
        ({"run": 3_900}, "long_not_a_length"),
        ({"bike": 3_600, "run": 3_900}, "long_not_a_length"),
    ],
)
def test_a_long_sessions_length(
    phase: Methodology, long: Mapping[str, int], expected: str | None
) -> None:
    assert check(WeekBrief(long=long), limits(phase)) == expected  # type: ignore[arg-type]


def test_a_long_sessions_bounds_are_rounded_to_steps(phase: Methodology) -> None:
    # One easy ride from 44 minutes 10 seconds to 3 hours 0 minutes 50 seconds:
    # rounded up to 45 minutes and down to 3 hours.
    ride = next(
        one for one in phase.fill_sessions.templates if one.id == "bike_made_up_easy_trainer"
    )
    odd = ride.model_copy(
        update={"duration": ride.duration.model_copy(update={"min": 2_650, "max": 10_850})}
    )
    one_ride = phase.model_copy(
        update={"fill_sessions": phase.fill_sessions.model_copy(update={"templates": (odd,)})}
    )
    bounds = limits(phase, phase=one_ride)
    assert check(WeekBrief(long={"bike": 2_700}), bounds) is None
    assert check(WeekBrief(long={"bike": 10_800}), bounds) is None
    assert check(WeekBrief(long={"bike": 2_400}), bounds) == "long_not_a_length"
    assert check(WeekBrief(long={"bike": 11_100}), bounds) == "long_not_a_length"


def test_a_long_key_session_beside_a_long_sessions_length_of_its_sport(
    phase: Methodology,
) -> None:
    # Long distance, stage 3: the bike's intervals are the bike's long session.
    bounds = limits(phase, phase=marked_long(phase, INTERVALS))
    both = WeekBrief(keys=(KeyChoice(INTERVALS), KeyChoice(REPEATS)), long={"bike": 3_600})

    assert check(both, bounds) == "long_key_and_length"
    assert SENTENCES["long_key_and_length"] == (
        "A long key session and a long session's length cannot both be set for one sport"
    )
    # Another sport's length, the key sessions alone, the length alone, or no template
    # marked: nothing.
    assert check(replace(both, long={"run": 1_800}), bounds) is None
    assert check(replace(both, long=None), bounds) is None
    assert check(replace(both, keys=None), bounds) is None
    assert check(replace(both, keys=(KeyChoice(TEMPO), KeyChoice(REPEATS))), bounds) is None
    assert check(both, limits(phase)) is None


def test_the_sports_of_the_long_key_sessions_asked(phase: Methodology) -> None:
    bounds = limits(phase, phase=marked_long(phase, INTERVALS, REPEATS))

    assert long_key_sports((KeyChoice(INTERVALS), KeyChoice(SETS)), bounds) == {"bike"}
    assert long_key_sports((KeyChoice(TEMPO), KeyChoice(REPEATS)), bounds) == {"run"}
    assert long_key_sports((KeyChoice(TEMPO), KeyChoice("no_such")), bounds) == set()
    assert long_key_sports((KeyChoice(INTERVALS),), limits(phase)) == set()


# --- the order of the checks ----------------------------------------------------------------


def _orders(phase: Methodology) -> list[tuple[int, WeekBrief, BriefLimits, str]]:
    """For each case i from 1 to 22, a brief that breaks rule i and rule i + 1 at once.

    Rules 16 and 17 cannot both be broken, since a methodology's least of key
    sessions is never above its most: the brief of 16 breaks 16 and 18."""
    bike_and_run = limits(phase, sports=("bike", "run"))
    bike_and_swim = limits(phase, sports=("bike", "swim"))
    return [
        (
            1,
            # Refused above the most only in a week that aims at nothing (since step C4 of
            # the coach, whoever filled the brief).
            WeekBrief(load=1.0, split={"bike": 100}),
            limits(phase, load_most=0.0, aims_at_nothing=True),
            "load_above_most",
        ),
        (2, WeekBrief(split={"bike": 52, "run": 48}), limits(phase), "split_not_the_sports"),
        (
            3,
            WeekBrief(split={"bike": 83, "run": 7, "swim": 10}),
            limits(phase),
            "split_not_in_steps",
        ),
        (
            4,
            WeekBrief(split={"bike": 85, "run": 5, "swim": 5}),
            limits(phase),
            "split_share_too_small",
        ),
        (
            5,
            WeekBrief(split={"bike": 50, "run": 30, "swim": 15}, bricks=(("tue", "bike_run"),)),
            limits(phase),
            "split_not_whole",
        ),
        (6, WeekBrief(bricks=(("tue", "swim_run"),)), bike_and_run, "brick_not_on_a_brick_day"),
        (7, WeekBrief(bricks=(("mon", "swim_run"),)), bike_and_run, "brick_sport_not_planned"),
        (
            8,
            WeekBrief(bricks=(("sat", "swim_run"),)),
            limits(phase, preferences=replace(WISHES, rest_day="sat")),
            "brick_on_rest_day",
        ),
        (
            9,
            WeekBrief(bricks=(("thu", "bike_run"), ("sat", "swim_run"))),
            limits(phase),
            "brick_on_long_ride_day",
        ),
        (
            10,
            WeekBrief(bricks=(("thu", "bike_run"),), days={"sun": ("bike",)}),
            six_days(phase),
            "brick_on_long_run_day",
        ),
        (
            11,
            WeekBrief(days={"sun": ("swim",)}),
            limits(
                phase,
                sports=("bike", "run"),
                planned_days=6,
                days=dict.fromkeys(SEVEN[:6], ("bike", "run")),
            ),
            "day_not_planned",
        ),
        (12, WeekBrief(days={"fri": ("swim",)}), bike_and_run, "day_sport_not_planned"),
        (
            13,
            WeekBrief(days={"fri": ("run",)}, keys=(KeyChoice("nothing"),)),
            limits(phase),
            "day_sport_not_allowed",
        ),
        (
            14,
            WeekBrief(keys=(KeyChoice(REPEATS), KeyChoice("nothing"))),
            bike_and_swim,
            "no_such_key_session",
        ),
        (
            15,
            WeekBrief(keys=(KeyChoice(REPEATS), KeyChoice(INTERVALS), KeyChoice(TEMPO))),
            bike_and_swim,
            "key_sport_not_planned",
        ),
        (
            16,
            WeekBrief(keys=(KeyChoice(REPEATS), KeyChoice(REPEATS), KeyChoice(INTERVALS))),
            limits(phase),
            "too_many_key_sessions",
        ),
        (
            17,
            WeekBrief(keys=(KeyChoice(REPEATS),)),
            limits(
                phase,
                phase=with_keys(
                    phase,
                    per_week=phase.key_sessions.per_week.model_copy(update={"min": 2, "max": 2}),
                    per_sport_max={"bike": 2, "swim": 1},
                ),
            ),
            "too_few_key_sessions",
        ),
        (
            18,
            WeekBrief(keys=(KeyChoice(SETS, 0), KeyChoice(SETS))),
            limits(phase),
            "too_many_of_a_sport",
        ),
        (
            19,
            WeekBrief(keys=(KeyChoice(TEMPO, 0), KeyChoice(INTERVALS, 2))),
            limits(phase),
            "key_has_no_levels",
        ),
        (
            20,
            WeekBrief(keys=(KeyChoice(INTERVALS, 2),), long={"swim": 1_800}),
            limits(phase),
            "no_such_level",
        ),
        (
            21,
            WeekBrief(long={"bike": 2_701, "swim": 1_800}),
            limits(phase),
            "no_long_session",
        ),
        (
            22,
            WeekBrief(keys=(KeyChoice(INTERVALS),), long={"bike": 2_701}),
            limits(phase, phase=marked_long(phase, INTERVALS)),
            "long_not_a_length",
        ),
    ]


def test_each_rule_is_checked_before_the_next(phase: Methodology) -> None:
    orders = _orders(phase)
    assert [number for number, *_ in orders] == list(range(1, 23))
    for number, brief, bounds, expected in orders:
        assert list(SENTENCES).index(expected) == number - 1  # type: ignore[arg-type]
        assert check(brief, bounds) == expected, number


def test_every_brick_is_held_to_a_rule_before_the_next(phase: Methodology) -> None:
    # Monday's brick has a swim, which is not planned (rule 7); Tuesday is no
    # brick day (rule 6).
    brief = WeekBrief(bricks=(("mon", "swim_run"), ("tue", "bike_run")))
    assert check(brief, limits(phase, sports=("bike", "run"))) == "brick_not_on_a_brick_day"


# --- the helpers ----------------------------------------------------------------------------


def window(start: int, end: int, *sports: str) -> Window:
    return Window(start=time(start), end=time(end), sports=sports or None)


def test_shares_are_exact() -> None:
    assert shares({"bike": 50, "run": 35, "swim": 15}) == {
        "bike": Fraction(1, 2),
        "run": Fraction(7, 20),
        "swim": Fraction(3, 20),
    }
    assert shares({"bike": 100}) == {"bike": Fraction(1)}


def test_allowed_is_the_planned_sports_some_window_allows_in_order() -> None:
    assert allowed([window(6, 8)], ("bike", "swim")) == ("bike", "swim")
    assert allowed([window(6, 8, "swim"), window(18, 19, "run", "bike")], ALL) == ALL
    assert allowed([window(6, 8, "swim")], ("bike", "run")) == ()
    assert allowed([], ALL) == ()


def test_limits_of_a_week(phase: Methodology) -> None:
    days = WEEK.days
    windows = {
        days[0]: [window(6, 8)],
        days[1]: [window(6, 8, "run")],
        days[2]: [window(6, 8, "swim")],
        # Thursday has no entry: a day with no windows.
        days[4]: [window(6, 8, "bike"), window(18, 20, "run", "swim")],
        days[5]: [window(6, 12)],
    }
    made = limits_of(
        phase=phase,
        sports=("bike", "run"),
        week=WEEK,
        planned_days=5,
        windows=windows,
        preferences=WISHES,
        load_most=120.0,
    )
    assert made == BriefLimits(
        load_most=120.0,
        sports=("bike", "run"),
        days={
            "mon": ("bike", "run"),
            "tue": ("run",),
            "wed": (),
            "thu": (),
            "fri": ("bike", "run"),
        },
        preferences=WISHES,
        phase=phase,
        planned_days=5,
    )


def test_limits_of_a_week_of_no_planned_day(phase: Methodology) -> None:
    made = limits_of(
        phase=phase,
        sports=("bike",),
        week=WEEK,
        planned_days=0,
        windows={WEEK.days[0]: [window(6, 8)]},
        preferences=WISHES,
        load_most=None,
    )
    assert made.days == {}
    assert made.load_most is None


def test_narrowed_applies_the_days_of_the_brief() -> None:
    monday, tuesday = WEEK.days[0], WEEK.days[1]
    anything = window(6, 8)
    a_ride = window(9, 10, "bike")
    a_swim = window(11, 12, "swim")
    a_run = window(13, 14, "run")
    a_ride_or_run = window(17, 19, "bike", "run")
    tuesdays = [window(6, 9)]
    windows = {monday: [anything, a_ride, a_swim, a_run, a_ride_or_run], tuesday: tuesdays}
    made = narrowed(windows, {"mon": ("bike",)}, ("bike", "run"))
    assert list(made) == [monday, tuesday]
    kept = made[monday]
    assert kept == (
        Window(start=time(6), end=time(8), sports=("bike",)),
        a_ride,
        a_swim,
        Window(start=time(17), end=time(19), sports=("bike",)),
    )
    # A window that allows the bike alone is kept as it is, and so is one that
    # allows no planned sport.
    assert kept[1] is a_ride
    assert kept[2] is a_swim
    assert made[tuesday] == tuple(tuesdays)
    assert made[tuesday][0] is tuesdays[0]


def test_narrowed_keeps_a_window_that_keeps_every_sport_it_allowed() -> None:
    monday = WEEK.days[0]
    anything = window(6, 8)
    made = narrowed({monday: [anything]}, {"mon": ("bike", "run")}, ("bike", "run"))
    assert made[monday][0] is anything
    assert made[monday][0].sports is None


def test_narrowed_with_no_days_keeps_every_window() -> None:
    windows = {day: [window(6, 8), window(9, 10, "run")] for day in WEEK.days[:3]}
    made = narrowed(windows, None, ("bike",))
    assert list(made) == list(windows)
    for day, of_day in windows.items():
        assert made[day] == tuple(of_day)
        assert all(one is other for one, other in zip(made[day], of_day, strict=True))


def test_bricks_by_default() -> None:
    may = (("sat", "bike_run"),)
    easy = session(day=MONDAY - timedelta(days=3))
    leg = replace(session(day=MONDAY - timedelta(days=2)), brick=1)
    assert bricks_by_default(may, None) == ()
    assert bricks_by_default(may, (easy, leg)) == ()
    assert bricks_by_default(may, (easy,)) == may
    assert bricks_by_default(may, ()) == may
    assert bricks_by_default((), (easy,)) == ()
    assert bricks_by_default([("sat", "bike_run")], (easy,)) == may


def test_the_kinds_a_brief_may_ask_on_a_day(phase: Methodology) -> None:
    bounds = limits(phase)
    # Wednesday is a brick day and no rule binds it: every kind, in race order.
    assert kinds_allowed("wed", bounds) == ("bike_run", "swim_bike", "swim_run", "swim_bike_run")
    # Monday is the rest day; Tuesday is no brick day.
    assert kinds_allowed("mon", bounds) == ()
    assert kinds_allowed("tue", bounds) == ()
    # Saturday, the long ride's day: a kind with a ride. Thursday, the long run's:
    # the swim then the run alone.
    assert kinds_allowed("sat", bounds) == ("bike_run", "swim_bike", "swim_bike_run")
    assert kinds_allowed("thu", bounds) == ("swim_run",)
    # The bike and the run planned: only the kind of those two.
    assert kinds_allowed("wed", limits(phase, sports=("bike", "run"))) == ("bike_run",)
    # Sunday is not planned in a week of six days, and is no brick day anyway.
    assert kinds_allowed("sun", six_days(phase)) == ()


def test_the_bounds_of_a_long_session(phase: Methodology) -> None:
    bounds = limits(phase)
    # Rides from 45 minutes to 3 hours, runs from 30 minutes to an hour.
    assert long_bounds("bike", bounds) == (2_700, 10_800)
    assert long_bounds("run", bounds) == (1_800, 3_600)
    # There is never a long swim, nor a long session of a sport not planned.
    assert long_bounds("swim", bounds) is None
    assert long_bounds("run", limits(phase, sports=("bike", "swim"))) is None


def test_the_lengths_of_a_long_session(phase: Methodology) -> None:
    bounds = limits(phase)
    # Runs from 30 minutes to an hour, five minutes apart: 1,800 to 3,600 s in seven.
    assert long_lengths("run", bounds) == (1_800, 2_100, 2_400, 2_700, 3_000, 3_300, 3_600)
    # Rides from 45 minutes to 3 hours: 2,700 to 10,800 s, (10,800 - 2,700) / 300 + 1
    # = 28 of them.
    rides = long_lengths("bike", bounds)
    assert (rides[0], rides[1], rides[-1], len(rides)) == (2_700, 3_000, 10_800, 28)
    # No long swim, and no long run in a plan without the run.
    assert long_lengths("swim", bounds) == ()
    assert long_lengths("run", limits(phase, sports=("bike", "swim"))) == ()


def ride(seconds: int, day: int, *, brick: int | None = None, **given: Any) -> PlannedSession:
    """A made-up ride of one step of `seconds`, on the week's day `day` (0 is Monday), its
    place in a brick `brick`."""
    return replace(session(step(seconds), day=WEEK.days[day], **given), brick=brick)


def run(seconds: int, day: int, **given: Any) -> PlannedSession:
    """A made-up easy run of one step of `seconds` against a threshold pace of 270 s/km,
    at 80% to 88% of its speed: 270 / 0.88 = 306.8 and 270 / 0.80 = 337.5 s/km."""
    pace = PlannedStep(
        kind="work",
        seconds=seconds,
        anchor="threshold_pace",
        range=(0.80, 0.88),
        power_equivalent=None,
        resolved=(307, 338),
    )
    return replace(ride(seconds, day, **given), sport="run", environment="outdoor", steps=(pace,))


def swim(seconds: int, day: int, **given: Any) -> PlannedSession:
    """A made-up easy swim of one step of `seconds` at CSS + 4 to + 8 s/100 m."""
    css = PlannedStep(
        kind="work",
        seconds=seconds,
        anchor="css",
        range=(4.0, 8.0),
        power_equivalent=None,
        resolved=(104, 108),
    )
    return replace(ride(seconds, day, **given), sport="swim", environment="pool", steps=(css,))


def test_the_long_session_of_a_week_with_one_easy_ride_is_that_ride() -> None:
    # A key ride of an hour on Tuesday and one easy ride of three hours on Saturday,
    # not called long: the easy one is the first slot's.
    week = (ride(3_600, 1, key=True), ride(10_800, 5))
    assert long_planned(week, "bike") == 10_800
    # No run in the week: no long run.
    assert long_planned(week, "run") is None


def test_the_long_session_of_a_week_with_two_easy_rides_is_the_one_called_long() -> None:
    # An hour on Wednesday, then the long ride of two hours on Saturday: the first
    # slot's is the long one, whatever its day.
    week = (ride(3_600, 2), ride(7_200, 5, reason="long"))
    assert long_planned(week, "bike") == 7_200


def test_the_long_session_of_a_brick_whose_main_leg_is_the_only_easy_ride() -> None:
    # A key run on Tuesday and, on Saturday, a brick of a ride of two hours and a half
    # then a run of thirty minutes: the ride is the main leg and the one easy ride,
    # and the run after it is no slot of the run's.
    week = (
        run(2_700, 1, key=True),
        ride(9_000, 5, brick=1),
        run(1_800, 5, start=time(20, 30), brick=2),
    )
    assert long_planned(week, "bike") == 9_000
    assert long_planned(week, "run") is None
    # With an easy run of forty minutes on Thursday, that run is the run's one slot.
    assert long_planned((*week, run(2_400, 3)), "run") == 2_400


def test_a_week_whose_long_session_is_a_key_one_has_no_long_session_a_brief_sets() -> None:
    # Long distance, stage 3: a key ride of two hours on Saturday of a template marked
    # long, and one easy ride of an hour on Tuesday. The key ride is the bike's long
    # session, which a brief's `long` does not set.
    long_key = replace(ride(7_200, 5, key=True), template_id="long_ride")
    week = (ride(3_600, 1), long_key)
    assert long_planned(week, "bike", frozenset({"long_ride"})) is None
    # The same week read with nothing marked: the one easy ride, as before.
    assert long_planned(week, "bike") == 3_600
    # A run beside it keeps its own answer.
    assert long_planned((*week, run(2_400, 3)), "run", frozenset({"long_ride"})) == 2_400


def test_there_is_never_a_long_swim() -> None:
    # One easy swim of forty minutes, the week's only swim.
    assert long_planned((swim(2_400, 2),), "swim") is None


def test_no_easy_session_of_the_sport_is_no_long_session() -> None:
    # Key sessions alone, and no session at all.
    assert long_planned((ride(3_600, 1, key=True), ride(3_600, 3, key=True)), "bike") is None
    assert long_planned((), "bike") is None


def test_the_fewest_key_sessions_a_brief_may_ask(phase: Methodology) -> None:
    # The phase asks one a week at least: one in a week of seven planned days, and
    # none in a week of six, which W-KEYS does not hold to its least.
    assert keys_least(limits(phase)) == 1
    assert keys_least(six_days(phase)) == 0
    assert keys_least(limits(phase, planned_days=0, days={})) == 0


def test_the_events_lower_the_fewest_and_the_most_key_sessions_never_below_zero(
    phase: Methodology,
) -> None:
    # The phase asks one to two a week. One B or C event on the week's days gives up
    # one: none to one; two give up both: none to none; three still none to none.
    assert (keys_least(limits(phase)), keys_most(limits(phase))) == (1, 2)
    assert (
        keys_least(limits(phase, keys_given_up=1)),
        keys_most(limits(phase, keys_given_up=1)),
    ) == (0, 1)
    assert (
        keys_least(limits(phase, keys_given_up=2)),
        keys_most(limits(phase, keys_given_up=2)),
    ) == (0, 0)
    assert (
        keys_least(limits(phase, keys_given_up=3)),
        keys_most(limits(phase, keys_given_up=3)),
    ) == (0, 0)


def test_a_brief_is_held_to_the_key_sessions_the_events_leave(phase: Methodology) -> None:
    one = WeekBrief(keys=(KeyChoice(INTERVALS),))
    two = WeekBrief(keys=(KeyChoice(INTERVALS), KeyChoice(REPEATS)))
    # With a C event: no key session is now enough, one is the most, two too many.
    assert check(WeekBrief(keys=()), limits(phase, keys_given_up=1)) is None
    assert check(one, limits(phase, keys_given_up=1)) is None
    assert check(two, limits(phase, keys_given_up=1)) == "too_many_key_sessions"
    # Without it, as before.
    assert check(WeekBrief(keys=()), limits(phase)) == "too_few_key_sessions"
    assert check(two, limits(phase)) is None


def test_the_limits_count_the_b_and_c_events_on_the_weeks_seven_days(phase: Methodology) -> None:
    events = (
        EventDay(day=WEEK.days[2], priority="C"),
        EventDay(day=WEEK.days[6], priority="B", light_days=3),
        # An A event counts for nothing, and so does an event outside the week.
        EventDay(day=WEEK.days[4], priority="A"),
        EventDay(day=WEEK.days[6] + timedelta(days=1), priority="C"),
    )
    # Five planned days: a B event on the Sunday, not planned, still counts.
    made = limits_of(
        phase=phase,
        sports=ALL,
        week=WEEK,
        planned_days=5,
        windows={},
        preferences=WISHES,
        load_most=None,
        events=events,
    )
    assert made.keys_given_up == 2
    assert limits_of(
        phase=phase,
        sports=ALL,
        week=WEEK,
        planned_days=5,
        windows={},
        preferences=WISHES,
        load_most=None,
    ) == replace(made, keys_given_up=0)


def test_the_key_sessions_given_up_are_a_whole_number_from_zero(phase: Methodology) -> None:
    for given_up in (-1, True, 1.0):
        with pytest.raises(ValueError, match="given up"):
            limits(phase, keys_given_up=given_up)


def test_a_test_week_takes_no_key_session_from_a_brief(phase: Methodology) -> None:
    # The phase asks one to two a week; in a week that holds a test (step 16 of stage 3,
    # part 2) the test is the week's key session, so a brief may name none: none to none,
    # in a week of seven planned days and with an event too.
    assert (keys_least(limits(phase, test=True)), keys_most(limits(phase, test=True))) == (0, 0)
    assert (
        keys_least(limits(phase, test=True, keys_given_up=1)),
        keys_most(limits(phase, test=True, keys_given_up=1)),
    ) == (0, 0)
    # Without it, as before.
    assert (keys_least(limits(phase, test=False)), keys_most(limits(phase, test=False))) == (
        1,
        2,
    )


def test_a_brief_naming_a_key_session_in_a_test_week_is_too_many(phase: Methodology) -> None:
    one = WeekBrief(keys=(KeyChoice(INTERVALS),))
    assert check(one, limits(phase, test=True)) == "too_many_key_sessions"
    # The empty tuple names no key session, which the test week takes.
    assert check(WeekBrief(keys=()), limits(phase, test=True)) is None
    # Without the test, one is within the phase's one to two.
    assert check(one, limits(phase)) is None


def test_the_limits_say_whether_the_week_holds_a_test(phase: Methodology) -> None:
    given: dict[str, Any] = {
        "phase": phase,
        "sports": ALL,
        "week": WEEK,
        "planned_days": 7,
        "windows": {},
        "preferences": WISHES,
        "load_most": None,
    }
    assert limits_of(**given).test is False
    assert limits_of(**given, test=True) == replace(limits_of(**given), test=True)


def test_whether_the_week_holds_a_test_is_true_or_false(phase: Methodology) -> None:
    for test in (1, 0, None, "yes"):
        with pytest.raises(ValueError, match="holds a test"):
            limits(phase, test=test)


def test_a_sport_with_no_easy_template_has_no_bounds(phase: Methodology) -> None:
    no_easy_run = phase.model_copy(
        update={
            "fill_sessions": phase.fill_sessions.model_copy(
                update={
                    "templates": tuple(
                        one for one in phase.fill_sessions.templates if one.sport != "run"
                    )
                }
            )
        }
    )
    assert long_bounds("run", limits(phase, phase=no_easy_run)) is None


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        # Each starts at 10; the 70 left goes 5 at a time to the furthest behind
        # its share of the hundred: 50, 30 and 20 are reached exactly.
        (
            {"bike": Fraction(1, 2), "run": Fraction(3, 10), "swim": Fraction(1, 5)},
            {"bike": 50, "run": 30, "swim": 20},
        ),
        # 62.5 and 37.5: at 60 and 35 both are 2.5 behind, and the tie goes to the
        # bike.
        ({"bike": Fraction(5, 8), "run": Fraction(3, 8)}, {"bike": 65, "run": 35}),
        # Thirds: at 30 each, every sport is 10/3 behind; the bike then the run take
        # the last two steps.
        (
            {"bike": Fraction(1, 3), "run": Fraction(1, 3), "swim": Fraction(1, 3)},
            {"bike": 35, "run": 35, "swim": 30},
        ),
        # A share of 0 still keeps the least.
        ({"bike": Fraction(1), "swim": Fraction(0)}, {"bike": 90, "swim": 10}),
        # One sport alone holds the whole.
        ({"run": Fraction(1)}, {"run": 100}),
        # Given out of order, answered in the order bike, run, swim.
        ({"swim": Fraction(1, 2), "run": Fraction(1, 2)}, {"run": 50, "swim": 50}),
    ],
)
def test_the_split_on_the_steps_nearest_the_shares(
    given: dict[Sport, Fraction], expected: dict[Sport, int]
) -> None:
    found = on_the_steps(given)
    assert found == expected
    assert list(found) == list(expected)


def test_the_split_on_the_steps_passes_the_check(phase: Methodology) -> None:
    split = on_the_steps({"bike": Fraction(1, 2), "run": Fraction(3, 10), "swim": Fraction(1, 5)})
    assert check(WeekBrief(split=split), limits(phase)) is None


@pytest.mark.parametrize(
    ("given", "message"),
    [
        ({}, "one sport or more"),
        ({"ski": Fraction(1)}, "a share is of a sport"),
        ({"bike": Fraction(3, 2), "run": Fraction(-1, 2)}, "a share is from 0"),
        ({"bike": Fraction(1, 2), "run": Fraction(1, 3)}, "add up to 1"),
    ],
)
def test_the_split_on_the_steps_refuses_shares_that_cannot_be(
    given: dict[Any, Fraction], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        on_the_steps(given)
