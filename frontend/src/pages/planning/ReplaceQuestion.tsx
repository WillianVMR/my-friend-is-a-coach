import { useEffect, useId, useRef } from 'react'
import styles from './planning.module.css'

/**
 * Whether to replace the week planned. It takes the keyboard when it appears,
 * so a keyboard is at the question and a screen reader says it.
 *
 * Asked by Planning's Generate and by the card of a coach's draft in the
 * coach's panel (step C3 of the coach), in the same words. Its styles are
 * Planning's, which it brings wherever it is shown.
 */
export function ReplaceQuestion({
  week,
  edited,
  onReplace,
  onKeep,
}: {
  week: string
  /**
   * The week was changed by hand, as the server says it: `next.edited` of
   * GET /plan, or a coach's draft's `edited`.
   */
  edited: boolean
  onReplace: () => void
  onKeep: () => void
}) {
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
      <p id={questionId}>
        Replace {week}? The week planned now stays on record and is no longer
        shown.
      </p>
      {/*
       * Decided by the athlete on 2026-12-08 (step 12 of stage 3): the
       * question says when the week holds changes made by hand, and that
       * replacing it drops them. Whether it does is the server's.
       */}
      {edited && (
        <p id={editedId}>
          This week holds changes made by hand. Replacing it drops them.
        </p>
      )}
      {/*
       * Decided by the athlete on 2026-12-04 (step 13 of stage 2): a replaced
       * week's events are removed at the next Publish, and the question says
       * so. Always said: the screen does not look up whether it was published.
       */}
      <p id={publishedId}>
        If this week was published, its events are removed from Intervals.icu at
        the next Publish.
      </p>
      <div className={styles.questionButtons}>
        <button type="button" className="button" onClick={onReplace}>
          Replace it
        </button>
        <button type="button" className={styles.quiet} onClick={onKeep}>
          Keep it
        </button>
      </div>
    </div>
  )
}
