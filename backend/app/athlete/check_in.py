"""What the athlete says of a completed workout: how hard it was, how it felt, and why, and
what they took during it (spec 4.1).

A check-in, one an activity, stored in `activity_check_in`. It is health data: no value of
an answer stands in a log line, an error or a refusal's sentence. The weekly rules read the
effort (`app.adaptation.weekly.EFFORT_HOLDS`) when they are worked out. The coach's tool
`get_activity` gives the effort, the feel and the reasons as said, and nothing reads what was
taken. Of the reasons, a workout's conditions read whether heat is among them, for a mark that
changes no number (`app.athlete.conditions`). No load reads any of it, so a write rebuilds
nothing.

What was taken is no answer to how it went. A row with neither an effort nor a feel
(`is_rated`) is read, wherever a rating is read, as no row: `held_by` and `answers_of` pass it
over, and only `check_in_of` answers what it holds.

The workout's answer. A row belongs to the recording it was given on. Which recording of a
workout counts can change later, so the answer of one that counts is its own row, else the
newest among the other recordings of its group that are not marked deleted (`held_by`). What
was taken is found the same way, on its own (`fuel_held_by`), so neither hides the other. A
write names the recording that counts and leaves the workout one row or none.

The rules are pure functions; the functions at the end read and write rows. Every write
locks the athlete's row first, and never the sync's lock.
"""

import math
import uuid
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal, cast

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.athlete.inputs import lock_athlete
from app.db.models import Activity, ActivityCheckIn, Athlete
from app.ingestion.sport import Sport

EFFORT_MIN = 1
EFFORT_MAX = 10

# A word and never a number: Intervals.icu numbers its own five backwards.
Feel = Literal["strong", "good", "normal", "poor", "weak"]
FEELS: tuple[Feel, ...] = ("strong", "good", "normal", "poor", "weak")

Reason = Literal[
    "too_hard",
    "tired",
    "slept_badly",
    "ill",
    "short_of_food",
    "heat",
    "no_time",
    "pain",
    "equipment",
]
REASONS: tuple[Reason, ...] = (
    "too_hard",
    "tired",
    "slept_badly",
    "ill",
    "short_of_food",
    "heat",
    "no_time",
    "pain",
    "equipment",
)

# Whole grams for the whole workout. The most is a default no source gives: it is there only
# to refuse a slip of the finger.
CARBS_MIN = 0
CARBS_MAX = 2000

# How the gut felt, from 0, nothing, to 10. The scale is that of Ravikanti et al. 2025, Journal
# of Applied Physiology 139(6):1581-1595: 1 to 4 mild, 5 to 9 severe, 10 having to stop.
GUT_MIN = 0
GUT_MAX = 10

# The feels after which the form asks why.
REASON_AFTER: tuple[Feel, ...] = ("poor", "weak")

# For how many days a workout with no answer is asked about, its own day included. The
# athlete's pick 5 of the check-in's plan, approved on 2026-12-29; no source gives it.
ASK_DAYS = 7

# The sports a workout is asked about. Any other takes an answer and is not asked. The list is
# the checker's ruling, which the athlete has not reviewed.
ASKED_SPORTS: tuple[Sport, ...] = ("bike", "run", "swim")

# The fixed sentences of a refusal, in the order they are checked. The first has its full stop,
# since the page of a copy says it too; the route drops it for the refusal. The ones after it
# have none: the frontend adds it.
SET_ASIDE = "This recording is set aside. Answer on the one that counts."
EFFORT_OUT_OF_RANGE = f"The effort is a whole number from {EFFORT_MIN} to {EFFORT_MAX}"
CARBS_OUT_OF_RANGE = (
    f"The carbohydrate taken is a whole number of grams from {CARBS_MIN} to {CARBS_MAX}"
)
GUT_OUT_OF_RANGE = f"How your gut felt is a whole number from {GUT_MIN} to {GUT_MAX}"
NOTHING_ANSWERED = "Answer the effort or how it felt, or log what you took"

# What an answer changes, as the page says it, unless the weekly rules hold a level by its
# effort (`app.adaptation.weekly.EFFORT_SENTENCE`).
KEPT = "Kept with this workout. It changes nothing in your plan."

