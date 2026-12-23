import { useId } from 'react'
import { Link, useParams } from 'react-router'
import {
  useActivity,
  type ActivityCopy,
  type ActivityDetail,
  type FlaggedStretch,
} from '../api/activities'
import { Pending } from '../components/Pending'
import { Problem } from '../components/Problem'
import {
  formatActivityType,
  formatClock,
  formatDay,
  formatDistance,
  formatDuration,
  formatHeartRate,
  formatNumber,
  formatPace,
  formatTimeOfDay,
  formatWatts,
  formatWeekday,
} from '../format'
import { AskAboutThis } from '../layout/coach/AskAboutThis'
import styles from './calendar/activity.module.css'
import { UNPLANNED } from './calendar/match'
import { PlannedAs } from './calendar/Matched'
import own from './calendar/planned.module.css'
import { WhichCounts } from './calendar/WhichCounts'
import titles from './Screen.module.css'

/**
 * One completed activity (spec 4.1): what it was, its numbers, and the other
 * recordings of the same workout.
 *
 * It belongs to the Calendar, which leads here from a card and stays marked in
 * the navigation. The way back names the activity's day, so it returns to the
 * month on a wide screen and to the week on a phone.
 *
 * Every number is the server's. A number of ours has Intervals.icu's beside
 * it where both exist; whether the two agree is the Statistics screen's to
 * say.
 */
export function ActivityPage() {
  const { id = '' } = useParams()
  const asked = useActivity(id)

  return (
    <>
      <p className={styles.back}>
        <Link
          to={
            asked.data
              ? { pathname: '/calendar', search: `?day=${asked.data.day}` }
              : '/calendar'
          }
        >
          <span aria-hidden="true">{'‹'} </span>
          Back to the calendar
        </Link>
      </p>
      {asked.isPending ? (
        <>
          <h1 className={titles.title}>Activity</h1>
          <Pending />
        </>
      ) : asked.isError ? (
        <>
          <h1 className={titles.title}>Activity</h1>
          <Problem
            error={asked.error}
            retrying={asked.isFetching}
            onRetry={() => void asked.refetch()}
          />
        </>
      ) : (
        <Detail activity={asked.data} />
      )}
    </>
  )
}

/** The words that stand in for a title the device did not give. */
const UNTITLED = 'Untitled'

/** A stretch a stream check flagged (spec 7.4): what was wrong, and when. */
function whatWasFlagged({
  kind,
  start_seconds: start,
  end_seconds: end,
}: FlaggedStretch): string {
  const when =
    start === end
      ? `at ${formatClock(start)}`
      : `from ${formatClock(start)} to ${formatClock(end)}`
  if (kind === 'power_spike') return `Power too high to be real ${when}.`
  if (kind === 'hr_dropout') return `No heart rate was read ${when}.`
  return `Nothing was recorded ${when}, while the distance went on.`
}

/** What a flagged stretch is left out of, as the server says. */
function whatFollows({ left_out_of: leftOutOf }: FlaggedStretch): string {
  return leftOutOf.includes('power_curve')
    ? 'Left out of the power curve, where it counts as no power.'
    : 'Only marked: no number of ours depends on it yet.'
}

