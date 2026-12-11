"""What an event says for a planned session, and the hash of what is sent (spec 14.2).

Every session, title, id and number here is made up. The expected texts are
written out by hand from spec 14.3 and the expected JSON from the definition of
the hash, never taken from the code.
"""

import dataclasses
import hashlib
import uuid
from datetime import date, datetime, time

import pytest

from app.ingestion.schemas import EventToSend
from app.methodology.schema import ENVIRONMENTS, Environment, Sport
from app.planner.model import Item, PlannedSession, PlannedStep, Snapshot, Written
from app.publishing.events import TYPES, event_for, sent_hash
from tests.planner.plans import SNAPSHOT, lthr_step, repeat, step

SESSION_ID = uuid.UUID("01900000-0000-7000-8000-00000000000a")
TITLE = "Made-up endurance ride"
# A Wednesday.
DAY = date(2026, 11, 25)
START = time(18, 0)


def a_session(
    *items: Item,
    environment: Environment = "trainer",
    day: date = DAY,
    start: time = START,
) -> PlannedSession:
    return PlannedSession(
        day=day,
        start=start,
        sport="bike",
        environment=environment,
        template_id="made_up_endurance",
        level=None,
        key=False,
        reason="fill",
        category="low",
        steps=items,
        load=45.0,
        snapshot=SNAPSHOT,
    )


def on_the_trainer() -> PlannedSession:
    # A warm-up of 600 s at 0.56-0.75 of FTP, then an hour at the same.
    return a_session(
        step(600, kind="warmup", range=(0.56, 0.75)),
        step(3_600, range=(0.56, 0.75)),
    )


def outdoors() -> PlannedSession:
    # Two hours at 0.70-0.86 of LTHR.
    return a_session(lthr_step(7_200, range=(0.70, 0.86)), environment="outdoor")


def test_a_session_on_the_trainer_is_an_indoor_ride() -> None:
    event = event_for(SESSION_ID, TITLE, on_the_trainer())

    assert event == EventToSend(
        category="WORKOUT",
        # The day and the start together, with no zone: the athlete's own clock.
        start_date_local=datetime(2026, 11, 25, 18, 0),
        type="Ride",
        name=TITLE,
        # 600 s is 10m and 3,600 s is 1h; 0.56 and 0.75 are 56% and 75%.
        description="Warm-up\n- 10m 56-75%\n\n- 1h 56-75%",
        indoor=True,
        external_id="01900000-0000-7000-8000-00000000000a",
    )


def test_a_session_outdoors_is_a_ride_that_is_not_indoor() -> None:
    event = event_for(SESSION_ID, "Made-up long ride", outdoors())

    assert event is not None
    assert event.indoor is False
    assert event.type == "Ride"
    assert event.name == "Made-up long ride"
    # 7,200 s is 2h; 0.70 and 0.86 of LTHR.
    assert event.description == "- 2h 70-86% LTHR"


def test_an_event_has_no_uid() -> None:
    event = event_for(SESSION_ID, TITLE, on_the_trainer())

    assert event is not None
    assert event.uid is None
    assert "uid" not in event.to_payload()


def test_the_start_is_the_day_and_the_start_with_no_zone() -> None:
    event = event_for(SESSION_ID, TITLE, a_session(step(), day=date(2027, 1, 3), start=time(6, 5)))

    assert event is not None
    assert event.start_date_local == datetime(2027, 1, 3, 6, 5)
    assert event.start_date_local.tzinfo is None
    assert event.to_payload()["start_date_local"] == "2027-01-03T06:05:00"


@pytest.mark.parametrize(
    "items",
    [
        (step(600, kind="warmup"), lthr_step(3_600)),
        (repeat(3, step(60), lthr_step(60)),),
    ],
    ids=["side by side", "inside a repeat"],
)
def test_a_session_of_two_target_kinds_has_no_event(items: tuple[Item, ...]) -> None:
    # It has no workout text (spec 14.3), so nothing is sent for it.
    assert event_for(SESSION_ID, TITLE, a_session(*items)) is None


# --- the hash of what is sent -------------------------------------------------------------

