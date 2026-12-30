from datetime import date
from pathlib import Path

import pytest
from argon2 import PasswordHasher
from pydantic import ValidationError

from app.settings import Settings
from tests.conftest import TEST_PASSWORD_HASH, TEST_SESSION_SECRET, make_settings

REQUIRED_ENV = {
    "DATABASE_URL": "postgresql+psycopg://user:pw@localhost:5432/coach",
    "SESSION_SECRET": TEST_SESSION_SECRET,
    "PASSWORD_HASH": TEST_PASSWORD_HASH,
}

COACH_ENV = (
    "COACH_PROVIDER",
    "ANTHROPIC_API_KEY",
    "COACH_MODEL",
    "COACH_EFFORT",
    "COACH_FALLBACKS",
    "COACH_TURN_SECONDS",
    "COACH_TOOL_ROUNDS",
    "COACH_MAX_OUTPUT_TOKENS",
    "COACH_TURNS_PER_DAY",
)


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in (
        *REQUIRED_ENV,
        "SESSION_COOKIE_SECURE",
        "FRONTEND_DIST_DIR",
        "TRUSTED_PROXY_HOPS",
        "INTERVALS_API_KEY",
        "JOB_SECRET",
        "CREDENTIALS_KEY",
        "GARMIN_API_KEY",
        "GARMIN_KEY_ENDS",
        "ALLOW_REMOTE_DATABASE",
        "ALLOW_INTERVALS_WRITES",
        "OWNER_NAME",
        "ACCOUNTS",
        *COACH_ENV,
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


def test_the_garmin_key_is_read_stripped_and_secret(clean_env: pytest.MonkeyPatch) -> None:
    for name, value in REQUIRED_ENV.items():
        clean_env.setenv(name, value)
    # The application starts without it: no try is then made at Garmin's door (spec 7.5).
    assert settings_from_env().garmin_api_key is None

    # Pasted with what stood around it.
    clean_env.setenv("GARMIN_API_KEY", " \tmade-up-garmin-key\n")
    settings = settings_from_env()

    assert settings.garmin_api_key is not None
    assert settings.garmin_api_key.get_secret_value() == "made-up-garmin-key"
    assert "made-up-garmin-key" not in repr(settings)
    assert "made-up-garmin-key" not in str(settings)


@pytest.mark.parametrize("empty", ["", "  \n"])
def test_an_empty_garmin_key_means_not_set(empty: str) -> None:
    assert make_settings(garmin_api_key=empty).garmin_api_key is None


def test_the_day_the_garmin_key_ends_is_read_and_may_be_missing(
    clean_env: pytest.MonkeyPatch,
) -> None:
    for name, value in REQUIRED_ENV.items():
        clean_env.setenv(name, value)
    assert settings_from_env().garmin_key_ends is None

    for empty in ("", "  \n"):
        clean_env.setenv("GARMIN_KEY_ENDS", empty)
        assert settings_from_env().garmin_key_ends is None

    clean_env.setenv("GARMIN_KEY_ENDS", "2027-03-31")
    assert settings_from_env().garmin_key_ends == date(2027, 3, 31)


def test_a_garmin_key_end_that_is_no_day_is_refused() -> None:
    with pytest.raises(ValidationError, match="garmin_key_ends"):
        make_settings(garmin_key_ends="next spring")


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


CREDENTIALS_KEY = "a-credentials-key-made-up-for-the-tests-0123456789"


def test_credentials_key_is_optional_and_secret() -> None:
    # The application must start without it. Until it is set, no key can be stored.
    assert make_settings().credentials_key is None
    # An empty line in .env means "not set", not "the secret is an empty string".
    assert make_settings(credentials_key="").credentials_key is None

    settings = make_settings(credentials_key=CREDENTIALS_KEY)

    assert settings.credentials_key is not None
    assert settings.credentials_key.get_secret_value() == CREDENTIALS_KEY
    assert CREDENTIALS_KEY not in repr(settings)
    assert CREDENTIALS_KEY not in str(settings)


def test_credentials_key_is_read_from_the_environment(clean_env: pytest.MonkeyPatch) -> None:
    for name, value in REQUIRED_ENV.items():
        clean_env.setenv(name, value)
    assert settings_from_env().credentials_key is None

    clean_env.setenv("CREDENTIALS_KEY", CREDENTIALS_KEY)
    settings = settings_from_env()

    assert settings.credentials_key is not None
    assert settings.credentials_key.get_secret_value() == CREDENTIALS_KEY


def test_credentials_key_shorter_than_32_characters_is_rejected() -> None:
    short = "only-31-characters-long-secret-"
    assert len(short) == 31

    with pytest.raises(ValidationError, match="credentials_key") as error:
        make_settings(credentials_key=short)

    assert short not in str(error.value)
    assert make_settings(credentials_key=short + "x").credentials_key is not None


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


def assert_only_render_sets(name: str, says: str) -> None:
    """render.yaml names the variable once, followed by `says`, and nothing else in the
    repository sets it: no image, Compose file or workflow, and no line of .env.example
    that is not a comment."""
    render = (REPOSITORY / "render.yaml").read_text().splitlines()
    named = [index for index, line in enumerate(render) if name in line]
    assert len(named) == 1, f"render.yaml names {name} {len(named)} times, not once"
    assert render[named[0]].strip() == f"- key: {name}"
    # What it says of the variable is the next line that is not a comment.
    after = [line.strip() for line in render[named[0] + 1 :] if not line.lstrip().startswith("#")]
    assert after[0] == says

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


def test_only_the_production_service_turns_writes_to_intervals_on() -> None:
    # Decided by the athlete on 2026-12-04 (step 13 of stage 2): writes are on in
    # production and off everywhere else (spec 14.2). render.yaml sets the switch
    # once, to "true", for the production service; nothing else in the repository
    # names it, so no image, Compose file or workflow can turn it on elsewhere.
    assert_only_render_sets("ALLOW_INTERVALS_WRITES", 'value: "true"')


def test_only_the_production_service_has_a_garmin_key() -> None:
    # Garmin limits how often a key may ask, and only the answer production gets says
    # whether it is let in (spec 7.5). render.yaml names the key and never holds it.
    assert_only_render_sets("GARMIN_API_KEY", "sync: false")


# --- the coach (spec 15; step C1 of the coach) --------------------------------------------------

MADE_UP_KEY = "a-made-up-anthropic-key-for-the-tests"


def test_the_coach_is_off_by_default_with_its_defaults() -> None:
    settings = make_settings()

    assert settings.coach_provider is None
    assert settings.anthropic_api_key is None
    assert settings.coach_model == "claude-fable-5-2"
    assert settings.coach_effort == "high"
    assert settings.coach_fallbacks is True
    assert settings.coach_turn_seconds == 90
    assert settings.coach_tool_rounds == 12
    assert settings.coach_max_output_tokens == 32000
    assert settings.coach_turns_per_day == 50


def test_settings_made_for_tests_ignore_the_coach_in_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("COACH_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-real-key-from-the-shell")

    settings = make_settings()

    assert settings.coach_provider is None
    assert settings.anthropic_api_key is None


def test_the_coach_is_read_from_the_environment(clean_env: pytest.MonkeyPatch) -> None:
    for name, value in REQUIRED_ENV.items():
        clean_env.setenv(name, value)
    for name, value in {
        "COACH_PROVIDER": "anthropic",
        "ANTHROPIC_API_KEY": MADE_UP_KEY,
        "COACH_MODEL": "claude-made-up-model",
        "COACH_EFFORT": "medium",
        "COACH_FALLBACKS": "false",
        "COACH_TURN_SECONDS": "120",
        "COACH_TOOL_ROUNDS": "4",
        "COACH_MAX_OUTPUT_TOKENS": "8000",
        "COACH_TURNS_PER_DAY": "20",
    }.items():
        clean_env.setenv(name, value)

    settings = settings_from_env()

    assert settings.coach_provider == "anthropic"
    assert settings.anthropic_api_key is not None
    assert settings.anthropic_api_key.get_secret_value() == MADE_UP_KEY
    assert settings.coach_model == "claude-made-up-model"
    assert settings.coach_effort == "medium"
    assert settings.coach_fallbacks is False
    assert settings.coach_turn_seconds == 120
    assert settings.coach_tool_rounds == 4
    assert settings.coach_max_output_tokens == 8000
    assert settings.coach_turns_per_day == 20


def test_an_empty_coach_value_means_not_set() -> None:
    settings = make_settings(
        coach_provider="", anthropic_api_key="", coach_model="", coach_effort=""
    )

    assert settings.coach_provider is None
    assert settings.anthropic_api_key is None
    assert settings.coach_model == "claude-fable-5-2"
    assert settings.coach_effort == "high"


def test_the_anthropic_key_is_secret() -> None:
    settings = make_settings(coach_provider="anthropic", anthropic_api_key=MADE_UP_KEY)

    assert settings.anthropic_api_key is not None
    assert settings.anthropic_api_key.get_secret_value() == MADE_UP_KEY
    assert MADE_UP_KEY not in repr(settings)
    assert MADE_UP_KEY not in str(settings)


@pytest.mark.parametrize("value", ["openai", "Anthropic", "claude"])
def test_a_coach_provider_other_than_anthropic_is_refused(value: str) -> None:
    with pytest.raises(ValidationError) as error:
        make_settings(coach_provider=value)

    assert "COACH_PROVIDER is anthropic or not set" in str(error.value)


@pytest.mark.parametrize("value", ["minimal", "MEDIUM", "none"])
def test_a_coach_effort_other_than_the_five_levels_is_refused(value: str) -> None:
    with pytest.raises(ValidationError) as error:
        make_settings(coach_effort=value)

    assert "COACH_EFFORT is low, medium, high, xhigh or max" in str(error.value)


@pytest.mark.parametrize("effort", ["low", "medium", "high", "xhigh", "max"])
def test_each_of_the_five_efforts_is_taken(effort: str) -> None:
    assert make_settings(coach_effort=effort).coach_effort == effort


# Each bound as the brief states it: (field, lowest, highest, sentence).
COACH_BOUNDS = [
    ("coach_turn_seconds", 10, 600, "COACH_TURN_SECONDS is a whole number from 10 to 600"),
    ("coach_tool_rounds", 1, 20, "COACH_TOOL_ROUNDS is a whole number from 1 to 20"),
    (
        "coach_max_output_tokens",
        1000,
        64000,
        "COACH_MAX_OUTPUT_TOKENS is a whole number from 1000 to 64000",
    ),
    ("coach_turns_per_day", 1, 1000, "COACH_TURNS_PER_DAY is a whole number from 1 to 1000"),
]


@pytest.mark.parametrize(("field", "lowest", "highest", "sentence"), COACH_BOUNDS)
def test_a_coach_number_is_taken_at_its_bounds(
    field: str, lowest: int, highest: int, sentence: str
) -> None:
    assert getattr(make_settings(**{field: lowest}), field) == lowest
    assert getattr(make_settings(**{field: highest}), field) == highest


@pytest.mark.parametrize(("field", "lowest", "highest", "sentence"), COACH_BOUNDS)
def test_a_coach_number_out_of_its_bounds_is_refused_with_a_sentence(
    field: str, lowest: int, highest: int, sentence: str
) -> None:
    for value in (lowest - 1, highest + 1):
        with pytest.raises(ValidationError) as error:
            make_settings(**{field: value})
        assert sentence in str(error.value)


# --- accounts (step D1 of stage 5, spec 5.6) ------------------------------------------------

OTHER_HASH = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash("another password")


def test_without_accounts_the_owner_alone_is_declared() -> None:
    settings = make_settings()

    assert settings.owner_name == "owner"
    assert list(settings.declared_accounts()) == ["owner"]
    assert settings.declared_accounts()["owner"].get_secret_value() == TEST_PASSWORD_HASH


def test_accounts_are_read_as_names_and_hashes_from_the_environment(
    clean_env: pytest.MonkeyPatch,
) -> None:
    for name, value in REQUIRED_ENV.items():
        clean_env.setenv(name, value)
    clean_env.setenv("OWNER_NAME", "willian")
    # Spaces and line breaks around the entries are allowed; an empty entry is skipped.
    clean_env.setenv("ACCOUNTS", f" alice:{OTHER_HASH} ;\n bruno-2:{TEST_PASSWORD_HASH};")

    declared = settings_from_env().declared_accounts()

    assert list(declared) == ["willian", "alice", "bruno-2"]
    assert declared["alice"].get_secret_value() == OTHER_HASH
    assert declared["bruno-2"].get_secret_value() == TEST_PASSWORD_HASH


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_accounts_means_none(value: str) -> None:
    assert list(make_settings(accounts=value).declared_accounts()) == ["owner"]


def test_an_empty_owner_name_is_the_default() -> None:
    assert make_settings(owner_name="").owner_name == "owner"


@pytest.mark.parametrize("name", ["Owner", "o", "1st", "with space", "x" * 33, "é"])
def test_owner_name_must_be_a_valid_name(name: str) -> None:
    with pytest.raises(ValidationError, match="owner_name"):
        make_settings(owner_name=name)


@pytest.mark.parametrize(
    ("accounts", "says"),
    [
        (f"Alice:{OTHER_HASH}", "entry 1"),
        (f"alice:{OTHER_HASH};{OTHER_HASH}", "entry 2"),
        (f"a:{OTHER_HASH}", "entry 1"),
        (f"alice:{OTHER_HASH};alice:{OTHER_HASH}", "'alice' twice"),
        (f"owner:{OTHER_HASH}", "the owner's name"),
        ("alice:", "the hash of 'alice'"),
        ("alice:$argon2id$v=19$m=65536,t=3,p=4", "the hash of 'alice'"),
        ("alice:$2b$12$bcryptlookinghash", "the hash of 'alice'"),
    ],
)
def test_accounts_that_cannot_be_used_stop_the_start(accounts: str, says: str) -> None:
    with pytest.raises(ValidationError, match=says):
        make_settings(accounts=accounts)


def test_an_account_may_not_take_the_owners_chosen_name() -> None:
    with pytest.raises(ValidationError, match="'willian', the owner's name"):
        make_settings(owner_name="willian", accounts=f"willian:{OTHER_HASH}")


@pytest.mark.parametrize(
    "accounts",
    [
        f"alice:{OTHER_HASH};{OTHER_HASH}",
        f"Alice:{OTHER_HASH}",
        f"alice:{OTHER_HASH}x$",
        f"alice:{OTHER_HASH};alice:{OTHER_HASH}",
    ],
)
def test_a_refused_account_never_shows_a_hash(accounts: str) -> None:
    with pytest.raises(ValidationError) as error:
        make_settings(accounts=accounts)

    text = str(error.value)
    assert OTHER_HASH not in text
    assert "argon2" not in text


def test_accounts_do_not_appear_in_repr() -> None:
    assert OTHER_HASH not in repr(make_settings(accounts=f"alice:{OTHER_HASH}"))
