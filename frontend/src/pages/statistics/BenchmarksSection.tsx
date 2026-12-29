import { useId, useState } from 'react'
import { Link } from 'react-router'
import {
  useBenchmarkPoints,
  type BenchmarkPoint,
  type BenchmarkPoints,
  type BenchmarkSeriesPoints,
} from '../../api/stats'
import { LineChart } from '../../charts/LineChart'
import { useShown } from '../../charts/useShown'
import { Figures, type Figure } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  formatDay,
  formatDegrees,
  formatHeartRate,
  formatPercent,
  formatPercentToTenth,
  formatWatts,
  formatWhole,
} from '../../format'
import { frameWords } from '../../layout/frameWords'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { checkInWords } from '../calendar/checkInWords'
import own from './benchmarks.module.css'
import { benchmarksSectionWords } from './benchmarksSectionWords'
import { heatAltitudeWords } from './heatAltitudeWords'
import { BENCHMARK_SERIES } from '../settings/sections'
import styles from './statistics.module.css'
import { weeksWords } from './weeksWords'

/** Shown for a number the server does not give. */
const NONE = '–'

const HEART_RATE = 'var(--series-1)'
const DECOUPLING = 'var(--series-2)'

/** Whole beats and half percents, however little the values change. */
const BEAT_STEPS = [1, 2, 5, 10, 20]
const PERCENT_STEPS = [0.5, 1, 2, 5, 10]

/** Where both plots start, in pixels, so that a ride stands in one place on the two. */
const LEFT = 54

const toSeries = (text: string) => (
  <Link to={`/settings#${BENCHMARK_SERIES}`}>{text}</Link>
)

/**
 * The benchmark rides done, series by series (spec 4.3): the heart rate and
 * the decoupling of the same steady hour at the same watts, over months.
 *
 * Which ride is on a series' line, and why one is not, are the server's. This
 * section draws and compares nothing, and says of no number that it is good.
 */
export function BenchmarksSection() {
  const words = useWords(benchmarksSectionWords)
  const headingId = useId()
  const asked = useBenchmarkPoints()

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
      ) : (
        <Benchmarks benchmarks={asked.data} />
      )}
    </section>
  )
}

function Benchmarks({ benchmarks }: { benchmarks: BenchmarkPoints }) {
  const words = useWords(benchmarksSectionWords)
  const { settings } = useWords(frameWords)
  const selectId = useId()
  const { series, no_series: ofNoSeries } = benchmarks
  // The newest until another is chosen; a series that is gone gives way to it.
  const [chosen, setChosen] = useState<string | null>(null)
  const drawn = series.find((one) => one.id === chosen) ?? series[0]

  if (drawn === undefined) {
    return (
      <>
        <p className={styles.empty}>{words.noSeries(settings, toSeries)}</p>
        <OfNoSeries points={ofNoSeries} />
      </>
    )
  }
  return (
    <>
      <div className={own.series}>
        {series.length === 1 ? (
          <Figures
            label={words.series}
            figures={[{ name: words.series, value: nameOf(drawn) }]}
          />
        ) : (
          <>
            <label htmlFor={selectId}>{words.series}</label>
            <select
              id={selectId}
              value={drawn.id}
              onChange={(event) => setChosen(event.target.value)}
            >
              {series.map((one) => (
                <option key={one.id} value={one.id}>
                  {shortNameOf(one)}
                </option>
              ))}
            </select>
          </>
        )}
      </div>
      <Series
        // Another series starts again from its newest ride.
        key={drawn.id}
        series={drawn}
        ofNoSeries={ofNoSeries}
        heldWithin={benchmarks.held_within_percent}
      />
    </>
  )
}

