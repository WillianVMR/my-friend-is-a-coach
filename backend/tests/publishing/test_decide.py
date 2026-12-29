"""What a publish would do, worked out from stored sessions alone (spec 14.2, R41).

Every session, id, event id and hash here is made up. Today is Wednesday 2
December 2026: the window runs from it to today + 13, Tuesday 15 December, both
included.
"""

import uuid
from dataclasses import replace
from datetime import date, datetime, time, timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.planner.model import Item, PlannedSession
from app.publishing.decide import (
    Publish,
    StoredSession,
    ToSend,
    as_stored,
    sent_by_a_publish,
    what_to_publish,
)
from app.publishing.events import event_for, sent_hash
from app.publishing.text import workout_text
from tests.planner.plans import SNAPSHOT, lthr_step, step
from tests.strategies import sessions

TODAY = date(2026, 12, 2)
# 2 December + 13 days is 15 December (2 + 13 = 15); the days around the window's ends.
LAST_DAY = date(2026, 12, 15)
DAY_BEFORE = date(2026, 12, 1)
DAY_AFTER = date(2026, 12, 16)

# A made-up event id and a made-up hash that no event of these tests has.
EVENT_ID = 90_000_000_001
STALE_HASH = "0" * 64


def an_id(number: int) -> uuid.UUID:
    return uuid.UUID(f"01900000-0000-7000-8000-{number:012x}")


def a_session(day: date, start: time = time(18, 0), *items: Item) -> PlannedSession:
    return PlannedSession(
        day=day,
        start=start,
        sport="bike",
        environment="trainer",
        template_id="made_up_endurance",
        level=None,
        key=False,
        reason="fill",
        category="low",
        steps=items or (step(3_600, range=(0.56, 0.75)),),
        load=45.0,
        snapshot=SNAPSHOT,
    )


def stored(
    number: int,
    day: date,
    *,
    start: time = time(18, 0),
    newest: bool = True,
    stands: bool = True,
    published: str | None = None,
    two_kinds: bool = False,
) -> StoredSession:
    """A stored session; `published` is "same" for its own event's hash, "stale" for another.

    `stands` False is a session skipped or deleted (step 11 of stage 3): the
    publisher reads the row's `stands`, which is the same for both.
    """
    items: tuple[Item, ...] = (step(600, kind="warmup"), lthr_step(3_600)) if two_kinds else ()
    session = a_session(day, start, *items)
    title = f"Made-up ride {number}"
    hash_sent: str | None = None
    if published == "same":
        event = event_for(an_id(number), title, session)
        assert event is not None
        hash_sent = sent_hash(event)
    elif published == "stale":
        hash_sent = STALE_HASH
    return StoredSession(
        id=an_id(number),
        title=title,
        session=session,
        newest=newest,
        stands=stands,
        remote_event_id=EVENT_ID + number if published is not None else None,
        published_hash=hash_sent,
    )


def ids(entries: tuple[StoredSession | ToSend, ...]) -> list[uuid.UUID]:
    return [entry.stored.id if isinstance(entry, ToSend) else entry.id for entry in entries]


def lists(publish: Publish) -> dict[str, list[uuid.UUID]]:
    return {
        "create": ids(publish.create),
        "update": ids(publish.update),
        "unchanged": ids(publish.unchanged),
        "cannot": ids(publish.cannot),
        "remove": ids(publish.remove),
    }


NOTHING: dict[str, list[uuid.UUID]] = {
    "create": [],
    "update": [],
    "unchanged": [],
    "cannot": [],
    "remove": [],
}


def only(name: str, *numbers: int) -> dict[str, list[uuid.UUID]]:
    return {**NOTHING, name: [an_id(number) for number in numbers]}


# --- the window ---------------------------------------------------------------------------


def test_a_session_not_published_in_the_window_is_created_from_today_to_today_plus_13() -> None:
    publish = what_to_publish(TODAY, [stored(1, TODAY), stored(2, LAST_DAY)])

    assert lists(publish) == only("create", 1, 2)


def test_a_session_before_today_or_after_today_plus_13_is_in_no_list() -> None:
    sessions = [
        stored(1, DAY_BEFORE),
        stored(2, DAY_AFTER),
        stored(3, DAY_BEFORE, published="stale"),
        stored(4, DAY_AFTER, published="same"),
        stored(5, DAY_BEFORE, two_kinds=True),
        stored(6, DAY_AFTER, two_kinds=True),
    ]

    assert lists(what_to_publish(TODAY, sessions)) == NOTHING


