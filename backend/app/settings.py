"""Application settings, loaded from environment variables (spec 5.6).

Every secret lives in the environment. For local development the git-ignored
`.env` file at the repository root is read as well; real environment variables
win over it.
"""

import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self, get_args
from urllib.parse import parse_qs, urlsplit

from argon2 import extract_parameters
from argon2.exceptions import InvalidHashError
from argon2.low_level import Type
from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

# How hard the coach's model thinks, as the provider names its levels.
type CoachEffort = Literal["low", "medium", "high", "xhigh", "max"]

DEFAULT_COACH_MODEL = "claude-fable-5-2"

DEFAULT_OWNER_NAME = "owner"
# An account's name: lower case letters, digits, `-` and `_`, starting with a
# letter, 2 to 32 characters. It goes in a cookie and in a log line.
ACCOUNT_NAME = re.compile(r"[a-z][a-z0-9_-]{1,31}")
DEFAULT_COACH_EFFORT: CoachEffort = "high"

# The coach's numbers and the range each is held to at start-up: the loop does
# not check its bounds itself.
_COACH_BOUNDS = {
    "coach_turn_seconds": (10, 600),
    "coach_tool_rounds": (1, 20),
    "coach_max_output_tokens": (1000, 64000),
    "coach_turns_per_day": (1, 1000),
}


