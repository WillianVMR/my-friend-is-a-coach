"""The look at the calendar (`app/publishing/look.py`): what it reads, counts and never prints.

Every client here is connected to the stand-in calendar (`tests/ingestion/fake_calendar.py`);
the probe's own way to the real service fails any test of this package that reaches it
(`tests/publishing/conftest.py`), and the look goes through the same way. Every event,
name, id and key is made up. Our events are put on the calendar as a publish sends them:
`event_for` of sessions made from the shipped files, sent by a client of the test's own.
"""

import io
import re
import uuid
from collections.abc import Iterator
from datetime import date, datetime, time
from pathlib import Path

import httpx2
import pytest

from app.ingestion.intervals import IntervalsClient
from app.ingestion.schemas import EventToSend
from app.methodology.benchmark_rides import shipped
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.planner.model import PlannedSession, Snapshot
from app.planner.sessions import benchmark_session, fill_session, key_session
from app.publishing import decide, events, look, race, text
from app.publishing.events import event_for
from app.publishing.text import workout_text
from tests.ingestion import payloads
from tests.ingestion.fake_calendar import FakeCalendar, Fault
from tests.publishing.conftest import KEY, NOW

# --- the form of our text ----------------------------------------------------------------------

# Every threshold, made up: an FTP of 250 W and an LTHR of 160 bpm (the bike's), a
# threshold pace of 270 s/km, a CSS of 100 s/100 m and a run's LTHR of 170 bpm, so
# every template of the three files can be made.
EVERY = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=100.0, run_lthr=170.0)
DAY = date(2026, 12, 3)
START = time(18, 0)
SHIPPED = ("polarized_80_20.yaml", "pyramidal.yaml", "norwegian.yaml")
# Made-up lengths of an easy session: 30 minutes, 45 minutes, 1 hour 30 minutes, 2 hours
# and 1 hour 1 minute 1 second, the last so a text holds all three parts of a duration.
FILL_LENGTHS = (1_800, 2_700, 5_400, 7_200, 3_661)


def every_text_of(loaded: LoadedMethodology) -> Iterator[tuple[str, str]]:
    """Each template's text at every level, and each easy template's at every length above."""
    methodology = loaded.methodology
    for key in methodology.key_sessions.templates:
        levels = [None] if key.levels is None else list(range(len(key.levels)))
        for level in levels:
            session = key_session(key, level, day=DAY, start=START, snapshot=EVERY)
            yield f"{key.id} at level {level}", workout_text(session)
    for fill in methodology.fill_sessions.templates:
        for seconds in FILL_LENGTHS:
            session = fill_session(fill, seconds, day=DAY, start=START, snapshot=EVERY)
            yield f"{fill.id} of {seconds} s", workout_text(session)


@pytest.mark.parametrize("file_name", SHIPPED)
def test_every_text_written_for_a_shipped_file_fits_our_form(file_name: str) -> None:
    loaded = load_file(INSTALLED_DIR / file_name)
    written = list(every_text_of(loaded))

    assert written
    for where, workout in written:
        assert look.fits_our_text(workout) is True, where


def test_the_texts_above_hold_every_form_text_writes() -> None:
    # So the test above has met each: a ride by power and by heart rate, a run's pace, a
    # swim's by distance and by duration, a repeat, a heading, a blank line, all three parts.
    every = "\n".join(
        workout for name in SHIPPED for _, workout in every_text_of(load_file(INSTALLED_DIR / name))
    )
    for form in (
        r"^- \d+m \d+-\d+%$",
        r"^- \d+h \d+-\d+% LTHR$",
        r"/km Pace$",
        r"^- \d+mtr \S+/100m Pace$",
        r"^- \d+s \S+/100m Pace$",
        r"^\d+x$",
        r"^Warm-up$",
        r"^Cool-down$",
        r"^$",
        r"^- 1h1m1s ",
    ):
        assert re.search(form, every, re.M), form


A_RIDE = "Warm-up\n- 20m 56-75%\n\n4x\n- 4m 106-115%\n- 3m 45-55%\n\nCool-down\n- 15m 45-65%"


