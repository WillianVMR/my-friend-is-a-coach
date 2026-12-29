"""The matching of a period, read from the tables (spec 13.1; step 1 of stage 4).

Reads a few columns in three queries, whatever the period's length, and writes
nothing. No clock is read here: `today` is the caller's.

- The sessions are the standing ones of the generated weeks, each week from
  its newest plan (`app.planner.store.newest_plans`). A session skipped or
  deleted is not read, so it is never paired and never missed (a ruling of the
  checker approved with the plan).
- The activities are those that count, of bike, run and swim. One of another
  sport is never read here (a ruling). The load each brings is chosen by
  `app.athlete.load.load_brought`, with the columns the Calendar hands it.
- A match depends on nothing farther than `REACH_DAYS` days away, three
  (`app.adaptation.matching`), so the period is read that much wider on each
  side, matched whole, and only what lies in the period is answered. A week
  read alone and the same week cut out of a month agree.

`channels` reads one activity's stored channels, for a key session whose work is
measured (step 3 of stage 4): one query more. Whether and how a key session's work is
measured is decided in one place, `_decided`, which has two doors: `key_work`, which reads
the channels itself, for the page of a planned session (`app.api.matched`) and the weekly
rules (`_known`, step 5 of stage 4); and `key_work_laid`, which takes the channels
already read, for the recording of an activity, and gives the recording's seconds too.

`adaptation` gathers what the weekly rules (`app.adaptation.weekly`) take for a week to
be made, and writes nothing. `effort_holds_a_level` says for one workout, on its page, what
its effort is to those rules; both know a session through `_known` alone.
"""

import uuid
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import cast
from zoneinfo import ZoneInfo

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.adaptation.matching import REACH_DAYS, Done, Matching, Planned, SessionMatch, match
from app.adaptation.measured import (
    CeilingUncheckedCase,
    Measured,
    PaceReadCase,
    WorkUnmeasuredCase,
    laid,
    measure,
    on_seconds,
)
from app.adaptation.thinned import moments
from app.adaptation.weekly import (
    EFFORT_HOLDS,
    Adaptation,
    CssProposal,
    Found,
    KeySession,
    PaceProposal,
    Proposal,
    adapt,
    climbs_of,
    outcome_of,
    runs_of,
)
from app.athlete.check_in import Recording, answers_of
from app.athlete.grade import DESCENTS, WINDOW_M, cost_ratios
from app.athlete.load import Source, load_brought
from app.athlete.methodology import standing, stored_choice
from app.athlete.profile import sports_of
from app.athlete.thresholds import css_assessed, ftp_assessed, threshold_pace_assessed
from app.athlete.week import DAYS_IN_A_WEEK, Week, duration, week_of
from app.db.models import Activity, ActivityStream, Athlete, Plan, PlanWeek
from app.db.models import PlannedSession as PlannedSessionRow
from app.ingestion.encoding import decode_samples
from app.ingestion.sport import Sport
from app.methodology.loader import LoadedMethodology
from app.planner.model import Anchor, Item, flat_steps
from app.planner.store import (
    key_sessions_planned,
    newest_plan_of_week,
    newest_plans,
    reference_inputs,
    series_last_day,
    session_values,
)

# The sports a session can be of, and so the only activities read.
SPORTS = ("bike", "run", "swim")

# How far a match can reach from a day (`app.adaptation.matching`, rule 2).
REACH = timedelta(days=REACH_DAYS)


def matches(
    session: Session, athlete: Athlete, first_day: date, last_day: date, *, today: date
) -> Matching:
    """The matching of the period from `first_day` to `last_day`, both included."""
    lo, hi = first_day - REACH, last_day + REACH
    plans = newest_plans(session, athlete.id, week_of(lo).first_day, week_of(hi).first_day)
    generated_days = {
        monday + timedelta(days=offset) for monday in plans for offset in range(DAYS_IN_A_WEEK)
    }
    planned = _planned(session, [plan.id for plan in plans.values()], lo, hi)
    done = _done(session, athlete, lo, hi)
    found = match(planned, done, today=today, generated_days=generated_days)
    return found.within(first_day, last_day)


