import { useId, type ReactNode } from 'react'
import type { RecordingWork, RepeatRow, WorkChannel } from '../../api/types'
import {
  formatClock,
  formatDuration,
  formatHeartRate,
  formatHeartRateChange,
  formatPace,
  formatRange,
  formatWatts,
} from '../../format'
import { useWords } from '../../words/useLanguage'
import styles from './activity.module.css'
import { matchedWords } from './matchedWords'
import { paceRange } from './raceWords'
import own from './recording.module.css'
import { recordingWords, repeatsWords } from './recordingWords'

/**
 * The repeats of the key session an activity carried out, one by one (spec
 * 4.1): what each held against its target and the heart rate it ended with, or
 * why none of it was measured.
 *
 * Every number and every verdict is the server's. The columns are in the order
 * they matter, so that on a phone, where the table scrolls inside its own
 * frame, the finding is seen before the detail.
 */
export function RepeatsTable({ work }: { work: RecordingWork }) {
  const words = useWords(repeatsWords)
  const matched = useWords(matchedWords)
  const headingId = useId()
  const { channel, repeats } = work
  const blocks = severalBlocks(repeats)

  return (
    <div className={own.repeats}>
      <h3 id={headingId} className={own.subheading}>
        {words.repeats}
      </h3>
      {channel === null ? (
        <p className={styles.said}>
          {matched.notMeasured} {work.unmeasured?.sentence}
        </p>
      ) : (
        <>
          <div className={own.tableFrame}>
            <table
              aria-labelledby={headingId}
              className={`${own.table} ${own.repeatsTable}`}
            >
              <thead>
                <tr>
                  <th scope="col">{words.repeat}</th>
                  <th scope="col">{words.held}</th>
                  <th scope="col">{words.sinceTheFirst}</th>
                  <th scope="col">{words.heartRateAtEnd}</th>
                  <th scope="col">{words.target}</th>
                  <th scope="col">{words.onTheClock}</th>
                </tr>
              </thead>
              <tbody>
                {repeats.map((row, index) => (
                  <Row
                    key={index}
                    row={row}
                    channel={channel}
                    blocks={blocks}
                  />
                ))}
              </tbody>
            </table>
          </div>
          <Notes work={work} />
        </>
      )}
    </div>
  )
}

/** Whether the rows must say which block it is of. */
const severalBlocks = (repeats: RepeatRow[]) =>
  new Set(repeats.flatMap(({ block }) => (block === null ? [] : [block])))
    .size > 1

/** A held value and a target's range, as each kind of target is written. */
const WRITTEN: Record<
  WorkChannel,
  { value: (value: number) => string; range: (row: RepeatRow) => string }
> = {
  power: {
    value: formatWatts,
    range: ({ low, high }) => formatRange(low, high, ' W'),
  },
  pace: {
    value: (seconds) => `${formatPace(seconds)}/km`,
    range: ({ low, high }) => paceRange([low, high], '/km'),
  },
  heart_rate: {
    value: formatHeartRate,
    range: ({ low, high }) => formatRange(low, high, ' bpm'),
  },
}

function Row({
  row,
  channel,
  blocks,
}: {
  row: RepeatRow
  channel: WorkChannel
  blocks: boolean
}) {
  const words = useWords(repeatsWords)
  const { noReading } = useWords(recordingWords)
  const matched = useWords(matchedWords)
  const { block, number, of } = row
  const written = WRITTEN[channel]
  const verdict =
    row.verdict === 'below'
      ? matched.belowRange
      : row.verdict === 'above'
        ? matched.aboveRange
        : null
  return (
    <tr>
      <th scope="row">
        {block === null || number === null || of === null
          ? words.work
          : blocks
            ? words.placeInBlock(block, number, of)
            : words.place(number, of)}
        {row.flagged && (
          <>
            {' '}
            <span className={own.mark}>{words.flagged}</span>
          </>
        )}
      </th>
      {row.found ? (
        <>
          <td>
            {row.held === null ? noReading : written.value(row.held)}
            {verdict !== null && (
              <>
                {' '}
                <span className={own.verdict}>{verdict}</span>
              </>
            )}
          </td>
          <td>
            {row.hr_rise === null ? (
              <None />
            ) : (
              formatHeartRateChange(row.hr_rise)
            )}
          </td>
          <td>
            {row.hr_end === null ? noReading : formatHeartRate(row.hr_end)}
          </td>
        </>
      ) : (
        <td colSpan={3} className={own.notFound}>
          {words.notFound}
        </td>
      )}
      <td>{written.range(row)}</td>
      <td>
        {row.starts_at === null || row.ends_at === null ? (
          <None />
        ) : (
          words.fromTo(formatClock(row.starts_at), formatClock(row.ends_at))
        )}
      </td>
    </tr>
  )
}

/** A dash on the screen, a word for a screen reader. */
function None() {
  const { none } = useWords(repeatsWords)
  return (
    <span role="img" aria-label={none}>
      —
    </span>
  )
}

/** How to read the table: each note only where the table has what it speaks of. */
function Notes({ work }: { work: RecordingWork }) {
  const words = useWords(repeatsWords)
  const { repeats, hr_rise_min_seconds: least } = work
  const notes: ReactNode[] = [
    repeats.some((row) => row.flagged) && words.flaggedNote,
    repeats.some((row) => row.hr_end !== null) &&
      words.atEndNote(work.hr_end_seconds),
    // The two are the server's; which sentence is said is all that is chosen.
    repeats.some((row) => row.block !== null && row.seconds < least) &&
      words.riseNote(formatDuration(least)),
    work.pace_read?.sentence,
  ]
  return (
    <div className={own.notes}>
      {notes.map((note, index) => note && <p key={index}>{note}</p>)}
    </div>
  )
}
