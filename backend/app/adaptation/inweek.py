"""Adapt the rest of this week (spec 13.2; step 8 of stage 4).

Pure: no database, no clock, no I/O. Asked from a button on Planning, the rules look
at the week under way and propose one change through the editor's commands, which
the athlete previews and confirms; no job changes a week under way by itself
(decided on 2026-12-15).

The picks are the athlete's, made with the step's plan on 2026-12-18; the rulings are
the checker's, approved with it. Every rule, every change it proposes and every note
it gives has an id from a closed list here, with one fixed sentence beside it. A
sentence holds no number worked out from the athlete's data; the facts are fields.

The three rules, tried in this order, the first that proposes a change answering
(ruling 1):

1. `closed_day`: a session stands, from today on, on a day with no window; the week
   is made again around what is kept.
2. `red_readiness`: readiness is red; the next key session, today's or tomorrow's,
   moves 24 to 48 hours later, or becomes an easy session of the same sport and
   length (pick 1a).
3. `key_not_done`: a key session of a day before today was not done (pick 2a); one
   is made up in the week, on a free day or in the place of an easy session, and the
   session not done is marked skipped in the same change (a ruling of the checker
   during the build, provisional until the athlete confirms it).
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Literal
from uuid import UUID

from app.athlete.availability import Window, length_seconds
from app.athlete.preferences import Preferences
from app.editing.commands import (
    AddSession,
    Command,
    Editing,
    Held,
    MoveSession,
    RegenerateWeek,
    ReplaceSession,
    SkipSession,
)
from app.methodology.benchmark_rides import is_benchmark
from app.methodology.schema import FillTemplate
from app.planner.doubles import double_days

# The builder's own order of a sport's fill templates (`app.planner.fill`): no function of
# the planner answers "the easy template for this sport and place" by itself, so the
# rules take its order and the first template whose bounds hold the session's length.
from app.planner.fill import fill_templates
from app.validation.week import is_long, long_key_ids

# The rules, in the order they are tried (ruling 1).
Rule = Literal["closed_day", "red_readiness", "key_not_done"]
RULES: tuple[Rule, ...] = ("closed_day", "red_readiness", "key_not_done")

# The change a rule proposes, each with the sentence the change is stored with as its
# reason (`plan_change.why`, ruling 9).
Change = Literal["make_again", "move_key", "ease_key", "add_missed", "replace_easy"]
CHANGE_RULE: Mapping[Change, Rule] = {
    "make_again": "closed_day",
    "move_key": "red_readiness",
    "ease_key": "red_readiness",
    "add_missed": "key_not_done",
    "replace_easy": "key_not_done",
}
CHANGE_SENTENCES: Mapping[Change, str] = {
    "make_again": (
        "Sessions stand on days you have no window, so the rest of the week is made again"
        " around what you keep."
    ),
    "move_key": "Readiness is red, so the next key session moves later in the week.",
    "ease_key": (
        "Readiness is red and the next key session cannot move, so it becomes an easy"
        " session of the same sport and length."
    ),
    "add_missed": (
        "A key session was not done, so it is marked skipped and made up on a free day later"
        " in the week."
    ),
    "replace_easy": (
        "A key session was not done, so it is marked skipped and takes the place of an easy"
        " session later in the week."
    ),
}

# What a rule found: the sessions it speaks of, and what it leaves as it is.
Note = Literal[
    "on_closed_day",
    "locked_on_closed_day",
    "trained_on_closed_day",
    "red_next_key",
    "red_key_locked",
    "red_key_trained",
    "red_key_written",
    "red_key_stays",
    "red_no_key",
    "not_done",
    "not_done_one_a_week",
    "not_done_made_up",
    "not_done_no_day",
    "not_done_written",
]
NOTE_RULE: Mapping[Note, Rule] = {
    "on_closed_day": "closed_day",
    "locked_on_closed_day": "closed_day",
    "trained_on_closed_day": "closed_day",
    "red_next_key": "red_readiness",
    "red_key_locked": "red_readiness",
    "red_key_trained": "red_readiness",
    "red_key_written": "red_readiness",
    "red_key_stays": "red_readiness",
    "red_no_key": "red_readiness",
    "not_done": "key_not_done",
    "not_done_one_a_week": "key_not_done",
    "not_done_made_up": "key_not_done",
    "not_done_no_day": "key_not_done",
    "not_done_written": "key_not_done",
}
NOTE_SENTENCES: Mapping[Note, str] = {
    "on_closed_day": "This session stands on a day you have no window.",
    "locked_on_closed_day": "This session is locked, so it stays on a day you have no window.",
    "trained_on_closed_day": (
        "This session was already trained, so it stays on a day you have no window."
    ),
    "red_next_key": "Readiness is red and this is the next key session.",
    "red_key_locked": "This key session is locked, so it is left as it is.",
    "red_key_trained": "This key session was already trained, so it is left as it is.",
    "red_key_written": (
        "The coach wrote this key session and it cannot move, so it is left as it is."
    ),
    "red_key_stays": (
        "This key session can neither move nor become an easy session, so it is left as it is."
    ),
    "red_no_key": "Readiness is red, and no key session is planned for today or tomorrow.",
    "not_done": "This key session was not done.",
    "not_done_one_a_week": "Another key session is made up this week, so this one is dropped.",
    "not_done_made_up": "A key session was already made up this week, so this one is dropped.",
    "not_done_no_day": "No day left this week can take this key session, so it is dropped.",
    "not_done_written": "The coach wrote this key session, so it is not made up and is dropped.",
}

# Said when no rule proposes a change.
NOTHING = "Nothing in this week needs adapting now."
# Said when a rule after the one that answered would change something too.
AGAIN = "Something else was found: apply this change, then adapt the week again."


# How many days after a key session's day it may move to (pick 1a: 24 to 48 hours later).
MOVE_DAYS = (1, 2)


@dataclass(frozen=True)
class WeekNow:
    """The week under way as the rules read it.

    `held` are every stored session of the week, deleted ones included, and `editing`
    what the editor applies commands in: the week, today, the methodology and phase,
    the week's thresholds and `trained`, the sessions paired with an activity.
    `windows` are each day's windows as they hold now, the closed days and the single
    days included, as the week is judged against. `now` is the time on the athlete's
    clock today; `red` whether readiness is red as the Calendar reads it;
    `preferences` the athlete's, for the order of the easy templates; `made_up`
    whether the week already holds an applied change of `key_not_done` that is not
    reverted (`is_made_up`).
    """

    held: tuple[Held, ...]
    editing: Editing
    windows: Mapping[date, Sequence[Window]]
    now: time
    red: bool
    preferences: Preferences
    made_up: bool


# Whether a list of commands passes: the editor applies them without a refusal and its
# preview marks no violation new (ruling 5). The only judge of spacing and of a window.
Judge = Callable[[Sequence[Command]], bool]


@dataclass(frozen=True)
class Found:
    """What a rule found: its note and the session it speaks of, or None."""

    case: Note
    session: Held | None

    @property
    def rule(self) -> Rule:
        return NOTE_RULE[self.case]

    @property
    def sentence(self) -> str:
        return NOTE_SENTENCES[self.case]


@dataclass(frozen=True)
class Proposal:
    """The change a rule proposes: its id and the editor's commands."""

    case: Change
    commands: tuple[Command, ...]

    @property
    def rule(self) -> Rule:
        return CHANGE_RULE[self.case]

    @property
    def sentence(self) -> str:
        return CHANGE_SENTENCES[self.case]


