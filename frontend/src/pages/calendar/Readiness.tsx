import type { Readiness, ReadinessState } from '../../api/types'
import { formatDayOfWeek } from '../../format'
import styles from './calendar.module.css'

/** How each state of the server's begins the line: the state is a word. */
const STATE_WORDS: Record<ReadinessState, string> = {
  green: 'Readiness: green.',
  amber: 'Readiness: amber.',
  red: 'Readiness: red.',
  not_enough_data: 'Readiness: not enough data.',
  no_recent_data: 'Readiness: no recent data.',
}

/**
 * The athlete's readiness for today as one line above the Calendar (stage 4,
 * step 4): the state in words, the day it is of when that is not today, then
 * the server's sentence and its label. The verdict, the sentence and the
 * label are the server's; the screen only writes them. The mark beside the
 * state is a color that goes with the word and never stands for it.
 */
export function ReadinessLine({ readiness }: { readiness: Readiness }) {
  const { state, day, of_today, sentence, label } = readiness
  return (
    <section aria-label="Readiness" className={styles.readiness}>
      <p>
        <span
          aria-hidden="true"
          className={styles.readinessMark}
          data-state={state}
        />
        <strong>{STATE_WORDS[state]}</strong>
        {!of_today && day !== null && (
          <> From yesterday, {formatDayOfWeek(day)}.</>
        )}{' '}
        {sentence} <span className={styles.readinessLabel}>{label}</span>
      </p>
    </section>
  )
}
