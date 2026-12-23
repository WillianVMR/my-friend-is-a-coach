import { useCoachStatus } from '../../api/coach'
import { useWords } from '../../words/useLanguage'
import { askAboutThisWords } from './askAboutThisWords'
import { type AskCoach, type AttachedWorkout, useAskCoach } from './askCoach'
import styles from './coach.module.css'

/**
 * "Ask the coach about this": it opens the coach's panel with the workout
 * attached to the next message (attaching a workout). As "Ask the coach to
 * draft it" on Planning, it is there only when the coach is connected, as the
 * server says, and the screen is in the frame that holds the panel. While
 * whether it is connected is not known, nothing.
 */
export function AskAboutThis({
  workout,
  name,
  paragraph,
}: {
  workout: AttachedWorkout
  /** Its accessible name, where several are on one screen; its words otherwise. */
  name?: string
  /** The class of a paragraph it stands in, on a page; none beside other buttons. */
  paragraph?: string
}) {
  const askCoach = useAskCoach()
  if (askCoach === null) return null
  return (
    <AskButton
      askCoach={askCoach}
      workout={workout}
      name={name}
      paragraph={paragraph}
    />
  )
}

function AskButton({
  askCoach,
  workout,
  name,
  paragraph,
}: {
  askCoach: AskCoach
  workout: AttachedWorkout
  name: string | undefined
  paragraph: string | undefined
}) {
  const words = useWords(askAboutThisWords)
  const status = useCoachStatus()
  if (status.data?.connected !== true) return null
  const button = (
    <button
      type="button"
      className={styles.quiet}
      aria-label={name}
      onClick={() => askCoach.attach(workout)}
    >
      {words.ask}
    </button>
  )
  return paragraph === undefined ? (
    button
  ) : (
    <p className={paragraph}>{button}</p>
  )
}
