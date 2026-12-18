"""A race day worked out by hand (step B1 of stage 5), on made-up athletes.

The athlete is invented: an FTP of 250 W and a bike LTHR of 160 bpm, a threshold pace
of 4:30 per km (270 s/km), a CSS of 1:45 per 100 m (105 s) and a run LTHR of 168 bpm.
Every expected number below is worked out from the file's shares and the rounding of
`app.planner.targets.nearest_whole` (a half goes up).
"""

from dataclasses import dataclass

import pytest

from app.db.models import Goal
from app.methodology.race.numbers import load_race_day
from app.planner.model import Snapshot
from app.planner.race import (
    HEART_RATE_LAGS,
    MISSING,
    RIDE_NEEDS_A_DURATION,
    SWIM_NEEDS_A_DISTANCE,
    RaceCeiling,
    RaceDay,
    RaceEvent,
    RaceLeg,
    RaceRepeat,
    RaceStep,
    RaceTarget,
    race_day,
    shipped,
)

ATHLETE = Snapshot(ftp=250, lthr=160, threshold_pace=270, css=105, run_lthr=168)
MINUTE = 60


@dataclass(frozen=True)
class Event:
    """A made-up event, as a stored goal holds it."""

    discipline: str
    format: str | None = None
    swim_m: int | None = None
    bike_m: int | None = None
    run_m: int | None = None
    distance_m: int | None = None
    duration_s: int | None = None


def triathlon(name: str, swim_m: int, bike_m: int, run_m: int) -> Event:
    return Event("triathlon", name, swim_m, bike_m, run_m, swim_m + bike_m + run_m)


def running(distance_m: int | None = None, duration_s: int | None = None) -> Event:
    return Event("running", distance_m=distance_m, duration_s=duration_s)


def cycling(distance_m: int | None = None, duration_s: int | None = None) -> Event:
    return Event("cycling", distance_m=distance_m, duration_s=duration_s)


def swimming(distance_m: int | None = None, duration_s: int | None = None) -> Event:
    return Event("swimming", distance_m=distance_m, duration_s=duration_s)


def leg(day: RaceDay, sport: str) -> RaceLeg:
    (found,) = [one for one in day.legs if one.sport == sport]
    return found


def row(event: Event) -> str | None:
    (only,) = race_day(event, ATHLETE).legs
    return only.row


def test_a_stored_goal_is_a_race_event() -> None:
    goal: RaceEvent = Goal(discipline="running", distance_m=10_000)

    assert race_day(goal, ATHLETE).legs[0].row == "ten_k"


def test_the_shipped_file_is_read_once() -> None:
    assert shipped() is shipped()
    assert shipped().file == load_race_day().file


def test_a_sprint_triathlon() -> None:
    day = race_day(triathlon("sprint", 750, 20_000, 5_000), ATHLETE)

    assert day.discipline == "triathlon"
    assert [one.sport for one in day.legs] == ["swim", "bike", "run"]
    # Swim: 105 - 2 and 105 + 2 s per 100 m; 750 m at 103 and 107 s is 772.5 and 802.5 s.
    assert leg(day, "swim") == RaceLeg(
        sport="swim",
        row="sprint",
        metres=750,
        seconds=None,
        target=RaceTarget("css", (-2, 2), (103, 107)),
        hr_ceiling=None,
        times=(773, 803),
        missing=(),
        sentences=(),
    )
    # Bike: 160 x 0.93 = 148.8 and 160 bpm; 250 x 0.95 = 237.5 and 250 x 1.04 = 260 W.
    assert leg(day, "bike") == RaceLeg(
        sport="bike",
        row="sprint",
        metres=20_000,
        seconds=None,
        target=RaceTarget("lthr", (0.93, 1.00), (149, 160), (0.95, 1.04), (238, 260)),
        hr_ceiling=None,
        times=None,
        missing=(),
        sentences=(),
    )
    # Run: 270 / 1.02 = 264.7 and 270 / 0.97 = 278.4 s/km; 5 km at 265 and 278 s/km.
    # No ceiling: the proposal's 1.02 of the run's LTHR is at or above it (ruling 1).
    assert leg(day, "run") == RaceLeg(
        sport="run",
        row="sprint",
        metres=5_000,
        seconds=None,
        target=RaceTarget("threshold_pace", (0.97, 1.02), (265, 278)),
        hr_ceiling=None,
        times=(1_325, 1_390),
        missing=(),
        sentences=(),
    )
    easy_run = RaceTarget("threshold_pace", (0.78, 0.88), (307, 346))
    easy_swim = RaceTarget("css", (8, 14), (113, 119))
    run, swim = day.warmups
    assert (run.sport, run.seconds, run.items) == ("run", 600, (RaceStep("warmup", 600, easy_run),))
    # The pick-ups are at the swim leg's own range.
    assert (swim.sport, swim.seconds, swim.items) == (
        "swim",
        600,
        (
            RaceStep("warmup", 360, easy_swim),
            RaceRepeat(
                4,
                (
                    RaceStep("work", 15, RaceTarget("css", (-2, 2), (103, 107))),
                    RaceStep("recovery", 45, easy_swim),
                ),
            ),
        ),
    )


