"""The planned work on an activity's recording: `work` of `GET /activities/{id}/recording`
(spec 4.1 and 13.1), from `app.api.matched.recording_work`.

Every session and recording is made up, stored as `test_measured_session.py` stores them:
one session on a Tuesday and the activity of its sport that carried it out, sampled once a
second unless the test says otherwise. Each expected number is worked out by hand from the
rules of `app.adaptation.repeats`.
"""

import uuid
from collections.abc import Mapping, Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.adaptation.measured import measure
from app.db.models import Activity, ActivityFlag, Athlete
from app.planner.model import Item
from tests.accounts import TwoAccounts
from tests.api import test_measured_session
from tests.api.made_up_plans import edited, lthr_step, repeat
from tests.api.test_activities import NOT_FOUND
from tests.api.test_matched import NOW, one_step
from tests.api.test_measured_session import (
    GRADE_ADJUSTED,
    RECORDED,
    THREE_BY_TWENTY,
    UNDER_A_CEILING,
    UPHILL,
    ceiling_ridden,
    done_of,
    easy,
    every_statement,
    pace_work,
    stored,
    three_by_twenty_ridden,
    work,
)
from tests.chat.tools.world import every_row

pytestmark = pytest.mark.db

api = test_measured_session.api
athlete = test_measured_session.athlete

HEART = [150.0] * 10
RIDDEN = {"power": three_by_twenty_ridden()}


def path_of(engine: Engine, athlete_id: uuid.UUID) -> str:
    """The recording of the athlete's one activity."""
    with Session(engine) as session:
        found = session.scalars(select(Activity.id).where(Activity.athlete_id == athlete_id)).one()
    return f"/api/v1/activities/{found}/recording"


def recording_of(
    api: TestClient, engine: Engine, athlete: Athlete, language: str = "en"
) -> dict[str, Any]:
    answer = api.get(path_of(engine, athlete.id), headers={"Accept-Language": language})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def work_of(
    api: TestClient, engine: Engine, athlete: Athlete, language: str = "en"
) -> dict[str, Any]:
    """The work on a recording that is drawn and has some."""
    body = recording_of(api, engine, athlete, language)
    assert body["state"] == "drawn"
    found: dict[str, Any] = body["work"]
    assert found is not None
    return found


def changed(engine: Engine, **values: Any) -> None:
    """The one activity stored, with other values."""
    with Session(engine) as session, session.begin():
        activity = session.scalars(select(Activity)).one()
        for name, value in values.items():
            setattr(activity, name, value)


def flag(engine: Engine, *flags: tuple[str, float, float]) -> None:
    with Session(engine) as session, session.begin():
        activity_id = session.scalars(select(Activity.id)).one()
        for kind, start, end in flags:
            session.add(
                ActivityFlag(
                    activity_id=activity_id, kind=kind, start_seconds=start, end_seconds=end
                )
            )


def clock(found: dict[str, Any]) -> list[tuple[int | None, int | None]]:
    return [(one["starts_at"], one["ends_at"]) for one in found["repeats"]]


# --- the rows -------------------------------------------------------------------------------------


