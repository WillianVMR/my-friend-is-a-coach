import { useId } from 'react'
import type {
  GarminDoor as Door,
  GarminOutcome,
  GarminTryShown,
} from '../../api/types'
import { countOf, formatDateTime } from '../../format'
import styles from './settings.module.css'

const OUTCOMES: Record<GarminOutcome, string> = {
  granted: 'let in',
  wrong_key: 'key not accepted',
  refused: 'refused',
  rate_limited: 'too many requests',
  unreachable: 'no usable answer',
  other: 'an unexpected answer',
}

/** What came of one try. Only an unexpected answer says its status. */
function outcomeInWords({ outcome, status_code }: GarminTryShown): string {
  if (outcome === null) return 'the server stopped before the answer'
  const words = OUTCOMES[outcome]
  return outcome === 'other' && status_code !== null
    ? `${words} (${status_code})`
    : words
}

/**
 * Whether Garmin lets this server in, as the scheduled sync's tries found
 * (spec 7.5). The counts are the server's, and so is the order of the tries.
 */
export function GarminDoor({ door }: { door: Door }) {
  const headingId = useId()
  const last = door.tries[0]

  return (
    <div
      role="group"
      aria-labelledby={headingId}
      className={`${styles.block} ${styles.shown}`}
    >
      <h3 id={headingId} className={styles.subheading}>
        Garmin
      </h3>
      <p>
        {last === undefined
          ? 'A key is set. The first try comes with the next scheduled sync.'
          : `${
              door.counted === 0
                ? 'No try has counted yet.'
                : `Garmin let this server in on ${door.granted} of ${countOf(door.counted, 'try', 'tries')}.`
            } Last try: ${formatDateTime(last.at)}, ${outcomeInWords(last)}.`}
      </p>
      <p className={styles.aside}>
        This only tests the connection. No Garmin data is read.
      </p>
      {last !== undefined && (
        <details className={styles.earlier}>
          <summary>Each try</summary>
          <ul>
            {door.tries.map((one) => (
              <li key={one.at}>
                {formatDateTime(one.at)}: {outcomeInWords(one)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
