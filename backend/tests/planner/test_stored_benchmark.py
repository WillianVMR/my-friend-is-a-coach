"""The benchmark ride in a plan's copy (`app.planner.stored`; step B4, part 2):
`"benchmark"` written only for a plan whose week was asked for the ride, read back
strictly by `benchmark_planned`, compared by `same_inputs`, and a week that was asked for
the ride and holds none (`benchmark_left_out`).

The plans are the made-up triathlete's of `tests.planner.test_plan_benchmark`: her twelve
weeks to the event, her series on an FTP of 230 W and her own FTP of 250 W. Every value
is made up.
"""

import json
from typing import Any

import pytest

from app.methodology.benchmark_rides import sha256_of, shipped
from app.planner import benchmarks
from app.planner.plan import MadePlan, benchmark_asked
from app.planner.plan import benchmark_left_out as left_out_of_the_plan
from app.planner.stored import (
    NOT_COMPARED,
    PARAMETERS_VERSION,
    BenchmarkPlanned,
    benchmark_left_out,
    benchmark_planned,
    parameters,
    same_inputs,
)
from tests.planner.benchmark_plans import another_ride
from tests.planner.test_plan_benchmark import (
    FIRST_RECOVERY,
    RIDE,
    SECOND_RECOVERY,
    SERIES_FTP,
    inputs_of,
    made,
    twelve_weeks,
)

# The SHA-256 of what makes the shipped ride's session, which her series is held to.
RIDE_SHA256 = shipped().ride_sha256
WRITTEN = {"id": "benchmark_ride", "ftp": 230, "ride_sha256": RIDE_SHA256}


def stored_copy(plan: MadePlan) -> dict[str, Any]:
    """The copy as a JSON column gives it back."""
    found: dict[str, Any] = json.loads(json.dumps(parameters(plan)))
    return found


def as_bytes(copy: dict[str, Any]) -> str:
    return json.dumps(copy)


def small_week(*, series: bool = True) -> MadePlan:
    """Her second recovery week on a reference load of 150, which has no room for the
    ride (`tests.planner.test_plan_benchmark`)."""
    return made(
        inputs_of(SECOND_RECOVERY, reference_load=150.0, **({} if series else {"benchmark": None}))
    )


# --- written -------------------------------------------------------------------------------


def test_the_hash_of_a_ride_is_the_one_its_series_is_held_to() -> None:
    assert sha256_of(RIDE) == RIDE_SHA256
    assert sha256_of(another_ride().ride) == another_ride().ride_sha256 != RIDE_SHA256


def test_a_plan_with_no_series_writes_no_benchmark() -> None:
    for plan in twelve_weeks(series=False):
        assert "benchmark" not in parameters(plan)
        assert benchmark_planned(stored_copy(plan)) is None


def test_a_week_that_wishes_no_ride_keeps_its_copy_byte_for_byte_with_a_series_running() -> None:
    with_series = twelve_weeks()
    without = twelve_weeks(series=False)

    wishing = [at for at, plan in enumerate(with_series) if "benchmark" in parameters(plan)]
    # Her two recovery weeks, the third and the seventh, and no other.
    assert wishing == [2, 6]
    for at in range(12):
        if at in wishing:
            continue
        # Its week before is the same week, no recovery week standing just before it; the
        # weeks after a recovery week are compared below, on their own inputs.
        if at - 1 in wishing:
            continue
        assert as_bytes(stored_copy(with_series[at])) == as_bytes(stored_copy(without[at]))


def test_the_week_after_a_recovery_week_writes_nothing_of_the_series() -> None:
    # The fourth week, a build week made with the series running or not from the same
    # inputs: one copy, byte for byte.
    monday = FIRST_RECOVERY.replace(day=25)
    with_series = made(inputs_of(monday))
    without = made(inputs_of(monday, benchmark=None))

    assert benchmark_asked(with_series.inputs, with_series.outline) is None
    assert as_bytes(stored_copy(with_series)) == as_bytes(stored_copy(without))


def test_a_week_asked_for_the_ride_writes_its_id_the_series_ftp_and_the_rides_hash() -> None:
    with_series = made(inputs_of(FIRST_RECOVERY))
    without = made(inputs_of(FIRST_RECOVERY, benchmark=None))
    copy = stored_copy(with_series)

    assert copy["benchmark"] == WRITTEN
    # The last key, and nothing else of the copy differs: the version stays 1.
    assert list(copy)[-1] == "benchmark"
    assert {key: value for key, value in copy.items() if key != "benchmark"} == stored_copy(without)
    assert copy["version"] == PARAMETERS_VERSION == 1
    # The copy's snapshot keeps her own FTP: the series' is the ride's alone.
    assert copy["snapshot"]["ftp"] == 250.0
    assert as_bytes({"benchmark": copy["benchmark"]}) == (
        '{"benchmark": {"id": "benchmark_ride", "ftp": 230, "ride_sha256": "' + RIDE_SHA256 + '"}}'
    )


