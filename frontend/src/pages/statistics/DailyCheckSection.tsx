import { useId } from 'react'
import {
  useDataCheck,
  type Agreement,
  type DataCheck,
  type DayCheck,
} from '../../api/stats'
import { LineChart } from '../../charts/LineChart'
import { useShown } from '../../charts/useShown'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatChange, formatDay, formatNumber } from '../../format'
import styles from './statistics.module.css'

/**
 * Our fitness and fatigue next to Intervals.icu's, day by day (spec 4.3 and 8.8).
 *
 * Which days are within the tolerance, and whether enough of them are, is
 * decided by the backend. Nothing here compares two numbers.
 */
export function DailyCheckSection() {
  const headingId = useId()
  const check = useDataCheck()

  return (
    <section aria-labelledby={headingId} className={styles.check}>
      <h3 id={headingId} className={styles.checkHeading}>
        Data check: fitness and fatigue
      </h3>
      {check.isPending ? (
        <Pending />
      ) : check.isError ? (
        <Problem
          error={check.error}
          retrying={check.isFetching}
          onRetry={() => void check.refetch()}
        />
      ) : (
        <DailyCheck check={check.data} />
      )}
    </section>
  )
}

function DailyCheck({ check }: { check: DataCheck }) {
  const { daily, load_sources: sources } = check
  const tolerance = formatNumber(daily.tolerance)
  // The first days of both series say little. They are not counted, and not drawn.
  const days = daily.days.filter((day) => !day.in_warm_up)
  const outside = days
    .filter((day) => !day.fitness_agrees || !day.fatigue_agrees)
    .toReversed()

  return (
    <>
      <p className={styles.lede}>
        Our numbers next to the ones Intervals.icu works out from the same
        training. A day agrees when the two are within {tolerance} of each
        other, and every day has to.
      </p>

      <div
        role="group"
        aria-label={`Days within ${tolerance} of Intervals.icu\u0027s`}
      >
        <dl className={styles.verdicts}>
          <Verdict name="Fitness" agreement={daily.fitness} />
          <Verdict name="Fatigue" agreement={daily.fatigue} />
        </dl>
      </div>

      {days.length === 0 ? (
        <p className={styles.empty}>No day to compare yet.</p>
      ) : (
        <Differences days={days} tolerance={daily.tolerance} />
      )}

      <p className={styles.note}>
        The first {daily.warm_up_days} days of the series are not counted: both
        sides start from nothing and need time to meet.
      </p>
      <p className={styles.note}>
        {sources.ours} of {sources.total} activities bring a load of our own.
        The others bring Intervals.icu&apos;s, until their sport has a model.
      </p>
      <p className={styles.note}>
        Fitness and fatigue here are built from loads worked out with the FTP
        Intervals.icu used. The chart of fitness follows your own FTP where one
        holds, so the two can differ.
      </p>

      {days.length > 0 &&
        (outside.length === 0 ? (
          <p className={styles.note}>No day is outside the tolerance.</p>
        ) : (
          <div className={styles.tableFrame}>
            <OutsideTable days={outside} />
          </div>
        ))}
    </>
  )
}

function Verdict({ name, agreement }: { name: string; agreement: Agreement }) {
  return (
    <div className={styles.verdict}>
      <dt>{name}</dt>
      <dd>
        {agreement.agreeing} of {agreement.compared} days{' '}
        <span className={agreement.met ? styles.met : styles.notMet}>
          {agreement.met ? 'Met' : 'Not met'}
        </span>
      </dd>
    </div>
  )
}

/** How far each day's two sides are apart, drawn, with one day in numbers. */
function Differences({
  days,
  tolerance,
}: {
  days: DayCheck[]
  tolerance: number
}) {
  const { shown, canGoBack, choose, goHome } = useShown(days.length)
  const day = days[shown]!

  return (
    <>
      <div className={styles.readout}>
        <table className={styles.sides}>
          <caption>Day shown: {formatDay(day.day)}</caption>
          <thead>
            <tr>
              <th scope="col" />
              <th scope="col">Ours</th>
              <th scope="col">Intervals.icu</th>
              <th scope="col">Difference</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">
                <Key color="var(--series-1)" />
                Fitness
              </th>
              <td>{formatNumber(day.fitness)}</td>
              <td>{formatNumber(day.intervals_fitness)}</td>
              <td>{formatChange(day.fitness_difference)}</td>
            </tr>
            <tr>
              <th scope="row">
                <Key color="var(--series-2)" />
                Fatigue
              </th>
              <td>{formatNumber(day.fatigue)}</td>
              <td>{formatNumber(day.intervals_fatigue)}</td>
              <td>{formatChange(day.fatigue_difference)}</td>
            </tr>
          </tbody>
        </table>
        {canGoBack && (
          <button type="button" className={styles.quiet} onClick={goHome}>
            Back to the last day
          </button>
        )}
      </div>

      <LineChart
        label="Day shown in the chart of differences"
        axis={{ kind: 'days', days: days.map((one) => one.day) }}
        series={[
          {
            name: 'Fitness',
            color: 'var(--series-1)',
            values: days.map((one) => one.fitness_difference),
          },
          {
            name: 'Fatigue',
            color: 'var(--series-2)',
            values: days.map((one) => one.fatigue_difference),
          },
        ]}
        shown={shown}
        onChoose={choose}
        describe={(index) => inWords(days[index]!)}
        band={{ low: -tolerance, high: tolerance }}
      />
      <p className={styles.caption}>
        Ours minus Intervals.icu&apos;s, day by day. The shaded band is the
        tolerance.
      </p>
    </>
  )
}

function inWords(day: DayCheck): string {
  return (
    `${formatDay(day.day)}: fitness ${formatChange(day.fitness_difference)}, ` +
    `fatigue ${formatChange(day.fatigue_difference)} from Intervals.icu`
  )
}

/** A short stroke in the color of a line of the chart. */
function Key({ color }: { color: string }) {
  return (
    <span
      className={styles.key}
      style={{ background: color }}
      aria-hidden="true"
    />
  )
}

/**
 * The days that count and are outside the tolerance, newest first.
 *
 * The differences come first: on a phone the table is wider than the screen,
 * and what scrolls out of sight should be the detail, not the finding.
 */
function OutsideTable({ days }: { days: DayCheck[] }) {
  return (
    <table className={styles.table}>
      <caption>Days outside the tolerance</caption>
      <thead>
        <tr>
          <th scope="col">Day</th>
          <th scope="col">Fitness difference</th>
          <th scope="col">Fatigue difference</th>
          <th scope="col">Fitness</th>
          <th scope="col">Intervals.icu</th>
          <th scope="col">Fatigue</th>
          <th scope="col">Intervals.icu</th>
        </tr>
      </thead>
      <tbody>
        {days.map((day) => (
          <tr key={day.day}>
            <th scope="row">{formatDay(day.day)}</th>
            <td>
              <Difference
                value={day.fitness_difference}
                agrees={day.fitness_agrees}
              />
            </td>
            <td>
              <Difference
                value={day.fatigue_difference}
                agrees={day.fatigue_agrees}
              />
            </td>
            <td>{formatNumber(day.fitness)}</td>
            <td>{formatNumber(day.intervals_fitness)}</td>
            <td>{formatNumber(day.fatigue)}</td>
            <td>{formatNumber(day.intervals_fatigue)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** A difference, set in bold when it is outside the tolerance. */
function Difference({ value, agrees }: { value: number; agrees: boolean }) {
  const text = formatChange(value)
  return agrees ? text : <strong className={styles.outside}>{text}</strong>
}
