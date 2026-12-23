import { useId } from 'react'
import type {
  MadeFromAdaptation,
  PlanMethodology,
  StoredPlan,
} from '../../api/types'
import {
  formatDay,
  formatHeartRate,
  formatNumber,
  formatPace,
  formatWatts,
} from '../../format'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { plannedSessionWords } from '../calendar/plannedSessionWords'
import { madeFromWords } from './madeFromWords'
import styles from './planning.module.css'
import { madeForDistanceWords } from './planWords'
import { SECTIONS, sectionName } from './sections'
import own from './report.module.css'
import { levelsInWordsNow } from './reportWords'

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
  const words = useWords(madeFromWords)
  const { thresholdPace } = useWords(plannedSessionWords)
  const distances = useWords(madeForDistanceWords)
  const { made_from: from } = plan
  const bikeAlone = from.threshold_pace === null && from.css === null
  const figures = [
    { name: words.madeOn, value: formatDay(plan.made_on) },
    { name: words.methodology, value: methodologyInWords(plan.methodology) },
    // The week's thresholds of the plan's sports: the bike's FTP and LTHR
    // when the plan has an FTP, the run's threshold pace and the swim's CSS when it
    // holds them. A row is chosen by whether the server gave a value.
    ...(from.ftp === null
      ? []
      : [
          { name: 'FTP', value: formatWatts(from.ftp) },
          {
            name: 'LTHR',
            value:
              from.lthr === null ? words.noLthr : formatHeartRate(from.lthr),
          },
        ]),
    ...(from.threshold_pace === null
      ? []
      : [
          {
            name: thresholdPace,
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
      : [{ name: words.runLthr, value: formatHeartRate(from.run_lthr) }]),
    { name: words.referenceLoad, value: formatNumber(from.reference_load) },
    // The fitness on the Sunday before the plan's week, as the server worked
    // it out; the series' last day is another day, said on its own row.
    { name: words.fitnessBefore, value: formatNumber(from.fitness) },
    {
      // The series of the plan's sports added up; a bike plan's is the bike's.
      name: bikeAlone ? words.bikeSeriesUpTo : words.seriesUpTo,
      value:
        from.series_last_day === null
          ? words.noSeries
          : formatDay(from.series_last_day),
    },
  ]

  return (
    <section
      id={SECTIONS['made-from'].id}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('made-from')}
      </h2>
      <div role="group" aria-label={words.whatFrom}>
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
        <p className={styles.madeFromApplied}>{distances[from.distance]}</p>
      )}
      {from.thresholds_applied && (
        <p className={styles.madeFromApplied}>{words.thresholdsApplied}</p>
      )}
      {from.adaptation !== null && (
        <RulesChanged adaptation={from.adaptation} />
      )}
    </section>
  )
}

/** The methodology by its name, or by its id once it is no longer installed. */
function methodologyInWords(methodology: PlanMethodology): string {
  const words = wordsNow(madeFromWords)
  if (!methodology.installed || methodology.name === null) {
    return words.notInstalled(methodology.id)
  }
  return methodology.changed
    ? words.fileChanged(methodology.name)
    : methodology.name
}

/**
 * What the weekly rules did to the plan: the report it was confirmed from,
 * when Generate was sent one, then each change with its rule's sentence. A
 * template is named by the server's name for it, else by its id.
 */
function RulesChanged({ adaptation }: { adaptation: MadeFromAdaptation }) {
  const words = useWords(madeFromWords)
  const { report, changes } = adaptation
  return (
    <div>
      <h3 className={own.subheading}>{words.weeklyRules}</h3>
      {report !== null && (
        <p className={styles.says}>
          {words.confirmedFrom(report.week_start, report.made_at)}
        </p>
      )}
      {changes.length === 0 ? (
        <p className={styles.says}>{words.changedNothing}</p>
      ) : (
        <ul className={own.changes}>
          {changes.map((one) =>
            one.part === 'basis' ? (
              <li key="basis">{one.sentence}</li>
            ) : (
              <li key={one.template_id}>
                <span className={own.what}>{levelsInWordsNow(one)}</span>{' '}
                {one.sentence}
              </li>
            ),
          )}
        </ul>
      )}
    </div>
  )
}
