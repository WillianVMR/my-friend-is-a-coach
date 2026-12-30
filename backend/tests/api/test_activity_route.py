"""The line of an activity's route: `GET /activities/{id}/route` (spec 4.1 and 16). How a
shape is worked out is tested by hand in `tests/adaptation/test_route_shape.py`; here is whose
it is, its four states, what is asked of Intervals.icu and what is left behind, which is
nothing. Every activity, recording and position is made up: tiny values beside latitude 0 and
longitude 0. One thousandth of a degree there is 111.195 m.
"""

import logging
import re
import uuid
from collections.abc import Callable, Iterator, Sequence
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.recording import no_route
from app.api.route import ActivityRoute
from app.db.models import Activity, Athlete
from app.ingestion.intervals import IntervalsClient
from app.main import create_app
from tests.accounts import TwoAccounts
from tests.api import test_activities, test_activity_recording
from tests.api.test_activities import NOT_FOUND, NOW
from tests.api.test_activity_climbs import FLAT, HILL
from tests.api.test_activity_files import send, trainer_ride
from tests.api.test_activity_recording import recording
from tests.api.test_garmin_hidden import take
from tests.api.two_keys import (
    CREDENTIALS_KEY,
    OWNERS_KEY,
    SECONDS_KEY,
    TwoAtIntervals,
    type_a_key,
)
from tests.api.unbound import NO_KEY, connect, unbind
from tests.chat.tools.world import every_row
from tests.conftest import TEST_PASSWORD, make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY, FakeIntervals

pytestmark = pytest.mark.db

athlete = test_activities.athlete

NOTHING_DRAWN = {
    "point_seconds": 1,
    "east_m": [],
    "north_m": [],
    "latitude_deg": None,
    "longitude_deg": None,
    "width_m": None,
    "height_m": None,
    "first_point": None,
    "last_point": None,
    "shares_the_points": False,
    "climbs": None,
    "virtual": False,
}
NONE = {
    "state": "none",
    "sentence": "This recording holds no positions, so there is no route to draw.",
    **NOTHING_DRAWN,
}
NOT_FROM_INTERVALS = {
    "state": "not_from_intervals",
    "sentence": "This recording did not come from Intervals.icu, so it has no route.",
    **NOTHING_DRAWN,
}
INDOORS = {
    "state": "indoors",
    "sentence": "This workout was indoors, so it has no route.",
    **NOTHING_DRAWN,
}

Half = float | None


def positions(
    time: Any, latitudes: Sequence[Half], longitudes: Sequence[Half]
) -> list[dict[str, Any]]:
    """Intervals.icu's answer: the times, and the positions as two lists."""
    return [
        {"type": "time", "data": time},
        {"type": "latlng", "data": latitudes, "data2": longitudes},
    ]


# Four seconds, those of `RIDE`: two thousandths north, four east, one back south.
SMALL = positions([0, 1, 2, 3], [0.001, 0.003, 0.003, 0.002], [0.002, 0.002, 0.006, 0.006])
SMALL_ROUTE = {
    "state": "drawn",
    "sentence": None,
    "point_seconds": 1,
    "east_m": [0, 0, 445, 445],
    "north_m": [0, 222, 222, 111],
    "latitude_deg": [0.001, 0.003, 0.003, 0.002],
    "longitude_deg": [0.002, 0.002, 0.006, 0.006],
    "width_m": 445,
    "height_m": 222,
    "first_point": 0,
    "last_point": 3,
    "shares_the_points": True,
    # 24 m of road, too short to look for a climb on.
    "climbs": None,
    "virtual": False,
}


@pytest.fixture
def server() -> FakeIntervals:
    return FakeIntervals()


@pytest.fixture
def anonymous(migrated_database: str, server: FakeIntervals) -> Iterator[TestClient]:
    """The application on a real database, with nobody logged in, and a stand-in Intervals.icu."""
    app = create_app(make_settings(database_url=migrated_database, intervals_api_key=API_KEY))
    app.state.clock = lambda: NOW
    app.state.intervals_client_factory = lambda key: IntervalsClient(
        key.get_secret_value(), transport=httpx2.MockTransport(server.handle), sleep=server.sleep
    )
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    return anonymous


