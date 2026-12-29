import { useId, useState } from 'react'
import {
  usePaceCurve,
  type CriticalSpeedReading,
  type CurveWindow,
  type PaceCurve,
  type PacePoint,
} from '../../api/stats'
import { LineChart } from '../../charts/LineChart'
import { useShown } from '../../charts/useShown'
import { Choice } from '../../components/Choice'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatDay, formatDuration, formatPace } from '../../format'
import { useWords } from '../../words/useLanguage'
import { written } from '../settings/thresholdWords'
import { runsShowWords } from '../settings/whatTrainingShowsWords'
import { fittedAt, fittedSeries } from './fittedCurve'
import { fittedCurveWords } from './fittedCurveWords'
import { FittedRow } from './FittedRow'
import { paceCurveWords } from './paceCurveWords'
import styles from './statistics.module.css'
import { volumeWords } from './volumeWords'
import { weeksWords } from './weeksWords'

/** Which of a run's two best efforts: hill-corrected, or as recorded. */
type Form = 'flat' | 'recorded'

/** How each period is drawn, as on the power curve, in the order they are read. */
const WINDOWS: { window: CurveWindow; color: string }[] = [
  { window: 'last_90_days', color: 'var(--series-1)' },
  { window: 'previous_90_days', color: 'var(--series-1-before)' },
  { window: 'all_time', color: 'var(--series-reference)' },
]

/** The duration the chart shows until another is chosen, as on the power curve. */
const HOME_SECONDS = 1200

const PACE_STEPS = [5, 10, 15, 30, 60, 120, 300]

const perKm = (pace: number) => written('threshold_pace', pace)

/** The best pace held for each length of time on outdoor runs (spec 4.3 and 8.3). */
export function PaceCurveSection() {
  const words = useWords(paceCurveWords)
  const { nothingYet } = useWords(volumeWords)
  const headingId = useId()
  const curve = usePaceCurve()

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        {words.heading}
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
        <p className={styles.empty}>{nothingYet}</p>
      ) : curve.data.curves.every((one) => one.flat.length === 0) ? (
        <>
          <p className={styles.empty}>{words.noneYet}</p>
          {curve.data.waiting > 0 && (
            <p className={styles.note}>
              {words.waitingForFirst(curve.data.waiting)}
            </p>
          )}
        </>
      ) : (
        <Curves curve={curve.data} today={curve.data.today} />
      )}
    </section>
  )
}

function Curves({ curve, today }: { curve: PaceCurve; today: string }) {
  const words = useWords(paceCurveWords)
  const [form, setForm] = useState<Form>('flat')

  return (
    <>
      <div className={styles.controls}>
        <Choice
          label={words.pace}
          value={form}
          onChange={setForm}
          options={[
            { value: 'flat', label: words.hillCorrected },
            { value: 'recorded', label: words.asRecorded },
          ]}
        />
      </div>
      <Periods curve={curve} form={form} today={today} />
      {curve.critical_speed !== null && (
        <Reading reading={curve.critical_speed} waiting={curve.waiting} />
      )}
    </>
  )
}

