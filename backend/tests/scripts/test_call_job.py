"""The script the scheduled workflow runs (spec 5.5).

It is run here against a stand-in for the service on this machine. Nothing real
is called, and the secret is made up.
"""

import os
import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import uvicorn

from app.main import create_app
from tests.conftest import make_settings

SCRIPT = Path(__file__).resolve().parents[3] / ".github" / "scripts" / "call-job.sh"

SECRET = "a-job-secret-made-up-for-the-tests-0123456789"
JOB = "POST /api/internal/jobs/sync"
JOBS_PATH = "/api/internal/jobs/"

# The sentence of a 409, one per job (spec 5.5): the reason each job gives is its own.
CANNOT = {
    "sync": "The service cannot sync as things stand (409). Its Settings screen says why.",
    "publish": (
        "The service cannot publish as things stand (409). Publishing is turned off there, "
        "or no API key is set: Planning and Settings say which."
    ),
    # The adaptation job never answers 409; were it to, it would get the sentence of a
    # job of any other name, which names no reason.
    "adapt": "The service cannot run the adapt job as things stand (409).",
    # Nor does the Garmin job.
    "garmin": "The service cannot run the garmin job as things stand (409).",
}

# What the application answers on /health, to the letter.
AWAKE = (200, "application/json", '{"status":"ok"}')
# What the host may answer for a service that is not up: a page of its own, or an error.
LOADING_PAGE = (200, "text/html", "<html><title>Starting</title>the-host's-own-page</html>")
NOT_UP = (503, "text/plain", "no-server")

# What a job would never say, and what must not reach a public log if it did.
BODY_OF_THE_JOB = "11 of the 12 activities stored for this period are missing"


class Service:
    """A stand-in for the deployed service: its health check, its job, and what was asked."""

    def __init__(self) -> None:
        # Answers of /health, one per call; the last one is repeated.
        self.health: list[tuple[int, str, str]] = [AWAKE]
        self.job_status = 204
        self.asked: list[str] = []
        self.sent_as_secret: list[str | None] = []
        service = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                service.asked.append(f"GET {self.path}")
                if self.path != "/health":
                    self._answer(404, "text/plain", "")
                    return
                answer = service.health.pop(0) if len(service.health) > 1 else service.health[0]
                self._answer(*answer)

            def do_POST(self) -> None:
                service.asked.append(f"POST {self.path}")
                service.sent_as_secret.append(self.headers.get("Authorization"))
                # Any job: the script is told which, and the path is all it adds.
                known = self.path.startswith(JOBS_PATH)
                self._answer(service.job_status if known else 404, "text/plain", BODY_OF_THE_JOB)

            def _answer(self, status: int, kind: str, body: str) -> None:
                data = b"" if status == 204 else body.encode()
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, format: str, *args: object) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        # It looks for its end often, so that closing it does not hold a test up.
        self._thread = threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )
        self._thread.start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()


@pytest.fixture(autouse=True)
def the_script_is_here() -> None:
    if not SCRIPT.is_file():
        # A container that mounts only the backend has no workflow scripts.
        # CI checks out the whole repository, so there it is an error.
        if os.environ.get("CI"):
            pytest.fail(f"The script is missing: {SCRIPT}")
        pytest.skip("the workflow's scripts are not here")


@pytest.fixture
def service() -> Iterator[Service]:
    stand_in = Service()
    yield stand_in
    stand_in.close()


