import { useId, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { CalendarWeek, WeekPlanned, WeekSummary } from '../../api/calendar'
import { formatDay, formatHours, formatNumber } from '../../format'
import { frameWords } from '../../layout/frameWords'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import styles from './calendar.module.css'
import { Intensity } from './Intensity'
import { sharedCalendarWords } from './sharedCalendarWords'
import { summaryWords } from './summaryWords'

/** Shown where the daily series has no day in the week. */
const OPEN = '–'

interface Figure {
  name: string
  value: string
  /** A word on the load, not a sum of its own: a list gives it its own line. */
  aside?: boolean
}

/**
 * What a week adds up to: its activities that count, their time and load, and
 * where fitness, fatigue and form stood at its end (spec 4.1).
 *
 * Every number is the server's. Fitness, fatigue and form are of the week's
 * last day; in a week that is not over they are of the last day the series
 * reaches, and that day is named.
 *
 * A week with no activity that the series does not reach, one to come or one
 * from before the history, has nothing to add up and says only that.
 *
 * A week that was generated (step 12) shows its planned sessions, time and
 * load beside the done ones, as two sides, Planned and Done, each with its
 * own name, and under them the planned time in the three zones. A week
 * nobody generated shows what it showed before anything could be planned.
 *
 * A generated week with warnings, the rules its newest change left broken or,
 * with no change, those Generate stored for a load typed above the most,
 * says so in one sentence with the way to Planning, where they are listed
 * (step 12 of stage 3). It counts nothing and lists nothing.
 */
export function Summary({
  week,
  ruleAbove = false,
}: {
  week: CalendarWeek
  /** The phone's week says the broken rule above its days, so not here again. */
  ruleAbove?: boolean
}) {
  const words = useWords(summaryWords)
  const shared = useWords(sharedCalendarWords)
  const { summary, planned } = week
  const nothing = summary.activities === 0 && summary.as_of === null

  return (
    <div
      role="group"
      aria-label={words.weekOf(formatDay(week.first_day))}
      className={styles.summary}
    >
      {planned === null ? (
        nothing ? (
          <p className={styles.none}>{shared.noActivity}</p>
        ) : (
          <>
            <Figures figures={[...done(summary), ...standing(summary)]} />
            <AsOf week={week} />
          </>
        )
      ) : (
        <>
          <div className={styles.sides}>
            <Side name={words.plannedSide}>
              <Figures figures={plannedFigures(planned)} />
            </Side>
            <Side name={words.doneSide}>
              {nothing ? (
                <p className={styles.none}>{shared.noActivity}</p>
              ) : (
                <Figures figures={done(summary)} />
              )}
            </Side>
          </div>
          {!nothing && (
            <>
              <Figures figures={standing(summary)} standing />
              <AsOf week={week} />
            </>
          )}
          {planned.intensity !== null && (
            <Intensity intensity={planned.intensity} />
          )}
          {!ruleAbove && <BreaksARule week={week} />}
        </>
      )}
    </div>
  )
}

/** That a generated week breaks a rule, and the way to where it is listed. */
export function BreaksARule({ week }: { week: CalendarWeek }) {
  const words = useWords(summaryWords)
  const { planning } = useWords(frameWords)
  return week.planned !== null && week.planned.warnings.length > 0 ? (
    <p className={styles.breaks}>
      {words.breaksARule} <Link to="/planning">{words.seeIt(planning)}</Link>
    </p>
  ) : null
}

/** The planned side: how many sessions, their time and their load. */
function plannedFigures(planned: WeekPlanned): Figure[] {
  const words = wordsNow(summaryWords)
  return [
    { name: words.sessions, value: String(planned.sessions) },
    { name: words.time, value: formatHours(planned.seconds) },
    { name: words.load, value: formatNumber(planned.load) },
  ]
}

/** What was done: the activities that count, their time and load, and whose loads. */
function done({ load_sources, ...summary }: WeekSummary): Figure[] {
  const words = wordsNow(summaryWords)
  return [
    { name: words.activities, value: String(summary.activities) },
    { name: words.time, value: formatHours(summary.seconds) },
    { name: words.load, value: formatNumber(summary.load) },
    {
      // The loads our own formulas produced; the others are Intervals.icu's.
      name: words.workedOutHere,
      value: words.ofAll(load_sources.ours, load_sources.total),
      aside: true,
    },
  ]
}

/** Where fitness, fatigue and form stood. */
function standing(summary: WeekSummary): Figure[] {
  const words = wordsNow(summaryWords)
  const value = (number: number | null) =>
    number === null ? OPEN : formatNumber(number)
  return [
    { name: words.fitness, value: value(summary.fitness) },
    { name: words.fatigue, value: value(summary.fatigue) },
    { name: words.form, value: value(summary.form) },
  ]
}

function Figures({
  figures,
  standing = false,
}: {
  figures: Figure[]
  /** Fitness, fatigue and form under the two sides of a planned week. */
  standing?: boolean
}) {
  return (
    <dl
      className={standing ? `${styles.sums} ${styles.standing}` : styles.sums}
    >
      {figures.map(({ name, value, aside }) => (
        <div key={name} className={aside ? styles.sumAside : styles.sum}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}

/** One side of a planned week, named so that a screen reader hears which. */
function Side({ name, children }: { name: string; children: ReactNode }) {
  const id = useId()
  return (
    <div role="group" aria-labelledby={id} className={styles.side}>
      <p id={id} className={styles.sideName}>
        {name}
      </p>
      {children}
    </div>
  )
}

/** The day fitness, fatigue and form are of, in a week that is not over. */
function AsOf({ week }: { week: CalendarWeek }) {
  const words = useWords(summaryWords)
  const { as_of } = week.summary
  return as_of !== null && as_of !== week.last_day ? (
    <p className={styles.asOf}>{words.asOf(formatDay(as_of))}</p>
  ) : null
}
