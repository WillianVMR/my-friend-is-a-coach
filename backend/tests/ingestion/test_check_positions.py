"""The probe of an activity's positions, `check --positions` (P4a), against the stand-in,
and the check's `--env-file`.

Every activity and every position is made up (`payloads.py`). No test reaches Intervals.icu:
the way there of a key read with `--env-file` is refused in every test (`tests/conftest.py`).
"""

import io
import json
import math
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.ingestion import check
from app.ingestion.check import is_outdoors, run_positions
from app.ingestion.intervals import IntervalsClient, IntervalsRequestError
from app.ingestion.schemas import Activity, ActivityPositions
from app.publishing import probe
from tests.conftest import make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import FakeIntervals

TODAY = date(2026, 11, 22)
APP_DIR = Path(__file__).resolve().parents[2] / "app"
KEY = "made-up-check-key-5d1b"
COORDINATE = "0.00"  # what every made-up coordinate begins with


def outing(number: int, **record: Any) -> dict[str, Any]:
    """A made-up activity outdoors, on the day of November of its number."""
    return {
        **payloads.OUTDOOR_RIDE,
        "id": f"i80000{number}",
        "name": "Invented outing",
        "start_date_local": f"2026-11-{number:02d}T08:30:00",
        **record,
    }


# Oldest first, to see the probe order them itself. Six are outdoors with a distance, of
# which the oldest is not asked.
LISTED = [
    outing(1),
    outing(2, source="OAUTH_CLIENT"),
    outing(3),
    outing(4),
    outing(5, type="Run"),
    outing(6, type="OpenWaterSwim"),
    outing(7, distance=0.0),
    outing(8, distance=None),
    payloads.POOL_SWIM,
    payloads.TRAINER_RIDE,
    payloads.STRAVA_STUB,
]


def run(client: IntervalsClient) -> list[str]:
    output = io.StringIO()
    run_positions(client, today=TODAY, out=output)
    return output.getvalue().splitlines()


def replies(server: FakeIntervals) -> None:
    server.reply(LISTED)
    server.reply(payloads.POSITIONS_TWO_LISTS)
    server.reply(payloads.POSITIONS_PAIRS)
    server.reply(payloads.POSITIONS_FEWER)
    server.reply(payloads.POSITIONS_OTHER_SHAPE)
    server.reply(payloads.POSITIONS_NONE)