# What a workout's page says of its check-in: it takes none (a copy set aside), it has one, it
# is asked for one, or it has none and is not asked.
State = Literal["asked", "given", "none", "set_aside"]


class NoSuchActivity(Exception):
    """No activity of the athlete's that is not marked deleted has the id asked for."""


class NotNow(Exception):
    """The activity takes no answer while things stand as they do. `sentence` says why."""

    def __init__(self, sentence: str) -> None:
        super().__init__(sentence)
        self.sentence = sentence


class Refused(Exception):
    """What was sent is no answer. `sentence` says why, with no value that was sent."""

    def __init__(self, sentence: str) -> None:
        super().__init__(sentence)
        self.sentence = sentence


@dataclass(frozen=True)
class Rating:
    """How hard it was, how it felt, and why."""

    effort: int | None
    feel: Feel | None
    # As `reasons_in_order` gives them.
    reasons: tuple[Reason, ...]


@dataclass(frozen=True)
class FuelTyped:
    """What was taken as the athlete typed it, before it is judged (`check`)."""

    # Any number: one that is not whole is refused in the sentence of the bounds.
    carbs_g: float | None
    gut: int | None


@dataclass(frozen=True)
class Fuelled:
    """What was taken during the workout, and how the gut felt, as kept."""

    # Grams of carbohydrate, over the whole of it.
    carbs_g: int | None
    gut: int | None


@dataclass(frozen=True)
class Answer:
    """What one row holds."""

    rating: Rating
    fuel: Fuelled
    # When it was last changed.
    answered_at: datetime


@dataclass(frozen=True)
class Recording:
    """An activity that is not marked deleted, as far as a check-in reads it."""

    id: uuid.UUID
    sport: Sport
    day: date
    # False for a copy set aside.
    counts: bool
    # Shared by the recordings of one workout; None for an activity with no copy.
    group: uuid.UUID | None


@dataclass(frozen=True)
class Given:
    """A stored answer, with the recording it was given on and that one's group."""

    activity_id: uuid.UUID
    group: uuid.UUID | None
    answer: Answer


def reasons_in_order(reasons: Collection[Reason]) -> tuple[Reason, ...]:
    """The reasons in the order of `REASONS`, each once."""
    return tuple(one for one in REASONS if one in reasons)


def is_rated(rating: Rating) -> bool:
    """Whether it says how the workout went. Reasons alone do not."""
    return rating.effort is not None or rating.feel is not None


def reasons_kept(rating: Rating) -> tuple[Reason, ...]:
    """The reasons stored with it: its own, and none without an effort or a feel, since a
    reason belongs to a rating."""
    return rating.reasons if is_rated(rating) else ()


def is_fuelled(fuel: Fuelled | FuelTyped) -> bool:
    """Whether it says anything of what was taken. Zero does."""
    return fuel.carbs_g is not None or fuel.gut is not None


def fuel_kept(fuel: FuelTyped) -> Fuelled:
    """What `check` let through, as kept: 50.0 g is 50."""
    return Fuelled(carbs_g=None if fuel.carbs_g is None else int(fuel.carbs_g), gut=fuel.gut)


def check(rating: Rating, fuel: FuelTyped, *, counts: bool) -> None:
    """Raise with the first sentence that applies, in this order: the activity is a copy set
    aside (NotNow); the effort is out of its bounds; the carbohydrate is, or is not a whole
    number; the gut is out of its bounds; there is neither an effort, a feel, a carbohydrate
    nor a gut (Refused). Reasons are not judged: they are kept whatever the feel, and dropped
    without a rating (`reasons_kept`)."""
    if not counts:
        raise NotNow(SET_ASIDE)
    if rating.effort is not None and not EFFORT_MIN <= rating.effort <= EFFORT_MAX:
        raise Refused(EFFORT_OUT_OF_RANGE)
    if fuel.carbs_g is not None and not (
        math.isfinite(fuel.carbs_g)
        and fuel.carbs_g == int(fuel.carbs_g)
        and CARBS_MIN <= fuel.carbs_g <= CARBS_MAX
    ):
        raise Refused(CARBS_OUT_OF_RANGE)
    if fuel.gut is not None and not GUT_MIN <= fuel.gut <= GUT_MAX:
        raise Refused(GUT_OUT_OF_RANGE)
    if not is_rated(rating) and not is_fuelled(fuel):
        raise Refused(NOTHING_ANSWERED)


