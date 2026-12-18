import { useId } from 'react'
import { useAdaptationPlanning } from '../../api/adaptation'
import type {
  MadeFromAdaptation,
  PlanMethodology,
  StoredPlan,
} from '../../api/types'
import {
  formatDateTime,
  formatDay,
  formatHeartRate,
  formatNumber,
  formatPace,
  formatWatts,
} from '../../format'
import styles from './planning.module.css'
import own from './report.module.css'
import { levelsInWords, templateNamer } from './reportWords'
import { MADE_FOR_DISTANCE } from './words'

/**
 * What the newest plan was made from, as its copy of the inputs holds it
 * (spec 6): the day, the methodology, the thresholds as the week holds them
 * (those of the newest "Apply thresholds" not reverted, else the plan's), the
 * reference load, the fitness before the plan's week and the last day of the
 * series of the plan's sports when the plan was made. Loads are written as the
 * other screens write a load, fitness as Statistics does. When the server says
 * the thresholds were applied, one sentence under the list says so; the screen
 * compares nothing.
 *
 * Under them, what the weekly rules changed in the plan, each with its rule's
 * sentence, and the report Generate confirmed (stage 4 step 7); nothing for a
 * plan made before that step.
 */
export function MadeFromSection({ plan }: { plan: StoredPlan }) {
  const headingId = useId()
  const { made_from: from } = plan
  const bikeAlone = from.threshold_pace === null && from.css === null
  const figures = [
    { name: 'Made on', value: formatDay(plan.made_on) },
    { name: 'Methodology', value: methodologyInWords(plan.methodology) },
    // The week's thresholds of the plan's sports: the bike's FTP and LTHR
    // when the plan has an FTP, the run's threshold pace and the swim's CSS when it
    // holds them. A row is chosen by whether the server gave a value.
    ...(from.ftp === null
      ? []
      : [
          { name: 'FTP', value: formatWatts(from.ftp) },
          {
            name: 'LTHR',
            value: from.lthr === null ? 'None' : formatHeartRate(from.lthr),
          },
        ]),
    ...(from.threshold_pace === null
      ? []
      : [
          {
            name: 'Threshold pace',
            value: `${formatPace(from.threshold_pace)}/km`,
          },
        ]),
    ...(from.css === null
      ? []
      : [{ name: 'CSS', value: `${formatPace(from.css)}/100 m` }]),
    // The run's LTHR, which only a run's heart rate ceiling reads, when the
    // week's thresholds hold it (the Norwegian step of stage 3).
    ...(from.run_lthr === null
      ? []
      : [{ name: "Run's LTHR", value: formatHeartRate(from.run_lthr) }]),
    { name: 'Reference load', value: formatNumber(from.reference_load) },
    // The fitness on the Sunday before the plan's week, as the server worked
    // it out; the series' last day is another day, said on its own row.
    { name: 'Fitness before the week', value: formatNumber(from.fitness) },
    {
      // The series of the plan's sports added up; a bike plan's is the bike's.
      name: bikeAlone ? 'Bike series up to' : 'Series up to',
      value:
        from.series_last_day === null
          ? 'No series'
          : formatDay(from.series_last_day),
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
      {/* The format whose key sessions the plan took, as the server says it. */}
      {from.distance !== null && (
        <p className={styles.madeFromApplied}>
          {MADE_FOR_DISTANCE[from.distance]}
        </p>
      )}
      {from.thresholds_applied && (
        <p className={styles.madeFromApplied}>
          The thresholds are the ones applied to this week since the plan was
          made.
        </p>
      )}
      {from.adaptation !== null && (
        <RulesChanged adaptation={from.adaptation} />
      )}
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

/**
 * What the weekly rules did to the plan: the report it was confirmed from,
 * when Generate was sent one, then each change with its rule's sentence. A
 * template is named as the report above names it: the title of a session of
 * the report shown that it made, else its id.
 */
function RulesChanged({ adaptation }: { adaptation: MadeFromAdaptation }) {
  const shown = useAdaptationPlanning().data?.report ?? null
  const nameOf = templateNamer(shown?.sessions ?? [])
  const { report, changes } = adaptation
  return (
    <div>
      <h3 className={own.subheading}>The weekly rules</h3>
      {report !== null && (
        <p className={styles.says}>
          Confirmed from the report of the week of{' '}
          {formatDay(report.week_start)}, written{' '}
          {formatDateTime(report.made_at)}.
        </p>
      )}
      {changes.length === 0 ? (
        <p className={styles.says}>They changed nothing in this plan.</p>
      ) : (
        <ul className={own.changes}>
          {changes.map((one) =>
            one.part === 'basis' ? (
              <li key="basis">{one.sentence}</li>
            ) : (
              <li key={one.template_id}>
                <span className={own.what}>
                  {levelsInWords(nameOf(one.template_id), one)}
                </span>{' '}
                {one.sentence}
              </li>
            ),
          )}
        </ul>
      )}
    </div>
  )
}
