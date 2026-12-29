import { keepPreviousData } from '@tanstack/react-query'
import { ticks } from 'd3-array'
import { useId, useState } from 'react'
import {
  useVolume,
  type Volume,
  type VolumeSport,
  type VolumeWeek,
} from '../../api/stats'
import { BarChart } from '../../charts/BarChart'
import { useShown } from '../../charts/useShown'
import { Choice } from '../../components/Choice'
import { Figures, type Figure } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatDay, formatHours, formatNumber, formatWhole } from '../../format'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { summaryWords } from '../calendar/summaryWords'
import { markedLine } from './marked'
import styles from './statistics.module.css'
import { volumeWords } from './volumeWords'
import { weeksWords } from './weeksWords'

/** The sports in the order they are stacked, from the baseline up. */
const STACK: { sport: VolumeSport; color: string }[] = [
  { sport: 'swim', color: 'var(--series-3)' },
  { sport: 'bike', color: 'var(--series-1)' },
  { sport: 'run', color: 'var(--series-2)' },
  { sport: 'strength', color: 'var(--series-strength)' },
  { sport: 'other', color: 'var(--series-reference)' },
]

/** How many weeks are asked for. */
type Period = '12' | '26' | '52'
/** What is shown of a week. */
type Measure = 'hours' | 'load'
/** What a bar stands for: a week, or the average of four. */
type Bars = 'week' | 'fourWeeks'

/** Shown in the table for a week no plan generated. */
const NOT_PLANNED = '–'

const HOUR = 3600

/** What a measure reads of an amount, and how it is written. */
const MEASURES = {
  hours: {
    of: (amount: Amount) => amount.seconds,
    write: formatHours,
    tick: (seconds: number) => `${seconds / HOUR} h`,
    // Whole hours only, however short the axis is.
    tickValues: (end: number) =>
      ticks(0, end / HOUR, 5)
        .filter(Number.isInteger)
        .map((hours) => hours * HOUR),
  },
  load: {
    of: (amount: Amount) => amount.load,
    write: formatNumber,
    // The decimal of a load says nothing on an axis.
    tick: formatWhole,
    tickValues: undefined,
  },
} as const

interface Amount {
  seconds: number
  load: number
}

/** The hours and the load of each week, by sport, beside what was planned (spec 4.3). */
export function VolumeSection() {
  const words = useWords(volumeWords)
  const headingId = useId()
  const [period, setPeriod] = useState<Period>('12')
  // While another period is on its way, the weeks on screen stay.
  const volume = useVolume(Number(period), {
    placeholderData: keepPreviousData,
  })

  return (
    <section
      aria-labelledby={headingId}
      aria-busy={volume.isPlaceholderData}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading}>
        {words.heading}
      </h2>
      {volume.isPending ? (
        <Pending />
      ) : volume.isError ? (
        <Problem
          error={volume.error}
          retrying={volume.isFetching}
          onRetry={() => void volume.refetch()}
        />
      ) : volume.data.weeks.length === 0 ? (
        <p className={styles.empty}>{words.nothingYet}</p>
      ) : (
        <Weeks
          volume={volume.data}
          period={period}
          onPeriod={setPeriod}
          waiting={volume.isPlaceholderData}
        />
      )}
    </section>
  )
}

function Weeks({
  volume,
  period,
  onPeriod,
  waiting,
}: {
  volume: Volume
  period: Period
  onPeriod: (period: Period) => void
  waiting: boolean
}) {
  const words = useWords(volumeWords)
  const shared = useWords(weeksWords)
  const [measure, setMeasure] = useState<Measure>('hours')
  const [bars, setBars] = useState<Bars>('week')

  const shownWeek = useShown(volume.weeks.length)
  const trained = volume.sports.length > 0

  return (
    <div className={waiting ? styles.waiting : undefined}>
      <div className={styles.controls}>
        {trained && (
          <Choice
            label={words.show}
            value={measure}
            onChange={setMeasure}
            options={[
              { value: 'hours', label: words.hours },
              { value: 'load', label: words.load },
            ]}
          />
        )}
        {/* Kept with no activity in the period too: a longer one may hold some. */}
        <Choice
          label={shared.period}
          value={period}
          onChange={(value) => {
            onPeriod(value)
            shownWeek.goHome()
          }}
          options={[
            { value: '12', label: shared.weeks(12) },
            { value: '26', label: shared.weeks(26) },
            { value: '52', label: shared.years(1) },
          ]}
        />
        {trained && (
          <Choice
            label={shared.bars}
            value={bars}
            onChange={setBars}
            options={[
              { value: 'week', label: shared.eachWeek },
              { value: 'fourWeeks', label: shared.fourWeeks },
            ]}
          />
        )}
      </div>
      {trained ? (
        <WeekBars
          volume={volume}
          measure={measure}
          bars={bars}
          shownWeek={shownWeek}
        />
      ) : (
        <p className={styles.empty}>{words.nothingInPeriod}</p>
      )}
    </div>
  )
}

