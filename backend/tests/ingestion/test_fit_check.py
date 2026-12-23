"""The check of our FIT reader, `app.ingestion.fit_check`, against the stand-in.

Every activity is made up (`both_sides.py`), its file and its streams from the same numbers.
No test reaches Intervals.icu: the way there is refused in every test (`tests/conftest.py`).
"""

import gzip
import io
import logging
import re
import zipfile
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest

from app.ingestion import fit, fit_check
from app.ingestion.fit import read_fit
from app.ingestion.intervals import IntervalsClient
from app.publishing import probe
from tests.ingestion import fit_files
from tests.ingestion.both_sides import BothSides, ride, run, swim
from tests.ingestion.fake import FakeIntervals

# Midnight has passed in Lisbon, an hour ahead of UTC in May, and not in UTC.
NOW = datetime(2026, 5, 19, 23, 30, tzinfo=UTC)
KEY = "made-up-fit-check-key-9d2e"
ATHLETE = {"id": "i555444", "name": "Invented Athlete", "timezone": "Europe/Lisbon"}
STUB = {"id": "i111222", "start_date_local": "2026-05-09T10:00:00", "source": "STRAVA"}

SPORTS = ("bike", "run", "swim", "other")
A_TRANSITION = {**ride().listed, "id": "i987699", "type": "Transition"}
CUT = {"error": "Invented text about resting HR 47"}


class Outcome:
    def __init__(self, code: int, out: str, err: str) -> None:
        self.code = code
        self.out = out
        self.err = err
        self.lines = out.splitlines()

    def after(self, label: str) -> str:
        """What stands after `label: `, on the one line that begins with it."""
        (found,) = [line for line in self.lines if line.strip().startswith(f"{label}: ")]
        return found.strip().removeprefix(f"{label}: ")

    def under(self, label: str) -> str:
        """The line below the one that begins with `label: `: how its misses go."""
        (at,) = [n for n, line in enumerate(self.lines) if line.strip().startswith(f"{label}: ")]
        return self.lines[at + 1].strip()

    def counts(self, label: str) -> list[str]:
        """What a line says of bike, run, swim and other, in that order."""
        parts = self.after(label).split(", ")
        assert [part.split(" ", 1)[0] for part in parts] == list(SPORTS), label
        return [part.split(" ", 1)[1] for part in parts]


class Check:
    """The command with everything given to it, and the stand-in's replies queued in order."""

    def __init__(self, server: FakeIntervals, client: IntervalsClient) -> None:
        self.server = server
        self.client = client
        self.keys: list[str] = []

    def listing(self, *listed: dict[str, Any]) -> Check:
        self.server.reply(ATHLETE)
        self.server.reply(list(listed))
        return self

    def answering(self, *activities: BothSides) -> Check:
        """The list, and each activity's file, streams and, for a pool swim, intervals."""
        self.listing(*(activity.listed for activity in activities))
        for activity in activities:
            self.replies_of(activity)
        return self

    def replies_of(self, activity: BothSides) -> Check:
        self.server.reply(content=activity.file)
        self.server.reply(activity.streams)
        if activity.listed["type"] == "Swim":
            self.server.reply(activity.intervals)
        return self

    def _connect(self, api_key: str) -> IntervalsClient:
        self.keys.append(api_key)
        return self.client

    def run(self, *argv: str) -> Outcome:
        out, err = io.StringIO(), io.StringIO()
        code = fit_check.main(
            list(argv), connect=self._connect, clock=lambda: NOW, out=out, err=err
        )
        return Outcome(code, out.getvalue(), err.getvalue())


@pytest.fixture
def check(server: FakeIntervals, client: IntervalsClient, monkeypatch: pytest.MonkeyPatch) -> Check:
    monkeypatch.setenv("INTERVALS_API_KEY", KEY)
    return Check(server, client)


def zipped(name: str, data: bytes) -> bytes:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        archive.writestr(name, data)
    return packed.getvalue()


# --- a whole run --------------------------------------------------------------------------------


