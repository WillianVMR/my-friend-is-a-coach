"""The tool `get_methodology`: the chosen methodology as its page shows it (spec 15; step C1
of the coach).

Read from the methodology page's own read (`app.api.methodologies`), with each source's
id from the loaded file, which the page does not show (step C2 of the coach). Shares
stay fractions of 0 to 1 and durations whole seconds, as the file holds them.

Each template also carries its steps as the file gives them, in the shape of a step the
coach writes with `propose_sessions` (step C4 of the coach): examples of the
methodology's intensities to learn from, not a menu. A template with levels gives its
first and its last level's values only, and how many levels it has, which keeps the
answer small: the ladders are short, and the two ends show how far one climbs. A level's
values are a list of a name and a count or seconds, so a name the file gives is never a
key of the answer, and the number check reads a level's duration as it reads every other
length here.
"""

from pydantic import BaseModel, Field

from app.api.methodologies import (
    MethodologyDoubleDays,
    MethodologyMeantFor,
    MethodologyTemplate,
    ZoneShares,
    read_methodologies,
    read_methodology,
)
from app.chat.tool import Tool, ToolContext, ToolRefusal
from app.chat.tools.common import NoArguments, the_athlete
from app.methodology.duration import parse_duration
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import (
    AnyTarget,
    FillTemplate,
    KeyTemplate,
    LevelRef,
    LthrTarget,
    Repeat,
    Step,
)

# The fixed sentence when no installed methodology is chosen.
NONE_CHOSEN = "No methodology is chosen yet. The athlete chooses one in Settings"


class Source(BaseModel):
    # What a coach note cites it by, like seiler-2010: worked out by the loader from the
    # author and the year (`app.methodology.citation`), not written in the file.
    id: str
    title: str
    author: str
    year: int | None
    url: str | None
    # Which numbers of the file it backs.
    supports: str


class Shares(BaseModel):
    """A zone's share of the week's time: its target, min and max."""

    target_share: float
    min_share: float
    max_share: float


class Distribution(BaseModel):
    low: Shares
    moderate: Shares
    high: Shares
    # Under this much planned time a week, the shares may miss by the tolerance.
    short_week_under_seconds: int
    short_week_tolerance_seconds: int


class KeySessionsOfSport(BaseModel):
    sport: str
    most: int


class DoubleDays(BaseModel):
    """That the file plans double threshold days: a day of exactly two key sessions, both
    threshold (double-threshold days, stage 3)."""

    # The most double threshold days a week.
    per_week_max: int
    # Whole hours from the end of the day's first session to the start of its second.
    hours_between_min: int
    # The block in the methodology page's words.
    sentence: str


class KeySessions(BaseModel):
    per_week_min: int
    per_week_max: int
    per_sport_most: list[KeySessionsOfSport]
    # Null for a file that plans no double threshold day.
    double_days: DoubleDays | None


def _absent(value: object) -> bool:
    return value is None


# A step's, a repeat's and a fill's fields that do not apply to it are left out of the answer rather
# than sent as null: a methodology has many steps, and the answer is sent on every call.


class TemplateStep(BaseModel):
    """A stretch of a template at one range of one anchor, in the shape of a step the coach
    writes (`propose_sessions`)."""

    kind: str
    # Whole seconds; null when a level gives them or the step is measured in metres.
    seconds: int | None = Field(default=None, exclude_if=_absent)
    # The name of the level value that gives its seconds, one of first_level's and
    # last_level's; null when the step has its own.
    seconds_of_level: str | None = Field(default=None, exclude_if=_absent)
    # Whole metres, for a swim step measured by distance; null otherwise.
    metres: int | None = Field(default=None, exclude_if=_absent)
    anchor: str
    # Low then high: a share of FTP, of LTHR or of threshold speed; for css, seconds per
    # 100 m added to CSS, negative faster.
    range: list[float]
    # Shares of FTP the range stands for, with lthr only; null otherwise.
    power_equivalent: list[float] | None = Field(default=None, exclude_if=_absent)


