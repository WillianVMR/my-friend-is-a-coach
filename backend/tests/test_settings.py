from pathlib import Path

import pytest
from pydantic import ValidationError

from app.settings import Settings
from tests.conftest import TEST_PASSWORD_HASH, TEST_SESSION_SECRET, make_settings

REQUIRED_ENV = {
    "DATABASE_URL": "postgresql+psycopg://user:pw@localhost:5432/coach",
    "SESSION_SECRET": TEST_SESSION_SECRET,
    "PASSWORD_HASH": TEST_PASSWORD_HASH,
}


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in (
        *REQUIRED_ENV,
        "SESSION_COOKIE_SECURE",
        "FRONTEND_DIST_DIR",
        "TRUSTED_PROXY_HOPS",
        "INTERVALS_API_KEY",
        "JOB_SECRET",
        "ALLOW_REMOTE_DATABASE",
        "ALLOW_INTERVALS_WRITES",
    ):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def settings_from_env() -> Settings:
    return Settings(_env_file=None)


def test_settings_made_for_tests_ignore_the_environment_and_the_env_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A developer's .env holds real secrets, such as the Intervals.icu key. No
    # test may pick them up: tests would differ between machines, and a real
    # key could end up in a request.
    monkeypatch.setenv("INTERVALS_API_KEY", "a-real-key-from-the-shell")
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "7")
    monkeypatch.setenv("ALLOW_INTERVALS_WRITES", "true")

    settings = make_settings()

    assert settings.intervals_api_key is None
    assert settings.trusted_proxy_hops == 0
    assert settings.allow_intervals_writes is False


def test_reads_values_from_environment(clean_env: pytest.MonkeyPatch) -> None:
    for name, value in REQUIRED_ENV.items():
        clean_env.setenv(name, value)

    settings = settings_from_env()

    assert settings.database_url.get_secret_value() == REQUIRED_ENV["DATABASE_URL"]
    assert settings.session_secret.get_secret_value() == TEST_SESSION_SECRET
    assert settings.password_hash.get_secret_value() == TEST_PASSWORD_HASH


@pytest.mark.parametrize("missing", sorted(REQUIRED_ENV))
def test_missing_required_value_names_the_field(
    clean_env: pytest.MonkeyPatch, missing: str
) -> None:
    for name, value in REQUIRED_ENV.items():
        if name != missing:
            clean_env.setenv(name, value)

    with pytest.raises(ValidationError) as error:
        settings_from_env()

    assert [e["loc"] for e in error.value.errors()] == [(missing.lower(),)]


def test_session_cookie_is_secure_unless_switched_off(clean_env: pytest.MonkeyPatch) -> None:
    for name, value in REQUIRED_ENV.items():
        clean_env.setenv(name, value)
    assert settings_from_env().session_cookie_secure is True

    clean_env.setenv("SESSION_COOKIE_SECURE", "false")
    assert settings_from_env().session_cookie_secure is False


def test_login_defaults() -> None:
    settings = make_settings()

    assert settings.session_max_age_days == 30
    assert settings.login_rate_limit_attempts == 5
    assert settings.login_rate_limit_window_seconds == 15 * 60
    # Safe without configuration: the forwarded header is not trusted at all.
    assert settings.trusted_proxy_hops == 0


def test_intervals_api_key_is_optional_and_secret() -> None:
    # The application must start without it: connecting Intervals.icu comes later.
    assert make_settings().intervals_api_key is None
    # An empty line in .env means "not set", not "the key is an empty string".
    assert make_settings(intervals_api_key="").intervals_api_key is None

    settings = make_settings(intervals_api_key="key-123")

    assert settings.intervals_api_key is not None
    assert settings.intervals_api_key.get_secret_value() == "key-123"
    assert "key-123" not in repr(settings)


JOB_SECRET = "a-job-secret-made-up-for-the-tests-0123456789"


