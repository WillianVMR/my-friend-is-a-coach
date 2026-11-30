import { ApiError } from '../api/http'
import styles from './states.module.css'

function explain(error: unknown): string {
  if (error instanceof ApiError) {
    // It is up and it failed: waiting would not help.
    return 'The server answered with an error.'
  }
  return "Can't reach the server. It may still be waking up."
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
