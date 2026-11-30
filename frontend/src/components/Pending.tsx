import { useWaking } from '../api/wake'
import styles from './states.module.css'

/** Shown while an answer is on its way. Says so when the server has to wake up first (spec 5.4). */
export function Pending() {
  const waking = useWaking()
  return (
    <p role="status" className={styles.pending}>
      {waking
        ? 'Waking the server up. This can take about a minute.'
        : 'Loading\u2026'}
    </p>
  )
}
