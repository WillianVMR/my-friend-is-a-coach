"""The probe of race legs (spec 14.2, 14.3; step B2 of stage 5, part 2): how Intervals.icu
reads a race day's legs, each a workout of one step by distance.

    uv run python -m app.publishing.race_probe [--race half] [--env-file PATH]
    uv run python -m app.publishing.race_probe --send --day YYYY-MM-DD [--race half] [--keep]
        [--env-file PATH]
    uv run python -m app.publishing.race_probe --clean --day YYYY-MM-DD [--env-file PATH]
    uv run python -m app.publishing.race_probe --clean --send --day YYYY-MM-DD [--env-file PATH]

Nothing published before it had a step by distance in kilometres. Run by the athlete on
2026-12-21, it showed each leg, `1500mtr`, `40km` and `10km`, read as a workout of one step
with our distance and its pace or heart-rate target (14.3, R403 closed). The probe writes the
three legs of a made-up olympic triathlon, a swim of 1500 m, a ride of 40 km and a run of
10 km, each built by `app.publishing.race.leg_event` from made-up thresholds written
here, never the athlete's, on one day from 60 to 90 days ahead. With --race half it
writes a made-up half-distance triathlon instead, a swim of 1900 m, a ride of 90 km and a
run of 21,097 m, so the run's step is a decimal, `21.097km`. Run by the athlete on
2026-12-21, it showed the decimal read as our 21097 m with its pace target (14.2, R420
closed). The default, --race olympic,
sends exactly what the run of 2026-12-21 sent.

Without --send it only previews: it reads the athlete and the calendar with a client that
cannot write, chooses the day as the probe of 14.2 does (`probe.choose_day`), and prints
every request a run would send. With --send it runs on the day given, and only on a day in
the window that holds no event: one write of the three legs, matched on external_id, one
read of the day, and per leg what Intervals.icu made of it, as field names, counts, yes
and no; then the cleanup of the probe of 14.2, which always runs and deletes only the
probe's events. --keep leaves the three there, so the athlete can look at them in
Intervals.icu and on the watch. --clean looks for what of the probe's is left on the day;
with --send it deletes that, and nothing else.

A run writes on the athlete's own calendar, and so does --clean --send. Either is run by
hand, and only after the athlete has seen what it will send and said yes for that run; a
new run needs a new yes. Nothing is written without --send.

It needs INTERVALS_API_KEY, read as the probe of 14.2 reads it (`probe.key_from`); no
other setting and no database is touched. It prints counts, field names, days, yes and
no, and its own made-up events, never a name, a text, an id or a time of the athlete's,
nor a number Intervals.icu worked out from the athlete's settings: a value it read back
is only said to be ours or not. The output can be pasted into a chat.
"""

import argparse
import re
import sys
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, TextIO

from app.ingestion.intervals import BASE_URL, IntervalsClient, IntervalsError
from app.ingestion.schemas import Event, EventToSend
from app.planner.model import Snapshot
from app.planner.race import RaceDay, race_day
from app.publishing import probe
from app.publishing.probe import (
    ATHLETE_PATH,
    DAY_FIELDS,
    EVENTS_PATH,
    MARKER,
    NO_ZONE,
    Clock,
    Connect,
    PlannedRequest,
    Sleep,
    _Asker,
    _Clean,
    _count,
    _OnTheDay,
    _Out,
    _read_query,
    _sentence,
    _StepFailed,
    _yes,
    choose_day,
    every_probe_id,
    key_from,
    today_of,
)
from app.publishing.race import NAME_SEPARATOR, CannotSend, leg_external_id, race_day_events

COMMAND = "uv run python -m app.publishing.race_probe"

# The made-up race: its name begins with the probe's marker, so the cleanup of 14.2 knows
# its legs by name as well as by their external_id.
EVENT_NAME = f"{MARKER} race (safe to delete)"
GOAL_ID = uuid.UUID("6a1e9c3b-52d4-4f70-8b19-0c7e2d5a4f86")
# Made up, never the athlete's: an FTP of 250 W and a bike LTHR of 160, a threshold pace
# of 4:30/km and a run LTHR of 170, a CSS of 1:40/100m.
THRESHOLDS = Snapshot(ftp=250, lthr=160, threshold_pace=270, css=100, run_lthr=170)


@dataclass(frozen=True)
class MadeUpRace:
    """A made-up triathlon, as a stored goal holds one (`app.planner.race.RaceEvent`).

    `called` is how the preview names it."""

    discipline: str = "triathlon"
    format: str = "olympic"
    swim_m: int = 1500
    bike_m: int = 40_000
    run_m: int = 10_000
    distance_m: int | None = None
    duration_s: int | None = None
    called: str = "olympic triathlon"


