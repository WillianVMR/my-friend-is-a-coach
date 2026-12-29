import { keepPreviousData } from '@tanstack/react-query'
import { useId, useState } from 'react'
import {
  useWellness,
  type BandedSignalDay,
  type WellnessDay,
  type WellnessTrend,
} from '../../api/stats'
import { LineChart, type ChartSeries } from '../../charts/LineChart'
import { useShown } from '../../charts/useShown'
import { Choice } from '../../components/Choice'
import { Figures, type Figure } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  formatDay,
  formatDuration,
  formatHours,
  formatUpToOneDecimal,
} from '../../format'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { recoveryWords } from './recoveryWords'
import styles from './statistics.module.css'
import { volumeWords } from './volumeWords'
import { weeksWords } from './weeksWords'

type Signal = keyof WellnessTrend['flagged']

/** How many days are asked for. */
type Period = '90' | '180' | '365'

/** What the chart draws in: a night, the average, and the line under it. */
const NIGHT = 'var(--series-reference)'
const AVERAGE = 'var(--series-1)'
const UNDER = 'var(--series-1-before)'
const RANGE = 'var(--ink)'

/** Shown where the server gives no line. */
const NO_LINE = '–'

const HOURS = [1800, 3600, 7200]

/** HRV, resting heart rate and sleep over time, with readiness's own lines (spec 4.3 and 8.7). */
export function RecoverySection() {
  const words = useWords(recoveryWords)
  const { nothingYet } = useWords(volumeWords)
  const headingId = useId()
  const [period, setPeriod] = useState<Period>('90')
  // While another period is on its way, the days on screen stay.
  const wellness = useWellness(Number(period), {
    placeholderData: keepPreviousData,
  })

  return (
    <section
      aria-labelledby={headingId}
      aria-busy={wellness.isPlaceholderData}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading}>
        {words.heading}
      </h2>
      {wellness.isPending ? (
        <Pending />
      ) : wellness.isError ? (
        <Problem
          error={wellness.error}
          retrying={wellness.isFetching}
          onRetry={() => void wellness.refetch()}
        />
      ) : wellness.data.days.length === 0 ? (
        <p className={styles.empty}>{nothingYet}</p>
      ) : (
        <Nights
          wellness={wellness.data}
          period={period}
          onPeriod={setPeriod}
          waiting={wellness.isPlaceholderData}
        />
      )}
    </section>
  )
}

function Nights({
  wellness,
  period,
  onPeriod,
  waiting,
}: {
  wellness: WellnessTrend
  period: Period
  onPeriod: (period: Period) => void
  waiting: boolean
}) {
  const words = useWords(recoveryWords)
  const shared = useWords(weeksWords)
  const [signal, setSignal] = useState<Signal>('hrv')

  const { days } = wellness
  // The newest night recorded: today's may not be in yet.
  const newest = days.findLastIndex((day) => recorded(day, signal) !== null)
  const shownNight = useShown(days.length, newest)

  return (
    <div className={waiting ? styles.waiting : undefined}>
      <div className={styles.controls}>
        <Choice
          label={words.signal}
          value={signal}
          onChange={setSignal}
          options={[
            { value: 'hrv', label: words.hrv },
            { value: 'resting_hr', label: words.restingHr },
            { value: 'sleep', label: words.sleep },
          ]}
        />
        <Choice
          label={shared.period}
          value={period}
          onChange={(value) => {
            onPeriod(value)
            shownNight.goHome()
          }}
          options={[
            { value: '90', label: words.months(3) },
            { value: '180', label: words.months(6) },
            { value: '365', label: shared.years(1) },
          ]}
        />
      </div>
      {newest === -1 ? (
        <p className={styles.empty}>{words.noneInPeriod}</p>
      ) : (
        <SignalLines
          wellness={wellness}
          signal={signal}
          shownNight={shownNight}
        />
      )}
    </div>
  )
}

