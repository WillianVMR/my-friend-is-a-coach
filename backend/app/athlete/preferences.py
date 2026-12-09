"""The athlete's preferences for planning: the long ride's day, the rest day, easy rides,
the long run's day, the brick days, the athlete's own split by sport and the double
threshold days (spec 3).

Each is a preference the plan leans on, not a limit: a day the athlete would
rather ride long, a day they would rather rest, whether easy rides go on the
trainer or outdoors, and a day they would rather run long. Until they say
otherwise there is no long-ride day, no rest day and no long-run day, and easy
rides go on the trainer. A brick day is a weekday the athlete picked a kind of
brick for (`app.athlete.bricks`), at most one a day; there are none until they
pick one. The athlete's own split is each sport's share of a week's planned
time in whole percent, held to the rule of `app.athlete.split`; there is none
until they set one. A double threshold day is a weekday the athlete would rather
hold two threshold sessions on; there are none until they name one.

They share the `planning_setting` row with the limits on the week. The write
here changes only the preferences' columns and leaves the limits alone.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.athlete.availability import SPORTS, WEEKDAYS, Sport, Weekday
from app.athlete.bricks import BRICKS, BrickKind
from app.athlete.inputs import (
    PLANNING_DEFAULTS,
    Refused,
    lock_athlete,
    planning_setting,
    set_planning,
)
from app.athlete.split import SENTENCES as SPLIT_SENTENCES
from app.athlete.split import fault
from app.db.models import Athlete

EasyRides = Literal["trainer", "outdoor"]


@dataclass(frozen=True)
class Preferences:
    """The athlete's preferences; a day is None when they have none.

    `long_run_day` is stored and answered. Of the planner, the placement of key
    sessions reads it, leaving the day free of them in a week planned with the
    run (`app.planner.schedule`), and so does where the long run goes
    (`app.planner.fill.slots_by_sport`); it is not in the copy of a plan's
    inputs (`app.planner.stored`) yet.

    `bricks` is the athlete's brick days, each a weekday and its kind, in weekday
    order with Monday first and a day at most once. The week builder plans by
    them (`app.planner.bricks`), and the copy of a plan's inputs holds those of
    its sports (`app.planner.stored.parameters`).

    `split` is the athlete's own split, each sport and its share of a week's
    planned time in whole percent, in the order bike, run, swim; None when they
    have none. It is stored and answered, and Generate puts it into the plan
    when it names exactly the plan's sports (`app.planner.store.own_split`).
    Saving one never looks at the sports practiced: a split that does not name
    exactly the sports a plan is made for is kept, and not read.

    `doubles` is the athlete's double threshold days, weekdays in weekday order
    with Monday first, each at most once. They are stored and answered; nothing
    plans by them yet, and they are kept whatever methodology is chosen: a plan
    on a file that plans no double day does not read them.
    """

    long_ride_day: Weekday | None
    rest_day: Weekday | None
    easy_rides: EasyRides
    long_run_day: Weekday | None = None
    bricks: tuple[tuple[Weekday, BrickKind], ...] = ()
    # A share is a float only between the route and `check`, which refuses one
    # that is not whole; a split stored and read back holds whole numbers.
    split: tuple[tuple[Sport, float], ...] | None = None
    doubles: tuple[Weekday, ...] = ()


DEFAULTS = Preferences(
    long_ride_day=PLANNING_DEFAULTS["long_ride_day"],
    rest_day=PLANNING_DEFAULTS["rest_day"],
    easy_rides=PLANNING_DEFAULTS["easy_rides"],
    long_run_day=PLANNING_DEFAULTS["long_run_day"],
    bricks=(),
    split=PLANNING_DEFAULTS["split"],
    doubles=(),
)


def _day_after(day: Weekday) -> Weekday:
    # Sunday's day after is Monday.
    return WEEKDAYS[(WEEKDAYS.index(day) + 1) % len(WEEKDAYS)]


# The fixed sentences for a screen, each beside its rule, in the order they are
# checked. No full stop: the frontend adds it.
SAME_DAY = "The long ride and the rest day cannot be the same day"
LONG_RUN_ON_REST_DAY = "The long run and the rest day cannot be the same day"
LONG_RUN_ON_LONG_RIDE_DAY = "The long run and the long ride cannot be the same day"
LONG_RUN_AFTER_LONG_RIDE = "The long run cannot be the day after the long ride"
BRICK_ON_REST_DAY = "A brick cannot be on the rest day"
BRICK_ON_LONG_RIDE_DAY = "A brick on the long ride's day must have a ride in it"
BRICK_ON_LONG_RUN_DAY = "A brick on the long run's day must be a swim and then a run"
DOUBLE_ON_REST_DAY = "A double threshold day cannot be on the rest day"
DOUBLE_ON_LONG_RIDE_DAY = "A double threshold day cannot be on the long ride's day"
DOUBLE_ON_LONG_RUN_DAY = "A double threshold day cannot be on the long run's day"
DOUBLE_ON_BRICK_DAY = "A double threshold day cannot be on a brick's day"
# The split's three are the rule's own (`app.athlete.split`), shared with the
# week brief.
SPLIT_OFF_THE_STEPS = SPLIT_SENTENCES["not_on_the_steps"]
SPLIT_BELOW_THE_LEAST = SPLIT_SENTENCES["below_the_least"]
SPLIT_NOT_THE_WHOLE = SPLIT_SENTENCES["not_the_whole"]


def check(
    *,
    long_ride_day: Weekday | None,
    rest_day: Weekday | None,
    long_run_day: Weekday | None = None,
    bricks: Sequence[tuple[Weekday, BrickKind]] = (),
    split: Sequence[tuple[Sport, float]] | None = None,
    doubles: Sequence[Weekday] = (),
) -> None:
    """Refused, with the first sentence that applies, in this order: the long ride and
    the rest day are the same day; the long run and the rest day are; the long run
    and the long ride are; the long run is on the day after the long ride; a brick
    is on the rest day; a brick on the long ride's day has no ride; a brick on the
    long run's day is not a swim and then a run; a double threshold day is on the
    rest day; one is on the long ride's day; one is on the long run's day; one is
    on a brick's day; then the split, when there is one,
    by the rule of `app.athlete.split`: a share off the steps (one not whole or not
    finite included), a share below the least, the shares not adding up to the
    whole week, which an empty split does not. Among the bricks, a rule is checked
    on every brick before the next rule is, and so among the double threshold days.

    The sports practiced are not read: a brick of a sport the athlete does not
    practise is kept, and left out by the planner; a split is kept whatever sports
    it names, and read only by a plan of exactly those sports. Nor is the
    methodology chosen: double threshold days are kept whatever file is chosen,
    and are not counted against any file's most."""
    if long_ride_day is not None and long_ride_day == rest_day:
        raise Refused(SAME_DAY)
    if long_run_day is not None:
        if long_run_day == rest_day:
            raise Refused(LONG_RUN_ON_REST_DAY)
        if long_run_day == long_ride_day:
            raise Refused(LONG_RUN_ON_LONG_RIDE_DAY)
        if long_ride_day is not None and long_run_day == _day_after(long_ride_day):
            raise Refused(LONG_RUN_AFTER_LONG_RIDE)
    ordered = in_weekday_order(bricks)
    if any(day == rest_day for day, _ in ordered):
        raise Refused(BRICK_ON_REST_DAY)
    if any(day == long_ride_day and "bike" not in BRICKS[kind] for day, kind in ordered):
        raise Refused(BRICK_ON_LONG_RIDE_DAY)
    if any(day == long_run_day and kind != "swim_run" for day, kind in ordered):
        raise Refused(BRICK_ON_LONG_RUN_DAY)
    days = doubles_in_order(doubles)
    if rest_day is not None and rest_day in days:
        raise Refused(DOUBLE_ON_REST_DAY)
    if long_ride_day is not None and long_ride_day in days:
        raise Refused(DOUBLE_ON_LONG_RIDE_DAY)
    if long_run_day is not None and long_run_day in days:
        raise Refused(DOUBLE_ON_LONG_RUN_DAY)
    if any(day in days for day, _ in ordered):
        raise Refused(DOUBLE_ON_BRICK_DAY)
    if split is not None:
        found = fault(share for _, share in split)
        if found is not None:
            raise Refused(SPLIT_SENTENCES[found])


