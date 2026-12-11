"""Application settings, loaded from environment variables (spec 5.6).

Every secret lives in the environment. For local development the git-ignored
`.env` file at the repository root is read as well; real environment variables
win over it.
"""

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

DEFAULT_COACH_MODEL = "claude-opus-5-5"
DEFAULT_COACH_EFFORT: CoachEffort = "medium"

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
    password_hash: SecretStr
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

    @field_validator("intervals_api_key", "job_secret", "anthropic_api_key", mode="before")
    @classmethod
    def _empty_means_not_set(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("password_hash")
    @classmethod
    def _require_an_argon2id_hash(cls, value: SecretStr) -> SecretStr:
        """Fail at start-up, not at the first login, when the hash is unusable."""
        try:
            hash_type = extract_parameters(value.get_secret_value()).type
        except InvalidHashError:
            hash_type = None
        if hash_type is not Type.ID:
            raise ValueError(
                "must be a complete Argon2id hash; generate one with `python -m app.auth.cli` "
                "and keep it in single quotes in .env files"
            )
        return value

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