def channels(
    session: Session, activity_id: uuid.UUID, names: Collection[str]
) -> dict[str, list[float]]:
    """The activity's stored channels named, decoded (`decode_samples`, NaN for a missing
    sample), in one query; a channel the activity does not have is not in the answer.
    What `app.adaptation.measured` measures a key session's work on (step 3 of stage 4)."""
    return {
        row.channel: decode_samples(row.data)
        for row in session.execute(
            select(ActivityStream.channel, ActivityStream.data).where(
                ActivityStream.activity_id == activity_id,
                ActivityStream.channel.in_(sorted(names)),
            )
        )
    }


# The stored channel each anchor's work is read on (`app.ingestion.streams.CHANNELS`).
_EFFORT_CHANNEL: dict[Anchor, str] = {
    "ftp": "power",
    "threshold_pace": "speed",
    "lthr": "heart_rate",
}
# The case of each anchor's work when its channel is not there.
_NO_CHANNEL: dict[Anchor, WorkUnmeasuredCase] = {
    "ftp": "no_power",
    "threshold_pace": "no_speed",
    "lthr": "no_heart_rate",
}


@dataclass(frozen=True)
class KeyWork:
    """A key session's work measured on its activity, or why not, and its heart rate
    ceiling checked, or why not (step 3 of stage 4)."""

    # Exactly one of the two.
    measured: Measured | None
    unmeasured: WorkUnmeasuredCase | None
    # Whether some work step holds a heart rate ceiling.
    ceilings: bool
    # Why the ceiling is not checked; None when it is (`measured.ceiling`) or there is none.
    unchecked: CeilingUncheckedCase | None
    # Work measured against a pace range: by which pace it was read. None otherwise.
    pace_read: PaceReadCase | None = None

    @property
    def over_ceiling(self) -> bool:
        """Whether the ceiling is checked and over (pick 2a of step 3)."""
        return (
            self.measured is not None
            and self.measured.ceiling is not None
            and self.unchecked is None
            and self.measured.ceiling.over
        )


@dataclass(frozen=True)
class WorkLaid:
    """The recording a key session's work was measured on, on its own seconds (rule 1 of
    `app.adaptation.measured`): every list is as long as the others."""

    # Where each second is on the recording's clock (`app.adaptation.thinned.moments`).
    moments: Sequence[float]
    # The samples `measure` was given: a run's speeds already multiplied by the cost
    # ratios where it was read by grade-adjusted pace.
    effort: Sequence[float]
    # None when the activity has no heart rate.
    heart_rate: Sequence[float] | None


def key_work(
    session: Session,
    activity_id: uuid.UUID,
    *,
    sport: str,
    steps: Sequence[Item],
    fetched: bool,
    measured_power: bool,
    indoor: bool | None,
) -> KeyWork | None:
    """Whether and how the work of a key session carried out by the activity `activity_id`
    is measured (steps 3 and 5 of stage 4), as `_decided` decides it. None for a session
    with no work step. The activity's channels are read, in one query, only when every case
    before the channel's has passed.
    """
    decided = _decided(
        lambda names: channels(session, activity_id, names),
        sport=sport,
        steps=steps,
        fetched=fetched,
        measured_power=measured_power,
        indoor=indoor,
    )
    return None if decided is None else decided[0]


