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
  formatDistance,
  formatDuration,
  formatHeartRate,
  formatNumber,
  formatPace,
  formatTimeOfDay,
  formatWatts,
  formatWeekdayAndDate,
} from '../format'
import { AskAboutThis } from '../layout/coach/AskAboutThis'
import { frameWords } from '../layout/frameWords'
import { wordsNow } from '../words/catalog'
import { useWords } from '../words/useLanguage'
import styles from './calendar/activity.module.css'
import {
  activityNumberWords,
  activityPageWords,
  flaggedStretchWords,
} from './calendar/activityPageWords'
import { CheckIn } from './calendar/CheckIn'
import { Conditions } from './calendar/Conditions'
import { PlannedAs } from './calendar/Matched'
import { garminWords } from './calendar/garminWords'
import { unpairedWords } from './calendar/matchingWords'
import own from './calendar/planned.module.css'
import { Recording } from './calendar/Recording'
import { RemoveUpload } from './calendar/RemoveUpload'
import { sharedCalendarWords } from './calendar/sharedCalendarWords'
import { SteadyWork } from './calendar/SteadyWork'
import { uploadWords } from './calendar/uploadWords'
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
  const words = useWords(activityPageWords)
  const shared = useWords(sharedCalendarWords)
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
          {shared.backToCalendar}
        </Link>
      </p>
      {asked.isPending ? (
        <>
          <h1 className={titles.title}>{words.activity}</h1>
          <Pending />
        </>
      ) : asked.isError ? (
        <>
          <h1 className={titles.title}>{words.activity}</h1>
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

/** A stretch a stream check flagged (spec 7.4): what was wrong, and when. */
function whatWasFlagged({
  kind,
  start_seconds: start,
  end_seconds: end,
}: FlaggedStretch): string {
  const words = wordsNow(flaggedStretchWords)
  const [at, from] =
    kind === 'power_spike'
      ? [words.powerAt, words.powerFrom]
      : kind === 'hr_dropout'
        ? [words.heartRateAt, words.heartRateFrom]
        : [words.gapAt, words.gapFrom]
  return start === end
    ? at(formatClock(start))
    : from(formatClock(start), formatClock(end))
}

/** What a flagged stretch is left out of, as the server says. */
function whatFollows({ left_out_of: leftOutOf }: FlaggedStretch): string {
  const words = wordsNow(flaggedStretchWords)
  return leftOutOf.includes('power_curve')
    ? words.leftOutOfPowerCurve
    : words.onlyMarked
}

function Detail({ activity }: { activity: ActivityDetail }) {
  const words = useWords(activityPageWords)
  const shared = useWords(sharedCalendarWords)
  const { unplanned } = useWords(unpairedWords)
  const { settings } = useWords(frameWords)
  const upload = useWords(uploadWords)
  const garmin = useWords(garminWords)
  // What only the page of an activity that did not come from Intervals.icu says.
  const outside = { file: upload, garmin, intervals: null }[activity.origin]
  const othersId = useId()
  const flaggedId = useId()
  const what = [
    formatActivityType(activity.type),
    `${formatWeekdayAndDate(activity.day)}, ${formatTimeOfDay(activity.start_time, activity.timezone)}`,
    activity.indoor === null
      ? null
      : activity.indoor
        ? words.indoor
        : words.outdoor,
    activity.device,
  ]
    .filter((part) => part !== null)
    .join(' · ')

  return (
    <>
      <h1 className={titles.title}>{activity.name ?? shared.untitled}</h1>
      <p className={styles.what}>{what}</p>
      {outside && <p className={styles.from}>{outside.from}</p>}
      <AskAboutThis
        workout={{
          kind: 'activity',
          id: activity.id,
          day: activity.day,
          // English in every language, as the server's own word for it is.
          title: activity.name ?? sharedCalendarWords.en.untitled,
        }}
        paragraph={styles.ask}
      />
      {/* No planned session it carried out, as the server says (spec 13.1). */}
      {activity.unplanned && (
        <p className={own.marks}>
          <span>{unplanned}</span>
        </p>
      )}
      {!activity.counts && (
        <p role="note" className={styles.setAside}>
          {words.setAside}
        </p>
      )}

      <CheckIn key={`check-in ${activity.id}`} id={activity.id} />

      <div role="group" aria-label={shared.numbers} className={styles.section}>
        <dl className={styles.numbers}>
          {numbersOf(activity).map(({ name, value, theirs }) => (
            <div key={name} className={styles.number}>
              <dt>{name}</dt>
              <dd>
                {value}
                {theirs !== undefined && (
                  <>
                    {' '}
                    <span className={styles.theirs}>{theirs}</span>
                  </>
                )}
              </dd>
            </div>
          ))}
        </dl>
        {outside && hasNoLoad(activity) && (
          <p className={styles.note}>{outside.noLoad}</p>
        )}
        {loadsOnTwoFtps(activity) && (
          <p className={styles.note}>{words.twoFtps}</p>
        )}
        {paceLoadNotCounted(activity) && (
          <p className={styles.note}>
            {activity.sport === 'swim'
              ? words.needsCss(settings)
              : words.needsThresholdPace(settings)}
          </p>
        )}
        {activity.hr_load_counts === false && (
          <p className={styles.note}>{words.needsHeartRates(settings)}</p>
        )}
        {loadsOnTwoPaces(activity) && (
          <p className={styles.note}>
            {activity.sport === 'swim' ? words.twoCss : words.twoThresholdPaces}
          </p>
        )}
      </div>

      <Conditions key={`conditions ${activity.id}`} activity={activity} />

      {/* The planned session it carried out (spec 13.1); nothing when none. */}
      {activity.planned !== null && <PlannedAs planned={activity.planned} />}

      {/* A key of its own: Remove this upload, beside it, has the id alone. */}
      <Recording
        key={`recording ${activity.id}`}
        id={activity.id}
        sport={activity.sport}
      />
      <SteadyWork id={activity.id} />

      {activity.flags.length > 0 && (
        <section aria-labelledby={flaggedId} className={styles.section}>
          <h2 id={flaggedId} className={styles.heading}>
            {words.flaggedHeading}
          </h2>
          <p className={styles.said}>{words.flaggedNote}</p>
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
            {words.otherRecordings}
          </h2>
          <ul className={styles.others}>
            {activity.copies.map((copy) => (
              <Other key={copy.id} copy={copy} timeZone={activity.timezone} />
            ))}
          </ul>
        </section>
      )}

      <WhichCounts activity={activity} />

      {outside && (
        <RemoveUpload key={activity.id} activity={activity} words={outside} />
      )}

      {activity.intervals_id !== null && (
        <p className={styles.out}>
          <a
            href={`https://intervals.icu/activities/${encodeURIComponent(activity.intervals_id)}`}
            target="_blank"
            rel="noreferrer"
          >
            {words.openAtIntervals}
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
  /** Intervals.icu's own for the same thing, in the words that stand beside ours. */
  theirs?: string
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
  const words = wordsNow(activityNumberWords)
  const { fromIntervals } = wordsNow(sharedCalendarWords)
  const rows: NumberRow[] = []
  if (activity.moving_seconds !== null) {
    rows.push({
      name: words.movingTime,
      value: formatDuration(activity.moving_seconds),
    })
  }
  if (activity.elapsed_seconds !== null) {
    rows.push({
      name: words.startToFinish,
      value: formatDuration(activity.elapsed_seconds),
    })
  }
  if (activity.distance_m !== null && activity.distance_m > 0) {
    rows.push({
      name: words.distance,
      value: formatDistance(activity.distance_m, activity.sport),
    })
  }
  // A run's pace and grade-adjusted pace, both the server's; a null shows nothing.
  if (activity.pace !== null) {
    rows.push({ name: words.pace, value: `${formatPace(activity.pace)}/km` })
  }
  if (activity.grade_adjusted_pace !== null) {
    rows.push({
      name: words.gradeAdjustedPace,
      value: `${formatPace(activity.grade_adjusted_pace)}/km`,
    })
  }
  if (activity.average_heartrate !== null) {
    rows.push({
      name: words.averageHeartRate,
      value: `${activity.average_heartrate} bpm`,
    })
  }
  if (activity.average_watts !== null) {
    rows.push({
      name: words.averagePower,
      value: formatWatts(activity.average_watts),
    })
  }
  if (activity.normalized_watts !== null) {
    rows.push({
      name: words.normalizedPower,
      value: formatWatts(activity.normalized_watts),
      theirs:
        activity.intervals_normalized_watts === null
          ? undefined
          : words.beside(formatWatts(activity.intervals_normalized_watts)),
    })
  }
  if (activity.load !== null) {
    rows.push(
      activity.load_source === 'intervals'
        ? {
            name: words.load,
            value: `${formatNumber(activity.load)}${fromIntervals}`,
          }
        : activity.hr_load !== null
          ? {
              // Ours from heart rate, counted: Intervals.icu's load from heart
              // rate stands beside it, as its load from pace beside ours from pace.
              name: words.load,
              value: formatNumber(activity.load),
              theirs:
                activity.intervals_hr_load === null
                  ? undefined
                  : words.besideFromHeartRate(
                      formatNumber(activity.intervals_hr_load),
                    ),
            }
          : isPaced(activity)
            ? {
                // Never Intervals.icu's heart-rate load beside our load from pace.
                name: words.load,
                value: formatNumber(activity.load),
                theirs:
                  activity.intervals_pace_load === null
                    ? undefined
                    : words.besideFromPace(
                        formatNumber(activity.intervals_pace_load),
                      ),
              }
            : {
                name: words.load,
                value: formatNumber(activity.load),
                theirs:
                  activity.intervals_load === null
                    ? undefined
                    : words.beside(formatNumber(activity.intervals_load)),
              },
    )
  }
  if (paceLoadNotCounted(activity) && activity.pace_load !== null) {
    // Worked out with Intervals.icu's threshold: shown, not counted.
    rows.push({
      name: words.ourLoadFromPace,
      value: formatNumber(activity.pace_load),
      theirs:
        activity.intervals_pace_load === null
          ? undefined
          : words.besideFromPace(formatNumber(activity.intervals_pace_load)),
    })
  }
  if (activity.hr_load !== null && activity.hr_load_counts === false) {
    // Worked out on Intervals.icu's heart rates: shown, not counted. When it
    // counts, it is the load above and has no row of its own.
    rows.push({
      name: words.ourLoadFromHeartRate,
      value: formatNumber(activity.hr_load),
      theirs:
        activity.intervals_hr_load === null
          ? undefined
          : words.besideFromHeartRate(formatNumber(activity.intervals_hr_load)),
    })
  }
  if (activity.ftp !== null) {
    rows.push({
      name: words.ftpUsed,
      value: `${formatWatts(activity.ftp)}${whose(activity.ftp_source, words.yours)}`,
    })
  }
  if (activity.threshold_pace !== null) {
    const swim = activity.sport === 'swim'
    rows.push({
      name: swim ? words.cssUsed : words.thresholdPaceUsed,
      value: `${formatPace(activity.threshold_pace)}${swim ? '/100 m' : '/km'}${whose(activity.threshold_pace_source, words.yours)}`,
    })
  }
  if (activity.load_lthr !== null) {
    rows.push({
      name: words.lthrUsed,
      value: `${formatHeartRate(activity.load_lthr)}${whose(activity.hr_source, words.yours)}`,
    })
  }
  if (activity.load_max_hr !== null) {
    rows.push({
      name: words.maximumHeartRateUsed,
      value: `${formatHeartRate(activity.load_max_hr)}${whose(activity.hr_source, words.yoursHeartRate)}`,
    })
  }
  if (activity.load_rest_hr !== null) {
    // Always the day's wellness record's, never a setting of anyone's.
    rows.push({
      name: words.restingHeartRateUsed,
      value: `${formatHeartRate(activity.load_rest_hr)}${words.fromWellness}`,
    })
  }
  return rows
}

/**
 * Whose the FTP, the threshold pace or the LTHR and maximum heart rate behind
 * a load was, as the server says. `yours` is the row's own word for the
 * athlete's, which agrees with what the row is about.
 */
function whose(source: 'ours' | 'intervals' | null, yours: string): string {
  if (source === null) return ''
  return source === 'ours' ? yours : wordsNow(sharedCalendarWords).fromIntervals
}

/** Whether the page shows no load at all: none it brings, and none of ours that is not counted. */
function hasNoLoad(activity: ActivityDetail): boolean {
  return (
    activity.load === null &&
    activity.pace_load === null &&
    activity.hr_load === null
  )
}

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
  const words = useWords(activityPageWords)
  const { untitled } = useWords(sharedCalendarWords)
  const what = [
    formatActivityType(copy.type),
    formatTimeOfDay(copy.start_time, timeZone),
    copy.device,
    copy.counts ? words.counted : words.notCounted,
  ]
    .filter((part) => part !== null)
    .join(' · ')
  return (
    <li className={styles.other}>
      <Link to={`/calendar/activity/${copy.id}`}>{copy.name ?? untitled}</Link>{' '}
      <span>{what}</span>
    </li>
  )
}