RACE = MadeUpRace()
# The run's 21,097 m is written `21.097km`: a decimal of kilometres, read as a distance
# (R420 closed).
HALF = MadeUpRace(
    format="half", swim_m=1900, bike_m=90_000, run_m=21_097, called="half-distance triathlon"
)
RACES = {"olympic": RACE, "half": HALF}
LEGS = 3


def made_up_race_day(race: MadeUpRace = RACE) -> RaceDay:
    return race_day(race, THRESHOLDS)


def legs_of(day: date, race: MadeUpRace = RACE) -> tuple[EventToSend, ...]:
    """The three events a run on `day` sends, in race order."""
    found = race_day_events(GOAL_ID, EVENT_NAME, day, made_up_race_day(race))
    events = tuple(one for one in found if not isinstance(one, CannotSend))
    if len(events) != LEGS:
        # Cannot happen: every threshold above is set.
        raise ValueError("every leg of the made-up race has an event")
    return events


def race_ids() -> frozenset[str]:
    """The external_ids of the three legs: the same on any day, for either race."""
    return frozenset(leg_external_id(GOAL_ID, place) for place in range(1, LEGS + 1))


def write_request(day: date, race: MadeUpRace = RACE) -> PlannedRequest:
    """The one write of a run: the three legs, created or updated on their external_id."""
    flags = (("upsert", "true"), ("upsertOnUid", "false"), ("updatePlanApplied", "false"))
    body = [event.to_payload() for event in legs_of(day, race)]
    return PlannedRequest("POST", f"{EVENTS_PATH}/bulk", flags, body)


# --- the preview -----------------------------------------------------------------------------


def preview(
    client: IntervalsClient, *, now: Clock, ask: _Asker, say: _Out, race: MadeUpRace = RACE
) -> int:
    say("Preview: nothing is written to the calendar.")
    try:
        athlete = ask(client.get_athlete)
    except IntervalsError as error:
        say(f"Could not read the athlete: {_sentence(error)}.")
        return 1
    today = today_of(athlete.timezone, now())
    if today is None:
        say(NO_ZONE)
        return 1
    say(f"Time zone {athlete.timezone}: today there is {today}.")
    free = choose_day(client, ask=ask, say=say, today=today)
    if free is None:
        return 1
    show_requests(say, free, race)
    # The race is repeated only when it is not the default, so the olympic preview is as it was.
    given = "" if race is RACE else f" --race {race.format}"
    say("To send it, only after the athlete's go-ahead for this run:")
    say(f"  {COMMAND} --send --day {free}{given}")
    say("To send it and leave the three legs there to look at, after the same go-ahead:")
    say(f"  {COMMAND} --send --keep --day {free}{given}")
    return 0


def show_requests(say: _Out, day: date, race: MadeUpRace = RACE) -> None:
    """Every request a run on the day sends, in order, and the text of each leg."""
    read = _read_query(day)
    read_five = _read_query(day, DAY_FIELDS)
    say(f"A run on {day} sends these requests in this order; paths are under {BASE_URL}.")
    say("Before it writes:")
    say(f"  GET {ATHLETE_PATH}")
    say(f"  {read_five}")
    say("  It writes only when this read finds no event at all on the day.")
    say(f"One write, the three legs of a made-up {race.called}, then a read of the day:")
    line, body = write_request(day, race).shown()
    say(f"  {line}")
    say(f"  {body}")
    say(f"  {read}")
    say("The text of each leg, as sent:")
    for place, event in enumerate(legs_of(day, race), start=1):
        say(f"  Leg {place}, {event.type}, {event.start_date_local.time()}:")
        for text_line in event.description.splitlines():
            say(f"    {text_line}" if text_line else "")
    say(
        "Then the cleanup of the probe of 14.2, which always runs, after the read, after a"
        " failure, after Ctrl-C; with --keep it does not run and the three stay on the day."
    )
    say(f"  {read_five}")
    say("  when that finds events of the probe's:")
    say(f"    PUT {EVENTS_PATH}/bulk-delete")
    say('    [{"id": <the id of an event of the probe\'s on the day>}, one entry for each]')
    say(f"    {read_five}")
    say("  when that still finds events of the probe's, for each of them:")
    say(f"    DELETE {EVENTS_PATH}/<the id of an event of the probe's on the day>")
    say("  and then:")
    say(f"    {read_five}")
    say(
        "An event is the probe's when its id came from an answer of the run, when its"
        " external_id or uid is one the probes make, or when it is a WORKOUT"
        f' whose name begins with "{MARKER}". Nothing else is changed or deleted.'
    )
    say("Every request but the first waits half a second.")


