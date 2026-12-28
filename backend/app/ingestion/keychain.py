"""Read a key from the Mac's keychain, for a command a person runs.

The key goes from the keychain to a `SecretStr` and nowhere else: it is in no file, and what
the command says is never printed, logged or put in an error. Only `app.ingestion.garmin_check`
reads one. The application's own key comes from its environment.
"""

import subprocess
from collections.abc import Callable
from typing import Any

from pydantic import SecretStr

SERVICE = "garmin-personal-api-key"

# macOS may ask the person to allow the read, and waits for the answer.
_SECONDS_TO_ANSWER = 120

type Run = Callable[..., subprocess.CompletedProcess[Any]]


def key_from_keychain(service: str = SERVICE, *, run: Run = subprocess.run) -> SecretStr | None:
    """The password kept for `service`, or None when there is none or it cannot be read."""
    try:
        ended = run(
            ["/usr/bin/security", "find-generic-password", "-s", service, "-w"],
            capture_output=True,
            text=True,
            timeout=_SECONDS_TO_ANSWER,
            check=False,
        )
    except OSError, subprocess.SubprocessError, UnicodeDecodeError:
        return None
    key = ended.stdout.strip()
    return SecretStr(key) if ended.returncode == 0 and key else None