def test_a_run_of_the_check_says_what_agrees(check: Check) -> None:
    by_a_watch = {"source": "INVENTED_WATCH"}
    first = ride().saying(**by_a_watch)
    packed = replace(run().saying(**by_a_watch), file=gzip.compress(run().file))
    another = replace(
        ride().saying(**by_a_watch, id="i987657", type="VirtualRide", trainer=True, icu_ftp=None),
        file=zipped("x.fit", ride().file),
    )
    check.listing(first.listed, STUB, packed.listed, A_TRANSITION, swim().listed, another.listed)
    for activity in (first, packed, swim(), another):
        check.replies_of(activity)

    outcome = check.run()

    assert outcome.code == 0
    assert outcome.out == EXPECTED
    # How far it is, apart from the result.
    assert re.findall(r"\d+ of \d+", outcome.err) == ["1 of 4", "2 of 4", "3 of 4", "4 of 4"]


EXPECTED = """\
Our reader of FIT files against Intervals.icu, the last 90 days: counts only
Activities in the period: 6, of which empty records passed over: 1
Transitions set aside, since our reader leaves them out: 1
Files, by their first bytes:
  FIT: bike 1, run 0, swim 1, other 0
  gzip: bike 0, run 1, swim 0, other 0
  ZIP: bike 1, run 0, swim 0, other 0
  other format: bike 0, run 0, swim 0, other 0
  none given: bike 0, run 0, swim 0, other 0
Files given, of those asked, by source: INVENTED_WATCH 3 of 3, none 1 of 1
Files of another format, by Intervals.icu's file_type: none
Files our reader read: bike 2, run 1, swim 1, other 0
Files our reader refused, by form and reason: none
Files with more than one recording: 0
Refused by Intervals.icu: none
Not answered by Intervals.icu: none
Replies of Intervals.icu that could not be read: none
Failures of our own, by kind: none
Agree, of those compared, by Intervals.icu's sport:
  start within 2 seconds: bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  local day: bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  sport: bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  type: bike 1 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  indoors: bike 1 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  measured power: bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  distance within 1%: bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  elapsed time within 2 seconds, the session's: bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  elapsed time within 2 seconds, first to last sample: \
bike 2 of 2, run 1 of 1, swim 0 of 1, other 0 of 0
    misses: swim 1 shorter by up to 5%
  elapsed time within 2 seconds, session start to last sample: \
bike 2 of 2, run 1 of 1, swim 0 of 1, other 0 of 0
    misses: swim 1 shorter by up to 5%
  Intervals.icu's elapsed time within 2 seconds, its own last sample: \
bike 2 of 2, run 1 of 1, swim 0 of 1, other 0 of 0
    misses: swim 1 shorter by up to 5%
  moving time within 2 seconds or 1%, the watch's running time: \
bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  moving time within 2 seconds or 1%, the watch's moving time: \
bike 2 of 2, run 0 of 0, swim 0 of 0, other 0 of 0
  moving time within 2 seconds or 1%, the time the distance grew: \
bike 2 of 2, run 1 of 1, swim 0 of 1, other 0 of 0
    misses: swim 1 shorter by more than 5%
  moving time within 2 seconds or 1%, the time at 0.05 m/s or more, a step at most 10 seconds: \
bike 2 of 2, run 1 of 1, swim 0 of 1, other 0 of 0
    misses: swim 1 shorter by more than 5%
  moving time within 2 seconds or 1%, the time at 0.05 m/s or more, long steps left out: \
bike 2 of 2, run 1 of 1, swim 0 of 1, other 0 of 0
    misses: swim 1 shorter by more than 5%
  moving time within 2 seconds or 1%, the lengths swum, their running time: \
bike 0 of 0, run 0 of 0, swim 0 of 1, other 0 of 0
    misses: swim 1 shorter by more than 5%
  moving time within 2 seconds or 1%, the lengths swum, their elapsed time: \
bike 0 of 0, run 0 of 0, swim 0 of 1, other 0 of 0
    misses: swim 1 shorter by more than 5%
  moving time within 2 seconds or 1%, the work laps, their running time: \
bike 0 of 0, run 0 of 0, swim 0 of 1, other 0 of 0
    misses: swim 1 shorter by more than 5%
  moving time within 2 seconds or 1%, the work laps, their elapsed time: \
bike 0 of 0, run 0 of 0, swim 0 of 1, other 0 of 0
    misses: swim 1 shorter by more than 5%
  Intervals.icu's moving time within 2 seconds or 1%, its own samples, \
the time at 0.05 m/s or more, a step at most 10 seconds: \
bike 2 of 2, run 1 of 1, swim 0 of 1, other 0 of 0
    misses: swim 1 shorter by more than 5%
  Intervals.icu's moving time within 2 seconds or 1%, its own samples, \
the time at 0.05 m/s or more, long steps left out: \
bike 2 of 2, run 1 of 1, swim 0 of 1, other 0 of 0
    misses: swim 1 shorter by more than 5%
  number of samples within 1%: bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  mean power within 1%: bike 2 of 2, run 0 of 0, swim 0 of 0, other 0 of 0
  mean heart_rate within 1%: bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  mean cadence within 1%: bike 2 of 2, run 0 of 0, swim 1 of 1, other 0 of 0
  mean speed within 1%: bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  mean distance within 1%: bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  mean altitude within 1%: bike 2 of 2, run 1 of 1, swim 0 of 0, other 0 of 0
  mean cadence within 1%, the file's doubled: bike 0 of 2, run 0 of 0, swim 0 of 1, other 0 of 0
  mean cadence within 1%, the file's halved: bike 0 of 2, run 0 of 0, swim 0 of 1, other 0 of 0
  load from power or pace, the watch's running time: \
bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  load from power or pace, the watch's moving time: \
bike 2 of 2, run 0 of 0, swim 0 of 0, other 0 of 0
  load from power or pace, the time the distance grew: \
bike 2 of 2, run 1 of 1, swim 0 of 1, other 0 of 0
  load from power or pace, the time at 0.05 m/s or more, a step at most 10 seconds: \
bike 2 of 2, run 1 of 1, swim 0 of 1, other 0 of 0
  load from power or pace, the time at 0.05 m/s or more, long steps left out: \
bike 2 of 2, run 1 of 1, swim 0 of 1, other 0 of 0
  load from power or pace, the lengths swum, their running time: \
bike 0 of 0, run 0 of 0, swim 0 of 1, other 0 of 0
  load from power or pace, the lengths swum, their elapsed time: \
bike 0 of 0, run 0 of 0, swim 0 of 1, other 0 of 0
  load from power or pace, the work laps, their running time: \
bike 0 of 0, run 0 of 0, swim 0 of 1, other 0 of 0
  load from power or pace, the work laps, their elapsed time: \
bike 0 of 0, run 0 of 0, swim 0 of 1, other 0 of 0
  load from heart rate, by both weightings: bike 2 of 2, run 1 of 1, swim 1 of 1, other 0 of 0
  a pool swim's number of laps: bike 0 of 0, run 0 of 0, swim 1 of 1, other 0 of 0
  a pool swim's number of work laps: bike 0 of 0, run 0 of 0, swim 1 of 1, other 0 of 0
  its work laps' distances within 1 m: bike 0 of 0, run 0 of 0, swim 1 of 1, other 0 of 0
  its work laps' moving times within 1 second, the lap's running time: \
bike 0 of 0, run 0 of 0, swim 1 of 1, other 0 of 0
    lap by lap: swim 3 within 1 second
  its work laps' moving times within 1 second, the lap's elapsed time: \
bike 0 of 0, run 0 of 0, swim 1 of 1, other 0 of 0
    lap by lap: swim 3 within 1 second
  its work laps' moving times within 1 second, its swum lengths' running time: \
bike 0 of 0, run 0 of 0, swim 1 of 1, other 0 of 0
    lap by lap: swim 3 within 1 second
  its work laps' moving times within 1 second, its swum lengths' elapsed time: \
bike 0 of 0, run 0 of 0, swim 1 of 1, other 0 of 0
    lap by lap: swim 3 within 1 second
  its work laps' elapsed times within 1 second, the lap's elapsed time: \
bike 0 of 0, run 0 of 0, swim 1 of 1, other 0 of 0
    lap by lap: swim 3 within 1 second
Ways to count a time that nothing could be compared on, their lines left out: 0
Files that have each time, those that no file has left out:
  the watch's running time: bike 2, run 1, swim 1, other 0
  the watch's moving time: bike 2, run 0, swim 0, other 0
  the time the distance grew: bike 2, run 1, swim 1, other 0
  the time at 0.05 m/s or more, a step at most 10 seconds: bike 2, run 1, swim 1, other 0
  the time at 0.05 m/s or more, long steps left out: bike 2, run 1, swim 1, other 0
  the lengths swum, their running time: bike 0, run 0, swim 1, other 0
  the lengths swum, their elapsed time: bike 0, run 0, swim 1, other 0
  the work laps, their running time: bike 0, run 0, swim 1, other 0
  the work laps, their elapsed time: bike 0, run 0, swim 1, other 0
Channels on one side only:
  time, in the streams only: bike 0, run 0, swim 0, other 0
  time, in the file only: bike 0, run 0, swim 0, other 0
  power, in the streams only: bike 0, run 0, swim 0, other 0
  power, in the file only: bike 0, run 0, swim 0, other 0
  heart_rate, in the streams only: bike 0, run 0, swim 0, other 0
  heart_rate, in the file only: bike 0, run 0, swim 0, other 0
  cadence, in the streams only: bike 0, run 0, swim 0, other 0
  cadence, in the file only: bike 0, run 0, swim 0, other 0
  speed, in the streams only: bike 0, run 0, swim 0, other 0
  speed, in the file only: bike 0, run 0, swim 0, other 0
  distance, in the streams only: bike 0, run 0, swim 0, other 0
  distance, in the file only: bike 0, run 0, swim 0, other 0
  altitude, in the streams only: bike 0, run 0, swim 0, other 0
  altitude, in the file only: bike 0, run 0, swim 0, other 0
Types that differ, Intervals.icu's -> the file's: VirtualRide -> Ride (cycling, road) 1
Indoors or outdoors where they differ, Intervals.icu's -> the file's: \
VirtualRide indoors -> Ride outdoors 1
Activities whose loads were compared on a made-up threshold, by its kind: \
FTP 1, threshold pace of a run 0, CSS 1, heart rates 1
Ran through: 4 of 4 activities
"""