# Database hosts that are this machine: plain local addresses and `db`, the name
# of the PostgreSQL service in docker-compose.yml.
_LOCAL_DATABASE_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "db", "host.docker.internal"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        extra="ignore",
        # A rejected value may be a secret (a database URL carries a password),
        # and validation errors end up in start-up logs.
        hide_input_in_errors=True,
    )

    database_url: SecretStr
    # A database on another machine is refused unless this is true. It is off
    # by default so that a working tree cannot migrate or write to production
    # because its .env names the wrong database; the production image turns it on.
    allow_remote_database: bool = False
    # How long to wait for the database to accept a connection. A stalled
    # database then fails requests instead of hanging them. libpq's floor is 2.
    database_connect_timeout_seconds: int = Field(default=10, ge=2)
    session_secret: SecretStr = Field(min_length=32)
    # The owner's password (spec 5.6): the account of the first athlete, which a
    # login without a name opens. OWNER_NAME is that account's name.
    password_hash: SecretStr
    owner_name: str = DEFAULT_OWNER_NAME
    # The other accounts, declared by hand like the owner's: `name:hash` entries
    # separated by `;` (a hash holds `$` and `,`, never `:` or `;`). Read with
    # `declared_accounts()`; empty or unset means none.
    accounts: SecretStr | None = None
    session_cookie_secure: bool = True
    # The session ends this long after login; the cookie is not renewed by use.
    session_max_age_days: int = Field(default=30, ge=1)
    # Login attempts allowed per client address inside the window (spec 5.6).
    login_rate_limit_attempts: int = Field(default=5, ge=1)
    login_rate_limit_window_seconds: int = Field(default=15 * 60, ge=1)
    # Reverse proxies in front of the application that append the caller to
    # X-Forwarded-For. 0 means the header is never trusted. See app/auth/client.py.
    trusted_proxy_hops: int = Field(default=0, ge=0)
    # Personal API key for Intervals.icu (spec 7.1). Optional: the application
    # starts without it, and what needs it says that it is missing.
    intervals_api_key: SecretStr | None = None
    # What the Intervals.icu keys typed on Settings, and the day's Garmin token, are
    # encrypted with (spec 5.6). Optional: until it is set the server stores neither, and
    # everything else works. Changed or lost, the stored keys no longer open and are typed
    # again.
    credentials_key: SecretStr | None = Field(default=None, min_length=32)
    # The owner's Garmin Personal API key (spec 7.5). Optional: with it, the scheduled
    # Garmin job asks for a token once a day and fetches with it (spec 7.8).
    garmin_api_key: SecretStr | None = None
    # The last day of that key, as Garmin gave it. Optional: without it nothing says when
    # the key ends.
    garmin_key_ends: date | None = None
    # Writes to Intervals.icu (events on the athlete's calendar, spec 14.2) are
    # refused unless this is true. It is off by default so that nothing but
    # production can put anything on the athlete's calendar. Nothing sets it yet:
    # the pull request that brings the publisher turns it on in the production image.
    allow_intervals_writes: bool = False
    # What a scheduled job sends to be let in (spec 5.5). Optional: until it is
    # set, every job call is refused. Whoever holds it can start a job at will,
    # so it is held to the length of the session's secret.
    job_secret: SecretStr | None = Field(default=None, min_length=32)
    # Directory with the built frontend. Set in the production image, where the
    # API also serves the frontend (decision D21); unset in development.
    frontend_dist_dir: Path | None = None
    # The coach (spec 15). Without a provider, or without its key, the coach is
    # off and its routes say it is not connected; the application starts all the
    # same. The key is paid by the athlete's own credits.
    coach_provider: Literal["anthropic"] | None = None
    anthropic_api_key: SecretStr | None = None
    coach_model: str = DEFAULT_COACH_MODEL
    coach_effort: CoachEffort = DEFAULT_COACH_EFFORT
    # Whether a refused request may be answered by another model of the provider.
    coach_fallbacks: bool = True
    # The bounds of one turn and of a day, each held to the range in _COACH_BOUNDS.
    coach_turn_seconds: int = 90
    coach_tool_rounds: int = 12
    coach_max_output_tokens: int = 32000
    coach_turns_per_day: int = 50

    @field_validator("coach_provider", mode="before")
    @classmethod
    def _anthropic_or_not_set(cls, value: object) -> object:
        if value is None or value == "":
            return None
        if value != "anthropic":
            raise ValueError("COACH_PROVIDER is anthropic or not set")
        return value

    @field_validator("coach_model", mode="before")
    @classmethod
    def _empty_model_means_the_default(cls, value: object) -> object:
        return DEFAULT_COACH_MODEL if value == "" else value

    @field_validator("coach_effort", mode="before")
    @classmethod
    def _one_of_the_five_efforts(cls, value: object) -> object:
        if value == "":
            return DEFAULT_COACH_EFFORT
        if value not in get_args(CoachEffort.__value__):
            raise ValueError("COACH_EFFORT is low, medium, high, xhigh or max")
        return value

    @field_validator(*_COACH_BOUNDS, mode="after")
    @classmethod
    def _within_its_bounds(cls, value: int, info: ValidationInfo) -> int:
        name = info.field_name or ""
        lowest, highest = _COACH_BOUNDS[name]
        if not lowest <= value <= highest:
            raise ValueError(f"{name.upper()} is a whole number from {lowest} to {highest}")
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def _use_the_psycopg_driver(cls, value: object) -> object:
        """Accept the URL forms hosts hand out and pin the driver to psycopg 3."""
        if not isinstance(value, str):
            return value
        scheme, _, rest = value.partition("://")
        if scheme not in {"postgres", "postgresql", "postgresql+psycopg"}:
            raise ValueError("must be a PostgreSQL URL (postgresql://...)")
        return f"postgresql+psycopg://{rest}"

    @field_validator(
        "intervals_api_key", "job_secret", "credentials_key", "anthropic_api_key", mode="before"
    )
    @classmethod
    def _empty_means_not_set(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("garmin_api_key", "garmin_key_ends", mode="before")
    @classmethod
    def _stripped_and_empty_means_not_set(cls, value: object) -> object:
        """Both are pasted by hand, and may bring a space or a line break along."""
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("password_hash")
    @classmethod
    def _require_an_argon2id_hash(cls, value: SecretStr) -> SecretStr:
        """Fail at start-up, not at the first login, when the hash is unusable."""
        if not _is_argon2id(value.get_secret_value()):
            raise ValueError(
                "must be a complete Argon2id hash; generate one with `python -m app.auth.cli` "
                "and keep it in single quotes in .env files"
            )
        return value

    @field_validator("owner_name", mode="before")
    @classmethod
    def _owner_name_or_the_default(cls, value: object) -> object:
        if value == "":
            return DEFAULT_OWNER_NAME
        if not isinstance(value, str) or ACCOUNT_NAME.fullmatch(value) is None:
            raise ValueError(_NAME_RULE.format(what="OWNER_NAME"))
        return value

    @field_validator("accounts", mode="before")
    @classmethod
    def _empty_accounts_means_none(cls, value: object) -> object:
        return None if isinstance(value, str) and value.strip() == "" else value

    @model_validator(mode="after")
    def _accounts_well_formed(self) -> Self:
        """Every declared account usable, or the start stops (spec 5.6).

        A message names an account but never shows a hash: the variable is read
        whole, so an entry cut wrong could put part of a hash where a name goes.
        """
        _parse_accounts(self.accounts, self.owner_name)
        return self

    def declared_accounts(self) -> dict[str, SecretStr]:
        """Every account that may log in, by name: the owner's first, then ACCOUNTS'."""
        return {
            self.owner_name: self.password_hash,
            **_parse_accounts(self.accounts, self.owner_name),
        }

    @model_validator(mode="after")
    def _keep_to_a_local_database_unless_allowed(self) -> Self:
        host = _database_host(self.database_url.get_secret_value())
        if host is None or host in _LOCAL_DATABASE_HOSTS or self.allow_remote_database:
            return self
        raise ValueError(
            f"DATABASE_URL names a database on {host!r}, not on this machine. "
            "For local development point it at the local database (see .env.example). "
            "Where a remote database is intended, set ALLOW_REMOTE_DATABASE=true."
        )


_NAME_RULE = (
    "{what}: an account's name is 2 to 32 characters of lower case letters, digits, "
    "`-` and `_`, starting with a letter"
)


def _is_argon2id(encoded: str) -> bool:
    try:
        return extract_parameters(encoded).type is Type.ID
    except InvalidHashError:
        return False


def _parse_accounts(raw: SecretStr | None, owner_name: str) -> dict[str, SecretStr]:
    """ACCOUNTS read as name to hash. Raises ValueError without showing any hash."""
    if raw is None:
        return {}
    accounts: dict[str, SecretStr] = {}
    for number, entry in enumerate(raw.get_secret_value().split(";"), start=1):
        entry = entry.strip()
        if not entry:
            continue
        name, colon, encoded = entry.partition(":")
        name = name.strip()
        if not colon or ACCOUNT_NAME.fullmatch(name) is None:
            # The entry's number, not its text: a malformed entry may be a hash.
            raise ValueError(
                _NAME_RULE.format(what=f"ACCOUNTS, entry {number}")
                + ", followed by `:` and the account's Argon2id hash"
            )
        if name == owner_name:
            raise ValueError(f"ACCOUNTS declares {name!r}, the owner's name (OWNER_NAME)")
        if name in accounts:
            raise ValueError(f"ACCOUNTS declares {name!r} twice")
        if not _is_argon2id(encoded.strip()):
            raise ValueError(
                f"ACCOUNTS: the hash of {name!r} must be a complete Argon2id hash; "
                "generate one with `python -m app.auth.cli NAME`"
            )
        accounts[name] = SecretStr(encoded.strip())
    return accounts


def _database_host(url: str) -> str | None:
    """The machine a database URL points at, or None for a local socket."""
    parts = urlsplit(url)
    # libpq also accepts the host in the query string; a path there is a socket.
    in_query = parse_qs(parts.query).get("host", [None])[-1]
    host = parts.hostname or in_query
    return None if host is None or host.startswith("/") else host


@lru_cache
def get_settings() -> Settings:
    return Settings()