function Detail({ activity }: { activity: ActivityDetail }) {
  const othersId = useId()
  const flaggedId = useId()
  const what = [
    formatActivityType(activity.type),
    `${formatWeekday(activity.day)} ${formatDay(activity.day)}, ${formatTimeOfDay(activity.start_time, activity.timezone)}`,
    activity.indoor === null ? null : activity.indoor ? 'Indoor' : 'Outdoor',
    activity.device,
  ]
    .filter((part) => part !== null)
    .join(' · ')

  return (
    <>
      <h1 className={titles.title}>{activity.name ?? UNTITLED}</h1>
      <p className={styles.what}>{what}</p>
      <AskAboutThis
        workout={{
          kind: 'activity',
          id: activity.id,
          day: activity.day,
          title: activity.name ?? UNTITLED,
        }}
        paragraph={styles.ask}
      />
      {/* No planned session it carried out, as the server says (spec 13.1). */}
      {activity.unplanned && (
        <p className={own.marks}>
          <span>{UNPLANNED}</span>
        </p>
      )}
      {!activity.counts && (
        <p role="note" className={styles.setAside}>
          Not counted: another recording of this workout is.
        </p>
      )}

      <div role="group" aria-label="Numbers" className={styles.section}>
        <dl className={styles.numbers}>
          {numbersOf(activity).map(({ name, value, theirs, theirsAs }) => (
            <div key={name} className={styles.number}>
              <dt>{name}</dt>
              <dd>
                {value}
                {theirs !== undefined && (
                  <>
                    {' '}
                    <span className={styles.theirs}>
                      ({theirsAs ?? 'Intervals.icu'} {theirs})
                    </span>
                  </>
                )}
              </dd>
            </div>
          ))}
        </dl>
        {loadsOnTwoFtps(activity) && (
          <p className={styles.note}>
            Intervals.icu worked its load out with its own FTP, so the two loads
            differ where the FTPs do.
          </p>
        )}
        {paceLoadNotCounted(activity) && (
          <p className={styles.note}>
            {activity.sport === 'swim'
              ? 'Our load from pace is not counted until your own CSS holds on this day. Set it under Settings.'
              : 'Our load from pace is not counted until your own threshold pace holds on this day. Set it under Settings.'}
          </p>
        )}
        {activity.hr_load_counts === false && (
          <p className={styles.note}>
            Our load from heart rate is not counted until your own LTHR and
            maximum heart rate hold on this day. Set them under Settings.
          </p>
        )}
        {loadsOnTwoPaces(activity) && (
          <p className={styles.note}>
            {activity.sport === 'swim'
              ? 'Intervals.icu worked its load from pace out with its own CSS, so the two loads differ where the two CSS values do.'
              : 'Intervals.icu worked its load from pace out with its own threshold pace, so the two loads differ where the threshold paces do.'}
          </p>
        )}
      </div>

      {/* The planned session it carried out (spec 13.1); nothing when none. */}
      {activity.planned !== null && <PlannedAs planned={activity.planned} />}

      {activity.flags.length > 0 && (
        <section aria-labelledby={flaggedId} className={styles.section}>
          <h2 id={flaggedId} className={styles.heading}>
            Flagged in the recording
          </h2>
          <p className={styles.said}>
            A check does not trust what was recorded here. Times are counted
            from the start of the recording.
          </p>
          <ul className={styles.flags}>
            {activity.flags.map((flag) => (
              <li key={`${flag.kind} ${flag.start_seconds}`}>
                {whatWasFlagged(flag)} {whatFollows(flag)}
              </li>
            ))}
          </ul>
        </section>
      )}

      {activity.copies.length > 0 && (
        <section aria-labelledby={othersId} className={styles.section}>
          <h2 id={othersId} className={styles.heading}>
            Other recordings of this workout
          </h2>
          <ul className={styles.others}>
            {activity.copies.map((copy) => (
              <Other key={copy.id} copy={copy} timeZone={activity.timezone} />
            ))}
          </ul>
        </section>
      )}

      <WhichCounts activity={activity} />

      {activity.intervals_id !== null && (
        <p className={styles.out}>
          <a
            href={`https://intervals.icu/activities/${encodeURIComponent(activity.intervals_id)}`}
            target="_blank"
            rel="noreferrer"
          >
            Open at Intervals.icu
          </a>
        </p>
      )}
    </>
  )
}

/** One number of the page: ours, or the only one there is. */
interface NumberRow {
  name: string
  value: string
  /** Intervals.icu's own for the same thing, set beside ours. */
  theirs?: string
  /** What `theirs` is called beside ours, when it is not just Intervals.icu's. */
  theirsAs?: string
}