/** The duration shown, the chart of every duration, and the same as a table. */
function Periods({
  curve,
  form,
  today,
}: {
  curve: PaceCurve
  form: Form
  today: string
}) {
  const words = useWords(paceCurveWords)
  const fitWords = useWords(fittedCurveWords)
  const { showTable, hideTable } = useWords(weeksWords)
  const [tableOpen, setTableOpen] = useState(false)
  const tableId = useId()

  // Every duration some period reaches, shortest first.
  const seconds = [
    ...new Set(
      curve.curves.flatMap((one) => one[form].map((point) => point.seconds)),
    ),
  ].sort((a, b) => a - b)
  const periods = WINDOWS.map(({ window, color }) => {
    const found = curve.curves.find((each) => each.window === window)
    const points = new Map(
      found?.[form].map((point) => [point.seconds, point] as const),
    )
    return {
      window,
      color,
      name: words[window],
      runs: found?.runs ?? 0,
      // In step with `seconds`; null where the period has no run that long.
      points: seconds.map((each) => points.get(each) ?? null),
    }
  })
  // Fitted to the hill-corrected efforts, so it is drawn over no other.
  const fit = form === 'flat' ? (curve.critical_speed?.fit ?? null) : null
  const fitted = fit && fittedAt(seconds, fit.fitted, (point) => point.pace)

  const home = seconds.indexOf(HOME_SECONDS)
  const { shown, choose } = useShown(
    seconds.length,
    home === -1 ? seconds.length - 1 : home,
  )
  const [last, before, all] = periods
  const fitHere = fitted?.[shown] ?? null

  const paceOf = (point: PacePoint | null) =>
    point ? perKm(point.pace) : words.noRun
  const fitOf = (pace: number | null) =>
    pace === null ? fitWords.outside : perKm(pace)

  return (
    <>
      <p className={styles.lede}>
        {form === 'flat' ? words.ledeHillCorrected : words.ledeAsRecorded}
      </p>

      <div className={styles.readout}>
        <table role="table" className={`${styles.sides} ${styles.stacked}`}>
          <caption>{words.durationShown(seconds[shown]!)}</caption>
          <thead role="rowgroup">
            <tr role="row">
              <th role="columnheader" scope="col" />
              <th role="columnheader" scope="col">
                {words.bestPace}
              </th>
              <th role="columnheader" scope="col">
                {words.setOn}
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
                  <td role="cell">{paceOf(point)}</td>
                  <td role="cell">{point ? formatDay(point.day) : ''}</td>
                </tr>
              )
            })}
            {fitted && (
              <FittedRow value={fitHere === null ? null : perKm(fitHere)} />
            )}
          </tbody>
        </table>
      </div>

      <LineChart
        label={words.durationShownInChart}
        axis={{ kind: 'durations', seconds }}
        series={[
          // The fit first, then the reference, so the two periods lie on top.
          ...(fitted ? [fittedSeries(fitWords.fitted, fitted)] : []),
          ...periods.toReversed().map((period) => ({
            name: period.name,
            color: period.color,
            values: period.points.map((point) => point?.pace ?? null),
          })),
        ]}
        fromZero={false}
        upsideDown
        formatTick={formatPace}
        tickSteps={PACE_STEPS}
        shown={shown}
        onChoose={choose}
        describe={(index) =>
          [
            formatDuration(seconds[index]!),
            ...periods.map(
              ({ name, points }) => `${name}: ${paceOf(points[index] ?? null)}`,
            ),
            ...(fitted
              ? [`${fitWords.fitted}: ${fitOf(fitted[index] ?? null)}`]
              : []),
          ].join('. ')
        }
      />

      {fitted && <p className={styles.note}>{fitWords.drawnAs}</p>}
      <p className={styles.note}>
        {words.runs(today, last!.runs, before!.runs, all!.runs)}
      </p>

      <button
        type="button"
        className={styles.quiet}
        aria-expanded={tableOpen}
        aria-controls={tableId}
        onClick={() => setTableOpen(!tableOpen)}
      >
        {tableOpen ? hideTable : showTable}
      </button>
      <div id={tableId} className={styles.tableFrame}>
        {tableOpen && (
          <table className={styles.table}>
            <caption>{words.caption}</caption>
            <thead>
              <tr>
                <th scope="col">{words.duration}</th>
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
                      {paceOf(period.points[index] ?? null)}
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

/** The critical speed of the last 90 days, or the server's sentence of why there is none. */
function Reading({
  reading: { fit, why },
  waiting,
}: {
  reading: CriticalSpeedReading
  waiting: number
}) {
  const words = useWords(paceCurveWords)
  const { waitingForOne, waitingToChange } = useWords(runsShowWords)
  return (
    <div className={styles.reading}>
      {fit !== null ? (
        <p>
          {words.reading(
            fit.efforts[0]!.seconds,
            fit.efforts.at(-1)!.seconds,
            perKm(fit.pace),
            fit.d_prime_metres,
          )}
        </p>
      ) : (
        why !== null && <p>{why}.</p>
      )}
      {waiting > 0 && (
        <p className={styles.soft}>
          {(fit === null ? waitingForOne : waitingToChange)(waiting)}
        </p>
      )}
      <p className={styles.soft}>{words.notAThreshold}</p>
    </div>
  )
}
