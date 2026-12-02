"""What the probe must never do: touch a database, let the application write, print the personal.

Nothing here reaches Intervals.icu: the one process started imports the module and
prints the names of the modules loaded, and every client is the stand-in's.
"""

import io
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from app.main import create_app
from app.publishing import probe
from tests.conftest import make_settings
from tests.ingestion.fake_calendar import Fault
from tests.publishing.conftest import FREE_DAY, KEY, Harness

BACKEND_DIR = Path(__file__).resolve().parents[2]
APP_DIR = BACKEND_DIR / "app"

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


# --- no database -----------------------------------------------------------------------------


def test_importing_the_probe_loads_no_database_code() -> None:
    assert database_modules_loaded_by_importing("app.publishing.probe") == ""


def test_the_check_above_sees_database_code_where_there_is_some() -> None:
    # The application itself loads it, so an empty answer above means something.
    loaded = database_modules_loaded_by_importing("app.main").split(",")
    assert "sqlalchemy" in loaded
    assert "app.db" in loaded


def test_the_probe_builds_none_of_the_applications_settings() -> None:
    source = (APP_DIR / "publishing" / "probe.py").read_text()

    assert "get_settings" not in source
    assert "Settings(" not in source


# --- the application writes nothing ----------------------------------------------------------

WRITES = re.compile(
    r"\b(upsert_events|delete_events_by_external_id|delete_events_by_id|update_event"
    r"|delete_event|allow_writes)\b"
)


def test_only_the_client_and_the_probe_name_a_write() -> None:
    # The pull request that brings the publisher changes this test on purpose: until
    # then nothing in the application but the client itself and the probe, run by hand,
    # may name one of the client's writes or build a client that may write.
    naming = {
        path.relative_to(APP_DIR).as_posix()
        for path in APP_DIR.rglob("*.py")
        if WRITES.search(path.read_text())
    }

    assert naming == {"ingestion/intervals.py", "publishing/probe.py"}


def test_the_application_hands_out_a_client_that_cannot_write() -> None:
    # The same pull request changes this one on purpose too.
    app = create_app(make_settings(intervals_api_key="made-up-key-for-the-factory"))

    client = app.state.intervals_client_factory()
    try:
        assert client.writes_allowed is False
    finally:
        client.close()


# --- nothing personal ------------------------------------------------------------------------


def test_nothing_personal_is_printed_in_any_mode(
    make_harness: Callable[..., Harness],
) -> None:
    # Every output of every test goes through the same check (Harness.run); here it is
    # shown to have had something to find: ids and a server's uid handed out, a failed
    # update by id, and a cleanup.
    harness = make_harness()
    harness.run()
    # The run's request 13 is step 6's write, an update whose path names the event's id.
    harness.calendar.fault_at(harness.calendar.next_request_number + 12, Fault.answer(404))
    failed = harness.run("--send", "--day", FREE_DAY.isoformat())
    harness.run("--clean", "--day", FREE_DAY.isoformat())

    assert "Step 6 failed: PUT /athlete/0/events/<its id>: HTTP 404." in failed.output
    assert harness.handed_out_ids
    assert harness.handed_out_uids - harness.sent_first
    for output in harness.outputs:
        harness.assert_nothing_personal(output)
        assert "Test Athlete" not in output
        assert "i0001" not in output
        assert KEY not in output


# --- the network -----------------------------------------------------------------------------


def test_no_test_of_the_probe_can_build_a_real_client(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTERVALS_API_KEY", KEY)

    with pytest.raises(pytest.fail.Exception):
        probe.connect_to_intervals(KEY, False)
    with pytest.raises(pytest.fail.Exception):
        probe.main([], out=io.StringIO())
