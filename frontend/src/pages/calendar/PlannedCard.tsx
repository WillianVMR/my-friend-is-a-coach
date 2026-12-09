import { Link } from 'react-router'
import type { PlanSession } from '../../api/types'
import { formatDuration, formatNumber } from '../../format'
import { doublePlace, SESSION_SPORTS, sessionMarks } from '../planning/words'
import styles from './calendar.module.css'

/**
 * One planned session of a generated week (spec 4.1, step 12): its title,
 * which leads to the session's own page, how long it is planned to last and
 * its planned load, "Key session" for a key one and, for a leg of a brick,
 * its place among the legs ("Brick 1 of 2"), as the server numbers it, and
 * for one of a double threshold day's two sessions its place ("Double
 * threshold 1 of 2"), from the server's `double` alone.
 *
 * It says "Planned" and its sport in words ("Planned ride", "Planned run",
 * "Planned swim"), not only in its outline and colour, and is drawn apart
 * from an activity: dashed and unfilled where an activity is filled. Nothing
 * pairs it with an activity, so a session whose day has passed stays planned.
 *
 * In the list of a week it also says when it starts, "HH:MM" on the
 * athlete's clock as the server sends it; the month has no room for that.
 *
 * Its marks, changed by hand, locked, skipped, breaking a rule and edited
 * outside (step 21 of stage 3), are words read from the server's fields, in
 * the month and in the week, and a skipped one has its title struck through
 * (rulings approved with the plan, step 12 of stage 3). The month says them
 * in their short words, which fit its cell.
 */
export function PlannedCard({
  session,
  compact,
}: {
  session: PlanSession
  compact: boolean
}) {
  const marks = sessionMarks(session, compact)
  return (
    <li className={styles.planned} data-sport={session.sport}>
      <span className={styles.kind}>
        {!compact && <span className={styles.time}>{session.start}</span>}
        <span className={styles.plannedWord}>Planned</span>
        <span className={styles.plannedSport}>
          {SESSION_SPORTS[session.sport].toLowerCase()}
        </span>
        {session.key && <span>Key session</span>}
        {session.brick !== null && (
          <span>
            Brick {session.brick.leg} of {session.brick.legs}
          </span>
        )}
        {session.double !== null && (
          <span className={styles.doublePlace}>
            {doublePlace(session.double)}
          </span>
        )}
      </span>
      <Link
        className={styles.name}
        to={`/calendar/planned/${session.id}`}
        title={session.title}
      >
        {session.skipped ? <s>{session.title}</s> : session.title}
      </Link>
      {marks.length > 0 && (
        <span className={styles.marks}>
          {marks.map((mark) => (
            <span key={mark}>{mark}</span>
          ))}
        </span>
      )}
      <span className={styles.numbers}>
        <span>{formatDuration(session.seconds)}</span>
        <span>Load {formatNumber(session.load)}</span>
      </span>
    </li>
  )
}
