"""The tool `propose_brief`: the coach drafts a brief of the week Generate makes now
(spec 15; step C3 of the coach).

The engine builds the week from the draft and checks it, as Generate would at the
same moment, and nothing is stored: the planner's draft (`store.draft_week`)
reads what Generate reads, makes the plan in memory and takes no lock. The
athlete generates the week from the card the panel shows, never the coach.

The draft is judged in this order, each refusal a fixed sentence: the reason
(empty once trimmed, too long, or holding a written number, as the number check
reads one); a list that names a sport or a weekday twice; a draft that sets no
part; the brief's shape, as Generate's route judges it (`brief_of`); and what is
missing, in Generate's sentences. From there the answer is a result, never an
error, so the coach reads a refused brief and can change it: the brief as the
engine read it, the sentence of a brief or a week the engine refuses, what
Generate would answer if the athlete pressed now, and the week built
(`made_week`, which shows a week made as a stored week is shown).

Every length is in a field whose name ends in `_seconds`, as the number check
reads it. The arguments carry no bound in their schema: every range is judged
in code.
"""

from collections.abc import Mapping, Sequence
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.api.plan import (
    NOT_A_BRIEF,
    WHY_MOST,
    WHY_TOO_LONG,
    BrickSent,
    BriefSent,
    BriefShapeRefused,
    KeySent,
    MadeWeek,
    WeekBriefSet,
    brief_of,
    made_week,
    read_brief_options,
)
from app.api.planned import MadeSession
from app.athlete.availability import WEEKDAYS, Weekday, clock_text
from app.athlete.bricks import BrickKind
from app.athlete.inputs import Refused
from app.chat.numbers import holds_a_number
from app.chat.tool import Tool, ToolContext, ToolRefusal
from app.chat.tools.common import DoubleDayLeftOut, DoublePlace, double_place, the_athlete
from app.chat.tools.week import WeekWarning
from app.db.models import Athlete
from app.methodology.schema import Sport
from app.planner.brief import WeekBrief
from app.planner.fill import SPORTS
from app.planner.plan import BriefRefusal, MadePlan, refusal_text
from app.planner.store import draft_week
from app.validation.violation import Violation

# The fixed sentences the draft is refused with, besides Generate's own.
NO_REASON = "A brief needs its reason"
REASON_HOLDS_A_NUMBER = (
    "The reason holds no number. Write it in plain words; the brief's own parts show the numbers"
)
SETS_NOTHING = "A brief sets at least one part"


# --- the arguments ----------------------------------------------------------------------------


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SplitPart(_Closed):
    sport: Sport = Field(description="A planned sport.")
    percent: int = Field(description="Its share of the week's time, a whole percent.")


class BrickPart(_Closed):
    day: Weekday = Field(description="A brick day get_brief_options lists.")
    kind: BrickKind = Field(description="A kind get_brief_options allows on that day.")


class DayPart(_Closed):
    day: Weekday = Field(description="A planned day get_brief_options lists.")
    sports: list[Sport] = Field(
        description="The sports wanted that day, among those its windows allow; at least one."
    )


class KeyPart(_Closed):
    template: str = Field(description="The id of a key template get_brief_options lists.")
    level: int | None = Field(
        description=(
            "The index of its level, from 0, below its number of levels; null for the level"
            " the engine would give it."
        )
    )


class LongPart(_Closed):
    sport: Sport = Field(description="A sport get_brief_options lists under long.")
    seconds: int = Field(
        description="The length of its long session, one of the lengths get_brief_options lists."
    )


