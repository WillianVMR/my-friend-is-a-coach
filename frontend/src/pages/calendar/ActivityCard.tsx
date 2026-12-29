import { Link } from 'react-router'
import type { CalendarActivity, CalendarMatch } from '../../api/types'
import {
  formatActivityType,
  formatDistance,
  formatDuration,
  formatNumber,
  formatTimeOfDay,
} from '../../format'
import { useWords } from '../../words/useLanguage'
import styles from './calendar.module.css'
import { HOW_IT_WENT } from './anchors'
import { cardWords } from './cardWords'
import { matchWords } from './match'
import { unpairedWords } from './matchingWords'
import { sharedCalendarWords } from './sharedCalendarWords'

/**
 * One completed activity: what it was, its title, how long it took and its load.
 * The title leads to the activity's own page.
 *
 * In the month there is room for little, so a load that is Intervals.icu's
 * carries a mark there, explained once under the calendar, and says so in
 * words to a screen reader. In the list of a week it says so in words, next
 * to the start time and the distance.
 *
 * A copy set aside is shown too, and says that it is not counted.
 *
 * A recording a stream check flagged part of says so: with a mark in the
 * month, in words in the list. Which part is on the activity's own page.
 *
 * Since stage 4 (spec 13.1) it says what it was to the plan, in words in the
 * month and in the list: the class of its pair and the title of the planned
 * session it carried out ("Planned as Short intervals"); when that session
 * was planned for the day before or after, a mark with its short weekday
 * ("Planned for Fri") beside the class, where a cut title cannot hide it; or
 * "Unplanned". All of it is the server's answer looked up by the activity's
 * id; a long title is cut short in the month like the activity's own.
 *
 * One the server asks about leads to the check-in on its page.
 */
export function ActivityCard({
  activity,
  timeZone,
  compact,
  match,
  unplanned,
}: {
  activity: CalendarActivity
  timeZone: string | null
  compact: boolean
  /** Its pair in the Calendar's answer, if it has one. */
  match: CalendarMatch | undefined
  /** Whether the Calendar's answer names it unplanned. */
  unplanned: boolean
}) {
  const words = useWords(cardWords)
  const shared = useWords(sharedCalendarWords)
  const unpaired = useWords(unpairedWords)
  const plannedAs =
    match === undefined ? null : words.plannedAs(match.session_title)
  const flagged = activity.flags.length > 0
  return (
    <li
      className={activity.counts ? styles.card : styles.cardSetAside}
      data-sport={activity.sport}
    >
      <span className={styles.kind}>
        {!compact && timeZone !== null && (
          <span className={styles.time}>
            {formatTimeOfDay(activity.start_time, timeZone)}
          </span>
        )}
        {formatActivityType(activity.type)}
        {compact && flagged && (
          <span className={styles.flagged}>
            <span aria-hidden="true" className={styles.flagMark}>
              !
            </span>{' '}
            <span className={styles.unseen}>{words.flagged}</span>
          </span>
        )}
      </span>
      <Link
        className={styles.name}
        to={`/calendar/activity/${activity.id}`}
        title={activity.name ?? undefined}
      >
        {activity.name ?? shared.untitled}
      </Link>
      <span className={styles.numbers}>
        {activity.seconds !== null && (
          <span>{formatDuration(activity.seconds)}</span>
        )}
        {!compact &&
          activity.distance_m !== null &&
          activity.distance_m > 0 && (
            <span>{formatDistance(activity.distance_m, activity.sport)}</span>
          )}
        {activity.load !== null && (
          <span>
            {shared.load(formatNumber(activity.load))}
            {activity.load_source === 'intervals' &&
              (compact ? (
                <>
                  <span aria-hidden="true">*</span>
                  <span className={styles.unseen}>{shared.fromIntervals}</span>
                </>
              ) : (
                shared.fromIntervals
              ))}
          </span>
        )}
      </span>
      {!compact && flagged && (
        <span className={styles.flaggedWords}>{words.flagged}</span>
      )}
      {match !== undefined && (
        <span className={styles.matched}>
          <span className={styles.matchMark}>
            {matchWords(match.kind, compact)}
          </span>
          {match.adjacent && (
            <span className={styles.matchMark}>
              {words.plannedFor(match.session_day)}
            </span>
          )}
          <span className={styles.plannedAs} title={plannedAs ?? undefined}>
            {plannedAs}
          </span>
        </span>
      )}
      {unplanned && (
        <span className={styles.matched}>
          <span className={styles.matchMark}>{unpaired.unplanned}</span>
        </span>
      )}
      {!activity.counts && (
        <span className={styles.setAside}>{words.copy}</span>
      )}
      {activity.check_in === 'asked' && (
        <Link
          className={styles.asksHowItWent}
          to={`/calendar/activity/${activity.id}#${HOW_IT_WENT}`}
        >
          {compact ? words.howDidItGoShort : words.howDidItGo}
        </Link>
      )}
    </li>
  )
}
