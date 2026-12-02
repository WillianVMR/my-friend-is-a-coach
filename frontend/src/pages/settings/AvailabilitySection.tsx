import { useId } from 'react'
import { useAvailability, type Availability } from '../../api/availability'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { countOf, formatHours, formatHoursAsSent } from '../../format'
import type { SectionId } from './sections'
import styles from './settings.module.css'
import { WEEKDAY_NAMES } from './weekdays'
import { windowInWords } from './windows'

/**
 * When the athlete can train: the windows of each day of the week, on their
 * own clock, and the limits on the week (spec 3 and 4.4).
 *
 * The server says everything that is worked out here: whether a week can be,
 * the order of the windows, and what they add up to.
 */
export function AvailabilitySection() {
  const headingId = useId()
  const asked = useAvailability()

  return (
    <section
      id={'availability' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading} tabIndex={-1}>
        Availability
      </h2>
      <p className={styles.lede}>
        When you can train: windows of time on each day of the week, and limits
        on the week.
      </p>
      <p className={styles.ledeNote}>
        Nothing reads the windows yet: the plan that fits into them comes in a
        later step.
      </p>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : asked.data.timezone === null ? (
        <p className={styles.note}>
          Import the history first, under Intervals.icu above: the week belongs
          to an athlete, and there is none before anything has come in.
        </p>
      ) : (
        <Week availability={asked.data} timezone={asked.data.timezone} />
      )}
    </section>
  )
}

/** The week as stored: each day's windows, the clock they are on, and the limits. */
function Week({
  availability,
  timezone,
}: {
  availability: Availability
  timezone: string
}) {
  const weekId = useId()
  const limitsId = useId()
  const hours = availability.weekly_hours_max

  return (
    <>
      <h3 id={weekId} className={styles.subheading}>
        The week
      </h3>
      <ul aria-labelledby={weekId} className={styles.week}>
        {availability.week.map(({ day, windows }) => (
          <li key={day} className={styles.weekday}>
            <span className={styles.weekdayName}>{WEEKDAY_NAMES[day]}</span>
            {windows.length === 0 ? (
              <span className={styles.since}>No window</span>
            ) : (
              <ul aria-label={WEEKDAY_NAMES[day]} className={styles.windows}>
                {windows.map((one) => (
                  <li key={one.start}>{windowInWords(one)}</li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
      <p className={styles.hint}>
        The times are on your own clock, in the time zone {timezone}.
      </p>

      <h3 id={limitsId} className={`${styles.subheading} ${styles.limitsName}`}>
        Limits
      </h3>
      <ul aria-labelledby={limitsId} className={styles.limits}>
        <li>
          At most{' '}
          {countOf(availability.max_sessions_per_day, 'session', 'sessions')} a
          day.
        </li>
        <li>
          {hours === null
            ? 'No limit on the hours of a week: the windows are the limit.'
            : `At most ${formatHoursAsSent(hours)} a week.`}
        </li>
        <li>
          The windows add up to {formatHours(availability.windows_seconds)} a
          week.
        </li>
      </ul>
    </>
  )
}