def test_job_secret_is_optional_and_secret() -> None:
    # The application must start without it. Until it is set, no job can be called.
    assert make_settings().job_secret is None
    # An empty line in .env means "not set", not "the secret is an empty string".
    assert make_settings(job_secret="").job_secret is None

    settings = make_settings(job_secret=JOB_SECRET)

    assert settings.job_secret is not None
    assert settings.job_secret.get_secret_value() == JOB_SECRET
    assert JOB_SECRET not in repr(settings)


def test_job_secret_is_read_from_the_environment(clean_env: pytest.MonkeyPatch) -> None:
    for name, value in REQUIRED_ENV.items():
        clean_env.setenv(name, value)
    clean_env.setenv("JOB_SECRET", JOB_SECRET)

    settings = settings_from_env()

    assert settings.job_secret is not None
    assert settings.job_secret.get_secret_value() == JOB_SECRET


def test_job_secret_shorter_than_32_characters_is_rejected() -> None:
    # Whoever holds it can start a sync at will, so it is held to the session's length.
    short = "only-31-characters-long-secret-"
    assert len(short) == 31

    with pytest.raises(ValidationError, match="job_secret") as error:
        make_settings(job_secret=short)

    assert short not in str(error.value)


def test_database_connect_timeout_defaults_to_10_seconds_and_has_a_floor() -> None:
    assert make_settings().database_connect_timeout_seconds == 10

    # libpq treats anything under 2 seconds as 2.
    with pytest.raises(ValidationError, match="database_connect_timeout_seconds"):
        make_settings(database_connect_timeout_seconds=1)


def test_trusted_proxy_hops_cannot_be_negative() -> None:
    with pytest.raises(ValidationError, match="trusted_proxy_hops"):
        make_settings(trusted_proxy_hops=-1)


def test_session_secret_shorter_than_32_characters_is_rejected() -> None:
    with pytest.raises(ValidationError, match="session_secret"):
        make_settings(session_secret="x" * 31)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "plaintext-password",
        "$2b$12$bcryptlookinghash",
        # Cut short, as happens when a shell or Compose expands the `$` signs.
        "$argon2id$v=19$m=65536,t=3,p=4",
        # Argon2i, not Argon2id.
        "$argon2i$v=19$m=8,t=1,p=1$c2FsdHNhbHRzYWx0$aGFzaGhhc2hoYXNoaGFzaA",
    ],
)
def test_password_hash_must_be_an_argon2id_hash(value: str) -> None:
    with pytest.raises(ValidationError, match="password_hash"):
        make_settings(password_hash=value)


@pytest.mark.parametrize(
    "given",
    [
        "postgres://user:pw@localhost/coach?sslmode=require",
        "postgresql://user:pw@localhost/coach?sslmode=require",
        "postgresql+psycopg://user:pw@localhost/coach?sslmode=require",
    ],
)
def test_database_url_always_uses_the_psycopg_driver(given: str) -> None:
    settings = make_settings(database_url=given)

    assert (
        settings.database_url.get_secret_value()
        == "postgresql+psycopg://user:pw@localhost/coach?sslmode=require"
    )


def test_database_url_for_another_database_is_rejected() -> None:
    with pytest.raises(ValidationError, match="database_url"):
        make_settings(database_url="sqlite:///coach.db")


def test_secrets_do_not_appear_in_repr() -> None:
    settings = make_settings(database_url="postgresql://user:hunter2@localhost/coach")

    text = repr(settings)

    assert "hunter2" not in text
    assert TEST_SESSION_SECRET not in text
    assert TEST_PASSWORD_HASH not in text


def test_validation_error_does_not_echo_the_rejected_value() -> None:
    with pytest.raises(ValidationError) as error:
        make_settings(database_url="mysql://user:hunter2@example.test/coach")

    assert "hunter2" not in str(error.value)


