import { useId } from 'react'
import type { EditViolation } from '../../api/types'
import { useWords } from '../../words/useLanguage'
import styles from './planning.module.css'
import { violationWords } from './violationWords'

type WordsOfViolations = (typeof violationWords)['en']

/**
 * A rule broken, in one line: where, then the server's sentence. The day and
 * the start, the day alone when it has no start, nothing before the sentence
 * of one of the whole week.
 */
function lineOf(
  { day, start, sentence }: EditViolation,
  words: WordsOfViolations,
): string {
  if (day === null) return sentence
  return start === null
    ? words.onDay(day, sentence)
    : words.onDayAt(day, start, sentence)
}

/**
 * Rules a week breaks under a heading of their own: one line a rule, where
 * it is and then the server's sentence, which ends with its own full stop.
 * With `marksNew`, a rule the server says is new is marked "New" in words
 * (the impact panel, step 12 of stage 3); with no rule, it says "None.".
 *
 * A line is keyed by its place in the list too: two violations of one
 * session's steps share their invariant, case, day and start.
 */
export function ViolationList({
  heading,
  level,
  violations,
  marksNew = false,
}: {
  heading: string
  /** The level of the heading where the list stands. */
  level: 3 | 4
  violations: EditViolation[]
  marksNew?: boolean
}) {
  const headingId = useId()
  const words = useWords(violationWords)
  const Heading = level === 3 ? 'h3' : 'h4'
  return (
    <>
      <Heading id={headingId} className={styles.warningsHeading}>
        {heading}
      </Heading>
      {violations.length === 0 ? (
        <p className={styles.says}>{words.none}</p>
      ) : (
        <ul aria-labelledby={headingId} className={styles.warningsList}>
          {violations.map((one, index) => (
            <li
              key={`${index} ${one.invariant} ${one.case} ${one.day} ${one.start}`}
            >
              {marksNew && one.new && (
                <>
                  <span className={styles.mark}>{words.new}</span>{' '}
                </>
              )}
              {lineOf(one, words)}
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