def test_a_published_session_whose_event_differs_is_updated() -> None:
    publish = what_to_publish(
        TODAY, [stored(1, TODAY, published="stale"), stored(2, LAST_DAY, published="stale")]
    )

    assert lists(publish) == only("update", 1, 2)


def test_a_published_session_whose_event_is_the_same_is_unchanged() -> None:
    publish = what_to_publish(
        TODAY, [stored(1, TODAY, published="same"), stored(2, LAST_DAY, published="same")]
    )

    assert lists(publish) == only("unchanged", 1, 2)


def test_a_session_of_two_target_kinds_in_the_window_cannot_be_sent() -> None:
    publish = what_to_publish(
        TODAY, [stored(1, TODAY, two_kinds=True), stored(2, LAST_DAY, two_kinds=True)]
    )

    assert lists(publish) == only("cannot", 1, 2)


def test_a_published_session_that_has_no_event_now_cannot_be_sent_and_is_not_removed() -> None:
    publish = what_to_publish(TODAY, [stored(1, TODAY, two_kinds=True, published="stale")])

    assert lists(publish) == only("cannot", 1)


# --- a replaced week (R41) ----------------------------------------------------------------


def test_a_replaced_weeks_published_session_is_removed_whatever_its_day() -> None:
    sessions = [
        stored(1, date(2026, 11, 20), newest=False, published="same"),
        stored(2, DAY_BEFORE, newest=False, published="stale"),
        stored(3, TODAY, newest=False, published="same"),
        stored(4, date(2027, 1, 20), newest=False, published="same"),
        # Two target kinds change nothing: its event goes all the same.
        stored(5, LAST_DAY, newest=False, published="stale", two_kinds=True),
    ]

    # By day: 20 November, 1, 2 and 15 December, 20 January.
    assert lists(what_to_publish(TODAY, sessions)) == only("remove", 1, 2, 3, 5, 4)


def test_a_replaced_weeks_session_never_published_is_in_no_list() -> None:
    sessions = [
        stored(1, DAY_BEFORE, newest=False),
        stored(2, TODAY, newest=False),
        stored(3, DAY_AFTER, newest=False),
    ]

    assert lists(what_to_publish(TODAY, sessions)) == NOTHING


# --- an edited week (step 11 of stage 3) -------------------------------------------------


def test_a_session_that_does_not_stand_and_is_published_is_removed_whatever_its_day() -> None:
    sessions = [
        stored(1, date(2026, 11, 20), stands=False, published="same"),
        stored(2, DAY_BEFORE, stands=False, published="stale"),
        stored(3, TODAY, stands=False, published="same"),
        stored(4, LAST_DAY, stands=False, published="stale"),
        stored(5, DAY_AFTER, stands=False, published="same"),
        # Two target kinds change nothing: its event goes all the same.
        stored(6, TODAY + timedelta(days=2), stands=False, published="stale", two_kinds=True),
    ]

    # By day: 20 November, 1, 2, 4, 15 and 16 December.
    assert lists(what_to_publish(TODAY, sessions)) == only("remove", 1, 2, 3, 6, 4, 5)


def test_a_session_that_does_not_stand_and_was_never_published_is_in_no_list() -> None:
    sessions = [
        stored(1, DAY_BEFORE, stands=False),
        stored(2, TODAY, stands=False),
        stored(3, LAST_DAY, stands=False),
        stored(4, DAY_AFTER, stands=False),
        stored(5, TODAY, stands=False, two_kinds=True),
    ]

    assert lists(what_to_publish(TODAY, sessions)) == NOTHING


def test_an_edited_session_of_another_start_is_updated_under_its_own_id() -> None:
    # Published at 18:00 with its own event's hash, then moved by hand to 07:00 of
    # the same id: the event it now makes differs from the one sent, by its start.
    before = stored(1, TODAY, start=time(18, 0), published="same")
    moved = replace(before, session=replace(before.session, start=time(7, 0)))

    publish = what_to_publish(TODAY, [moved])

    assert lists(publish) == only("update", 1)
    (sent,) = publish.update
    assert sent.event.external_id == str(an_id(1))
    assert sent.event.start_date_local == datetime(2026, 12, 2, 7, 0)
    assert sent.hash != before.published_hash