def check_in_state(recording: Recording, *, answered: bool, today: date) -> State:
    """The state of a recording, `answered` saying whether its workout has an answer.

    It is asked about on its own day and the six after it (`ASK_DAYS`). One of a day after
    today cannot happen, and is asked about."""
    if not recording.counts:
        return "set_aside"
    if answered:
        return "given"
    recent = recording.day > today - timedelta(days=ASK_DAYS)
    return "asked" if recent and recording.sport in ASKED_SPORTS else "none"


def held_by(recording: Recording, given: Iterable[Given]) -> Answer | None:
    """The answer to how the recording's workout went: its own, else the newest given on
    another recording of its group. None for a copy set aside: the one that counts holds it.
    A row that says nothing of how it went is read as no row (`is_rated`)."""
    return _own_else_newest(recording, [one for one in given if is_rated(one.answer.rating)])


def fuel_held_by(recording: Recording, given: Iterable[Given]) -> Fuelled | None:
    """What was taken during the recording's workout, found as `held_by` finds its answer,
    among the rows that say it (`is_fuelled`)."""
    found = _own_else_newest(recording, [one for one in given if is_fuelled(one.answer.fuel)])
    return None if found is None else found.fuel


def _own_else_newest(recording: Recording, given: Iterable[Given]) -> Answer | None:
    if not recording.counts:
        return None
    among_copies: list[Given] = []
    for one in given:
        if one.activity_id == recording.id:
            return one.answer
        if recording.group is not None and one.group == recording.group:
            among_copies.append(one)
    if not among_copies:
        return None
    return max(among_copies, key=lambda one: (one.answer.answered_at, one.activity_id)).answer


# --- the rows ---------------------------------------------------------------------------------


def recording_of(
    session: Session, athlete_id: uuid.UUID, activity_id: uuid.UUID, *, hold: bool = False
) -> Recording:
    """The athlete's activity, or NoSuchActivity: never stored, another athlete's, or marked
    deleted.

    `hold` keeps it from being erased until the transaction ends, so that an answer is never
    written on an activity that is gone; it stands in the way of nothing else."""
    asked = select(
        Activity.id,
        Activity.sport,
        Activity.local_date,
        Activity.is_canonical,
        Activity.dedup_group_id,
    ).where(
        Activity.id == activity_id,
        Activity.athlete_id == athlete_id,
        Activity.deleted_at.is_(None),
    )
    if hold:
        asked = asked.with_for_update(read=True, key_share=True)
    row = session.execute(asked).one_or_none()
    if row is None:
        raise NoSuchActivity
    return Recording(
        id=row.id,
        # The table takes only the four.
        sport=cast(Sport, row.sport),
        day=row.local_date,
        counts=row.is_canonical,
        group=row.dedup_group_id,
    )


def answers_of(
    session: Session, athlete_id: uuid.UUID, recordings: Collection[Recording]
) -> Mapping[uuid.UUID, Answer]:
    """The answer to how each recording's workout went, where there is one (`held_by`), by the
    recording's id. One query for all of them, and none when none counts."""
    counting = [one for one in recordings if one.counts]
    given = _given(session, athlete_id, counting)
    found = {one.id: held_by(one, given) for one in counting}
    return {id: answer for id, answer in found.items() if answer is not None}


def check_in_of(
    session: Session, athlete_id: uuid.UUID, recording: Recording
) -> tuple[Answer | None, Fuelled | None]:
    """How the recording's workout went (`held_by`) and what was taken during it
    (`fuel_held_by`), in one query, and none for a copy set aside."""
    given = _given(session, athlete_id, [recording] if recording.counts else [])
    return held_by(recording, given), fuel_held_by(recording, given)


