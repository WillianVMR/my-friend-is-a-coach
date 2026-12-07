import { useId, useState } from 'react'
import {
  useDataCheck,
  type Count,
  type PacedActivityCheck,
  type RunsAndSwimsCheck,
} from '../../api/stats'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  countOf,
  formatChange,
  formatDay,
  formatNumber,
  formatShare,
} from '../../format'
import { Marked } from './RidesCheckSection'
import styles from './statistics.module.css'

/**
 * Our load of each run and swim next to Intervals.icu's load from pace
 * (spec 8.5 and 8.8).
 *
 * Reported only: the spec asks for no share of them, so there is no verdict
 * on the whole. Which activity agrees is decided by the backend; nothing
 * here compares two numbers.
 */
export function RunsAndSwimsCheckSection() {
  const headingId = useId()
  const check = useDataCheck()

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        Data check: runs and swims
      </h2>
      {check.isPending ? (
        <Pending />
      ) : check.isError ? (
        <Problem
          error={check.error}
          retrying={check.isFetching}
          onRetry={() => void check.refetch()}
        />
      ) : (
        <RunsAndSwims check={check.data.runs_and_swims} />
      )}
    </section>
  )
}

const SPORTS = { run: 'Run', swim: 'Swim' } as const

function RunsAndSwims({ check }: { check: RunsAndSwimsCheck }) {
  const [all, setAll] = useState(false)
  const outside = check.activities.filter((one) => !one.load_agrees)
  const within = `within ${formatShare(check.load_tolerance_share)} or ${check.load_tolerance_points} points`

  return (
    <>
      <p className={styles.lede}>
        Each run and swim is compared with Intervals.icu&apos;s load from pace,
        our formula worked out with the threshold pace Intervals.icu recorded on
        it, so that what is compared is the formula. Load agrees within{' '}
        {formatShare(check.load_tolerance_share)} or{' '}
        {check.load_tolerance_points} points of Intervals.icu&apos;s, whichever
        is more. It is counted, and nothing is asked of it.
      </p>
      <p className={styles.note}>
        Intervals.icu&apos;s training load for runs and swims is worked out from
        heart rate, a different formula, so it is not what is compared here.
      </p>
      {check.activities.length > 0 && (
        <p className={styles.note}>
          {onAnotherThreshold(check.on_another_threshold)}
        </p>
      )}

      <div
        role="group"
        aria-label="Runs and swims that agree with Intervals.icu"
      >
        <dl className={styles.verdicts}>
          <div className={styles.verdict}>
            <dt>Runs</dt>
            <dd>{agreeing(check.runs, within, 'run')}</dd>
          </div>
          <div className={styles.verdict}>
            <dt>Swims</dt>
            <dd>{agreeing(check.swims, within, 'swim')}</dd>
          </div>
        </dl>
      </div>

      {check.activities.length === 0 ? (
        <p className={styles.empty}>No run or swim to compare yet.</p>
      ) : (
        <>
          {all || outside.length > 0 ? (
            <div className={styles.tableFrame}>
              <PacedTable
                caption={
                  all
                    ? 'All runs and swims compared'
                    : 'Runs and swims outside the tolerance'
                }
                activities={all ? check.activities : outside}
              />
            </div>
          ) : (
            <p className={styles.note}>
              No run or swim is outside the tolerance.
            </p>
          )}
          <button
            type="button"
            className={styles.quiet}
            onClick={() => setAll(!all)}
          >
            {all
              ? 'Show only the runs and swims outside the tolerance'
              : `Show all ${countOf(check.activities.length, 'run or swim', 'runs and swims')}`}
          </button>
        </>
      )}
    </>
  )
}

/** How many of one sport agree, as the server counted them; a sport with none says so. */
function agreeing(count: Count, within: string, sport: string): string {
  if (count.compared === 0) return `No ${sport} compared`
  return `${count.agreeing} of ${count.compared} ${within}`
}

/**
 * How many of the runs and swims compared have a load on the other screens
 * worked out with a threshold pace or CSS of the athlete's other than
 * Intervals.icu's. The server counts them; it is said, and judged against
 * nothing.
 */
function onAnotherThreshold(count: number): string {
  if (count === 0) {
    return 'No run or swim compared uses another threshold pace or CSS of yours.'
  }
  return `${countOf(count, 'run or swim compared uses', 'runs and swims compared use')} another threshold pace or CSS of yours on the other screens.`
}

/**
 * Runs and swims, newest first as they come. The difference and the verdict
 * stand before the values they come from, as on the rides' table: on a phone
 * what scrolls out of sight should be the detail, not the finding.
 */
function PacedTable({
  caption,
  activities,
}: {
  caption: string
  activities: PacedActivityCheck[]
}) {
  return (
    <table className={styles.table}>
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">Day</th>
          <th scope="col" className={styles.name}>
            Activity
          </th>
          <th scope="col">Sport</th>
          <th scope="col">Load difference</th>
          <th scope="col">Agrees</th>
          <th scope="col">Load</th>
          <th scope="col">Intervals.icu, from pace</th>
        </tr>
      </thead>
      <tbody>
        {activities.map((one) => (
          <tr key={one.intervals_id}>
            <th scope="row">{formatDay(one.day)}</th>
            <td className={styles.name}>
              <a
                href={`https://intervals.icu/activities/${encodeURIComponent(one.intervals_id)}`}
                target="_blank"
                rel="noreferrer"
              >
                {one.name ?? `Untitled ${one.sport}`}
              </a>
            </td>
            <td>{SPORTS[one.sport]}</td>
            <td>
              <Marked outside={!one.load_agrees}>
                {formatChange(one.load_difference)}
              </Marked>
            </td>
            <td>{one.load_agrees ? 'Yes' : 'No'}</td>
            <td>{formatNumber(one.load)}</td>
            <td>{formatNumber(one.intervals_pace_load)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