def test_an_added_session_of_the_newest_plan_is_created() -> None:
    assert lists(what_to_publish(TODAY, [stored(1, TODAY + timedelta(days=4))])) == only(
        "create", 1
    )


def test_in_an_edited_week_each_session_is_in_one_list_at_most() -> None:
    sessions = [
        stored(1, TODAY, published="same"),
        stored(2, TODAY, stands=False, published="same"),
        stored(3, TODAY + timedelta(days=1), stands=False),
        stored(4, TODAY + timedelta(days=1), start=time(7, 0), published="stale"),
        stored(5, TODAY + timedelta(days=2)),
        stored(6, TODAY + timedelta(days=3), stands=False, newest=False, published="same"),
        stored(7, TODAY + timedelta(days=3), stands=False, newest=False),
    ]

    found = lists(what_to_publish(TODAY, sessions))

    assert found == {
        "create": [an_id(5)],
        "update": [an_id(4)],
        "unchanged": [an_id(1)],
        "cannot": [],
        "remove": [an_id(2), an_id(6)],
    }
    every = [one for listed in found.values() for one in listed]
    assert len(every) == len(set(every))


# --- what is sent is what was counted ----------------------------------------------------


def test_a_session_to_send_carries_its_event_and_that_events_hash() -> None:
    first, second = stored(1, TODAY), stored(2, LAST_DAY, published="stale")

    publish = what_to_publish(TODAY, [first, second])

    for entry, one in ((publish.create[0], first), (publish.update[0], second)):
        assert entry.stored == one
        assert entry.event == event_for(one.id, one.title, one.session)
        assert entry.hash == sent_hash(entry.event)


# --- all of it together -------------------------------------------------------------------


def test_each_session_is_in_one_list_at_most_and_each_list_by_day_start_and_id() -> None:
    sessions = [
        # Given out of order on purpose.
        stored(12, DAY_AFTER),
        stored(11, date(2026, 11, 30), newest=False, published="same"),
        stored(10, LAST_DAY, published="same"),
        stored(9, TODAY + timedelta(days=3), two_kinds=True),
        stored(8, TODAY, start=time(7, 0), published="stale"),
        stored(7, date(2026, 12, 20), newest=False, published="stale"),
        stored(6, DAY_BEFORE),
        stored(5, TODAY, start=time(18, 0), newest=False),
        stored(4, TODAY + timedelta(days=1), start=time(6, 0)),
        stored(3, TODAY, start=time(18, 0)),
        stored(2, TODAY, start=time(7, 0)),
        # The same day and start as 2: the id comes after.
        stored(13, TODAY, start=time(7, 0)),
        stored(1, TODAY, start=time(7, 0), published="same"),
    ]

    found = lists(what_to_publish(TODAY, sessions))

    assert found == {
        "create": [an_id(2), an_id(13), an_id(3), an_id(4)],
        "update": [an_id(8)],
        "unchanged": [an_id(1), an_id(10)],
        "cannot": [an_id(9)],
        # 30 November before 20 December.
        "remove": [an_id(11), an_id(7)],
    }
    every = [one for listed in found.values() for one in listed]
    assert len(every) == len(set(every))


# --- publishing the same plan twice (spec 11.2) -------------------------------------------


@st.composite
def stored_sets(draw: st.DrawFn) -> tuple[date, list[StoredSession]]:
    """Any today, and up to ten made-up stored sessions around it.

    Each is on a day from ten days before today to 24 after, so some are gone
    by, some in the window and some after it; of the newest plan of its week or
    not; standing or not (skipped or deleted); and not published, published
    with its own event's hash, or published with another hash. A ride, a run or
    a swim. Some rides have steps of both target kinds, and so no event.
    """
    today = draw(st.dates(date(2026, 1, 1), date(2028, 12, 31)))
    days = [today + timedelta(days=offset) for offset in range(-10, 25)]
    found: list[StoredSession] = []
    for number in range(draw(st.integers(0, 10))):
        session = draw(sessions(days))
        title = f"Made-up ride {number}"
        state = draw(st.sampled_from(("not published", "same", "stale")))
        event = event_for(an_id(number), title, session)
        hash_sent: str | None = None
        if state == "same":
            hash_sent = sent_hash(event) if event is not None else STALE_HASH
        elif state == "stale":
            hash_sent = STALE_HASH
        found.append(
            StoredSession(
                id=an_id(number),
                title=title,
                session=session,
                newest=draw(st.booleans()),
                remote_event_id=None if hash_sent is None else EVENT_ID + number,
                published_hash=hash_sent,
                # Drawn last, so every other value is drawn as before it was added.
                stands=draw(st.booleans()),
            )
        )
    return today, found


