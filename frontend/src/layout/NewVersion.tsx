import { page, useNewVersion } from '../api/version'
import { useWords } from '../words/useLanguage'
import { frameWords } from './frameWords'
import styles from './NewVersion.module.css'

/**
 * Says that a newer version of the application is out, with a button that
 * reloads the page. Nothing reloads by itself: something may be typed.
 *
 * It lies in the blank band above a screen's title, so it covers nothing and
 * moves nothing when it comes. The region is there from the start and empty:
 * a screen reader announces what is put into one, not one that arrives full.
 */
export function NewVersion() {
  const isOut = useNewVersion()
  const words = useWords(frameWords)
  return (
    <div className={isOut ? styles.notice : undefined}>
      <span aria-live="polite">{isOut && words.newVersion}</span>
      {isOut && (
        <button
          type="button"
          className={styles.reload}
          onClick={() => page.reload()}
        >
          {words.reload}
        </button>
      )}
    </div>
  )
}
