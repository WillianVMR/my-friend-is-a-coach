import { useId } from 'react'
import type { StoredPlan } from '../../api/types'
import { formatDay, formatDays, formatNumber } from '../../format'
import { useWords } from '../../words/useLanguage'
import { outlineWords } from './outlineWords'
import { phaseWords, planWords, setByWords, weekKindWords } from './planWords'
import styles from './planning.module.css'
import { SECTIONS, sectionName } from './sections'
import { weekFigureWords } from './weekWords'
import {
  laterEventInWordsNow,
  phaseInWordsNow,
  planEventInWordsNow,
  planMarkerBesideEventSentenceNow,
  planMarkerSentenceNow,
  standingAlone,
} from './words'

/**
 * The outline of the newest plan (spec 4.2 and 10.2): its goal, an event,
 * a marker goal or both, the later A events it does not plan yet, its phases, each with its focus when it has one, and a table
 * of its weeks, as the server stored them. There is no chart of it yet
 * (decided by the athlete on 2026-12-04).
 */
export function OutlineSection({ plan }: { plan: StoredPlan }) {
  const headingId = useId()
  const phasesId = useId()
  const words = useWords(outlineWords)
  const figures = useWords(weekFigureWords)
  const { setBy } = useWords(planWords)
  const phases = useWords(phaseWords)
  const kinds = useWords(weekKindWords)
  const setters = useWords(setByWords)

  return (
    <section
      id={SECTIONS.outline.id}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('outline')}
      </h2>
      <p className={styles.says}>
        {plan.event !== null
          ? words.goal(plan.event.name, plan.event.day)
          : // A marker goal the plan read with no A event of its own stands in
            // place of an event (step 16 of stage 3, part 2).
            plan.marker !== null
            ? planMarkerSentenceNow(plan.marker)
            : // Never "No event" beside a B or a C event the plan read.
              plan.events.length === 0
              ? words.noEvent
              : words.noAEvent}
      </p>
      {/* Since part 2 of step 17 of stage 3 a plan with an A event may read a
          marker goal too: the server then gives both, and the goal has a line
          of its own after the event's. */}
      {plan.event !== null && plan.marker !== null && (
        <p className={styles.says}>
          {planMarkerBesideEventSentenceNow(plan.marker)}
        </p>
      )}
      {plan.events.length > 0 && (
        <p className={styles.says}>
          {words.alsoRead(plan.events.map(planEventInWordsNow))}
        </p>
      )}
      {plan.later_events.map((later) => (
        <p key={later.day} className={styles.says}>
          {laterEventInWordsNow(later)}
        </p>
      ))}

      <h3 id={phasesId} className={styles.subheading}>
        {words.phases}
      </h3>
      <ul aria-labelledby={phasesId} className={styles.phases}>
        {plan.phases.map((phase) => (
          <li key={phase.first_day}>
            <span className={styles.phaseName}>
              {words.phase(phaseInWordsNow(phase))}
            </span>{' '}
            {formatDays(phase.first_day, phase.last_day)}
            {phase.no_week !== null && (
              <p className={styles.warning}>{words.noWeek(phase.no_week)}</p>
            )}
          </li>
        ))}
      </ul>

      <div className={styles.tableFrame}>
        <table className={styles.table}>
          <caption>{words.weeks}</caption>
          <thead>
            <tr>
              <th scope="col">{words.weekOf}</th>
              <th scope="col">{figures.phase}</th>
              <th scope="col">{figures.kind}</th>
              <th scope="col">{words.daysPlanned}</th>
              <th scope="col">{figures.targetLoad}</th>
              <th scope="col">{setBy}</th>
              <th scope="col">{words.generated}</th>
            </tr>
          </thead>
          <tbody>
            {plan.weeks.map((week) => (
              <tr
                key={week.week_start}
                className={week.generated ? styles.generated : undefined}
              >
                <th scope="row">{formatDay(week.week_start)}</th>
                <td>{phases[week.phase]}</td>
                <td>{kinds[week.kind]}</td>
                <td>{week.planned_days}</td>
                <td>{formatNumber(week.target_load)}</td>
                <td>{standingAlone(setters[week.set_by])}</td>
                <td>{week.generated ? words.yes : words.no}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
