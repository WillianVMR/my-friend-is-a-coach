"""The tool `get_methodology`: the chosen methodology as its page shows it (spec 15; step C1
of the coach).

Read from the methodology page's own read (`app.api.methodologies`), with each source's
id from the loaded file, which the page does not show (step C2 of the coach). Shares
stay fractions of 0 to 1 and durations whole seconds, as the file holds them.
"""

from pydantic import BaseModel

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
from app.methodology.loader import LoadedMethodology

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


class Template(BaseModel):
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
        templates=[_template(one) for one in detail.templates],
        long_session=[
            LongSession(sport=one.sport, most_share_of_the_sports_week_time=one.max_share_of_week)
            for one in detail.long_session
        ],
        progression=detail.progression,
        rules=[Rule(rule=one.rule, sentence=one.sentence) for one in detail.rules],
        phases=[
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
                else [_template(each) for each in one.key_templates],
            )
            for one in detail.phases
        ],
    )


def _template(one: MethodologyTemplate) -> Template:
    return Template(
        name=one.name,
        description=one.description,
        kind=one.kind,
        sport=one.sport,
        environment=one.environment,
        category=one.category,
        distance=one.distance,
        long=one.long,
    )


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
        " the file's, are its own. Call it when the athlete asks"
        " what the methodology prescribes or why. Takes no arguments."
    ),
    arguments=NoArguments,
    label="Reading the methodology",
    run=get_methodology,
)
