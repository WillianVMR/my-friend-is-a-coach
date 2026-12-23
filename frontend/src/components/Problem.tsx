import { explain } from '../api/explain'
import { useWords } from '../words/useLanguage'
import { sharedWords } from './sharedWords'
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
  const words = useWords(sharedWords)
  return (
    <div className={styles.problem}>
      <p role="alert">{explain(error)}</p>
      <button
        type="button"
        className="button"
        disabled={retrying}
        onClick={onRetry}
      >
        {words.tryAgain}
      </button>
    </div>
  )
}
