"""What a double threshold day is (spec 9.5, R77; double-threshold days, stage 3).

This is the one definition. No session carries a mark: a double day is worked
out from what a day holds. On a week whose phase's file has a `double_days`
block (`KeySessions.double_days`), a double day is a day holding exactly two key
sessions, both threshold sessions, that is key sessions of category
`moderate`. Nothing else decides it: not the level, not the hours between the
two, not the sports, not the weekday, not how many such days a week holds.
Those are faults a double day can have, which W-DOUBLE reports
(`app.validation.week`).

The validator asks it first, for W-DOUBLE and for what a double day does to
W-SPACING and W-KEYS; the week builder and the routes are to ask the same
function. It is pure: no table, no clock.

What the week builder plans is here too (piece 4): which wished days a week
tries (`asked_days`, R1), what each holds (`planned_doubles`, R2) and which
wished days a built week left out, with its sentence (`left_out`, `LEFT_OUT`,
R5). The builder places them and builds the week around them
(`app.planner.week.weeks_by_count`); it never plans one on a day the athlete did
not name. Which weeks wish double days at all is `wished` (piece 4b): build weeks
only.
"""

from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time

from app.athlete.availability import WEEKDAYS, Weekday, Window
from app.athlete.week import Week, week_of
from app.methodology.schema import KeyTemplate, LevelRef, Methodology, Repeat, Sport, Step
from app.planner.model import PlannedSession, Snapshot
from app.planner.outline import WeekKind
from app.planner.sessions import can_resolve, key_session


def is_threshold(session: PlannedSession) -> bool:
    """Whether the session is a threshold session: a key session of category `moderate`."""
    return session.key and session.category == "moderate"


def _in_time(session: PlannedSession) -> tuple[date, int, int, str]:
    # The validator's own order of sessions: start, end, template id (empty for a
    # session the coach wrote). Within a day, as here, the day's start and end in
    # seconds order them the same way.
    return (session.day, session.start_seconds, session.end_seconds, session.template_id or "")


def double_days(
    sessions: Iterable[PlannedSession], phase: Methodology
) -> Mapping[date, tuple[PlannedSession, PlannedSession]]:
    """The double days of `sessions`, by day in date order, each day's two in time order.

    Empty for a phase whose file has no `double_days` block. Otherwise every day
    of the sessions given, whatever week it is in, that holds exactly two key
    sessions, both threshold (`is_threshold`).
    """
    if phase.key_sessions.double_days is None:
        return {}
    keys: dict[date, list[PlannedSession]] = defaultdict(list)
    for session in sessions:
        if session.key:
            keys[session.day].append(session)
    found: dict[date, tuple[PlannedSession, PlannedSession]] = {}
    for day in sorted(keys):
        of_day = sorted(keys[day], key=_in_time)
        if len(of_day) == 2 and all(is_threshold(one) for one in of_day):
            found[day] = (of_day[0], of_day[1])
    return found


# --- what the week builder plans (piece 4 of double-threshold days, stage 3) ------------

# The pairs of sports a double day may hold, first window's sport first, in the order
# they are tried (a ruling approved with the plan, pick 4, and the accepted numbers,
# lines 6 and 9): a ride or a run with a swim, the swim first or second, then one sport
# twice. A ride and a run never share a day (the athlete, 2026-12-07).
SPORT_PAIRS: tuple[tuple[Sport, Sport], ...] = (
    ("bike", "swim"),
    ("run", "swim"),
    ("swim", "bike"),
    ("swim", "run"),
    ("bike", "bike"),
    ("run", "run"),
    ("swim", "swim"),
)

# The sports that never share a day but as legs of a brick, of which a later double
# day prefers the pairs that do not hold the earlier ones' (`planned_doubles`).
_LAND: frozenset[Sport] = frozenset({"bike", "run"})


@dataclass(frozen=True)
class DoubleDay:
    """A double day the week builder plans: its day and its two sessions in time order."""

    day: date
    sessions: tuple[PlannedSession, PlannedSession]

    @property
    def sports(self) -> frozenset[Sport]:
        """The sports the day holds, each once: how W-KEYS counts it for each sport."""
        return frozenset(one.sport for one in self.sessions)


def wished(days: Sequence[Weekday], kind: WeekKind) -> tuple[Weekday, ...]:
    """The weekdays a week of `kind` wishes for double days (`WeekInputs.doubles`): the
    athlete's `days` as given in a `build` week, none in a recovery or a taper week (a
    double day is planned only in a build week, a rule fixed in code; piece 4b of
    double-threshold days). The plan, its stored copy's readers and "Make again" all ask
    it; which of the days a week then tries is `asked_days`, inside the builder."""
    return tuple(days) if kind == "build" else ()


def first_level(template: KeyTemplate) -> int | None:
    """The template's first level, the one every session of a double day is at: what
    `app.planner.week.level_of` gives with no level named (None without levels)."""
    return None if template.levels is None else 0


