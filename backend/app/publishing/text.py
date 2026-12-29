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
  target kind per workout" has it. The check is the same for every sport: a
  run and a swim have one anchor each, so only a ride can fail it.

A run's and a swim's text, after spec 14.3's table:

- The headings, the repeats and the blank lines are a ride's (a ruling of
  step 6 of stage 3).
- A step's length is its duration as a ride's is, or, for a swim step by
  distance, its metres followed by `mtr`, as `400mtr`: always `mtr`, never
  `km`, and never `m`, which is minutes in this format (a ruling of step 6 of
  stage 3).
- The target is the step's resolved pace, never its range and never the
  snapshot: against threshold pace each end as `m:ss/km`, against CSS each
  end as `m:ss/100m`; the faster end first, a hyphen, the slower end, then
  ` Pace`, the unit written on both ends, as `3:54/km-4:05/km Pace`. Two ends
  that are the same number are written once. Minutes are not padded and may
  pass 59, `61:40/km`; seconds are always two digits (a ruling of step 6 of
  stage 3).
- A resolved pace that is not above zero, which the plan's model accepts
  against CSS, cannot be written: the session is refused, and so has no event,
  like a session of two target kinds (a ruling of step 6 of stage 3).
- Whether Intervals.icu and the watch read a pace range written so is still
  to verify (spec 14.3, R4).

A benchmark ride's text (step B2):

- Its targets are the watts the session holds, `- 1h 175w`, or `- 10m 125-150w` for a
  range, in place of the percentages of any other ride. A percentage is taken by whoever
  reads the workout of the FTP the athlete has now, and a benchmark is ridden at the watts
  of the FTP its series was started with.
- **Verify**, unconfirmed: that Intervals.icu reads `175w` and `125-150w` in a workout's
  text, which its community guide says, and what Zwift then rides.
"""

from app.methodology.benchmark_rides import is_benchmark
from app.planner.model import (
    Anchor,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    StepKind,
    flat_steps,
)
from app.planner.targets import nearest_whole

# The line above a step standing alone, by its kind; a work or recovery step has none.
HEADINGS: dict[StepKind, str | None] = {
    "warmup": "Warm-up",
    "work": None,
    "recovery": None,
    "cooldown": "Cool-down",
}

# A pace's unit after each end, by its anchor (a ruling of step 6 of stage 3).
PACE_UNITS: dict[Anchor, str] = {"threshold_pace": "/km", "css": "/100m"}
# A swim step by distance: its metres and this, never `m`, which is minutes.
METRES = "mtr"

# Spec 14.3: one target kind per workout. A fixed sentence, with no number.
TWO_TARGET_KINDS = (
    "a workout has one target kind: its steps are all against FTP or all against LTHR"
)

# A pace that is not above zero cannot be written. A fixed sentence, with no number.
NO_SUCH_PACE = "a pace is written only when it is above zero"

# The page of a planned session shows a step's percentages, which a step against
# CSS has none of. A fixed sentence, with no number.
NOT_A_PERCENTAGE = "an offset from the CSS is not a percentage"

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
    ruling of step 12). Against threshold pace the fraction is of threshold speed.
    Raises ValueError for a step against CSS, whose range is an offset in
    seconds per 100 m and no percentage.
    """
    if step.anchor == "css":
        raise ValueError(NOT_A_PERCENTAGE)
    low, high = step.range
    return nearest_whole(low * PERCENT), nearest_whole(high * PERCENT)


def target_text(step: PlannedStep) -> str:
    """The step's fraction as whole percentages of its anchor, once when both ends agree."""
    low, high = percents(step)
    return percent_text(low, high, lthr=step.anchor == "lthr")


def percent_text(low: int, high: int, *, lthr: bool) -> str:
    """Whole percentages as a target: `56-75%`, once when both ends agree, ` LTHR` after
    a share of LTHR. A planned step and a race day's ride (`app.publishing.race`) both
    write theirs here."""
    percent = f"{low}%" if low == high else f"{low}-{high}%"
    return f"{percent} LTHR" if lthr else percent


def watts_text(step: PlannedStep) -> str:
    """The step's resolved watts, low end first, once when both ends agree: `125-150w`."""
    low, high = step.resolved
    return f"{low}w" if low == high else f"{low}-{high}w"


def pace_text(seconds: int, unit: str) -> str:
    """Whole seconds of a pace as `m:ss` and its unit: minutes not padded, seconds two digits."""
    minutes, rest = divmod(seconds, SECONDS_IN_A_MINUTE)
    return f"{minutes}:{rest:02d}{unit}"


def pace_range_text(faster: int, slower: int, unit: str) -> str:
    """A resolved pace as a target, the faster end (the smaller number) first, once when
    both ends agree: `3:54/km-4:05/km Pace`. A planned step and a race day's run and swim
    (`app.publishing.race`) both write theirs here. Raises ValueError for a pace not above
    zero."""
    if faster <= 0:
        raise ValueError(NO_SUCH_PACE)
    if faster == slower:
        return f"{pace_text(faster, unit)} Pace"
    return f"{pace_text(faster, unit)}-{pace_text(slower, unit)} Pace"


def _pace_target(step: PlannedStep, unit: str) -> str:
    # The resolved pace, the faster end (the smaller number) first.
    faster, slower = step.resolved
    return pace_range_text(faster, slower, unit)


def _line(step: PlannedStep, *, in_watts: bool) -> str:
    if in_watts and step.anchor == "ftp":
        # Unconfirmed against the real service (Verify, above).
        return f"- {duration_text(step.seconds)} {watts_text(step)}"
    unit = PACE_UNITS.get(step.anchor)
    if unit is None:
        return f"- {duration_text(step.seconds)} {target_text(step)}"
    length = duration_text(step.seconds) if step.metres is None else f"{step.metres}{METRES}"
    return f"- {length} {_pace_target(step, unit)}"


def workout_text(session: PlannedSession) -> str:
    """The session's steps as Intervals.icu's plain-text workout.

    Raises ValueError, with a fixed sentence, for a session whose steps are
    against both FTP and LTHR, and for a step whose resolved pace is not above
    zero.
    """
    if len({step.anchor for step in flat_steps(session.steps)}) > 1:
        raise ValueError(TWO_TARGET_KINDS)
    # Only a benchmark ride is written in watts: every other text stays as it is.
    in_watts = is_benchmark(session.template_id)
    blocks: list[str] = []
    for item in session.steps:
        if isinstance(item, PlannedRepeat):
            lines = [f"{item.count}x", *(_line(step, in_watts=in_watts) for step in item.steps)]
        else:
            heading = HEADINGS[item.kind]
            line = _line(item, in_watts=in_watts)
            lines = [line] if heading is None else [heading, line]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
