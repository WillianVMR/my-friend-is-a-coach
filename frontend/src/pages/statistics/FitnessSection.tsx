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
import styles from './statistics.module.css'

/** The series in the order they are offered: the order of a triathlon. */
const SPORTS: { value: SeriesName; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'swim', label: 'Swim' },
  { value: 'bike', label: 'Bike' },
  { value: 'run', label: 'Run' },
  { value: 'other', label: 'Other' },
]

/** How many of the last days a period shows; null shows every day. */
const PERIODS = [
  { value: 'quarter', label: '3 months', days: 91 },
  { value: 'half', label: '6 months', days: 182 },
  { value: 'year', label: '1 year', days: 365 },
  { value: 'all', label: 'All', days: null },
] as const

type Period = (typeof PERIODS)[number]['value']

/** Fitness, fatigue and form over time (spec 4.3 and 8.6). */
export function FitnessSection() {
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
        Fitness, fatigue and form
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
        <p className={styles.empty}>
          Nothing to show yet. Import your history from Intervals.icu first.
        </p>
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
  const [period, setPeriod] = useState<Period>('half')
  const [tableOpen, setTableOpen] = useState(false)
  const tableId = useId()

  const length = PERIODS.find((one) => one.value === period)?.days ?? null
  const days = length === null ? series.days : series.days.slice(-length)
  const { shown, canGoBack, choose, goHome } = useShown(days.length)
  const day = days[shown]!

  return (
    <div className={waiting ? styles.waiting : undefined}>
      <div className={styles.controls}>
        <Choice
          label="Sport"
          value={sport}
          onChange={onSport}
          options={SPORTS.filter((one) => series.sports.includes(one.value))}
        />
        <Choice
          label="Period"
          value={period}
          onChange={(value) => {
            setPeriod(value)
            goHome()
          }}
          options={PERIODS.map(({ value, label }) => ({ value, label }))}
        />
      </div>

      <div className={styles.readout}>
        <Figures
          label="Day shown"
          figures={[
            { name: 'Day', value: formatDay(day.day) },
            {
              name: 'Fitness',
              value: formatNumber(day.fitness),
              color: 'var(--series-1)',
            },
            {
              name: 'Fatigue',
              value: formatNumber(day.fatigue),
              color: 'var(--series-2)',
            },
            {
              name: 'Form',
              value: formatNumber(day.form),
              color: 'var(--series-3)',
            },
            { name: 'Ramp', value: formatChange(day.ramp) },
            { name: 'Load', value: formatNumber(day.load) },
          ]}
        />
        {canGoBack && (
          <button type="button" className={styles.quiet} onClick={goHome}>
            Back to the last day
          </button>
        )}
      </div>

      <LineChart
        label="Day shown in the chart"
        axis={{ kind: 'days', days: days.map((one) => one.day) }}
        series={[
          {
            name: 'Fitness',
            color: 'var(--series-1)',
            values: days.map((one) => one.fitness),
          },
          {
            name: 'Fatigue',
            color: 'var(--series-2)',
            values: days.map((one) => one.fatigue),
          },
          {
            name: 'Form',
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
          Up to {formatDay(series.last_day)}, the day of the last sync.{' '}
          <Link to="/settings#intervals">Sync on the Settings screen</Link>
        </p>
      )}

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
        {tableOpen && <DayTable days={days} />}
      </div>
    </div>
  )
}

function inWords(day: LoadDay): string {
  return (
    `${formatDay(day.day)}: fitness ${formatNumber(day.fitness)}, ` +
    `fatigue ${formatNumber(day.fatigue)}, form ${formatNumber(day.form)}`
  )
}

/** The days of the chart as a table, newest first. */
function DayTable({ days }: { days: LoadDay[] }) {
  return (
    <table className={styles.table}>
      <caption>Fitness, fatigue and form by day</caption>
      <thead>
        <tr>
          <th scope="col">Day</th>
          <th scope="col">Fitness</th>
          <th scope="col">Fatigue</th>
          <th scope="col">Form</th>
          <th scope="col">Ramp</th>
          <th scope="col">Load</th>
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
