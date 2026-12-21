"""What an event says for one leg of a race day (`app/publishing/race.py`; spec 10.6, 14.3).

Every leg, name, id and number here is made up. The expected texts are written out by
hand from the module's rules and spec 14.3, never taken from the code: a pace in seconds
as `m:ss`, a time in `h`, `m`, `s`, a share as whole percentages.
"""

import uuid
from datetime import date, datetime

import pytest

from app.ingestion.schemas import EventToSend
from app.planner.model import Snapshot
from app.planner.race import RaceCeiling, RaceLeg, RaceTarget, race_day
from app.publishing import race
from app.publishing.events import sent_hash
from app.publishing.race import (
    NO_PACE,
    NO_RANGE,
    NO_THRESHOLD,
    CannotSend,
    kilometres_text,
    leg_event,
    leg_external_id,
    race_day_events,
)

GOAL_ID = uuid.UUID("01900000-0000-7000-8000-0000000000b2")
EVENT = "Made-up Bay Half"
DAY = date(2027, 6, 13)


def a_leg(
    sport: str,
    *,
    target: RaceTarget | None,
    metres: int | None = None,
    seconds: int | None = None,
    ceiling: RaceCeiling | None = None,
    times: tuple[int, int] | None = None,
    row: str | None = "half",
) -> RaceLeg:
    return RaceLeg(
        sport=sport,  # type: ignore[arg-type]
        row=None if target is None else row,
        metres=metres,
        seconds=seconds,
        target=target,
        hr_ceiling=ceiling,
        times=times,
        missing=(),
        sentences=(),
    )


SWIM = a_leg(
    "swim",
    metres=1900,
    target=RaceTarget("css", (2, 6), (102, 106)),
    # 19 x 102 s and 19 x 106 s.
    times=(1938, 2014),
)
RIDE = a_leg(
    "bike",
    metres=90_000,
    target=RaceTarget("lthr", (0.81, 0.88), (130, 141), (0.77, 0.83), (193, 208)),
)
RUN = a_leg(
    "run",
    metres=21_097,
    target=RaceTarget("threshold_pace", (0.86, 0.91), (297, 314)),
    ceiling=RaceCeiling(0.92, 156),
    times=(6266, 6624),
)


def sent(leg: RaceLeg, place: int = 1, discipline: str = "triathlon") -> EventToSend:
    event = leg_event(GOAL_ID, EVENT, DAY, place, leg, discipline=discipline)
    assert isinstance(event, EventToSend)
    return event


# --- each sport ------------------------------------------------------------------------------


def test_a_swim_is_its_metres_and_its_pace_per_100_m_then_its_time() -> None:
    event = sent(SWIM, 1)

    assert event.description == (
        # 1938 s is 32 min 18 s; 2014 s is 33 min 34 s.
        "- 1900mtr 1:42/100m-1:46/100m Pace\n\nTime at this range: 32m18s to 33m34s"
    )
    # A triathlon's swim is in open water (the athlete, 2026-12-21; R404).
    assert event.type == "OpenWaterSwim"
    assert event.indoor is False
    assert sent(SWIM, 1, "swimming").type == "Swim"
    assert event.name == "Made-up Bay Half · Swim"
    assert event.category == "WORKOUT"
    assert event.start_date_local == datetime(2027, 6, 13, 7, 0)
    assert event.external_id == str(uuid.uuid5(race.NAMESPACE, f"{GOAL_ID}/leg-1"))
    assert event.uid is None


def test_a_triathlons_ride_is_its_distance_and_its_share_of_lthr_with_the_power_beside() -> None:
    event = sent(RIDE, 2)

    assert event.description == "- 90km 81-88% LTHR\n\nPower equivalent: 193-208 W"
    assert event.type == "Ride"
    assert event.indoor is False
    assert event.name == "Made-up Bay Half · Ride"
    # A minute after the first leg.
    assert event.start_date_local == datetime(2027, 6, 13, 7, 1)


def test_a_run_is_its_kilometres_and_its_pace_then_its_ceiling_and_its_time() -> None:
    event = sent(RUN, 3)

    assert event.description == (
        # 297 s is 4:57, 314 s is 5:14; 6266 s is 1 h 44 min 26 s, 6624 s 1 h 50 min 24 s.
        "- 21.097km 4:57/km-5:14/km Pace\n\n"
        "Heart rate ceiling: 156 bpm\n"
        "Time at this range: 1h44m26s to 1h50m24s"
    )
    assert event.type == "Run"
    assert event.indoor is False
    assert event.name == "Made-up Bay Half · Run"
    assert event.start_date_local == datetime(2027, 6, 13, 7, 2)


