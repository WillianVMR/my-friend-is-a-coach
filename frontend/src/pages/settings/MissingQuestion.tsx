import { useEffect, useId, useRef } from 'react'
import type { Deletions } from '../../api/types'
import { useWords } from '../../words/useLanguage'
import { MissingDays } from './MissingDays'
import { missingWords } from './missingWords'
import styles from './settings.module.css'

/**
 * What an import refused over deletions asks the person at the screen: are
 * these activities really gone (spec 7.2)? Nothing is marked as deleted
 * without this answer.
 *
 * It takes the keyboard when it appears, so a keyboard is at the question and
 * a screen reader says it. `said` is the server's sentence, through `explain`;
 * every count and day is the server's too.
 *
 * `held` is true while a sync runs: only one of the two runs at a time, so
 * the question cannot be accepted meanwhile. It can still be left.
 */
export function MissingQuestion({
  said,
  deletions,
  held,
  onAccept,
  onLeave,
}: {
  said: string
  deletions: Deletions
  held: boolean
  /** Import again, accepting as many as the screen showed. */
  onAccept: (gone: number) => void
  onLeave: () => void
}) {
  const words = useWords(missingWords)
  const headingId = useId()
  const saidId = useId()
  const group = useRef<HTMLDivElement>(null)
  useEffect(() => group.current?.focus(), [])
  const { gone } = deletions

  return (
    <div
      ref={group}
      role="group"
      aria-labelledby={headingId}
      aria-describedby={saidId}
      tabIndex={-1}
      className={styles.question}
    >
      <h4 id={headingId} className={styles.subheading}>
        {words.heading}
      </h4>
      <p id={saidId}>{said}</p>
      <p>
        {words.askedAbout(deletions.oldest, deletions.newest)}{' '}
        <MissingDays deletions={deletions} />
      </p>
      <p>{words.explained}</p>
      <div className={styles.confirmingButtons}>
        <button
          type="button"
          className="button"
          disabled={held}
          onClick={() => onAccept(gone)}
        >
          {words.accept(gone)}
        </button>
        <button type="button" className={styles.quiet} onClick={onLeave}>
          {words.leave}
        </button>
      </div>
    </div>
  )
}