function Series({
  series,
  ofNoSeries,
  heldWithin,
}: {
  series: BenchmarkSeriesPoints
  ofNoSeries: BenchmarkPoint[]
  heldWithin: number
}) {
  const words = useWords(benchmarksSectionWords)
  const { showTable, hideTable } = useWords(weeksWords)
  const [tableOpen, setTableOpen] = useState(false)
  const tableId = useId()
  const { points } = series
  const onTheLine = points.filter((point) => point.on_the_line)

  if (points.length === 0) {
    return (
      <>
        <p className={styles.empty}>{words.noRide}</p>
        <OfNoSeries points={ofNoSeries} />
      </>
    )
  }
  const tables = (
    <>
      <Rides points={points} caption={words.caption(nameOf(series))} />
      <OfNoSeries points={ofNoSeries} />
    </>
  )
  if (onTheLine.length === 0) {
    return (
      <>
        <p className={styles.empty}>{words.noneOnTheLine}</p>
        <p className={styles.note}>
          {words.heldWithin(formatPercent(heldWithin))}
        </p>
        {tables}
      </>
    )
  }
  return (
    <>
      <p className={styles.lede}>{words.lede}</p>
      <Charts points={onTheLine} />
      <p className={styles.note}>{words.decouplingIs}</p>
      <p className={styles.note}>{words.effortMatters}</p>
      <p className={styles.note}>
        {words.heldWithin(formatPercent(heldWithin))}
      </p>
      {(onTheLine.length < points.length || ofNoSeries.length > 0) && (
        <p className={styles.note}>{words.someLeftOff}</p>
      )}

      <button
        type="button"
        className={styles.quiet}
        aria-expanded={tableOpen}
        aria-controls={tableId}
        onClick={() => setTableOpen(!tableOpen)}
      >
        {tableOpen ? hideTable : showTable}
      </button>
      <div id={tableId}>{tableOpen && tables}</div>
    </>
  )
}

/** The two charts of a series' line. They show the same ride, whichever one chose it. */
function Charts({ points }: { points: BenchmarkPoint[] }) {
  const words = useWords(benchmarksSectionWords)
  const { effort } = useWords(checkInWords)
  const { temperature } = useWords(heatAltitudeWords)
  const ride = useShown(points.length)

  return (
    <>
      <RideChart
        points={points}
        ride={ride}
        heading={words.heartRateChart}
        label={words.shownInHeartRateChart}
        name={words.heartRate}
        color={HEART_RATE}
        valueOf={(point) => point.steady_heart_rate_bpm}
        write={formatHeartRate}
        besideIt={(point) => [
          {
            name: words.powerHeld,
            value: writtenOr(point.held_w, formatWatts),
          },
          {
            name: temperature,
            value: writtenOr(point.temperature_c, formatDegrees),
          },
          { name: effort, value: writtenOr(point.effort_given, formatWhole) },
        ]}
        formatTick={formatWhole}
        tickSteps={BEAT_STEPS}
      />
      <RideChart
        points={points}
        ride={ride}
        heading={words.decouplingChart}
        label={words.shownInDecouplingChart}
        name={words.decoupling}
        color={DECOUPLING}
        valueOf={(point) => point.steady_decoupling_percent}
        write={formatPercentToTenth}
        formatTick={formatPercentToTenth}
        tickSteps={PERCENT_STEPS}
      />
    </>
  )
}

/** One number of the rides on the line: the ride shown in words, then every one. */
function RideChart({
  points,
  ride: { shown, canGoBack, choose, goHome },
  heading,
  label,
  name,
  color,
  valueOf,
  write,
  besideIt = () => [],
  formatTick,
  tickSteps,
}: {
  points: BenchmarkPoint[]
  ride: ReturnType<typeof useShown>
  heading: string
  /** What the chart's slider is called. */
  label: string
  /** The number drawn, its line's color and how it is written. */
  name: string
  color: string
  valueOf: (point: BenchmarkPoint) => number | null
  write: (value: number) => string
  /** Further figures of a ride, said beside the number and not drawn. */
  besideIt?: (point: BenchmarkPoint) => Figure[]
  formatTick: (value: number) => string
  tickSteps: number[]
}) {
  const { backToNewest } = useWords(benchmarksSectionWords)
  const { day } = useWords(heatAltitudeWords)
  const figuresOf = (point: BenchmarkPoint): Figure[] => [
    { name, value: writtenOr(valueOf(point), write), color },
    ...besideIt(point),
  ]
  const point = points[shown]!

  return (
    <div className={own.chart}>
      <h3 className={styles.subheading}>{heading}</h3>
      <div className={styles.readout}>
        <Figures
          label={heading}
          figures={[
            { name: day, value: formatDay(point.ridden_on) },
            ...figuresOf(point),
          ]}
        />
        {canGoBack && (
          <button type="button" className={styles.quiet} onClick={goHome}>
            {backToNewest}
          </button>
        )}
      </div>
      <LineChart
        label={label}
        axis={{ kind: 'days', days: points.map((one) => one.ridden_on) }}
        series={[{ name, color, values: points.map(valueOf) }]}
        shown={shown}
        onChoose={choose}
        describe={(index) => {
          const one = points[index]!
          return [
            formatDay(one.ridden_on),
            ...figuresOf(one)
              .filter((figure) => figure.value !== NONE)
              .map((figure) => `${figure.name}: ${figure.value}`),
          ].join('. ')
        }}
        dots
        fromZero={false}
        left={LEFT}
        formatTick={formatTick}
        tickSteps={tickSteps}
      />
    </div>
  )
}

