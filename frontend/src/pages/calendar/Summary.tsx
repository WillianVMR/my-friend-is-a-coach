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
 */
export function Summary({ week }: { week: CalendarWeek }) {
  const { summary } = week
  const standing = (value: number | null) =>
    value === null ? OPEN : formatNumber(value)
  const figures = [
    ['Activities', String(summary.activities)],
    ['Time', formatHours(summary.seconds)],
    ['Load', formatNumber(summary.load)],
    [
      'Our loads',
      `${summary.load_sources.ours} of ${summary.load_sources.total}`,
    ],
    ['Fitness', standing(summary.fitness)],
    ['Fatigue', standing(summary.fatigue)],
    ['Form', standing(summary.form)],
  ] as const

  return (
    <div
      role="group"
      aria-label={`Week of ${formatDay(week.first_day)}`}
      className={styles.summary}
    >
      <dl className={styles.sums}>
        {figures.map(([name, value]) => (
          <div key={name} className={styles.sum}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {summary.as_of !== null && summary.as_of !== week.last_day && (
        <p className={styles.asOf}>On {formatDay(summary.as_of)}</p>
      )}
    </div>
  )
}