def test_each_line_counts_what_does_not_agree(check: Check) -> None:
    late = ride().saying(start_date="2026-05-10T06:31:00Z", elapsed_time=2000)
    outcome = check.answering(late, ride()).run()

    elapsed = "elapsed time within 2 seconds, the session's"

    assert outcome.counts("start within 2 seconds") == ["1 of 2", "0 of 0", "0 of 0", "0 of 0"]
    assert outcome.counts(elapsed)[0] == "1 of 2"
    assert outcome.under(elapsed) == "misses: bike 1 shorter by more than 5%"
    assert outcome.counts("local day")[0] == "2 of 2"


def test_misses_are_counted_by_sport_and_size(check: Check) -> None:
    said = (1700, 1750, 1760, 1900)
    outcome = check.answering(
        *(ride().saying(moving_time=moving) for moving in said), run().saying(moving_time=1700)
    ).run()

    line = "moving time within 2 seconds or 1%, the watch's running time"
    assert outcome.counts(line) == ["0 of 4", "0 of 1", "0 of 0", "0 of 0"]
    assert outcome.under(line) == (
        "misses: bike 1 shorter by more than 5%, 2 longer by up to 5%, 1 longer by more than 5%;"
        " run 1 longer by more than 5%"
    )


def test_a_time_with_no_miss_says_nothing_under_it(check: Check) -> None:
    outcome = check.answering(ride()).run()

    assert not [line for line in outcome.lines if line.strip().startswith(("misses", "lap by"))]


