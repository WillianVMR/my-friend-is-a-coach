import { Link } from 'react-router'
import type { CalendarMatch, PlanSession } from '../../api/types'
import { formatDuration, formatNumber, formatWeekday } from '../../format'
import { useWords } from '../../words/useLanguage'
import { doublePlaceNow, sessionMarksNow } from '../planning/words'
import styles from './calendar.module.css'
import { cardWords } from './cardWords'
import { matchWords } from './match'
import { unpairedWords } from './matchingWords'
import { plannedSportWords, sharedCalendarWords } from './sharedCalendarWords'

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
 * from an activity: dashed and unfilled where an activity is filled.
 *
 * In the list of a week it also says when it starts, "HH:MM" on the
 * athlete's clock as the server sends it; the month has no room for that.
 *
 * Its marks, changed by hand, locked, skipped, breaking a rule and edited
 * outside (step 21 of stage 3), are words read from the server's fields, in
 * the month and in the week, and a skipped one has its title struck through
 * (rulings approved with the plan, step 12 of stage 3). The month says them
 * in their short words, which fit its cell.
 *
 * Since stage 4 (spec 13.1) one more mark says what became of it, in the
 * same words in the month and in the week: the class of its pair ("Done as
 * planned", "Partial", "Exceeded", "Done" for a pair with no ratio), and for
 * an activity done on the day before or after, a second mark with that day's
 * short weekday ("Done on Mon"); or "Missed". All of it is the server's
 * answer looked up by the session's id.
 */
export function PlannedCard({
  session,
  compact,
  match,
  missed,
}: {
  session: PlanSession
  compact: boolean
  /** Its pair in the Calendar's answer, if it has one. */
  match: CalendarMatch | undefined
  /** Whether the Calendar's answer names it missed. */
  missed: boolean
}) {
  const words = useWords(cardWords)
  const shared = useWords(sharedCalendarWords)
  const plannedSport = useWords(plannedSportWords)
  const unpaired = useWords(unpairedWords)
  const marks = [
    ...sessionMarksNow(session, compact),
    ...(match === undefined ? [] : [matchWords(match.kind, compact)]),
    ...(match?.adjacent
      ? [words.doneOn(formatWeekday(match.activity_day))]
      : []),
    ...(missed ? [unpaired.missed] : []),
  ]
  return (
    <li className={styles.planned} data-sport={session.sport}>
      <span className={styles.kind}>
        {!compact && <span className={styles.time}>{session.start}</span>}
        {words.planned(plannedSport[session.sport])}
        {session.key && <span>{shared.keySession}</span>}
        {session.brick !== null && (
          <span>{words.brickLeg(session.brick.leg, session.brick.legs)}</span>
        )}
        {session.double !== null && (
          <span className={styles.doublePlace}>
            {doublePlaceNow(session.double)}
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
        <span>{shared.load(formatNumber(session.load))}</span>
      </span>
    </li>
  )
}