# --- what Intervals.icu made of a leg ----------------------------------------------------------

# Where a workout read from the text is expected. Any other field whose name holds
# "workout" is named too, as its like.
WORKOUT_DOC = "workout_doc"
TARGETS = (("pace", "pace"), ("heart rate", "hr"), ("power", "power"))


def _names(value: Any) -> str:
    return ", ".join(sorted(str(name) for name in value)) if isinstance(value, dict) else "none"


def _steps(doc: Any) -> list[Any]:
    steps = doc.get("steps") if isinstance(doc, dict) else None
    return steps if isinstance(steps, list) else []


def describe(
    say: _Out, place: int, sent: EventToSend, on_day: Event | None, times: tuple[int, int] | None
) -> None:
    """What the day holds of one leg, as field names, counts, yes and no.

    A number Intervals.icu read back is never printed: it is only said whether it is the
    one we sent, since it may be worked out from the athlete's own settings.
    """
    sport = sent.name.rsplit(NAME_SEPARATOR, 1)[-1]
    say(f"Leg {place}, {sport}:")
    if on_day is None:
        say("  on the day: no")
        return
    raw = on_day.raw
    say("  on the day: yes")
    say(f"  the event's fields: {', '.join(sorted(raw))}")
    type_kept = _yes(on_day.type == sent.type)
    say(f"  type kept: {type_kept}; text kept: {_yes(on_day.description == sent.description)}")
    like = sorted(name for name in raw if "workout" in name.lower() and raw[name] is not None)
    doc = raw.get(WORKOUT_DOC)
    say(f"  read as a workout ({WORKOUT_DOC}): {_yes(isinstance(doc, dict))}")
    say(f"  fields naming a workout: {', '.join(like) or 'none'}")
    if isinstance(doc, dict):
        say(f"  {WORKOUT_DOC} fields: {_names(doc)}")
    steps = _steps(doc)
    say(f"  steps: {len(steps)}")
    if steps:
        step = steps[0]
        say(f"  the first step's fields: {_names(step)}")
        held = step if isinstance(step, dict) else {}
        metres = _sent_metres(sent)
        distance = held.get("distance")
        if distance is None:
            say("  the step has a distance: no")
        else:
            ours = metres is not None and _number(distance) == metres
            say(f"  the step has a distance: yes; it is our {metres} m: {_yes(ours)}")
        say(f"  the step has a duration: {_yes(held.get('duration') is not None)}")
        for words, key in TARGETS:
            target = held.get(key)
            shown = f"yes ({_names(target)})" if target is not None else "no"
            say(f"  its target read as {words}: {shown}")
    moving = on_day.moving_time
    if moving is None or times is None:
        say(f"  a planned time came back: {_yes(moving is not None)}")
    else:
        fast, slow = times
        inside = _yes(fast <= moving <= slow)
        say(f"  a planned time came back: yes; within our {fast} to {slow} seconds: {inside}")
    say(f"  a load came back: {_yes(on_day.training_load is not None)}")


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def _sent_metres(sent: EventToSend) -> int | None:
    """The metres of the leg's one step as sent: `1500mtr` or `10km`, `40.5km`."""
    step = sent.description.splitlines()[0]
    if found := re.match(r"- ([0-9]+)mtr ", step):
        return int(found[1])
    if found := re.match(r"- ([0-9]+(?:\.[0-9]+)?)km ", step):
        return round(float(found[1]) * 1000)
    return None


# --- a run -----------------------------------------------------------------------------------


class _Race(_OnTheDay):
    """The probe of 14.2's day and cleanup, with this command and the legs' ids."""

    command = COMMAND

    def ids_of(self, day: date) -> frozenset[str]:
        return every_probe_id(day) | race_ids()


