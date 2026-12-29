"""Whether a published event is still as it was sent, from sessions and events alone (spec 14.4).

Every session, id, event id, title and text here is made up. Today is Wednesday
2 December 2026: the window runs from it to today + 13, Tuesday 15 December,
both included. The sessions are those of `test_decide.py`: a ride on the
trainer at 18:00 of one step of an hour at 56-75%, whose text is
`- 1h 56-75%`, titled `Made-up ride <number>`.
"""

import hashlib
import uuid
from dataclasses import replace
from datetime import date
from typing import Any, get_args

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.api.planned import DriftField
from app.ingestion.schemas import Event, EventToSend
from app.planner.model import PlannedSession
from app.publishing.decide import StoredSession
from app.publishing.drift import (
    FIELDS,
    Found,
    answer_kept,
    as_sent,
    compare,
    looked_at,
    what_differs,
)
from app.publishing.events import event_for, sent_hash
from tests.publishing.test_decide import (
    DAY_AFTER,
    DAY_BEFORE,
    EVENT_ID,
    LAST_DAY,
    TODAY,
    an_id,
    stored,
)
from tests.strategies import sessions

# 2 December + 7 days, inside the window.
NEXT_WEEK = date(2026, 12, 9)
# A made-up hash of an event as found.
FOUND_HASH = "1" * 64
ANOTHER_HASH = "2" * 64

# Left out of the event a test writes.
ABSENT = object()


def remote(number: int, day: date = TODAY, **changes: Any) -> Event:
    """The event of the session `stored(number, day, published="same")`, written by hand.

    It carries fields we never send, a uid, a colour and a load of Intervals.icu's,
    which are not looked at (pick 1). `changes` sets any field; `ABSENT` leaves one out.
    """
    fields: dict[str, Any] = {
        "id": EVENT_ID + number,
        "uid": "5e4d0000-0000-4000-8000-000000000001",
        "category": "WORKOUT",
        "start_date_local": f"{day.isoformat()}T18:00:00",
        "type": "Ride",
        "name": f"Made-up ride {number}",
        "description": "- 1h 56-75%",
        "indoor": True,
        "external_id": str(an_id(number)),
        "color": "#00ff00",
        "icu_training_load": 60,
    }
    fields.update(changes)
    return Event.model_validate(
        {name: value for name, value in fields.items() if value is not ABSENT}
    )


def ours(one: StoredSession) -> EventToSend:
    event = event_for(one.id, one.title, one.session)
    assert event is not None
    return event


def sha256(written: str) -> str:
    return hashlib.sha256(written.encode("utf-8")).hexdigest()


# --- as sent ---------------------------------------------------------------------------------


def test_an_event_as_sent_is_written_back_as_our_payload_and_found_as_sent() -> None:
    one = stored(1, TODAY, published="same")

    assert as_sent(remote(1)) == ours(one)
    assert compare(one, ours(one), [remote(1)]) is None
    assert what_differs(TODAY, [one], [remote(1)]) == {}


def test_the_hash_of_an_event_as_sent_is_that_of_its_seven_fields_written_as_we_write_them() -> (
    None
):
    # Keys sorted, no spare whitespace: the definition of `sent_hash`, written by hand.
    written = (
        '{"category":"WORKOUT","description":"- 1h 56-75%",'
        f'"external_id":"{an_id(1)}","indoor":true,"name":"Made-up ride 1",'
        '"start_date_local":"2026-12-02T18:00:00","type":"Ride"}'
    )
    one = stored(1, TODAY, published="same")

    written_back = as_sent(remote(1))

    assert written_back is not None
    assert sent_hash(written_back) == sha256(written) == one.published_hash


@pytest.mark.parametrize(
    ("change", "fields"),
    [
        ({"start_date_local": "2026-12-02T19:30:00"}, ("start",)),
        ({"type": "Run"}, ("sport",)),
        ({"name": "Invented title"}, ("title",)),
        ({"description": "- 50m 56-75%"}, ("text",)),
        ({"indoor": False}, ("indoor",)),
        ({"category": "NOTE"}, ("category",)),
    ],
)
def test_each_field_changed_alone_is_named(change: dict[str, Any], fields: tuple[str, ...]) -> None:
    one = stored(1, TODAY, published="same")

    found = compare(one, ours(one), [remote(1, **change)])

    assert found is not None
    assert (found.kind, found.fields) == ("differs", fields)
    assert found.remote_hash is not None
    assert found.remote_hash != one.published_hash


def test_a_changed_texts_hash_is_that_of_the_event_as_found() -> None:
    written = (
        '{"category":"WORKOUT","description":"- 50m 56-75%",'
        f'"external_id":"{an_id(1)}","indoor":true,"name":"Made-up ride 1",'
        '"start_date_local":"2026-12-02T18:00:00","type":"Ride"}'
    )
    one = stored(1, TODAY, published="same")

    found = compare(one, ours(one), [remote(1, description="- 50m 56-75%")])

    assert found == Found(kind="differs", fields=("text",), remote_hash=sha256(written))