def test_a_swims_laps_are_counted_one_by_one(check: Check) -> None:
    made = swim()
    assert made.intervals is not None
    laps = [dict(lap) for lap in made.intervals["icu_intervals"]]
    laps[4]["moving_time"] = 190
    outcome = check.answering(swim(), replace(made, intervals={"icu_intervals": laps})).run()

    line = "its work laps' moving times within 1 second, the lap's running time"
    assert outcome.counts(line)[2] == "1 of 2"
    assert outcome.under(line) == "lap by lap: swim 5 within 1 second, 1 shorter by up to 5%"


def test_a_way_to_count_time_that_nothing_could_be_compared_on_is_left_out(check: Check) -> None:
    outcome = check.answering(run()).run()

    # No moving time of the watch's own, and nothing of a pool: 5 ways to count the moving time,
    # as many loads, and the 5 ways to time a lap.
    left_out = "Ways to count a time that nothing could be compared on, their lines left out"
    assert outcome.after(left_out) == "15"
    assert "the watch's moving time" not in outcome.out
    assert "lengths" not in outcome.out
    # What is no way to count a time says that there was nothing.
    assert outcome.counts("a pool swim's number of laps") == ["0 of 0"] * 4


def test_a_transition_is_set_aside_and_nothing_is_asked_about_it(
    check: Check, server: FakeIntervals
) -> None:
    check.listing(A_TRANSITION, STUB, ride().listed)
    check.replies_of(ride())

    outcome = check.run()

    assert outcome.lines[1:3] == [
        "Activities in the period: 3, of which empty records passed over: 1",
        "Transitions set aside, since our reader leaves them out: 1",
    ]
    assert "i987699" not in "".join(request.url.path for request in server.requests)
    assert outcome.counts("start within 2 seconds") == ["1 of 1", "0 of 0", "0 of 0", "0 of 0"]
    assert outcome.lines[-1] == "Ran through: 1 of 1 activities"