def asked_days(
    wished: Sequence[Weekday],
    *,
    week: Week,
    planned_days: int,
    rest_day: Weekday | None,
    kept_days: Collection[date],
    brick_days: Collection[date],
    phase: Methodology,
    keys_named: bool,
    most_a_day: int,
    event_days: Collection[date],
    light_days: Collection[date],
) -> tuple[date, ...]:
    """The days of the week a double day is tried on (R1), in day order.

    Of the `wished` weekdays, those that are among the week's first
    `planned_days` days, are not the rest day, hold no kept session (`kept_days`)
    and no brick asked in the week (`brick_days`), and are neither an event's day
    (`event_days`) nor a lighter day before a B event (`light_days`), both as
    `app.planner.events` says them of the week's events and fed by the builder
    (the checker's ruling of the merge with step 15 of stage 3); none at all
    unless the phase's file has a `double_days` block, the week's brief names no
    key sessions (`keys_named` False) and a day may hold two sessions
    (`most_a_day`, the validator's `sessions_per_day_max`). Then only the first
    `per_week_max`.
    """
    block = phase.key_sessions.double_days
    if block is None or keys_named or most_a_day < 2:
        return ()
    found = [
        day
        for day in week.days[:planned_days]
        if (weekday := WEEKDAYS[day.weekday()]) in wished
        and weekday != rest_day
        and day not in kept_days
        and day not in brick_days
        and day not in event_days
        and day not in light_days
    ]
    return tuple(found[: block.per_week_max])


def _work_steps(steps: Sequence[Step | Repeat]) -> Iterable[Step]:
    for one in steps:
        if isinstance(one, Repeat):
            yield from _work_steps(one.steps)
        elif one.type == "work":
            yield one


def _template_work_length(template: KeyTemplate) -> int:
    """How long the template's first work step is at its first level: in metres when it
    is by distance (a swim's), in seconds otherwise; 0 with no work step."""
    step = next(iter(_work_steps(template.steps)), None)
    if step is None:
        return 0
    if step.distance_m is not None:
        return step.distance_m
    if isinstance(step.duration, LevelRef):
        return template.level_values(0)[step.duration.level]
    return step.duration or 0


def _allows(window: Window, sport: Sport) -> bool:
    return window.sports is None or sport in window.sports


def _seconds(moment: time) -> int:
    return moment.hour * 3_600 + moment.minute * 60 + moment.second


def _threshold_templates(phase: Methodology, sport: Sport) -> list[KeyTemplate]:
    """The phase's key templates of the sport of category `moderate`, in the file's order."""
    return [
        one
        for one in phase.key_sessions.templates
        if one.sport == sport and one.category == "moderate"
    ]


def _next_of(templates: Sequence[KeyTemplate], template_id: str | None) -> KeyTemplate:
    """The template after the one of `template_id`, wrapping round; the first when it is
    None or not among them."""
    ids = [one.id for one in templates]
    if template_id not in ids:
        return templates[0]
    return templates[(ids.index(template_id) + 1) % len(ids)]


def _make(
    template: KeyTemplate, day: date, window: Window, snapshot: Snapshot
) -> PlannedSession | None:
    """The template's session at its first level from the window's start, or None when the
    snapshot cannot make it."""
    if not can_resolve(template, snapshot):
        return None
    return key_session(
        template, first_level(template), day=day, start=window.start, snapshot=snapshot
    )


def _fits(session: PlannedSession, window: Window) -> bool:
    return session.end_seconds <= _seconds(window.end)