def test_two_fields_changed_are_named_in_the_fixed_order() -> None:
    one = stored(1, TODAY, published="same")

    found = compare(
        one, ours(one), [remote(1, indoor=False, start_date_local="2026-12-02T07:00:00")]
    )

    assert found is not None
    assert found.fields == ("start", "indoor")
    assert FIELDS == ("start", "sport", "title", "text", "indoor", "category")


def test_a_start_moved_to_another_day_inside_the_window_is_named() -> None:
    one = stored(1, TODAY, published="same")

    found = what_differs(
        TODAY, [one], [remote(1, start_date_local=f"{NEXT_WEEK.isoformat()}T18:00:00")]
    )

    assert found == {
        an_id(1): Found(
            kind="differs",
            fields=("start",),
            remote_hash=sha256(
                '{"category":"WORKOUT","description":"- 1h 56-75%",'
                f'"external_id":"{an_id(1)}","indoor":true,"name":"Made-up ride 1",'
                '"start_date_local":"2026-12-09T18:00:00","type":"Ride"}'
            ),
        )
    }


def test_an_event_with_a_field_null_differs_and_is_hashed_from_its_seven_raw_values() -> None:
    one = stored(1, TODAY, published="same")
    event = remote(1, indoor=None)

    found = compare(one, ours(one), [event])

    assert as_sent(event) is None
    # The seven fields as the API gave them, null included, keys sorted.
    written = (
        '{"category":"WORKOUT","description":"- 1h 56-75%",'
        f'"external_id":"{an_id(1)}","indoor":null,"name":"Made-up ride 1",'
        '"start_date_local":"2026-12-02T18:00:00","type":"Ride"}'
    )
    assert found == Found(kind="differs", fields=("indoor",), remote_hash=sha256(written))


def test_an_event_with_a_field_left_out_differs_and_the_field_counts_as_null() -> None:
    one = stored(1, TODAY, published="same")

    found = compare(one, ours(one), [remote(1, description=ABSENT)])

    written = (
        '{"category":"WORKOUT","description":null,'
        f'"external_id":"{an_id(1)}","indoor":true,"name":"Made-up ride 1",'
        '"start_date_local":"2026-12-02T18:00:00","type":"Ride"}'
    )
    assert found == Found(kind="differs", fields=("text",), remote_hash=sha256(written))


def test_an_event_we_never_send_is_not_written_back() -> None:
    # A category other than WORKOUT, and a start with a zone.
    assert as_sent(remote(1, category="NOTE")) is None
    assert as_sent(remote(1, start_date_local="2026-12-02T18:00:00+01:00")) is None


def test_a_start_with_a_zone_is_named() -> None:
    one = stored(1, TODAY, published="same")

    found = compare(one, ours(one), [remote(1, start_date_local="2026-12-02T18:00:00+01:00")])

    assert found is not None
    assert found.fields == ("start",)


# --- missing ---------------------------------------------------------------------------------


def test_a_published_session_with_no_event_is_missing() -> None:
    one = stored(1, TODAY, published="same")
    # Another session's event, and one of the athlete's own with no external_id.
    others = [remote(2), remote(3, external_id=None)]

    assert compare(one, ours(one), []) == Found(kind="missing", fields=(), remote_hash=None)
    assert what_differs(TODAY, [one], others) == {
        an_id(1): Found(kind="missing", fields=(), remote_hash=None)
    }


# --- two events with one external_id ---------------------------------------------------------


def test_of_two_events_with_one_external_id_the_stored_ids_is_judged() -> None:
    one = stored(1, TODAY, published="same")
    # The first listed is another event, changed; the second has the stored id and is as sent.
    stranger = remote(1, id=EVENT_ID + 500, name="Invented copy")

    assert compare(one, ours(one), [stranger, remote(1)]) is None
    found = compare(
        one, ours(one), [remote(1, name="Invented title"), remote(1, id=EVENT_ID + 500)]
    )
    assert found is not None
    assert found.fields == ("title",)


def test_of_two_events_neither_with_the_stored_id_the_first_is_judged() -> None:
    one = stored(1, TODAY, published="same")
    first = remote(1, id=EVENT_ID + 500, name="Invented title")
    second = remote(1, id=EVENT_ID + 501)

    found = compare(one, ours(one), [first, second])

    assert found is not None
    assert found.fields == ("title",)
    # The other way round, the first is as sent.
    assert compare(one, ours(one), [second, first]) is None


# --- which sessions are looked at ------------------------------------------------------------