class TemplateRepeat(BaseModel):
    """Steps done `repeat` times over."""

    # Null when a level gives the count.
    repeat: int | None = Field(default=None, exclude_if=_absent)
    # The name of the level value that gives the count, one of first_level's and
    # last_level's; null when the repeat has its own.
    repeat_of_level: str | None = Field(default=None, exclude_if=_absent)
    steps: list[TemplateStep]


class LevelValue(BaseModel):
    """A value one level of a template gives its steps: a count, or a length in seconds."""

    name: str
    count: int | None = Field(default=None, exclude_if=_absent)
    seconds: int | None = Field(default=None, exclude_if=_absent)


class TemplateFill(BaseModel):
    """An easy session's length and its one target, as a fill template gives them."""

    shortest_seconds: int
    longest_seconds: int
    anchor: str
    range: list[float]
    power_equivalent: list[float] | None = Field(default=None, exclude_if=_absent)


class Template(BaseModel):
    # What `propose_changes`'s add_session and replace_session name it by (step 9 of
    # stage 4).
    id: str
    name: str
    description: str
    # A key session, or an easy one that fills the week.
    kind: str
    sport: str
    environment: str
    category: str
    # The triathlon format a key template is for (sprint, olympic, half or full); null
    # for one of every distance and for every fill template (long distance, stage 3).
    distance: str | None
    # A key template that is its sport's long session in a week that takes it; false for
    # every other and for every fill template (long distance, stage 3).
    long: bool
    # A key template's steps in the order they are done; null for a fill template, and
    # for a key template given earlier in the answer under the same name and distance,
    # whose steps and levels are those given there.
    steps: list[TemplateStep | TemplateRepeat] | None
    # How many levels its ladder has; null for a template without levels.
    level_count: int | None
    # The values of its first and its last level, in the file's order; null without levels.
    first_level: list[LevelValue] | None
    last_level: list[LevelValue] | None
    # A fill template's length and target; null for a key template.
    fill: TemplateFill | None


class MeantFor(BaseModel):
    """What the file is meant for: a discipline, and for a triathlon the formats it names
    (long distance, stage 3)."""

    discipline: str
    # In the order sprint, olympic, half, full; null when it names none.
    formats: list[str] | None
    # In the methodology page's words.
    sentence: str


class LongSession(BaseModel):
    sport: str
    # The most the long session may take of the week's time in its own sport, not of the
    # whole week's time.
    most_share_of_the_sports_week_time: float


class Rule(BaseModel):
    rule: str
    sentence: str


class Phase(BaseModel):
    name: str
    low: Shares
    moderate: Shares
    high: Shares
    key_sessions_per_week_min: int
    key_sessions_per_week_max: int
    progression: str
    # The phase's double threshold days; null for a phase that plans none.
    double_days: DoubleDays | None
    # How many weeks it lasts; null for a phase with no length of its own.
    weeks: int | None
    # The phase's own key templates, in the file's order, when they are not those of the
    # whole file; null when it takes those (long distance, stage 3).
    key_templates: list[Template] | None


class MethodologyResult(BaseModel):
    name: str
    version: int
    summary: str
    sports: list[str]
    # Null for a file meant for anything.
    meant_for: MeantFor | None
    sources: list[Source]
    distribution: Distribution
    key_sessions: KeySessions
    # Key templates first, then fill templates.
    templates: list[Template]
    long_session: list[LongSession]
    # The load progression, in words.
    progression: str
    rules: list[Rule]
    # Only the phases the file has, in the order base, build, peak, taper.
    phases: list[Phase]


def get_methodology(context: ToolContext, arguments: NoArguments) -> MethodologyResult:
    athlete = the_athlete(context)
    chosen = read_methodologies(context.session, athlete, context.methodologies).chosen
    if chosen is None:
        raise ToolRefusal(NONE_CHOSEN)
    return methodology_result(context.methodologies[chosen])