def test_an_olympic_triathlon() -> None:
    day = race_day(triathlon("olympic", 1_500, 40_000, 10_000), ATHLETE)

    # 105 + 0 and + 3; 1,500 m at 105 and 108 s per 100 m.
    assert leg(day, "swim").target == RaceTarget("css", (0, 3), (105, 108))
    assert leg(day, "swim").times == (1_575, 1_620)
    # 160 x 0.91 = 145.6, x 0.98 = 156.8; 250 x 0.90 = 225, x 0.95 = 237.5.
    assert leg(day, "bike").target == RaceTarget(
        "lthr", (0.91, 0.98), (146, 157), (0.90, 0.95), (225, 238)
    )
    # 270 / 0.99 = 272.7, 270 / 0.94 = 287.2; 10 km at 273 and 287 s/km.
    assert leg(day, "run").target == RaceTarget("threshold_pace", (0.94, 0.99), (273, 287))
    assert leg(day, "run").times == (2_730, 2_870)
    assert leg(day, "run").hr_ceiling is None
    assert [(one.sport, one.seconds) for one in day.warmups] == [("run", 600), ("swim", 600)]


def test_a_half_triathlon() -> None:
    day = race_day(triathlon("half", 1_900, 90_000, 21_100), ATHLETE)

    # 105 + 2 and + 6; 1,900 m at 107 and 111 s per 100 m.
    assert leg(day, "swim").target == RaceTarget("css", (2, 6), (107, 111))
    assert leg(day, "swim").times == (2_033, 2_109)
    # 160 x 0.81 = 129.6, x 0.88 = 140.8; 250 x 0.77 = 192.5, x 0.83 = 207.5.
    assert leg(day, "bike").target == RaceTarget(
        "lthr", (0.81, 0.88), (130, 141), (0.77, 0.83), (193, 208)
    )
    # 270 / 0.91 = 296.7, 270 / 0.86 = 313.95; 21.1 km at 297 and 314 s/km is 6,266.7 and
    # 6,625.4 s. The ceiling: 168 x 0.92 = 154.56.
    run = leg(day, "run")
    assert run.target == RaceTarget("threshold_pace", (0.86, 0.91), (297, 314))
    assert run.times == (6_267, 6_625)
    assert run.hr_ceiling == RaceCeiling(0.92, 155)
    # No run warm-up; 6 minutes easy and 2 pick-ups.
    assert [(one.sport, one.seconds) for one in day.warmups] == [("swim", 480)]


def test_a_full_triathlon() -> None:
    day = race_day(triathlon("full", 3_800, 180_000, 42_200), ATHLETE)

    assert leg(day, "swim").target == RaceTarget("css", (5, 9), (110, 114))
    # 160 x 0.78 = 124.8, x 0.84 = 134.4; 250 x 0.68 = 170, x 0.74 = 185.
    assert leg(day, "bike").target == RaceTarget(
        "lthr", (0.78, 0.84), (125, 134), (0.68, 0.74), (170, 185)
    )
    # 270 / 0.84 = 321.4, 270 / 0.78 = 346.2; 168 x 0.87 = 146.16.
    assert leg(day, "run").target == RaceTarget("threshold_pace", (0.78, 0.84), (321, 346))
    assert leg(day, "run").hr_ceiling == RaceCeiling(0.87, 146)
    (swim,) = day.warmups
    assert swim.items == (RaceStep("warmup", 300, RaceTarget("css", (8, 14), (113, 119))),)


