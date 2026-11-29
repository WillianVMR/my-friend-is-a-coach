"""Create the PASSWORD_HASH line for .env or the host's environment settings.

uv run python -m app.auth.cli
"""

import getpass
import sys

from app.auth.passwords import hash_password

MIN_PASSWORD_LENGTH = 12


def main() -> int:
    password = getpass.getpass("New password: ")
    if len(password) < MIN_PASSWORD_LENGTH:
        print(f"Use at least {MIN_PASSWORD_LENGTH} characters.", file=sys.stderr)
        return 1
    if getpass.getpass("Repeat it: ") != password:
        print("The two passwords do not match.", file=sys.stderr)
        return 1

    # Single quotes keep the hash's `$` signs literal in .env files.
    print(f"PASSWORD_HASH='{hash_password(password)}'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