class ProposeArguments(_Closed):
    load: int | None = Field(
        description=(
            "The load the week aims at, a whole number from 0. Above the most get_brief_options"
            " gives, it is taken as asked and the ramp rule's finding is a warning of the week,"
            " unless above_most is refused. Null leaves it to the methodology."
        )
    )
    split: list[SplitPart] | None = Field(
        description=(
            "Each planned sport's share of the week, once each, the percents on the split's"
            " steps and adding up to 100. Null leaves it to the methodology."
        )
    )
    bricks: list[BrickPart] | None = Field(
        description=(
            "The bricks of the week, one a day at most; the empty list asks for no brick. Null"
            " leaves it to the methodology."
        )
    )
    days: list[DayPart] | None = Field(
        description=(
            "The sports wanted on some planned days, each day once. A day not listed, and"
            " every day when null, is left to the methodology."
        )
    )
    keys: list[KeyPart] | None = Field(
        description=(
            "The week's key sessions; the empty list asks for none. Null leaves them to the"
            " methodology."
        )
    )
    long: list[LongPart] | None = Field(
        description=(
            "The length of each sport's long session, each sport once. Null leaves them to the"
            " methodology."
        )
    )
    why: str = Field(
        description=(
            "Your reason for the brief, in plain words with no number, in the language the"
            " athlete writes in; at most 500 characters. It is stored with the week when the"
            " athlete generates it."
        )
    )


# --- the result -------------------------------------------------------------------------------


class DraftShare(BaseModel):
    sport: str
    percent: int


class DraftBrick(BaseModel):
    day: str
    # The kind of brick: the sports of its legs in order.
    kind: str


class DraftDay(BaseModel):
    day: str
    # In the order bike, run, swim.
    sports: list[str]


class DraftKey(BaseModel):
    template: str
    # The template's name in the methodology file, or its id when the file names no
    # such template in the week's phase.
    name: str
    # The index of the level asked, from 0; null for the level the engine gives it.
    level: int | None


class DraftLong(BaseModel):
    sport: str
    length_seconds: int


class DraftBrief(BaseModel):
    """The brief as the engine read it. A part is null when the draft left it to the
    methodology."""

    # The coach's reason, trimmed.
    why: str
    load: float | None
    # In the order bike, run, swim.
    split: list[DraftShare] | None
    # In weekday order; the empty list when the draft asked for no brick.
    bricks: list[DraftBrick] | None
    # In weekday order.
    days: list[DraftDay] | None
    # As asked; the empty list when the draft asked for no key session.
    keys: list[DraftKey] | None
    # In the order bike, run, swim.
    long: list[DraftLong] | None


class DraftSportSum(BaseModel):
    """What one of the plan's sports adds up to in the week built."""

    sport: str
    planned_seconds: int
    load: float
    # Its time over the week's, a fraction.
    share: float


class DraftLeftOut(BaseModel):
    """A brick the draft asked that the week built does not hold."""

    day: date
    kind: str
    sentence: str


class DraftSession(BaseModel):
    """A session of the week built. It has no id: nothing is stored."""

    day: date
    # "HH:MM" on the athlete's own clock.
    start: str
    length_seconds: int
    title: str
    sport: str
    # trainer, outdoor, pool or open water.
    environment: str
    key: bool
    # The index of its template's level, from 0; null for a template without levels.
    level: int | None
    load: float
    # Why it is in its week.
    reason: str
    # The kind of brick it is a leg of, its place from 1 and how many legs; null for none.
    brick_kind: str | None
    brick_leg: int | None
    brick_legs: int | None
    # Its place among a double threshold day's two sessions; left out of the result for
    # none, so a draft stored before this field reads as it was written
    # (`app.chat.drafts`; double-threshold days, stage 3).
    double: DoublePlace | None = Field(default=None, exclude_if=lambda value: value is None)


