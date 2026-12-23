import { useWaking } from '../api/wake'
import { useWords } from '../words/useLanguage'
import { sharedWords } from './sharedWords'
import styles from './states.module.css'

/** Shown while an answer is on its way. Says so when the server has to wake up first (spec 5.4). */
export function Pending() {
  const waking = useWaking()
  const words = useWords(sharedWords)
  return (
    <p role="status" className={styles.pending}>
      {waking ? words.waking : words.loading}
    </p>
  )
}
