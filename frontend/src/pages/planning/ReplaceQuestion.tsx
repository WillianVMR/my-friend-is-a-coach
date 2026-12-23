import { useEffect, useId, useRef } from 'react'
import { useWords } from '../../words/useLanguage'
import styles from './planning.module.css'
import { replaceWords } from './replaceWords'

/**
 * Whether to replace the week planned. It takes the keyboard when it appears,
 * so a keyboard is at the question and a screen reader says it.
 *
 * Asked by Planning's Generate and by the card of a coach's draft in the
 * coach's panel (step C3 of the coach), in the same words. Its styles are
 * Planning's, which it brings wherever it is shown.
 */
export function ReplaceQuestion({
  weekStart,
  weekEnd,
  edited,
  onReplace,
  onKeep,
}: {
  /** The week's first and last day, as the server gives them. */
  weekStart: string
  weekEnd: string
  /**
   * The week was changed by hand, as the server says it: `next.edited` of
   * GET /plan, or a coach's draft's `edited`.
   */
  edited: boolean
  onReplace: () => void
  onKeep: () => void
}) {
  const words = useWords(replaceWords)
  const questionId = useId()
  const publishedId = useId()
  const editedId = useId()
  const group = useRef<HTMLDivElement>(null)
  useEffect(() => group.current?.focus(), [])

  return (
    <div
      ref={group}
      role="group"
      aria-labelledby={questionId}
      aria-describedby={edited ? `${editedId} ${publishedId}` : publishedId}
      tabIndex={-1}
      className={styles.question}
    >
      <p id={questionId}>{words.replaceWeek(weekStart, weekEnd)}</p>
      {/*
       * Decided by the athlete on 2026-12-08 (step 12 of stage 3): the
       * question says when the week holds changes made by hand, and that
       * replacing it drops them. Whether it does is the server's.
       */}
      {edited && <p id={editedId}>{words.editedByHand}</p>}
      {/*
       * Decided by the athlete on 2026-12-04 (step 13 of stage 2): a replaced
       * week's events are removed at the next Publish, and the question says
       * so. Always said: the screen does not look up whether it was published.
       */}
      <p id={publishedId}>{words.published}</p>
      <div className={styles.questionButtons}>
        <button type="button" className="button" onClick={onReplace}>
          {words.replaceIt}
        </button>
        <button type="button" className={styles.quiet} onClick={onKeep}>
          {words.keepIt}
        </button>
      </div>
    </div>
  )
}