def test_heart_rate_that_only_the_streams_have_is_counted(check: Check) -> None:
    # As of a strap that hands its heart rate to the watch after the swim.
    streams = [*ride().streams, {"type": "heartrate", "data": [140] * 1800}]
    without = fit_files.fit_file(
        [
            fit_files.file_id(),
            *(fit_files.record(second, power=200) for second in range(1800)),
            fit_files.session("cycling", total_timer_time=1800.0),
            fit_files.activity(),
        ]
    )
    outcome = check.answering(replace(ride(), file=without, streams=streams)).run()

    assert outcome.counts("heart_rate, in the streams only") == ["1", "0", "0", "0"]
    assert outcome.counts("heart_rate, in the file only") == ["0", "0", "0", "0"]
    assert outcome.counts("mean heart_rate within 1%")[0] == "0 of 0"


def test_an_activity_of_another_sport_is_counted_as_other(check: Check) -> None:
    outcome = check.answering(ride().saying(type="Kayaking")).run()

    assert outcome.counts("FIT") == ["0", "0", "0", "1"]
    assert outcome.counts("sport") == ["0 of 0", "0 of 0", "0 of 0", "0 of 1"]
    assert outcome.after("Types that differ, Intervals.icu's -> the file's") == (
        "Kayaking -> Ride (cycling, road) 1"
    )


def test_a_triathlon_is_held_against_the_sport_that_starts_nearest(check: Check) -> None:
    # Its ride begins fifteen seconds after the start.
    leg = replace(
        ride().saying(start_date="2026-05-10T06:30:16Z", elapsed_time=10, moving_time=10),
        file=fit_files.triathlon(),
        streams=[],
    )

    outcome = check.answering(leg).run()

    assert outcome.after("Files with more than one recording") == "1"
    assert outcome.counts("start within 2 seconds")[0] == "1 of 1"
    assert outcome.counts("sport")[0] == "1 of 1"
    assert outcome.counts("elapsed time within 2 seconds, the session's")[0] == "1 of 1"


# --- what is asked ------------------------------------------------------------------------------


def test_it_asks_for_each_activity_its_file_its_streams_and_a_pool_swims_intervals(
    check: Check, server: FakeIntervals
) -> None:
    check.answering(ride(), swim()).run()

    assert {request.method for request in server.requests} == {"GET"}
    assert [request.url.path.removeprefix("/api/v1") for request in server.requests] == [
        "/athlete/0",
        "/athlete/0/activities",
        "/activity/i987654/file",
        "/activity/i987654/streams",
        "/activity/i987656/file",
        "/activity/i987656/streams",
        "/activity/i987656/intervals",
    ]
    # 90 days before the athlete's today, which is the 20th.
    assert dict(server.requests[1].url.params) == {"oldest": "2026-02-19", "newest": "2026-05-20"}
    assert dict(server.requests[3].url.params) == {
        "types": "time,watts,heartrate,cadence,velocity_smooth,distance,altitude"
    }


def test_the_days_may_be_said(check: Check, server: FakeIntervals) -> None:
    outcome = check.listing().run("--days", "7")

    assert dict(server.requests[1].url.params) == {"oldest": "2026-05-13", "newest": "2026-05-20"}
    assert "the last 7 days" in outcome.lines[0]
    assert outcome.code == 0


@pytest.mark.parametrize("days", ["0", "-3", "many"])
def test_days_that_cannot_be_are_refused_before_anything_is_asked(
    check: Check, server: FakeIntervals, days: str
) -> None:
    assert check.run("--days", days).code == 2
    assert (check.keys, server.requests) == ([], [])


def test_files_are_counted_by_the_source_of_the_activity(
    check: Check, server: FakeIntervals
) -> None:
    listed = [
        ride().saying(source=source).listed
        for source in ("GARMIN_CONNECT", "ZWIFT", "GARMIN_CONNECT", "Invented Athlete's own")
    ]
    check.listing(*listed)
    server.reply(CUT, status=403)
    check.replies_of(ride())
    # Bytes came back, whatever our reader makes of them.
    server.reply(content=b"no FIT")
    server.reply(content=b"")

    outcome = check.run()

    assert outcome.after("Files given, of those asked, by source") == (
        "GARMIN_CONNECT 1 of 2, ZWIFT 1 of 1, not a plain name 0 of 1"
    )


