"""The probe's key and command line: no database, no .env unless named, nothing sent without a key.

Every file here is written by the test under `tmp_path`; no real .env is read.
"""

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.publishing.conftest import KEY, Harness

NO_KEY = (
    "No Intervals.icu API key: set INTERVALS_API_KEY, or give a file that sets it"
    " with --env-file. Nothing was sent."
)
FILE_KEY = "made-up-key-from-the-file-41c2"


def env_file(tmp_path: Path, *lines: str) -> Path:
    path = tmp_path / "made-up.env"
    path.write_text("\n".join(lines) + "\n")
    return path


def a_file_like_the_developers(tmp_path: Path) -> Path:
    """Lines the application's settings would read, one naming a remote database."""
    return env_file(
        tmp_path,
        "# made up: a database on another machine, which nothing here may read",
        "DATABASE_URL=postgresql://made-up-user:made-up-password@db.remote.invalid/coach",
        "ALLOW_REMOTE_DATABASE=true",
        "SESSION_SECRET=too-short",
        "TRUSTED_PROXY_HOPS=not-a-number",
        f"INTERVALS_API_KEY={FILE_KEY}",
        "SOMETHING_ELSE_ENTIRELY=1",
    )


def test_the_key_comes_from_the_environment(harness: Harness) -> None:
    outcome = harness.run()

    assert outcome.code == 0
    assert harness.connects == [(KEY, False)]


def test_the_key_comes_from_the_file_named_and_its_other_lines_are_ignored(
    harness: Harness, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("INTERVALS_API_KEY")

    outcome = harness.run("--env-file", str(a_file_like_the_developers(tmp_path)))

    assert outcome.code == 0
    assert harness.connects == [(FILE_KEY, False)]
    assert FILE_KEY not in outcome.output
    assert "remote.invalid" not in outcome.output


def test_the_environment_wins_over_the_file(harness: Harness, tmp_path: Path) -> None:
    outcome = harness.run("--env-file", str(a_file_like_the_developers(tmp_path)))

    assert outcome.code == 0
    assert harness.connects == [(KEY, False)]


def test_an_empty_key_in_the_environment_is_no_key(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INTERVALS_API_KEY", "")

    outcome = harness.run()

    assert (outcome.code, outcome.lines) == (1, [NO_KEY])
    assert harness.connects == []


def test_without_a_key_nothing_is_asked(
    harness: Harness, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("INTERVALS_API_KEY")
    without_key = env_file(tmp_path, "DATABASE_URL=postgresql://made-up@db.remote.invalid/x")

    for argv in ([], ["--env-file", str(without_key)], ["--send", "--day", "2027-02-04"]):
        outcome = harness.run(*argv)

        assert (outcome.code, outcome.lines) == (1, [NO_KEY])
    assert harness.connects == []
    assert harness.calendar.requests == []


def test_a_file_that_is_not_there_is_said_and_nothing_is_asked(
    harness: Harness, tmp_path: Path
) -> None:
    outcome = harness.run("--env-file", str(tmp_path / "not-there.env"))

    assert (outcome.code, outcome.lines) == (
        1,
        ["There is no file at the path given with --env-file. Nothing was sent."],
    )
    assert harness.connects == []


def test_with_no_file_named_no_file_is_read(
    harness: Harness, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # A .env in the directory the probe runs from is not read unless it is named.
    monkeypatch.delenv("INTERVALS_API_KEY")
    env_file(tmp_path, f"INTERVALS_API_KEY={FILE_KEY}").rename(tmp_path / ".env")
    monkeypatch.chdir(tmp_path)

    outcome = harness.run()

    assert (outcome.code, outcome.lines) == (1, [NO_KEY])


# --- the command line ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        ["--send"],
        ["--clean"],
        ["--clean", "--send"],
        ["--day", "2027-02-04"],
        ["--send", "--day", "2027-02-30"],
        ["--send", "--day", "4 February"],
        ["--attempt", "0"],
        ["--attempt", "100"],
        ["--attempt", "two"],
        ["--attempt", "-1"],
        ["--clean", "--day", "2027-02-04", "--attempt", "2"],
        ["--sned", "--day", "2027-02-04"],
    ],
)
def test_a_mistyped_command_line_is_a_usage_error(
    make_harness: Callable[..., Harness], argv: list[str]
) -> None:
    harness = make_harness()

    outcome = harness.run(*argv)

    assert outcome.code == 2
    assert harness.connects == []


@pytest.mark.parametrize("attempt", ["1", "99"])
def test_an_attempt_from_1_to_99_is_taken(harness: Harness, attempt: str) -> None:
    assert harness.run("--attempt", attempt).code == 0