class _RaceRun(_Race):
    """One write of the three legs on a day that holds no event, a read, a cleanup."""

    def __init__(
        self,
        client: IntervalsClient,
        *,
        ask: _Asker,
        say: _Out,
        now: Clock,
        day: date,
        keep: bool,
        race: MadeUpRace = RACE,
    ) -> None:
        super().__init__(client, ask=ask, say=say, day=day)
        self.now = now
        self.keep = keep
        self.race = race
        self.legs = legs_of(day, race)

    def run(self) -> int:
        kept = "left there (--keep)" if self.keep else "deleted again"
        self.say(f"Run on {self.day}: the three legs of a made-up race are written and {kept}.")
        try:
            refused = self.check_day(self.now)
        except KeyboardInterrupt:
            self.say("Stopped by Ctrl-C before the write.")
            self.say(probe.NOTHING_WRITTEN)
            return 1
        if refused is not None:
            return refused
        completed = False
        found: list[Event] | None = None
        try:
            completed = self.write_and_read()
        except KeyboardInterrupt:
            self.say("Stopped by Ctrl-C. Nothing more is asked.")
        finally:
            if not (self.keep and completed):
                found = self.cleanup()
        if self.keep and completed:
            self.say(
                f'The three legs are left on {self.day}, named "{EVENT_NAME} · ...". To delete'
                f" them, after a new go-ahead: {COMMAND} --clean --send --day {self.day}"
            )
            return 0
        return self.verdict(
            found,
            completed=completed,
            empty=f"The day {self.day} holds no event, as before the run.",
        )

    def write_and_read(self) -> bool:
        """The write and the read; False when either failed, and then nothing more is asked."""
        try:
            self.creations_since += LEGS
            answer = self.ask(
                lambda: self.client.upsert_events(list(self.legs), match="external_id")
            )
            for answered in answer:
                # An id from an answer is kept, and may later be deleted, only when the
                # event itself shows it is the probe's.
                if not self.recognisably_probes(answered):
                    raise _StepFailed("the answer named an event that is not the probe's")
                self.answered.add(answered.id)
            self.say(f"The write: the answer held {_count(len(answer))}.")
            day = self.ask(lambda: self.client.list_events(oldest=self.day, newest=self.day))
        except Exception as error:
            self.say(f"The write or the read after it failed: {_sentence(error)}.")
            return False
        self.saw(day)
        mine = self.probes(day)
        self.say(f"The day holds {_count(len(day))}, {len(mine)} of them the probe's.")
        legs = made_up_race_day(self.race).legs
        for place, sent in enumerate(self.legs, start=1):
            on_day = next(
                (one for one in mine if one.external_id == sent.external_id),
                next((one for one in mine if one.name == sent.name), None),
            )
            describe(self.say, place, sent, on_day, legs[place - 1].times)
        return True


class _RaceClean(_Race, _Clean):
    """--clean of the probe of 14.2, with this command and the legs' ids."""


# --- the command line ------------------------------------------------------------------------


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    """The command line; a mistyped one raises SystemExit(2) after argparse says why."""
    parser = argparse.ArgumentParser(
        prog="python -m app.publishing.race_probe",
        description="The probe of race legs (spec 14.3, R403). Without --send nothing is written.",
    )
    parser.add_argument("--env-file", type=Path, help="a file that sets INTERVALS_API_KEY")
    parser.add_argument(
        "--send", action="store_true", help="write: only after the athlete's go-ahead for this run"
    )
    parser.add_argument(
        "--keep", action="store_true", help="with --send, leave the three legs on the day"
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="look for the probe's leftovers on the day; with --send, delete them",
    )
    parser.add_argument("--day", type=probe._day, help="the day of a run or of --clean, YYYY-MM-DD")
    parser.add_argument(
        "--race",
        choices=tuple(RACES),
        default="olympic",
        help="the made-up race a preview or a run sends: olympic (the default) or half",
    )
    args = parser.parse_args(argv)
    if (args.send or args.clean) and args.day is None:
        parser.error("--send and --clean need --day")
    if args.day is not None and not (args.send or args.clean):
        parser.error("--day goes with --send or --clean; a preview chooses the day itself")
    if args.keep and (args.clean or not args.send):
        parser.error("--keep goes with --send alone, not with --clean")
    return args


def main(
    argv: Sequence[str] | None = None,
    *,
    connect: Connect | None = None,
    clock: Clock = probe._now,
    sleep: Sleep = time.sleep,
    out: TextIO | None = None,
) -> int:
    say = _Out(out if out is not None else sys.stdout)
    try:
        args = _parse(argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    key = key_from(args.env_file, say)
    if key is None:
        return 1
    # Looked up when called, so the tests' guard on the real client holds here too.
    make = connect if connect is not None else probe.connect_to_intervals
    # The client can write only when --send was given: in a preview not even a bug can.
    writes = bool(args.send)
    race = RACES[args.race]
    with make(key.get_secret_value(), writes) as client:
        ask = _Asker(sleep)
        if args.clean:
            return _RaceClean(client, ask=ask, say=say, day=args.day, delete=writes).run()
        if args.send:
            run = _RaceRun(
                client, ask=ask, say=say, now=clock, day=args.day, keep=args.keep, race=race
            )
            return run.run()
        return preview(client, now=clock, ask=ask, say=say, race=race)


if __name__ == "__main__":
    raise SystemExit(main())