def applied(publish: Publish, sessions: list[StoredSession]) -> list[StoredSession]:
    """The sessions once a publish has done what `publish` says, as the run stores it.

    What was created or updated holds an event id and the hash sent; what was
    removed holds neither; everything else is as it was.
    """
    after = {one.id: one for one in sessions}
    for number, sent in enumerate(publish.create + publish.update):
        after[sent.stored.id] = replace(
            sent.stored, remote_event_id=EVENT_ID + 1_000 + number, published_hash=sent.hash
        )
    for gone in publish.remove:
        after[gone.id] = replace(gone, remote_event_id=None, published_hash=None)
    return list(after.values())


@given(stored_sets())
def test_once_a_publish_is_applied_asking_again_gives_nothing_to_send_or_remove(
    drawn: tuple[date, list[StoredSession]],
) -> None:
    today, sessions = drawn

    again = what_to_publish(today, applied(what_to_publish(today, sessions), sessions))

    assert (again.create, again.update, again.remove) == ((), (), ())


@given(sessions([TODAY]))
def test_an_event_is_none_exactly_when_the_workout_text_is_refused(
    session: PlannedSession,
) -> None:
    # A ride, a run or a swim, against any of its sport's anchors: `event_for` never
    # raises, and has no event exactly when the text is refused.
    try:
        workout_text(session)
    except ValueError:
        refused = True
    else:
        refused = False

    event = event_for(an_id(1), "Made-up session", session)

    assert (event is None) is refused


# --- bricks (the brick step of stage 3) ------------------------------------------------------


def test_the_legs_of_a_brick_are_each_decided_as_their_own_event() -> None:
    # A ride and then a run, back to back on one day: two legs of a brick. The
    # publisher is not told of bricks; each leg is an ordinary session.
    ride = replace(a_session(TODAY, time(7, 0)), brick=1)
    run = PlannedSession(
        day=TODAY,
        start=time(8, 0),
        sport="run",
        environment="outdoor",
        template_id="made_up_easy_run",
        level=None,
        key=False,
        reason="fill",
        category="low",
        steps=(step(1_200, anchor="threshold_pace", range=(0.75, 0.85), resolved=(318, 360)),),
        load=20.0,
        snapshot=replace(SNAPSHOT, threshold_pace=270.0),
        brick=2,
    )
    legs = [
        StoredSession(
            id=an_id(number),
            title=f"Made-up leg {number}",
            session=one,
            newest=True,
            stands=True,
            remote_event_id=None,
            published_hash=None,
        )
        for number, one in ((1, ride), (2, run))
    ]

    publish = what_to_publish(TODAY, legs)

    assert lists(publish) == only("create", 1, 2)
    first, second = publish.create
    assert (first.event.type, second.event.type) == ("Ride", "Run")
    assert (first.event.external_id, second.event.external_id) == (str(an_id(1)), str(an_id(2)))
    # The same event as the session's had it been no leg: its place in a brick
    # changes nothing sent, so no hash moves.
    for sent, one in zip(publish.create, (ride, run), strict=True):
        assert sent.event == event_for(sent.stored.id, sent.stored.title, replace(one, brick=None))


# --- an overwrite asked (step 21 of stage 3) ---------------------------------------------------


def test_a_published_session_with_the_same_hash_and_an_overwrite_asked_is_updated() -> None:
    same = replace(stored(1, TODAY, published="same"), overwrite=True)

    publish = what_to_publish(TODAY, [same])

    assert lists(publish) == only("update", 1)
    # Its event is ours as we write it, so its hash is the one stored.
    (sent,) = publish.update
    assert sent.hash == same.published_hash


def test_an_overwrite_asked_of_a_session_no_publish_sends_changes_nothing() -> None:
    # Of an earlier plan, not standing, the day before the window, the day after it.
    sessions = [
        replace(stored(1, TODAY, newest=False, published="same"), overwrite=True),
        replace(stored(2, TODAY, stands=False, published="same"), overwrite=True),
        replace(stored(3, DAY_BEFORE, published="same"), overwrite=True),
        replace(stored(4, DAY_AFTER, published="same"), overwrite=True),
    ]

    assert lists(what_to_publish(TODAY, sessions)) == only("remove", 1, 2)


