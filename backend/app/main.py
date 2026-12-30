"""Application factory.

Run with `uvicorn app.main:create_app --factory`.
"""

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.middleware.sessions import SessionMiddleware

from app.api import (
    activities,
    activity_files,
    adapt_week,
    adaptation,
    athlete,
    auth,
    availability,
    benchmarks,
    calendar,
    changes,
    check_in,
    coach,
    commands,
    conditions,
    goals,
    health,
    intervals_key,
    jobs,
    language,
    plan,
    preferences,
    publish,
    race_day,
    recording,
    route,
    stats,
    stats_benchmarks,
    stats_conditions,
    stats_pace_curve,
    stats_weeks,
    stats_wellness,
    steady,
    sync,
)
from app.api import methodologies as methodology_routes
from app.api.coach_stream import KEEP_ALIVE_SECONDS, CoachTurns
from app.api.frontend import mount_frontend
from app.api.no_store import NoStoreMiddleware
from app.auth.accounts import AccountsInTable
from app.auth.rate_limit import LoginRateLimiter
from app.chat.notes import check_notes
from app.db.session import create_db_engine
from app.ingestion.garmin import GarminReads, request_token
from app.ingestion.intervals import IntervalsClient
from app.methodology.benchmark_rides import (
    BENCHMARKS_FILE,
    apart_from_other_ids,
    load_benchmarks,
)
from app.methodology.loader import INSTALLED_DIR, load_installed
from app.methodology.threshold_tests import (
    THRESHOLD_TESTS_FILE,
    apart_from_templates,
    load_threshold_tests,
)
from app.settings import Settings, get_settings
from app.words.catalog import CATALOGS_DIR, load_catalogs
from app.words.door import LanguageMiddleware, refusal_in_words
from app.words.wording import own_catalogs


def create_app(
    settings: Settings | None = None,
    *,
    methodologies_dir: Path = INSTALLED_DIR,
    threshold_tests_file: Path = THRESHOLD_TESTS_FILE,
    benchmarks_file: Path = BENCHMARKS_FILE,
    catalogs_dir: Path = CATALOGS_DIR,
) -> FastAPI:
    """The application, with the methodologies of `methodologies_dir` loaded.

    A methodology file that fails raises MethodologyError, which stops the
    start with the file and the field at fault (spec 9.1); so do coach notes
    that fail, their form or their numbers, and so does the file of the
    threshold tests (step 16 of stage 3), and a test whose id is a template's
    (part 2). The file of the benchmark rides (step B2) stops it in the same two
    ways. A catalog of words that fails raises CatalogError and stops it too.
    Only tests name another directory or another file.
    """
    settings = settings or get_settings()
    # Read once, before anything else, so a file that fails stops the start.
    methodologies = load_installed(methodologies_dir)
    # The numbers of the coach notes are checked against what the coach is shown.
    check_notes(methodologies)
    # The three threshold tests a marker goal ends with: read once, like the
    # methodologies. A planned session is known as a test by its template id, so no
    # test's id may be a template's (step 16 of stage 3, part 2).
    threshold_tests = load_threshold_tests(threshold_tests_file)
    apart_from_templates(threshold_tests, methodologies)
    # The benchmark ride, whose id is no template's and no test's for the same reason.
    benchmark_rides = load_benchmarks(benchmarks_file)
    apart_from_other_ids(benchmark_rides, threshold_tests, methodologies)
    # What the application says in Portuguese and Spanish, read once too.
    catalogs = own_catalogs() if catalogs_dir == CATALOGS_DIR else load_catalogs(catalogs_dir)
    # Creating the engine opens no connection, so start-up and /health work
    # while the database is still waking up (spec 5.4).
    engine = create_db_engine(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(
        title="My Friend Is a Coach",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.methodologies = methodologies
    app.state.threshold_tests = threshold_tests
    app.state.benchmarks = benchmark_rides
    # The accounts that may log in, read once from the settings (spec 5.6). The
    # login checks them in memory; the table is brought in line with them on the
    # first request that needs an account's row, since the start opens no
    # database connection.
    app.state.accounts = settings.declared_accounts()
    app.state.accounts_in_table = AccountsInTable(app.state.accounts, settings.owner_name)
    app.state.login_rate_limiter = LoginRateLimiter(
        max_attempts=settings.login_rate_limit_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
    )

    # Signed session cookie: HttpOnly always, SameSite=Lax, Secure unless
    # switched off for local http (spec 5.6).
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret.get_secret_value(),
        session_cookie="session",
        max_age=settings.session_max_age_days * 24 * 60 * 60,
        same_site="lax",
        https_only=settings.session_cookie_secure,
    )

    app.add_middleware(NoStoreMiddleware)

    # The language of a request, for what is worded as it leaves (`app.words.door`).
    app.add_middleware(LanguageMiddleware, catalogs=catalogs)

    # Replaceable, so tests can supply a fake Intervals.icu and a fixed time. The client is
    # made with the key it is handed: the one of the account it works for.
    app.state.intervals_client_factory = lambda key: IntervalsClient.with_key(settings, key)
    # What the scheduled Garmin job asks for a token with (spec 7.5), replaceable too.
    app.state.ask_garmin = request_token
    # And what reads Garmin with a token (spec 7.8).
    app.state.open_garmin = GarminReads
    app.state.clock = lambda: datetime.now(UTC)

    # The coach (spec 15): its provider, built when first asked for, the
    # conversations with a turn running, the clock of a turn's time bound and
    # how long a stream stays silent. Each replaceable by a test.
    app.state.coach_provider = coach.provider_once(settings)
    app.state.coach_turns = CoachTurns()
    app.state.coach_monotonic = time.monotonic
    app.state.coach_keep_alive_seconds = KEEP_ALIVE_SECONDS

    # Every other refusal is FastAPI's own, its sentence in the request's language.
    app.add_exception_handler(HTTPException, refusal_in_words)
    # A refusal over deletions answers with its counts, not only its sentence.
    app.add_exception_handler(sync.RefusedOverDeletions, sync.deletions_refused)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(intervals_key.router)
    app.include_router(language.router)
    app.include_router(sync.router)
    app.include_router(jobs.router)
    app.include_router(stats.router)
    app.include_router(stats_benchmarks.router)
    app.include_router(stats_conditions.router)
    app.include_router(stats_pace_curve.router)
    app.include_router(stats_weeks.router)
    app.include_router(stats_wellness.router)
    app.include_router(calendar.router)
    app.include_router(activity_files.router)
    app.include_router(activities.router)
    app.include_router(recording.router)
    app.include_router(route.router)
    app.include_router(steady.router)
    app.include_router(check_in.router)
    app.include_router(conditions.router)
    app.include_router(athlete.router)
    app.include_router(benchmarks.router)
    app.include_router(goals.router)
    app.include_router(race_day.router)
    app.include_router(availability.router)
    app.include_router(preferences.router)
    app.include_router(methodology_routes.router)
    app.include_router(plan.router)
    app.include_router(commands.router)
    app.include_router(changes.router)
    app.include_router(publish.router)
    app.include_router(adaptation.router)
    app.include_router(adapt_week.router)
    app.include_router(coach.router)

    if settings.frontend_dist_dir is not None:
        # Last, so the catch-all never shadows an API route.
        mount_frontend(app, settings.frontend_dist_dir)

    return app
