import { useId } from 'react'
import { Link, useParams } from 'react-router'
import {
  useActivity,
  type ActivityCopy,
  type ActivityDetail,
} from '../api/activities'
import { Pending } from '../components/Pending'
import { Problem } from '../components/Problem'
import {
  formatActivityType,
  formatDay,
  formatDistance,
  formatDuration,
  formatNumber,
  formatTimeOfDay,
  formatWatts,
  formatWeekday,
} from '../format'
import styles from './calendar/activity.module.css'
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

function Detail({ activity }: { activity: ActivityDetail }) {
  const othersId = useId()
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
          {numbersOf(activity).map(([name, value]) => (
            <div key={name} className={styles.number}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>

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

/**
 * The numbers there are, in the order they are read. A number that was not
 * recorded has no row, and no power is shown that was not measured: the
 * server leaves those out (decision D3).
 */
function numbersOf(activity: ActivityDetail): [string, string][] {
  const rows: [string, string][] = []
  if (activity.moving_seconds !== null) {
    rows.push(['Moving time', formatDuration(activity.moving_seconds)])
  }
  if (activity.elapsed_seconds !== null) {
    rows.push(['Start to finish', formatDuration(activity.elapsed_seconds)])
  }
  if (activity.distance_m !== null && activity.distance_m > 0) {
    rows.push(['Distance', formatDistance(activity.distance_m, activity.sport)])
  }
  if (activity.average_heartrate !== null) {
    rows.push(['Average heart rate', `${activity.average_heartrate} bpm`])
  }
  if (activity.average_watts !== null) {
    rows.push(['Average power', formatWatts(activity.average_watts)])
  }
  if (activity.normalized_watts !== null) {
    rows.push([
      'Normalized power',
      beside(
        formatWatts(activity.normalized_watts),
        activity.intervals_normalized_watts === null
          ? null
          : formatWatts(activity.intervals_normalized_watts),
      ),
    ])
  }
  if (activity.load !== null) {
    rows.push([
      'Load',
      activity.load_source === 'intervals'
        ? `${formatNumber(activity.load)}, from Intervals.icu`
        : beside(
            formatNumber(activity.load),
            activity.intervals_load === null
              ? null
              : formatNumber(activity.intervals_load),
          ),
    ])
  }
  if (activity.ftp !== null) {
    rows.push(['FTP used', formatWatts(activity.ftp)])
  }
  return rows
}

/** A number of ours, with Intervals.icu's beside it when there is one. */
function beside(ours: string, theirs: string | null): string {
  return theirs === null ? ours : `${ours} (Intervals.icu ${theirs})`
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
