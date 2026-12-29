import { keepPreviousData } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { Link } from 'react-router'
import {
  useLoadSeries,
  type LoadDay,
  type LoadSeries,
  type SeriesName,
} from '../../api/stats'
import { LineChart } from '../../charts/LineChart'
import { useShown } from '../../charts/useShown'
import { Choice } from '../../components/Choice'
import { Figures } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatChange, formatDay, formatNumber } from '../../format'
import { frameWords } from '../../layout/frameWords'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { calendarPageWords } from '../calendar/calendarPageWords'
import { summaryWords } from '../calendar/summaryWords'
import { distributionWords } from './distributionWords'
import { fitnessWords } from './fitnessWords'
import { recoveryWords } from './recoveryWords'
import styles from './statistics.module.css'
import { volumeWords } from './volumeWords'
import { weeksWords } from './weeksWords'

/** The series in the order they are offered: the order of a triathlon. */
const SPORTS: SeriesName[] = ['all', 'swim', 'bike', 'run', 'other']

/** How many of the last days a period shows; null shows every day. */
const PERIODS = [
  { value: 'quarter', days: 91 },
  { value: 'half', days: 182 },
  { value: 'year', days: 365 },
  { value: 'all', days: null },
] as const

type Period = (typeof PERIODS)[number]['value']

/** Fitness, fatigue and form over time (spec 4.3 and 8.6). */
export function FitnessSection() {
  const words = useWords(fitnessWords)
  const { nothingYet } = useWords(volumeWords)
  const headingId = useId()
  const [sport, setSport] = useState<SeriesName>('all')
  // While another sport is on its way, the one on screen stays.
  const series = useLoadSeries(sport, { placeholderData: keepPreviousData })

  return (
    <section
      aria-labelledby={headingId}
      aria-busy={series.isPlaceholderData}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading}>
        {words.heading}
      </h2>
      {series.isPending ? (
        <Pending />
      ) : series.isError ? (
        <Problem
          error={series.error}
          retrying={series.isFetching}
          onRetry={() => void series.refetch()}
        />
      ) : series.data.days.length === 0 ? (
        <p className={styles.empty}>{nothingYet}</p>
      ) : (
        <Series
          // A different series starts again from its last day.
          key={series.data.sport}
          series={series.data}
          sport={sport}
          onSport={setSport}
          waiting={series.isPlaceholderData}
        />
      )}
    </section>
  )
}

function Series({
  series,
  sport,
  onSport,
  waiting,
}: {
  series: LoadSeries
  sport: SeriesName
  onSport: (sport: SeriesName) => void
  waiting: boolean
}) {
  const words = useWords(fitnessWords)
  const names = useWords(summaryWords)
  const sports = useWords(volumeWords)
  const shared = useWords(weeksWords)
  const { sport: sportLabel, allSports } = useWords(distributionWords)
  const { day: dayLabel, months } = useWords(recoveryWords)
  const { syncOn } = useWords(calendarPageWords)
  const { settings } = useWords(frameWords)
  const [period, setPeriod] = useState<Period>('half')
  const [tableOpen, setTableOpen] = useState(false)
  const tableId = useId()

  const length = PERIODS.find((one) => one.value === period)?.days ?? null
  const days = length === null ? series.days : series.days.slice(-length)
  const { shown, canGoBack, choose, goHome } = useShown(days.length)
  const day = days[shown]!
  const periodNames: Record<Period, string> = {
    quarter: months(3),
    half: months(6),
    year: shared.years(1),
    all: words.wholePeriod,
  }

  return (
    <div className={waiting ? styles.waiting : undefined}>
      <div className={styles.controls}>
        <Choice
          label={sportLabel}
          value={sport}
          onChange={onSport}
          options={SPORTS.filter((one) => series.sports.includes(one)).map(
            (one) => ({
              value: one,
              label: one === 'all' ? allSports : sports[one],
            }),
          )}
        />
        <Choice
          label={shared.period}
          value={period}
          onChange={(value) => {
            setPeriod(value)
            goHome()
          }}
          options={PERIODS.map(({ value }) => ({
            value,
            label: periodNames[value],
          }))}
        />
      </div>

      <div className={styles.readout}>
        <Figures
          label={words.dayShown}
          figures={[
            { name: dayLabel, value: formatDay(day.day) },
            {
              name: names.fitness,
              value: formatNumber(day.fitness),
              color: 'var(--series-1)',
            },
            {
              name: names.fatigue,
              value: formatNumber(day.fatigue),
              color: 'var(--series-2)',
            },
            {
              name: names.form,
              value: formatNumber(day.form),
              color: 'var(--series-3)',
            },
            { name: words.ramp, value: formatChange(day.ramp) },
            { name: names.load, value: formatNumber(day.load) },
          ]}
        />
        {canGoBack && (
          <button type="button" className={styles.quiet} onClick={goHome}>
            {words.backToLastDay}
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
            values: days.map((one) => one.fitness),
          },
          {
            name: names.fatigue,
            color: 'var(--series-2)',
            values: days.map((one) => one.fatigue),
          },
          {
            name: names.form,
            color: 'var(--series-3)',
            values: days.map((one) => one.form),
          },
        ]}
        shown={shown}
        onChoose={choose}
        describe={(index) => inWords(days[index]!)}
      />

      {series.last_day && (
        <p className={styles.note}>
          {words.upTo(formatDay(series.last_day))}{' '}
          <Link to="/settings#intervals">{syncOn(settings)}</Link>
        </p>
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
        {tableOpen && <DayTable days={days} />}
      </div>
    </div>
  )
}

function inWords(day: LoadDay): string {
  return wordsNow(fitnessWords).spoken(
    formatDay(day.day),
    formatNumber(day.fitness),
    formatNumber(day.fatigue),
    formatNumber(day.form),
  )
}

/** The days of the chart as a table, newest first. */
function DayTable({ days }: { days: LoadDay[] }) {
  const words = useWords(fitnessWords)
  const names = useWords(summaryWords)
  const { day: dayLabel } = useWords(recoveryWords)
  return (
    <table className={styles.table}>
      <caption>{words.caption}</caption>
      <thead>
        <tr>
          <th scope="col">{dayLabel}</th>
          <th scope="col">{names.fitness}</th>
          <th scope="col">{names.fatigue}</th>
          <th scope="col">{names.form}</th>
          <th scope="col">{words.ramp}</th>
          <th scope="col">{names.load}</th>
        </tr>
      </thead>
      <tbody>
        {days.toReversed().map((day) => (
          <tr key={day.day}>
            <th scope="row">{formatDay(day.day)}</th>
            <td>{formatNumber(day.fitness)}</td>
            <td>{formatNumber(day.fatigue)}</td>
            <td>{formatNumber(day.form)}</td>
            <td>{formatChange(day.ramp)}</td>
            <td>{formatNumber(day.load)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
