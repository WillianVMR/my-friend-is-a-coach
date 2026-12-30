"""Every route works for the athlete of its session, or is on a written list (spec 5.6).

The structural test of step D1 of stage 5. It walks the routes of the whole application
and needs no database. A route added tomorrow that finds its athlete neither way below
fails here by its name.

A route finds the session's athlete in one of two ways:

- it depends on `app.auth.accounts.session_athlete`, itself or through another
  dependency: seen in the route's tree of dependencies;
- it opens its own database sessions, or holds none while it works, and so asks in its
  body: `athlete_id_of(request)`, `session_athlete(request, session)`, or
  `work_of_the_session(request)`, which gives the account's Intervals.icu key too. That
  is read from the source of the route's function and of the functions of the same
  module it uses: one of the three is called there, or handed on to a call
  (`publish_once(request, work_of_the_session)`). An import, a docstring or a function of the
  module that the route does not use is not enough.

What the test cannot see is a route that asks for the athlete and then reads by
something else. The tests with two accounts (`tests.accounts`) are for that.
"""

import ast
import inspect
import textwrap
from collections.abc import Callable, Iterator
from pathlib import Path
from types import FunctionType
from typing import Any, TypeGuard

import pytest
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.dependencies.models import Dependant
from fastapi.routing import iter_route_contexts

import app
from app.api.intervals import athlete_id_of, intervals_client, work_of_the_session
from app.auth.accounts import session_athlete
from app.auth.job import require_job_secret
from app.auth.session import require_session, session_account
from app.main import create_app
from tests.conftest import make_settings

# The routes that work for no session's athlete: what guards each, a dependency the test
# looks for or None for a route anyone may call, and why it needs no athlete.
NOT_THE_SESSIONS: dict[str, tuple[Callable[..., Any] | None, str]] = {
    "GET /health": (None, "whether the service is awake; reads no data"),
    "GET /api/openapi.json": (None, "the schema of the API, which the repository shows too"),
    "GET /api/docs": (None, "the page of that schema; what it sends is guarded by its route"),
    "GET /docs/oauth2-redirect": (None, "FastAPI's own page beside /api/docs; holds no data"),
    "GET /{path:path}": (None, "the built frontend: files, no data"),
    "POST /api/v1/auth/login": (None, "opens the session"),
    "POST /api/v1/auth/logout": (None, "closes whatever session there is"),
    "GET /api/v1/auth/me": (session_account, "the account's name, no athlete's data"),
    "POST /api/v1/athlete/thresholds/css-from-test": (
        require_session,
        "arithmetic on the two times sent; reads no table",
    ),
    "GET /api/v1/methodologies/{methodology_id}": (
        require_session,
        "what a shipped file holds, the same for everyone; reads no database",
    ),
    "GET /api/v1/intervals/connection": (
        require_session,
        "whether the session's account has a key, never the key; no athlete's data",
    ),
    "PUT /api/v1/intervals/key": (
        require_session,
        "the key of the session's account, which it has before its first sync makes an athlete",
    ),
    "DELETE /api/v1/intervals/key": (
        require_session,
        "forgets the key of the session's account; its athlete's data stays",
    ),
    "GET /api/v1/language": (
        require_session,
        "the language of the session's account; no athlete's data",
    ),
    "PUT /api/v1/language": (
        require_session,
        "the language of the session's account, which may choose before it has an athlete",
    ),
    "POST /api/internal/jobs/sync": (
        require_job_secret,
        "a job: walks the accounts with a key, each for its own athlete",
    ),
    "POST /api/internal/jobs/publish": (
        require_job_secret,
        "a job: walks the accounts with a key, each for its own athlete",
    ),
    "POST /api/internal/jobs/adapt": (
        require_job_secret,
        "a job: walks the accounts with an athlete, each for its own",
    ),
    "POST /api/internal/jobs/garmin": (
        require_job_secret,
        "a job: works for the owner's account alone, whose the Garmin key is",
    ),
}

_ASKS = (athlete_id_of, session_athlete, work_of_the_session)


# --- reading a route ----------------------------------------------------------------------


