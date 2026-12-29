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
from pydantic import SecretStr

from app.ingestion import fit_check, garmin_check, rating_check
from app.main import create_app
from app.publishing import look, probe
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


# Widened by step 21 of stage 3: the look at the calendar (`app/publishing/look.py`) is
# held to everything the probe is held to here, but writing. Widened by pull request 3 of the
# check-in: so is the check of Intervals.icu's rating (`app/ingestion/rating_check.py`).
COMMANDS_RUN_BY_HAND = ("publishing.probe", "publishing.look", "ingestion.rating_check")


@pytest.mark.parametrize("command", COMMANDS_RUN_BY_HAND)
def test_importing_the_probe_loads_no_database_code(command: str) -> None:
    assert database_modules_loaded_by_importing(f"app.{command}") == ""


def test_the_check_above_sees_database_code_where_there_is_some() -> None:
    # The application itself loads it, so an empty answer above means something.
    loaded = database_modules_loaded_by_importing("app.main").split(",")
    assert "sqlalchemy" in loaded
    assert "app.db" in loaded


def test_the_probe_of_race_legs_opens_no_database() -> None:
    # Step B2 of stage 5, part 2: the probe of race legs builds its legs with the
    # planner's race day, whose package imports the database's models, so the check
    # above cannot hold it. It is held to opening none: no session, no engine, nothing
    # of `app.db` named in its source.
    source = (APP_DIR / "publishing" / "race_probe.py").read_text()

    for name in ("app.db", "get_session", "create_engine", "Session", "DATABASE_URL"):
        assert name not in source, name


@pytest.mark.parametrize("command", [*COMMANDS_RUN_BY_HAND, "publishing.race_probe"])
def test_the_probe_builds_none_of_the_applications_settings(command: str) -> None:
    source = (APP_DIR / f"{command.replace('.', '/')}.py").read_text()

    assert "get_settings" not in source
    assert "Settings(" not in source


# --- only the publisher writes, and only with the switch on ----------------------------------

WRITES = re.compile(
    r"\b(upsert_events|delete_events_by_external_id|delete_events_by_id|update_event"
    r"|delete_event|allow_writes)\b"
)


def files_naming(pattern: re.Pattern[str]) -> set[str]:
    return {
        path.relative_to(APP_DIR).as_posix()
        for path in APP_DIR.rglob("*.py")
        if pattern.search(path.read_text())
    }


def test_only_the_client_the_probe_and_the_publisher_name_a_write() -> None:
    # Changed on purpose by the pull request that brings the publisher (step 13 of
    # stage 2): besides the client itself and the probe, run by hand, only the
    # publisher may name one of the client's writes, and it names two of them. Changed
    # on purpose by step B2 of stage 5, part 2: the probe of race legs, run by hand,
    # names one, its write of the three legs; its cleanup is the probe's.
    assert files_naming(WRITES) == {
        "ingestion/intervals.py",
        "publishing/probe.py",
        "publishing/publish.py",
        "publishing/race_probe.py",
    }
    named = set(WRITES.findall((APP_DIR / "publishing" / "publish.py").read_text()))
    assert named == {"upsert_events", "delete_events_by_id"}
    named = set(WRITES.findall((APP_DIR / "publishing" / "race_probe.py").read_text()))
    assert named == {"upsert_events"}


def test_only_post_publish_run_and_the_publish_job_start_a_publish() -> None:
    # Changed on purpose by step 14 of stage 2: the scheduled publish job shares
    # the route's function, as the sync job shares sync_once. The run itself is
    # still imported by the route's module alone.
    imports = re.compile(
        r"^(from app\.publishing\.publish import|import app\.publishing\.publish)", re.M
    )
    assert files_naming(imports) == {"api/publish.py"}
    assert files_naming(re.compile(r"\bpublish_once\b")) == {"api/publish.py", "api/jobs.py"}


def test_only_the_publish_routes_import_the_check_and_the_answers() -> None:
    # Step 21 of stage 3: the check for outside edits and the athlete's answers are
    # started by the publish routes alone (`POST /publish/check`, `POST /publish/run`
    # and the job through `publish_once`, `POST /publish/outside/{id}`).
    for module in ("check", "answers"):
        imports = re.compile(
            rf"^(from app\.publishing\.{module} import|import app\.publishing\.{module}"
            rf"|from app\.publishing import .*\b{module}\b)",
            re.M,
        )
        assert files_naming(imports) == {"api/publish.py"}, module


def test_the_application_hands_out_a_client_that_writes_only_with_the_switch_on() -> None:
    # Changed on purpose by the same pull request: the switch, ALLOW_INTERVALS_WRITES,
    # decides, whatever the key it is made with. Each client is built only to read the
    # property: nothing is sent.
    off = create_app(make_settings())
    on = create_app(make_settings(allow_intervals_writes=True))

    for app, writes in ((off, False), (on, True)):
        client = app.state.intervals_client_factory(SecretStr("a-made-up-key"))
        try:
            assert client.writes_allowed is writes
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
    # The look goes the probe's way to the real service, so the same refusal holds it.
    with pytest.raises(pytest.fail.Exception):
        look.main([], out=io.StringIO())
    # So does the check of Intervals.icu's rating.
    with pytest.raises(pytest.fail.Exception):
        rating_check.main([], out=io.StringIO())
    # The check of the FIT reader has a way of its own, refused in every test
    # (`tests/conftest.py`).
    with pytest.raises(pytest.fail.Exception):
        fit_check.connect_to_intervals(KEY)
    with pytest.raises(pytest.fail.Exception):
        fit_check.main([], out=io.StringIO(), err=io.StringIO())
    # So has the check of Garmin's data, to both services and to the keychain.
    key = SecretStr(KEY)
    with pytest.raises(pytest.fail.Exception):
        garmin_check.connect_to_intervals(KEY)
    with pytest.raises(pytest.fail.Exception):
        garmin_check.open_garmin(key)
    with pytest.raises(pytest.fail.Exception):
        garmin_check.garmin_key()
    with pytest.raises(pytest.fail.Exception):
        garmin_check.main([], out=io.StringIO(), err=io.StringIO())
    with pytest.raises(pytest.fail.Exception):
        garmin_check.main([], read_key=lambda: key, out=io.StringIO(), err=io.StringIO())
