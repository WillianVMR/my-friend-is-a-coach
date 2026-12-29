import { Link } from 'react-router'
import type { ShownAbout } from '../../api/types'
import { formatDay } from '../../format'
import { useWords } from '../../words/useLanguage'
import styles from './coach.module.css'
import { chipWords } from './panelWords'

/** What a chip says: whether the workout is planned or done, its title and its day. */
function Words({ workout }: { workout: ShownAbout }) {
  const words = useWords(chipWords)
  return (
    <>
      <span className={styles.chipKind}>
        {workout.kind === 'planned_session' ? words.planned : words.done}
      </span>{' '}
      <span className={styles.chipTitle}>{workout.title}</span>{' '}
      <span className={styles.chipDay}>{formatDay(workout.day)}</span>
    </>
  )
}

/** The page of a workout a message points at. */
function pageOf(workout: ShownAbout): string {
  return workout.kind === 'planned_session'
    ? `/calendar/planned/${workout.id}`
    : `/calendar/activity/${workout.id}`
}

/**
 * The workouts attached to the next message, above the text of the box: each
 * with a button that takes it off.
 */
export function AttachedChips({
  attached,
  onDetach,
}: {
  attached: ShownAbout[]
  onDetach: (workout: ShownAbout) => void
}) {
  const words = useWords(chipWords)
  if (attached.length === 0) return null
  return (
    <ul aria-label={words.attached} className={styles.chips}>
      {attached.map((workout) => (
        <li key={`${workout.kind} ${workout.id}`} className={styles.chip}>
          <Words workout={workout} />
          <button
            type="button"
            className={styles.chipRemove}
            aria-label={words.remove(workout.title)}
            onClick={() => onDetach(workout)}
          >
            <span aria-hidden="true">×</span>
          </button>
        </li>
      ))}
    </ul>
  )
}

/** The workouts a sent message pointed at, under its text: each a link to its page. */
export function SentChips({
  about,
  onLeave,
}: {
  about: ShownAbout[]
  /** The athlete follows a link to another screen. */
  onLeave: () => void
}) {
  const words = useWords(chipWords)
  if (about.length === 0) return null
  return (
    <ul aria-label={words.pointedAt} className={styles.chips}>
      {about.map((workout) => (
        <li key={`${workout.kind} ${workout.id}`}>
          <Link to={pageOf(workout)} className={styles.chip} onClick={onLeave}>
            <Words workout={workout} />
          </Link>
        </li>
      ))}
    </ul>
  )
}