def test_a_cycling_event_is_sent_by_its_duration_even_with_a_distance() -> None:
    leg = a_leg(
        "bike",
        metres=40_000,
        seconds=3_600,
        target=RaceTarget("lthr", (0.95, 1.05), (152, 168), (0.9, 1.04), (225, 260)),
        row="one_to_two_hours",
    )

    assert sent(leg).description == "- 1h 95-105% LTHR\n\nPower equivalent: 225-260 W"


def test_a_running_event_by_duration_alone_is_its_duration_with_no_time_line() -> None:
    leg = a_leg("run", seconds=3_600, target=RaceTarget("threshold_pace", (0.9, 0.97), (250, 270)))

    # 250 s is 4:10, 270 s 4:30.
    assert sent(leg).description == "- 1h 4:10/km-4:30/km Pace"


def test_a_running_event_by_distance_is_in_whole_kilometres() -> None:
    leg = a_leg(
        "run",
        metres=10_000,
        seconds=2_700,
        target=RaceTarget("threshold_pace", (0.94, 0.99), (273, 287)),
        times=(2730, 2870),
    )

    assert sent(leg).description == (
        "- 10km 4:33/km-4:47/km Pace\n\nTime at this range: 45m30s to 47m50s"
    )


def test_ends_that_agree_are_written_once() -> None:
    ride = a_leg(
        "bike",
        metres=20_000,
        target=RaceTarget("lthr", (0.9, 0.9), (144, 144), (0.8, 0.8), (200, 200)),
    )
    swim = a_leg("swim", metres=400, target=RaceTarget("css", (0, 0), (100, 100)), times=(400, 400))

    assert sent(ride).description == "- 20km 90% LTHR\n\nPower equivalent: 200 W"
    assert sent(swim).description == "- 400mtr 1:40/100m Pace\n\nTime at this range: 6m40s"


# --- what is missing -------------------------------------------------------------------------


def test_a_ride_without_an_ftp_is_sent_without_its_power_line() -> None:
    leg = a_leg(
        "bike",
        metres=90_000,
        target=RaceTarget("lthr", (0.81, 0.88), (130, 141), (0.77, 0.83), None),
    )

    assert sent(leg).description == "- 90km 81-88% LTHR"


def test_a_run_without_its_lthr_is_sent_without_its_ceiling_line() -> None:
    leg = a_leg(
        "run",
        metres=21_097,
        target=RaceTarget("threshold_pace", (0.86, 0.91), (297, 314)),
        ceiling=RaceCeiling(0.92, None),
        times=(6266, 6624),
    )

    assert sent(leg).description == (
        "- 21.097km 4:57/km-5:14/km Pace\n\nTime at this range: 1h44m26s to 1h50m24s"
    )


@pytest.mark.parametrize(
    ("sport", "anchor", "sentence"),
    [
        ("bike", "lthr", "The bike's LTHR is not set, so the ride's leg cannot be sent."),
        (
            "run",
            "threshold_pace",
            "The run's threshold pace is not set, so the run's leg cannot be sent.",
        ),
        ("swim", "css", "The CSS is not set, so the swim's leg cannot be sent."),
    ],
)
def test_a_leg_whose_own_threshold_is_missing_has_no_event(
    sport: str, anchor: str, sentence: str
) -> None:
    leg = a_leg(sport, metres=10_000, target=RaceTarget(anchor, (0.9, 1.0), None))  # type: ignore[arg-type]

    assert leg_event(GOAL_ID, EVENT, DAY, 1, leg, discipline="triathlon") == CannotSend(sentence)
    assert NO_THRESHOLD[anchor] == sentence  # type: ignore[index]


def test_a_leg_with_no_row_has_no_event() -> None:
    leg = a_leg("bike", metres=40_000, target=None)

    assert leg_event(GOAL_ID, EVENT, DAY, 1, leg, discipline="triathlon") == CannotSend(
        "This leg has no range to race at, so it cannot be sent."
    )
    assert NO_RANGE == "This leg has no range to race at, so it cannot be sent."


def test_a_pace_not_above_zero_has_no_event() -> None:
    leg = a_leg("swim", metres=400, target=RaceTarget("css", (-120, -100), (-20, 0)))

    assert leg_event(GOAL_ID, EVENT, DAY, 1, leg, discipline="triathlon") == CannotSend(NO_PACE)


# --- worked out from a made-up event ---------------------------------------------------------