def in_weekday_order(
    bricks: Iterable[tuple[Weekday, BrickKind]],
) -> tuple[tuple[Weekday, BrickKind], ...]:
    """The brick days with Monday first."""
    return tuple(sorted(bricks, key=lambda brick: WEEKDAYS.index(brick[0])))


def doubles_in_order(days: Iterable[Weekday]) -> tuple[Weekday, ...]:
    """The double threshold days with Monday first, a day named twice once."""
    return tuple(sorted(set(days), key=WEEKDAYS.index))


def in_sport_order(
    split: Iterable[tuple[Sport, float]],
) -> tuple[tuple[Sport, float], ...]:
    """The split's sports and shares in the order bike, run, swim."""
    return tuple(sorted(split, key=lambda share: SPORTS.index(share[0])))


# --- stored ---------------------------------------------------------------------------------


def stored_preferences(session: Session, athlete_id: uuid.UUID) -> Preferences:
    """The athlete's preferences, or the defaults before any were saved."""
    row = planning_setting(session, athlete_id)
    if row is None:
        return DEFAULTS
    # The table takes only weekdays, and only "trainer" and "outdoor".
    return Preferences(
        long_ride_day=row.long_ride_day,  # type: ignore[arg-type]
        rest_day=row.rest_day,  # type: ignore[arg-type]
        easy_rides=row.easy_rides,  # type: ignore[arg-type]
        long_run_day=row.long_run_day,  # type: ignore[arg-type]
        # The rules let in only weekdays and the four kinds.
        bricks=in_weekday_order(row.bricks.items()),  # type: ignore[arg-type]
        # The rules let in only sports and whole percents.
        split=None if row.split is None else in_sport_order(row.split.items()),  # type: ignore[arg-type]
        # The rules let in only weekdays.
        doubles=doubles_in_order(row.double_days),  # type: ignore[arg-type]
    )


