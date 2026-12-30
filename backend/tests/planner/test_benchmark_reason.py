"""Why a session is in its week, in a sentence (`app.planner.benchmarks.session_reason_sentence`;
follow-up to step B4).

A benchmark ride says its own sentence, which the athlete accepted on 2026-12-30; every other
session says its reason's, said of its sport, exactly as before. Only the sentence is chosen,
when a session is read: the ride's reason stays `fill`. One function decides it, and nothing
of the application says a reason around it, which the last tests here hold by reading the
code. Everything here is made up but the shipped files' ids.
"""

import re
from pathlib import Path
from typing import get_args

import pytest

import app
from app.methodology.benchmark_rides import is_benchmark, shipped
from app.methodology.loader import INSTALLED_DIR, load_installed
from app.methodology.schema import Sport
from app.methodology.threshold_tests import template_ids
from app.planner.benchmarks import REASON, session_reason_sentence
from app.planner.model import REASONS_BY_SPORT, Reason, reason_sentence
from tests.planner.test_benchmark_session import made
from tests.strategies import shipped_threshold_tests

REASONS: tuple[Reason, ...] = get_args(Reason)
SPORTS: tuple[Sport, ...] = get_args(Sport)
# The sentence as the athlete accepted it, to the letter.
ACCEPTED = "The benchmark ride of your series: the same watts each time."
EVERY_OTHER = {
    sentence for by_reason in REASONS_BY_SPORT.values() for sentence in by_reason.values()
}


def other_ids() -> list[str | None]:
    """Every template a session that is no benchmark ride can have: each key and fill
    template of each shipped methodology, in every phase, each threshold test, an id no
    file has, and none, which is a session the coach wrote."""
    of_the_files = {
        one for loaded in load_installed(INSTALLED_DIR).values() for one in template_ids(loaded)
    }
    of_the_tests = {test.id for test in shipped_threshold_tests().file.tests}
    assert of_the_files
    assert of_the_tests
    return [*sorted(of_the_files), *sorted(of_the_tests), "a_made_up_template", None]


def test_the_sentence_is_the_one_the_athlete_accepted() -> None:
    assert REASON == ACCEPTED
    # It is no reason's sentence of any sport: a ride that said it was told apart.
    assert REASON not in EVERY_OTHER
    # No number: nothing in it follows the series' watts.
    assert not re.search(r"\d", REASON)
    assert REASON.endswith(".")


@pytest.mark.parametrize("reason", REASONS)
@pytest.mark.parametrize("sport", SPORTS)
def test_a_benchmark_says_its_own_sentence_whatever_its_reason(
    reason: Reason, sport: Sport
) -> None:
    """The ride's reason is `fill` and its sport the bike; the sentence does not rest on
    either, so no value a stored row could hold brings the easy rides' sentence back."""
    benchmarks = shipped().file.benchmarks
    assert benchmarks

    for benchmark in benchmarks:
        assert session_reason_sentence(benchmark.id, reason, sport) == ACCEPTED


@pytest.mark.parametrize("reason", REASONS)
@pytest.mark.parametrize("sport", SPORTS)
def test_every_other_session_says_its_reasons_sentence_as_before(
    reason: Reason, sport: Sport
) -> None:
    for template_id in other_ids():
        assert not is_benchmark(template_id)
        said = session_reason_sentence(template_id, reason, sport)

        assert said == reason_sentence(reason, sport) == REASONS_BY_SPORT[sport][reason], (
            template_id
        )
        assert said != ACCEPTED


def test_an_easy_ride_still_says_the_easy_rides_sentence() -> None:
    assert (
        session_reason_sentence("bike_endurance_trainer", "fill", "bike")
        == "Easy riding that brings the week to its load."
    )
    assert session_reason_sentence(None, "fill", "bike") == (
        "Easy riding that brings the week to its load."
    )


def test_the_ride_the_planner_makes_keeps_its_reason_and_says_its_own_sentence() -> None:
    ride = made()

    # Nothing of the session changed: the reason the planner gives it, and the table holds.
    assert (ride.reason, ride.key, ride.template_id) == ("fill", False, shipped().ride.id)
    assert session_reason_sentence(ride.template_id, ride.reason, ride.sport) == ACCEPTED


def test_the_planner_has_three_reasons_and_no_fourth_for_the_ride() -> None:
    assert REASONS == ("key", "long", "fill")
    assert set(REASONS_BY_SPORT) == set(SPORTS)
    assert all(set(by_reason) == set(REASONS) for by_reason in REASONS_BY_SPORT.values())


# --- one place says a reason -------------------------------------------------------------------

_APP = Path(app.__file__).parent
_MODEL = _APP / "planner" / "model.py"
_BENCHMARKS = _APP / "planner" / "benchmarks.py"
_PLANNED = _APP / "api" / "planned.py"


def naming(pattern: str) -> set[Path]:
    """The modules of the application whose code matches `pattern`."""
    found = {
        path for path in _APP.rglob("*.py") if re.search(pattern, path.read_text(encoding="utf-8"))
    }
    assert found, pattern
    return found


def test_only_the_one_function_asks_for_a_reasons_sentence() -> None:
    """`reason_sentence` knows nothing of a template: whatever called it itself would call
    a benchmark ride easy riding again. Only its own module and the one function name it,
    and only the model holds the table behind it."""
    assert naming(r"\breason_sentence\b") == {_MODEL, _BENCHMARKS}
    assert naming(r"\bREASONS_BY_SPORT\b") == {_MODEL}


def test_only_the_routes_one_place_makes_an_answers_reason() -> None:
    """An answer's reason, its case and its sentence, is made in one function of
    `app.api.planned`, from the one function of the planner: a stored session, a session
    made and not stored and whatever copies either say the same."""
    assert naming(r"\bsession_reason_sentence\b") == {_BENCHMARKS, _PLANNED}
    assert naming(r"(?<!class )\bSessionReason\(") == {_PLANNED}
    made_at = re.findall(r"(?<!class )\bSessionReason\(", _PLANNED.read_text(encoding="utf-8"))
    assert len(made_at) == 1