def methodology_result(loaded: LoadedMethodology) -> MethodologyResult:
    """What `get_methodology` answers for a loaded file. Pure: the coach notes' numbers are
    checked against it (`app.chat.notes`), so the two cannot drift apart."""
    detail = read_methodology(loaded)
    distribution = detail.distribution
    # The key templates whose steps are given already: the file's first, then each phase's
    # in order, so a template a phase repeats is given its steps once.
    given: list[KeyTemplate] = []
    templates = [
        _template(one, raw, given)
        for one, raw in zip(detail.templates, _file_templates(loaded), strict=True)
    ]
    phases = [
        Phase(
            name=one.name,
            low=_shares(one.low),
            moderate=_shares(one.moderate),
            high=_shares(one.high),
            key_sessions_per_week_min=one.per_week_min,
            key_sessions_per_week_max=one.per_week_max,
            progression=one.progression,
            double_days=_double_days(one.double_days),
            weeks=one.weeks,
            key_templates=None
            if one.key_templates is None
            else [
                _template(each, own, given)
                for each, own in zip(one.key_templates, raw.key_sessions.templates, strict=True)
            ],
        )
        for one, raw in zip(detail.phases, loaded.phases.values(), strict=True)
    ]
    return MethodologyResult(
        name=detail.name,
        version=detail.version,
        summary=detail.summary,
        sports=list(detail.sports),
        meant_for=_meant_for(detail.meant_for),
        sources=[
            Source(
                id=cited.id,
                title=one.title,
                author=one.author,
                year=one.year,
                url=one.url,
                supports=one.supports,
            )
            # The page shows the file's sources in the file's order, as the loader cites them.
            for cited, one in zip(loaded.sources, detail.sources, strict=True)
        ],
        distribution=Distribution(
            low=_shares(distribution.low),
            moderate=_shares(distribution.moderate),
            high=_shares(distribution.high),
            short_week_under_seconds=distribution.short_week_under_seconds,
            short_week_tolerance_seconds=distribution.short_week_tolerance_seconds,
        ),
        key_sessions=KeySessions(
            per_week_min=detail.key_sessions.per_week_min,
            per_week_max=detail.key_sessions.per_week_max,
            per_sport_most=[
                KeySessionsOfSport(sport=one.sport, most=one.max)
                for one in detail.key_sessions.per_sport_max
            ],
            double_days=_double_days(detail.key_sessions.double_days),
        ),
        templates=templates,
        long_session=[
            LongSession(sport=one.sport, most_share_of_the_sports_week_time=one.max_share_of_week)
            for one in detail.long_session
        ],
        progression=detail.progression,
        rules=[Rule(rule=one.rule, sentence=one.sentence) for one in detail.rules],
        phases=phases,
    )


def _template(
    one: MethodologyTemplate, raw: KeyTemplate | FillTemplate, given: list[KeyTemplate]
) -> Template:
    """A template as the page shows it, with its steps, levels or fill from the file's own
    (`raw`, the same template). A key template equal to one in `given` was given its steps
    and levels earlier in the answer, under the same name and distance, and is given none
    again (two templates of one name may differ in their distance); one
    that was not is added to `given`."""
    if raw.id != one.id:
        raise ValueError("the page's templates are the file's, in the file's order")
    page = {
        "id": one.id,
        "name": one.name,
        "description": one.description,
        "kind": one.kind,
        "sport": one.sport,
        "environment": one.environment,
        "category": one.category,
        "distance": one.distance,
        "long": one.long,
    }
    if isinstance(raw, FillTemplate):
        return Template(
            **page,
            steps=None,
            level_count=None,
            first_level=None,
            last_level=None,
            fill=_fill(raw),
        )
    if raw in given:
        return Template(
            **page,
            steps=None,
            level_count=None,
            first_level=None,
            last_level=None,
            fill=None,
        )
    given.append(raw)
    levels = raw.levels
    return Template(
        **page,
        steps=[_step_or_repeat(each) for each in raw.steps],
        level_count=None if levels is None else len(levels),
        first_level=None if levels is None else _level(levels[0]),
        last_level=None if levels is None else _level(levels[-1]),
        fill=None,
    )


def _file_templates(loaded: LoadedMethodology) -> list[KeyTemplate | FillTemplate]:
    """The file's templates in the page's order: key templates first, then fill templates."""
    methodology = loaded.methodology
    return [*methodology.key_sessions.templates, *methodology.fill_sessions.templates]


