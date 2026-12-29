"""Publishing the plan to Intervals.icu, and what a publish would do now (spec 14.2, 16).

- `GET /publish/status`: what a publish would do now, from our database alone.
  It never asks Intervals.icu and writes nothing.
- `POST /publish/run`: the publish itself (`app.publishing.publish`). Safe to
  send twice: one publish runs at a time, and the hashes stored mean a second
  one sends nothing. Then the check for outside edits, which only reads.
- `POST /publish/check`: the check for outside edits (`app.publishing.check`,
  spec 14.4), which reads the calendar and writes nothing to it.
- `POST /publish/outside/{session_id}`: the athlete's answer to a session edited
  outside (`app.publishing.answers`): acknowledge, or overwrite at the next
  publish.

Only this module imports the publish run, the check and the answers (step 21
of stage 3 added the last two, decided by the athlete on 2026-12-09).

A session is sent under its title in the language stored for the account
(`names_in`, step 13 of the languages). The status, the publish and the check are
all handed it, in a route and in the job alike, or a hash would seem changed. The
request's language words the answers alone.

The routes were decided by the athlete on 2026-12-04 (step 13 of stage 2); a
point marked "a ruling" is step 13's, not the athlete's.
"""

import logging
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import asdict
from datetime import date, datetime
from typing import Any, cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.intervals import Work, athlete_id_of, intervals_client, work_of_the_session
from app.api.plan import NO_SUCH_SESSION
from app.api.planned import DriftField, SessionOutside
from app.api.sync import AlreadyRunning
from app.athlete.availability import clock_text
from app.auth.accounts import session_account_row, session_athlete
from app.auth.session import require_session
from app.db.models import Account, Athlete
from app.db.session import get_session
from app.ingestion.intervals import IntervalsClient
from app.methodology.schema import Sport
from app.publishing import answers
from app.publishing.check import check, checked_at, marked
from app.publishing.decide import Naming
from app.publishing.decide_race import Action as LegActionName
from app.publishing.drift import Answer, Kind
from app.publishing.publish import PublishAlreadyRunning, last_published_at, publish, what_now
from app.settings import Settings
from app.words.door import Sentence
from app.words.languages import DEFAULT, Language
from app.words.wording import in_language

# A check that breaks after a publish is logged by its class's name alone, never
# its message: what it holds may be the athlete's event.
logger = logging.getLogger("app.publishing")

router = APIRouter(
    prefix="/api/v1/publish", tags=["publish"], dependencies=[Depends(require_session)]
)

# The fixed sentence of a publish where writes to Intervals.icu are off
# (ALLOW_INTERVALS_WRITES). Like the sync's refusals, with no full stop.
WRITES_OFF = "Publishing is turned off on this service"

# The fixed sentence of a publish while another one runs, or a check: the two take
# one lock, and a check answers it too while either runs (step 21 of stage 3).
ALREADY_RUNNING = "A publish is already running"

# The fixed sentence of a status with sessions that cannot be sent: their steps
# are against both FTP and LTHR, which the workout text refuses (spec 14.3,
# R46). A ruling of step 13.
CANNOT_SEND = "Some sessions have targets of two kinds and cannot be sent."

_CANNOT_RUN: dict[int | str, dict[str, Any]] = {
    409: {
        "description": "Publishing is turned off on this service, no API key is set for the "
        "account, or a publish is already running; the sentence says which"
    },
    502: {
        "description": "Intervals.icu refused the key, could not be reached, or answered "
        "without an event that was sent"
    },
    503: {"description": "Intervals.icu rate limit; see the Retry-After header"},
}


