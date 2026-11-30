import { ApiError } from '../api/http'
import styles from './states.module.css'

function explain(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return "Can't reach the server. It may still be waking up."
  }
  // Our server could not get what it needed from Intervals.icu, and says so
  // in a fixed sentence of its own. That is worth repeating; anything else
  // a failing server says is not.
  if (error.detail?.startsWith('Intervals.icu')) {
    const wait =
      error.retryAfterSeconds === null
        ? ''
        : ` Try again in ${minutes(error.retryAfterSeconds)}.`
    return `${error.detail}.${wait}`
  }
  // It is up and it failed: waiting would not help.
  return 'The server answered with an error.'
}

function minutes(seconds: number): string {
  const count = Math.ceil(seconds / 60)
  return `${count} ${count === 1 ? 'minute' : 'minutes'}`
}

/** Shown when an answer did not come, with a way to ask again. */
export function Problem({
  error,
  retrying,
  onRetry,
}: {
  error: unknown
  retrying: boolean
  onRetry: () => void
}) {
  return (
    <div className={styles.problem}>
      <p role="alert">{explain(error)}</p>
      <button
        type="button"
        className="button"
        disabled={retrying}
        onClick={onRetry}
      >
        Try again
      </button>
    </div>
  )
}