/**
 * Whether the activity is a run or a swim, whose load of ours is worked out
 * from pace. Intervals.icu's training load for those comes from heart rate,
 * a different formula, so what stands beside ours is its load from pace.
 */
const isPaced = (activity: ActivityDetail) =>
  activity.sport === 'run' || activity.sport === 'swim'

/**
 * The numbers there are, in the order they are read. A number that was not
 * recorded has no row, and no power is shown that was not measured: the
 * server leaves those out (decision D3).
 */
function numbersOf(activity: ActivityDetail): NumberRow[] {
  const rows: NumberRow[] = []
  if (activity.moving_seconds !== null) {
    rows.push({
      name: 'Moving time',
      value: formatDuration(activity.moving_seconds),
    })
  }
  if (activity.elapsed_seconds !== null) {
    rows.push({
      name: 'Start to finish',
      value: formatDuration(activity.elapsed_seconds),
    })
  }
  if (activity.distance_m !== null && activity.distance_m > 0) {
    rows.push({
      name: 'Distance',
      value: formatDistance(activity.distance_m, activity.sport),
    })
  }
  // A run's pace and grade-adjusted pace, both the server's; a null shows nothing.
  if (activity.pace !== null) {
    rows.push({ name: 'Pace', value: `${formatPace(activity.pace)}/km` })
  }
  if (activity.grade_adjusted_pace !== null) {
    rows.push({
      name: 'Grade-adjusted pace',
      value: `${formatPace(activity.grade_adjusted_pace)}/km`,
    })
  }
  if (activity.average_heartrate !== null) {
    rows.push({
      name: 'Average heart rate',
      value: `${activity.average_heartrate} bpm`,
    })
  }
  if (activity.average_watts !== null) {
    rows.push({
      name: 'Average power',
      value: formatWatts(activity.average_watts),
    })
  }
  if (activity.normalized_watts !== null) {
    rows.push({
      name: 'Normalized power',
      value: formatWatts(activity.normalized_watts),
      theirs:
        activity.intervals_normalized_watts === null
          ? undefined
          : formatWatts(activity.intervals_normalized_watts),
    })
  }
  if (activity.load !== null) {
    rows.push(
      activity.load_source === 'intervals'
        ? {
            name: 'Load',
            value: `${formatNumber(activity.load)}, from Intervals.icu`,
          }
        : activity.hr_load !== null
          ? {
              // Ours from heart rate, counted: Intervals.icu's load from heart
              // rate stands beside it, as its load from pace beside ours from pace.
              name: 'Load',
              value: formatNumber(activity.load),
              theirs:
                activity.intervals_hr_load === null
                  ? undefined
                  : formatNumber(activity.intervals_hr_load),
              theirsAs: 'Intervals.icu’s load from heart rate',
            }
          : isPaced(activity)
            ? {
                // Never Intervals.icu's heart-rate load beside our load from pace.
                name: 'Load',
                value: formatNumber(activity.load),
                theirs:
                  activity.intervals_pace_load === null
                    ? undefined
                    : formatNumber(activity.intervals_pace_load),
                theirsAs: 'Intervals.icu’s load from pace',
              }
            : {
                name: 'Load',
                value: formatNumber(activity.load),
                theirs:
                  activity.intervals_load === null
                    ? undefined
                    : formatNumber(activity.intervals_load),
              },
    )
  }
  if (paceLoadNotCounted(activity) && activity.pace_load !== null) {
    // Worked out with Intervals.icu's threshold: shown, not counted.
    rows.push({
      name: 'Our load from pace',
      value: formatNumber(activity.pace_load),
      theirs:
        activity.intervals_pace_load === null
          ? undefined
          : formatNumber(activity.intervals_pace_load),
      theirsAs: 'Intervals.icu’s load from pace',
    })
  }
  if (activity.hr_load !== null && activity.hr_load_counts === false) {
    // Worked out on Intervals.icu's heart rates: shown, not counted. When it
    // counts, it is the load above and has no row of its own.
    rows.push({
      name: 'Our load from heart rate',
      value: formatNumber(activity.hr_load),
      theirs:
        activity.intervals_hr_load === null
          ? undefined
          : formatNumber(activity.intervals_hr_load),
      theirsAs: 'Intervals.icu’s load from heart rate',
    })
  }
  if (activity.ftp !== null) {
    rows.push({
      name: 'FTP used',
      value: `${formatWatts(activity.ftp)}${WHOSE[activity.ftp_source ?? 'none']}`,
    })
  }
  if (activity.threshold_pace !== null) {
    const swim = activity.sport === 'swim'
    rows.push({
      name: swim ? 'CSS used' : 'Threshold pace used',
      value: `${formatPace(activity.threshold_pace)}${swim ? '/100 m' : '/km'}${WHOSE[activity.threshold_pace_source ?? 'none']}`,
    })
  }
  if (activity.load_lthr !== null) {
    rows.push({
      name: 'LTHR used',
      value: `${formatHeartRate(activity.load_lthr)}${WHOSE[activity.hr_source ?? 'none']}`,
    })
  }
  if (activity.load_max_hr !== null) {
    rows.push({
      name: 'Maximum heart rate used',
      value: `${formatHeartRate(activity.load_max_hr)}${WHOSE[activity.hr_source ?? 'none']}`,
    })
  }
  if (activity.load_rest_hr !== null) {
    // Always the day's wellness record's, never a setting of anyone's.
    rows.push({
      name: 'Resting heart rate used',
      value: `${formatHeartRate(activity.load_rest_hr)}, from the day’s wellness`,
    })
  }
  return rows
}