@dataclass(frozen=True)
class Adaptation:
    """What the rules answer: every finding in the order of the rules, then of the week;
    the first proposal in the order of the rules, or None; and the rules after it that
    would propose a change too."""

    found: tuple[Found, ...]
    proposal: Proposal | None
    waiting: tuple[Rule, ...]


@dataclass(frozen=True)
class _Answer:
    found: tuple[Found, ...]
    proposal: Proposal | None


def adapt(week: WeekNow, passes: Judge) -> Adaptation:
    """The three rules on the week under way (ruling 1): each is worked out on the week as
    it stands; the first that proposes a change answers, and the later ones that would
    propose one too wait for another press."""
    answers = [_closed_day(week), _red_readiness(week, passes), _key_not_done(week, passes)]
    proposing = [at for at, one in enumerate(answers) if one.proposal is not None]
    return Adaptation(
        found=tuple(found for one in answers for found in one.found),
        proposal=answers[proposing[0]].proposal if proposing else None,
        waiting=tuple(RULES[at] for at in proposing[1:]),
    )


def _standing(week: WeekNow) -> list[Held]:
    """The sessions that stand, by day, then start."""
    return sorted(
        (one for one in week.held if one.status == "planned"),
        key=lambda one: (one.session.day, one.session.start),
    )


