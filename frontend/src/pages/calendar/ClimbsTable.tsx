import { useId } from 'react'
import type { ClimbRow, RecordingClimbs } from '../../api/types'
import {
  formatClimbRate,
  formatClock,
  formatDuration,
  formatHeartRate,
  formatMetres,
  formatPace,
  formatPercent,
  formatPercentToTenth,
  formatRoadLength,
  formatWatts,
} from '../../format'
import { useWords } from '../../words/useLanguage'
import styles from './activity.module.css'
import own from './recording.module.css'
import {
  climbAverageWords,
  climbsWords,
  recordingWords,
  repeatsWords,
} from './recordingWords'

/**
 * The climbs of the road, one by one (spec 4.1): how long and how steep each
 * was and what it took, or that the road has none.
 *
 * Every number is the server's, and so is the rule of what a climb is. A
 * column of power or of pace is there when a climb has one, whatever the sport.
 */
export function ClimbsTable({ found }: { found: RecordingClimbs }) {
  const words = useWords(climbsWords)
  const averages = useWords(climbAverageWords)
  const headingId = useId()
  const { climbs } = found
  const least = [
    formatRoadLength(found.min_length_m),
    formatPercent(found.min_gradient_percent),
  ] as const
  const withPower = climbs.some((row) => row.power !== null)
  const withPace = climbs.some((row) => row.pace !== null)
  const averaged = [
    averages.gradient,
    averages.heartRate,
    ...(withPower ? [averages.power] : []),
    ...(withPace ? [averages.pace] : []),
  ]

  return (
    <div className={own.repeats}>
      <h3 id={headingId} className={own.subheading}>
        {words.climbs}
      </h3>
      {climbs.length === 0 ? (
        <p className={styles.said}>{words.noClimb(...least)}</p>
      ) : (
        <>
          <div className={own.tableFrame}>
            <table
              aria-labelledby={headingId}
              className={`${own.table} ${own.repeatsTable}`}
            >
              <thead>
                <tr>
                  <th scope="col">{words.climb}</th>
                  <th scope="col">{words.onTheClock}</th>
                  <th scope="col">{words.length}</th>
                  <th scope="col">{words.gain}</th>
                  <th scope="col">{words.gradient}</th>
                  <th scope="col">{words.time}</th>
                  <th scope="col">{words.climbRate}</th>
                  <th scope="col">{words.heartRate}</th>
                  {withPower && <th scope="col">{words.power}</th>}
                  {withPace && <th scope="col">{words.pace}</th>}
                </tr>
              </thead>
              <tbody>
                {climbs.map((row, index) => (
                  <Row
                    key={index}
                    row={row}
                    number={index + 1}
                    withPower={withPower}
                    withPace={withPace}
                  />
                ))}
              </tbody>
            </table>
          </div>
          <div className={own.notes}>
            {climbs.some((row) => row.flagged) && <p>{words.flaggedNote}</p>}
            <p>{words.averagesNote(averaged)}</p>
            <p>{words.ruleNote(...least)}</p>
            <p>{words.timeNote}</p>
          </div>
        </>
      )}
    </div>
  )
}

function Row({
  row,
  number,
  withPower,
  withPace,
}: {
  row: ClimbRow
  number: number
  withPower: boolean
  withPace: boolean
}) {
  const words = useWords(climbsWords)
  const { fromTo } = useWords(repeatsWords)
  const { noReading } = useWords(recordingWords)
  const read = (value: number | null, write: (value: number) => string) =>
    value === null ? noReading : write(value)
  return (
    <tr>
      <th scope="row">
        {number}
        {row.flagged && (
          <>
            {' '}
            <span className={own.mark}>{words.flagged}</span>
          </>
        )}
      </th>
      <td>{fromTo(formatClock(row.starts_at), formatClock(row.ends_at))}</td>
      <td>{formatRoadLength(row.length_m)}</td>
      <td>{formatMetres(row.gain_m)}</td>
      <td>{formatPercentToTenth(row.gradient_percent)}</td>
      <td>{formatDuration(row.seconds)}</td>
      <td>{formatClimbRate(row.climb_rate_m_per_h)}</td>
      <td>{read(row.heart_rate, formatHeartRate)}</td>
      {withPower && <td>{read(row.power, formatWatts)}</td>}
      {withPace && (
        <td>{read(row.pace, (seconds) => `${formatPace(seconds)}/km`)}</td>
      )}
    </tr>
  )
}