class DraftWeek(BaseModel):
    """The week the engine built from the draft."""

    target_load: float
    # What set the target load: brief when the draft set the load, else progression,
    # ramp or ceiling.
    set_by: str
    # The sum of its sessions' loads and of their lengths.
    load: float
    planned_seconds: int
    # Each of the plan's sports, in the order bike, run, swim.
    by_sport: list[DraftSportSum]
    # What stopped the easy training from being longer.
    limited_by: str
    # By day.
    left_out: list[DraftLeftOut]
    # The double threshold days the athlete wished of the week that it does not hold, by
    # weekday; left out of the result when there is none, so a draft stored before this
    # field reads as it was written (`app.chat.drafts`; double-threshold days, stage 3).
    doubles_left_out: list[DoubleDayLeftOut] = Field(
        default_factory=list, exclude_if=lambda value: not value
    )
    # By day, then start.
    sessions: list[DraftSession]
    # The rules the week breaks, as Planning lists them: what the ramp rule finds of a
    # load asked above the most, taken as asked (step C4 of the coach, as the athlete's
    # own brief since 2026-12-11). Left out of the result when there is none, so a draft
    # stored before this field reads as it was written (`app.chat.drafts`).
    warnings: list[WeekWarning] = Field(default_factory=list, exclude_if=lambda value: not value)


class ProposeResult(BaseModel):
    # The week Generate makes now, Monday to Sunday.
    week_start: date
    week_end: date
    brief: DraftBrief
    # Why the engine refuses the brief or the week built from it; null when it built
    # the week. Change the brief and draft again.
    refused: str | None
    # Why Generate would refuse the week built whatever the athlete answers: the week
    # holds a session locked by hand. Null when nothing is in the way, and when refused.
    in_the_way: str | None
    # The week is already planned, so generating replaces it; null when refused.
    replaces: bool | None
    # The planned week was changed by hand, so replacing it drops those changes; null
    # when refused.
    edited: bool | None
    # The plan already stored is the one this brief makes, so generating writes nothing;
    # null when refused.
    same_as_planned: bool | None
    # Null when refused.
    week: DraftWeek | None


# --- the draft --------------------------------------------------------------------------------


def propose_brief(context: ToolContext, arguments: ProposeArguments) -> ProposeResult:
    why = arguments.why.strip()
    if not why:
        raise ToolRefusal(NO_REASON)
    if len(why) > WHY_MOST:
        raise ToolRefusal(WHY_TOO_LONG)
    if holds_a_number(why):
        raise ToolRefusal(REASON_HOLDS_A_NUMBER)
    try:
        brief, why = brief_of_draft(arguments)
    except DraftRefused as refused:
        raise ToolRefusal(refused.sentence) from None
    athlete = the_athlete(context)
    try:
        draft = draft_week(
            context.session,
            athlete,
            context.methodologies,
            context.threshold_tests,
            context.now,
            brief=brief,
            why=why,
            by="coach",
        )
    except Refused as refused:
        # Generate's sentence as its route writes it, without the last full stop.
        raise ToolRefusal(refused.sentence.removesuffix(".")) from None
    made = draft.made
    if isinstance(made, MadePlan):
        answer = draft.answer
        if answer is None:
            # A plan made is always judged (`draft_week`).
            raise RuntimeError("a draft's plan made has no judgement")
        week = made_week(made, context.methodologies, context.threshold_tests)
        warnings = made.built.warnings
        return ProposeResult(
            week_start=draft.week.first_day,
            week_end=draft.week.last_day,
            brief=_brief_made(week.brief, why)
            if week.brief is not None
            else _brief_asked(brief, why, {}),
            refused=None,
            in_the_way=None if answer.in_the_way is None else answer.in_the_way.removesuffix("."),
            replaces=answer.planned,
            edited=answer.edited,
            same_as_planned=answer.stored is not None,
            week=_week(week, warnings),
        )
    return ProposeResult(
        week_start=draft.week.first_day,
        week_end=draft.week.last_day,
        brief=_brief_asked(brief, why, _template_names(context, athlete)),
        # The sentences as Generate's route writes them: a brief's have no full stop to
        # drop, a week's lose its last.
        refused=made.sentence
        if isinstance(made, BriefRefusal)
        else refusal_text(made).removesuffix("."),
        in_the_way=None,
        replaces=None,
        edited=None,
        same_as_planned=None,
        week=None,
    )


class DraftRefused(Exception):
    """A draft whose brief cannot be (`brief_of_draft`): `sentence` is its fixed sentence,
    `NOT_A_BRIEF`, `SETS_NOTHING` or one of `brief_of`'s."""

    def __init__(self, sentence: str) -> None:
        super().__init__(sentence)
        self.sentence = sentence