@pytest.mark.parametrize(
    "written",
    [
        # Each is A_RIDE, or a line of it, changed in one way text.py never writes.
        pytest.param("Ride easy and enjoy the view", id="a line of free words"),
        pytest.param("- 20m 200W", id="a unit our code never writes"),
        pytest.param("- 20m 56-75% ", id="trailing whitespace"),
        pytest.param(A_RIDE.replace("\n", "\r\n"), id="carriage returns"),
        pytest.param("", id="empty"),
        pytest.param(A_RIDE + "\n", id="a trailing newline"),
        pytest.param(A_RIDE.replace("\n\n4x", "\n\n\n4x"), id="two blank lines"),
        pytest.param("- 20m 75-56%", id="the high end first"),
        pytest.param("- 20m 75-75%", id="one end written twice"),
        pytest.param("- 20m 150-125w", id="the high end of the watts first"),
        pytest.param("- 20m 175-175w", id="one end of the watts written twice"),
        pytest.param("- 400mtr 175w", id="metres of a ride"),
        pytest.param("- 60m 56-75%", id="sixty minutes"),
        pytest.param("- 4:20/km-4:05/km Pace", id="no length"),
        pytest.param("- 4m 4:20/km-4:05/km Pace", id="the slower end first"),
        pytest.param("- 4m 4:05/km-4:20/100m Pace", id="two units"),
        pytest.param("- 400mtr 4:05/km-4:20/km Pace", id="metres of a run"),
        pytest.param("Warm-up\n- 20m 56-75%\n- 5m 75%", id="a heading over two steps"),
        pytest.param("4x", id="a repeat with no step"),
    ],
)
def test_a_text_our_code_never_writes_does_not_fit(written: str) -> None:
    assert look.fits_our_text(written) is False


def test_a_ride_a_run_and_a_swim_written_by_hand_fit() -> None:
    # Spec 14.3's forms, written out by hand.
    assert look.fits_our_text(A_RIDE) is True
    assert look.fits_our_text("- 2h 69-83% LTHR") is True
    assert look.fits_our_text("- 1h15m 5:07/km-5:46/km Pace") is True
    assert look.fits_our_text("- 3m 3:54/km Pace") is True
    # A benchmark ride, in watts (step B2).
    assert look.fits_our_text("Warm-up\n- 10m 125-150w\n\n- 1h 175w") is True


def test_the_text_of_the_benchmark_ride_fits_our_form() -> None:
    session = benchmark_session(shipped().ride, EVERY, day=DAY, start=START)

    assert look.fits_our_text(workout_text(session)) is True
    assert look.fits_our_text("8x\n- 100mtr 1:40/100m-1:43/100m Pace\n- 15s 1:48/100m Pace") is True


def test_the_forms_written_out_in_the_look_are_text_pys_and_events_pys() -> None:
    # Written out there because importing text.py or events.py loads the database code.
    assert (text.HEADINGS["warmup"], text.HEADINGS["cooldown"]) == (look.WARM_UP, look.COOL_DOWN)
    assert {name for name in text.HEADINGS.values() if name} == {look.WARM_UP, look.COOL_DOWN}
    assert set(look.PACE_UNITS) == set(text.PACE_UNITS.values())
    assert text.PACE_UNITS["css"] == look.SWIM_PACE_UNIT
    assert look.METRES == text.METRES
    assert set(events.TYPES.values()) == look.TYPE_NAMES
    assert look.LOOK_DAYS == decide.WINDOW_DAYS


# --- what is ours --------------------------------------------------------------------------


def test_ours_is_the_text_of_a_version_7_uuid() -> None:
    assert look.is_ours("019b0a3e-7c00-7001-8000-000000000001") is True
    # Version 4, upper case, no hyphens, another application's, none.
    assert look.is_ours("0b7c2e1a-3f4d-4a5b-8c6d-7e8f9a0b1c2d") is False
    assert look.is_ours("019B0A3E-7C00-7001-8000-000000000001") is False
    assert look.is_ours("019b0a3e7c0070018000000000000001") is False
    assert look.is_ours("made-up-app-12345") is False
    assert look.is_ours(None) is False