# The payload of `on_the_trainer()` under SESSION_ID and TITLE, written by hand: keys in
# sorted order, no space after a comma or a colon, the text's newlines escaped as JSON
# writes them, and no uid.
HAND_WRITTEN = (
    '{"category":"WORKOUT",'
    '"description":"Warm-up\\n- 10m 56-75%\\n\\n- 1h 56-75%",'
    '"external_id":"01900000-0000-7000-8000-00000000000a",'
    '"indoor":true,'
    '"name":"Made-up endurance ride",'
    '"start_date_local":"2026-11-25T18:00:00",'
    '"type":"Ride"}'
)


def test_the_hash_is_the_sha256_of_the_payload_as_sorted_compact_json() -> None:
    event = event_for(SESSION_ID, TITLE, on_the_trainer())

    assert event is not None
    assert sent_hash(event) == hashlib.sha256(HAND_WRITTEN.encode("utf-8")).hexdigest()


def test_a_title_outside_ascii_is_hashed_as_utf8() -> None:
    event = event_for(SESSION_ID, "Made-up ride, café stop", on_the_trainer())

    assert event is not None
    written = HAND_WRITTEN.replace("Made-up endurance ride", "Made-up ride, café stop")
    assert sent_hash(event) == hashlib.sha256(written.encode("utf-8")).hexdigest()


def test_the_hash_is_64_lowercase_hex_characters() -> None:
    event = event_for(SESSION_ID, TITLE, on_the_trainer())

    assert event is not None
    digest = sent_hash(event)
    assert len(digest) == 64
    assert set(digest) <= set("0123456789abcdef")


def test_two_equal_events_have_one_hash() -> None:
    first = event_for(SESSION_ID, TITLE, on_the_trainer())
    second = event_for(SESSION_ID, TITLE, on_the_trainer())

    assert first is not None
    assert second is not None
    assert sent_hash(first) == sent_hash(second)


def test_any_field_that_changes_changes_the_hash() -> None:
    base = on_the_trainer()
    event = event_for(SESSION_ID, TITLE, base)
    assert event is not None
    others = {
        "start": event_for(SESSION_ID, TITLE, dataclasses.replace(base, start=time(18, 1))),
        "day": event_for(SESSION_ID, TITLE, dataclasses.replace(base, day=date(2026, 11, 26))),
        "title": event_for(SESSION_ID, "Another made-up ride", base),
        "text": event_for(
            SESSION_ID,
            TITLE,
            dataclasses.replace(base, steps=(step(600, kind="warmup", range=(0.56, 0.75)),)),
        ),
        "indoor": event_for(SESSION_ID, TITLE, dataclasses.replace(base, environment="outdoor")),
        "id": event_for(uuid.UUID("01900000-0000-7000-8000-00000000000b"), TITLE, base),
    }

    hashes = {name: sent_hash(other) for name, other in others.items() if other is not None}
    assert hashes.keys() == others.keys()
    assert sent_hash(event) not in hashes.values()
    # Each change gives a hash of its own.
    assert len(set(hashes.values())) == len(hashes)


# The hashes of the two made-up rides above under SESSION_ID and TITLE, computed by the code
# of step 14 of stage 2 before step 6 of stage 3 gave a run and a swim a text and an event.
# A ride's event must stay byte for byte what it was: a hash that moved would make the next
# publish send every published session again.
ON_THE_TRAINER_HASH = "73801f30c59f8e33666d68d9a7c92520dd463950781e5a01060ccfc8e302f07c"
OUTDOORS_HASH = "fa738ad0fb1f0e6e40e87192fb0c4024e08a940e07e48a1b213777a08f054f54"


def test_a_rides_event_has_the_hash_it_had_before_a_run_and_a_swim() -> None:
    trainer = event_for(SESSION_ID, TITLE, on_the_trainer())
    outdoor = event_for(SESSION_ID, TITLE, outdoors())

    assert trainer is not None
    assert outdoor is not None
    assert sent_hash(trainer) == ON_THE_TRAINER_HASH
    assert sent_hash(outdoor) == OUTDOORS_HASH


# --- a run and a swim (a ruling of step 6 of stage 3, to verify: spec 14.5, R4) -------------

# A threshold pace of 270 s/km and a CSS of 100 s/100 m, made up, with the bike's too.
EVERY = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=100.0)

