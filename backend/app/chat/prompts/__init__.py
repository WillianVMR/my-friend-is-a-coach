"""The coach's stable instructions (spec 15; step C1 of the coach).

`instructions` gives the text a provider is sent as the instructions of every
request: `coach.md`, then, when the chosen methodology has coach notes, a fixed
heading and the notes. The provider caches it, and a thinking block is bound to
it, so it is a pure function of the notes: no date, no clock, no setting.

`coach.md` lives next to this code, as the methodology files do, so the
production image and the development mount both carry it. It is read once,
when this module is imported, as bytes decoded from UTF-8, so its line endings
are what the file holds. It is public and holds nothing of the athlete.
"""

from pathlib import Path

# The heading the notes come under. coach.md names it, and a test holds the two together.
NOTES_HEADING = "# Coach notes for the chosen methodology"

COACH = (Path(__file__).parent / "coach.md").read_bytes().decode("utf-8")


def instructions(*, notes: str | None) -> str:
    """The stable instructions: `COACH` alone without notes; with them, `COACH`, a blank
    line, `NOTES_HEADING`, a blank line and the notes, without the blank space around
    them, ending with one line break. Notes that hold only blank space are refused with
    a ValueError: they would add a heading over nothing."""
    if notes is None:
        return COACH
    if not notes.strip():
        raise ValueError("coach notes have to say something")
    return f"{COACH.rstrip()}\n\n{NOTES_HEADING}\n\n{notes.strip()}\n"
