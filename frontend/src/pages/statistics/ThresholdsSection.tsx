import { useId, useState } from 'react'
import { Link } from 'react-router'
import {
  useThresholds,
  type ThresholdOf,
  type ThresholdValue,
} from '../../api/thresholds'
import { LineChart } from '../../charts/LineChart'
import { useShown } from '../../charts/useShown'
import { Choice } from '../../components/Choice'
import { Figures } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatDay, formatDayOfInstant } from '../../format'
import { frameWords } from '../../layout/frameWords'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { thresholdsSectionWords } from '../settings/thresholdsSectionWords'
import {
  isPace,
  thresholdKey,
  thresholdNameWords,
  thresholdSourceWords,
  written,
} from '../settings/thresholdWords'
import { recoveryWords } from './recoveryWords'
import styles from './statistics.module.css'
import {
  thresholdSourceAloneWords,
  thresholdsOverTimeWords,
} from './thresholdsOverTimeWords'
import { weeksWords } from './weeksWords'

/** The color of a threshold's line, whichever threshold it is: one at a time is drawn. */
const COLOR = 'var(--series-1)'

/** How a threshold is told apart from the others, in the choice of one. */
const keyOf = (one: ThresholdOf) => `${one.sport} ${one.kind}`

/** A threshold's name on its own, as Settings heads it under its sport: Bike FTP. */
const nameOf = (one: ThresholdOf) =>
  wordsNow(thresholdNameWords)[thresholdKey(one)]

/** Where a value came from, as a value on its own: From Intervals.icu. */
const sourceOf = (value: ThresholdValue) =>
  wordsNow(thresholdSourceAloneWords)[value.source]

const toThresholds = (text: string) => (
  <Link to="/settings#thresholds">{text}</Link>
)

/**
 * The thresholds over time (spec 4.3): each value the athlete confirmed for
 * one threshold, from the first to today, one threshold at a time, so that
 * watts, heart rates and paces never share an axis (decided by the athlete
 * on 2026-12-07, step 5 of stage 3). Every value is the server's; this
 * section only orders and draws them.
 */
export function ThresholdsSection() {
  const words = useWords(thresholdsOverTimeWords)
  const { settings } = useWords(frameWords)
  const headingId = useId()
  const asked = useThresholds()

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        {words.heading}
      </h2>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : asked.data.today === null ? (
        <p className={styles.empty}>
          {words.importFirst(settings, toThresholds)}
        </p>
      ) : asked.data.thresholds.every((one) => one.in_force === null) ? (
        <p className={styles.empty}>
          {words.noneConfirmed(settings, toThresholds)}
        </p>
      ) : (
        <Offered
          thresholds={asked.data.thresholds.filter(
            (one) => one.in_force !== null,
          )}
          today={asked.data.today}
        />
      )}
    </section>
  )
}

function Offered({
  thresholds,
  today,
}: {
  /** Those with a value, in the route's order: never empty. */
  thresholds: ThresholdOf[]
  today: string
}) {
  const words = useWords(thresholdsOverTimeWords)
  // The bike's FTP when it has a value, otherwise the first offered.
  const home =
    thresholds.find((one) => one.sport === 'bike' && one.kind === 'ftp') ??
    thresholds[0]!
  const [chosen, setChosen] = useState(keyOf(home))
  const threshold =
    thresholds.find((one) => keyOf(one) === chosen) ?? thresholds[0]!

  return (
    <>
      <p className={styles.lede}>{words.lede}</p>
      <div className={styles.controls}>
        <Choice
          label={words.threshold}
          value={keyOf(threshold)}
          onChange={setChosen}
          options={thresholds.map((one) => ({
            value: keyOf(one),
            label: nameOf(one),
          }))}
        />
      </div>
      <History
        // Another threshold starts again from today.
        key={keyOf(threshold)}
        threshold={threshold}
        inForce={threshold.in_force!}
        today={today}
      />
    </>
  )
}

/** A point of the chart: a value on its first day, or the value in force today. */
interface Point {
  day: string
  value: ThresholdValue
  /** The last point, on today, of a value that started before it. */
  today: boolean
}

function History({
  threshold,
  inForce,
  today,
}: {
  threshold: ThresholdOf
  inForce: ThresholdValue
  today: string
}) {
  const words = useWords(thresholdsOverTimeWords)
  const { holdsFrom } = useWords(thresholdsSectionWords)
  const { day: dayLabel } = useWords(recoveryWords)
  const { showTable, hideTable } = useWords(weeksWords)
  const [tableOpen, setTableOpen] = useState(false)
  const tableId = useId()
  const { kind } = threshold
  const name = nameOf(threshold)
  const pace = isPace(kind)

  // Every value the server lists, oldest first, each on its first day, and
  // the value in force once more on today unless it starts today.
  const values = [...threshold.earlier.toReversed(), inForce]
  const points: Point[] = values.map((value) => ({
    day: value.valid_from,
    value,
    today: false,
  }))
  if (inForce.valid_from !== today) {
    points.push({ day: today, value: inForce, today: true })
  }

  const { shown, canGoBack, choose, goHome } = useShown(points.length)
  const point = points[shown]!

  return (
    <>
      <div className={styles.readout}>
        <Figures
          label={words.valueShown}
          figures={[
            {
              name: dayLabel,
              value: point.today
                ? words.dayToday(formatDay(point.day))
                : formatDay(point.day),
            },
            { name, value: written(kind, point.value.value), color: COLOR },
            { name: holdsFrom, value: formatDay(point.value.valid_from) },
            { name: words.source, value: sourceOf(point.value) },
          ]}
        />
        {canGoBack && (
          <button type="button" className={styles.quiet} onClick={goHome}>
            {words.backToToday}
          </button>
        )}
      </div>

      <LineChart
        label={words.valueShownInChart}
        axis={{ kind: 'days', days: points.map((one) => one.day) }}
        series={[
          {
            name,
            color: COLOR,
            values: points.map((one) => one.value.value),
          },
        ]}
        shown={shown}
        onChoose={choose}
        describe={(index) => inWords(points[index]!, kind)}
        steps
        // A mark at every confirmed value; the point on today only carries
        // the value in force to today and is not one.
        dots={(index) => !points[index]!.today}
        fromZero={false}
        // A pace is faster the lower it is: faster is higher, as a higher FTP is.
        upsideDown={pace}
        formatTick={pace ? (value) => written(kind, value) : undefined}
      />

      {pace && <p className={styles.note}>{words.fasterIsHigher}</p>}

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
            <caption>{words.caption(name)}</caption>
            <thead>
              <tr>
                <th scope="col">{holdsFrom}</th>
                <th scope="col">{words.value}</th>
                <th scope="col">{words.source}</th>
                <th scope="col">{words.confirmedOn}</th>
              </tr>
            </thead>
            <tbody>
              {/* Newest first, as the server lists them and as the other tables go. */}
              {values.toReversed().map((value) => (
                <tr key={`${value.valid_from} ${value.confirmed_at}`}>
                  <th scope="row">{formatDay(value.valid_from)}</th>
                  <td>{written(kind, value.value)}</td>
                  <td>{sourceOf(value)}</td>
                  <td>{formatDayOfInstant(value.confirmed_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  )
}

function inWords(point: Point, kind: ThresholdOf['kind']): string {
  const { value } = point
  const words = wordsNow(thresholdsOverTimeWords)
  const day = formatDay(point.day)
  const said = written(kind, value.value)
  const source = wordsNow(thresholdSourceWords)[value.source]
  return point.today
    ? words.spokenToday(day, said, source, formatDay(value.valid_from))
    : words.spoken(day, said, source)
}
