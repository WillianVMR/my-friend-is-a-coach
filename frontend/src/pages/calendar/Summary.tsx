import type { CalendarWeek } from '../../api/calendar'
import { formatDay, formatHours, formatNumber } from '../../format'
import styles from './calendar.module.css'

/** Shown where the daily series has no day in the week. */
const OPEN = '–'

/**
 * What a week adds up to: its activities that count, their time and load, and
 * where fitness, fatigue and form stood at its end (spec 4.1).
 *
 * Every number is the server's. Fitness, fatigue and form are of the week's
 * last day; in a week that is not over they are of the last day the series
 * reaches, and that day is named.
 *
 * A week with no activity that the series does not reach, one to come or one
 * from before the history, has nothing to add up and says only that.
 */
export function Summary({ week }: { week: CalendarWeek }) {
  const { summary } = week
  const standing = (value: number | null) =>
    value === null ? OPEN : formatNumber(value)
  const figures = [
    { name: 'Activities', value: String(summary.activities) },
    { name: 'Time', value: formatHours(summary.seconds) },
    { name: 'Load', value: formatNumber(summary.load) },
    {
      name: 'Our loads',
      value: `${summary.load_sources.ours} of ${summary.load_sources.total}`,
      // A word on the load, not a sum of its own: a list gives it its own line.
      aside: true,
    },
    { name: 'Fitness', value: standing(summary.fitness) },
    { name: 'Fatigue', value: standing(summary.fatigue) },
    { name: 'Form', value: standing(summary.form) },
  ]

  return (
    <div
      role="group"
      aria-label={`Week of ${formatDay(week.first_day)}`}
      className={styles.summary}
    >
      {summary.activities === 0 && summary.as_of === null ? (
        <p className={styles.none}>No activity</p>
      ) : (
        <>
          <dl className={styles.sums}>
            {figures.map(({ name, value, aside }) => (
              <div key={name} className={aside ? styles.sumAside : styles.sum}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          {summary.as_of !== null && summary.as_of !== week.last_day && (
            <p className={styles.asOf}>On {formatDay(summary.as_of)}</p>
          )}
        </>
      )}
    </div>
  )
}
