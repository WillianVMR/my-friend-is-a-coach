import { useId } from 'react'
import { useLoadSeries, type LoadDay } from '../../api/stats'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatChange, formatDay, formatNumber } from '../../format'
import styles from './statistics.module.css'

/** Fitness, fatigue and form over time (spec 4.3 and 8.6). */
export function FitnessSection() {
  const headingId = useId()
  const series = useLoadSeries('all')

  return (
    <section aria-labelledby={headingId} className={styles.section}>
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
      ) : (
        <Days days={series.data.days} />
      )}
    </section>
  )
}

function Days({ days }: { days: LoadDay[] }) {
  const last = days.at(-1)
  if (last === undefined) {
    return (
      <p className={styles.empty}>
        Nothing to show yet. Import your history from Intervals.icu first.
      </p>
    )
  }
  return <Figures day={last} />
}

/** One day in numbers. */
function Figures({ day }: { day: LoadDay }) {
  return (
    <div role="group" aria-label="Day shown">
      <dl className={styles.figures}>
        <Figure name="Day" value={formatDay(day.day)} />
        <Figure name="Fitness" value={formatNumber(day.fitness)} />
        <Figure name="Fatigue" value={formatNumber(day.fatigue)} />
        <Figure name="Form" value={formatNumber(day.form)} />
        <Figure name="Ramp" value={formatChange(day.ramp)} />
        <Figure name="Load" value={formatNumber(day.load)} />
      </dl>
    </div>
  )
}

function Figure({ name, value }: { name: string; value: string }) {
  return (
    <div className={styles.figure}>
      <dt>{name}</dt>
      <dd>{value}</dd>
    </div>
  )
}
