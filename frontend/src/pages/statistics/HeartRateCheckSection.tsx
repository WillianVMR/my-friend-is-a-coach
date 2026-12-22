import { useId, useState } from 'react'
import {
  useDataCheck,
  type Count,
  type HeartRateActivityCheck,
  type HeartRateCheck,
  type HeartRateGroup,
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
 * Our heart-rate load of each activity next to Intervals.icu's (spec 8.5 and
 * 8.8).
 *
 * Reported only, like the runs and swims: there is no verdict on the whole.
 * Which activity agrees is decided by the backend; nothing here compares two
 * numbers. Nothing is compared until the athlete chose a weighting, and the
 * weighting itself is never shown here.
 */
export function HeartRateCheckSection() {
  const headingId = useId()
  const check = useDataCheck()

  return (
    <section aria-labelledby={headingId} className={styles.check}>
      <h3 id={headingId} className={styles.checkHeading}>
        Data check: heart-rate load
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
        <HeartRate check={check.data.heart_rate} />
      )}
    </section>
  )
}

/** How each group is called in the table. */
const GROUPS: Record<HeartRateGroup, string> = {
  ride_with_power: 'Ride with power',
  outdoor_ride: 'Outdoor ride',
  run: 'Run',
  swim: 'Swim',
  other: 'Other',
}

/** What stands in for a name the device did not give. */
const UNTITLED: Record<HeartRateGroup, string> = {
  ride_with_power: 'Untitled ride',
  outdoor_ride: 'Untitled ride',
  run: 'Untitled run',
  swim: 'Untitled swim',
  other: 'Untitled activity',
}

function HeartRate({ check }: { check: HeartRateCheck }) {
  const [all, setAll] = useState(false)
  const outside = check.activities.filter((one) => !one.load_agrees)
  const within = `within ${formatShare(check.load_tolerance_share)} or ${check.load_tolerance_points} points`

  return (
    <>
      <p className={styles.lede}>
        Each activity with a heart-rate load of Intervals.icu&apos;s is compared
        with ours, our formula worked out with the LTHR, maximum and resting
        heart rate Intervals.icu recorded on it, so that what is compared is the
        formula. Load agrees within {formatShare(check.load_tolerance_share)} or{' '}
        {check.load_tolerance_points} points of Intervals.icu&apos;s, whichever
        is more. It is counted, and nothing is asked of it.
      </p>
      {!check.weighting_set ? (
        <p className={styles.empty}>
          Nothing is compared until the heart-rate weighting is set under
          Settings.
        </p>
      ) : (
        <>
          {check.activities.length > 0 && (
            <p className={styles.note}>
              {onOtherHeartRates(check.on_other_heart_rates)}
            </p>
          )}

          <div
            role="group"
            aria-label="Heart-rate loads that agree with Intervals.icu"
          >
            <dl className={styles.verdicts}>
              {VERDICTS.map(({ key, label, one }) => (
                <div key={key} className={styles.verdict}>
                  <dt>{label}</dt>
                  <dd>{agreeing(check[key], within, one)}</dd>
                </div>
              ))}
            </dl>
          </div>

          {check.activities.length === 0 ? (
            <p className={styles.empty}>
              No activity with a heart-rate load of Intervals.icu&apos;s to
              compare yet.
            </p>
          ) : (
            <>
              {all || outside.length > 0 ? (
                <div className={styles.tableFrame}>
                  <HeartRateTable
                    caption={
                      all
                        ? 'All heart-rate loads compared'
                        : 'Heart-rate loads outside the tolerance'
                    }
                    activities={all ? check.activities : outside}
                  />
                </div>
              ) : (
                <p className={styles.note}>
                  No activity is outside the tolerance.
                </p>
              )}
              <button
                type="button"
                className={styles.quiet}
                onClick={() => setAll(!all)}
              >
                {all
                  ? 'Show only the activities outside the tolerance'
                  : `Show all ${countOf(check.activities.length, 'activity', 'activities')}`}
              </button>
            </>
          )}
        </>
      )}
    </>
  )
}

/** The groups counted, in the order they are read, and what one of each is called. */
const VERDICTS = [
  {
    key: 'rides_with_power',
    label: 'Rides with power',
    one: 'ride with power',
  },
  { key: 'outdoor_rides', label: 'Outdoor rides', one: 'outdoor ride' },
  { key: 'runs', label: 'Runs', one: 'run' },
  { key: 'swims', label: 'Swims', one: 'swim' },
  { key: 'others', label: 'Other activities', one: 'other activity' },
] as const

/** How many of one group agree, as the server counted them; a group with none says so. */
function agreeing(count: Count, within: string, what: string): string {
  if (count.compared === 0) return `No ${what} compared`
  return `${count.agreeing} of ${count.compared} ${within}`
}

/**
 * How many of the activities compared have a heart-rate load on the other
 * screens worked out with an LTHR or maximum heart rate of the athlete's other
 * than Intervals.icu's. The server counts them; it is said, and judged
 * against nothing.
 */
function onOtherHeartRates(count: number): string {
  if (count === 0) {
    return 'No activity compared uses another LTHR or maximum heart rate of yours.'
  }
  return `${countOf(count, 'activity compared uses', 'activities compared use')} another LTHR or maximum heart rate of yours.`
}

/**
 * Activities, newest first as they come. The difference stands right after
 * the activity, set in bold when the server says it is outside the
 * tolerance, and the kind comes last, as on the other tables: on a phone what
 * scrolls out of sight should be the detail, not the finding.
 */
function HeartRateTable({
  caption,
  activities,
}: {
  caption: string
  activities: HeartRateActivityCheck[]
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
          <th scope="col">Load difference</th>
          <th scope="col">Load</th>
          <th scope="col">Intervals.icu, from heart rate</th>
          <th scope="col">Kind</th>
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
                {one.name ?? UNTITLED[one.group]}
              </a>
            </td>
            <td>
              <Marked outside={!one.load_agrees}>
                {formatChange(one.load_difference)}
              </Marked>
            </td>
            <td>{formatNumber(one.load)}</td>
            <td>{formatNumber(one.intervals_hr_load)}</td>
            <td>{GROUPS[one.group]}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