def planned_doubles(
    days: Sequence[date],
    *,
    windows: Mapping[date, Sequence[Window]],
    sports: Sequence[Sport],
    phase: Methodology,
    snapshot: Snapshot,
    before: Sequence[PlannedSession],
) -> tuple[DoubleDay, ...]:
    """What each double day asked holds (R2), in day order; a day with no pair is left out
    at once.

    For each of `days` (`asked_days`), the first window pair and, within it, the
    first sport pair that is taken:

    1. The day's `windows` sorted by start (then end), and their pairs (first,
       second), earlier first.
    2. `SPORT_PAIRS` in order; for a day after the first double day of the week,
       the pairs that hold no land sport (bike or run) of an earlier double day
       first, the others after, each group in that order. A pair is allowed when
       both its sports are among `sports`, each window allows its sport, no sport
       would pass its `per_sport_max` counting each earlier double day once for
       each sport it holds, and the phase has the threshold templates it needs.
    3. The templates, of category `moderate` only. One sport twice: its first two
       in the file's order, the one whose first work step is longer first
       (`_work_length`; equal, the file's order). Two sports: for each, the next
       in the file's order after the template of the sport's latest threshold
       session of `before` dated before the week, else its first; a sport used
       on an earlier double day of the week takes the one after the latest of it
       there.
    4. Each session by `key_session` at its template's first level
       (`first_level`), starting at its window's start.
    5. The pair is taken when each session ends within its window and the second
       starts at least `hours_between_min` hours after the first ends.

    Empty for a phase with no `double_days` block. Nothing here asks the
    validator, and nothing is searched beyond this order. The pairs are worked
    out once for the week: when the week builder leaves out the earliest double
    day and tries again, the other days keep the pairs worked out here (a ruling
    of piece 4 of double-threshold days). The builder tries again when a try has
    no week within its target, not only when it has none at all, since a double
    day is held only in a week within its target (the numbers the athlete
    accepted say a week too small for two double days gets one; the checker's
    ruling of piece 6).
    """
    block = phase.key_sessions.double_days
    if block is None or not days:
        return ()
    monday = week_of(days[0]).first_day
    latest: dict[Sport, str | None] = {}
    # A threshold session the coach wrote has no template to rotate from, and is
    # passed over, as a template the phase does not hold is (step C4 of the coach).
    for one in sorted(
        (
            one
            for one in before
            if one.day < monday and is_threshold(one) and one.template_id is not None
        ),
        key=lambda one: (one.day, one.start_seconds),
    ):
        latest[one.sport] = one.template_id
    taken: Counter[Sport] = Counter()
    land: set[Sport] = set()
    used: dict[Sport, str | None] = {}
    found: list[DoubleDay] = []
    for day in days:
        of_day = sorted(windows.get(day, ()), key=lambda one: (one.start, one.end))
        pairs = list(SPORT_PAIRS)
        if found:
            pairs = [one for one in pairs if not land & set(one)] + [
                one for one in pairs if land & set(one)
            ]
        double = _first_pair(
            day,
            of_day,
            pairs,
            sports=sports,
            phase=phase,
            snapshot=snapshot,
            hours=block.hours_between_min,
            taken=taken,
            carried={**latest, **used},
        )
        if double is None:
            continue
        found.append(double)
        for sport in double.sports:
            taken[sport] += 1
        land |= double.sports & _LAND
        for one in double.sessions:
            used[one.sport] = one.template_id
    return tuple(found)


def _first_pair(
    day: date,
    of_day: Sequence[Window],
    pairs: Sequence[tuple[Sport, Sport]],
    *,
    sports: Sequence[Sport],
    phase: Methodology,
    snapshot: Snapshot,
    hours: int,
    taken: Counter[Sport],
    carried: Mapping[Sport, str | None],
) -> DoubleDay | None:
    """The day's double, the first window pair outermost and the first sport pair within
    it that is taken (`planned_doubles`), or None."""
    most = phase.key_sessions.per_sport_max
    for at, first_window in enumerate(of_day):
        for second_window in of_day[at + 1 :]:
            for first_sport, second_sport in pairs:
                if first_sport not in sports or second_sport not in sports:
                    continue
                if not (
                    _allows(first_window, first_sport) and _allows(second_window, second_sport)
                ):
                    continue
                if any(taken[one] + 1 > most.get(one, 0) for one in {first_sport, second_sport}):
                    continue
                templates = _pair_templates(phase, first_sport, second_sport, carried)
                if templates is None:
                    continue
                first = _make(templates[0], day, first_window, snapshot)
                second = _make(templates[1], day, second_window, snapshot)
                if first is None or second is None:
                    continue
                if not (_fits(first, first_window) and _fits(second, second_window)):
                    continue
                if second.start_seconds - first.end_seconds < hours * 3_600:
                    continue
                return DoubleDay(day=day, sessions=(first, second))
    return None


def _pair_templates(
    phase: Methodology, first_sport: Sport, second_sport: Sport, carried: Mapping[Sport, str | None]
) -> tuple[KeyTemplate, KeyTemplate] | None:
    """The two templates of a sport pair, first window's first (`planned_doubles`, item 3),
    or None when the phase has too few threshold templates for it."""
    if first_sport == second_sport:
        templates = _threshold_templates(phase, first_sport)
        if len(templates) < 2:
            return None
        # A stable sort: of two work steps of equal length, the file's order.
        longer = sorted(templates[:2], key=lambda one: -_template_work_length(one))
        return longer[0], longer[1]
    chosen: list[KeyTemplate] = []
    for sport in (first_sport, second_sport):
        templates = _threshold_templates(phase, sport)
        if not templates:
            return None
        chosen.append(_next_of(templates, carried.get(sport)))
    return chosen[0], chosen[1]


# The fixed sentence for a double day wished in a week that the week does not hold
# (`left_out`): it holds no number and nothing of the athlete's.
LEFT_OUT = (
    "This double threshold day was left out: the week had no room for two threshold"
    " sessions on that day, so it holds single sessions instead."
)


def left_out(
    wished: Sequence[Weekday], sessions: Iterable[PlannedSession], phase: Methodology
) -> tuple[Weekday, ...]:
    """The `wished` weekdays of a week that are not double days in its sessions
    (`double_days`), in weekday order: every one of them on a phase with no block."""
    held = {WEEKDAYS[day.weekday()] for day in double_days(sessions, phase)}
    return tuple(one for one in WEEKDAYS if one in wished and one not in held)
