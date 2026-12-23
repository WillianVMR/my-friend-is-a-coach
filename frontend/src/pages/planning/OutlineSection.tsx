import { useId } from 'react'
import type { StoredPlan } from '../../api/types'
import { formatDay, formatDays, formatNumber } from '../../format'
import styles from './planning.module.css'
import { SECTIONS, sectionName } from './sections'
import {
  KIND_NAMES,
  laterEventInWords,
  PHASE_NAMES,
  SET_BY_LABEL,
  SET_BY_NAMES,
  standingAlone,
  phaseInWords,
  planEventInWords,
  planMarkerBesideEventSentence,
  planMarkerSentence,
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
          ? `Goal: ${plan.event.name} on ${formatDay(plan.event.day)}.`
          : // A marker goal the plan read with no A event of its own stands in
            // place of an event (step 16 of stage 3, part 2).
            plan.marker !== null
            ? planMarkerSentence(plan.marker)
            : // Never "No event" beside a B or a C event the plan read.
              plan.events.length === 0
              ? 'No event: the plan is eight weeks of base.'
              : 'No A event: the plan is eight weeks of base.'}
      </p>
      {/* Since part 2 of step 17 of stage 3 a plan with an A event may read a
          marker goal too: the server then gives both, and the goal has a line
          of its own after the event's. */}
      {plan.event !== null && plan.marker !== null && (
        <p className={styles.says}>
          {planMarkerBesideEventSentence(plan.marker)}
        </p>
      )}
      {plan.events.length > 0 && (
        <p className={styles.says}>
          Also read: {plan.events.map(planEventInWords).join(', ')}.
        </p>
      )}
      {plan.later_events.map((later) => (
        <p key={later.day} className={styles.says}>
          {laterEventInWords(later)}
        </p>
      ))}

      <h3 id={phasesId} className={styles.subheading}>
        Phases
      </h3>
      <ul aria-labelledby={phasesId} className={styles.phases}>
        {plan.phases.map((phase) => (
          <li key={phase.first_day}>
            <span className={styles.phaseName}>{phaseInWords(phase)}:</span>{' '}
            {formatDays(phase.first_day, phase.last_day)}
            {phase.no_week !== null && (
              <p className={styles.warning}>
                Warning: no week can be built in this phase. {phase.no_week}
              </p>
            )}
          </li>
        ))}
      </ul>

      <div className={styles.tableFrame}>
        <table className={styles.table}>
          <caption>The weeks of the outline</caption>
          <thead>
            <tr>
              <th scope="col">Week of</th>
              <th scope="col">Phase</th>
              <th scope="col">Kind</th>
              <th scope="col">Days planned</th>
              <th scope="col">Target load</th>
              <th scope="col">{SET_BY_LABEL}</th>
              <th scope="col">Generated</th>
            </tr>
          </thead>
          <tbody>
            {plan.weeks.map((week) => (
              <tr
                key={week.week_start}
                className={week.generated ? styles.generated : undefined}
              >
                <th scope="row">{formatDay(week.week_start)}</th>
                <td>{PHASE_NAMES[week.phase]}</td>
                <td>{KIND_NAMES[week.kind]}</td>
                <td>{week.planned_days}</td>
                <td>{formatNumber(week.target_load)}</td>
                <td>{standingAlone(SET_BY_NAMES[week.set_by])}</td>
                <td>{week.generated ? 'Yes' : 'No'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
