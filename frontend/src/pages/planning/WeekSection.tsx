import { useId, type Ref } from 'react'
import { Link } from 'react-router'
import { usePlanWeeks } from '../../api/plan'
import type {
  LeftOut,
  PlannedWeek,
  PlannedSport,
  PlanSession,
  SessionBrick,
  StoredPlan,
  WeekBriefSet,
} from '../../api/types'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  formatDayOfWeek,
  formatDays,
  formatDuration,
  formatHours,
  formatNumber,
  formatShare,
  formatWeekdayInFull,
} from '../../format'
import { shiftDays } from '../calendar/days'
import { WEEKDAY_NAMES } from '../settings/weekdays'
import styles from './planning.module.css'
import {
  BRICK_NAMES,
  BRIEF_BY,
  KIND_NAMES,
  LONG_NAMES,
  PHASE_NAMES,
  SESSION_SPORTS,
  SET_BY_NAMES,
  SPORT_NAMES,
  levelName,
} from './words'

/**
 * The week the newest plan generated, day by day (spec 4.2), or that none has
 * been generated yet. `heading` is where the focus goes after a Generate.
 */
export function WeekSection({
  plan,
  heading,
}: {
  plan: StoredPlan | null
  heading?: Ref<HTMLHeadingElement>
}) {
  const headingId = useId()

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        The week
      </h2>
      {plan === null ? (
        <p className={styles.empty}>No week has been generated yet.</p>
      ) : (
        <Generated plan={plan} />
      )}
    </section>
  )
}

/** The plan's week as the server stored it, read by its Monday alone. */
function Generated({ plan }: { plan: StoredPlan }) {
  const asked = usePlanWeeks(plan.week_start, plan.week_start)
  if (asked.isPending) return <Pending />
  if (asked.isError) {
    return (
      <Problem
        error={asked.error}
        retrying={asked.isFetching}
        onRetry={() => void asked.refetch()}
      />
    )
  }
  const week = asked.data.weeks.find(
    (one) => one.week_start === plan.week_start,
  )
  if (week === undefined) return null
  return <Week week={week} plan={plan} />
}