def key_work_laid(
    stored: Mapping[str, Sequence[float]],
    *,
    sport: str,
    steps: Sequence[Item],
    measured_power: bool,
    indoor: bool | None,
) -> tuple[KeyWork, WorkLaid | None] | None:
    """As `key_work`, on a recording whose channels are already read, with that recording
    on seconds; None in its place when the work is not measured. No query.

    `stored` are the activity's channels, decoded (NaN for a missing sample), at least
    those `_decided` can ask for. One not as long as the time channel counts as not
    stored, so none is refused for its length.
    """
    length = len(stored.get("time", ()))
    whole = {name: samples for name, samples in stored.items() if len(samples) == length}
    decided = _decided(
        lambda names: {name: whole[name] for name in names if name in whole},
        sport=sport,
        steps=steps,
        fetched=True,
        measured_power=measured_power,
        indoor=indoor,
    )
    if decided is None:
        return None
    work, effort = decided
    if effort is None:
        return work, None
    spans = on_seconds(whole["time"])
    heart_rate = whole.get("heart_rate")
    return work, WorkLaid(
        moments=moments(whole["time"]),
        effort=laid(effort, spans),
        heart_rate=None if heart_rate is None else laid(heart_rate, spans),
    )


def _decided(
    read_channels: Callable[[Collection[str]], Mapping[str, Sequence[float]]],
    *,
    sport: str,
    steps: Sequence[Item],
    fetched: bool,
    measured_power: bool,
    indoor: bool | None,
) -> tuple[KeyWork, Sequence[float] | None] | None:
    """Whether and how a key session's work is measured, and the samples of the effort
    `measure` was given, None when it is not: the one place that decides it. None for a
    session with no work step.

    `sport` and `steps` are the session's; `fetched` whether the activity's recording is
    fetched, `measured_power` whether its power was measured by a meter, `indoor`
    whether it was recorded indoors (null where Intervals.icu does not say). A run's
    work against a pace range is read by grade-adjusted pace where the activity is not
    indoors and its recording has a distance and an altitude that make a profile
    (`app.athlete.grade.cost_ratios`): each sample's speed times the cost ratio of the
    slope there, 1 where it cannot be told (step A1 of stage 5); as recorded
    otherwise. The cases are
    tried in the order of `WorkUnmeasuredCase` and `CeilingUncheckedCase`, and the first
    that holds is answered. `read_channels` gives the stored channels of the names it is
    asked, decoded, leaving out those not stored; it is asked once, and only when every
    case before the channel's has passed.
    """
    work_items = [step for step in flat_steps(steps) if step.kind == "work"]
    if not work_items:
        return None
    ceilings = [step.hr_ceiling for step in work_items if step.hr_ceiling is not None]
    # A ceiling with no beats: the plan held no LTHR of the session's sport.
    no_lthr = any(one.beats is None for one in ceilings)
    anchors = {step.anchor for step in work_items}

    unmeasured: WorkUnmeasuredCase | None = None
    measured = None
    pace_read: PaceReadCase | None = None
    given: Sequence[float] | None = None
    if sport == "swim":
        unmeasured = "swim"
    elif len(anchors) > 1:
        unmeasured = "two_anchors"
    elif not fetched:
        unmeasured = "not_fetched"
    else:
        (anchor,) = anchors
        effort = _EFFORT_CHANNEL[anchor]
        wanted = {"time", effort}
        if ceilings and not no_lthr:
            wanted.add("heart_rate")
        graded = anchor == "threshold_pace" and sport == "run" and not indoor
        if graded:
            wanted |= {"distance", "altitude"}
        read = {} if anchor == "ftp" and not measured_power else read_channels(wanted)
        if "time" not in read or effort not in read:
            unmeasured = _NO_CHANNEL[anchor]
        else:
            samples = read[effort]
            if anchor == "threshold_pace":
                ratios = (
                    cost_ratios(
                        read["time"],
                        read["distance"],
                        read["altitude"],
                        descents=DESCENTS,
                        window_m=WINDOW_M,
                    )
                    if graded and "distance" in read and "altitude" in read
                    else None
                )
                pace_read = "recorded" if ratios is None else "grade_adjusted"
                if ratios is not None:
                    samples = [speed * ratio for speed, ratio in zip(samples, ratios, strict=False)]
            given = samples
            measured = measure(
                steps,
                time=read["time"],
                effort=samples,
                heart_rate=read.get("heart_rate"),
            )

    # The first case that holds; `measure` gave a ceiling when it was handed the heart
    # rate, which it is only when every ceiling has its beats.
    unchecked: CeilingUncheckedCase | None = None
    if not ceilings:
        unchecked = None
    elif no_lthr:
        unchecked = "no_lthr"
    elif measured is None:
        unchecked = "work_not_found"
    elif measured.ceiling is None:
        unchecked = "no_heart_rate"
    return (
        KeyWork(
            measured=measured,
            unmeasured=unmeasured,
            ceilings=bool(ceilings),
            unchecked=unchecked,
            pace_read=pace_read,
        ),
        given,
    )


