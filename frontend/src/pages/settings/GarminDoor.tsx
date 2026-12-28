import { useId } from 'react'
import type { GarminDoor as Door, GarminTryShown } from '../../api/types'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { garminDoorWords, garminOutcomeWords } from './garminDoorWords'
import styles from './settings.module.css'

/** What came of one try. Only an unexpected answer says its status. */
function outcomeInWords({ outcome, status_code }: GarminTryShown): string {
  const words = wordsNow(garminOutcomeWords)
  if (outcome === null) return words.stopped
  return outcome === 'other' && status_code !== null
    ? words.otherWith(status_code)
    : words[outcome]
}

/**
 * Whether Garmin lets this server in, as the scheduled sync's tries found
 * (spec 7.5). The counts are the server's, and so is the order of the tries.
 */
export function GarminDoor({ door }: { door: Door }) {
  const words = useWords(garminDoorWords)
  const headingId = useId()
  const last = door.tries[0]

  return (
    <div
      role="group"
      aria-labelledby={headingId}
      className={`${styles.block} ${styles.shown}`}
    >
      <h3 id={headingId} className={styles.subheading}>
        {words.heading}
      </h3>
      <p>
        {last === undefined
          ? words.noTryYet
          : [
              door.counted === 0
                ? words.noneCounted
                : words.letIn(door.granted, door.counted),
              words.lastTry(last.at, outcomeInWords(last)),
            ].join(' ')}
      </p>
      <p className={styles.aside}>{words.onlyATest}</p>
      {last !== undefined && (
        <details className={styles.earlier}>
          <summary>{words.eachTry}</summary>
          <ul>
            {door.tries.map((one) => (
              <li key={one.at}>{words.oneTry(one.at, outcomeInWords(one))}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