class PublishRun(BaseModel):
    """What a publish did, in sessions."""

    # Sent for the first time, and sent again because what they say changed.
    created: int
    updated: int
    # Of weeks generated again: their events were deleted.
    removed: int
    # Sent before, and the same now: nothing was sent for them.
    unchanged: int
    # In the window with no workout text, their steps against both FTP and LTHR:
    # nothing is sent for them.
    cannot: int
    # Whether the calendar was read after the publish, for the check for outside
    # edits; false when nothing was to look at or the read could not be made,
    # which does not fail the publish.
    looked: bool
    # Whether that check did not run to its end: the read could not be made, in
    # any way `intervals_client` turns into an HTTP error, another run held the
    # lock, or the check raised anything else. False when the check found nothing
    # to look at.
    look_failed: bool
    # The same five of the legs of race days (step B2 of stage 5, part 2); 0 when no
    # race is inside the window.
    race_legs_created: int
    race_legs_updated: int
    race_legs_removed: int
    race_legs_unchanged: int
    race_legs_cannot: int


class OutsideSession(BaseModel):
    """A session edited outside that a publish looks at now: what was found and the
    athlete's answer."""

    id: uuid.UUID
    day: date
    # "HH:MM" on the athlete's own clock.
    start: str
    title: Sentence
    sport: Sport
    # `differs` or `missing`.
    kind: Kind
    # What differs from our event, in a fixed order; empty when missing.
    fields: list[DriftField]
    # Null until the athlete answers.
    answer: Answer | None


class RaceLegToPublish(BaseModel):
    """A leg of a race day and what a publish would do with it (step B2 of stage 5, part 2).

    A leg to remove is named by what was stored of it: its name, day and sport as sent.
    """

    # The event's goal.
    goal_id: uuid.UUID
    event_name: str
    day: date
    # Its place in the race, from 1.
    leg: int
    sport: Sport
    # The workout's name as sent: "<event> · <Swim|Ride|Run>".
    name: str
    action: LegActionName
    # A fixed sentence when `action` is `cannot`; else null.
    cannot_sentence: Sentence | None


class PublishStatus(BaseModel):
    """What a publish would do now. Worked out from the database alone."""

    # Whether this service may write to Intervals.icu at all (ALLOW_INTERVALS_WRITES).
    writes_allowed: bool
    # The athlete's today and the window a publish sends, from today to
    # today + 13, both included. Null before the first sync made an athlete.
    today: date | None
    first_day: date | None
    last_day: date | None
    # Sessions a publish would send for the first time, send again, whose
    # events it would delete, leave as they are, and could not send.
    to_create: int
    to_update: int
    to_remove: int
    unchanged: int
    cannot: int
    # Whether a publish would send or delete anything.
    pending: bool
    # The fixed sentence when `cannot` is not 0; else null.
    cannot_sentence: Sentence | None
    # The latest time a session of the athlete's was sent, or null.
    last_published_at: datetime | None
    # When the calendar was last read for the check for outside edits, or null.
    checked_at: datetime | None
    # The sessions edited outside a publish looks at now, by day, start and id.
    outside: list[OutsideSession]
    # How many they are, and how many of them the athlete has not answered.
    edited_outside: int
    warning: int
    # The legs of the race days inside the window, and those to remove, in the order
    # day, event name, leg; empty when there are none. `pending` counts them too; the
    # counts above are of sessions only.
    race_legs: list[RaceLegToPublish]


class PublishChecked(BaseModel):
    """What a check for outside edits did, in sessions."""

    # Whether the calendar was read: false when no session was to look at.
    looked: bool
    # The sessions looked at.
    sessions: int
    # Of those, the ones found edited outside, and the ones of them not answered.
    edited_outside: int
    warning: int


class OutsideAnswered(BaseModel):
    """The athlete's answer to a session edited outside."""

    model_config = ConfigDict(extra="forbid")

    answer: Answer


def names_in(language: str | None) -> Naming:
    """The naming of what is published for an account whose stored language is `language`:
    a title as the screens word it in that language, and as stored for None or English."""
    # The table's check holds the column to the three.
    spoken = DEFAULT if language is None else cast(Language, language)
    return lambda title: in_language(title, spoken)


