"""The installed methodologies are read once, when the application starts (spec 9.1)."""

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.methodology.errors import MethodologyError
from app.methodology.loader import INSTALLED_DIR, Installed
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
