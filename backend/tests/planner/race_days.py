"""The reference race days (step B1 of stage 5): eight made-up events of one made-up
athlete, worked out by `app.planner.race.race_day` and kept as a fixture.

Everything is invented. The athlete: an FTP of 250 W and a bike LTHR of 160 bpm, a
threshold pace of 4:30 per km (270 s/km), a CSS of 1:45 per 100 m (105 s) and a run
LTHR of 168 bpm. The events: a sprint, an olympic, a half and a full triathlon of the
named formats, a 10 km and a marathon (42.2 km), a cycling event of 2 hours and a
3 km swim.

`--write` writes the fixture anew; `--show` prints the race days as Markdown tables
for a person, the form the athlete reads them in.
"""

import argparse
import json
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.planner.model import Snapshot
from app.planner.race import RaceDay, RaceRepeat, RaceStep, RaceTarget, race_day
from tests.planner.test_race import Event

ATHLETE = Snapshot(ftp=250, lthr=160, threshold_pace=270, css=105, run_lthr=168)
FIXTURE = Path(__file__).parent / "reference_race_days.json"

HOUR = 3600
CASES: tuple[tuple[str, Event], ...] = (
    ("A sprint triathlon", Event("triathlon", "sprint", 750, 20_000, 5_000, 25_750)),
    ("An olympic triathlon", Event("triathlon", "olympic", 1_500, 40_000, 10_000, 51_500)),
    ("A half triathlon", Event("triathlon", "half", 1_900, 90_000, 21_100, 113_000)),
    ("A full triathlon", Event("triathlon", "full", 3_800, 180_000, 42_200, 226_000)),
    ("A 10 km run", Event("running", distance_m=10_000)),
    ("A marathon", Event("running", distance_m=42_200)),
    ("A cycling event of 2 hours", Event("cycling", duration_s=2 * HOUR)),
    ("A 3 km swim", Event("swimming", distance_m=3_000)),
)


def race_days() -> list[tuple[str, RaceDay]]:
    return [(name, race_day(event, ATHLETE)) for name, event in CASES]


def fixture_text() -> str:
    data = [{"name": name, "race_day": asdict(day)} for name, day in race_days()]
    return json.dumps(data, indent=2) + "\n"


def stored() -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data


# --- for a person ----------------------------------------------------------------------


def _clock(seconds: int) -> str:
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def _length(seconds: int) -> str:
    minutes, secs = divmod(seconds, 60)
    if minutes and secs:
        return f"{minutes} min {secs} s"
    return f"{minutes} min" if minutes else f"{secs} s"


def _share(bounds: tuple[float, float]) -> str:
    return f"{round(bounds[0] * 100)} to {round(bounds[1] * 100)}%"


def _offset(value: float) -> str:
    return f"{value:+g}"


def _range(target: RaceTarget) -> str:
    if target.anchor == "css":
        low, high = target.range
        shares = f"CSS {_offset(low)} to {_offset(high)} s/100 m"
    elif target.anchor == "lthr":
        assert target.power_equivalent is not None
        shares = f"{_share(target.range)} of LTHR; {_share(target.power_equivalent)} of FTP"
    else:
        shares = f"{_share(target.range)} of threshold speed"
    return shares


def _resolved(target: RaceTarget) -> str:
    if target.resolved is None:
        return "not worked out"
    low, high = target.resolved
    if target.anchor == "css":
        return f"{_clock(low)} to {_clock(high)} /100 m"
    if target.anchor == "threshold_pace":
        return f"{_clock(low)} to {_clock(high)} /km"
    watts = "" if target.watts is None else f"; {target.watts[0]} to {target.watts[1]} W"
    return f"{low} to {high} bpm{watts}"


def _leg_lines(day: RaceDay) -> list[str]:
    lines = [
        "| Leg | Length | Row | Range | Resolved | Time | HR ceiling |",
        "|---|---|---|---|---|---|---|",
    ]
    for leg in day.legs:
        length = []
        if leg.metres is not None:
            length.append(f"{leg.metres:,} m")
        if leg.seconds is not None:
            length.append(_clock(leg.seconds))
        target = leg.target
        rng = "none" if target is None else _range(target)
        resolved = "" if target is None else _resolved(target)
        time = "" if leg.times is None else f"{_clock(leg.times[0])} to {_clock(leg.times[1])}"
        ceiling = ""
        if leg.hr_ceiling is not None:
            beats = leg.hr_ceiling.beats
            ceiling = f"{round(leg.hr_ceiling.share * 100)}% of run LTHR" + (
                f" ({beats} bpm)" if beats is not None else ""
            )
        lines.append(
            f"| {leg.sport} | {', '.join(length)} | {leg.row or ''} | {rng} | {resolved} "
            f"| {time} | {ceiling} |"
        )
    for leg in day.legs:
        lines.extend(f"\n{leg.sport}: {sentence}" for sentence in leg.sentences)
    return lines


def _step_line(step: RaceStep, inside: bool) -> str:
    lead = "  " if inside else ""
    return (
        f"| {lead}{step.kind} | {_length(step.seconds)} | {_range(step.target)} "
        f"| {_resolved(step.target)} |"
    )


def _warmup_lines(day: RaceDay) -> list[str]:
    if not day.warmups:
        return ["No warm-up."]
    lines: list[str] = []
    for warmup in day.warmups:
        lines.append(f"Warm-up, {warmup.sport}, {_length(warmup.seconds)} in all:")
        lines.append("")
        lines.append("| Step | Length | Range | Resolved |")
        lines.append("|---|---|---|---|")
        for item in warmup.items:
            if isinstance(item, RaceRepeat):
                lines.append(f"| {item.count} times: | | | |")
                lines.extend(_step_line(step, True) for step in item.steps)
            else:
                lines.append(_step_line(item, False))
        lines.extend(f"\n{sentence}" for sentence in warmup.sentences)
        lines.append("")
    return lines


def shown() -> str:
    lines = [
        "# Reference race days (step B1 of stage 5)",
        "",
        "Written by `tests/planner/race_days.py --show` from `race_day`, never by hand.",
        "Proposed numbers of 2026-12-18, not yet accepted by the athlete.",
        "",
        "The made-up athlete: an FTP of 250 W and a bike LTHR of 160 bpm, a threshold pace",
        "of 4:30 per km, a CSS of 1:45 per 100 m and a run LTHR of 168 bpm.",
        "Paces are given faster first; a time is the leg's length at the two paces.",
        "",
    ]
    for name, day in race_days():
        lines.append(f"## {name}")
        lines.append("")
        lines.extend(_leg_lines(day))
        lines.append("")
        lines.extend(_warmup_lines(day))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="The reference race days (step B1 of stage 5).")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--write", action="store_true", help="write the fixture anew")
    what.add_argument("--show", action="store_true", help="print the race days for a person")
    arguments = parser.parse_args(argv)
    if arguments.write:
        FIXTURE.write_text(fixture_text(), encoding="utf-8")
    else:
        print(shown(), end="")


if __name__ == "__main__":
    main()
