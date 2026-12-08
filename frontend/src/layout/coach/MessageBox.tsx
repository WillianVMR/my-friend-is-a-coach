import { useId, type FormEvent, type KeyboardEvent, type Ref } from 'react'
import styles from './coach.module.css'

/** The longest message the server takes, in characters once trimmed (spec 16). */
const LONGEST = 4_000

/**
 * Where the athlete writes to the coach. Enter sends, Shift+Enter makes a new
 * line. While a turn runs, the same button is Stop, so the focus stays on it.
 */
export function MessageBox({
  draft,
  onType,
  running,
  stopping,
  refusal,
  onSend,
  onStop,
  boxRef,
}: {
  draft: string
  onType: (text: string) => void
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
    <form className={styles.box} onSubmit={send}>
      <label htmlFor={boxId}>Message to the coach</label>
      <textarea
        id={boxId}
        ref={boxRef}
        rows={3}
        value={draft}
        aria-describedby={atLimit ? limitId : undefined}
        onChange={(event) => onType(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {atLimit && (
        <p id={limitId} className={styles.limit}>
          A message to the coach can be at most 4,000 characters.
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
          className="button"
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
          className="button"
          aria-disabled={!sendable}
        >
          Send
        </button>
      )}
    </form>
  )
}
