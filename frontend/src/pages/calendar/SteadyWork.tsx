import { useId } from 'react'
import {
  useSteadyWork,
  type SteadyHalf,
  type SteadyWork as Steady,
} from '../../api/steady'
import { Problem } from '../../components/Problem'
import {
  formatClock,
  formatHeartRate,
  formatPercentToTenth,
  formatWatts,
} from '../../format'
import { useWords } from '../../words/useLanguage'
import styles from './activity.module.css'
import own from './steady.module.css'
import { steadyWords } from './steadyWords'

/**
 * The steady work of a ride on the trainer (spec 4.1): how far power over
 * heart rate went from the first half to the second, or the server's sentence
 * of why that is not measured.
 *
 * Nothing is there on an activity that is no such ride, and nothing while the
 * answer is waited for, since most have none. Every number, and which way it
 * went, are the server's: nothing is judged here.
 */
export function SteadyWork({ id }: { id: string }) {
  const words = useWords(steadyWords)
  const headingId = useId()
  const asked = useSteadyWork(id)

  if (asked.isPending || asked.data?.state === 'none') return null
  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        {words.steadyWork}
      </h2>
      {asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : asked.data.state === 'measured' ? (
        <Measured steady={asked.data} />
      ) : (
        <p className={styles.said}>{asked.data.sentence}</p>
      )}
    </section>
  )
}

function Measured({ steady }: { steady: Steady }) {
  const words = useWords(steadyWords)
  const {
    direction,
    change_percent: change,
    starts_seconds: start,
    ends_seconds: end,
    first,
    second,
  } = steady
  const found =
    direction !== null && change !== null
      ? words[direction](formatPercentToTenth(change))
      : null
  return (
    <>
      {found !== null && <p className={own.found}>{found}</p>}
      <p className={own.note}>{words.whatItIs}</p>
      {start !== null && end !== null && (
        <p className={own.note}>
          {words.measuredFrom(formatClock(start), formatClock(end))}
        </p>
      )}
      {found !== null && <p className={own.note}>{words.mayDiffer}</p>}
      {first !== null && second !== null && (
        <table className={own.halves}>
          <caption>{words.halves}</caption>
          <thead>
            <tr>
              <th scope="col">{words.half}</th>
              <th scope="col">{words.averagePower}</th>
              <th scope="col">{words.averageHeartRate}</th>
            </tr>
          </thead>
          <tbody>
            <Half name={words.first} half={first} />
            <Half name={words.second} half={second} />
          </tbody>
        </table>
      )}
    </>
  )
}

function Half({ name, half }: { name: string; half: SteadyHalf }) {
  return (
    <tr>
      <th scope="row">{name}</th>
      <td>{formatWatts(half.power_watts)}</td>
      <td>{formatHeartRate(half.heart_rate_bpm)}</td>
    </tr>
  )
}