# --- files that are not read --------------------------------------------------------------------


def test_an_activity_with_no_file_is_counted_and_nothing_more_is_asked_of_it(
    check: Check, server: FakeIntervals
) -> None:
    check.listing(ride().listed, run().listed)
    server.reply(CUT, status=404)
    check.replies_of(run())

    outcome = check.run()

    assert outcome.code == 0
    assert outcome.counts("none given") == ["1", "0", "0", "0"]
    assert outcome.after("Refused by Intervals.icu") == "file HTTP 404 1"
    assert outcome.counts("start within 2 seconds")[:2] == ["0 of 0", "1 of 1"]
    assert "/api/v1/activity/i987654/streams" not in [r.url.path for r in server.requests]


def test_an_empty_reply_is_no_file(check: Check, server: FakeIntervals) -> None:
    check.listing(ride().listed)
    server.reply(content=b"")

    outcome = check.run()

    assert outcome.counts("none given")[0] == "1"
    assert outcome.after("Files our reader refused, by form and reason") == "none"
    assert len(server.requests) == 3


def test_a_file_our_reader_refuses_is_counted_by_its_form_and_the_reason(
    check: Check, server: FakeIntervals
) -> None:
    tcx = b"<?xml version='1.0'?><TrainingCenterDatabase>Invented</TrainingCenterDatabase>"
    check.listing(
        ride().saying(file_type="tcx").listed,
        run().saying(file_type="invented file.gpx").listed,
        swim().listed,
        ride().listed,
    )
    server.reply(content=tcx)
    server.reply(content=tcx)
    server.reply(content=zipped("notes.txt", b"Invented"))
    server.reply(content=ride().file[:-9])

    outcome = check.run()

    assert outcome.code == 0
    assert outcome.counts("other format") == ["1", "1", "0", "0"]
    assert outcome.after("Files of another format, by Intervals.icu's file_type") == (
        "not a plain name 1, tcx 1"
    )
    at = outcome.lines.index("Files our reader refused, by form and reason:")
    assert outcome.lines[at + 1 : at + 4] == [
        "  FIT, damaged: bike 1, run 0, swim 0, other 0",
        "  ZIP, not_one_file: bike 0, run 0, swim 1, other 0",
        "  other, not_fit: bike 1, run 1, swim 0, other 0",
    ]
    assert outcome.counts("Files our reader read") == ["0", "0", "0", "0"]
    # Nothing to hold the streams against, so they are not asked.
    assert len(server.requests) == 6


def test_a_file_over_the_limit_is_a_reply_that_could_not_be_read(
    check: Check, server: FakeIntervals, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fit, "MAX_FILE_BYTES", 1000)
    check.listing(ride().listed)
    server.reply(content=ride().file)

    outcome = check.run()

    assert outcome.code == 0
    assert outcome.after("Replies of Intervals.icu that could not be read") == "file 1"
    assert outcome.counts("none given")[0] == "1"


@pytest.mark.parametrize(
    ("reply", "label", "said"),
    [
        ({"status": 404}, "Refused by Intervals.icu", "HTTP 404 1"),
        ({"status": 403}, "Refused by Intervals.icu", "HTTP 403 1"),
        ({"status": 503}, "Not answered by Intervals.icu", "HTTP 503 1"),
        ({"text": "not JSON 47"}, "Replies of Intervals.icu that could not be read", "1"),
    ],
)
@pytest.mark.parametrize("refused", ["streams", "intervals"])
def test_what_can_still_be_compared_is(
    check: Check,
    server: FakeIntervals,
    reply: dict[str, Any],
    label: str,
    said: str,
    refused: str,
) -> None:
    check.listing(swim().listed)
    server.reply(content=swim().file)
    if refused == "streams":
        server.reply(CUT, **reply)
        server.reply(swim().intervals)
    else:
        server.reply(swim().streams)
        server.reply(CUT, **reply)

    outcome = check.run()

    assert outcome.code == 0
    assert outcome.after(label) == f"{refused} {said}"
    assert outcome.counts("distance within 1%")[2] == "1 of 1"
    streams, laps = ("0 of 0", "1 of 1") if refused == "streams" else ("1 of 1", "0 of 0")
    assert outcome.counts("number of samples within 1%")[2] == streams
    assert outcome.counts("a pool swim's number of laps")[2] == laps