def test_only_published_standing_newest_sessions_of_the_window_as_last_sent_are_looked_at() -> None:
    looked = stored(1, TODAY, published="same")
    last_day = stored(2, LAST_DAY, published="same")
    not_looked = [
        stored(3, TODAY, published="stale"),  # a change of ours waiting
        stored(4, TODAY),  # not published
        stored(5, TODAY, published="same", stands=False),  # skipped or deleted
        stored(6, TODAY, published="same", newest=False),  # of an earlier plan
        stored(7, DAY_AFTER, published="same"),  # after the window
        stored(8, DAY_BEFORE, published="same"),  # gone by
        stored(9, TODAY, published="stale", two_kinds=True),  # no event
    ]
    every = [looked, last_day, *not_looked]

    assert looked_at(TODAY, every) == (looked, last_day)
    # No event at all for any of them: only the two looked at are missing.
    assert set(what_differs(TODAY, every, [])) == {an_id(1), an_id(2)}


def test_a_hash_that_differs_with_no_field_differing_cannot_be() -> None:
    # The caller hands an `ours` whose hash is the stored one; here it is not.
    one = stored(1, TODAY, published="stale")

    with pytest.raises(ValueError, match="no field differs"):
        compare(one, ours(stored(1, TODAY)), [remote(1)])


# --- the athlete's answer after a new look ---------------------------------------------------

DIFFERS = Found(kind="differs", fields=("text",), remote_hash=FOUND_HASH)
DIFFERS_AGAIN = Found(kind="differs", fields=("text",), remote_hash=ANOTHER_HASH)
MISSING = Found(kind="missing", fields=(), remote_hash=None)


@pytest.mark.parametrize(
    ("before", "found", "kept"),
    [
        # No answer stays none.
        (("differs", FOUND_HASH, None), DIFFERS, None),
        (("differs", FOUND_HASH, None), MISSING, None),
        # An overwrite stays until the session is sent, however it is found.
        (("differs", FOUND_HASH, "overwrite"), DIFFERS, "overwrite"),
        (("differs", FOUND_HASH, "overwrite"), DIFFERS_AGAIN, "overwrite"),
        (("differs", FOUND_HASH, "overwrite"), MISSING, "overwrite"),
        (("missing", None, "overwrite"), DIFFERS, "overwrite"),
        # An acknowledgement stays only while the kind and the hash are as they were.
        (("differs", FOUND_HASH, "acknowledged"), DIFFERS, "acknowledged"),
        (("missing", None, "acknowledged"), MISSING, "acknowledged"),
        (("differs", FOUND_HASH, "acknowledged"), DIFFERS_AGAIN, None),
        (("differs", FOUND_HASH, "acknowledged"), MISSING, None),
        (("missing", None, "acknowledged"), DIFFERS, None),
    ],
)
def test_the_answer_kept_after_a_new_look(
    before: tuple[str, str | None, str | None], found: Found, kept: str | None
) -> None:
    assert answer_kept(*before, found) == kept


# --- a property ------------------------------------------------------------------------------


@given(sessions([TODAY, LAST_DAY]), st.integers(min_value=1, max_value=2**40))
def test_an_event_read_back_as_our_payload_is_never_found_to_differ(
    session: PlannedSession, event_id: int
) -> None:
    # A ride, a run or a swim, against any of its sport's anchors: our own
    # payload, as the calendar would list it, is as sent.
    session_id = uuid.UUID("01900000-0000-7000-8000-0000000000aa")
    event = event_for(session_id, "Made-up session", session)
    if event is None:
        return
    one = StoredSession(
        id=session_id,
        title="Made-up session",
        session=session,
        newest=True,
        stands=True,
        remote_event_id=event_id,
        published_hash=sent_hash(event),
    )
    listed = Event.model_validate({"id": event_id, **event.to_payload()})

    assert as_sent(listed) == event
    assert what_differs(TODAY, [one], [listed]) == {}


def test_the_routes_name_the_fields_that_differ_as_the_comparison_does() -> None:
    # Step 21 of stage 3: the routes' type of a field that differs is written out
    # (`app.api.planned.DriftField`); it holds the codes of `FIELDS`, in its order.
    assert get_args(DriftField) == FIELDS


# --- the name it is sent under (step 13 of the languages) -----------------------------------------


def test_an_event_is_held_against_the_name_it_was_sent_under_not_the_title() -> None:
    name = "Pedal inventado 1"
    renamed = replace(stored(1, TODAY), name=name)
    event = renamed.event
    assert event is not None
    one = replace(renamed, remote_event_id=EVENT_ID + 1, published_hash=sent_hash(event))

    assert looked_at(TODAY, [one]) == (one,)
    assert what_differs(TODAY, [one], [remote(1, name=name)]) == {}
    # The English title there is an edit; a text changed is named alone.
    assert what_differs(TODAY, [one], [remote(1)])[one.id].fields == ("title",)
    changed = remote(1, name=name, description="- 50m 56-75%")
    assert what_differs(TODAY, [one], [changed])[one.id].fields == ("text",)
