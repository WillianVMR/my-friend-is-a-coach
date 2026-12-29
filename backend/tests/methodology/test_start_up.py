"""The installed methodologies are read once, when the application starts (spec 9.1)."""

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.methodology.benchmark_rides import BENCHMARKS_FILE, shipped
from app.methodology.errors import MethodologyError
from app.methodology.loader import INSTALLED_DIR, Installed
from app.methodology.threshold_tests import THRESHOLD_TESTS_FILE, LoadedThresholdTests
from tests.conftest import make_settings
from tests.methodology.documents import document, write


def test_the_application_starts_with_the_shipped_files() -> None:
    app = create_app(make_settings())

    installed = app.state.methodologies
    assert isinstance(installed, Installed)
    polarized = installed["polarized_80_20"]
    shipped = (INSTALLED_DIR / "polarized_80_20.yaml").read_bytes()
    assert polarized.sha256 == hashlib.sha256(shipped).hexdigest()


def test_the_application_reads_another_directory_when_told(tmp_path: Path) -> None:
    write(tmp_path, document())

    app = create_app(make_settings(), methodologies_dir=tmp_path)

    assert list(app.state.methodologies) == ["made_up"]


def test_a_file_that_fails_stops_the_start_naming_the_file_and_the_field(
    tmp_path: Path,
) -> None:
    broken = document()
    broken["key_sessions"]["templates"][1]["steps"][0]["duration"] = 15
    write(tmp_path, broken)

    with pytest.raises(MethodologyError) as refused:
        create_app(make_settings(), methodologies_dir=tmp_path)

    assert refused.value.lines == (
        "made_up.yaml: key_sessions.templates[1].steps[0].duration: "
        "a duration is written with units, like 15m or 1h30m",
    )


def test_health_still_answers_with_the_methodologies_loaded(tmp_path: Path) -> None:
    write(tmp_path, document())

    with TestClient(create_app(make_settings(), methodologies_dir=tmp_path)) as client:
        response = client.get("/health")

    assert response.status_code == 200


def test_coach_notes_that_state_a_number_the_file_does_not_give_stop_the_start(
    tmp_path: Path,
) -> None:
    # Made up: no 12 is in what get_methodology returns for document().
    write(tmp_path, document())
    (tmp_path / "made_up.coach.md").write_text(
        "<!-- Reviewed and accepted by the athlete on 2026-12-08. -->\n\n"
        "## Made up\n\nA trial of 12 subjects. [a-2001]\n"
    )

    with pytest.raises(MethodologyError) as refused:
        create_app(make_settings(), methodologies_dir=tmp_path)

    assert refused.value.lines == (
        "made_up.coach.md: the coach notes state numbers that get_methodology does not give "
        "for the file: 12",
    )


def test_the_application_starts_with_notes_whose_numbers_hold(tmp_path: Path) -> None:
    write(tmp_path, document())
    (tmp_path / "made_up.coach.md").write_text(
        "<!-- Reviewed and accepted by the athlete on 2026-12-08. -->\n\n"
        "## Made up\n\nLow aims at 70% of the week's time. [file]\n"
    )

    app = create_app(make_settings(), methodologies_dir=tmp_path)

    assert app.state.methodologies["made_up"].notes is not None


def test_the_application_starts_with_the_three_threshold_tests() -> None:
    app = create_app(make_settings())

    loaded = app.state.threshold_tests
    assert isinstance(loaded, LoadedThresholdTests)
    assert loaded.sha256 == hashlib.sha256(THRESHOLD_TESTS_FILE.read_bytes()).hexdigest()
    assert [test.marker for test in loaded.file.tests] == ["ftp", "threshold_pace", "css"]


def test_the_application_reads_another_tests_file_when_told(tmp_path: Path) -> None:
    other = tmp_path / "other_tests.yaml"
    other.write_bytes(THRESHOLD_TESTS_FILE.read_bytes())

    app = create_app(make_settings(), threshold_tests_file=other)

    assert app.state.threshold_tests.file_name == "other_tests.yaml"


def test_a_threshold_tests_file_that_fails_stops_the_start_naming_the_file_and_the_field(
    tmp_path: Path,
) -> None:
    broken = tmp_path / "broken_tests.yaml"
    # The shipped file with the run's test turned to a bike: one problem, its sport.
    broken.write_text(
        THRESHOLD_TESTS_FILE.read_text(encoding="utf-8").replace(
            "marker: threshold_pace\n    sport: run\n",
            "marker: threshold_pace\n    sport: bike\n",
        ),
        encoding="utf-8",
    )

    with pytest.raises(MethodologyError) as refused:
        create_app(make_settings(), threshold_tests_file=broken)

    assert refused.value.lines == (
        "broken_tests.yaml: tests[1].sport: a test's sport is its marker's: "
        "bike for ftp, run for threshold_pace, swim for css",
    )