/** The week shown in words, the chart of every week, and the same as a table. */
function WeekBars({
  volume,
  measure,
  bars,
  shownWeek: { shown, canGoBack, choose, goHome },
}: {
  volume: Volume
  measure: Measure
  bars: Bars
  shownWeek: ReturnType<typeof useShown>
}) {
  const words = useWords(volumeWords)
  const shared = useWords(weeksWords)
  const { weekOf } = useWords(summaryWords)
  const [tableOpen, setTableOpen] = useState(false)
  const tableId = useId()

  const { weeks } = volume
  const { of, tick, tickValues } = MEASURES[measure]
  const stack = STACK.filter((one) => volume.sports.includes(one.sport))

  const dayOf = (week: VolumeWeek) =>
    withUnderWay(week, formatDay(week.first_day))
  /** The same where no name says that it is a week. */
  const nameOf = (week: VolumeWeek) =>
    withUnderWay(week, weekOf(formatDay(week.first_day)))
  const figuresOf = (week: VolumeWeek) =>
    amountsOf(week, volume.sports, measure, bars)
  const marked = markedOf(weeks[shown]!, bars)

  return (
    <>
      <div className={styles.readout}>
        <div className={styles.volume}>
          <Figures
            label={shared.weekShown}
            figures={[
              { name: shared.week, value: dayOf(weeks[shown]!) },
              ...figuresOf(weeks[shown]!),
            ]}
          />
          {marked !== null && <p className={styles.soft}>{marked}</p>}
        </div>
        {canGoBack && (
          <button type="button" className={styles.quiet} onClick={goHome}>
            {shared.backToThisWeek}
          </button>
        )}
      </div>

      <BarChart
        label={shared.weekShownInChart}
        weeks={weeks.map((week) => week.first_day)}
        series={stack.map(({ sport, color }) => ({
          name: words[sport],
          color,
          values: weeks.map((week) => {
            const amount = sportOf(week, sport, bars)
            return amount === undefined ? 0 : of(amount)
          }),
        }))}
        shown={shown}
        onChoose={choose}
        describe={(index) => {
          const week = weeks[index]!
          const marks = markedOf(week, bars)
          const figures = figuresOf(week)
            .map((figure) => `${figure.name} ${figure.value}`)
            .join(', ')
          return `${nameOf(week)}: ${figures}${marks === null ? '' : `. ${marks}`}`
        }}
        formatTick={tick}
        tickValues={tickValues}
      />

      {bars === 'fourWeeks' && (
        <p className={styles.note}>{shared.fourWeekAverage}</p>
      )}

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
        {tableOpen && (
          <WeekTable
            weeks={weeks}
            sports={stack.map((one) => one.sport)}
            measure={measure}
            bars={bars}
          />
        )}
      </div>
    </>
  )
}

/** A week's name, marked when the server says it is the one under way. */
function withUnderWay(week: VolumeWeek, name: string): string {
  return week.under_way ? wordsNow(weeksWords).underWay(name) : name
}

/**
 * The sessions marked in what a bar stands for. The four weeks' are together,
 * beside figures that are an average, so the line says so.
 */
function markedOf(week: VolumeWeek, bars: Bars): string | null {
  if (bars === 'week') return markedLine(week.marked)
  const line = markedLine(week.four_weeks.marked)
  return line === null ? null : wordsNow(weeksWords).markedInFourWeeks(line)
}

/** What a sport adds up to in a week, or its average of four, as the server gives it. */
function sportOf(
  week: VolumeWeek,
  sport: VolumeSport,
  bars: Bars,
): Amount | undefined {
  const { by_sport } = bars === 'week' ? week : week.four_weeks
  return by_sport.find((one) => one.sport === sport)
}

/** The numbers of one bar in words: its sports, their total and what was planned. */
function amountsOf(
  week: VolumeWeek,
  sports: VolumeSport[],
  measure: Measure,
  bars: Bars,
): Figure[] {
  const words = wordsNow(volumeWords)
  const { of, write } = MEASURES[measure]
  const figures: Figure[] = STACK.flatMap(({ sport, color }) => {
    const amount = sports.includes(sport)
      ? sportOf(week, sport, bars)
      : undefined
    return amount === undefined
      ? []
      : [{ name: words[sport], value: write(of(amount)), color }]
  })
  figures.push({
    name: words.total,
    value: write(of(bars === 'week' ? week : week.four_weeks)),
  })
  // An average of four weeks has no plan of its own to stand beside.
  if (bars === 'week' && week.planned !== null) {
    figures.push({ name: words.planned, value: write(of(week.planned)) })
  }
  return figures
}

/** The weeks of the chart as a table, newest first. */
function WeekTable({
  weeks,
  sports,
  measure,
  bars,
}: {
  weeks: VolumeWeek[]
  sports: VolumeSport[]
  measure: Measure
  bars: Bars
}) {
  const words = useWords(volumeWords)
  const shared = useWords(weeksWords)
  const { of, write } = MEASURES[measure]
  return (
    <table className={styles.table}>
      <caption>
        {measure === 'hours' ? words.hoursCaption : words.loadCaption}
      </caption>
      <thead>
        <tr>
          <th scope="col">{shared.week}</th>
          {sports.map((sport) => (
            <th key={sport} scope="col">
              {words[sport]}
            </th>
          ))}
          <th scope="col">{words.total}</th>
          {bars === 'week' && <th scope="col">{words.planned}</th>}
        </tr>
      </thead>
      <tbody>
        {weeks.toReversed().map((week) => (
          <tr key={week.first_day}>
            <th scope="row">{withUnderWay(week, formatDay(week.first_day))}</th>
            {sports.map((sport) => {
              const amount = sportOf(week, sport, bars)
              return (
                <td key={sport}>
                  {amount === undefined ? null : write(of(amount))}
                </td>
              )
            })}
            <td>{write(of(bars === 'week' ? week : week.four_weeks))}</td>
            {bars === 'week' && (
              <td>
                {week.planned === null ? NOT_PLANNED : write(of(week.planned))}
              </td>
            )}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