def test_a_race_leg_is_the_text_of_a_version_5_uuid_and_no_session_of_ours() -> None:
    leg = race.leg_external_id(uuid.UUID("019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d20"), 1)

    assert look.is_race_leg(leg) is True
    assert look.is_ours(leg) is False
    assert look.is_race_leg("019b0a3e-7c00-7001-8000-000000000001") is False
    assert look.is_race_leg(leg.upper()) is False
    assert look.is_race_leg(None) is False


# --- the command, against the stand-in calendar --------------------------------------------

# 15:00 UTC is 12:00 in São Paulo: today there is 2026-12-02, and 13 days later 2026-12-15.
TODAY = "2026-12-02"
LAST_DAY = "2026-12-15"

IDS = (
    "019b0a3e-7c00-7001-8000-000000000001",
    "019b0a3e-7c00-7002-8000-000000000002",
    "019b0a3e-7c00-7003-8000-000000000003",
)
TITLES = ("Invented ride title", "Invented run title", "Invented swim title")
OWN_NAME = "Invented note about a sore knee"
OWN_TEXT = "Invented text: the knee felt odd"
OTHER_APP_NAME = "Invented workout of another application"
CHANGED_LINE = "Invented line: felt strong"


@pytest.fixture(scope="module")
def polarized() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "polarized_80_20.yaml")


def our_sessions(polarized: LoadedMethodology) -> list[PlannedSession]:
    """A ride, a run and a swim on three days of the window, at made-up hours."""
    templates = {t.id: t for t in polarized.methodology.key_sessions.templates}
    made = []
    for template_id, day, hour in (
        ("bike_short_intervals", date(2026, 12, 3), 18),
        ("run_short_intervals", date(2026, 12, 5), 7),
        ("swim_short_intervals", date(2026, 12, 9), 6),
    ):
        made.append(
            key_session(templates[template_id], 0, day=day, start=time(hour), snapshot=EVERY)
        )
    return made


def our_events(polarized: LoadedMethodology) -> list[EventToSend]:
    sent = []
    for session_id, title, session in zip(IDS, TITLES, our_sessions(polarized), strict=True):
        event = event_for(uuid.UUID(session_id), title, session)
        assert event is not None
        sent.append(event)
    return sent


class Looked:
    """A stand-in calendar, and the look run against it with what it connected recorded."""

    def __init__(self, calendar: FakeCalendar) -> None:
        self.calendar = calendar
        self.connects: list[tuple[str, bool]] = []
        self.clients: list[IntervalsClient] = []
        self.output = ""
        self.read_from = 0

    def connect(self, api_key: str, writes: bool) -> IntervalsClient:
        self.connects.append((api_key, writes))
        client = IntervalsClient(
            api_key,
            transport=httpx2.MockTransport(self.calendar.handle),
            sleep=self.calendar.sleep,
            allow_writes=writes,
        )
        self.clients.append(client)
        return client

    def send(self, *sent: EventToSend) -> None:
        """Put events on the calendar as a publish sends them, with a client of the test's own."""
        with self.calendar.connect(allow_writes=True) as writer:
            for event in sent:
                writer.upsert_events([event], match="external_id")

    def run(self, *argv: str) -> int:
        self.read_from = len(self.calendar.requests)
        out = io.StringIO()
        code = look.main(
            list(argv), connect=self.connect, clock=lambda: NOW, sleep=_no_wait, out=out
        )
        self.output = out.getvalue()
        self.assert_nothing_personal()
        return code

    @property
    def lines(self) -> list[str]:
        return self.output.splitlines()

    def assert_nothing_personal(self) -> None:
        for event in self.calendar.events:
            start = str(event["start_date_local"])
            for private in (
                event["name"],
                event["description"],
                event["uid"],
                event["external_id"],
                start,
                start[:10],
                start[11:16],
            ):
                if private:
                    assert private not in self.output, private
            assert not re.search(rf"(?<![\w-]){event['id']}(?![\w-])", self.output), event["id"]
        for private in (payloads.ATHLETE["name"], payloads.ATHLETE["id"], KEY, TODAY, LAST_DAY):
            assert private not in self.output, private
        assert "Sao_Paulo" not in self.output