/** The night shown in words, the chart of every night, and the same as a table. */
function SignalLines({
  wellness,
  signal,
  shownNight: { shown, canGoBack, choose, goHome },
}: {
  wellness: WellnessTrend
  signal: Signal
  shownNight: ReturnType<typeof useShown>
}) {
  const words = useWords(recoveryWords)
  const shared = useWords(weeksWords)
  const [tableOpen, setTableOpen] = useState(false)
  const tableId = useId()

  const { days, rules } = wellness
  const day = days[shown]!
  const note = noteOf(wellness, day, signal)

  return (
    <>
      <div className={styles.readout}>
        <div className={styles.night}>
          <Figures
            label={words.nightShown}
            figures={[
              { name: words.day, value: formatDay(day.day) },
              ...figuresOf(wellness, day, signal),
            ]}
          />
          {note !== null && <p>{note}</p>}
          {day.after_altitude && <p>{wellness.after_altitude}</p>}
        </div>
        {canGoBack && (
          <button type="button" className={styles.quiet} onClick={goHome}>
            {words.backToNewest}
          </button>
        )}
      </div>

      <LineChart
        label={words.nightShownInChart}
        axis={{ kind: 'days', days: days.map((one) => one.day) }}
        {...drawingOf(wellness, signal)}
        fromZero={false}
        shown={shown}
        onChoose={choose}
        describe={(index) => inWords(wellness, days[index]!, signal)}
      />

      <p className={styles.note}>
        {signal === 'sleep'
          ? words.sleepLines(
              rules.sleep_baseline_days,
              rules.sleep_shortfall_minutes,
            )
          : words.rangeLines(rules.recent_days, rules.baseline_days)}
      </p>
      <p className={styles.note}>{wellness.label}</p>

      <button
        type="button"
        className={styles.quiet}
        aria-expanded={tableOpen}
        aria-controls={tableId}
        onClick={() => setTableOpen(!tableOpen)}
      >
        {tableOpen ? shared.hideTable : shared.showTable}
      </button>
      <div id={tableId} className={styles.tableFrame}>
        {tableOpen && <NightTable wellness={wellness} signal={signal} />}
      </div>
    </>
  )
}

/** What was recorded of a signal that night. */
const recorded = (day: WellnessDay, signal: Signal): number | null =>
  signal === 'sleep' ? day.sleep.seconds : day[signal].value

const rangeOf = ({ low, high }: BandedSignalDay) =>
  low === null || high === null ? null : { low, high }

function nameOf(signal: Signal): string {
  const words = wordsNow(recoveryWords)
  return { hrv: words.hrv, resting_hr: words.restingHr, sleep: words.sleep }[
    signal
  ]
}

/** The numbers of a night, already written: what was recorded and the lines of that day. */
function figuresOf(
  { rules }: WellnessTrend,
  day: WellnessDay,
  signal: Signal,
): Figure[] {
  const words = wordsNow(recoveryWords)
  const night = { name: nameOf(signal), color: NIGHT, mark: 'dot' } as const
  if (signal === 'sleep') {
    const { seconds, usual, short_under } = day.sleep
    const line = (value: number | null) =>
      value === null ? NO_LINE : formatHours(value)
    return [
      {
        ...night,
        value: seconds === null ? words.notRecorded : formatHours(seconds),
      },
      {
        name: words.average(rules.sleep_baseline_days),
        value: line(usual),
        color: AVERAGE,
      },
      { name: words.shortUnder, value: line(short_under), color: UNDER },
    ]
  }
  const { value, recent } = day[signal]
  const range = rangeOf(day[signal])
  const unit = signal === 'hrv' ? 'ms' : 'bpm'
  const one = formatUpToOneDecimal
  return [
    {
      ...night,
      value: value === null ? words.notRecorded : `${one(value)} ${unit}`,
    },
    {
      name: words.average(rules.recent_days),
      value: recent === null ? NO_LINE : `${one(recent)} ${unit}`,
      color: AVERAGE,
    },
    {
      name: words.usualRange,
      value:
        range === null
          ? NO_LINE
          : `${one(range.low)}–${one(range.high)} ${unit}`,
      color: RANGE,
      mark: 'range',
    },
  ]
}