def _planned(session: Session, plan_ids: list[uuid.UUID], lo: date, hi: date) -> list[Planned]:
    """The standing sessions of the weeks the plans generated, from `lo` to `hi`."""
    if not plan_ids:
        return []
    rows = session.execute(
        select(
            PlannedSessionRow.id,
            PlannedSessionRow.sport,
            PlannedSessionRow.local_date,
            PlannedSessionRow.start_time,
            PlannedSessionRow.seconds,
            PlannedSessionRow.planned_load,
            PlannedSessionRow.is_key,
        )
        .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
        # The week a plan generated is its week of the plan's Monday, as
        # `app.planner.store.generated_week` reads it.
        .join(Plan, and_(Plan.id == PlanWeek.plan_id, Plan.week_start == PlanWeek.week_start))
        .where(
            Plan.id.in_(plan_ids),
            PlannedSessionRow.stands,
            PlannedSessionRow.local_date.between(lo, hi),
        )
    )
    return [
        Planned(
            id=row.id,
            sport=row.sport,
            day=row.local_date,
            start=row.start_time,
            seconds=row.seconds,
            load=row.planned_load,
            key=row.is_key,
        )
        for row in rows
    ]


def _done(session: Session, athlete: Athlete, lo: date, hi: date) -> list[Done]:
    """The activities that count, of bike, run and swim, from `lo` to `hi`."""
    zone = ZoneInfo(athlete.timezone)
    rows = session.execute(
        select(
            Activity.id,
            Activity.sport,
            Activity.local_date,
            Activity.start_time,
            Activity.moving_seconds,
            Activity.elapsed_seconds,
            Activity.load,
            Activity.model_version,
            Activity.intervals_load,
            Activity.load_pace_source,
            Activity.load_hr_source,
        ).where(
            Activity.athlete_id == athlete.id,
            Activity.counts,
            Activity.sport.in_(SPORTS),
            Activity.local_date.between(lo, hi),
        )
    )
    found = []
    for row in rows:
        brought = load_brought(
            sport=row.sport,
            ours=row.load,
            model_version=row.model_version,
            intervals=row.intervals_load,
            # The table takes only the two words.
            pace_source=cast(Source | None, row.load_pace_source),
            hr_source=cast(Source | None, row.load_hr_source),
        )
        start: datetime = row.start_time
        found.append(
            Done(
                id=row.id,
                sport=row.sport,
                day=row.local_date,
                start=start.astimezone(zone).time().replace(tzinfo=None),
                seconds=duration(
                    moving_seconds=row.moving_seconds, elapsed_seconds=row.elapsed_seconds
                ),
                load=None if brought is None else brought.load,
            )
        )
    return found


# The classes of a pair whose work is measured for the weekly rules: a partial or a
# missed session does not count whatever its work says, and one with no class is not
# judged.
_MEASURED_KINDS = frozenset({"done_as_planned", "exceeded"})