@router.get("/status")
def get_status(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
    account: Account = Depends(session_account_row),  # noqa: B008
) -> PublishStatus:
    """What a publish would do now. Asks nothing of Intervals.icu and writes nothing."""
    settings: Settings = request.app.state.settings
    writes_allowed = settings.allow_intervals_writes
    if athlete is None:
        return PublishStatus(
            writes_allowed=writes_allowed,
            today=None,
            first_day=None,
            last_day=None,
            to_create=0,
            to_update=0,
            to_remove=0,
            unchanged=0,
            cannot=0,
            pending=False,
            cannot_sentence=None,
            last_published_at=None,
            checked_at=None,
            outside=[],
            edited_outside=0,
            warning=0,
            race_legs=[],
        )
    now = what_now(session, athlete, request.app.state.clock(), names_in(account.language))
    work = now.publish
    outside = [
        OutsideSession(
            id=one.stored.id,
            day=one.stored.session.day,
            start=clock_text(one.stored.session.start),
            title=one.stored.title,
            sport=one.stored.session.sport,
            # The table takes only the two kinds, the codes and the two answers.
            kind=cast(Kind, one.kind),
            fields=[cast(DriftField, code) for code in one.fields],
            answer=cast(Answer | None, one.answer),
        )
        for one in marked(session, now.today, now.sessions)
    ]
    return PublishStatus(
        writes_allowed=writes_allowed,
        today=now.today,
        first_day=now.today,
        last_day=now.last_day,
        to_create=len(work.create),
        to_update=len(work.update),
        to_remove=len(work.remove),
        unchanged=len(work.unchanged),
        cannot=len(work.cannot),
        pending=bool(work.create or work.update or work.remove) or now.race.pending,
        cannot_sentence=CANNOT_SEND if work.cannot else None,
        last_published_at=last_published_at(session, athlete.id),
        checked_at=checked_at(session, athlete.id),
        outside=outside,
        edited_outside=len(outside),
        warning=sum(one.answer is None for one in outside),
        race_legs=[
            RaceLegToPublish(
                goal_id=one.goal_id,
                event_name=one.event_name,
                day=one.day,
                leg=one.leg,
                sport=one.sport,
                name=one.name,
                action=one.action,
                cannot_sentence=one.cannot_sentence,
            )
            for one in now.race.legs
        ],
    )


@router.post("/run", responses=_CANNOT_RUN)
def run(request: Request) -> PublishRun:
    """Publish now: the sessions of the next 14 days to the Intervals.icu calendar, then the
    legs of the race days among them.

    Deletes first the events of weeks generated again since they were sent,
    then sends what is new or changed; then the same for race legs. Safe to
    repeat: what was sent and has not changed is not sent again.
    """
    return publish_once(request, work_of_the_session)


def refuse_with_writes_off(request: Request) -> None:
    """Refuse to publish where writes to Intervals.icu are off. Reads nothing."""
    settings: Settings = request.app.state.settings
    if not settings.allow_intervals_writes:
        raise HTTPException(status.HTTP_409_CONFLICT, WRITES_OFF)


