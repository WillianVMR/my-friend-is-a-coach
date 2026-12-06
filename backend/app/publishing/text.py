"""The workout text of a planned session: Intervals.icu's plain-text workout format (spec 14.3).

A pure function of the session's steps. Its form was decided with step 12 of
stage 2, and ruled on by its planner where marked:

- The text is the steps only, with no title line: the event's name carries the
  title (a ruling of step 12). No trailing newline.
- Each item of the session is one block, blocks one blank line apart. A
  warm-up's block starts with `Warm-up`, a cool-down's with `Cool-down`, a
  repeat's with `<count>x`, such as `5x` (as spec 14.3's example has them). A
  work or recovery step standing alone has no heading line (a ruling of step
  12). Each step is then a line `- <duration> <target>`.
- A duration is in hours, minutes and seconds, `h`, `m`, `s`, the parts that
  are 0 left out: `15m`, `1h30m`, `1h`, `1m30s`, `45s` (a ruling of step 12;
  whether Intervals.icu reads each form is step 13's to verify).
- A target is the step's fraction of its anchor as whole percentages, low end
  first, `56-75%` (as spec 14.3's example has them), each rounded to the
  nearest whole number with a half going up, as a target's watts are
  (`app.planner.targets.nearest_whole`; the halves are a ruling of step 12).
  Two ends that round alike are written once, `75%` (a ruling of step 12).
- A step against LTHR ends in ` LTHR`, with its fraction of LTHR and never the
  power it stands for (as spec 14.3's table has it).
- A session whose steps have both anchors is refused, as spec 14.3's "one
  target kind per workout" has it.
"""

from app.planner.model import PlannedRepeat, PlannedSession, PlannedStep, StepKind, flat_steps
from app.planner.targets import nearest_whole

# The line above a step standing alone, by its kind; a work or recovery step has none.
HEADINGS: dict[StepKind, str | None] = {
    "warmup": "Warm-up",
    "work": None,
    "recovery": None,
    "cooldown": "Cool-down",
}

# The workout text of a run or a swim is not written yet: a fixed sentence, with
# no number. Piece 4 of step 6 of stage 3 replaces this.
NOT_A_RIDE = "the workout text is written for a ride only so far"

# Spec 14.3: one target kind per workout. A fixed sentence, with no number.
TWO_TARGET_KINDS = (
    "a workout has one target kind: its steps are all against FTP or all against LTHR"
)

SECONDS_IN_AN_HOUR = 3_600
SECONDS_IN_A_MINUTE = 60
PERCENT = 100


def duration_text(seconds: int) -> str:
    """Whole seconds as hours, minutes and seconds, the parts that are 0 left out."""
    hours, rest = divmod(seconds, SECONDS_IN_AN_HOUR)
    minutes, seconds = divmod(rest, SECONDS_IN_A_MINUTE)
    parts = ((hours, "h"), (minutes, "m"), (seconds, "s"))
    return "".join(f"{value}{unit}" for value, unit in parts if value)


def percents(step: PlannedStep) -> tuple[int, int]:
    """The step's fraction as whole percentages of its anchor, low end first, a half going up.

    The page of a planned session shows the same numbers beside the watts or
    beats per minute, so it asks this function rather than round again (a
    ruling of step 12).
    """
    low, high = step.range
    return nearest_whole(low * PERCENT), nearest_whole(high * PERCENT)


def target_text(step: PlannedStep) -> str:
    """The step's fraction as whole percentages of its anchor, once when both ends agree."""
    low, high = percents(step)
    percent = f"{low}%" if low == high else f"{low}-{high}%"
    return f"{percent} LTHR" if step.anchor == "lthr" else percent


def _line(step: PlannedStep) -> str:
    return f"- {duration_text(step.seconds)} {target_text(step)}"


def workout_text(session: PlannedSession) -> str:
    """The session's steps as Intervals.icu's plain-text workout.

    Raises ValueError, with a fixed sentence, for a session whose steps are
    against both FTP and LTHR; and for a session that is not a ride, whose text
    is not written yet (piece 4 of step 6 of stage 3 replaces that).
    """
    # Piece 4 of step 6 of stage 3 replaces this.
    if session.sport != "bike":
        raise ValueError(NOT_A_RIDE)
    if len({step.anchor for step in flat_steps(session.steps)}) > 1:
        raise ValueError(TWO_TARGET_KINDS)
    blocks: list[str] = []
    for item in session.steps:
        if isinstance(item, PlannedRepeat):
            lines = [f"{item.count}x", *(_line(step) for step in item.steps)]
        else:
            heading = HEADINGS[item.kind]
            lines = [_line(item)] if heading is None else [heading, _line(item)]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
