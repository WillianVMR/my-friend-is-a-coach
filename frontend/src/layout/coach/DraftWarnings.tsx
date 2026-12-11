import { useId } from 'react'
import type { SessionsDraftWarning } from '../../api/types'
import { formatWeekdayAndDay } from '../../format'
import styles from './coach.module.css'

/** Where a rule is broken, before its sentence, as Planning says it. */
function whereOf({ day, start }: SessionsDraftWarning): string {
  if (day === null) return ''
  return start === null
    ? `${formatWeekdayAndDay(day)}: `
    : `${formatWeekdayAndDay(day)}, ${start}: `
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
  const headingId = useId()
  if (warnings === undefined || warnings.length === 0) return null
  return (
    <>
      <h4 id={headingId}>Rules this week breaks</h4>
      <ul aria-labelledby={headingId} className={styles.draftList}>
        {warnings.map((one, index) => (
          <li key={index}>
            {whereOf(one)}
            {one.sentence}
          </li>
        ))}
      </ul>
    </>
  )
}