def test_a_publish_sends_a_session_of_the_newest_plan_standing_from_today_to_today_plus_13() -> (
    None
):
    assert sent_by_a_publish(TODAY, newest=True, stands=True, day=TODAY) is True
    assert sent_by_a_publish(TODAY, newest=True, stands=True, day=LAST_DAY) is True
    assert sent_by_a_publish(TODAY, newest=True, stands=True, day=DAY_BEFORE) is False
    assert sent_by_a_publish(TODAY, newest=True, stands=True, day=DAY_AFTER) is False
    assert sent_by_a_publish(TODAY, newest=False, stands=True, day=TODAY) is False
    assert sent_by_a_publish(TODAY, newest=True, stands=False, day=TODAY) is False


def _order(one: StoredSession) -> tuple[date, int, uuid.UUID]:
    return one.session.day, one.session.start_seconds, one.id


@given(stored_sets(), st.data())
def test_an_overwrite_moves_only_an_unchanged_session_to_update(
    drawn: tuple[date, list[StoredSession]], data: st.DataObject
) -> None:
    # The sessions of `stored_sets`, drawn as before; then, last, whether the athlete
    # asked an overwrite of each, which a session of any state may hold.
    today, sessions = drawn
    asked = [data.draw(st.booleans()) for _ in sessions]
    with_overwrite = [
        replace(one, overwrite=flag) for one, flag in zip(sessions, asked, strict=True)
    ]
    flagged = {one.id for one, flag in zip(sessions, asked, strict=True) if flag}

    before = what_to_publish(today, sessions)
    after = what_to_publish(today, with_overwrite)

    # With none asked, the answer is exactly what it was.
    if not flagged:
        assert after == before
    assert ids(after.create) == ids(before.create)
    assert ids(after.cannot) == ids(before.cannot)
    assert ids(after.remove) == ids(before.remove)
    assert ids(after.unchanged) == [one.id for one in before.unchanged if one.id not in flagged]
    moved = [one for one in before.unchanged if one.id in flagged]
    assert ids(after.update) == [
        one.id for one in sorted([sent.stored for sent in before.update] + moved, key=_order)
    ]
    # What is sent is the same event and hash either way.
    sent_before = {sent.stored.id: (sent.event, sent.hash) for sent in before.update}
    for sent in after.update:
        if sent.stored.id in sent_before:
            assert (sent.event, sent.hash) == sent_before[sent.stored.id]
        else:
            assert sent.hash == sent.stored.published_hash


# --- the name it is sent under (step 13 of the languages) ----------------------------------------


def named(one: StoredSession, name: str) -> StoredSession:
    return replace(one, name=name)


def test_a_session_with_a_name_is_sent_under_it_and_keeps_its_title() -> None:
    one = named(stored(1, TODAY), "Pedal inventado 1")

    (sent,) = what_to_publish(TODAY, [one]).create

    assert sent.event.name == "Pedal inventado 1"
    assert sent.stored.title == "Made-up ride 1"
    assert sent.hash == sent_hash(sent.event)
    # Nothing else of the event is another's.
    unnamed = event_for(an_id(1), "Made-up ride 1", one.session)
    assert unnamed is not None
    assert sent.event == unnamed.model_copy(update={"name": "Pedal inventado 1"})


def test_a_name_that_is_the_title_changes_no_hash() -> None:
    one = stored(1, TODAY, published="same")

    assert as_stored(one.title) == one.title
    assert lists(what_to_publish(TODAY, [named(one, as_stored(one.title))])) == only("unchanged", 1)


def test_a_published_session_named_otherwise_is_updated_until_it_is_sent_so() -> None:
    renamed = named(stored(1, TODAY, published="same"), "Pedal inventado 1")
    same = stored(2, TODAY, published="same")

    publish = what_to_publish(TODAY, [renamed, same])

    assert (ids(publish.update), ids(publish.unchanged)) == ([an_id(1)], [an_id(2)])
    after = applied(publish, [renamed, same])
    assert lists(what_to_publish(TODAY, after)) == only("unchanged", 1, 2)
    # Named as before again, once sent under the other name, it is sent again.
    back = [replace(one, name=None) for one in after]
    assert lists(what_to_publish(TODAY, back))["update"] == [an_id(1)]