class MadeUp:
    """An event as a stored goal holds one, made up."""

    def __init__(self, discipline: str, **fields: object) -> None:
        self.discipline = discipline
        self.format = fields.get("format")
        self.swim_m = fields.get("swim_m")
        self.bike_m = fields.get("bike_m")
        self.run_m = fields.get("run_m")
        self.distance_m = fields.get("distance_m")
        self.duration_s = fields.get("duration_s")


SNAPSHOT = Snapshot(ftp=250, lthr=160, threshold_pace=270, css=100, run_lthr=170)


def test_an_olympic_triathlons_three_legs_from_the_shipped_file() -> None:
    goal = MadeUp("triathlon", format="olympic", swim_m=1500, bike_m=40_000, run_m=10_000)

    events = race_day_events(GOAL_ID, EVENT, DAY, race_day(goal, SNAPSHOT))  # type: ignore[arg-type]

    # The olympic row: a swim at CSS + 0 to + 3, a ride at 0.91 to 0.98 of LTHR (0.90 to
    # 0.95 of FTP: 225 and 237.5, which goes up to 238), a run at 0.94 to 0.99 of
    # threshold speed (270 / 0.99 = 272.7 and 270 / 0.94 = 287.2), and no run ceiling.
    assert [event.description for event in events if isinstance(event, EventToSend)] == [
        "- 1500mtr 1:40/100m-1:43/100m Pace\n\nTime at this range: 25m to 25m45s",
        "- 40km 91-98% LTHR\n\nPower equivalent: 225-238 W",
        "- 10km 4:33/km-4:47/km Pace\n\nTime at this range: 45m30s to 47m50s",
    ]
    assert [event.type for event in events if isinstance(event, EventToSend)] == [
        "OpenWaterSwim",
        "Ride",
        "Run",
    ]


def test_a_cycling_event_with_only_a_distance_cannot_be_sent() -> None:
    goal = MadeUp("cycling", distance_m=100_000)

    events = race_day_events(GOAL_ID, EVENT, DAY, race_day(goal, SNAPSHOT))  # type: ignore[arg-type]

    assert events == (CannotSend(NO_RANGE),)


def test_a_swimming_event_with_only_a_duration_cannot_be_sent() -> None:
    goal = MadeUp("swimming", duration_s=3_600)

    events = race_day_events(GOAL_ID, EVENT, DAY, race_day(goal, SNAPSHOT))  # type: ignore[arg-type]

    assert events == (CannotSend(NO_RANGE),)


def test_a_running_event_without_a_threshold_pace_cannot_be_sent() -> None:
    goal = MadeUp("running", distance_m=10_000)
    snapshot = Snapshot(ftp=250, lthr=160, css=100, run_lthr=170)

    events = race_day_events(GOAL_ID, EVENT, DAY, race_day(goal, snapshot))  # type: ignore[arg-type]

    assert events == (CannotSend(NO_THRESHOLD["threshold_pace"]),)


# --- ids, distances and the hash -------------------------------------------------------------


def test_a_legs_external_id_is_fixed_by_the_goal_and_the_place() -> None:
    other = uuid.UUID("01900000-0000-7000-8000-0000000000c3")

    assert leg_external_id(GOAL_ID, 2) == str(uuid.uuid5(race.NAMESPACE, f"{GOAL_ID}/leg-2"))
    assert leg_external_id(GOAL_ID, 2) == leg_external_id(GOAL_ID, 2)
    assert len({leg_external_id(GOAL_ID, n) for n in (1, 2, 3)}) == 3
    assert leg_external_id(other, 1) != leg_external_id(GOAL_ID, 1)


@pytest.mark.parametrize(
    ("metres", "text"),
    [
        (10_000, "10km"),
        (40_500, "40.5km"),
        (21_097, "21.097km"),
        (42_195, "42.195km"),
        (1_050, "1.05km"),
        (500, "0.5km"),
    ],
)
def test_a_distance_in_kilometres(metres: int, text: str) -> None:
    assert kilometres_text(metres) == text


def test_the_hash_follows_what_is_sent() -> None:
    changed = a_leg(
        "bike",
        metres=90_000,
        target=RaceTarget("lthr", (0.81, 0.88), (131, 141), (0.77, 0.83), (193, 208)),
    )

    assert sent_hash(sent(RIDE, 2)) == sent_hash(sent(RIDE, 2))
    # The range is unchanged as a share: the text and so the hash are the same.
    assert sent_hash(sent(changed, 2)) == sent_hash(sent(RIDE, 2))
    other_power = a_leg(
        "bike",
        metres=90_000,
        target=RaceTarget("lthr", (0.81, 0.88), (130, 141), (0.77, 0.83), (195, 210)),
    )
    assert sent_hash(sent(other_power, 2)) != sent_hash(sent(RIDE, 2))