def adaptation(
    session: Session,
    athlete: Athlete,
    week: Week,
    methodology: LoadedMethodology,
    *,
    today: date,
) -> Adaptation:
    """The weekly rules for the week to be made, `week`, made with `methodology`, read from
    the tables (spec 13.2; step 5 of stage 4). Writes nothing; `today` is the caller's.

    Generate reads it through `week_reading` (step 7 of stage 4), and the weekly report
    through `write_report`. What it reads, each as what reads it already does:

    - the planned sports (`sports_of`), and what `reference_load` takes
      (`reference_inputs`, `series_last_day`), the loads done of the week before
      among them;
    - the stored target of the week before, from its newest plan's generated week;
    - the key sessions `levels_last_planned` reads (`key_sessions_planned`); of the
      runs (`runs_of`), the matching (`matches`) over the days from the oldest to
      the Sunday before `week`, then, for each paired session done as planned or
      exceeded, its work as its page measures it (`key_work`) and the effort the athlete
      rated it (`answers_of`): the sessions' rows in one query, their activities' in one,
      their answers in one, and the channels of each in one;
    - the bike's FTP proposal as the route reads it (`ftp_assessed`); it stands when
      the verdict is `proposed`, with the value of the estimate its basis names;
    - the run's threshold pace and the swim's CSS proposals as the route reads them
      (`threshold_pace_assessed`, `css_assessed`; step A6 of stage 5), each on the same
      `today`; each stands when its verdict is `faster`, against a threshold in force.
      A `candidate`, a first one with none in force, is not named (pick A of the
      athlete, 2026-12-21), as an FTP with none in force is not.
    """
    athlete_id = athlete.id
    sports = sports_of(athlete)
    judged = week_of(week.first_day - timedelta(days=DAYS_IN_A_WEEK))
    reference = reference_inputs(session, athlete_id, week, methodology, sports)
    last_day = series_last_day(session, athlete_id)

    newest = newest_plan_of_week(session, athlete_id, judged.first_day)
    target = (
        None
        if newest is None
        else session.scalars(
            select(PlanWeek.target_load).where(
                PlanWeek.plan_id == newest.id, PlanWeek.week_start == judged.first_day
            )
        ).one()
    )

    history = _history(session, athlete_id, week, methodology)
    climbs = climbs_of(methodology)
    in_runs = [one for run in runs_of(history, week, climbs).values() for one in run.sessions]
    found = _found(session, athlete, in_runs, week, today=today)

    assessed = ftp_assessed(session, athlete_id, today)
    assessment = assessed.assessment
    proposal = (
        Proposal(value=assessment.value, in_force=assessed.held.value, basis=assessment.basis)
        if assessment.verdict == "proposed"
        and assessment.value is not None
        and assessment.basis is not None
        and assessed.held is not None
        else None
    )
    pace = threshold_pace_assessed(session, athlete_id, today).assessment
    run_proposal = (
        PaceProposal(value=pace.pace, in_force=pace.in_force)
        if pace.verdict == "faster" and pace.pace is not None and pace.in_force is not None
        else None
    )
    swim = css_assessed(session, athlete_id, today).assessment
    swim_proposal = (
        CssProposal(value=swim.css, in_force=swim.in_force)
        if swim.verdict == "faster" and swim.css is not None and swim.in_force is not None
        else None
    )
    return adapt(
        week,
        target=target,
        done=reference.done,
        series_last_day=last_day,
        planned=reference.planned,
        set_in_a_brief=reference.set_in_a_brief,
        cycle_weeks=reference.weeks,
        history=history,
        found=found,
        climbs=climbs,
        proposal=proposal,
        run_proposal=run_proposal,
        swim_proposal=swim_proposal,
    )


def _history(
    session: Session, athlete_id: uuid.UUID, week: Week, methodology: LoadedMethodology
) -> list[KeySession]:
    """The key sessions the weekly rules read for the week to be made, `week`."""
    return [
        KeySession(
            id=one.id, template_id=one.template_id, level=one.level, day=one.day, start=one.start
        )
        for one in key_sessions_planned(session, athlete_id, week, methodology)
    ]


def _found(
    session: Session,
    athlete: Athlete,
    in_runs: Sequence[KeySession],
    week: Week,
    *,
    today: date,
) -> dict[uuid.UUID, Found]:
    """What is known of the sessions of the runs, by id; a session the matching gives no
    class is not named. No query when there is no run."""
    if not in_runs:
        return {}
    matching = matches(
        session,
        athlete,
        min(one.day for one in in_runs),
        week.first_day - timedelta(days=1),
        today=today,
    )
    wanted = {one.id for one in in_runs}
    return _known(
        session, athlete.id, [one for one in matching.sessions if one.planned.id in wanted]
    )