def _id(one: Held) -> UUID:
    """The id of a session read from the table, which every such session has."""
    if one.id is None:
        raise ValueError("the rules read only stored sessions")
    return one.id


def _trained(week: WeekNow, one: Held) -> bool:
    return one.id is not None and one.id in week.editing.trained


# --- (a) a session on a closed day ----------------------------------------------------------


def _closed_day(week: WeekNow) -> _Answer:
    """Ruling 2: a session that stands, from today on, on a day with no window. The week is
    made again around what is kept; a locked or a trained session stays and is named as
    left. Whether the week can be made again is the editor's to say. A benchmark ride is
    not looked at (step B2): a week made again keeps it, so making it again would leave it
    where it is."""
    today = week.editing.today
    found: list[Found] = []
    for one in _standing(week):
        if one.session.day < today or week.windows.get(one.session.day):
            continue
        if is_benchmark(one.session.template_id) and not (one.locked or _trained(week, one)):
            continue
        if one.locked:
            found.append(Found("locked_on_closed_day", one))
        elif _trained(week, one):
            found.append(Found("trained_on_closed_day", one))
        else:
            found.append(Found("on_closed_day", one))
    proposes = any(one.case == "on_closed_day" for one in found)
    return _Answer(
        found=tuple(found),
        proposal=Proposal("make_again", (RegenerateWeek(),)) if proposes else None,
    )


# --- (b) readiness red ------------------------------------------------------------------------


def _fits(window: Window, one: Held) -> bool:
    """The window allows the session's sport and is long enough for it from its start."""
    session = one.session
    allows = window.sports is None or session.sport in window.sports
    return allows and length_seconds(window) >= session.seconds


def _red_readiness(week: WeekNow, passes: Judge) -> _Answer:
    """Ruling 3, as the checker corrected it: the next key session is the first standing key
    session of today or tomorrow that is not locked and not trained, the engine's or the
    coach's. It moves to the day after its day, else the one after that, inside the week,
    at the start of the first window there that fits and passes; else, with a template,
    it becomes the easy session of the same sport and length the builder would take. A
    written one that cannot move, or one that can do neither, is left. A later key session
    is left alone."""
    if not week.red:
        return _Answer(found=(), proposal=None)
    editing = week.editing
    today = editing.today
    near = [
        one
        for one in _standing(week)
        if one.session.key and today <= one.session.day <= today + timedelta(days=1)
    ]
    if not near:
        return _Answer(found=(Found("red_no_key", None),), proposal=None)
    found: list[Found] = []
    for one in near:
        if one.locked:
            found.append(Found("red_key_locked", one))
            continue
        if _trained(week, one):
            found.append(Found("red_key_trained", one))
            continue
        found.append(Found("red_next_key", one))
        moved = _moved(week, one, passes)
        if moved is not None:
            return _Answer(found=tuple(found), proposal=Proposal("move_key", (moved,)))
        if one.session.written is not None:
            found.append(Found("red_key_written", one))
            return _Answer(found=tuple(found), proposal=None)
        eased = _eased(week, one, passes)
        if eased is not None:
            return _Answer(found=tuple(found), proposal=Proposal("ease_key", (eased,)))
        found.append(Found("red_key_stays", one))
        return _Answer(found=tuple(found), proposal=None)
    return _Answer(found=tuple(found), proposal=None)


def _moved(week: WeekNow, one: Held, passes: Judge) -> MoveSession | None:
    session_id = _id(one)
    last_day = week.editing.week.last_day
    for days in MOVE_DAYS:
        day = one.session.day + timedelta(days=days)
        if day > last_day:
            return None
        for window in sorted(week.windows.get(day, ()), key=lambda each: each.start):
            if not _fits(window, one):
                continue
            command = MoveSession(session=session_id, day=day, start=window.start)
            if passes([command]):
                return command
    return None


def easy_template(week: WeekNow, one: Held) -> FillTemplate | None:
    """The easy template a key session is eased to: of the fill templates of its sport in
    the order the week builder tries them (`app.planner.fill`, the athlete's preferred
    environment for a ride first), the first whose bounds hold the session's length;
    None when none does."""
    editing = week.editing
    session = one.session
    phase = editing.methodology.phase(editing.phase)
    for template in fill_templates(phase, week.preferences, editing.snapshot, session.sport):
        if template.duration.min <= session.seconds <= template.duration.max:
            return template
    return None