def test_a_custom_triathlon_takes_each_legs_nearest_format() -> None:
    # A long swim, an olympic ride and a full's run.
    day = race_day(triathlon("custom", 3_000, 40_000, 35_000), ATHLETE)

    assert [(one.sport, one.row) for one in day.legs] == [
        ("swim", "full"),
        ("bike", "olympic"),
        ("run", "full"),
    ]
    assert leg(day, "run").hr_ceiling == RaceCeiling(0.87, 146)
    # The warm-up is the bike leg's row's, the olympic's; its swim pick-ups are at the
    # swim leg's own range, the full's.
    run, swim = day.warmups
    assert (run.sport, swim.sport) == ("run", "swim")
    repeat = swim.items[1]
    assert isinstance(repeat, RaceRepeat)
    assert repeat.steps[0].target == RaceTarget("css", (5, 9), (110, 114))


@pytest.mark.parametrize(
    ("swim_m", "bike_m", "run_m", "rows"),
    [
        (1_124, 29_999, 7_499, ("sprint", "sprint", "sprint")),
        (1_125, 30_000, 7_500, ("olympic", "olympic", "olympic")),
        (1_699, 64_999, 15_549, ("olympic", "olympic", "olympic")),
        (1_700, 65_000, 15_550, ("half", "half", "half")),
        (2_849, 134_999, 31_649, ("half", "half", "half")),
        (2_850, 135_000, 31_650, ("full", "full", "full")),
        (100, 1_000, 1_000, ("sprint", "sprint", "sprint")),
        (100_000, 1_000_000, 1_000_000, ("full", "full", "full")),
    ],
)
def test_a_custom_triathlons_cut_points(
    swim_m: int, bike_m: int, run_m: int, rows: tuple[str, str, str]
) -> None:
    day = race_day(triathlon("custom", swim_m, bike_m, run_m), ATHLETE)

    assert tuple(one.row for one in day.legs) == rows


@pytest.mark.parametrize(
    ("metres", "expected"),
    [
        (1_000, "five_k"),
        (7_499, "five_k"),
        (7_500, "ten_k"),
        (14_999, "ten_k"),
        (15_000, "half_marathon"),
        (29_999, "half_marathon"),
        (30_000, "marathon"),
        (49_999, "marathon"),
        (50_000, "ultra"),
        (1_000_000, "ultra"),
    ],
)
def test_a_running_events_bands_by_distance(metres: int, expected: str) -> None:
    assert row(running(distance_m=metres)) == expected


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (10 * MINUTE, "five_k"),
        (30 * MINUTE - 1, "five_k"),
        (30 * MINUTE, "ten_k"),
        (75 * MINUTE, "half_marathon"),
        (165 * MINUTE - 1, "half_marathon"),
        (165 * MINUTE, "marathon"),
        (300 * MINUTE, "ultra"),
        (48 * 60 * MINUTE, "ultra"),
    ],
)
def test_a_running_events_bands_by_duration(seconds: int, expected: str) -> None:
    assert row(running(duration_s=seconds)) == expected


def test_a_running_event_with_a_distance_is_read_by_its_distance() -> None:
    # A 10 km said to take 3 hours is still a 10 km.
    assert row(running(distance_m=10_000, duration_s=180 * MINUTE)) == "ten_k"


def test_a_10_km() -> None:
    day = race_day(running(distance_m=10_000), ATHLETE)

    (run,) = day.legs
    # 270 / 1.02 = 264.7, 270 / 0.97 = 278.4; no ceiling, the proposal's 1.02 is above 1.
    assert run.target == RaceTarget("threshold_pace", (0.97, 1.02), (265, 278))
    assert (run.metres, run.seconds, run.times, run.hr_ceiling) == (
        10_000,
        None,
        (2_650, 2_780),
        None,
    )
    (warmup,) = day.warmups
    # 10 minutes easy and 4 x (20 s at the race range, 40 s at 0.65 to 0.78): 14 minutes.
    # 270 / 0.78 = 346.2 and 270 / 0.65 = 415.4.
    assert warmup.seconds == 840
    assert warmup.items[1] == RaceRepeat(
        4,
        (
            RaceStep("work", 20, RaceTarget("threshold_pace", (0.97, 1.02), (265, 278))),
            RaceStep("recovery", 40, RaceTarget("threshold_pace", (0.65, 0.78), (346, 415))),
        ),
    )