def test_the_probe_says_in_which_shape_the_positions_come(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    replies(server)

    assert run(client) == [
        "Positions of activities outdoors, the last 90 days",
        "Activities: 11, of which 1 without data; outdoors with a distance 6, asked 5",
        "  sources of those asked: GARMIN_CONNECT 4, OAUTH_CLIENT 1",
        "Answered 5, refused 0",
        "Answers with a latlng stream: 4 of 5",
        # The newest four are Garmin's: two lists, pairs, two lists, another shape. The
        # oldest asked is the other service's and came with no positions.
        "  by source: GARMIN_CONNECT 4 of 4, OAUTH_CLIENT 0 of 1",
        "Shapes of the positions: two lists 2, pairs 1, other 1, none 1",
        "  in two lists or in pairs, by source: GARMIN_CONNECT 3 of 4, OAUTH_CLIENT 0 of 1",
        "Of the 3 answers in two lists or in pairs:",
        # 5 of 5 and 4 of 4, then 2 positions for 3 samples.
        "  as many positions as time samples: 2 of 3",
        # 5, 4 and 2 points; 2, 3 and 0 of them empty.
        "  points: 11, of which 5 empty",
        "  positions that are exactly 0 and 0: 0",
        # The other service's answer came in no known shape, so it is not named.
        "    by source: GARMIN_CONNECT 0",
        "  every position that is not empty two numbers within plus or minus 180: 3 of 3",
        "Another shape, its types: data list of dict 1",
        "  its keys: data 1, lat 1, lng 1, name 1, not a plain name 1, type 1",
    ]


def test_the_probe_counts_the_positions_of_exactly_0_and_0(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([outing(1, source="STRAVA"), outing(2, source="OAUTH_CLIENT"), outing(3)])
    server.reply(payloads.POSITIONS_ZEROS_TWO_LISTS)
    server.reply(payloads.POSITIONS_ZEROS_PAIRS)
    server.reply(payloads.POSITIONS_PAIRS)

    assert run(client)[8:] == [
        "Of the 3 answers in two lists or in pairs:",
        "  as many positions as time samples: 3 of 3",
        # 7, 4 and 4 points; 1, 1 and 3 of them empty. One of 0 and 0 is not an empty one.
        "  points: 15, of which 5 empty",
        "  positions that are exactly 0 and 0: 5",
        "    by source: GARMIN_CONNECT 3, OAUTH_CLIENT 2, STRAVA 0",
        "  every position that is not empty two numbers within plus or minus 180: 3 of 3",
    ]


def test_the_positions_of_one_source_are_counted_together(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([outing(1), outing(2)])
    server.reply(payloads.POSITIONS_ZEROS_TWO_LISTS)
    server.reply(payloads.POSITIONS_ZEROS_PAIRS)

    lines = run(client)

    assert "  positions that are exactly 0 and 0: 5" in lines
    assert "    by source: GARMIN_CONNECT 5" in lines


def test_the_probe_sends_one_read_an_activity_the_newest_first(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    replies(server)
    run(client)

    assert {request.method for request in server.requests} == {"GET"}
    listing, *asked = server.requests
    assert listing.url.path == "/api/v1/athlete/0/activities"
    assert dict(listing.url.params) == {"oldest": "2026-08-24", "newest": "2026-11-22"}
    assert [request.url.path for request in asked] == [
        f"/api/v1/activity/i80000{n}/streams" for n in (6, 5, 4, 3, 2)
    ]
    assert all(dict(request.url.params) == {"types": "time,latlng"} for request in asked)


def test_an_error_on_one_activity_is_counted_by_its_kind_and_passed(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([outing(4), outing(3), outing(2), outing(1)])
    server.reply(payloads.POSITIONS_PAIRS, status=404)
    server.reply(status=503, text="Invented outage")
    server.reply(text="not JSON 0.0091")
    server.reply(payloads.POSITIONS_TWO_LISTS)

    lines = run(client)

    assert len(server.requests) == 5
    # The three that were refused are not counted by source either.
    assert lines[3:8] == [
        "Answered 1, refused 3 (IntervalsRequestError HTTP 404 1, "
        "IntervalsUnavailable HTTP 503 1, IntervalsUnexpectedResponse 1)",
        "Answers with a latlng stream: 1 of 1",
        "  by source: GARMIN_CONNECT 1 of 1",
        "Shapes of the positions: two lists 1, pairs 0, other 0, none 0",
        "  in two lists or in pairs, by source: GARMIN_CONNECT 1 of 1",
    ]


def test_with_no_activity_to_ask_nothing_more_is_asked(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([payloads.TRAINER_RIDE, payloads.POOL_SWIM])

    assert run(client) == [
        "Positions of activities outdoors, the last 90 days",
        "Activities: 2, of which 0 without data; outdoors with a distance 0, asked 0",
        "  sources of those asked: none",
        "Answered 0, refused 0",
        "Answers with a latlng stream: 0 of 0",
        "  by source: none",
        "Shapes of the positions: two lists 0, pairs 0, other 0, none 0",
        "  in two lists or in pairs, by source: none",
        "Of the 0 answers in two lists or in pairs:",
        "  as many positions as time samples: 0 of 0",
        "  points: 0, of which 0 empty",
        "  positions that are exactly 0 and 0: 0",
        "    by source: none",
        "  every position that is not empty two numbers within plus or minus 180: 0 of 0",
    ]
    assert len(server.requests) == 1


@pytest.mark.parametrize(
    ("record", "outdoors"),
    [
        ({}, True),
        ({"trainer": None}, True),
        ({"trainer": True}, False),
        ({"type": "VirtualRide", "trainer": None}, False),
        ({"type": "VirtualRun", "trainer": False}, False),
        ({"type": "Swim"}, False),
        ({"type": "OpenWaterSwim"}, True),
    ],
)
def test_what_counts_as_outdoors(record: dict[str, Any], outdoors: bool) -> None:
    assert is_outdoors(Activity.model_validate(outing(1, **record))) is outdoors


# --- the shapes ------------------------------------------------------------------------------


def latlng(**stream: Any) -> list[dict[str, Any]]:
    return [{"type": "time", "data": [0, 1]}, {"type": "latlng", **stream}]


@pytest.mark.parametrize(
    ("reply", "shape", "types"),
    [
        (latlng(), "none", ()),
        (latlng(data=None), "none", ()),
        (latlng(data=[], data2=[]), "none", ()),
        # Nothing says which shape these two would have had.
        (latlng(data=[None, None]), "none", ()),
        ([], "none", ()),
        (latlng(data=[None, None], data2=[None, None]), "two lists", ()),
        (latlng(data=[None, [0.0001, 0.0002]]), "pairs", ()),
        (latlng(data=[0.0001, 0.0002]), "other", ("data list of float",)),
        (
            latlng(data=[0.0001], data2=["0.0002"]),
            "other",
            ("data list of float", "data2 list of str"),
        ),
        (
            latlng(data=[[0.0001, 0.0002, 0.0003], []]),
            "other",
            ("data list of list or list of float",),
        ),
        (latlng(data="0.0001,0.0002"), "other", ("data str",)),
        ({"latlng": [0.0001]}, "other", ("reply dict",)),
        ([[0.0001]], "other", ("reply list of list of float",)),
        ("0.0001", "other", ("reply str",)),
        (None, "other", ("reply NoneType",)),
    ],
)
def test_the_shape_of_a_reply(reply: Any, shape: str, types: tuple[str, ...]) -> None:
    answer = ActivityPositions.from_reply(reply)

    assert (answer.shape, answer.other_types) == (shape, types)
    assert COORDINATE not in repr(answer)
    if shape in ("other", "none"):
        assert answer.positions == ()


def test_a_half_that_is_not_a_finite_number_makes_the_sample_empty() -> None:
    answer = ActivityPositions.from_reply(
        latlng(data=[math.nan, 0.0001, 10**400, 0.0002], data2=[0.0003, math.inf, 0.0004])
    )

    # The second list is a sample short of the first.
    assert answer.positions == (None, None, None, None)
    assert check.within_degrees(answer) is None


def test_a_position_beyond_180_is_told() -> None:
    answer = ActivityPositions.from_reply(latlng(data=[[0.0001, 180.0], [0.0001, -180.5]]))

    assert check.within_degrees(answer) is False


@pytest.mark.parametrize(
    ("data", "count"),
    [
        ([[0.0, 0.0]], 1),
        ([[0, 0]], 1),
        ([[-0.0, 0], [0.0, -0.0]], 2),
        ([[0.0, 0.0001], [0.0001, 0.0]], 0),
        ([[0.0, None], None, [0.0001, 0.0002]], 0),
        # Near is not exact.
        ([[1e-9, 0.0]], 0),
    ],
)
def test_only_a_position_with_both_halves_0_is_0_and_0(data: list[Any], count: int) -> None:
    pairs = ActivityPositions.from_reply(latlng(data=data))
    halves = [pair or [None, None] for pair in data]
    two_lists = ActivityPositions.from_reply(
        latlng(data=[one for one, _ in halves], data2=[other for _, other in halves])
    )

    assert (pairs.shape, two_lists.shape) == ("pairs", "two lists")
    assert (check.zero_and_zero(pairs), check.zero_and_zero(two_lists)) == (count, count)


# --- nothing private ----------------------------------------------------------------------------


def test_the_command_prints_no_coordinate_id_name_or_date(
    client: IntervalsClient,
    server: FakeIntervals,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    server.reply(LISTED)
    server.reply(payloads.POSITIONS_TWO_LISTS)
    server.reply(payloads.POSITIONS_PAIRS)
    server.reply(payloads.POSITIONS_FEWER)
    server.reply(payloads.POSITIONS_OTHER_SHAPE)
    server.reply(payloads.POSITIONS_ZEROS_TWO_LISTS)
    monkeypatch.setattr(check, "get_settings", _settings)
    monkeypatch.setattr(IntervalsClient, "from_settings", lambda _: client)

    assert check.main(["--positions"]) == 0

    captured = capsys.readouterr()
    assert captured.err == ""
    assert "Answers with a latlng stream: 5 of 5" in captured.out
    assert "exactly 0 and 0: 3\n    by source: GARMIN_CONNECT 0, OAUTH_CLIENT 3" in captured.out
    everything = captured.out + captured.err
    for private in (COORDINATE, "i80000", "Invented", "2026", "08:30"):
        # Each is in what the server sent, so its absence means something.
        assert private in json.dumps([LISTED, payloads.POSITIONS_OTHER_SHAPE])
        assert private not in everything


@pytest.mark.parametrize(
    "reply",
    [
        payloads.POSITIONS_TWO_LISTS,
        payloads.POSITIONS_PAIRS,
        payloads.POSITIONS_FEWER,
        payloads.POSITIONS_OTHER_SHAPE,
    ],
)
def test_the_repr_of_the_answer_holds_no_coordinate(reply: Any) -> None:
    answer = ActivityPositions.from_reply(reply)

    assert COORDINATE in json.dumps(reply)
    assert COORDINATE not in repr(answer)
    assert COORDINATE not in str(answer)


def test_only_the_probe_asks_for_positions() -> None:
    """Until a later step widens it on purpose, only the client, the model of its answer and
    the probe name the stream of positions: the sync asks for none, and the one route that
    does (`app/api/route.py`) goes through the client's own call."""
    naming = {
        path.relative_to(APP_DIR).as_posix()
        for path in APP_DIR.rglob("*.py")
        if "latlng" in path.read_text()
    }
    assert naming == {"ingestion/intervals.py", "ingestion/schemas.py", "ingestion/check.py"}


def test_only_the_probe_and_the_route_ask_the_client_for_positions() -> None:
    """One route, whose answer is a shape and which keeps nothing (`app/api/route.py`). A file
    that names the call at all counts, whatever it does with it; the client's is where it is
    written."""
    naming = {
        path.relative_to(APP_DIR).as_posix()
        for path in APP_DIR.rglob("*.py")
        if "get_activity_positions" in path.read_text()
    }
    assert naming - {"ingestion/intervals.py"} == {"ingestion/check.py", "api/route.py"}


# --- the command line -------------------------------------------------------------------------


def _settings() -> Any:
    return make_settings(intervals_api_key="test-intervals-key-not-real")


@pytest.fixture
def called(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Which of the three was run; none asks anything."""
    names: list[str] = []
    for name in ("run_check", "run_laps", "run_positions"):
        monkeypatch.setattr(check, name, lambda *_, _name=name, **__: names.append(_name))
    return names


def test_the_flag_runs_the_probe(called: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check, "get_settings", _settings)

    assert check.main(["--positions"]) == 0
    assert called == ["run_positions"]


def test_the_two_probes_are_not_run_together(
    called: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stop:
        check.main(["--laps", "--positions"])

    assert stop.value.code == 2
    assert "not allowed with" in capsys.readouterr().err
    assert called == []


def test_a_failed_probe_says_the_errors_kind_and_status_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(*_: Any, **__: Any) -> None:
        raise IntervalsRequestError(check.ACTIVITIES_PATH, 422)

    monkeypatch.setattr(check, "run_positions", refuse)
    monkeypatch.setattr(check, "get_settings", _settings)

    assert check.main(["--positions"]) == 1
    assert capsys.readouterr().err == (
        "Intervals.icu positions probe failed: IntervalsRequestError HTTP 422\n"
    )


# --- --env-file ---------------------------------------------------------------------------------


@pytest.fixture
def no_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """No key in the environment, and none of the application's settings may be read."""

    def refuse() -> None:
        pytest.fail("with --env-file the application's settings must not be read")

    monkeypatch.delenv("INTERVALS_API_KEY", raising=False)
    monkeypatch.setattr(check, "get_settings", refuse)


@pytest.mark.parametrize(
    ("flags", "ran"),
    [([], "run_check"), (["--laps"], "run_laps"), (["--positions"], "run_positions")],
)
def test_the_key_is_read_from_the_file_named(
    flags: list[str],
    ran: str,
    called: list[str],
    client: IntervalsClient,
    no_settings: None,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    named = tmp_path / "keys"
    named.write_text(f"DATABASE_URL=not-a-url\nINTERVALS_API_KEY={KEY}\n")
    keys: list[str] = []

    def connect(api_key: str) -> IntervalsClient:
        keys.append(api_key)
        return client

    assert check.main([*flags, "--env-file", str(named)], connect=connect) == 0
    assert (keys, called) == ([KEY], [ran])
    assert KEY not in "".join(capsys.readouterr())


@pytest.mark.parametrize(
    ("text", "said"),
    [(None, probe.NO_ENV_FILE), ("DATABASE_URL=not-a-url\n", probe.NO_KEY)],
)
def test_without_a_key_in_the_file_no_client_is_built(
    text: str | None,
    said: str,
    called: list[str],
    no_settings: None,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    named = tmp_path / "keys"
    if text is not None:
        named.write_text(text)
    keys: list[str] = []

    def connect(api_key: str) -> IntervalsClient:
        keys.append(api_key)
        pytest.fail("no client may be built without a key")

    assert check.main(["--positions", "--env-file", str(named)], connect=connect) == 2
    assert capsys.readouterr().out == f"{said}\n"
    assert (keys, called) == ([], [])


def test_no_test_can_build_a_real_client_through_it(no_settings: None, tmp_path: Path) -> None:
    named = tmp_path / "keys"
    named.write_text(f"INTERVALS_API_KEY={KEY}\n")

    with pytest.raises(pytest.fail.Exception, match="real Intervals"):
        check.main(["--env-file", str(named)])
