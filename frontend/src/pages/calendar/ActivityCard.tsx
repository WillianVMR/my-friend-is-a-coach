import { Link } from 'react-router'
import type { CalendarActivity } from '../../api/calendar'
import {
  formatActivityType,
  formatDistance,
  formatDuration,
  formatNumber,
  formatTimeOfDay,
} from '../../format'
import styles from './calendar.module.css'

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
 */
export function ActivityCard({
  activity,
  timeZone,
  compact,
}: {
  activity: CalendarActivity
  timeZone: string | null
  compact: boolean
}) {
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
            <span className={styles.unseen}>{FLAGGED}</span>
          </span>
        )}
      </span>
      <Link
        className={styles.name}
        to={`/calendar/activity/${activity.id}`}
        title={activity.name ?? undefined}
      >
        {activity.name ?? 'Untitled'}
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
            Load {formatNumber(activity.load)}
            {activity.load_source === 'intervals' &&
              (compact ? (
                <>
                  <span aria-hidden="true">*</span>
                  <span className={styles.unseen}>, from Intervals.icu</span>
                </>
              ) : (
                ', from Intervals.icu'
              ))}
          </span>
        )}
      </span>
      {!compact && flagged && (
        <span className={styles.flaggedWords}>{FLAGGED}</span>
      )}
      {!activity.counts && (
        <span className={styles.setAside}>Copy, not counted</span>
      )}
    </li>
  )
}

/** What a card says of a recording a stream check flagged part of (spec 7.4). */
const FLAGGED = 'Part of the recording is flagged'