def publish_once(request: Request, whose: Callable[[Request], Work]) -> PublishRun:
    """One publish of one athlete's sessions, with every way it can fail as an HTTP error.

    What `POST /publish/run` does, and what the scheduled publish job does
    (`app.api.jobs`, step 14), so that the two cannot drift apart. Where writes
    are off it refuses before anything else: no client is built and nothing is
    read, not even whose sessions they are and with which key, which `whose` finds.
    An account with no key is refused only when there is something to ask.

    After the publish, the check for outside edits, each under the publisher's
    lock in its turn (spec 14.4, step 21 of stage 3): the calendar is read after
    the writes, never before. A check that cannot read, whatever way
    `intervals_client` turns into an HTTP error or the lock taken by another
    run, or any other exception it raises (logged by its class's name alone),
    does not fail the publish that worked: the answer says `looked` false and
    `look_failed` true. A check with nothing to look at says `looked` false and
    `look_failed` false. What the publish itself raises still fails the request.
    """
    refuse_with_writes_off(request)
    engine, now = request.app.state.engine, request.app.state.clock()
    work = whose(request)
    naming = names_in(work.language)

    def connect() -> AbstractContextManager[IntervalsClient]:
        return intervals_client(request, work.key)

    try:
        done = publish(engine, connect, work.athlete_id, now=now, naming=naming)
    except PublishAlreadyRunning:
        raise AlreadyRunning(ALREADY_RUNNING) from None
    try:
        looked = check(engine, connect, work.athlete_id, now=now, naming=naming).looked
    except PublishAlreadyRunning, HTTPException:
        return PublishRun(**asdict(done), looked=False, look_failed=True)
    except Exception as error:
        # Anything else, such as drift.compare's ValueError for a hash that differs
        # with no field named, which cannot be but is written (R160): logged by
        # class only, since its message or arguments may hold an event's fields.
        logger.warning("The check after a publish failed: %s", type(error).__name__)
        return PublishRun(**asdict(done), looked=False, look_failed=True)
    return PublishRun(**asdict(done), looked=looked, look_failed=False)


_CANNOT_CHECK: dict[int | str, dict[str, Any]] = {
    409: {
        "description": "No API key is set, or a publish or a check is already running; the "
        "sentence says which"
    },
    502: {"description": "Intervals.icu refused the key or could not be reached"},
    503: {"description": "Intervals.icu rate limit; see the Retry-After header"},
}


@router.post("/check", responses=_CANNOT_CHECK)
def run_check(request: Request) -> PublishChecked:
    """Check for outside edits: read the events of the next 14 days and mark the sessions
    whose event is not as it was sent, or is missing.

    Reads the calendar and writes nothing to it, so it is not refused where
    publishing is off. Reads nothing when no published session is to look at.
    Safe to send twice.
    """
    work = work_of_the_session(request)
    try:
        done = check(
            request.app.state.engine,
            lambda: intervals_client(request, work.key),
            work.athlete_id,
            now=request.app.state.clock(),
            naming=names_in(work.language),
        )
    except PublishAlreadyRunning:
        raise AlreadyRunning(ALREADY_RUNNING) from None
    return PublishChecked(**asdict(done))


_ANSWER_REFUSALS: dict[int | str, dict[str, Any]] = {
    404: {"description": NO_SUCH_SESSION},
    409: {
        "description": "The session is not marked as edited outside, or a publish no longer "
        "sends it, so it takes no answer; the sentence says which"
    },
}


@router.post("/outside/{session_id}", responses=_ANSWER_REFUSALS)
def answer_outside(
    session_id: uuid.UUID, said: OutsideAnswered, request: Request
) -> SessionOutside:
    """Answer a session edited outside: `acknowledged` keeps the mark and stops the warning,
    `overwrite` sends our version again at the next publish.

    Refused in this order: 404 for no such session (or a deleted one), 409 for
    a session not marked as edited outside, 409 for either answer to a session a
    publish no longer sends (not standing, of an earlier plan, or on a day
    outside the window). The same answer twice writes nothing. Sends nothing
    to Intervals.icu.
    """
    now = request.app.state.clock()
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session, session.begin():
        athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
        if athlete is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, NO_SUCH_SESSION)
        try:
            given = answers.give(session, athlete, session_id, said.answer, now=now)
        except answers.NoSuchSession:
            raise HTTPException(status.HTTP_404_NOT_FOUND, NO_SUCH_SESSION) from None
        except (answers.NotEditedOutside, answers.NotSentFromHere) as refused:
            raise HTTPException(status.HTTP_409_CONFLICT, refused.sentence) from None
    return SessionOutside(
        # The table takes only the two kinds, the codes and the two answers.
        kind=cast(Kind, given.kind),
        fields=[cast(DriftField, code) for code in given.fields],
        answer=cast(Answer | None, given.answer),
        takes_answer=given.takes_answer,
    )