# Made up: an hour at 0.80-0.88 of threshold speed, 270 / 0.88 = 306.8 -> 307 = 5:07 and
# 270 / 0.80 = 337.5 -> 338 = 5:38 s/km.
RUN_STEP = PlannedStep(
    kind="work",
    seconds=3_600,
    anchor="threshold_pace",
    range=(0.80, 0.88),
    power_equivalent=None,
    resolved=(307, 338),
)
# Made up: 400 m at CSS + 4 to + 8, 104 = 1:44 and 108 = 1:48 s/100 m, taking 424 s.
SWIM_STEP = PlannedStep(
    kind="work",
    seconds=424,
    anchor="css",
    range=(4.0, 8.0),
    power_equivalent=None,
    resolved=(104, 108),
    metres=400,
)
RUN_TEXT = "- 1h 5:07/km-5:38/km Pace"
SWIM_TEXT = "- 400mtr 1:44/100m-1:48/100m Pace"


def of_sport(sport: Sport, environment: Environment, *items: Item) -> PlannedSession:
    return dataclasses.replace(
        a_session(step(600)), sport=sport, environment=environment, steps=items, snapshot=EVERY
    )


@pytest.mark.parametrize(
    ("planned", "kind", "indoor"),
    [
        (on_the_trainer(), "Ride", True),
        (outdoors(), "Ride", False),
        (of_sport("run", "outdoor", RUN_STEP), "Run", False),
        (of_sport("run", "treadmill", RUN_STEP), "Run", True),
        (of_sport("swim", "pool", SWIM_STEP), "Swim", False),
        (of_sport("swim", "open_water", SWIM_STEP), "OpenWaterSwim", False),
    ],
    ids=[
        "ride on the trainer",
        "ride outdoors",
        "run outdoors",
        "run on the treadmill",
        "swim in the pool",
        "swim in open water",
    ],
)
def test_the_type_and_indoor_by_sport_and_environment(
    planned: PlannedSession, kind: str, indoor: bool
) -> None:
    event = event_for(SESSION_ID, TITLE, planned)

    assert event is not None
    assert event.type == kind
    assert event.indoor is indoor


def test_every_sport_and_environment_has_its_type() -> None:
    assert set(TYPES) == {
        (sport, environment)
        for sport, environments in ENVIRONMENTS.items()
        for environment in environments
    }


def test_a_runs_event_carries_its_text() -> None:
    event = event_for(SESSION_ID, "Made-up easy run", of_sport("run", "outdoor", RUN_STEP))

    assert event == EventToSend(
        category="WORKOUT",
        start_date_local=datetime(2026, 11, 25, 18, 0),
        type="Run",
        name="Made-up easy run",
        description=RUN_TEXT,
        indoor=False,
        external_id="01900000-0000-7000-8000-00000000000a",
    )


def test_a_swims_event_carries_its_text() -> None:
    event = event_for(SESSION_ID, "Made-up swim", of_sport("swim", "pool", SWIM_STEP))

    assert event is not None
    assert (event.type, event.indoor, event.description) == ("Swim", False, SWIM_TEXT)


def test_a_swim_with_a_pace_not_above_zero_has_no_event() -> None:
    # Made up: CSS - 104 to - 94 against a CSS of 100, -4 to 6 s/100 m.
    too_fast = dataclasses.replace(SWIM_STEP, range=(-104.0, -94.0), resolved=(-4, 6), metres=None)

    assert event_for(SESSION_ID, TITLE, of_sport("swim", "pool", SWIM_STEP, too_fast)) is None


def test_a_session_the_coach_wrote_is_published_from_its_steps_and_title() -> None:
    # Step C4 of the coach: the workout text needs no template, and the event's name
    # is the title as stored, the coach's own.
    written = dataclasses.replace(
        on_the_trainer(),
        template_id=None,
        written=Written(title="Coach's steady hour", purpose="Steady riding."),
    )

    event = event_for(SESSION_ID, "Coach's steady hour", written)

    assert event is not None
    assert event.name == "Coach's steady hour"
    assert event.description == "Warm-up\n- 10m 56-75%\n\n- 1h 56-75%"
    assert event.indoor is True