def save_preferences(session: Session, athlete: Athlete, said: Preferences) -> bool:
    """Store the athlete's preferences. False when nothing changed.

    Raises Refused, having written nothing, when `check` refuses the days, the
    bricks, the double threshold days or the split. Only
    the preferences' columns are written, and only where they differ; the
    limits on the week stay as they were. While what is sent is the defaults
    and nothing was saved before, no row is made.

    The caller owns the transaction.
    """
    lock_athlete(session, athlete)
    check(
        long_ride_day=said.long_ride_day,
        rest_day=said.rest_day,
        long_run_day=said.long_run_day,
        bricks=said.bricks,
        split=said.split,
        doubles=said.doubles,
    )
    return set_planning(
        session,
        athlete.id,
        {
            "long_ride_day": said.long_ride_day,
            "rest_day": said.rest_day,
            "easy_rides": said.easy_rides,
            "long_run_day": said.long_run_day,
            # A dict compares equal whatever the order of its keys, so the
            # same bricks twice write nothing.
            "bricks": dict(said.bricks),
            # Whole percents, which `check` held them to; the same split in
            # another order writes nothing, as the bricks do.
            "split": None
            if said.split is None
            else {sport: int(share) for sport, share in said.split},
            # Weekday order, a day once, so the same days twice in any order
            # write nothing.
            "double_days": list(doubles_in_order(said.doubles)),
        },
    )
