import { explain } from '../api/explain'
import styles from './states.module.css'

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