/** The rides of no series, under a line of their own, when there is any. */
function OfNoSeries({ points }: { points: BenchmarkPoint[] }) {
  const { ofNoSeries } = useWords(benchmarksSectionWords)
  if (points.length === 0) return null
  return (
    <div className={own.apart}>
      <Rides points={points} caption={ofNoSeries} />
    </div>
  )
}

/** Benchmark rides as a table, newest first. On a phone each is a block of its own. */
function Rides({
  points,
  caption,
}: {
  points: BenchmarkPoint[]
  caption: string
}) {
  const words = useWords(benchmarksSectionWords)
  const { effort } = useWords(checkInWords)
  const { day, temperature } = useWords(heatAltitudeWords)
  const numbersOf = (point: BenchmarkPoint): Figure[] => [
    {
      name: words.heartRate,
      value: writtenOr(point.steady_heart_rate_bpm, formatHeartRate),
    },
    {
      name: words.decoupling,
      value: writtenOr(point.steady_decoupling_percent, formatPercentToTenth),
    },
    { name: words.powerHeld, value: writtenOr(point.held_w, formatWatts) },
    { name: temperature, value: writtenOr(point.temperature_c, formatDegrees) },
    { name: effort, value: writtenOr(point.effort_given, formatWhole) },
  ]

  return (
    <div className={styles.tableFrame}>
      <table
        role="table"
        className={`${styles.table} ${styles.log} ${own.rides}`}
      >
        <caption>{caption}</caption>
        <thead role="rowgroup">
          <tr role="row">
            {[
              day,
              words.heartRate,
              words.decoupling,
              words.powerHeld,
              temperature,
              effort,
            ].map((name) => (
              <th key={name} role="columnheader" scope="col">
                {name}
              </th>
            ))}
            <th role="columnheader" scope="col" className={styles.name}>
              {words.leftOff}
            </th>
          </tr>
        </thead>
        <tbody role="rowgroup">
          {points.toReversed().map((point) => (
            <tr key={point.session_id} role="row">
              <th role="rowheader" scope="row">
                <Link to={`/calendar/activity/${point.activity_id}`}>
                  {formatDay(point.ridden_on)}
                </Link>
              </th>
              {numbersOf(point).map(({ name, value }) => (
                <td key={name} role="cell" data-name={name}>
                  {value}
                </td>
              ))}
              <td role="cell" className={styles.name}>
                {point.left_off}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** A series in one line: its watts, then its days. */
function nameOf({ steady_w, started_on, ended_on }: BenchmarkSeriesPoints) {
  const words = wordsNow(benchmarksSectionWords)
  const steady = formatWatts(steady_w)
  return ended_on === null
    ? words.open(steady, started_on)
    : words.ended(steady, started_on, ended_on)
}

/** A series in the list: an ended one by its last day alone, so that a phone shows it whole. */
function shortNameOf(series: BenchmarkSeriesPoints) {
  return series.ended_on === null
    ? nameOf(series)
    : wordsNow(benchmarksSectionWords).until(
        formatWatts(series.steady_w),
        series.ended_on,
      )
}

const writtenOr = (value: number | null, write: (value: number) => string) =>
  value === null ? NONE : write(value)