def test_a_failure_of_our_own_is_counted_by_its_kind_and_the_walk_goes_on(
    check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    def read(data: bytes, timezone: str) -> Any:
        if data == run().file:
            raise ZeroDivisionError("resting HR 47")
        return read_fit(data, timezone)

    monkeypatch.setattr("app.ingestion.fit_check.read_fit", read)
    check.listing(run().listed, ride().listed)
    check.server.reply(content=run().file)
    check.replies_of(ride())

    outcome = check.run()

    assert outcome.code == 0
    assert outcome.after("Failures of our own, by kind") == "reading ZeroDivisionError 1"
    assert outcome.counts("start within 2 seconds")[:2] == ["1 of 1", "0 of 0"]
    assert "47" not in outcome.out + outcome.err


def test_a_comparison_that_fails_is_counted_too(
    check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object) -> None:
        raise OverflowError("resting HR 47")

    monkeypatch.setattr("app.ingestion.fit_check.compare", fail)

    outcome = check.answering(ride()).run()

    assert outcome.code == 0
    assert outcome.after("Failures of our own, by kind") == "comparing OverflowError 1"
    # Read, all the same.
    assert outcome.counts("Files our reader read")[0] == "1"


# --- a run that stops ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("reply", "kind"),
    [
        ({"status": 401}, "IntervalsAuthError HTTP 401"),
        ({"status": 429}, "IntervalsRateLimited"),
    ],
)
@pytest.mark.parametrize("asked", ["file", "streams"])
def test_a_run_that_stops_half_way_says_what_it_had(
    check: Check, server: FakeIntervals, reply: dict[str, Any], kind: str, asked: str
) -> None:
    check.listing(ride().listed, run().listed, swim().listed)
    check.replies_of(ride())
    if asked == "streams":
        server.reply(content=run().file)
    server.reply(CUT, **reply)

    outcome = check.run()

    assert outcome.code == 1
    assert outcome.lines[-1] == (
        f"Stopped early: {kind}, asking for the {asked} of an activity, after 1 of 3 activities"
    )
    # The one it was at is counted nowhere.
    assert outcome.counts("FIT") == ["1", "0", "0", "0"]
    assert outcome.counts("start within 2 seconds") == ["1 of 1", "0 of 0", "0 of 0", "0 of 0"]
    assert outcome.after("Refused by Intervals.icu") == "none"


def test_files_refused_one_by_one_do_not_end_the_walk(check: Check, server: FakeIntervals) -> None:
    check.listing(*[ride().listed] * 4, run().listed)
    for _ in range(4):
        server.reply(CUT, status=403)
    check.replies_of(run())

    outcome = check.run()

    assert outcome.code == 0
    assert outcome.after("Refused by Intervals.icu") == "file HTTP 403 4"
    assert outcome.counts("none given") == ["4", "0", "0", "0"]
    assert outcome.counts("start within 2 seconds")[1] == "1 of 1"
    assert outcome.lines[-1] == "Ran through: 5 of 5 activities"


def test_three_activities_in_a_row_with_no_answer_end_the_walk(
    check: Check, server: FakeIntervals
) -> None:
    check.listing(*[ride().listed] * 5)
    server.fail_with(httpx2.ReadTimeout("resting HR 47"))
    # The file came and the streams did not: with no answer all the same.
    server.reply(content=ride().file)
    server.reply(CUT, status=500)
    server.reply(CUT, status=503)

    outcome = check.run()

    assert outcome.code == 1
    assert outcome.after("Not answered by Intervals.icu") == (
        "file HTTP 503 1, file ReadTimeout 1, streams HTTP 500 1"
    )
    # Each of the three is counted, and done.
    assert outcome.counts("none given")[0] == "2"
    assert outcome.counts("start within 2 seconds")[0] == "1 of 1"
    assert outcome.lines[-1] == (
        "Stopped early: IntervalsUnavailable HTTP 503, asking for the file of an activity,"
        " after 3 of 5 activities"
    )
    assert "47" not in outcome.out + outcome.err