def _no_wait(seconds: float) -> None:
    pass


@pytest.fixture
def looked(monkeypatch: pytest.MonkeyPatch) -> Iterator[Looked]:
    monkeypatch.setenv("INTERVALS_API_KEY", KEY)
    made = Looked(FakeCalendar())
    # The athlete's own: a note, and a workout planned by hand.
    made.calendar.add(start_date_local="2026-12-04T00:00:00", name=OWN_NAME, description=OWN_TEXT)
    yield made
    assert made.calendar.violations == [], made.calendar.violations
    made.calendar.assert_own_events_untouched()


def counts(output: str) -> dict[str, int]:
    """Every count printed, by its label."""
    found = {}
    for line in output.splitlines():
        if match := re.fullmatch(r"\s*(?P<label>.+): (?P<number>[0-9]+)", line):
            found[match["label"]] = int(match["number"])
    return found


READ = "Events read in the 14 days from today"
WITH_ID = "with an external_id"
OURS = "of ours, an external_id that is a version 7 UUID"
LEGS = "of ours, a race day's leg, an external_id that is a version 5 UUID, held to nothing"
IN_FORM = (
    "category WORKOUT",
    "a type we send",
    "indoor a JSON boolean",
    "start_date_local written YYYY-MM-DDTHH:MM:SS, on a whole minute",
    "a name with no leading or trailing whitespace",
    "a description in the form of our workout text",
    "a description that ends with no whitespace",
)
CARRIAGE = "a description holding a carriage return"
SHARING = "sharing an external_id with another event read"
FIELDS = ("category", "start_date_local", "type", "name", "description", "indoor", "external_id")


def as_sent(read: int, with_id: int, ours: int, **changed: int) -> dict[str, int]:
    """The counts when every event of ours is as sent, with the ones a test changes."""
    expected = {READ: read, WITH_ID: with_id, OURS: ours, LEGS: 0, CARRIAGE: 0, SHARING: 0}
    expected |= dict.fromkeys(FIELDS, ours) | dict.fromkeys(IN_FORM, ours)
    return expected | changed


LACKS = "Fields we send that an event of ours lacks: "
ALL_IN_FORM = "Every event of ours came back in our form, in all of these counts."
NOT_ALL = "Not every event of ours came back in our form: see the counts above."
NONE_FOUND = (
    "No event of ours was found in the 14 days from today, so nothing can be said"
    " of the form ours come back in."
)


def test_it_reads_the_athlete_and_the_days_whole_with_a_client_that_cannot_write(
    looked: Looked,
) -> None:
    assert looked.run() == 0

    assert looked.connects == [(KEY, False)]
    assert [client.writes_allowed for client in looked.clients] == [False]
    asked = looked.calendar.requests[looked.read_from :]
    assert [(request.method, request.url.path) for request in asked] == [
        ("GET", "/api/v1/athlete/0"),
        ("GET", "/api/v1/athlete/0/events"),
    ]
    assert list(asked[1].url.params.multi_items()) == [("oldest", TODAY), ("newest", LAST_DAY)]
    assert looked.lines[0] == "A look at the calendar: two reads, and nothing is written."


def test_none_of_ours(looked: Looked) -> None:
    looked.calendar.add(
        start_date_local="2026-12-06T17:45:00",
        category="WORKOUT",
        type="Run",
        name="Invented easy run by the river",
        description="- 30m 70%",
    )

    assert looked.run() == 0

    assert counts(looked.output) == as_sent(2, 0, 0)
    assert looked.lines[-2] == LACKS + "none"
    assert looked.lines[-1] == NONE_FOUND


def test_ours_as_our_code_sends_them(looked: Looked, polarized: LoadedMethodology) -> None:
    looked.send(*our_events(polarized))

    assert looked.run() == 0

    assert counts(looked.output) == as_sent(4, 3, 3)
    assert looked.lines[-2] == LACKS + "none"
    assert looked.lines[-1] == ALL_IN_FORM


