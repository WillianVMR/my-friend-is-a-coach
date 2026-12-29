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
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { summaryWords } from '../calendar/summaryWords'
import { checksWords } from './checksWords'
import { dailyCheckWords } from './dailyCheckWords'
import { fitnessWords } from './fitnessWords'
import { recoveryWords } from './recoveryWords'
import styles from './statistics.module.css'

/**
 * Our fitness and fatigue next to Intervals.icu's, day by day (spec 4.3 and 8.8).
 *
 * Which days are within the tolerance, and whether enough of them are, is
 * decided by the backend. Nothing here compares two numbers.
 */
export function DailyCheckSection() {
  const words = useWords(dailyCheckWords)
  const headingId = useId()
  const check = useDataCheck()

  return (
    <section aria-labelledby={headingId} className={styles.check}>
      <h3 id={headingId} className={styles.checkHeading}>
        {words.heading}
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
  const words = useWords(dailyCheckWords)
  const names = useWords(summaryWords)
  const { daily, load_sources: sources } = check
  const tolerance = formatNumber(daily.tolerance)
  // The first days of both series say little. They are not counted, and not drawn.
  const days = daily.days.filter((day) => !day.in_warm_up)
  const outside = days
    .filter((day) => !day.fitness_agrees || !day.fatigue_agrees)
    .toReversed()

  return (
    <>
      <p className={styles.lede}>{words.lede(tolerance)}</p>

      <div role="group" aria-label={words.verdicts(tolerance)}>
        <dl className={styles.verdicts}>
          <Verdict name={names.fitness} agreement={daily.fitness} />
          <Verdict name={names.fatigue} agreement={daily.fatigue} />
        </dl>
      </div>

      {days.length === 0 ? (
        <p className={styles.empty}>{words.noneYet}</p>
      ) : (
        <Differences days={days} tolerance={daily.tolerance} />
      )}

      <p className={styles.note}>{words.warmUp(daily.warm_up_days)}</p>
      <p className={styles.note}>
        {words.sources(sources.ours, sources.total)}
      </p>
      <p className={styles.note}>{words.whoseFtp}</p>

      {days.length > 0 &&
        (outside.length === 0 ? (
          <p className={styles.note}>{words.noneOutside}</p>
        ) : (
          <div className={styles.tableFrame}>
            <OutsideTable days={outside} />
          </div>
        ))}
    </>
  )
}

function Verdict({ name, agreement }: { name: string; agreement: Agreement }) {
  const { met, notMet } = useWords(checksWords)
  const { daysAgreeing } = useWords(dailyCheckWords)
  return (
    <div className={styles.verdict}>
      <dt>{name}</dt>
      <dd>
        {daysAgreeing(agreement.agreeing, agreement.compared)}{' '}
        <span className={agreement.met ? styles.met : styles.notMet}>
          {agreement.met ? met : notMet}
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
  const words = useWords(dailyCheckWords)
  const names = useWords(summaryWords)
  const { ours, difference } = useWords(checksWords)
  const { backToLastDay } = useWords(fitnessWords)
  const { shown, canGoBack, choose, goHome } = useShown(days.length)
  const day = days[shown]!

  return (
    <>
      <div className={styles.readout}>
        <table className={styles.sides}>
          <caption>{words.dayShown(formatDay(day.day))}</caption>
          <thead>
            <tr>
              <th scope="col" />
              <th scope="col">{ours}</th>
              <th scope="col">Intervals.icu</th>
              <th scope="col">{difference}</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">
                <Key color="var(--series-1)" />
                {names.fitness}
              </th>
              <td>{formatNumber(day.fitness)}</td>
              <td>{formatNumber(day.intervals_fitness)}</td>
              <td>{formatChange(day.fitness_difference)}</td>
            </tr>
            <tr>
              <th scope="row">
                <Key color="var(--series-2)" />
                {names.fatigue}
              </th>
              <td>{formatNumber(day.fatigue)}</td>
              <td>{formatNumber(day.intervals_fatigue)}</td>
              <td>{formatChange(day.fatigue_difference)}</td>
            </tr>
          </tbody>
        </table>
        {canGoBack && (
          <button type="button" className={styles.quiet} onClick={goHome}>
            {backToLastDay}
          </button>
        )}
      </div>

      <LineChart
        label={words.dayShownInChart}
        axis={{ kind: 'days', days: days.map((one) => one.day) }}
        series={[
          {
            name: names.fitness,
            color: 'var(--series-1)',
            values: days.map((one) => one.fitness_difference),
          },
          {
            name: names.fatigue,
            color: 'var(--series-2)',
            values: days.map((one) => one.fatigue_difference),
          },
        ]}
        shown={shown}
        onChoose={choose}
        describe={(index) => inWords(days[index]!)}
        band={{ low: -tolerance, high: tolerance }}
      />
      <p className={styles.caption}>{words.drawnAs}</p>
    </>
  )
}

function inWords(day: DayCheck): string {
  return wordsNow(dailyCheckWords).spoken(
    formatDay(day.day),
    formatChange(day.fitness_difference),
    formatChange(day.fatigue_difference),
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
  const words = useWords(dailyCheckWords)
  const names = useWords(summaryWords)
  const { day: dayLabel } = useWords(recoveryWords)
  return (
    <table className={styles.table}>
      <caption>{words.outside}</caption>
      <thead>
        <tr>
          <th scope="col">{dayLabel}</th>
          <th scope="col">{words.fitnessDifference}</th>
          <th scope="col">{words.fatigueDifference}</th>
          <th scope="col">{names.fitness}</th>
          <th scope="col">Intervals.icu</th>
          <th scope="col">{names.fatigue}</th>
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
