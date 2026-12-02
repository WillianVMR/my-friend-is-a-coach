import { useEffect, useId, useRef } from 'react'
import type { Deletions } from '../../api/types'
import { countOf, formatDays } from '../../format'
import { MissingDays } from './MissingDays'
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
        Activities are missing from Intervals.icu
      </h4>
      <p id={saidId}>{said}</p>
      <p>
        The import asked about {formatDays(deletions.oldest, deletions.newest)}.{' '}
        <MissingDays deletions={deletions} />
      </p>
      <p>
        If you removed them at Intervals.icu, accept it: they are marked as
        deleted here and leave the Calendar, the loads and the fitness. If one
        returns at Intervals.icu, the next import brings it back. If you did not
        remove them, leave them: nothing changes, and the next import asks
        again.
      </p>
      <div className={styles.confirmingButtons}>
        <button
          type="button"
          className="button"
          disabled={held}
          onClick={() => onAccept(gone)}
        >
          {`Accept that ${countOf(gone, 'activity', 'activities')} ${gone === 1 ? 'is' : 'are'} gone`}
        </button>
        <button type="button" className={styles.quiet} onClick={onLeave}>
          Leave them
        </button>
      </div>
    </div>
  )
}
