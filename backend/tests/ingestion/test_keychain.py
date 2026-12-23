"""The read of a key from the Mac's keychain, with a stand-in for its command."""

import logging
import subprocess
from typing import Any

import pytest
from pydantic import SecretStr

from app.ingestion.keychain import SERVICE, key_from_keychain

KEY = "made-up-keychain-key"


class Security:
    """Stands in for `subprocess.run`, and keeps how it was called."""

    def __init__(self, result: subprocess.CompletedProcess[str] | Exception) -> None:
        self.result = result
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    def run(self, command: list[str], **options: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append((command, options))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def ended(code: int, out: str) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], code, out, "made-up-complaint")


def test_the_key_is_read_without_its_line_break() -> None:
    security = Security(ended(0, f"{KEY}\n"))

    assert key_from_keychain(run=security.run) == SecretStr(KEY)

    ((command, options),) = security.calls
    assert SERVICE == "garmin-personal-api-key"
    assert command == ["/usr/bin/security", "find-generic-password", "-s", SERVICE, "-w"]
    # macOS may ask the person first, so it is given two minutes. No shell sees any of it.
    assert options["timeout"] == 120
    assert options["capture_output"] is True
    assert not options.get("shell")


def test_another_service_may_be_named() -> None:
    security = Security(ended(0, KEY))

    key_from_keychain("made-up-service", run=security.run)

    assert security.calls[0][0][3] == "made-up-service"


@pytest.mark.parametrize(
    "result",
    [
        FileNotFoundError(),
        subprocess.TimeoutExpired("security", 120, output=KEY),
        UnicodeDecodeError("utf-8", KEY.encode(), 0, 1, "made up"),
        ended(44, KEY),
        ended(0, ""),
        ended(0, "\n"),
    ],
)
def test_no_key_is_none_and_nothing_is_told(
    result: subprocess.CompletedProcess[str] | Exception,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    with caplog.at_level(logging.DEBUG):
        assert key_from_keychain(run=Security(result).run) is None

    told = capfd.readouterr()
    assert (caplog.text, told.out, told.err) == ("", "", "")