def _depends_on(dependant: Dependant | None, wanted: Callable[..., Any]) -> bool:
    return dependant is not None and any(
        one.call is wanted or _depends_on(one, wanted) for one in dependant.dependencies
    )


def _handed_to_or_called(function: FunctionType) -> set[str]:
    """The names a function calls, or hands to a call as an argument."""
    names = set()
    for node in ast.walk(ast.parse(textwrap.dedent(inspect.getsource(function)))):
        if isinstance(node, ast.Call):
            for used in (node.func, *node.args, *(one.value for one in node.keywords)):
                if isinstance(used, ast.Name):
                    names.add(used.id)
    return names


def _uses(function: Callable[..., Any], *wanted: Callable[..., Any]) -> bool:
    """Whether the function, or one of its own module that it uses, uses one of `wanted`."""
    waiting: list[object] = [function]
    seen: set[object] = set()
    while waiting:
        one = waiting.pop()
        if not isinstance(one, FunctionType) or one in seen:
            continue
        seen.add(one)
        for name in _handed_to_or_called(one):
            used = one.__globals__.get(name)
            if used in wanted:
                return True
            if getattr(used, "__module__", None) == function.__module__:
                waiting.append(used)
    return False


def _routes(made: FastAPI) -> Iterator[tuple[str, Dependant | None, Callable[..., Any]]]:
    """Each route as "METHOD /path", with its dependencies and its function."""
    for route in iter_route_contexts(made.routes):
        # A route of a kind read here for the first time (a mount, a websocket) has no
        # methods or no function: the test then fails and says so, and never skips it.
        path, methods, function = route.path, route.methods, route.endpoint
        if not path or not methods or function is None:
            pytest.fail(f"a route of a kind this test cannot read: {route}")
        for method in sorted(set(methods) - {"HEAD"}):
            yield f"{method} {path}", getattr(route, "dependant", None), function


def _with_no_athlete(made: FastAPI) -> list[str]:
    return [
        name
        for name, dependant, function in _routes(made)
        if not _depends_on(dependant, session_athlete) and not _uses(function, *_ASKS)
    ]


@pytest.fixture
def whole(tmp_path: Path) -> FastAPI:
    """The application as production has it, with the built frontend."""
    (tmp_path / "index.html").write_text("<!doctype html>")
    return create_app(make_settings(frontend_dist_dir=tmp_path))


# --- the routes ---------------------------------------------------------------------------


def test_every_route_works_for_the_sessions_athlete_or_is_on_the_list(whole: FastAPI) -> None:
    without = [name for name in _with_no_athlete(whole) if name not in NOT_THE_SESSIONS]

    assert without == [], "routes that ask neither for the session's athlete nor are on the list"


def test_the_list_names_only_routes_there_are_with_the_guard_it_says(whole: FastAPI) -> None:
    dependencies = {name: dependant for name, dependant, _ in _routes(whole)}

    assert set(NOT_THE_SESSIONS) <= set(dependencies)
    # An entry whose route finds the athlete after all is out of date.
    assert set(NOT_THE_SESSIONS) <= set(_with_no_athlete(whole))
    for name, (guard, _) in NOT_THE_SESSIONS.items():
        assert guard is None or _depends_on(dependencies[name], guard), name


def test_a_route_asks_intervals_with_the_key_of_the_sessions_account(whole: FastAPI) -> None:
    """Whatever opens the client in its own module takes the key from the session's account
    (spec 5.6)."""
    asking = {
        name: function for name, _, function in _routes(whole) if _uses(function, intervals_client)
    }
    # The one that asks with the key just typed for the account, before it is stored.
    asking.pop("PUT /api/v1/intervals/key")

    assert "GET /api/v1/athlete/thresholds/intervals" in asking
    assert [name for name, one in asking.items() if not _uses(one, work_of_the_session)] == []


def test_every_other_route_refuses_without_a_session_before_it_works(whole: FastAPI) -> None:
    open_to_anyone = [
        name
        for name, dependant, _ in _routes(whole)
        if name not in NOT_THE_SESSIONS and not _depends_on(dependant, require_session)
    ]

    assert open_to_anyone == []


# --- the only athlete -----------------------------------------------------------------------

APP = Path(app.__file__).parent

