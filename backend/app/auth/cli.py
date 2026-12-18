"""Create the line for an account's password, for .env or the host's environment settings.

uv run python -m app.auth.cli          # the owner's: a PASSWORD_HASH line
uv run python -m app.auth.cli NAME     # another account's: its ACCOUNTS entry

Several accounts go in one ACCOUNTS value, their entries separated by `;`.
"""

import getpass
import sys

from app.auth.passwords import hash_password
from app.settings import ACCOUNT_NAME

MIN_PASSWORD_LENGTH = 12


def main(argv: list[str] | None = None) -> int:
    args = argv or []
    if len(args) > 1:
        print("Give one account name, or none for the owner's.", file=sys.stderr)
        return 1
    name = args[0] if args else None
    if name is not None and ACCOUNT_NAME.fullmatch(name) is None:
        print(
            "An account's name is 2 to 32 characters of lower case letters, digits, "
            "`-` and `_`, starting with a letter.",
            file=sys.stderr,
        )
        return 1

    password = getpass.getpass("New password: ")
    if len(password) < MIN_PASSWORD_LENGTH:
        print(f"Use at least {MIN_PASSWORD_LENGTH} characters.", file=sys.stderr)
        return 1
    if getpass.getpass("Repeat it: ") != password:
        print("The two passwords do not match.", file=sys.stderr)
        return 1

    # Single quotes keep the hash's `$` signs literal in .env files.
    if name is None:
        print(f"PASSWORD_HASH='{hash_password(password)}'")
    else:
        print(f"ACCOUNTS='{name}:{hash_password(password)}'")
        print(
            "With other accounts, join the entries inside one ACCOUNTS value with `;`.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