def test_one_with_a_changed_text(looked: Looked, polarized: LoadedMethodology) -> None:
    sent = our_events(polarized)
    looked.send(*sent)
    # Changed there: a line of free words after the steps, sent again under our external_id.
    changed = sent[1].model_copy(update={"description": f"{sent[1].description}\n\n{CHANGED_LINE}"})
    looked.send(changed)

    assert looked.run() == 0

    form = "a description in the form of our workout text"
    assert counts(looked.output) == as_sent(4, 3, 3, **{form: 2})
    assert looked.lines[-1] == NOT_ALL


def test_one_with_a_start_not_on_a_whole_minute(
    looked: Looked, polarized: LoadedMethodology
) -> None:
    sent = our_events(polarized)
    late = sent[0].model_copy(update={"start_date_local": datetime(2026, 12, 3, 18, 0, 30)})
    looked.send(late, *sent[1:])

    assert looked.run() == 0

    minute = "start_date_local written YYYY-MM-DDTHH:MM:SS, on a whole minute"
    assert counts(looked.output) == as_sent(4, 3, 3, **{minute: 2})
    assert looked.lines[-1] == NOT_ALL


def test_one_lacking_indoor(looked: Looked, polarized: LoadedMethodology) -> None:
    sent = our_events(polarized)
    # Sent with no indoor at all: the stand-in then holds it as null.
    looked.send(sent[0], sent[1], sent[2].model_copy(update={"indoor": None}))

    assert looked.run() == 0

    assert counts(looked.output) == as_sent(4, 3, 3, indoor=2, **{"indoor a JSON boolean": 2})
    assert looked.lines[-2] == LACKS + "indoor"
    assert looked.lines[-1] == NOT_ALL


def test_two_sharing_an_external_id(polarized: LoadedMethodology) -> None:
    # A calendar on which an upsert does not match on external_id: sent twice, the ride is
    # there twice.
    looked = Looked(FakeCalendar(upsert_matches_external_id=False))
    looked.calendar.add(start_date_local="2026-12-04T00:00:00", name=OWN_NAME)
    sent = our_events(polarized)
    looked.send(*sent, sent[0])

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("INTERVALS_API_KEY", KEY)
        assert looked.run() == 0

    assert counts(looked.output) == as_sent(5, 4, 4, **{SHARING: 2})
    assert looked.lines[-1] == NOT_ALL
    assert looked.calendar.violations == []


def test_a_race_leg_is_counted_on_its_own_line_and_held_to_nothing(
    looked: Looked, polarized: LoadedMethodology
) -> None:
    """A made-up leg of a made-up run, its text with a step in kilometres and a plain line
    no session's text has: counted as a leg, and the sessions still all in our form."""
    looked.send(*our_events(polarized))
    looked.send(
        EventToSend(
            category="WORKOUT",
            start_date_local=datetime(2026, 12, 9, 7, 0),
            type="Run",
            name="Made-up Riverside 10K · Run",
            description="- 10km 4:40-4:50/km Pace\n\nTime at this range: 46m40s to 48m20s",
            indoor=False,
            external_id=race.leg_external_id(uuid.UUID("019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d21"), 1),
        )
    )

    assert looked.run() == 0

    assert counts(looked.output) == as_sent(5, 4, 3, **{LEGS: 1})
    assert looked.lines[-1] == ALL_IN_FORM


def test_another_applications_external_id_is_not_ours(
    looked: Looked, polarized: LoadedMethodology
) -> None:
    looked.send(*our_events(polarized))
    looked.calendar.add(
        start_date_local="2026-12-07T06:30:00",
        category="WORKOUT",
        type="Ride",
        name=OTHER_APP_NAME,
        external_id="made-up-app-12345",
        oauth_client_id=77,
    )
    looked.calendar.add(
        start_date_local="2026-12-08T06:30:00",
        category="WORKOUT",
        type="Ride",
        name=OTHER_APP_NAME,
        external_id="0b7c2e1a-3f4d-4a5b-8c6d-7e8f9a0b1c2d",
        oauth_client_id=77,
    )

    assert looked.run() == 0

    assert counts(looked.output) == as_sent(6, 5, 3)
    assert looked.lines[-1] == ALL_IN_FORM