def _level(values: dict[str, int | str]) -> list[LevelValue]:
    # A count is written as a whole number and a duration as text (`KeyTemplate.level_values`).
    return [
        LevelValue(name=name, seconds=parse_duration(value))
        if isinstance(value, str)
        else LevelValue(name=name, count=value)
        for name, value in values.items()
    ]


def _step_or_repeat(one: Step | Repeat) -> TemplateStep | TemplateRepeat:
    if isinstance(one, Step):
        return _step(one)
    count = one.count
    return TemplateRepeat(
        repeat=None if isinstance(count, LevelRef) else count,
        repeat_of_level=count.level if isinstance(count, LevelRef) else None,
        steps=[_step(each) for each in one.steps],
    )


def _step(one: Step) -> TemplateStep:
    duration = one.duration
    return TemplateStep(
        kind=one.type,
        seconds=duration if isinstance(duration, int) else None,
        seconds_of_level=duration.level if isinstance(duration, LevelRef) else None,
        metres=one.distance_m,
        anchor=one.target.anchor,
        range=list(one.target.range),
        power_equivalent=_power_equivalent(one.target),
    )


def _fill(raw: FillTemplate) -> TemplateFill:
    return TemplateFill(
        shortest_seconds=raw.duration.min,
        longest_seconds=raw.duration.max,
        anchor=raw.target.anchor,
        range=list(raw.target.range),
        power_equivalent=_power_equivalent(raw.target),
    )


def _power_equivalent(target: AnyTarget) -> list[float] | None:
    return list(target.power_equivalent) if isinstance(target, LthrTarget) else None


def _meant_for(meant_for: MethodologyMeantFor | None) -> MeantFor | None:
    if meant_for is None:
        return None
    return MeantFor(
        discipline=meant_for.discipline,
        formats=None if meant_for.formats is None else list(meant_for.formats),
        sentence=meant_for.sentence,
    )


def _shares(zone: ZoneShares) -> Shares:
    return Shares(target_share=zone.target, min_share=zone.min, max_share=zone.max)


def _double_days(block: MethodologyDoubleDays | None) -> DoubleDays | None:
    if block is None:
        return None
    return DoubleDays(
        per_week_max=block.per_week_max,
        hours_between_min=block.hours_between_min,
        sentence=block.sentence,
    )


GET_METHODOLOGY = Tool(
    name="get_methodology",
    description=(
        "The methodology the athlete chose, as its page shows it: its summary, its sources,"
        " the shares of the week's time in the low, moderate and high zones (fractions of 0"
        " to 1), the key sessions a week, its session templates, the most a long session may"
        " take of the week's time in its own sport, the load progression, its rules, and each"
        " phase with its own shares, key sessions and length. `double_days`, null when the file"
        " plans none, is the most double threshold days a week (a day of exactly two threshold"
        " key sessions) and the least whole hours from the end of the first to the start of"
        " the second. `meant_for`, null for a file meant for anything, is the discipline and"
        " the triathlon formats the file is meant for; a key template's `distance`, null for"
        " one of every distance, is the format it is for, and `long` says it is its sport's"
        " long session in a week that takes it. A phase's `key_templates`, null when it takes"
        " the file's, are its own. A key template's `steps` are in the shape of a step you"
        " write with propose_sessions, a count or a length a level gives named by"
        " `repeat_of_level` or `seconds_of_level`, one of the names in `first_level` and"
        " `last_level`, the values of its ladder's first and last levels (`level_count`"
        " levels in all); `steps` is null for a template given earlier in the answer under the"
        " same name and distance. A fill template's `fill` is its shortest and longest length"
        " and its one target. A share above one is said as given, never as a percent. The steps are"
        " examples of the methodology's intensities to learn from, not a menu. Call it when"
        " the athlete asks what the methodology prescribes or why, and before you write"
        " sessions. Takes no arguments."
    ),
    arguments=NoArguments,
    label="Reading the methodology",
    run=get_methodology,
)