def recorded(engine: Engine, athlete: Athlete, *args: Any, **values: Any) -> Activity:
    """The recording's tests' own, on a real road unless said otherwise: theirs is a ride on a
    virtual one."""
    return test_activity_recording.recorded(engine, athlete, *args, **{"type": "Ride", **values})


def path(activity: Activity | uuid.UUID) -> str:
    wanted = activity if isinstance(activity, uuid.UUID) else activity.id
    return f"/api/v1/activities/{wanted}/route"


def route(
    api: TestClient, activity: Activity | uuid.UUID, headers: dict[str, str] | None = None
) -> dict[str, Any]:
    response = api.get(path(activity), headers=headers)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


# --- asking ---------------------------------------------------------------------------------------


def test_the_route_needs_a_login(
    anonymous: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    assert anonymous.get(path(recorded(engine, athlete))).status_code == 401
    assert server.requests == []


def test_what_is_not_an_id_is_refused(api: TestClient) -> None:
    assert api.get("/api/v1/activities/the-long-ride/route").status_code == 422


def test_what_is_not_there_is_not_found_and_nothing_is_asked(
    api: TestClient, server: FakeIntervals, engine: Engine
) -> None:
    before_an_athlete = api.get(path(uuid.uuid7()))
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete", intervals_athlete_id="i0001")
        session.add(athlete)
    never_stored = api.get(path(uuid.uuid7()))
    gone = api.get(path(recorded(engine, athlete, deleted_at=NOW)))

    for response in (before_an_athlete, never_stored, gone):
        assert (response.status_code, response.json()) == (404, NOT_FOUND)
    assert server.requests == []


@pytest.mark.parametrize("bound", [True, False], ids=["with an athlete", "with none"])
def test_another_athletes_route_is_not_found(
    make_two: Callable[..., TwoAccounts], bound: bool
) -> None:
    two = make_two(intervals_api_key=API_KEY)
    server = connect(two)
    with Session(two.engine, expire_on_commit=False) as session:
        ride = recorded(two.engine, session.get_one(Athlete, two.owner_id))
    if not bound:
        unbind(two)

    read = two.second.get(path(ride))

    assert (read.status_code, read.json()) == (404, NOT_FOUND)
    assert server.requests == []
    server.reply(SMALL)
    assert route(two.owner, ride) == SMALL_ROUTE


def test_each_account_asks_with_its_own_key(make_two: Callable[..., TwoAccounts]) -> None:
    two = make_two(intervals_api_key=OWNERS_KEY, credentials_key=CREDENTIALS_KEY)
    intervals = TwoAtIntervals()
    intervals.behind(two.app)
    with Session(two.engine, expire_on_commit=False) as session:
        owners = recorded(two.engine, session.get_one(Athlete, two.owner_id))
        seconds = recorded(two.engine, session.get_one(Athlete, two.second_id))

    # The environment's key is the owner's alone.
    without = two.second.get(path(seconds))
    assert (without.status_code, without.json()) == (409, NO_KEY)
    assert intervals.asked == []

    type_a_key(two, SECONDS_KEY)
    intervals.asked.clear()
    # Turned on its side, so that the two are told apart.
    aside = positions([0, 1, 2, 3], [0.002, 0.002, 0.006, 0.006], [0.001, 0.003, 0.003, 0.002])
    intervals.instead = {
        OWNERS_KEY: httpx2.Response(200, json=SMALL),
        SECONDS_KEY: httpx2.Response(200, json=aside),
    }

    assert route(two.owner, owners) == SMALL_ROUTE
    of_the_second = route(two.second, seconds)

    assert (of_the_second["width_m"], of_the_second["height_m"]) == (222, 445)
    assert intervals.asked == [
        (OWNERS_KEY, f"/api/v1/activity/{owners.intervals_id}/streams"),
        (SECONDS_KEY, f"/api/v1/activity/{seconds.intervals_id}/streams"),
    ]


# --- drawn ----------------------------------------------------------------------------------------


def test_a_route_is_drawn(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    """`data` holds the latitudes: read the other way it would be 222 m wide and 445 high."""
    ride = recorded(engine, athlete)
    server.reply(SMALL)

    response = api.get(path(ride))

    assert (response.status_code, response.json()) == (200, SMALL_ROUTE)
    assert response.headers["cache-control"] == "no-store"
    (request,) = server.requests
    assert request.method == "GET"
    assert request.url.path == f"/api/v1/activity/{ride.intervals_id}/streams"
    assert dict(request.url.params) == {"types": "time,latlng"}


def test_positions_in_pairs_are_drawn_too(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    pairs = [[0.001, 0.002], [0.003, 0.002], [0.003, 0.006], [0.002, 0.006]]
    server.reply([{"type": "time", "data": [0, 1, 2, 3]}, {"type": "latlng", "data": pairs}])

    assert route(api, recorded(engine, athlete)) == SMALL_ROUTE


def test_a_route_with_holes(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    """A sample with half a position, and one of exactly 0 and 0, are holes."""
    server.reply(positions([0, 1, 2, 3], [None, 0.003, 0, 0.002], [0.002, 0.002, 0, 0.006]))

    body = route(api, recorded(engine, athlete))

    assert body["east_m"] == [None, 0, None, 445]
    assert body["north_m"] == [None, 111, None, 0]
    assert body["latitude_deg"] == [None, 0.003, None, 0.002]
    assert body["longitude_deg"] == [None, 0.002, None, 0.006]
    assert (body["width_m"], body["height_m"]) == (445, 111)
    assert (body["first_point"], body["last_point"]) == (1, 3)


def test_only_the_points_of_the_line_say_where_the_route_is() -> None:
    """No bounds, no centre and nothing finer than the points (D26)."""
    assert set(ActivityRoute.model_fields) == {
        "state",
        "sentence",
        "point_seconds",
        "east_m",
        "north_m",
        "latitude_deg",
        "longitude_deg",
        "width_m",
        "height_m",
        "first_point",
        "last_point",
        "shares_the_points",
        "climbs",
        "virtual",
    }


# --- on the charts' points ------------------------------------------------------------------------


def straight(seconds: int) -> list[dict[str, Any]]:
    """A position a second, each 0.0001 degrees north of the one before."""
    return positions(
        list(range(seconds)), [one * 0.0001 for one in range(seconds)], [0.001] * seconds
    )


def test_the_points_and_the_climb_are_the_charts(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    """601 seconds are 301 points of 2, and the climb from 200 to 400 s is from the point 100
    to the point 200."""
    ride = recorded(engine, athlete, HILL)
    server.reply(straight(601))

    body = route(api, ride)

    charts = recording(api, ride)
    assert (charts["point_seconds"], len(charts["seconds"])) == (2, 301)
    assert (body["point_seconds"], len(body["north_m"])) == (2, 301)
    assert body["shares_the_points"] is True
    assert body["climbs"] == [{"first_point": 100, "last_point": 200}]
    # Point k holds the seconds 2k and 2k + 1 and takes the second: 201 and 401 steps of
    # 11.1195 m.
    assert (body["north_m"][100], body["north_m"][200]) == (2235, 4459)


def test_a_road_with_no_climb_has_an_empty_list(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    server.reply(straight(601))

    assert route(api, recorded(engine, athlete, FLAT))["climbs"] == []


@pytest.mark.parametrize(
    "time",
    [[*range(600)], [*range(602)], [*range(600), 601], [*range(600), None], [1, *range(1, 601)]],
    ids=["one fewer", "one more", "another end", "one missing", "another start"],
)
def test_other_times_than_the_charts_share_nothing(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete, time: list[Any]
) -> None:
    server.reply(positions(time, [0.001] * len(time), [0.002] * len(time)))

    body = route(api, recorded(engine, athlete, HILL))

    assert (body["state"], body["shares_the_points"], body["climbs"]) == ("drawn", False, None)


@pytest.mark.parametrize(
    ("channels", "values"),
    [
        (HILL, {"streams_fetched_at": None}),
        (HILL, {"streams_error": "a made-up refusal"}),
        ({}, {}),
        # Nothing to chart.
        ({"time": HILL["time"]}, {}),
    ],
    ids=["not fetched", "refused", "none stored", "nothing drawn"],
)
def test_without_the_charts_the_line_is_drawn_and_shares_nothing(
    api: TestClient,
    server: FakeIntervals,
    engine: Engine,
    athlete: Athlete,
    channels: dict[str, Sequence[float]],
    values: dict[str, Any],
) -> None:
    server.reply(straight(601))

    body = route(api, recorded(engine, athlete, channels, **values))

    assert (body["state"], body["shares_the_points"], body["climbs"]) == ("drawn", False, None)


# --- no route -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "reply",
    [
        payloads.POSITIONS_NONE,
        payloads.POSITIONS_OTHER_SHAPE,
        payloads.POSITIONS_FEWER,
        positions([0, 1], [0.001, None], [0.002, 0.002]),
        positions([0, 1], [0, 0], [0, 0]),
        positions([0, 1], [None, None], [None, None]),
        positions(None, [0.001, 0.002], [0.002, 0.002]),
        [],
        {"made": "up"},
    ],
    ids=[
        "no positions",
        "a shape nobody described",
        "fewer than the times",
        "one position",
        "0 and 0 alone",
        "empty ones",
        "no times",
        "nothing",
        "no list",
    ],
)
def test_an_answer_with_no_line_in_it(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete, reply: Any
) -> None:
    server.reply(reply)

    assert route(api, recorded(engine, athlete)) == NONE
    assert len(server.requests) == 1


def test_an_upload_and_a_workout_from_garmin_have_none(
    make_two: Callable[..., TwoAccounts],
) -> None:
    two = make_two(intervals_api_key=API_KEY)
    server = connect(two)
    stored = take(two, trainer_ride())
    (sent,) = send(two.second, trainer_ride())["activities"]

    assert route(two.owner, stored) == NOT_FROM_INTERVALS
    # Said before any key is looked at: this account has none.
    assert route(two.second, uuid.UUID(sent["id"])) == NOT_FROM_INTERVALS
    assert server.requests == []


@pytest.mark.parametrize(
    "values",
    [
        {"type": "Ride", "indoor": True},
        {"sport": "run", "type": "Run", "indoor": True},
        {"sport": "swim", "type": "Swim", "indoor": None},
        {"sport": "swim", "type": "Swim", "indoor": True},
    ],
    ids=["a ride", "a run", "a pool swim", "a pool swim marked as indoors"],
)
def test_a_workout_indoors_has_none_and_is_not_offered_one(
    api: TestClient,
    server: FakeIntervals,
    engine: Engine,
    athlete: Athlete,
    values: dict[str, Any],
) -> None:
    activity = recorded(engine, athlete, distance_m=1000.0, **values)

    assert route(api, activity) == INDOORS
    assert server.requests == []
    assert recording(api, activity)["state"] == "drawn"
    assert recording(api, activity)["route_offered"] is False


@pytest.mark.parametrize(
    "values",
    [
        {"type": "Ride"},
        {"type": "Ride", "indoor": None},
        {"sport": "swim", "type": "OpenWaterSwim"},
        {"sport": "other", "type": "Hike"},
    ],
    ids=["outdoors", "not known to be indoors", "open water", "another sport"],
)
def test_a_drawn_recording_outdoors_is_offered_its_route(
    api: TestClient,
    server: FakeIntervals,
    engine: Engine,
    athlete: Athlete,
    values: dict[str, Any],
) -> None:
    activity = recorded(engine, athlete, distance_m=1000.0, **values)

    assert recording(api, activity)["route_offered"] is True
    # Reading the recording asks for nothing.
    assert server.requests == []
    server.reply(SMALL)
    assert route(api, activity)["state"] == "drawn"


@pytest.mark.parametrize("indoor", [True, False, None])
@pytest.mark.parametrize(
    ("sport", "type_"), [("bike", "VirtualRide"), ("run", "VirtualRun")], ids=["a ride", "a run"]
)
def test_a_workout_on_a_virtual_road_is_offered_its_route_and_says_so(
    api: TestClient,
    server: FakeIntervals,
    engine: Engine,
    athlete: Athlete,
    sport: str,
    type_: str,
    indoor: bool | None,
) -> None:
    activity = recorded(engine, athlete, sport=sport, type=type_, indoor=indoor, distance_m=1000.0)

    assert recording(api, activity)["route_offered"] is True
    assert server.requests == []
    server.reply(SMALL)
    # No degrees of a made-up world: there is no map of it, and the page draws the metres.
    assert route(api, activity) == {
        **SMALL_ROUTE,
        "latitude_deg": None,
        "longitude_deg": None,
        "virtual": True,
    }


def test_a_virtual_road_indoors_has_a_line_and_still_no_climb_nor_altitude(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    """The hill of the climb's own tests: only the line is new indoors."""
    ride = recorded(engine, athlete, HILL, type="VirtualRide", indoor=True, distance_m=6000.0)
    server.reply(straight(601))

    body = route(api, ride)

    assert (body["state"], body["virtual"]) == ("drawn", True)
    assert (body["shares_the_points"], body["climbs"]) == (True, None)
    charts = recording(api, ride)
    assert (charts["altitude"], charts["gradient_percent"], charts["climbs"]) == (None, None, None)


def test_a_virtual_road_whose_recording_holds_no_positions(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    server.reply(payloads.POSITIONS_NONE)

    assert route(api, recorded(engine, athlete, type="VirtualRide", indoor=True)) == NONE


def test_a_virtual_road_with_no_distance_is_not_offered_a_route(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride = recorded(engine, athlete, type="VirtualRide", indoor=True, distance_m=None)

    assert recording(api, ride)["route_offered"] is False


@pytest.mark.parametrize("origin", ["file", "garmin"])
def test_a_virtual_road_that_is_not_from_intervals_icu_may_have_no_route(origin: str) -> None:
    assert no_route(origin=origin, activity_type="VirtualRide", indoor=True) == "not_from_intervals"


@pytest.mark.parametrize("distance_m", [None, 0.0])
def test_a_workout_with_no_distance_is_not_offered_a_route(
    api: TestClient,
    server: FakeIntervals,
    engine: Engine,
    athlete: Athlete,
    distance_m: float | None,
) -> None:
    """Strength work, whose `indoor` nobody said. The route itself has no state for it: asked
    all the same, it finds no positions."""
    activity = recorded(
        engine, athlete, sport="other", type="WeightTraining", indoor=None, distance_m=distance_m
    )

    drawn = recording(api, activity)
    assert (drawn["state"], drawn["route_offered"]) == ("drawn", False)
    server.reply(payloads.POSITIONS_NONE)
    assert route(api, activity) == NONE


@pytest.mark.parametrize(
    ("language", "none", "not_from_intervals", "indoors"),
    [
        (
            "pt-BR,pt;q=0.9",
            "Este registro não contém posições, por isso não há percurso para desenhar.",
            "Este registro não veio do Intervals.icu, por isso não tem percurso.",
            "Este treino foi feito em ambiente fechado, por isso não tem percurso.",
        ),
        (
            "es",
            "Este registro no contiene posiciones, por eso no hay recorrido que dibujar.",
            "Este registro no vino de Intervals.icu, por eso no tiene recorrido.",
            "Este entrenamiento se hizo en interior, por eso no tiene recorrido.",
        ),
    ],
)
def test_the_sentences_in_the_language_asked_for(
    make_two: Callable[..., TwoAccounts],
    language: str,
    none: str,
    not_from_intervals: str,
    indoors: str,
) -> None:
    asked = {"Accept-Language": language}
    two = make_two(intervals_api_key=API_KEY)
    server = connect(two)
    (sent,) = send(two.owner, trainer_ride())["activities"]
    with Session(two.engine, expire_on_commit=False) as session:
        owner = session.get_one(Athlete, two.owner_id)
    server.reply(payloads.POSITIONS_NONE)

    assert route(two.owner, recorded(two.engine, owner), asked)["sentence"] == none
    assert route(two.owner, uuid.UUID(sent["id"]), asked)["sentence"] == not_from_intervals
    inside = recorded(two.engine, owner, indoor=True)
    assert route(two.owner, inside, asked)["sentence"] == indoors


# --- a failure of Intervals.icu -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "headers", "answered", "sentence"),
    [
        (401, {}, 502, "Intervals.icu did not accept the API key"),
        (404, {}, 502, "Intervals.icu could not be reached"),
        (500, {}, 502, "Intervals.icu could not be reached"),
        # Longer than the client waits, so it does not ask again either.
        (429, {"Retry-After": "600"}, 503, "Intervals.icu rate limit reached"),
    ],
)
def test_a_failure_is_an_error_and_is_asked_once(
    api: TestClient,
    server: FakeIntervals,
    engine: Engine,
    athlete: Athlete,
    status: int,
    headers: dict[str, str],
    answered: int,
    sentence: str,
) -> None:
    server.reply(SMALL, status=status, headers=headers)

    response = api.get(path(recorded(engine, athlete)))

    assert (response.status_code, response.json()) == (answered, {"detail": sentence})
    assert response.headers.get("retry-after") == headers.get("Retry-After")
    assert len(server.requests) == 1


def test_a_connection_that_fails_is_an_error(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    server.fail_with(httpx2.ConnectError("made up"))

    response = api.get(path(recorded(engine, athlete)))

    assert response.status_code == 502
    assert response.json() == {"detail": "Intervals.icu could not be reached"}
    assert len(server.requests) == 1


# --- what is left behind --------------------------------------------------------------------------


def test_no_connection_to_the_database_is_held_while_intervals_icu_is_asked(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    app: Any = api.app
    held: list[int] = []

    def answer(_request: httpx2.Request) -> httpx2.Response:
        held.append(app.state.engine.pool.checkedout())
        return httpx2.Response(200, json=SMALL)

    app.state.intervals_client_factory = lambda key: IntervalsClient(
        key.get_secret_value(), transport=httpx2.MockTransport(answer)
    )

    assert route(api, recorded(engine, athlete)) == SMALL_ROUTE
    assert held == [0]


def test_the_read_writes_nothing_and_logs_nothing_of_a_position_or_of_the_shape(
    api: TestClient,
    server: FakeIntervals,
    engine: Engine,
    athlete: Athlete,
    caplog: pytest.LogCaptureFixture,
) -> None:
    ride = recorded(engine, athlete, HILL)
    # The first request brings the account in (`app.auth.accounts`), whatever it asks.
    recording(api, ride)
    before = every_row(engine)
    assert before["activity"]
    assert before["activity_stream"]
    # A tenth of a degree and a little more, so that its metres are five digits long, which
    # nothing else logged is: 0.1234 degrees are 13,721.5 m.
    far = positions([0, 1], [0.1111, 0.2345], [0.1111, 0.2345])
    caplog.set_level(logging.DEBUG)
    server.reply(far)
    server.reply(far, status=500)
    server.reply(positions([0], [0.1111, 0.2345], [0.1111, 0.2345]))

    body = route(api, ride)
    assert api.get(path(ride)).status_code == 502
    assert route(api, ride)["state"] == "none"

    assert body["north_m"][1] in (13721, 13722)
    assert body["latitude_deg"] == body["longitude_deg"] == [0.1111, 0.2345]
    logged = caplog.text
    # The request itself is logged, so the log was heard.
    assert "/streams" in logged
    assert "0.1111" not in logged
    assert "0.2345" not in logged
    assert "latlng" not in logged.replace("types=time%2Clatlng", "")
    for metres in {body["width_m"], body["height_m"], body["east_m"][1], body["north_m"][1]}:
        assert not re.search(rf"\b{metres}\b", logged)
    assert every_row(engine) == before