def test_every_line_it_can_print_when_it_reads(
    looked: Looked, polarized: LoadedMethodology
) -> None:
    looked.send(*our_events(polarized))

    looked.run()

    assert looked.lines == [
        "A look at the calendar: two reads, and nothing is written.",
        "Events read in the 14 days from today: 4",
        "  with an external_id: 3",
        "  of ours, an external_id that is a version 7 UUID: 3",
        "  of ours, a race day's leg, an external_id that is a version 5 UUID, held to nothing: 0",
        "Of ours, how many carry each field we send, with a value that is not null:",
        "  category: 3",
        "  start_date_local: 3",
        "  type: 3",
        "  name: 3",
        "  description: 3",
        "  indoor: 3",
        "  external_id: 3",
        "Of ours, how many hold it in our form:",
        "  category WORKOUT: 3",
        "  a type we send: 3",
        "  indoor a JSON boolean: 3",
        "  start_date_local written YYYY-MM-DDTHH:MM:SS, on a whole minute: 3",
        "  a name with no leading or trailing whitespace: 3",
        "  a description in the form of our workout text: 3",
        "  a description that ends with no whitespace: 3",
        "  a description holding a carriage return: 0",
        "  sharing an external_id with another event read: 0",
        "Fields we send that an event of ours lacks: none",
        ALL_IN_FORM,
    ]


# --- when it cannot read -------------------------------------------------------------------


def test_with_no_key_nothing_is_asked(looked: Looked, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INTERVALS_API_KEY")

    assert looked.run() == 1

    assert looked.output == (
        "No Intervals.icu API key: set INTERVALS_API_KEY, or give a file that sets it"
        " with --env-file. Nothing was sent.\n"
    )
    assert looked.connects == []
    assert looked.calendar.requests == []


def test_the_key_from_a_file_named_and_nothing_else_of_it(
    looked: Looked, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("INTERVALS_API_KEY")
    env_file = tmp_path / "made-up.env"
    env_file.write_text(
        f"INTERVALS_API_KEY={KEY}\nDATABASE_URL=postgresql://made-up@nowhere.invalid/x\n"
    )

    assert looked.run("--env-file", str(env_file)) == 0

    assert looked.connects == [(KEY, False)]
    assert "nowhere.invalid" not in looked.output


def test_a_file_that_is_not_there(looked: Looked, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INTERVALS_API_KEY")

    assert looked.run("--env-file", "/nowhere/made-up.env") == 1

    assert looked.output == (
        "There is no file at the path given with --env-file. Nothing was sent.\n"
    )
    assert looked.connects == []


def test_with_no_time_zone_the_days_are_not_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTERVALS_API_KEY", KEY)
    looked = Looked(FakeCalendar(timezone=""))

    assert looked.run() == 1

    assert looked.lines[-1] == (
        "The athlete's time zone is not set, or is not one this machine knows,"
        " so the days cannot be worked out."
    )
    assert [request.url.path for request in looked.calendar.requests] == ["/api/v1/athlete/0"]


def test_a_failed_read_of_the_days(looked: Looked) -> None:
    looked.calendar.fault_every("list_events", Fault.answer(500))

    assert looked.run() == 1

    assert looked.lines[-1] == (
        "Could not read the events of the 14 days from today: /athlete/0/events: HTTP 500."
    )


def test_a_failed_read_of_the_athlete(looked: Looked) -> None:
    looked.calendar.fault_every("get_athlete", Fault.answer(403))

    assert looked.run() == 1

    assert looked.lines[-1].startswith("Could not read the athlete: ")
    assert [request.url.path for request in looked.calendar.requests] == ["/api/v1/athlete/0"]


def test_a_mistyped_command_line_reads_nothing(looked: Looked) -> None:
    assert looked.run("--send") == 2

    assert looked.connects == []