# The files that may read the table of athletes with no condition, and why. A loop meant
# to cover every athlete goes here too, with its reason.
EVERY_ATHLETE: dict[str, str] = {
    "auth/accounts.py": "whether there is exactly one athlete, to bind the owner's account to",
}


def _unfiltered_selects(source: str) -> int:
    """How many times a source selects the athlete, or a column of it, and says not which.

    A `select(Athlete...)` counts as filtered when `.where(...)`, `.filter(...)` or
    `.filter_by(...)` is called on it in the same expression, whatever it asks.
    """
    tree = ast.parse(source)
    inner = {id(one.func.value): one for one in ast.walk(tree) if _is_method(one)}
    unfiltered = 0
    for node in ast.walk(tree):
        if not _selects_the_athlete(node):
            continue
        above: ast.AST | None = node
        while above is not None and not _is_condition(above):
            above = inner.get(id(above))
        unfiltered += above is None
    return unfiltered


def _is_method(node: ast.AST) -> TypeGuard[Any]:
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)


def _is_condition(node: ast.AST) -> bool:
    return _is_method(node) and node.func.attr in {"where", "filter", "filter_by"}


def _selects_the_athlete(node: ast.AST) -> bool:
    """`select(Athlete)` or `select(Athlete.id)`; `session.query(Athlete)` too."""
    if not isinstance(node, ast.Call) or not node.args:
        return False
    called = node.func
    name = called.id if isinstance(called, ast.Name) else getattr(called, "attr", None)
    first = node.args[0]
    of = first.value if isinstance(first, ast.Attribute) else first
    return name in {"select", "query"} and isinstance(of, ast.Name) and of.id == "Athlete"


def test_nothing_finds_the_only_athlete_but_what_is_listed() -> None:
    finds = {
        str(file.relative_to(APP))
        for file in APP.rglob("*.py")
        if _unfiltered_selects(file.read_text())
    }

    assert finds == set(EVERY_ATHLETE)


def test_no_route_imports_a_way_to_an_athlete_that_is_not_the_sessions() -> None:
    """Neither the one that was there before step D1, nor the owner's: a job walks the accounts."""
    imports = {
        (file.name, name.name)
        for file in (APP / "api").rglob("*.py")
        for node in ast.walk(ast.parse(file.read_text()))
        if isinstance(node, ast.ImportFrom)
        for name in node.names
        if name.name in {"the_athlete", "owner_athlete", "owner_athlete_id"}
    }

    assert imports == set()


@pytest.mark.parametrize(
    ("source", "unfiltered"),
    [
        ("select(Athlete)", 1),
        ("session.scalars(select(Athlete).order_by(Athlete.id).limit(1)).first()", 1),
        ("select(Athlete.id).limit(2)", 1),
        ("select(Athlete).where(Athlete.id == one)", 0),
        ("select(Athlete.id).order_by(Athlete.id).where(Athlete.id == one)", 0),
        ("select(Goal)", 0),
    ],
)
def test_an_unfiltered_select_is_told_from_a_filtered_one(source: str, unfiltered: int) -> None:
    assert _unfiltered_selects(source) == unfiltered


# --- the test itself: what it lets through and what it does not ----------------------------


def _uses_it(request: Request) -> None:
    _finds(request)


def _finds(request: Request) -> object:
    return athlete_id_of(request)


def _hands_it_on(request: Request) -> object:
    return map(athlete_id_of, [request])


def _only_names_it(request: Request) -> str:
    """athlete_id_of(request)"""
    return "athlete_id_of(request)"


def _nobody() -> None: ...


def test_a_new_route_that_finds_no_athlete_is_named() -> None:
    router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_session)])
    router.add_api_route("/by-its-dependency", _nobody, dependencies=[Depends(session_athlete)])
    router.add_api_route("/through-a-function", _uses_it)
    router.add_api_route("/handed-on", _hands_it_on)
    router.add_api_route("/named-only", _only_names_it)
    router.add_api_route("/forgotten", _nobody, methods=["POST"])
    made = FastAPI(openapi_url=None)
    made.include_router(router)

    assert _with_no_athlete(made) == ["GET /api/v1/named-only", "POST /api/v1/forgotten"]
