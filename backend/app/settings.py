"""Application settings, loaded from environment variables (spec 5.6).

Every secret lives in the environment. For local development the git-ignored
`.env` file at the repository root is read as well; real environment variables
win over it.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

_ARGON2ID_PREFIX = "$argon2id$"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        extra="ignore",
        # A rejected value may be a secret (a database URL carries a password),
        # and validation errors end up in start-up logs.
        hide_input_in_errors=True,
    )

    database_url: SecretStr
    session_secret: SecretStr = Field(min_length=32)
    password_hash: SecretStr
    session_cookie_secure: bool = True
    # Directory with the built frontend. Set in the production image, where the
    # API also serves the frontend (decision D21); unset in development.
    frontend_dist_dir: Path | None = None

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

    @field_validator("password_hash")
    @classmethod
    def _require_an_argon2id_hash(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(_ARGON2ID_PREFIX):
            raise ValueError("must be an Argon2id hash; generate one with `python -m app.auth.cli`")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