def _eased(week: WeekNow, one: Held, passes: Judge) -> ReplaceSession | None:
    template = easy_template(week, one)
    if template is None:
        return None
    command = ReplaceSession(session=_id(one), template=template.id, level=None)
    return command if passes([command]) else None


# --- (c) a key session not done ------------------------------------------------------------


def _key_not_done(week: WeekNow, passes: Judge) -> _Answer:
    """Ruling 4 and pick 2a: a standing key session of a day before today that no activity
    carried out, not the second of a double day. One is made up in a week: tried in the
    order of the week, the first that finds a day; every other is dropped. A session the
    coach wrote has no template to make it up from, and is dropped. When the week already
    holds a session made up, every one is dropped."""
    editing = week.editing
    today = editing.today
    standing = _standing(week)
    phase = editing.methodology.phase(editing.phase)
    seconds = {pair[1] for pair in double_days((one.session for one in standing), phase).values()}
    candidates = [
        one
        for one in standing
        if one.session.key
        and one.session.day < today
        and not _trained(week, one)
        and not any(one.session is second for second in seconds)
    ]
    found: list[Found] = []
    proposal: Proposal | None = None
    for one in candidates:
        if week.made_up:
            found.append(Found("not_done_made_up", one))
        elif one.session.written is not None:
            found.append(Found("not_done_written", one))
        elif proposal is not None:
            found.append(Found("not_done_one_a_week", one))
        else:
            proposal = _made_up(week, one, passes)
            found.append(Found("not_done" if proposal is not None else "not_done_no_day", one))
    return _Answer(found=tuple(found), proposal=proposal)


def _made_up(week: WeekNow, missed: Held, passes: Judge) -> Proposal | None:
    """The first day from today on that takes the session missed, earliest first: an empty
    day with a window it fits, as a new session of the same template and level; or a day
    whose only session is an easy one of the same sport, not its sport's long session
    (`is_long`, as the validator and the builder read it), not locked, not trained and
    not the coach's, replaced by it. The long session is never replaced: it matters more
    than the session made up (a ruling of the checker during step 8 of stage 4). Nor is a
    benchmark ride (step B2), which only the athlete puts in a week or takes out. Today
    counts only from now on the athlete's clock. The session missed is skipped first, in
    the same change."""
    editing = week.editing
    session = missed.session
    template = session.template_id
    if template is None:
        raise ValueError("a session the coach wrote is not made up")
    # The session not done is marked skipped in the same change: it was not done, and so
    # it is no key session of the week any more (the checker's ruling of step 8 of stage 4).
    skip = SkipSession(session=_id(missed))
    long_ids = long_key_ids(editing.methodology.phase(editing.phase))
    day = editing.today
    while day <= editing.week.last_day:
        listed = [one for one in week.held if one.status != "deleted" and one.session.day == day]
        if not listed:
            for window in sorted(week.windows.get(day, ()), key=lambda each: each.start):
                if day == editing.today and window.start <= week.now:
                    continue
                if not _fits(window, missed):
                    continue
                add = AddSession(
                    day=day,
                    start=window.start,
                    template=template,
                    level=session.level,
                    seconds=None,
                )
                if passes([skip, add]):
                    return Proposal("add_missed", (skip, add))
        elif len(listed) == 1:
            (easy,) = listed
            if (
                easy.status == "planned"
                and not easy.session.key
                and not is_long(easy.session, long_ids)
                and easy.session.sport == session.sport
                and easy.session.written is None
                and not is_benchmark(easy.session.template_id)
                and not easy.locked
                and not _trained(week, easy)
                and (day > editing.today or easy.session.start > week.now)
            ):
                replace = ReplaceSession(session=_id(easy), template=template, level=session.level)
                if passes([skip, replace]):
                    return Proposal("replace_easy", (skip, replace))
        day += timedelta(days=1)
    return None


def is_made_up(commands: Sequence[Command], key_templates: Sequence[str]) -> bool:
    """Whether the commands of a change the engine drafted made a key session up (`add_missed`
    or `replace_easy`): an add, or a replace with a key template. A move and an ease of
    readiness, and a week made again, are not."""
    return any(
        isinstance(one, AddSession)
        or (isinstance(one, ReplaceSession) and one.template in key_templates)
        for one in commands
    )