function Week({ week, plan }: { week: PlannedWeek; plan: StoredPlan }) {
  const figures = [
    { name: 'Phase', value: PHASE_NAMES[week.phase] },
    { name: 'Kind', value: KIND_NAMES[week.kind] },
    { name: 'Target load', value: formatNumber(week.target_load) },
    // What set the target, in the Outline's words (the week brief, stage 3).
    { name: 'Set by', value: SET_BY_NAMES[week.set_by] },
    { name: 'Planned load', value: formatNumber(week.load) },
    { name: 'Time', value: formatHours(week.seconds) },
  ]

  return (
    <>
      <p className={styles.days}>
        {formatDays(week.week_start, week.week_end)}
      </p>
      <div role="group" aria-label="The week in numbers">
        <dl className={styles.figures}>
          {figures.map(({ name, value }) => (
            <div key={name} className={styles.figure}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
      <BySport week={week} />
      {week.brief !== null && <BriefSet brief={week.brief} />}
      {/*
       * A ruling of step 11 of stage 2: a week above its target says so and
       * leaves out what limited the easy riding. The server judges the next
       * amount of easy riding up, so such a week mostly answers that the
       * target stopped it, which beside "above its target" reads as a
       * contradiction.
       */}
      {week.above_target ? (
        <p className={styles.warning}>
          Above its target: the planned load is more than the target load.
        </p>
      ) : (
        <p className={styles.says}>{week.limited_by.sentence}</p>
      )}
      {plan.made_from.thresholds_changed && (
        <p className={styles.warning}>
          This week was made with thresholds that no longer hold. Its targets
          stay as they were made.
          {plan.is_next && ' Generate again to plan it with the ones in force.'}
        </p>
      )}
      {week.left_out.map((one) => (
        <p key={one.day} className={styles.says}>
          {leftOutSentence(one)}
        </p>
      ))}
      <Days week={week} />
    </>
  )
}

/** The days of a brief's sports by day, each with its sports in small letters. */
const daySports = (sports: PlannedSport[]) =>
  sports.map((sport) => SPORT_NAMES[sport].toLowerCase()).join(' and ')

/**
 * What the week's brief set, one line for each field it set, in the words of
 * the brief's form, and the reason when one was given (the week brief, stage
 * 3). Every value is the server's, as the plan's copy holds it.
 */
function BriefSet({ brief }: { brief: WeekBriefSet }) {
  const headingId = useId()
  const lines: { name: string; value: string }[] = []
  if (brief.load !== null) {
    lines.push({ name: 'Load', value: formatNumber(brief.load) })
  }
  if (brief.split !== null) {
    lines.push({
      name: 'Split',
      value: brief.split
        .map((one) => `${SPORT_NAMES[one.sport]} ${one.percent}%`)
        .join(', '),
    })
  }
  if (brief.bricks !== null) {
    lines.push({
      name: 'Bricks',
      value:
        brief.bricks.length === 0
          ? 'no brick'
          : brief.bricks
              .map(
                (one) =>
                  `${WEEKDAY_NAMES[one.day]}, ${BRICK_NAMES[one.kind].toLowerCase()}`,
              )
              .join('; '),
    })
  }
  if (brief.days !== null) {
    lines.push({
      name: 'Sports by day',
      value: brief.days
        .map((one) => `${WEEKDAY_NAMES[one.day]}, ${daySports(one.sports)}`)
        .join('; '),
    })
  }
  if (brief.keys !== null) {
    lines.push({
      name: 'Key sessions',
      value:
        brief.keys.length === 0
          ? 'none'
          : brief.keys
              .map((one) =>
                one.level === null
                  ? one.name
                  : `${one.name}, ${levelName(one.level).toLowerCase()}`,
              )
              .join('; '),
    })
  }
  for (const one of brief.long ?? []) {
    lines.push({
      name: LONG_NAMES[one.sport],
      value: formatDuration(one.seconds),
    })
  }
  if (brief.why !== null) lines.push({ name: 'Why', value: brief.why })

  return (
    <div className={styles.briefSet}>
      <h3 id={headingId} className={styles.briefSetHeading}>
        {BRIEF_BY[brief.by]}
      </h3>
      <ul aria-labelledby={headingId} className={styles.briefSetList}>
        {lines.map(({ name, value }) => (
          <li key={name}>
            <span className={styles.briefSetName}>{name}:</span> {value}
          </li>
        ))}
      </ul>
    </div>
  )
}

/**
 * A brick asked of the week that the week does not hold: its day and kind in
 * words, then the server's sentence of why.
 */
const leftOutSentence = ({ day, kind, sentence }: LeftOut) =>
  `${formatWeekdayInFull(day)}’s brick (${BRICK_NAMES[kind].toLowerCase()}) is not in this week. ${sentence}`

/** A brick's legs in words: "Brick: bike, then run". */
const brickName = (brick: SessionBrick) =>
  `Brick: ${BRICK_NAMES[brick.kind].toLowerCase()}`

/** The legs of one brick, in the order the server gives them, and the brick they make. */
interface BrickLegs {
  brick: SessionBrick
  legs: PlanSession[]
}

/**
 * A day's sessions as the server gives them, the legs of a brick held
 * together: a run of sessions that each say they are a leg is one brick. The
 * screen finds a leg by its `brick` alone, never by its start or its sport.
 */
function grouped(sessions: PlanSession[]): (PlanSession | BrickLegs)[] {
  const items: (PlanSession | BrickLegs)[] = []
  for (const one of sessions) {
    const last = items[items.length - 1]
    if (one.brick === null) items.push(one)
    else if (last !== undefined && 'legs' in last && one.brick.leg > 1) {
      last.legs.push(one)
    } else items.push({ brick: one.brick, legs: [one] })
  }
  return items
}

/**
 * What each of the plan's sports adds up to in the week, as the server worked
 * it out (`by_sport`): its time, its planned load and its share of the week's
 * time. A ruling of step 10 of stage 3: a week of one sport shows nothing
 * here, since the week's own figures already say it all, and a cyclist's
 * Planning stays as it was.
 */
function BySport({ week }: { week: PlannedWeek }) {
  if (week.by_sport.length < 2) return null
  return (
    <div role="group" aria-label="The week by sport">
      <dl className={styles.bySport}>
        {week.by_sport.map((one) => (
          <div key={one.sport} className={styles.bySportRow}>
            <dt>{SPORT_NAMES[one.sport]}</dt>
            <dd>
              <span>{formatHours(one.seconds)}</span>
              <span>Load {formatNumber(one.load)}</span>
              <span>{formatShare(one.share)} of the time</span>
            </dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

/**
 * The days from the week's first to its last, as the server gives them, each
 * with its sessions. Listing the days between two days is calendar arithmetic;
 * where the week starts and ends is the server's.
 */
function Days({ week }: { week: PlannedWeek }) {
  const ids = useId()
  // A week of the bike alone says no sport beside its sessions, as before
  // runs and swims were planned; any other week names each session's.
  const sayTheSport = week.by_sport.some((one) => one.sport !== 'bike')
  const days: string[] = []
  for (
    let day = week.week_start;
    day <= week.week_end;
    day = shiftDays(day, 1)
  ) {
    days.push(day)
  }

  return (
    <ol aria-label="Days of the week" className={styles.weekDays}>
      {days.map((day) => {
        const sessions = week.sessions.filter((one) => one.day === day)
        const dayId = `${ids}-${day}`
        return (
          <li key={day} aria-labelledby={dayId} className={styles.day}>
            <h3 id={dayId} className={styles.dayName}>
              {formatDayOfWeek(day)}
            </h3>
            {sessions.length === 0 ? (
              <p className={styles.none}>No session</p>
            ) : (
              <ul className={styles.sessions}>
                {grouped(sessions).map((item) =>
                  'legs' in item ? (
                    <Brick
                      key={item.legs.map((one) => one.id).join(' ')}
                      brick={item}
                      sayTheSport={sayTheSport}
                    />
                  ) : (
                    <Session
                      key={item.id}
                      session={item}
                      sayTheSport={sayTheSport}
                    />
                  ),
                )}
              </ul>
            )}
          </li>
        )
      })}
    </ol>
  )
}

/**
 * The legs of a brick as one thing: a line naming the brick, and the legs
 * under it in the order the server gives them.
 */
function Brick({
  brick: { brick, legs },
  sayTheSport,
}: {
  brick: BrickLegs
  sayTheSport: boolean
}) {
  const nameId = useId()
  return (
    <li className={styles.brick}>
      <p id={nameId} className={styles.brickName}>
        {brickName(brick)}
      </p>
      <ul aria-labelledby={nameId} className={styles.sessions}>
        {legs.map((one) => (
          <Session key={one.id} session={one} sayTheSport={sayTheSport} />
        ))}
      </ul>
    </li>
  )
}

/**
 * A planned session: when, what, how long, its load, and why it is there.
 * Its title leads to its page, which belongs to the Calendar (step 12). In a
 * week that is not of the bike alone it says its sport in a word, so that a
 * ride, a run and a swim are told apart without a colour.
 */
function Session({
  session,
  sayTheSport,
}: {
  session: PlanSession
  sayTheSport: boolean
}) {
  return (
    <li className={session.key ? styles.keySession : styles.session}>
      <p className={styles.sessionTitle}>
        <Link to={`/calendar/planned/${session.id}`}>{session.title}</Link>
      </p>
      <p className={styles.sessionNumbers}>
        {sayTheSport && (
          <span className={styles.sport}>{SESSION_SPORTS[session.sport]}</span>
        )}
        {session.brick !== null && (
          <span className={styles.leg}>
            Brick, leg {session.brick.leg} of {session.brick.legs}
          </span>
        )}
        <span>{session.start}</span>
        <span>{formatDuration(session.seconds)}</span>
        <span>Load {formatNumber(session.load)}</span>
      </p>
      {session.key && <p className={styles.keyWord}>Key session</p>}
      <p className={styles.reason}>{session.reason.sentence}</p>
    </li>
  )
}
