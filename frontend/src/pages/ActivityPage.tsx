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
  formatNumber,
  formatTimeOfDay,
  formatWatts,
  formatWeekday,
} from '../format'
import styles from './calendar/activity.module.css'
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
      {!activity.counts && (
        <p role="note" className={styles.setAside}>
          Not counted: another recording of this workout is.
        </p>
      )}

      <div role="group" aria-label="Numbers" className={styles.section}>
        <dl className={styles.numbers}>
          {numbersOf(activity).map(({ name, value, theirs }) => (
            <div key={name} className={styles.number}>
              <dt>{name}</dt>
              <dd>
                {value}
                {theirs !== undefined && (
                  <>
                    {' '}
                    <span className={styles.theirs}>
                      (Intervals.icu {theirs})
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
      </div>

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

      <p className={styles.out}>
        <a
          href={`https://intervals.icu/activities/${encodeURIComponent(activity.intervals_id)}`}
          target="_blank"
          rel="noreferrer"
        >
          Open at Intervals.icu
        </a>
      </p>
    </>
  )
}

/** One number of the page: ours, or the only one there is. */
interface NumberRow {
  name: string
  value: string
  /** Intervals.icu's own for the same thing, set beside ours. */
  theirs?: string
}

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
  if (activity.ftp !== null) {
    rows.push({
      name: 'FTP used',
      value: `${formatWatts(activity.ftp)}${WHOSE_FTP[activity.ftp_source ?? 'none']}`,
    })
  }
  return rows
}

/** Whose the FTP behind the load was, as the server says. */
const WHOSE_FTP = {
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
