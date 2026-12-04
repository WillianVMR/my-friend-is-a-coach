import { useId } from 'react'
import type { PlanMethodology, StoredPlan } from '../../api/types'
import {
  formatDay,
  formatHeartRate,
  formatNumber,
  formatWatts,
} from '../../format'
import styles from './planning.module.css'

/**
 * What the newest plan was made from, as its copy of the inputs holds it
 * (spec 6): the day, the methodology, the thresholds, the reference load and
 * the fitness. Loads are written as the other screens write a load, fitness
 * as Statistics does.
 */
export function MadeFromSection({ plan }: { plan: StoredPlan }) {
  const headingId = useId()
  const { made_from: from } = plan
  const figures = [
    { name: 'Made on', value: formatDay(plan.made_on) },
    { name: 'Methodology', value: methodologyInWords(plan.methodology) },
    { name: 'FTP', value: formatWatts(from.ftp) },
    {
      name: 'LTHR',
      value: from.lthr === null ? 'None' : formatHeartRate(from.lthr),
    },
    { name: 'Reference load', value: formatNumber(from.reference_load) },
    {
      name: 'Fitness',
      value:
        from.series_last_day === null
          ? formatNumber(from.fitness)
          : `${formatNumber(from.fitness)} on ${formatDay(from.series_last_day)}`,
    },
  ]

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        Made from
      </h2>
      <div role="group" aria-label="What the plan was made from">
        <dl className={styles.madeFrom}>
          {figures.map(({ name, value }) => (
            <div key={name} className={styles.madeFromRow}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  )
}

/** The methodology by its name, or by its id once it is no longer installed. */
function methodologyInWords(methodology: PlanMethodology): string {
  if (!methodology.installed || methodology.name === null) {
    return `${methodology.id}. It is no longer installed.`
  }
  return methodology.changed
    ? `${methodology.name}. Its file has changed since the plan was made.`
    : methodology.name
}
