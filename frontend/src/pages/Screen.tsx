import type { ReactNode } from 'react'
import styles from './Screen.module.css'

/** A screen with nothing on it yet: its name and what will be here. */
export function Screen({
  title,
  children,
}: {
  title: string
  children: ReactNode
}) {
  return (
    <section>
      <h1 className={styles.title}>{title}</h1>
      <p className={styles.empty}>{children}</p>
    </section>
  )
}
