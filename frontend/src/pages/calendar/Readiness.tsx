import type { Readiness } from '../../api/types'
import { formatDayOfWeek } from '../../format'
import { useWords } from '../../words/useLanguage'
import styles from './calendar.module.css'
import { readinessStateWords, readinessWords } from './readinessWords'

/**
 * The athlete's readiness for today as one line above the Calendar (stage 4,
 * step 4): the state in words, the day it is of when that is not today, then
 * the server's sentence and its label. The verdict, the sentence and the
 * label are the server's; the screen only writes them. The mark beside the
 * state is a color that goes with the word and never stands for it.
 */
export function ReadinessLine({ readiness }: { readiness: Readiness }) {
  const words = useWords(readinessWords)
  const states = useWords(readinessStateWords)
  const { state, day, of_today, sentence, label } = readiness
  return (
    <section aria-label={words.readiness} className={styles.readiness}>
      <p>
        <span
          aria-hidden="true"
          className={styles.readinessMark}
          data-state={state}
        />
        <strong>{states[state]}</strong>
        {!of_today && day !== null && (
          <> {words.fromYesterday(formatDayOfWeek(day))}</>
        )}{' '}
        {sentence} <span className={styles.readinessLabel}>{label}</span>
      </p>
    </section>
  )
}