def test_a_test_whose_id_is_a_templates_stops_the_start_naming_the_test_and_the_file(
    tmp_path: Path,
) -> None:
    # The made-up file's key template `bike_made_up_tempo` and fill template
    # `bike_made_up_easy_trainer`, taken as the ids of the bike's and the swim's tests.
    methodologies = tmp_path / "methodologies"
    methodologies.mkdir()
    write(methodologies, document())
    clashing = tmp_path / "clashing_tests.yaml"
    clashing.write_text(
        THRESHOLD_TESTS_FILE.read_text(encoding="utf-8")
        .replace("id: bike_ftp_test_20\n", "id: bike_made_up_tempo\n")
        .replace("id: swim_css_test\n", "id: bike_made_up_easy_trainer\n"),
        encoding="utf-8",
    )

    with pytest.raises(MethodologyError) as refused:
        create_app(make_settings(), methodologies_dir=methodologies, threshold_tests_file=clashing)

    assert refused.value.lines == (
        "clashing_tests.yaml: tests[0].id: bike_made_up_tempo is the id of a template of "
        "made_up.yaml: a test's id is no template's",
        "clashing_tests.yaml: tests[2].id: bike_made_up_easy_trainer is the id of a "
        "template of made_up.yaml: a test's id is no template's",
    )


def test_the_shipped_tests_share_no_id_with_a_shipped_template() -> None:
    app = create_app(make_settings())

    assert {test.id for test in app.state.threshold_tests.file.tests} == {
        "bike_ftp_test_20",
        "run_threshold_test_30",
        "swim_css_test",
    }
    assert len(app.state.methodologies) == 4


def test_the_application_starts_with_the_shipped_benchmark() -> None:
    assert create_app(make_settings()).state.benchmarks == shipped()


def test_the_application_reads_another_benchmarks_file_when_told(tmp_path: Path) -> None:
    other = tmp_path / "other_benchmarks.yaml"
    other.write_bytes(BENCHMARKS_FILE.read_bytes())

    app = create_app(make_settings(), benchmarks_file=other)

    assert app.state.benchmarks.file_name == "other_benchmarks.yaml"


def test_a_benchmarks_file_that_fails_stops_the_start_naming_the_file_and_the_field(
    tmp_path: Path,
) -> None:
    broken = tmp_path / "broken_benchmarks.yaml"
    broken.write_text(
        BENCHMARKS_FILE.read_text(encoding="utf-8").replace("sport: bike", "sport: run"),
        encoding="utf-8",
    )

    with pytest.raises(MethodologyError) as refused:
        create_app(make_settings(), benchmarks_file=broken)

    assert refused.value.lines == (
        "broken_benchmarks.yaml: benchmarks[0].sport: "
        "a benchmark's sport is bike, the only one for now",
    )


@pytest.mark.parametrize(
    ("taken", "said"),
    [
        (
            "bike_made_up_tempo",
            "of a template of made_up.yaml: a benchmark's id is no template's",
        ),
        (
            "bike_made_up_easy_trainer",
            "of a template of made_up.yaml: a benchmark's id is no template's",
        ),
        (
            "bike_ftp_test_20",
            "of a test of threshold_tests.yaml: a benchmark's id is no test's",
        ),
    ],
    ids=["a key template's", "a fill template's", "a test's"],
)
def test_a_benchmark_whose_id_is_taken_stops_the_start(
    tmp_path: Path, taken: str, said: str
) -> None:
    methodologies = tmp_path / "methodologies"
    methodologies.mkdir()
    write(methodologies, document())
    clashing = tmp_path / "clashing_benchmarks.yaml"
    clashing.write_text(
        BENCHMARKS_FILE.read_text(encoding="utf-8").replace(
            "id: benchmark_ride\n", f"id: {taken}\n"
        ),
        encoding="utf-8",
    )

    with pytest.raises(MethodologyError) as refused:
        create_app(make_settings(), methodologies_dir=methodologies, benchmarks_file=clashing)

    assert refused.value.lines == (
        f"clashing_benchmarks.yaml: benchmarks[0].id: {taken} is the id {said}",
    )