def brief_of_draft(arguments: ProposeArguments) -> tuple[WeekBrief, str]:
    """The planner's brief of a draft and its reason, trimmed: the one shaping of a draft's
    arguments. The tool asks it once the reason is judged, and the coach's route asks it
    of the stored arguments, to generate the week and to say whether a week was generated
    with this brief (step C3 of the coach).

    It does not judge the reason, which was judged when the draft was made. Refused with
    `DraftRefused` and a fixed sentence, in this order: a list that names a sport or a
    weekday twice (`NOT_A_BRIEF`), a draft that sets no part (`SETS_NOTHING`), and the
    brief's shape as Generate's route judges it (`brief_of`).
    """
    why = arguments.why.strip()
    if _names_one_twice(arguments):
        raise DraftRefused(NOT_A_BRIEF)
    parts = (
        arguments.load,
        arguments.split,
        arguments.bricks,
        arguments.days,
        arguments.keys,
        arguments.long,
    )
    if all(one is None for one in parts):
        raise DraftRefused(SETS_NOTHING)
    try:
        brief, _ = brief_of(_sent(arguments, why))
    except BriefShapeRefused as refused:
        raise DraftRefused(refused.sentence) from None
    if brief is None:
        # Only a brief that sets no part is none, and that was refused above.
        raise DraftRefused(SETS_NOTHING)
    return brief, why


def _names_one_twice(arguments: ProposeArguments) -> bool:
    """Whether a list names a sport or a weekday twice: the split, the days and the long
    sessions by their key, the bricks by their weekday. Never merged."""
    named: list[Sequence[str]] = [
        [] if arguments.split is None else [one.sport for one in arguments.split],
        [] if arguments.days is None else [one.day for one in arguments.days],
        [] if arguments.long is None else [one.sport for one in arguments.long],
        [] if arguments.bricks is None else [one.day for one in arguments.bricks],
    ]
    return any(len(set(one)) != len(one) for one in named)


def _sent(arguments: ProposeArguments, why: str) -> BriefSent:
    """The draft as Generate's route takes a brief, with no sport or weekday named twice."""
    return BriefSent(
        load=None if arguments.load is None else float(arguments.load),
        split=None
        if arguments.split is None
        else {one.sport: float(one.percent) for one in arguments.split},
        bricks=None
        if arguments.bricks is None
        else [BrickSent(day=one.day, kind=one.kind) for one in arguments.bricks],
        days=None
        if arguments.days is None
        else {one.day: list(one.sports) for one in arguments.days},
        keys=None
        if arguments.keys is None
        else [KeySent(template=one.template, level=one.level) for one in arguments.keys],
        long=None if arguments.long is None else {one.sport: one.seconds for one in arguments.long},
        why=why,
    )


def _brief_made(brief: WeekBriefSet, why: str) -> DraftBrief:
    """The brief of a week built, as the stored week would show it."""
    return DraftBrief(
        why=why,
        load=brief.load,
        split=None
        if brief.split is None
        else [DraftShare(sport=one.sport, percent=one.percent) for one in brief.split],
        bricks=None
        if brief.bricks is None
        else [DraftBrick(day=one.day, kind=one.kind) for one in brief.bricks],
        days=None
        if brief.days is None
        else [DraftDay(day=one.day, sports=list(one.sports)) for one in brief.days],
        keys=None
        if brief.keys is None
        else [
            DraftKey(template=one.template, name=one.name, level=one.level) for one in brief.keys
        ],
        long=None
        if brief.long is None
        else [DraftLong(sport=one.sport, length_seconds=one.seconds) for one in brief.long],
    )


