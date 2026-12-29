import { useId, useState } from 'react'
import {
  usePowerCurve,
  type CriticalPowerReading,
  type CurvePoint,
  type CurveWindow,
  type PowerCurve,
} from '../../api/stats'
import { LineChart } from '../../charts/LineChart'
import { useShown } from '../../charts/useShown'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatDay, formatDuration, formatWatts } from '../../format'
import { useWords } from '../../words/useLanguage'
import { fittedAt, fittedSeries } from './fittedCurve'
import { fittedCurveWords } from './fittedCurveWords'
import { FittedRow } from './FittedRow'
import { powerCurveWords } from './powerCurveWords'
import styles from './statistics.module.css'

/** How each period is called and drawn, in the order they are read. */
const WINDOWS: { window: CurveWindow; name: string; color: string }[] = [
  { window: 'last_90_days', name: 'Last 90 days', color: 'var(--series-1)' },
  {
    window: 'previous_90_days',
    name: 'The 90 days before',
    color: 'var(--series-1-before)',
  },
  { window: 'all_time', name: 'All time', color: 'var(--series-reference)' },
]

/** The duration the chart shows until another is chosen: the one FTP is read from. */
const HOME_SECONDS = 1200

const NONE = 'No ride this long'

/** The best power held for each length of time (spec 4.3 and 8.2). */
export function PowerCurveSection() {
  const headingId = useId()
  const curve = usePowerCurve()

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        Power curve
      </h2>
      {curve.isPending ? (
        <Pending />
      ) : curve.isError ? (
        <Problem
          error={curve.error}
          retrying={curve.isFetching}
          onRetry={() => void curve.refetch()}
        />
      ) : curve.data.today === null ? (
        <p className={styles.empty}>
          Nothing to show yet. Import your history from Intervals.icu first.
        </p>
      ) : curve.data.curves.every((one) => one.points.length === 0) ? (
        <p className={styles.empty}>No ride with trainer power yet.</p>
      ) : (
        <>
          <Curves curve={curve.data} today={curve.data.today} />
          {curve.data.critical_power && (
            <Reading reading={curve.data.critical_power} />
          )}
        </>
      )}
    </section>
  )
}

