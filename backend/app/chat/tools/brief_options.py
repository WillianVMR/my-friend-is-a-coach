"""The tool `get_brief_options`: what a brief of the week Generate makes now may set
(spec 15; step C3 of the coach).

Read from Planning's own read behind `GET /plan/brief`
(`app.api.plan.read_brief_options`), for the week Generate makes now (`next` of
`GET /plan`), its fields selected and renamed. Every length is in a field whose
name ends in `_seconds`, a share that is a fraction is named `share` and a whole
percent is named in `percent`, as the number check reads them. A planned day's
windows (since step C4 of the coach) are read beside the options
(`read_brief_options_and_windows`), each start and end on the athlete's clock as
"HH:MM", the form every tool writes a time of day in.
"""

from collections.abc import Mapping, Sequence
from datetime import date

from pydantic import BaseModel

from app.api.plan import BriefLong, WeekBriefOptions, read_brief_options_and_windows
from app.athlete.availability import Window, clock_text
from app.athlete.inputs import Refused
from app.chat.tool import Tool, ToolContext, ToolRefusal
from app.chat.tools.common import NoArguments, the_athlete


class OptionsLoad(BaseModel):
    """The week's load."""

    # The target the methodology fills with no brief, and what set it: progression,
    # ramp or ceiling.
    methodology: float
    set_by: str
    # The most the methodology would ask of the week; null for no bound.
    most: float | None
    # What becomes of a load a draft asks above `most`, as of the athlete's own brief
    # (decided by the athlete on 2026-12-11; the coach's too since step C4 of the coach):
    # warned, taken as asked and the ramp rule's finding a warning of the week; refused,
    # in a week that aims at nothing; null when `most` is null.
    above_most: str | None


class OptionsShare(BaseModel):
    sport: str
    # A fraction of the week's time.
    share: float


class OptionsPercent(BaseModel):
    sport: str
    percent: int


class OptionsSplit(BaseModel):
    """What a split may be: each sport's percent a multiple of `step_percent` and at least
    `least_percent`, the percents adding up to 100."""

    step_percent: int
    least_percent: int
    # The shares the week aims at with no brief, in the order bike, run, swim: the
    # athlete's own split when the plan reads one, else the application's default,
    # never the methodology's.
    with_no_brief: list[OptionsShare]
    # Whose those shares are: athlete or default.
    source: str
    # Those shares on the steps nearest to them.
    suggested: list[OptionsPercent]


class OptionsBrickDay(BaseModel):
    """A brick day of the athlete's preferences that is a planned day of the week."""

    day: str
    date: date
    # The kinds a brief may ask that day, each the sports of its legs in order; empty
    # for none.
    kinds: list[str]
    # The kind the athlete's preferences name.
    preferred: str
    # The kind the week holds with no brief; null for no brick this week.
    methodology: str | None


class OptionsWindow(BaseModel):
    """A window of a planned day: when the athlete can train, on their clock ("HH:MM"),
    and the plan's sports it allows, in the order bike, run, swim."""

    start: str
    end: str
    sports: list[str]


class OptionsDay(BaseModel):
    """A planned day of the week and the sports its windows allow, in the order bike, run,
    swim."""

    day: str
    date: date
    sports: list[str]
    # The day's windows by start, as the planner reads them for that date (the athlete's
    # template, or the date's own windows when the athlete set some; an event's day
    # closed), each with the plan's sports it allows; a window that allows none of them is
    # left out (step C4 of the coach).
    windows: list[OptionsWindow]


class OptionsSportMost(BaseModel):
    sport: str
    most: int


class OptionsTemplate(BaseModel):
    """A key template of the week's phase, of a planned sport."""

    id: str
    name: str
    sport: str
    # How many levels it has; null for a template without levels.
    levels: int | None
    # The index of the level it would be planned at now, from 0; null without levels.
    level: int | None


class OptionsKey(BaseModel):
    template: str
    # The index of its level, from 0; null for a template without levels.
    level: int | None


class OptionsKeys(BaseModel):
    """How many key sessions a brief may ask, and of which templates."""

    least: int
    most: int
    # The most of each planned sport, in the order bike, run, swim.
    per_sport: list[OptionsSportMost]
    # In the methodology file's order.
    templates: list[OptionsTemplate]
    # The key sessions of the week with no brief, by day and start; empty when that
    # week is refused.
    methodology: list[OptionsKey]


class OptionsLong(BaseModel):
    """A sport's long session: the lengths a brief may ask."""

    sport: str
    least_seconds: int
    most_seconds: int
    # Every length from the least to the most, one step apart.
    lengths_seconds: list[int]
    # The length the week with no brief gives it; null when it has none or is refused.
    methodology_seconds: int | None