def effort_holds_a_level(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    *,
    effort: int | None,
    session_id: uuid.UUID,
    session_day: date,
    today: date,
) -> bool:
    """Whether the effort the athlete rated a workout keeps the planned session it carried
    out from counting towards its template's next level.

    `session_id` and `session_day` are of that session, as the matching paired it, and
    `effort` is that of the workout's answer. The weekly rules are read with the methodology
    chosen as installed, for the week after the one that holds `today`. True when that session
    is in its template's run there (`runs_of`), the run stands below the last level, and the
    session's outcome is `rated_hard`. A session of a level the template has since left, or
    older than `RUN_WEEKS`, moves no level any more. No query for an effort below
    `EFFORT_HOLDS`. Writes nothing."""
    if effort is None or effort < EFFORT_HOLDS:
        return False
    chosen = standing(stored_choice(session, athlete.id), installed).chosen
    if chosen is None:
        return False
    methodology = installed[chosen]
    climbs = climbs_of(methodology)
    week = week_of(today + timedelta(days=DAYS_IN_A_WEEK))
    runs = runs_of(_history(session, athlete.id, week, methodology), week, climbs)
    if not any(
        run.level < climbs[template_id].levels - 1
        and any(one.id == session_id for one in run.sessions)
        for template_id, run in runs.items()
    ):
        return False
    matching = matches(session, athlete, session_day, session_day, today=today)
    known = _known(
        session, athlete.id, [one for one in matching.sessions if one.planned.id == session_id]
    )
    return outcome_of(known.get(session_id)) == "rated_hard"


def _known(
    session: Session, athlete_id: uuid.UUID, sessions: Sequence[SessionMatch]
) -> dict[uuid.UUID, Found]:
    """What is known of each key session matched, by id; one with no class is not named. The
    one place a `Found` is made."""
    by_id = {one.planned.id: one for one in sessions}
    to_measure = {
        planned_id: one.pair.done_id
        for planned_id, one in by_id.items()
        if one.pair is not None and one.kind in _MEASURED_KINDS
    }
    rows = (
        {
            row.id: row
            for row in session.scalars(
                select(PlannedSessionRow).where(PlannedSessionRow.id.in_(to_measure))
            )
        }
        if to_measure
        else {}
    )
    activities = (
        {
            row.id: row
            for row in session.execute(
                select(
                    Activity.id,
                    Activity.streams_fetched_at,
                    Activity.measured_power,
                    Activity.indoor,
                    Activity.sport,
                    Activity.local_date,
                    Activity.is_canonical,
                    Activity.dedup_group_id,
                ).where(Activity.id.in_(to_measure.values()))
            )
        }
        if to_measure
        else {}
    )
    answers = answers_of(
        session,
        athlete_id,
        [
            Recording(
                id=row.id,
                # The table takes only the four.
                sport=cast(Sport, row.sport),
                day=row.local_date,
                counts=row.is_canonical,
                group=row.dedup_group_id,
            )
            for row in activities.values()
        ],
    )
    found: dict[uuid.UUID, Found] = {}
    for planned_id, one in by_id.items():
        if one.kind is None:
            continue
        work = None
        answer = None
        if planned_id in to_measure:
            row = rows[planned_id]
            (value,) = session_values([row])
            activity = activities[to_measure[planned_id]]
            answer = answers.get(activity.id)
            work = key_work(
                session,
                activity.id,
                sport=row.sport,
                steps=value.steps,
                fetched=activity.streams_fetched_at is not None,
                measured_power=activity.measured_power is True,
                indoor=activity.indoor,
            )
        measured = None if work is None else work.measured
        found[planned_id] = Found(
            kind=one.kind,
            channel=None if measured is None else measured.channel,
            found=0 if measured is None else measured.found,
            below=0 if measured is None else measured.below,
            over_ceiling=work is not None and work.over_ceiling,
            effort=None if answer is None else answer.rating.effort,
        )
    return found
