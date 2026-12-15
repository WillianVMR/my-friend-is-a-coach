import { useId, type FormEvent, type KeyboardEvent, type Ref } from 'react'
import type { ShownAbout } from '../../api/types'
import { AttachedChips } from './AboutChips'
import styles from './coach.module.css'

/** The longest message the server takes, in characters once trimmed (spec 16). */
const LONGEST = 4_000

/** Said by the box when a fourth workout is attached. */
const TOO_MANY_ATTACHED = 'A message can point at three workouts at most.'

/**
 * Where the athlete writes to the coach. Enter sends, Shift+Enter makes a new
 * line. While a turn runs, the same button is Stop, so the focus stays on it.
 * The workouts attached to the next message are chips above the text; a chip
 * alone is not sent.
 */
export function MessageBox({
  draft,
  onType,
  attached,
  tooMany,
  onDetach,
  running,
  stopping,
  refusal,
  onSend,
  onStop,
  boxRef,
}: {
  draft: string
  onType: (text: string) => void
  /** The workouts attached to the next message. */
  attached: ShownAbout[]
  /** A fourth workout was attached and refused. */
  tooMany: boolean
  onDetach: (workout: ShownAbout) => void
  /** A turn runs: nothing more is sent until it ends. */
  running: boolean
  stopping: boolean
  /** Why the last message was not taken, in words. */
  refusal: string | null
  onSend: (text: string) => void
  onStop: () => void
  boxRef: Ref<HTMLTextAreaElement>
}) {
  const boxId = useId()
  const limitId = useId()
  const tooManyId = useId()
  const text = draft.trim()
  // Counted as the server counts: by characters, not by UTF-16 units.
  const length = [...text].length
  const atLimit = length >= LONGEST
  const sendable = !running && length > 0 && length <= LONGEST

  function send(event?: FormEvent) {
    event?.preventDefault()
    if (sendable) onSend(text)
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (
      event.key !== 'Enter' ||
      event.shiftKey ||
      event.nativeEvent.isComposing ||
      // An input method composing, as some browsers say it.
      event.keyCode === 229
    ) {
      return
    }
    event.preventDefault()
    send()
  }

  return (
    <form
      className={
        attached.length > 0 ? `${styles.box} ${styles.withChips}` : styles.box
      }
      onSubmit={send}
    >
      <label htmlFor={boxId}>Message to the coach</label>
      <AttachedChips attached={attached} onDetach={onDetach} />
      <textarea
        id={boxId}
        ref={boxRef}
        rows={3}
        value={draft}
        aria-describedby={
          [atLimit ? limitId : '', tooMany ? tooManyId : '']
            .filter((one) => one !== '')
            .join(' ') || undefined
        }
        onChange={(event) => onType(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {atLimit && (
        <p id={limitId} className={styles.limit}>
          A message to the coach can be at most 4,000 characters.
        </p>
      )}
      {tooMany && (
        <p id={tooManyId} role="status" className={styles.limit}>
          {TOO_MANY_ATTACHED}
        </p>
      )}
      {refusal !== null && (
        <p role="alert" className={styles.problem}>
          {refusal}
        </p>
      )}
      {running ? (
        <button
          key="send-or-stop"
          type="button"
          className={`button ${styles.send}`}
          aria-disabled={stopping}
          onClick={() => {
            if (!stopping) onStop()
          }}
        >
          Stop
        </button>
      ) : (
        <button
          key="send-or-stop"
          type="submit"
          className={`button ${styles.send}`}
          aria-disabled={!sendable}
        >
          Send
        </button>
      )}
    </form>
  )
}