function Curves({ curve, today }: { curve: PowerCurve; today: string }) {
  const fitWords = useWords(fittedCurveWords)
  const [tableOpen, setTableOpen] = useState(false)
  const tableId = useId()

  // Every duration some period reaches, shortest first.
  const seconds = [
    ...new Set(
      curve.curves.flatMap((one) => one.points.map((point) => point.seconds)),
    ),
  ].sort((a, b) => a - b)
  const periods = WINDOWS.map((one) => {
    const found = curve.curves.find((each) => each.window === one.window)
    const points = new Map(found?.points.map((point) => [point.seconds, point]))
    return {
      ...one,
      rides: found?.rides ?? 0,
      // In step with `seconds`; null where the period has no ride that long.
      points: seconds.map((each) => points.get(each) ?? null),
    }
  })
  const fit = curve.critical_power?.fit ?? null
  const fitted = fit && fittedAt(seconds, fit.fitted, (point) => point.watts)
  const fitOf = (watts: number | null) =>
    watts === null ? fitWords.outside : formatWatts(watts)

  const home = seconds.indexOf(HOME_SECONDS)
  const { shown, choose } = useShown(
    seconds.length,
    home === -1 ? seconds.length - 1 : home,
  )
  const [last, before, all] = periods
  const fitHere = fitted?.[shown] ?? null

  return (
    <>
      <p className={styles.lede}>
        The highest power you held for each length of time, in watts, from the
        rides with trainer power.
      </p>

      <div className={styles.readout}>
        <table role="table" className={`${styles.sides} ${styles.stacked}`}>
          <caption>Duration shown: {formatDuration(seconds[shown]!)}</caption>
          <thead role="rowgroup">
            <tr role="row">
              <th role="columnheader" scope="col" />
              <th role="columnheader" scope="col">
                Best power
              </th>
              <th role="columnheader" scope="col">
                Set on
              </th>
            </tr>
          </thead>
          <tbody role="rowgroup">
            {periods.map((period) => {
              const point = period.points[shown] ?? null
              return (
                <tr role="row" key={period.window}>
                  <th role="rowheader" scope="row">
                    <span
                      className={styles.key}
                      style={{ background: period.color }}
                      aria-hidden="true"
                    />
                    {period.name}
                  </th>
                  <td role="cell">{point ? formatWatts(point.watts) : NONE}</td>
                  <td role="cell">{point ? formatDay(point.day) : ''}</td>
                </tr>
              )
            })}
            {fitted && (
              <FittedRow
                value={fitHere === null ? null : formatWatts(fitHere)}
              />
            )}
          </tbody>
        </table>
      </div>

      <LineChart
        label="Duration shown in the chart"
        axis={{ kind: 'durations', seconds }}
        series={[
          // The fit first, then the reference, so the two periods lie on top.
          ...(fitted ? [fittedSeries(fitWords.fitted, fitted)] : []),
          ...periods.toReversed().map((period) => ({
            name: period.name,
            color: period.color,
            values: period.points.map((point) => point?.watts ?? null),
          })),
        ]}
        shown={shown}
        onChoose={choose}
        describe={(index) =>
          `${formatDuration(seconds[index]!)}: ` +
          periods
            .map(
              (period) =>
                `${period.name.toLowerCase()} ${inWords(period.points[index] ?? null)}`,
            )
            .join(', ') +
          (fitted
            ? `. ${fitWords.fitted}: ${fitOf(fitted[index] ?? null)}`
            : '')
        }
      />

      {fitted && <p className={styles.note}>{fitWords.drawnAs}</p>}
      <p className={styles.note}>
        The last 90 days end on {formatDay(today)}. Rides with trainer power:{' '}
        {last!.rides} in the last 90 days, {before!.rides} in the 90 before,{' '}
        {all!.rides} in all.
      </p>

      <button
        type="button"
        className={styles.quiet}
        aria-expanded={tableOpen}
        aria-controls={tableId}
        onClick={() => setTableOpen(!tableOpen)}
      >
        {tableOpen ? 'Hide the table' : 'Show as table'}
      </button>
      <div id={tableId} className={styles.tableFrame}>
        {tableOpen && (
          <table className={styles.table}>
            <caption>Best power by duration</caption>
            <thead>
              <tr>
                <th scope="col">Duration</th>
                {periods.map((period) => (
                  <th key={period.window} scope="col">
                    {period.name}
                  </th>
                ))}
                {fitted && <th scope="col">{fitWords.fitted}</th>}
              </tr>
            </thead>
            <tbody>
              {seconds.map((each, index) => (
                <tr key={each}>
                  <th scope="row">{formatDuration(each)}</th>
                  {periods.map((period) => (
                    <td key={period.window}>
                      {inWords(period.points[index] ?? null, NONE)}
                    </td>
                  ))}
                  {fitted && <td>{fitOf(fitted[index] ?? null)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  )
}

/** The critical power of the last 90 days, or the server's sentence of why there is none. */
function Reading({
  reading: { fit, no_fit },
}: {
  reading: CriticalPowerReading
}) {
  const words = useWords(powerCurveWords)
  return (
    <div className={styles.reading}>
      {fit !== null ? (
        <p>
          {words.reading(
            fit.efforts[0]!.seconds,
            fit.efforts.at(-1)!.seconds,
            fit.watts,
            fit.w_prime_joules,
          )}
        </p>
      ) : (
        no_fit !== null && <p>{no_fit}.</p>
      )}
      <p className={styles.soft}>{words.notAThreshold}</p>
    </div>
  )
}

function inWords(point: CurvePoint | null, none = NONE.toLowerCase()): string {
  return point ? formatWatts(point.watts) : none
}