def test_a_week_asked_for_the_ride_and_made_without_it_writes_it_too() -> None:
    plan = small_week()

    assert not benchmarks.rides(plan.built.week.sessions)
    assert stored_copy(plan)["benchmark"] == WRITTEN


# --- read back -----------------------------------------------------------------------------


def test_the_benchmark_is_read_back_as_written() -> None:
    assert benchmark_planned(stored_copy(made(inputs_of(FIRST_RECOVERY)))) == BenchmarkPlanned(
        id="benchmark_ride", ftp=SERIES_FTP, ride_sha256=RIDE_SHA256
    )


def test_a_copy_stored_before_reads_as_asked_for_none() -> None:
    assert benchmark_planned({}) is None
    assert benchmark_planned({"version": 1, "snapshot": {"ftp": 250.0, "lthr": 160.0}}) is None


@pytest.mark.parametrize(
    ("written", "words"),
    [
        (None, "exactly the keys"),
        ([], "exactly the keys"),
        ("benchmark_ride", "exactly the keys"),
        ({}, "exactly the keys"),
        ({"id": "benchmark_ride", "ftp": 230}, "exactly the keys"),
        ({**WRITTEN, "steady_w": 161}, "exactly the keys"),
        ({**WRITTEN, "id": ""}, "its id as text"),
        ({**WRITTEN, "id": 7}, "its id as text"),
        ({**WRITTEN, "ftp": 230.0}, "a whole number"),
        ({**WRITTEN, "ftp": True}, "a whole number"),
        ({**WRITTEN, "ftp": "230"}, "a whole number"),
        ({**WRITTEN, "ftp": 0}, "above zero"),
        ({**WRITTEN, "ftp": -230}, "above zero"),
        ({**WRITTEN, "ride_sha256": None}, "SHA-256 in lowercase hex"),
        ({**WRITTEN, "ride_sha256": RIDE_SHA256.upper()}, "SHA-256 in lowercase hex"),
        ({**WRITTEN, "ride_sha256": RIDE_SHA256[:-1]}, "SHA-256 in lowercase hex"),
        ({**WRITTEN, "ride_sha256": RIDE_SHA256 + "0"}, "SHA-256 in lowercase hex"),
    ],
)
def test_any_other_shape_is_refused(written: Any, words: str) -> None:
    with pytest.raises(ValueError, match=words):
        benchmark_planned({"benchmark": written})
    with pytest.raises(ValueError, match=words):
        benchmark_left_out({"benchmark": written}, ())


# --- compared ------------------------------------------------------------------------------


def test_the_benchmark_is_compared() -> None:
    assert "benchmark" not in NOT_COMPARED
    copy = stored_copy(made(inputs_of(FIRST_RECOVERY)))
    without = stored_copy(made(inputs_of(FIRST_RECOVERY, benchmark=None)))

    assert same_inputs(copy, stored_copy(made(inputs_of(FIRST_RECOVERY))))
    # A series started, or ended, since the plan was made.
    assert not same_inputs(without, copy)
    assert not same_inputs(copy, without)
    # A series on another FTP.
    assert not same_inputs(
        copy, stored_copy(made(inputs_of(FIRST_RECOVERY, benchmark=(RIDE, 240))))
    )
    # A ride of other numbers under the same id, on the same FTP.
    other = stored_copy(
        made(inputs_of(FIRST_RECOVERY, benchmark=(another_ride().ride, SERIES_FTP)))
    )
    assert other["benchmark"] == {**WRITTEN, "ride_sha256": another_ride().ride_sha256}
    assert not same_inputs(copy, other)


def test_a_week_that_wishes_no_ride_is_the_same_plan_with_and_without_a_series() -> None:
    monday = FIRST_RECOVERY.replace(day=25)

    assert same_inputs(
        stored_copy(made(inputs_of(monday))), stored_copy(made(inputs_of(monday, benchmark=None)))
    )


# --- left out ------------------------------------------------------------------------------


def test_a_week_left_out_is_said_from_the_copy_as_from_the_plan_made() -> None:
    plans = [*twelve_weeks(), *twelve_weeks(series=False), small_week(), small_week(series=False)]

    said = [benchmark_left_out(stored_copy(plan), plan.built.week.sessions) for plan in plans]

    assert said == [left_out_of_the_plan(plan) for plan in plans]
    # Only the small week asked for the ride left it out.
    assert said == [False] * 24 + [True, False]


def test_a_week_that_holds_the_ride_left_none_out_and_one_that_lost_it_did() -> None:
    plan = made(inputs_of(FIRST_RECOVERY))
    copy = stored_copy(plan)
    sessions = plan.built.week.sessions
    [ride] = benchmarks.rides(sessions)

    assert not benchmark_left_out(copy, sessions)
    # The same copy over the week's sessions that stand once the ride no longer does.
    assert benchmark_left_out(copy, [one for one in sessions if one is not ride])
    assert benchmark_left_out(copy, ())
    # A copy asked for none says nothing, whatever the sessions.
    assert not benchmark_left_out({}, ())
    assert not benchmark_left_out({}, sessions)