def test_a_marathon() -> None:
    day = race_day(running(distance_m=42_195), ATHLETE)

    (run,) = day.legs
    # 270 / 0.90 = 300, 270 / 0.80 = 337.5; 42.195 km at 300 and 338 s/km is 12,658.5 and
    # 14,261.9 s. The ceiling: 168 x 0.94 = 157.92.
    assert run.target == RaceTarget("threshold_pace", (0.80, 0.90), (300, 338))
    assert run.times == (12_659, 14_262)
    assert run.hr_ceiling == RaceCeiling(0.94, 158)
    assert [one.seconds for one in day.warmups] == [300]


def test_an_ultra_has_no_warm_up() -> None:
    day = race_day(running(distance_m=100_000), ATHLETE)

    assert day.legs[0].row == "ultra"
    assert day.warmups == ()


def test_a_running_event_with_only_a_duration() -> None:
    day = race_day(running(duration_s=45 * MINUTE), ATHLETE)

    (run,) = day.legs
    assert (run.row, run.metres, run.seconds, run.times) == ("ten_k", None, 45 * MINUTE, None)


def test_a_cycling_event_of_2_hours() -> None:
    day = race_day(cycling(distance_m=60_000, duration_s=120 * MINUTE), ATHLETE)

    (ride,) = day.legs
    # 160 x 0.84 = 134.4, x 0.93 = 148.8; 250 x 0.80 = 200, x 0.89 = 222.5.
    assert ride == RaceLeg(
        sport="bike",
        row="to_4h",
        metres=60_000,
        seconds=120 * MINUTE,
        target=RaceTarget("lthr", (0.84, 0.93), (134, 149), (0.80, 0.89), (200, 223)),
        hr_ceiling=None,
        times=None,
        missing=(),
        sentences=(),
    )
    (warmup,) = day.warmups
    # 160 x 0.69 = 110.4, x 0.83 = 132.8; 250 x 0.56 = 140, x 0.75 = 187.5.
    assert warmup.items == (
        RaceStep(
            "warmup", 600, RaceTarget("lthr", (0.69, 0.83), (110, 133), (0.56, 0.75), (140, 188))
        ),
    )
    assert warmup.sentences == ()


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (10 * MINUTE, "under_30_min"),
        (30 * MINUTE - 1, "under_30_min"),
        (30 * MINUTE, "to_1h30"),
        (90 * MINUTE, "to_4h"),
        (240 * MINUTE, "to_8h"),
        (480 * MINUTE - 1, "to_8h"),
        (480 * MINUTE, "over_8h"),
    ],
)
def test_a_cycling_events_bands(seconds: int, expected: str) -> None:
    assert row(cycling(duration_s=seconds)) == expected


def test_heart_rate_lags_in_a_ride_under_30_minutes() -> None:
    short = race_day(cycling(duration_s=20 * MINUTE), ATHLETE)
    hour = race_day(cycling(duration_s=60 * MINUTE), ATHLETE)
    long = race_day(cycling(duration_s=180 * MINUTE), ATHLETE)

    assert short.legs[0].sentences == (HEART_RATE_LAGS,)
    # 12 + 3 x 2 + 3 minutes; its surges are 30 s by heart rate.
    assert (short.warmups[0].seconds, short.warmups[0].sentences) == (1_260, (HEART_RATE_LAGS,))
    assert hour.legs[0].sentences == ()
    assert (hour.warmups[0].seconds, hour.warmups[0].sentences) == (900, (HEART_RATE_LAGS,))
    assert long.legs[0].sentences == ()
    assert long.warmups[0].sentences == ()


def test_a_cycling_event_with_only_a_distance_has_no_range() -> None:
    day = race_day(cycling(distance_m=100_000), ATHLETE)

    assert day == RaceDay(
        "cycling",
        (
            RaceLeg(
                sport="bike",
                row=None,
                metres=100_000,
                seconds=None,
                target=None,
                hr_ceiling=None,
                times=None,
                missing=(),
                sentences=(RIDE_NEEDS_A_DURATION,),
            ),
        ),
        (),
    )


def test_a_3_km_swim() -> None:
    day = race_day(swimming(distance_m=3_000), ATHLETE)

    (swim,) = day.legs
    # 105 + 2 and + 4; 3,000 m at 107 and 109 s per 100 m.
    assert (swim.row, swim.target, swim.times) == (
        "to_7_5_km",
        RaceTarget("css", (2, 4), (107, 109)),
        (3_210, 3_270),
    )
    assert [one.seconds for one in day.warmups] == [480]


