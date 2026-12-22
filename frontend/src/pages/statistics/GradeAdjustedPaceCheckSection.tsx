import { useId, useState } from 'react'
import {
  useDataCheck,
  type Count,
  type GradeAdjustedPaceCheck,
  type GradeAdjustedRunCheck,
} from '../../api/stats'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  countOf,
  formatChange,
  formatDay,
  formatFactor,
  formatNumber,
  formatPace,
  formatShare,
} from '../../format'
import { Marked } from './RidesCheckSection'
import styles from './statistics.module.css'

/**
 * Our grade-adjusted pace of each run next to Intervals.icu's, and our load
 * from pace on the recorded distance and on the distance with our grade
 * factor next to Intervals.icu's load from pace (spec 8.3 and 8.8).
 *
 * Reported only: the spec asks for no share of them, so there is no verdict
 * on the whole. Which run agrees is decided by the backend; nothing here
 * compares two numbers.
 */
export function GradeAdjustedPaceCheckSection() {
  const headingId = useId()
  const check = useDataCheck()

  return (
    <section aria-labelledby={headingId} className={styles.check}>
      <h3 id={headingId} className={styles.checkHeading}>
        Data check: grade-adjusted pace
      </h3>
      {check.isPending ? (
        <Pending />
      ) : check.isError ? (
        <Problem
          error={check.error}
          retrying={check.isFetching}
          onRetry={() => void check.refetch()}
        />
      ) : (
        <GradeAdjusted check={check.data.grade_adjusted_pace} />
      )}
    </section>
  )
}

/** Whether the server judged any of a run's numbers outside its tolerance. */
const isOutside = (run: GradeAdjustedRunCheck) =>
  run.pace_agrees === false ||
  run.load_on_recorded_distance_agrees === false ||
  run.load_on_graded_distance_agrees === false

function GradeAdjusted({ check }: { check: GradeAdjustedPaceCheck }) {
  const [all, setAll] = useState(false)
  const outside = check.runs.filter(isOutside)
  const paceWithin = `within ${formatShare(check.pace_tolerance_share)}`
  const loadWithin = `within ${formatShare(check.load_tolerance_share)} or ${check.load_tolerance_points} points`

  return (
    <>
      <p className={styles.lede}>
        Each run outdoors is compared with Intervals.icu&apos;s grade-adjusted
        pace: ours is the run&apos;s pace over our grade factor. Paces agree
        within {formatShare(check.pace_tolerance_share)} of
        Intervals.icu&apos;s. Where a run carries Intervals.icu&apos;s load from
        pace, our formula is worked out with the threshold pace Intervals.icu
        recorded on it, on the recorded distance and on the distance with our
        grade factor; loads agree within{' '}
        {formatShare(check.load_tolerance_share)} or{' '}
        {check.load_tolerance_points} points of Intervals.icu&apos;s, whichever
        is more. It is counted, and nothing is asked of it.
      </p>

      <div
        role="group"
        aria-label="Grade-adjusted runs that agree with Intervals.icu"
      >
        <dl className={styles.verdicts}>
          <div className={styles.verdict}>
            <dt>Paces</dt>
            <dd>{agreeing(check.paces, paceWithin, 'pace')}</dd>
          </div>
          <div className={styles.verdict}>
            <dt>Loads on the recorded distance</dt>
            <dd>
              {agreeing(check.loads_on_recorded_distance, loadWithin, 'load')}
            </dd>
          </div>
          <div className={styles.verdict}>
            <dt>Loads on the distance with our factor</dt>
            <dd>
              {agreeing(check.loads_on_graded_distance, loadWithin, 'load')}
            </dd>
          </div>
        </dl>
      </div>

      {check.runs.length === 0 ? (
        <p className={styles.empty}>No run to compare yet.</p>
      ) : (
        <>
          {all || outside.length > 0 ? (
            <div className={styles.tableFrame}>
              <RunsTable
                caption={all ? 'All runs compared' : 'Runs outside a tolerance'}
                within={formatShare(check.pace_tolerance_share)}
                runs={all ? check.runs : outside}
              />
            </div>
          ) : (
            <p className={styles.note}>No run is outside a tolerance.</p>
          )}
          <button
            type="button"
            className={styles.quiet}
            onClick={() => setAll(!all)}
          >
            {all
              ? 'Show only the runs outside a tolerance'
              : `Show all ${countOf(check.runs.length, 'run', 'runs')}`}
          </button>
        </>
      )}
    </>
  )
}

/** How many agree, as the server counted them; none compared says so. */
function agreeing(count: Count, within: string, what: string): string {
  if (count.compared === 0) return `No ${what} compared`
  return `${count.agreeing} of ${count.compared} ${within}`
}

/** What stands in a cell whose number the run does not carry. */
const NONE = 'None'

/** A pace per kilometre, or none. */
const pace = (seconds: number | null) =>
  seconds === null ? NONE : `${formatPace(seconds)}/km`

/** A load, marked when the server says it is outside, or none. */
function Load({
  value,
  agrees,
}: {
  value: number | null
  agrees: boolean | null
}) {
  if (value === null) return NONE
  return <Marked outside={agrees === false}>{formatNumber(value)}</Marked>
}

/**
 * Runs, newest first as they come. The pace difference and the server's
 * verdict on it stand right after the run, the loads last: on a phone what
 * scrolls out of sight should be the detail, not the finding.
 */
function RunsTable({
  caption,
  within,
  runs,
}: {
  caption: string
  within: string
  runs: GradeAdjustedRunCheck[]
}) {
  return (
    <table className={styles.table}>
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">Day</th>
          <th scope="col" className={styles.name}>
            Run
          </th>
          <th scope="col">Pace difference</th>
          <th scope="col">Within {within}</th>
          <th scope="col">Grade factor</th>
          <th scope="col">Ours</th>
          <th scope="col">Intervals.icu</th>
          <th scope="col">Intervals.icu load from pace</th>
          <th scope="col">Load, recorded distance</th>
          <th scope="col">Load, distance with our factor</th>
        </tr>
      </thead>
      <tbody>
        {runs.map((run) => (
          <tr key={run.intervals_id}>
            <th scope="row">{formatDay(run.day)}</th>
            <td className={styles.name}>
              <a
                href={`https://intervals.icu/activities/${encodeURIComponent(run.intervals_id)}`}
                target="_blank"
                rel="noreferrer"
              >
                {run.name ?? 'Untitled run'}
              </a>
            </td>
            <td>
              {run.pace_difference === null ? (
                NONE
              ) : (
                <Marked outside={run.pace_agrees === false}>
                  {formatChange(run.pace_difference)} s/km
                </Marked>
              )}
            </td>
            <td>
              {run.pace_agrees === null ? NONE : run.pace_agrees ? 'Yes' : 'No'}
            </td>
            <td>{formatFactor(run.grade_factor)}</td>
            <td>{pace(run.grade_adjusted_pace)}</td>
            <td>{pace(run.intervals_grade_adjusted_pace)}</td>
            <td>
              {run.intervals_pace_load === null
                ? NONE
                : formatNumber(run.intervals_pace_load)}
            </td>
            <td>
              <Load
                value={run.load_on_recorded_distance}
                agrees={run.load_on_recorded_distance_agrees}
              />
            </td>
            <td>
              <Load
                value={run.load_on_graded_distance}
                agrees={run.load_on_graded_distance_agrees}
              />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