# --- a database on another machine (the guard against touching production) ---------------


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://coach:coach@localhost:5433/coach",
        "postgresql://coach:coach@127.0.0.1/coach",
        "postgresql://coach:coach@[::1]:5432/coach",
        "postgresql://coach:coach@db:5432/coach",  # the Compose service
        "postgresql:///coach",  # a local socket
        "postgresql:///coach?host=/var/run/postgresql",
    ],
)
def test_database_on_this_machine_needs_no_permission(url: str) -> None:
    assert make_settings(database_url=url).allow_remote_database is False


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://user:hunter2@db.example.test/coach",
        "postgresql://user:hunter2@db.example.test:5432/coach?sslmode=require",
        "postgresql://user:hunter2@203.0.113.9/coach",
        # libpq also takes the host from the query string.
        "postgresql://user:hunter2@/coach?host=db.example.test",
    ],
)
def test_database_on_another_machine_is_refused_unless_allowed(url: str) -> None:
    # On 2026-11-30 a developer's .env named the production database, and a
    # migration run from the working tree was applied to it.
    with pytest.raises(ValidationError) as error:
        make_settings(database_url=url)

    message = str(error.value)
    assert "ALLOW_REMOTE_DATABASE" in message
    assert "hunter2" not in message

    assert make_settings(database_url=url, allow_remote_database=True).allow_remote_database


def test_refusal_names_the_host_so_the_mistake_is_obvious() -> None:
    with pytest.raises(ValidationError, match=r"db\.example\.test"):
        make_settings(database_url="postgresql://user:hunter2@db.example.test/coach")


def test_permission_for_a_remote_database_comes_from_the_environment(
    clean_env: pytest.MonkeyPatch,
) -> None:
    for name, value in REQUIRED_ENV.items():
        clean_env.setenv(name, value)
    clean_env.setenv("DATABASE_URL", "postgresql://user:pw@db.example.test/coach")

    with pytest.raises(ValidationError):
        settings_from_env()

    clean_env.setenv("ALLOW_REMOTE_DATABASE", "true")
    assert settings_from_env().allow_remote_database is True


# --- writes to Intervals.icu (spec 14.2) ------------------------------------------------------


def test_writes_to_intervals_are_off_by_default(clean_env: pytest.MonkeyPatch) -> None:
    # Nothing but production may put anything on the athlete's calendar.
    assert make_settings().allow_intervals_writes is False

    for name, value in REQUIRED_ENV.items():
        clean_env.setenv(name, value)
    assert settings_from_env().allow_intervals_writes is False


def test_permission_to_write_to_intervals_comes_from_the_environment(
    clean_env: pytest.MonkeyPatch,
) -> None:
    for name, value in REQUIRED_ENV.items():
        clean_env.setenv(name, value)
    clean_env.setenv("ALLOW_INTERVALS_WRITES", "true")

    assert settings_from_env().allow_intervals_writes is True


REPOSITORY = Path(__file__).resolve().parents[2]


def test_only_the_production_service_turns_writes_to_intervals_on() -> None:
    # Decided by the athlete on 2026-12-04 (step 13 of stage 2): writes are on in
    # production and off everywhere else (spec 14.2). render.yaml sets the switch
    # once, to "true", for the production service; nothing else in the repository
    # names it, so no image, Compose file or workflow can turn it on elsewhere.
    name = "ALLOW_INTERVALS_WRITES"
    render = (REPOSITORY / "render.yaml").read_text().splitlines()
    named = [index for index, line in enumerate(render) if name in line]
    assert len(named) == 1, f"render.yaml names {name} {len(named)} times, not once"
    assert render[named[0]].strip() == f"- key: {name}"
    # The value is the next line that is not a comment.
    after = [line.strip() for line in render[named[0] + 1 :] if not line.lstrip().startswith("#")]
    assert after[0] == 'value: "true"'

    elsewhere = [
        REPOSITORY / "Dockerfile",
        REPOSITORY / "docker-compose.yml",
        *(path for path in (REPOSITORY / ".github").rglob("*") if path.is_file()),
    ]
    assert len(elsewhere) > 2, "the repository root was not found"
    for path in elsewhere:
        assert name not in path.read_text(), f"{name} is set in {path.relative_to(REPOSITORY)}"

    example = (REPOSITORY / ".env.example").read_text().splitlines()
    uncommented = [line for line in example if not line.lstrip().startswith("#")]
    assert not [line for line in uncommented if name in line], f"{name} is set in .env.example"