@pytest.mark.parametrize(
    ("metres", "expected"),
    [
        (100, "under_800_m"),
        (799, "under_800_m"),
        (800, "to_2_5_km"),
        (2_500, "to_7_5_km"),
        (7_500, "to_15_km"),
        (15_000, "to_30_km"),
        (30_000, "over_30_km"),
        (100_000, "over_30_km"),
    ],
)
def test_a_swimming_events_bands(metres: int, expected: str) -> None:
    assert row(swimming(distance_m=metres)) == expected


def test_a_400_m_swim_is_faster_than_the_css() -> None:
    (swim,) = race_day(swimming(distance_m=400), ATHLETE).legs

    # 105 - 4 and 105 - 1; 400 m at 101 and 104 s per 100 m.
    assert (swim.target, swim.times) == (RaceTarget("css", (-4, -1), (101, 104)), (404, 416))


def test_a_swimming_event_with_only_a_duration_has_no_range() -> None:
    day = race_day(swimming(duration_s=60 * MINUTE), ATHLETE)

    (swim,) = day.legs
    assert (swim.row, swim.target, swim.seconds, swim.sentences) == (
        None,
        None,
        60 * MINUTE,
        (SWIM_NEEDS_A_DISTANCE,),
    )
    assert day.warmups == ()


def test_a_missing_threshold_keeps_the_shares_and_names_it() -> None:
    nothing = Snapshot(ftp=None, lthr=None)
    day = race_day(triathlon("half", 1_900, 90_000, 21_100), nothing)

    assert leg(day, "swim").target == RaceTarget("css", (2, 6), None)
    assert leg(day, "swim").times is None
    assert leg(day, "swim").missing == ("css",)
    assert leg(day, "bike").target == RaceTarget("lthr", (0.81, 0.88), None, (0.77, 0.83), None)
    assert leg(day, "bike").missing == ("lthr", "ftp")
    assert leg(day, "bike").sentences == (MISSING["lthr"], MISSING["ftp"])
    run = leg(day, "run")
    assert (run.target, run.hr_ceiling, run.times) == (
        RaceTarget("threshold_pace", (0.86, 0.91), None),
        RaceCeiling(0.92, None),
        None,
    )
    assert run.missing == ("threshold_pace", "run_lthr")
    (swim,) = day.warmups
    assert swim.items[0] == RaceStep("warmup", 360, RaceTarget("css", (8, 14), None))


def test_only_the_ftp_missing_leaves_the_heart_rates() -> None:
    day = race_day(cycling(duration_s=60 * MINUTE), Snapshot(ftp=None, lthr=160))

    (ride,) = day.legs
    # 160 x 0.94 = 150.4, x 1.02 = 163.2.
    assert ride.target == RaceTarget("lthr", (0.94, 1.02), (150, 163), (0.90, 1.04), None)
    assert (ride.missing, ride.sentences) == (("ftp",), (MISSING["ftp"],))


def test_the_run_lthr_is_missing_only_where_a_ceiling_needs_it() -> None:
    no_run_lthr = Snapshot(ftp=None, lthr=None, threshold_pace=270)

    assert race_day(running(distance_m=10_000), no_run_lthr).legs[0].missing == ()
    assert race_day(running(distance_m=21_097), no_run_lthr).legs[0].missing == ("run_lthr",)


def test_a_half_goes_up() -> None:
    # 150 x 0.93 = 139.5 bpm; 270 x 0.95 = 256.5 W; the CSS 104.5 - 2 = 102.5 s.
    snapshot = Snapshot(ftp=270, lthr=150, threshold_pace=300, css=104.5, run_lthr=150)
    day = race_day(triathlon("sprint", 750, 20_000, 5_000), snapshot)

    bike = leg(day, "bike").target
    assert bike is not None
    assert (bike.resolved, bike.watts) == ((140, 150), (257, 281))
    swim = leg(day, "swim")
    assert swim.target is not None
    assert swim.target.resolved == (103, 107)
    # 750 m at 103 and 107 s per 100 m: 772.5 and 802.5 s, each going up.
    assert swim.times == (773, 803)


@pytest.mark.parametrize(
    "event",
    [
        Event("duathlon", distance_m=10_000),
        Event("triathlon", "custom", 1_000, None, 10_000),
        Event("triathlon", "long", 1_000, 40_000, 10_000),
        Event("running"),
        Event("cycling"),
        Event("swimming"),
    ],
)
def test_an_event_no_goal_can_be_is_refused(event: Event) -> None:
    with pytest.raises(ValueError, match=r"."):
        race_day(event, ATHLETE)