def _brief_asked(brief: WeekBrief, why: str, names: Mapping[str, str]) -> DraftBrief:
    """The brief the engine refused, in the order a week built would show it, each key
    session named by `names` or by its id."""
    split, days, long = brief.split, brief.days, brief.long
    return DraftBrief(
        why=why,
        load=brief.load,
        split=None
        if split is None
        else [DraftShare(sport=sport, percent=split[sport]) for sport in SPORTS if sport in split],
        bricks=None
        if brief.bricks is None
        else [DraftBrick(day=day, kind=kind) for day, kind in brief.bricks],
        days=None
        if days is None
        else [DraftDay(day=day, sports=list(days[day])) for day in WEEKDAYS if day in days],
        keys=None
        if brief.keys is None
        else [
            DraftKey(
                template=one.template, name=names.get(one.template, one.template), level=one.level
            )
            for one in brief.keys
        ],
        long=None
        if long is None
        else [
            DraftLong(sport=sport, length_seconds=long[sport]) for sport in SPORTS if sport in long
        ],
    )


def _template_names(context: ToolContext, athlete: Athlete) -> dict[str, str]:
    """The names of the key templates of the week's phase, as get_brief_options gives them;
    none when that read refuses."""
    try:
        options = read_brief_options(
            context.session, athlete, context.methodologies, context.threshold_tests, context.now
        )
    except Refused:
        return {}
    return {one.id: one.name for one in options.keys.templates}


def _week(week: MadeWeek, warnings: Sequence[Violation] = ()) -> DraftWeek:
    return DraftWeek(
        target_load=week.target_load,
        set_by=week.set_by,
        load=week.load,
        planned_seconds=week.seconds,
        by_sport=[
            DraftSportSum(
                sport=one.sport, planned_seconds=one.seconds, load=one.load, share=one.share
            )
            for one in week.by_sport
        ],
        limited_by=week.limited_by.sentence,
        left_out=[
            DraftLeftOut(day=one.day, kind=one.kind, sentence=one.sentence) for one in week.left_out
        ],
        doubles_left_out=[
            DoubleDayLeftOut(day=one.day, sentence=one.sentence) for one in week.doubles_left_out
        ],
        sessions=[_session(one) for one in week.sessions],
        warnings=[_warning(one) for one in warnings],
    )


def _warning(one: Violation) -> WeekWarning:
    """A rule the week built breaks, where it is and its fixed sentence, as `get_week`
    gives a stored week's."""
    start = one.where.start
    return WeekWarning(
        day=one.where.day,
        start=None if start is None else clock_text(start),
        sentence=one.sentence,
    )


def _session(one: MadeSession) -> DraftSession:
    return DraftSession(
        day=one.day,
        start=one.start,
        length_seconds=one.seconds,
        title=one.title,
        sport=one.sport,
        environment=one.environment,
        key=one.key,
        level=one.level,
        load=one.load,
        reason=one.reason.sentence,
        brick_kind=None if one.brick is None else one.brick.kind,
        brick_leg=None if one.brick is None else one.brick.leg,
        brick_legs=None if one.brick is None else one.brick.legs,
        double=double_place(one.double),
    )


PROPOSE_BRIEF = Tool(
    name="propose_brief",
    description=(
        "Drafts a brief of the week Generate makes now. The engine builds the week from it"
        " and checks it; nothing is stored, and the athlete generates the week from the card"
        " the panel shows. Call get_brief_options first and choose each value among those it"
        " allows. Set only the parts you have a reason for: a part left null is filled by the"
        " methodology, as in any brief. `why` is your reason in plain words with no number."
        " One draft an answer. The result gives the brief as the engine read it, with its"
        " numbers; `refused`, the engine's sentence when it refuses the brief or the week,"
        " so you change the brief and draft again; what Generate would answer now"
        " (`in_the_way`, `replaces`, `edited`, `same_as_planned`); and the week built, with"
        " its sessions and, given only when there are some, the rules it breaks (`warnings`)."
        " A session's `double`, given only for one, is its place in a double"
        " threshold day; `doubles_left_out`, given only when there is one, the double threshold"
        " days the athlete wished that the week does not hold."
    ),
    arguments=ProposeArguments,
    label="Drafting the week's brief",
    run=propose_brief,
    once_an_answer=True,
)
