import { useId } from 'react'
import type {
  GarminDoor as Door,
  GarminFetchShown,
  GarminTryShown,
} from '../../api/types'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import {
  garminDoorWords,
  garminFetchEndedWords,
  garminKeyWords,
  garminOutcomeWords,
} from './garminDoorWords'
import styles from './settings.module.css'

/** What came of one try. Only an unexpected answer says its status. */
function outcomeInWords({ outcome, status_code }: GarminTryShown): string {
  const words = wordsNow(garminOutcomeWords)
  if (outcome === null) return words.stopped
  return outcome === 'other' && status_code !== null
    ? words.otherWith(status_code)
    : words[outcome]
}

/** The last fetch: when, what Garmin lists when the server knows it, and how it ended. */
function fetchInWords(fetch: GarminFetchShown): string {
  const words = wordsNow(garminDoorWords)
  const ends = wordsNow(garminFetchEndedWords)
  const said = [words.lastLooked(fetch.at)]
  if (fetch.counts_known) said.push(words.lists(fetch))
  if (fetch.ended !== 'done') said.push(ends[fetch.ended ?? 'unfinished'])
  return said.join(' ')
}

/**
 * Whether Garmin lets this server in, as its tries found (spec 7.5), and what
 * the last fetch did (7.8). The counts are the server's, and so are the order
 * of the tries and the verdict on the key's last day.
 */
export function GarminDoor({ door }: { door: Door }) {
  const words = useWords(garminDoorWords)
  const keyWords = useWords(garminKeyWords)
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
      <p>{door.fetch === null ? words.noFetchYet : fetchInWords(door.fetch)}</p>
      {door.key_warning !== null && door.key_ends !== null && (
        <p className={styles.warning}>
          {keyWords[door.key_warning](door.key_ends)}
        </p>
      )}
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