def _given(session: Session, athlete_id: uuid.UUID, counting: Collection[Recording]) -> list[Given]:
    """Every row given on the recordings, which count, and on the others of their groups."""
    if not counting:
        return []
    return [
        Given(
            activity_id=row.activity_id,
            group=row.dedup_group_id,
            answer=Answer(
                rating=Rating(
                    effort=row.effort,
                    # The table takes only the words there are.
                    feel=cast(Feel | None, row.feel),
                    reasons=reasons_in_order(cast(list[Reason], row.reasons)),
                ),
                fuel=Fuelled(carbs_g=row.carbs_g, gut=row.gut),
                answered_at=row.answered_at,
            ),
        )
        for row in session.execute(
            select(
                ActivityCheckIn.activity_id,
                Activity.dedup_group_id,
                ActivityCheckIn.effort,
                ActivityCheckIn.feel,
                ActivityCheckIn.reasons,
                ActivityCheckIn.carbs_g,
                ActivityCheckIn.gut,
                ActivityCheckIn.answered_at,
            )
            .join(Activity, Activity.id == ActivityCheckIn.activity_id)
            .where(
                Activity.athlete_id == athlete_id,
                Activity.deleted_at.is_(None),
                or_(
                    Activity.id.in_([one.id for one in counting]),
                    Activity.dedup_group_id.in_(
                        {one.group for one in counting if one.group is not None}
                    ),
                ),
            )
        )
    ]


def moving_seconds_of(session: Session, recording: Recording) -> int | None:
    """The moving time of the recording, which what was taken an hour is worked out over."""
    return session.scalar(select(Activity.moving_seconds).where(Activity.id == recording.id))


def save(
    session: Session,
    athlete: Athlete,
    activity_id: uuid.UUID,
    rating: Rating,
    typed: FuelTyped,
    *,
    now: datetime,
) -> None:
    """Keep the rating and what was taken as the check-in of the activity's workout, whole:
    what either does not say is cleared, and reasons sent with neither an effort nor a feel
    are dropped (`reasons_kept`). The caller owns the transaction.

    The activity's row is written only where it differs, so the same check-in twice writes
    nothing and `answered_at` stays. An answer given on another recording of the workout is
    removed. Raises NoSuchActivity, then what `check` raises, having written nothing."""
    lock_athlete(session, athlete)
    recording = recording_of(session, athlete.id, activity_id, hold=True)
    check(rating, typed, counts=recording.counts)
    fuel = fuel_kept(typed)
    row = session.get(ActivityCheckIn, recording.id)
    reasons: list[str] = list(reasons_kept(rating))
    if row is None:
        session.add(
            ActivityCheckIn(
                activity_id=recording.id,
                effort=rating.effort,
                feel=rating.feel,
                reasons=reasons,
                carbs_g=fuel.carbs_g,
                gut=fuel.gut,
                answered_at=now,
            )
        )
    elif (row.effort, row.feel, row.reasons, row.carbs_g, row.gut) != (
        rating.effort,
        rating.feel,
        reasons,
        fuel.carbs_g,
        fuel.gut,
    ):
        row.effort = rating.effort
        row.feel = rating.feel
        row.reasons = reasons
        row.carbs_g = fuel.carbs_g
        row.gut = fuel.gut
        row.answered_at = now
    _remove_from_copies(session, athlete.id, recording)


def remove(session: Session, athlete: Athlete, activity_id: uuid.UUID) -> None:
    """Remove the check-in of the activity's workout, what was taken included, on whichever of
    its recordings it was given. The caller owns the transaction. With no answer it writes nothing.

    Raises NoSuchActivity, and NotNow for a copy set aside: the recording that counts holds
    the answer."""
    lock_athlete(session, athlete)
    recording = recording_of(session, athlete.id, activity_id)
    if not recording.counts:
        raise NotNow(SET_ASIDE)
    session.execute(delete(ActivityCheckIn).where(ActivityCheckIn.activity_id == recording.id))
    _remove_from_copies(session, athlete.id, recording)


def _remove_from_copies(session: Session, athlete_id: uuid.UUID, recording: Recording) -> None:
    """Remove what was given on the other recordings of the workout, one marked deleted
    included."""
    if recording.group is None:
        return
    copies = select(Activity.id).where(
        Activity.athlete_id == athlete_id,
        Activity.dedup_group_id == recording.group,
        Activity.id != recording.id,
    )
    session.execute(
        delete(ActivityCheckIn)
        .where(ActivityCheckIn.activity_id.in_(copies))
        .execution_options(synchronize_session=False)
    )