/**
 * What the server says of a day it flags, or of each line a day lacks, the
 * usual range or average before the recent one. The state alone says neither
 * of a night that was not recorded.
 */
function noteOf(
  { flagged, not_enough }: WellnessTrend,
  day: WellnessDay,
  signal: Signal,
): string | null {
  if (day[signal].state === 'flagged') return flagged[signal]
  const noBaseline =
    signal === 'sleep'
      ? day.sleep.usual === null
      : rangeOf(day[signal]) === null
  const noRecent = signal !== 'sleep' && day[signal].recent === null
  const said = [
    ...(noBaseline ? [not_enough.baseline] : []),
    ...(noRecent ? [not_enough.recent] : []),
  ]
  return said.length === 0 ? null : said.join(' ')
}

/** What the chart draws of a signal: the nights as dots, and the server's lines. */
function drawingOf(
  { days, rules }: WellnessTrend,
  signal: Signal,
): {
  series: ChartSeries[]
  range?: ({ low: number; high: number } | null)[]
  formatTick: (value: number) => string
  tickSteps?: number[]
} {
  const words = wordsNow(recoveryWords)
  const nights: ChartSeries = {
    name: nameOf(signal),
    color: NIGHT,
    values: days.map((day) => recorded(day, signal)),
    dotsAlone: true,
  }
  if (signal === 'sleep') {
    return {
      series: [
        nights,
        {
          name: words.shortUnder,
          color: UNDER,
          values: days.map((day) => day.sleep.short_under),
        },
        {
          name: words.average(rules.sleep_baseline_days),
          color: AVERAGE,
          values: days.map((day) => day.sleep.usual),
        },
      ],
      formatTick: formatDuration,
      tickSteps: HOURS,
    }
  }
  return {
    series: [
      nights,
      {
        name: words.average(rules.recent_days),
        color: AVERAGE,
        values: days.map((day) => day[signal].recent),
      },
    ],
    range: days.map((day) => rangeOf(day[signal])),
    formatTick: formatUpToOneDecimal,
  }
}

/** One night, read out by a screen reader. */
function inWords(
  wellness: WellnessTrend,
  day: WellnessDay,
  signal: Signal,
): string {
  const numbers = figuresOf(wellness, day, signal)
    .filter(({ value }) => value !== NO_LINE)
    .map(({ name, value }) => `${name}: ${value}`)
  const note = noteOf(wellness, day, signal)
  return [
    formatDay(day.day),
    ...numbers,
    ...(note === null ? [] : [note]),
    ...(day.after_altitude ? [wellness.after_altitude] : []),
  ].join('. ')
}

/** The nights of the chart as a table, newest first. */
function NightTable({
  wellness,
  signal,
}: {
  wellness: WellnessTrend
  signal: Signal
}) {
  const words = useWords(recoveryWords)
  const { days } = wellness
  const names = figuresOf(wellness, days[0]!, signal).map(({ name }) => name)
  return (
    <table className={styles.table}>
      <caption>{words.caption(nameOf(signal))}</caption>
      <thead>
        <tr>
          <th scope="col">{words.day}</th>
          {names.map((name) => (
            <th key={name} scope="col">
              {name}
            </th>
          ))}
          <th scope="col" className={styles.name}>
            {words.notes}
          </th>
        </tr>
      </thead>
      <tbody>
        {days.toReversed().map((day) => (
          <tr key={day.day}>
            <th scope="row">{formatDay(day.day)}</th>
            {figuresOf(wellness, day, signal).map(({ name, value }) => (
              <td key={name}>{value}</td>
            ))}
            <td className={`${styles.name} ${styles.notes}`}>
              {[
                noteOf(wellness, day, signal),
                day.after_altitude ? wellness.after_altitude : null,
              ]
                .filter((note) => note !== null)
                .join(' ')}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