def test_four_by_eight_minutes_by_power(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """A warm-up of 60 s, then 4 x (480 s, 120 s easy): the work starts at 60, 660, 1260 and
    1860. Each repeat is ridden at one power against 200 to 220 W, its last 30 s at one
    heart rate: 155 - 150 = 5, 158 - 150 = 8 and 163 - 150 = 13 above the first."""
    ridden = ((210.0, 150.0), (215.0, 155.0), (230.0, 158.0), (190.0, 163.0))
    power, heart = [100.0] * 60, [110.0] * 60
    for watts, beats in ridden:
        power += [watts] * 480 + [100.0] * 120
        heart += [130.0] * 450 + [beats] * 30 + [120.0] * 120
    session_id = stored(
        engine,
        athlete,
        easy("warmup", 60),
        repeat(4, work(480), easy("recovery", 120)),
        channels={"power": power, "heart_rate": heart},
    )

    found = work_of(api, engine, athlete)

    planned = {"block": 1, "of": 4, "seconds": 480, "low": 200, "high": 220, "found": True}
    assert found == {
        "session_id": str(session_id),
        "channel": "power",
        "unmeasured": None,
        "pace_read": None,
        "repeats": [
            {
                **planned,
                "number": number,
                "starts_at": starts_at,
                "ends_at": starts_at + 480,
                "held": held,
                "verdict": verdict,
                "hr_end": hr_end,
                "hr_rise": hr_rise,
                "flagged": False,
            }
            for number, starts_at, held, verdict, hr_end, hr_rise in (
                (1, 60, 210, "in", 150, None),
                (2, 660, 215, "in", 155, 5),
                (3, 1260, 230, "above", 158, 8),
                (4, 1860, 190, "below", 163, 13),
            )
        ],
        "hr_end_seconds": 30,
        "hr_rise_min_seconds": 240,
    }


def test_a_repeat_across_a_pause_is_longer_on_the_clock(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    """2 s easy, then 6 s of work with a stop of 36 s after its third second: from 2 to
    42 + 1. A gap flagged over the stop, on the same clock, lies inside it."""
    stored(
        engine,
        athlete,
        easy("warmup", 2),
        work(6),
        channels={
            "power": [100.0] * 2 + [210.0] * 6,
            "time": [0.0, 1.0, 2.0, 3.0, 4.0, 40.0, 41.0, 42.0],
        },
    )
    flag(engine, ("gap", 4.0, 40.0))

    body = recording_of(api, engine, athlete)

    (row,) = body["work"]["repeats"]
    assert (row["seconds"], row["starts_at"], row["ends_at"]) == (6, 2, 43)
    # No block: a work step outside a repeat.
    assert (row["block"], row["number"], row["of"]) == (None, None, None)
    # The clock the points and the flags are on.
    assert (body["point_seconds"], body["seconds"][-1]) == (1, 42)
    (gap,) = body["flags"]
    assert row["starts_at"] <= gap["start_seconds"] < gap["end_seconds"] < row["ends_at"]
    assert row["flagged"] is True


@pytest.mark.parametrize("cut", [71, 50], ids=["whole", "cut short"])
def test_the_recording_and_the_sessions_page_agree(
    api: TestClient, engine: Engine, athlete: Athlete, cut: int
) -> None:
    power = three_by_twenty_ridden()[:cut]
    session_id = stored(engine, athlete, *THREE_BY_TWENTY, channels={"power": power})

    found = work_of(api, engine, athlete)

    page = done_of(api, session_id)["work"]
    rows = found["repeats"]
    assert found["channel"] == page["channel"]
    assert sum(one["seconds"] for one in rows) == page["seconds"]
    assert sum(one["seconds"] for one in rows if one["found"]) == page["found"]
    # One sample a second from 0: a second's moment is its place on the recording.
    seconds = [float(one) for one in range(cut)]
    starts = measure(THREE_BY_TWENTY, time=seconds, effort=power).starts
    assert tuple(one["starts_at"] for one in rows) == starts


def test_a_step_with_no_room_is_not_found(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    """3 x 4 s on 10 s of recording: the third is left out."""
    stored(
        engine,
        athlete,
        repeat(3, work(4)),
        channels={"power": [210.0] * 4 + [100.0] * 2 + [210.0] * 4},
    )

    rows = work_of(api, engine, athlete)["repeats"]

    assert [one["found"] for one in rows] == [True, True, False]
    assert rows[2] == {
        "block": 1,
        "number": 3,
        "of": 3,
        "seconds": 4,
        "low": 200,
        "high": 220,
        "found": False,
        "starts_at": None,
        "ends_at": None,
        "held": None,
        "verdict": None,
        "hr_end": None,
        "hr_rise": None,
        "flagged": False,
    }


@pytest.mark.parametrize(
    ("indoor", "read", "held", "verdict"),
    [
        # 2.85 m/s up a 2% slope: 315 s/km on the flat (`UPHILL`), 351 as recorded.
        pytest.param(False, GRADE_ADJUSTED, 315, "in", id="graded"),
        pytest.param(True, RECORDED, 351, "below", id="indoors"),
    ],
)
def test_a_key_run_says_by_which_pace_it_was_read(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    indoor: bool,
    read: dict[str, str],
    held: int,
    verdict: str,
) -> None:
    stored(
        engine,
        athlete,
        pace_work(100),
        sport="run",
        channels=UPHILL,
        measured_power=None,
        indoor=indoor,
    )

    found = work_of(api, engine, athlete)

    assert (found["channel"], found["pace_read"]) == ("pace", read)
    (row,) = found["repeats"]
    assert (row["low"], row["high"], row["held"], row["verdict"]) == (300, 338, held, verdict)


def test_work_by_heart_rate(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """The window at 3 holds 6 s at 155 and 4 at 165: 1,590 / 10 = 159."""
    stored(
        engine,
        athlete,
        lthr_step("work", 10, (0.9375, 1.0), (150, 160)),
        channels={"heart_rate": [120.0] * 3 + [155.0] * 6 + [165.0] * 4},
        measured_power=None,
    )

    found = work_of(api, engine, athlete)

    assert (found["channel"], found["pace_read"]) == ("heart_rate", None)
    (row,) = found["repeats"]
    assert (row["held"], row["verdict"], row["hr_end"]) == (159, "in", 159)
    assert clock(found) == [(3, 13)]


# --- the flags ------------------------------------------------------------------------------------


def test_only_the_repeat_a_flag_touches_is_flagged(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    """The repeats are at 2 to 22, 25 to 45 and 48 to 68. A spike in the second; a gap from
    22 to 24, beside the first and the second, touches neither."""
    stored(engine, athlete, *THREE_BY_TWENTY, channels=RIDDEN)
    flag(engine, ("power_spike", 30.0, 31.0), ("gap", 22.0, 24.0))

    found = work_of(api, engine, athlete)

    assert clock(found) == [(2, 22), (25, 45), (48, 68)]
    assert [one["flagged"] for one in found["repeats"]] == [False, True, False]


# --- not measured ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("steps", "values", "case", "sentence"),
    [
        pytest.param(
            (one_step("swim", 4),),
            {"sport": "swim", "measured_power": None, "channels": {"heart_rate": HEART}},
            "swim",
            "A swim's recording gives no pace by the second.",
            id="a swim",
        ),
        pytest.param(
            (work(4), lthr_step("work", 4, (0.9375, 1.0), (150, 160))),
            {"channels": {"power": [210.0] * 10, "heart_rate": HEART}},
            "two_anchors",
            "Work with two kinds of target is not measured.",
            id="two kinds of target",
        ),
        pytest.param(
            (work(4),),
            {
                "measured_power": False,
                "channels": {"power": [210.0] * 10, "heart_rate": HEART},
            },
            "no_power",
            "The activity has no measured power.",
            id="power not measured",
        ),
        pytest.param(
            (pace_work(4),),
            {"sport": "run", "measured_power": None, "channels": {"heart_rate": HEART}},
            "no_speed",
            "The activity has no speed recorded.",
            id="no speed",
        ),
        pytest.param(
            (lthr_step("work", 4, (0.9375, 1.0), (150, 160)),),
            {"channels": {"power": [210.0] * 10}},
            "no_heart_rate",
            "The activity has no heart rate recorded.",
            id="no heart rate",
        ),
    ],
)
def test_why_the_work_is_not_measured(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    steps: tuple[Item, ...],
    values: dict[str, Any],
    case: str,
    sentence: str,
) -> None:
    session_id = stored(engine, athlete, *steps, **values)

    found = work_of(api, engine, athlete)

    assert found == {
        "session_id": str(session_id),
        "channel": None,
        "unmeasured": {"case": case, "sentence": sentence},
        "pace_read": None,
        "repeats": [],
        "hr_end_seconds": 30,
        "hr_rise_min_seconds": 240,
    }
    assert done_of(api, session_id)["work_unmeasured"] == found["unmeasured"]


def test_its_sentences_are_in_the_language_asked_for(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    stored(engine, athlete, work(4), measured_power=False, channels={"heart_rate": HEART})

    in_english = work_of(api, engine, athlete)["unmeasured"]
    in_portuguese = work_of(api, engine, athlete, "pt-BR")["unmeasured"]

    assert in_portuguese["case"] == in_english["case"]
    assert in_portuguese["sentence"] != in_english["sentence"]


# --- a channel of another length ------------------------------------------------------------------


@pytest.mark.parametrize("wrong", [[150.0], [150.0] * 100])
def test_a_heart_rate_of_another_length_is_none(
    api: TestClient, engine: Engine, athlete: Athlete, wrong: list[float]
) -> None:
    """The work has a ceiling, for which the heart rate would be read too."""
    stored(
        engine,
        athlete,
        *UNDER_A_CEILING,
        channels={"power": ceiling_ridden(0)["power"], "heart_rate": wrong},
    )

    rows = work_of(api, engine, athlete)["repeats"]

    assert [(one["held"], one["hr_end"]) for one in rows] == [(210, None)] * 2


def test_an_effort_of_another_length_is_not_measured(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    stored(engine, athlete, work(4), channels={"heart_rate": HEART, "power": [210.0] * 9})

    assert work_of(api, engine, athlete)["unmeasured"]["case"] == "no_power"


def test_an_altitude_of_another_length_grades_nothing(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    channels: Mapping[str, Sequence[float]] = {**UPHILL, "altitude": UPHILL["altitude"][:-1]}
    stored(engine, athlete, pace_work(100), sport="run", channels=channels, measured_power=None)

    assert work_of(api, engine, athlete)["pace_read"] == RECORDED


# --- no work to say -------------------------------------------------------------------------------


def test_a_session_that_is_not_key_has_none(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    session_id = stored(engine, athlete, *THREE_BY_TWENTY, key=False, channels=RIDDEN)
    assert done_of(api, session_id) is not None

    body = recording_of(api, engine, athlete)

    assert (body["state"], body["work"]) == ("drawn", None)


def test_a_key_session_with_no_work_step_has_none(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    session_id = stored(engine, athlete, easy("warmup", 20), channels=RIDDEN)
    assert done_of(api, session_id) is not None

    body = recording_of(api, engine, athlete)

    assert (body["state"], body["work"]) == ("drawn", None)


def test_an_unplanned_activity_has_none(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    session_id = stored(engine, athlete, *THREE_BY_TWENTY, channels=RIDDEN)
    edited(engine, session_id, status="skipped")

    body = recording_of(api, engine, athlete)

    assert (body["state"], body["work"]) == ("drawn", None)


def test_a_copy_set_aside_has_none(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    stored(engine, athlete, *THREE_BY_TWENTY, channels=RIDDEN)
    changed(engine, is_canonical=False)

    body = recording_of(api, engine, athlete)

    assert (body["state"], body["work"]) == ("drawn", None)


@pytest.mark.parametrize(
    ("state", "values", "channels"),
    [
        ("not_fetched", {"streams_fetched_at": None}, RIDDEN),
        ("refused", {"streams_error": "a made-up refusal"}, RIDDEN),
        ("none", {}, {}),
    ],
)
def test_a_recording_that_is_not_drawn_has_none(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    state: str,
    values: dict[str, Any],
    channels: dict[str, list[float]],
) -> None:
    stored(engine, athlete, *THREE_BY_TWENTY, channels=channels)
    changed(engine, **values)

    body = recording_of(api, engine, athlete)

    assert (body["state"], body["work"]) == (state, None)


# --- whose, and what is read ----------------------------------------------------------------------


def test_each_account_has_the_work_of_its_own_session(two: TwoAccounts) -> None:
    """The same ride on the same day in both accounts, the second's own session skipped: it
    is unplanned there, and never the owner's session's."""
    two.app.state.clock = lambda: NOW
    ids = {}
    for athlete_id in (two.owner_id, two.second_id):
        with Session(two.engine, expire_on_commit=False) as session:
            whose = session.get_one(Athlete, athlete_id)
        ids[athlete_id] = stored(two.engine, whose, *THREE_BY_TWENTY, channels=RIDDEN)
    owners = path_of(two.engine, two.owner_id)
    seconds = path_of(two.engine, two.second_id)

    assert two.owner.get(owners).json()["work"]["session_id"] == str(ids[two.owner_id])
    assert two.second.get(seconds).json()["work"]["session_id"] == str(ids[two.second_id])
    edited(two.engine, ids[two.second_id], status="skipped")
    alone = two.second.get(seconds).json()
    assert (alone["state"], alone["work"]) == ("drawn", None)

    for client, path in ((two.second, owners), (two.owner, seconds)):
        read = client.get(path)
        assert (read.status_code, read.json()) == (404, NOT_FOUND)


def test_the_channels_are_read_once(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """Of the statements, the matching's three and the paired session's row are the work's:
    the plans, their sessions, the activities, then the session."""
    session_id = stored(engine, athlete, *THREE_BY_TWENTY, channels=RIDDEN)
    recording_of(api, engine, athlete)
    path = path_of(engine, athlete.id)

    with every_statement() as reading:
        assert api.get(path).json()["work"] is not None
    with Session(engine) as session, session.begin():
        activity = session.scalars(select(Activity)).one()
        activity.streams_fetched_at = None
    with every_statement() as page:
        assert done_of(api, session_id)["work_unmeasured"]["case"] == "not_fetched"

    assert len([one for one in reading if "FROM activity_stream" in one]) == 1
    # Whose the session is takes four; then the activity, its channels and its flags.
    assert len(reading) == 4 + 3 + 3 + 1
    assert all(one.startswith("SELECT ") for one in reading)
    # A page that measures nothing reads no channel.
    assert not [one for one in page if "FROM activity_stream" in one]


def test_a_planned_sessions_page_reads_as_many_statements_as_before(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    """Counted on the commit before the recording had its work."""
    session_id = stored(engine, athlete, *UNDER_A_CEILING, channels=ceiling_ridden(3))
    done_of(api, session_id)

    with every_statement() as reading:
        done_of(api, session_id)

    assert len(reading) == 16


def test_the_read_writes_nothing(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    stored(engine, athlete, *THREE_BY_TWENTY, channels=RIDDEN)
    # The first request brings the account in, whatever it asks.
    recording_of(api, engine, athlete)
    before = every_row(engine)
    assert before["activity_stream"]
    assert before["planned_session"]

    work_of(api, engine, athlete)

    assert every_row(engine) == before