def run_the_script(
    arguments: list[str], environment: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    bash = shutil.which("bash")
    assert bash is not None
    return subprocess.run(  # noqa: S603  (our own script, with what the test wrote)
        [bash, str(SCRIPT), *arguments],
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def call(
    service: Service | None, *arguments: str, **settings: str
) -> subprocess.CompletedProcess[str]:
    """Run the script as the workflow does, without its waits unless a test asks for them."""
    environment = {
        "PATH": os.environ["PATH"],
        "JOB_SECRET": SECRET,
        # No padding and no pause between health checks, so the tests are quick.
        "RUN_SECONDS": "0",
        "POLL_SECONDS": "0.05",
        "WAKE_SECONDS": "5",
    }
    if service is not None:
        environment["SERVICE_URL"] = service.url
    environment.update(settings)
    return run_the_script(list(arguments or ("sync",)), environment)


# --- when it works ----------------------------------------------------------------------


def test_it_calls_the_job_with_the_secret_and_says_that_it_ran(service: Service) -> None:
    done = call(service)

    assert done.returncode == 0
    assert done.stdout == "The sync job ran.\n"
    assert done.stderr == ""
    # It asked whether the service is up before it called the job.
    assert service.asked == ["GET /health", JOB]
    assert service.sent_as_secret == [f"Bearer {SECRET}"]


def test_it_waits_for_a_sleeping_service_before_it_calls_the_job(service: Service) -> None:
    # Whatever the host answers meanwhile is not the application: an error, or
    # a page of the host's own with a status of 200 (spec 5.4).
    service.health = [NOT_UP, LOADING_PAGE, LOADING_PAGE, AWAKE]

    done = call(service)

    assert done.returncode == 0
    assert done.stdout == "The sync job ran.\n"
    assert service.asked == ["GET /health"] * 4 + [JOB]


def test_a_slash_at_the_end_of_the_address_does_no_harm(service: Service) -> None:
    done = call(service, SERVICE_URL=f"{service.url}/")

    assert done.returncode == 0
    assert service.asked == ["GET /health", JOB]


# --- when it does not -------------------------------------------------------------------


# The same for every job; only the 409 differs (CANNOT).
ANSWERS = [
    (
        401,
        "The service refused the job secret (401). JOB_SECRET in this repository's "
        "Actions secrets is not the one set on the service.",
    ),
    (
        403,
        "No job secret is set on the service (403). Set JOB_SECRET in the service's environment.",
    ),
    (409, None),
    (502, "Intervals.icu refused the key or could not be reached (502)."),
    (503, "Intervals.icu limits the calls (503). The next run tries again."),
    (
        404,
        "The service has no such job (404). Check SERVICE_URL, and that the service is up to date.",
    ),
    (500, "The service answered 500."),
]


@pytest.mark.parametrize("job", ["sync", "publish", "adapt", "garmin"])
@pytest.mark.parametrize(("status", "said"), ANSWERS)
def test_any_answer_but_204_fails_the_run_in_a_sentence_of_its_own(
    service: Service, job: str, status: int, said: str | None
) -> None:
    service.job_status = status

    done = call(service, job)

    assert done.returncode == 1
    assert done.stdout == f"{said or CANNOT[job]}\n"
    assert done.stderr == ""
    assert service.asked == ["GET /health", f"POST {JOBS_PATH}{job}"]


def test_the_publish_job_says_that_it_ran(service: Service) -> None:
    done = call(service, "publish")

    assert done.returncode == 0
    assert done.stdout == "The publish job ran.\n"
    assert service.asked == ["GET /health", f"POST {JOBS_PATH}publish"]


def test_the_adapt_job_says_that_it_ran(service: Service) -> None:
    done = call(service, "adapt")

    assert done.returncode == 0
    assert done.stdout == "The adapt job ran.\n"
    assert service.asked == ["GET /health", f"POST {JOBS_PATH}adapt"]


def test_the_garmin_job_says_that_it_ran(service: Service) -> None:
    done = call(service, "garmin")

    assert done.returncode == 0
    assert done.stdout == "The garmin job ran.\n"
    assert service.asked == ["GET /health", f"POST {JOBS_PATH}garmin"]


def test_a_409_of_any_other_job_names_the_job_and_no_reason_of_the_sync_or_the_publish(
    service: Service,
) -> None:
    service.job_status = 409

    done = call(service, "drift")

    assert done.returncode == 1
    assert done.stdout == "The service cannot run the drift job as things stand (409).\n"


def test_it_gives_up_on_a_service_that_never_wakes_and_calls_no_job(service: Service) -> None:
    service.health = [LOADING_PAGE]

    done = call(service, WAKE_SECONDS="1")

    assert done.returncode == 1
    assert done.stdout == "The service did not wake up within 1 seconds.\n"
    assert done.stderr == ""
    assert JOB not in service.asked


def test_a_service_that_cannot_be_reached_at_all_is_said_the_same_way(service: Service) -> None:
    nowhere = f"http://127.0.0.1:{service.port}"
    service.close()

    done = call(None, SERVICE_URL=nowhere, WAKE_SECONDS="1")

    assert done.returncode == 1
    assert done.stdout == "The service did not wake up within 1 seconds.\n"
    # Nothing of what curl has to say: its errors name the host.
    assert done.stderr == ""


@pytest.mark.parametrize("missing", ["SERVICE_URL", "JOB_SECRET"])
def test_without_the_address_or_the_secret_it_says_which_and_calls_nothing(
    service: Service, missing: str
) -> None:
    done = call(service, **{missing: ""})

    assert done.returncode == 1
    assert done.stdout == (f"{missing} is not set. Add it to this repository's Actions secrets.\n")
    assert service.asked == []


def test_it_has_to_be_told_which_job(service: Service) -> None:
    environment = {"PATH": os.environ["PATH"], "SERVICE_URL": service.url, "JOB_SECRET": SECRET}
    told: list[list[str]] = [[], ["sync", "again"], ["../../health"], ["Sync"]]
    for arguments in told:
        done = run_the_script(arguments, environment)

        assert done.returncode == 2
        assert done.stdout == "Usage: call-job.sh <job>, the job's name in small letters\n"
    assert service.asked == []


# --- what a public log may hold ---------------------------------------------------------------


@pytest.mark.parametrize("job", ["sync", "publish", "adapt", "garmin"])
@pytest.mark.parametrize("status", [204, 401, 403, 409, 502, 503, 404, 500])
def test_nothing_it_prints_names_the_service_the_secret_or_what_the_job_said(
    service: Service, job: str, status: int
) -> None:
    service.job_status = status
    service.health = [LOADING_PAGE, AWAKE]

    done = call(service, job)

    printed = done.stdout + done.stderr
    assert "127.0.0.1" not in printed
    assert str(service.port) not in printed
    assert SECRET not in printed
    assert BODY_OF_THE_JOB not in printed
    assert "the-host's-own-page" not in printed
    # One line, and nothing while it works: the times of its lines are public too.
    assert len(done.stdout.splitlines()) == 1


@pytest.mark.parametrize("job", ["sync", "publish", "adapt", "garmin"])
@pytest.mark.parametrize("status", [204, 409])
def test_every_run_takes_the_same_time_whatever_the_job_did(
    service: Service, job: str, status: int
) -> None:
    # A sync that brings in a new activity takes longer than one that finds
    # nothing, and a publish that sends takes longer than one with nothing to
    # send. A run's length is public, so it is always made up to the same.
    service.job_status = status
    started = time.monotonic()

    done = call(service, job, RUN_SECONDS="2")

    # At least RUN_SECONDS less one second: the script waits RUN_SECONDS less bash's
    # SECONDS, which counts the boundaries of whole seconds crossed since it started,
    # not the time elapsed, so a run is short by under a second according to where in
    # a second it began, whatever the job did. A run that does not wait at all, its
    # call to the stand-in taking well under a second, still fails here.
    assert time.monotonic() - started >= 2 - 1
    assert len(done.stdout.splitlines()) == 1


def test_a_run_that_called_nothing_is_not_made_longer(service: Service) -> None:
    started = time.monotonic()

    done = call(service, SERVICE_URL="", RUN_SECONDS="30")

    # Nothing was asked of the service, so its length says nothing about it.
    assert done.returncode == 1
    assert time.monotonic() - started < 10


# --- against the application itself -------------------------------------------------------
#
# The stand-in above answers the way this file says the service does. These
# run the script against the real application, so that the path, the header
# and the answer of /health are the ones it really has. No database and no
# Intervals.icu: without an API key the job stops before either.


@pytest.fixture
def serve() -> Iterator[Callable[..., str]]:
    """Start the application on this machine and give its address."""
    running: list[tuple[uvicorn.Server, threading.Thread]] = []

    def start(**settings: object) -> str:
        config = uvicorn.Config(
            create_app(make_settings(**settings)), host="127.0.0.1", port=0, log_level="error"
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        while not server.started:
            assert time.monotonic() < deadline, "the application did not start"
            time.sleep(0.01)
        running.append((server, thread))
        port = server.servers[0].sockets[0].getsockname()[1]
        return f"http://127.0.0.1:{port}"

    yield start
    for server, thread in running:
        server.should_exit = True
        thread.join()


def test_the_application_lets_the_script_in_with_the_secret(
    serve: Callable[..., str],
) -> None:
    address = serve(job_secret=SECRET)

    done = call(None, SERVICE_URL=address)

    # Let in, and at work: with no API key set the service cannot sync, which
    # is what its job says. A wrong path would say 404, a refused secret 401.
    assert done.stdout == (
        "The service cannot sync as things stand (409). Its Settings screen says why.\n"
    )
    assert done.returncode == 1


def test_the_application_lets_the_script_in_to_the_publish_job(
    serve: Callable[..., str],
) -> None:
    # Writes to Intervals.icu are off, as make_settings leaves them: the publish
    # job is refused before anything is read. Its database is one that cannot be
    # reached, so a 500 would say that something was.
    address = serve(job_secret=SECRET)

    done = call(None, "publish", SERVICE_URL=address)

    assert done.stdout == f"{CANNOT['publish']}\n"
    assert done.returncode == 1


@pytest.mark.db
def test_the_application_lets_the_script_in_to_the_adapt_job(
    serve: Callable[..., str], migrated_database: str
) -> None:
    # An empty database: before there is an athlete the job has nothing to write, and
    # answers 204. A wrong path would say 404, a refused secret 401.
    address = serve(job_secret=SECRET, database_url=migrated_database)

    done = call(None, "adapt", SERVICE_URL=address)

    assert done.stdout == "The adapt job ran.\n"
    assert done.returncode == 0


@pytest.mark.db
def test_the_application_lets_the_script_in_to_the_garmin_job(
    serve: Callable[..., str], migrated_database: str
) -> None:
    # No Garmin key and an empty database: nothing to throw away and nothing to ask.
    address = serve(job_secret=SECRET, database_url=migrated_database)

    done = call(None, "garmin", SERVICE_URL=address)

    assert done.stdout == "The garmin job ran.\n"
    assert done.returncode == 0


def test_the_application_refuses_the_script_with_another_secret(
    serve: Callable[..., str],
) -> None:
    address = serve(job_secret=SECRET)

    done = call(None, SERVICE_URL=address, JOB_SECRET="another-secret-made-up-for-the-tests-012345")

    assert done.stdout.startswith("The service refused the job secret (401).")


def test_the_application_without_a_job_secret_refuses_the_script(
    serve: Callable[..., str],
) -> None:
    address = serve()

    done = call(None, SERVICE_URL=address)

    assert done.stdout.startswith("No job secret is set on the service (403).")