class BriefOptionsResult(BaseModel):
    # The week Generate makes now, Monday to Sunday.
    week_start: date
    week_end: date
    # base, build, peak or taper.
    phase: str
    # build, recovery, peak or taper.
    kind: str
    planned_days: int
    # The planned sports, in the order bike, run, swim.
    sports: list[str]
    # Why the week with no brief cannot be built; null when it can.
    refused: str | None
    load: OptionsLoad
    split: OptionsSplit
    # In weekday order.
    bricks: list[OptionsBrickDay]
    # Each planned day, in order.
    days: list[OptionsDay]
    keys: OptionsKeys
    # Each planned sport with a long session this week, in order.
    long: list[OptionsLong]


def get_brief_options(context: ToolContext, arguments: NoArguments) -> BriefOptionsResult:
    athlete = the_athlete(context)
    try:
        options, windows = read_brief_options_and_windows(
            context.session, athlete, context.methodologies, context.threshold_tests, context.now
        )
    except Refused as refused:
        # Generate's sentence as its route writes it, without the last full stop.
        raise ToolRefusal(refused.sentence.removesuffix(".")) from None
    return _result(options, windows)


def _windows(held: Sequence[Window], sports: Sequence[str]) -> list[OptionsWindow]:
    """A day's windows by start, each with the plan's sports it allows (a window that names
    none allows every one); a window that allows none of them is left out."""
    shown = []
    for one in sorted(held, key=lambda window: (window.start, window.end)):
        allows = [sport for sport in sports if one.sports is None or sport in one.sports]
        if allows:
            shown.append(
                OptionsWindow(start=clock_text(one.start), end=clock_text(one.end), sports=allows)
            )
    return shown


def _result(
    options: WeekBriefOptions, windows: Mapping[date, Sequence[Window]]
) -> BriefOptionsResult:
    split, keys = options.split, options.keys
    return BriefOptionsResult(
        week_start=options.week_start,
        week_end=options.week_end,
        phase=options.phase,
        kind=options.kind,
        planned_days=options.planned_days,
        sports=list(options.sports),
        refused=options.refused,
        load=OptionsLoad(
            methodology=options.load.methodology,
            set_by=options.load.set_by,
            most=options.load.most,
            above_most=options.load.above_most,
        ),
        split=OptionsSplit(
            step_percent=split.step,
            least_percent=split.least,
            with_no_brief=[
                OptionsShare(sport=one.sport, share=one.share) for one in split.methodology
            ],
            source=split.source,
            suggested=[
                OptionsPercent(sport=one.sport, percent=one.percent) for one in split.suggested
            ],
        ),
        bricks=[
            OptionsBrickDay(
                day=one.day,
                date=one.date,
                kinds=list(one.kinds),
                preferred=one.preferred,
                methodology=one.methodology,
            )
            for one in options.bricks
        ],
        days=[
            OptionsDay(
                day=one.day,
                date=one.date,
                sports=list(one.allowed),
                windows=_windows(windows.get(one.date, ()), options.sports),
            )
            for one in options.days
        ],
        keys=OptionsKeys(
            least=keys.least,
            most=keys.most,
            per_sport=[OptionsSportMost(sport=one.sport, most=one.most) for one in keys.per_sport],
            templates=[
                OptionsTemplate(
                    id=one.id, name=one.name, sport=one.sport, levels=one.levels, level=one.level
                )
                for one in keys.templates
            ],
            methodology=[
                OptionsKey(template=one.template, level=one.level) for one in keys.methodology
            ],
        ),
        long=[_long(one) for one in options.long],
    )


def _long(one: BriefLong) -> OptionsLong:
    return OptionsLong(
        sport=one.sport,
        least_seconds=one.least,
        most_seconds=one.most,
        lengths_seconds=list(one.lengths),
        methodology_seconds=one.methodology,
    )


GET_BRIEF_OPTIONS = Tool(
    name="get_brief_options",
    description=(
        "What a brief of the week Generate makes now may set, and what the week holds with"
        " none: the week, its phase and kind, its planned days and sports; the load the"
        " methodology fills, what set it, the most it would ask and what becomes of a load"
        " asked above it (above_most); the split's step and"
        " least percent, the shares the week aims at with no brief and whose they are (the"
        " athlete's own split, or the application's default when the plan reads none), and"
        " the split suggested; each brick day"
        " with the kinds a brief may ask there; each planned day with the sports its windows"
        " allow and its windows, each with its start and end on the athlete's clock and the"
        " sports it allows, where a session of yours belongs; how many key sessions a brief"
        " may ask, the most of each sport, the key"
        " templates of the phase with their levels and the level each would be planned at,"
        " and the key sessions of the week with no brief; each long session's lengths in"
        " seconds and what the methodology gives it; and why the week with no brief cannot"
        " be built, when it cannot. Call it before drafting a brief with propose_brief, and"
        " choose every value among those it allows. Takes no arguments."
    ),
    arguments=NoArguments,
    label="Reading what the week's brief may set",
    run=get_brief_options,
)
