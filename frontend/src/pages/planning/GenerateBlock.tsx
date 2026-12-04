import { useId } from 'react'
import { Link } from 'react-router'
import type { MissingCase, NextWeek, Plan } from '../../api/types'
import { formatDay } from '../../format'
import type { SectionId } from '../settings/sections'
import styles from './planning.module.css'

/** The section of Settings where each thing that is missing is put right. */
const WHERE: Record<MissingCase, SectionId> = {
  stale_sync: 'intervals',
  no_ftp: 'thresholds',
  no_lthr: 'thresholds',
  no_window: 'availability',
  no_methodology: 'methodology',
}

/**
 * Which week Generate makes, and either what still stands in its way, each
 * in the server's sentence, or the button that makes it.
 */
export function GenerateBlock({ plan, next }: { plan: Plan; next: NextWeek }) {
  const headingId = useId()
  const week = `the week of ${formatDay(next.week_start)} to ${formatDay(next.week_end)}`

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        Generate
      </h2>
      <p className={styles.says}>Generate makes {week}.</p>
      {plan.missing.length > 0 ? (
        <>
          <p className={styles.says}>Before a week can be generated:</p>
          <ul className={styles.missing}>
            {plan.missing.map((one) => (
              <li key={one.case}>
                <Link to={`/settings#${WHERE[one.case]}`}>{one.sentence}</Link>
              </li>
            ))}
          </ul>
        </>
      ) : (
        <>
          {next.planned && (
            <p className={styles.says}>That week is already planned.</p>
          )}
          <button type="button" className={`button ${styles.generate}`}>
            {next.planned ? 'Generate again' : 'Generate'}
          </button>
        </>
      )}
    </section>
  )
}