/**
 * Whose the FTP, the threshold pace or the LTHR and maximum heart rate behind
 * a load was, as the server says.
 */
const WHOSE = {
  ours: ', yours',
  intervals: ', from Intervals.icu',
  none: '',
} as const

/**
 * Whether the page sets Intervals.icu's load beside ours while ours was
 * worked out with the athlete's FTP: then the two can differ because the
 * FTPs do, and the page says so.
 */
function loadsOnTwoFtps(activity: ActivityDetail): boolean {
  return (
    activity.ftp_source === 'ours' &&
    activity.load !== null &&
    activity.load_source !== 'intervals' &&
    activity.intervals_load !== null
  )
}

/**
 * Whether a run or a swim has a load of ours that it does not bring: one
 * worked out with Intervals.icu's threshold, which counts only once the
 * athlete's own holds on the day. The server says which load it brings.
 */
function paceLoadNotCounted(activity: ActivityDetail): boolean {
  return (
    isPaced(activity) &&
    activity.pace_load !== null &&
    activity.load_source !== 'ours'
  )
}

/**
 * The same for a run or a swim: Intervals.icu's load from pace is set beside
 * ours while ours was worked out with the athlete's threshold pace or CSS.
 */
function loadsOnTwoPaces(activity: ActivityDetail): boolean {
  return (
    isPaced(activity) &&
    activity.threshold_pace_source === 'ours' &&
    activity.load !== null &&
    activity.load_source !== 'intervals' &&
    activity.intervals_pace_load !== null
  )
}

/** Another recording of the workout: what it is, and whether it is the one counted. */
function Other({ copy, timeZone }: { copy: ActivityCopy; timeZone: string }) {
  const what = [
    formatActivityType(copy.type),
    formatTimeOfDay(copy.start_time, timeZone),
    copy.device,
    copy.counts ? 'Counted' : 'Not counted',
  ]
    .filter((part) => part !== null)
    .join(' · ')
  return (
    <li className={styles.other}>
      <Link to={`/calendar/activity/${copy.id}`}>{copy.name ?? UNTITLED}</Link>{' '}
      <span>{what}</span>
    </li>
  )
}
