import styles from './settings.module.css'

/**
 * The end of a name that only a screen reader says, inside an entry of words.
 * A space before it stands outside the hidden part, or the name runs together.
 */
export function unseen(end: string) {
  return <span className={styles.unseen}>{end}</span>
}
