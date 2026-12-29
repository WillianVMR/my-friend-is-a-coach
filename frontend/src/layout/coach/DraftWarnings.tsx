import { useId } from 'react'
import type { SessionsDraftWarning } from '../../api/types'
import { violationWords } from '../../pages/planning/violationWords'
import { useWords } from '../../words/useLanguage'
import styles from './coach.module.css'

/** A rule broken in one line, as Planning says it: where, then the server's sentence. */
function lineOf(
  { day, start, sentence }: SessionsDraftWarning,
  words: (typeof violationWords)['en'],
): string {
  if (day === null) return sentence
  return start === null
    ? words.onDay(day, sentence)
    : words.onDayAt(day, start, sentence)
}

/**
 * The rules the week a draft of the coach makes would break, under the
 * heading in Planning's words for a week's broken rules: where, then the
 * server's sentence, one line a rule. A draft of sessions and a brief's draft
 * show them alike (step C4 of the coach). Nothing at all when there are none.
 */
export function DraftWarnings({
  warnings,
}: {
  warnings: SessionsDraftWarning[] | undefined
}) {
  const words = useWords(violationWords)
  const headingId = useId()
  if (warnings === undefined || warnings.length === 0) return null
  return (
    <>
      <h4 id={headingId}>{words.weekBreaks}</h4>
      <ul aria-labelledby={headingId} className={styles.draftList}>
        {warnings.map((one, index) => (
          <li key={index}>{lineOf(one, words)}</li>
        ))}
      </ul>
    </>
  )
}
