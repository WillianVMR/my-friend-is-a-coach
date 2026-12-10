"""The marker goal's pairs stand in a module of their own that loads no database code."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.athlete import goals, markers

BACKEND_DIR = Path(__file__).resolve().parents[2]

LOADED = (
    "import sys, {module}\n"
    "print(','.join(sorted(name for name in sys.modules"
    " if name.split('.')[0] in ('sqlalchemy', 'psycopg', 'alembic')"
    " or name == 'app.db' or name.startswith('app.db.'))))"
)


def database_modules_loaded_by_importing(module: str) -> str:
    """Import the module in a fresh interpreter; the database modules it loaded, by name."""
    result = subprocess.run(  # noqa: S603  (this interpreter, with a line the test wrote)
        [sys.executable, "-c", LOADED.format(module=module)],
        cwd=BACKEND_DIR,
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_goals_exports_the_pairs_of_the_markers_module_themselves() -> None:
    assert goals.MARKERS is markers.MARKERS
    assert goals.Marker is markers.Marker


@pytest.mark.parametrize("module", ["app.athlete.markers", "app.methodology.threshold_tests"])
def test_importing_the_pairs_loads_no_database_code(module: str) -> None:
    assert database_modules_loaded_by_importing(module) == ""