@pytest.mark.parametrize("between", [200, 403])
def test_an_activity_that_was_answered_starts_the_count_again(
    check: Check, server: FakeIntervals, between: int
) -> None:
    check.listing(*[ride().listed] * 6)
    for place in range(6):
        if place != 2:
            server.reply(CUT, status=503)
        elif between == 200:
            check.replies_of(ride())
        else:
            # Refused is an answer.
            server.reply(CUT, status=between)

    outcome = check.run()

    # Two, an answer, and three: the last activity is reached, and nothing is left to stop.
    assert outcome.code == 0
    assert outcome.after("Not answered by Intervals.icu") == "file HTTP 503 5"
    assert outcome.lines[-1] == "Ran through: 6 of 6 activities"


@pytest.mark.parametrize("before", [0, 1])
def test_a_first_read_that_fails_ends_it(check: Check, server: FakeIntervals, before: int) -> None:
    if before:
        server.reply(ATHLETE)
    server.reply(CUT, status=503)

    outcome = check.run()

    what = ("the athlete", "the list of activities")[before]
    assert outcome.code == 1
    assert outcome.lines == [f"Could not read {what}: IntervalsUnavailable HTTP 503"]


@pytest.mark.parametrize("zone", [None, "Nowhere/Invented"])
def test_without_a_time_zone_it_says_so(
    check: Check, server: FakeIntervals, zone: str | None
) -> None:
    server.reply({**ATHLETE, "timezone": zone})

    outcome = check.run()

    assert (outcome.code, outcome.lines) == (1, [probe.NO_ZONE])
    assert len(server.requests) == 1


# --- the key ------------------------------------------------------------------------------------


def test_without_a_key_nothing_is_asked(check: Check, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INTERVALS_API_KEY")

    outcome = check.run()

    assert (outcome.code, outcome.lines, check.keys) == (2, [probe.NO_KEY], [])


def test_the_key_is_read_from_the_file_named(
    check: Check, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("INTERVALS_API_KEY")
    named = tmp_path / "keys"
    named.write_text(f"DATABASE_URL=not-a-url\nINTERVALS_API_KEY={KEY}\n")

    outcome = check.listing().run("--env-file", str(named))

    assert (outcome.code, check.keys) == (0, [KEY])


# --- what it never does -------------------------------------------------------------------------


def test_it_prints_counts_only(
    check: Check, server: FakeIntervals, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    odd = ride().saying(type="A ride to Nowhere", file_type="to Nowhere.fit")
    check.listing(odd.listed, run().listed, swim().listed, STUB, ride().listed)
    check.replies_of(odd)
    server.reply(content=run().file)
    server.reply(CUT, status=422)
    check.replies_of(swim())
    server.reply(CUT, status=500)

    outcome = check.run()

    assert outcome.code == 0
    # The library of the requests names each address it asks, at INFO, as for every command of
    # ours; nothing of ours is logged, and a run of the command shows no log.
    logged = "\n".join(r.getMessage() for r in caplog.records if not r.name.startswith("http"))
    said = "\n".join((outcome.out, outcome.err, logged))
    for private in (
        *(KEY, "Invented", "Nowhere", "invented", "Lisbon", "resting"),
        *("i555444", "i987", "i111222", "987654", "/activity"),
        *("2026", "05-10", "08:30", "06:30", "8:30"),
        # Distances, times, thresholds, an average, a lap.
        *("14400", "5400", "800", "1800", "1799", "815", "263", "171", "189", "173", "191"),
        *("47", "3.7", "233", "148", "157", "130", "400", "180", "185", "612", "412"),
        *(str(fit_files.LATITUDE), str(fit_files.LONGITUDE), str(fit_files.SERIAL_NUMBER)),
    ):
        assert private not in said, private


@pytest.mark.parametrize("module", ["fit_check", "fit_compare"])
def test_it_opens_no_database_and_builds_no_settings(module: str) -> None:
    source = (Path(fit_check.__file__).parent / f"{module}.py").read_text()

    for name in (
        *("app.db", "get_session", "create_engine", "Session", "DATABASE_URL"),
        *("get_settings", "Settings(", "app.settings"),
    ):
        assert name not in source, name


def test_no_test_can_build_a_real_client_through_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTERVALS_API_KEY", KEY)

    with pytest.raises(pytest.fail.Exception):
        fit_check.main([], out=io.StringIO(), err=io.StringIO())


def test_the_doc_of_the_command_names_its_way_to_be_run(
    capsys: pytest.CaptureFixture[str],
) -> None:
    describe: Callable[..., int] = fit_check.main

    assert describe(["--help"]) == 0
    assert "python -m app.ingestion.fit_check" in capsys.readouterr().out
