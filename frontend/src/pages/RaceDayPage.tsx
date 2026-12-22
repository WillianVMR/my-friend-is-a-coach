import { useId } from 'react'
import { Link, useParams } from 'react-router'
import {
  useRaceDay,
  type RaceDay,
  type RaceLeg,
  type RaceThreshold,
  type RaceWarmup,
} from '../api/raceDay'
import { Pending } from '../components/Pending'
import { Problem } from '../components/Problem'
import {
  formatDateTime,
  formatDayInFull,
  formatDistance,
  formatDuration,
  formatDurationToTheSecond,
  formatHeartRate,
  formatShare,
} from '../format'
import styles from './calendar/activity.module.css'
import own from './calendar/race.module.css'
import { RaceSteps } from './calendar/RaceSteps'
import { powerOf, rangeOf, shareOf } from './calendar/raceWords'
import type { PlanningSectionId } from './planning/sections'
import { SESSION_SPORTS } from './planning/words'
import { DISCIPLINE_NAMES, FORMAT_NAMES } from './settings/goalWords'
import titles from './Screen.module.css'

/**
 * An event's race day (spec 10.6, step B2 of stage 5): what it is, each leg
 * in the order raced with its range in the athlete's units, the share or the
 * offset it comes from, a run's heart rate ceiling, the range of times, the
 * warm-ups with their steps, and what the numbers rest on.
 *
 * It belongs to the Calendar, like the page of a planned session, and its
 * way back names the event's day, so it returns to the month on a wide screen
 * and to the week on a phone.
 *
 * Whether each leg is sent to Intervals.icu, and when it last was, is the
 * server's sentence and time; publishing itself happens on Planning.
 *
 * Every number, every sentence and what is missing is the server's; a share
 * written as a percentage is formatting, and no time or pace is worked out
 * here (decisions D1 and D2).
 */
export function RaceDayPage() {
  const { id = '' } = useParams()
  const asked = useRaceDay(id)

  return (
    <>
      <p className={styles.back}>
        <Link
          to={
            asked.data
              ? { pathname: '/calendar', search: `?day=${asked.data.date}` }
              : '/calendar'
          }
        >
          <span aria-hidden="true">{'‹'} </span>
          Back to the calendar
        </Link>
      </p>
      {asked.isPending ? (
        <>
          <h1 className={titles.title}>Race day</h1>
          <Pending />
        </>
      ) : asked.isError ? (
        <>
          <h1 className={titles.title}>Race day</h1>
          <Problem
            error={asked.error}
            retrying={asked.isFetching}
            onRetry={() => void asked.refetch()}
          />
        </>
      ) : (
        <Detail race={asked.data} />
      )}
    </>
  )
}

function Detail({ race }: { race: RaceDay }) {
  const legsId = useId()
  const warmupsId = useId()
  const what = [
    formatDayInFull(race.date),
    race.format === null
      ? DISCIPLINE_NAMES[race.discipline]
      : `${DISCIPLINE_NAMES[race.discipline]}, ${FORMAT_NAMES[race.format]}`,
    `Priority ${race.priority}`,
  ].join(' · ')

  return (
    <>
      <h1 className={titles.title}>{race.name}</h1>
      <p className={styles.what}>
        <span className={own.raceDay}>Race day</span> · {what}
      </p>

      <section aria-labelledby={legsId} className={styles.section}>
        <h2 id={legsId} className={styles.heading}>
          {race.legs.length === 1 ? 'The race' : 'The legs'}
        </h2>
        <ol className={own.legs}>
          {race.legs.map((leg, index) => (
            <Leg key={index} leg={leg} />
          ))}
        </ol>
        <p className={own.settings}>
          <Link to={`/planning#${'publish' satisfies PlanningSectionId}`}>
            Publish to Intervals.icu from Planning
          </Link>
        </p>
      </section>

      {race.warmups.length > 0 && (
        <section aria-labelledby={warmupsId} className={styles.section}>
          <h2 id={warmupsId} className={styles.heading}>
            {race.warmups.length === 1 ? 'Warm-up' : 'Warm-ups'}
          </h2>
          <div className={own.warmups}>
            {race.warmups.map((warmup, index) => (
              <Warmup key={index} warmup={warmup} />
            ))}
          </div>
        </section>
      )}

      <p className={styles.note}>{race.basis}</p>
    </>
  )
}

/** A leg's heading: its sport, and its length where the event gives one. */
function legTitle(leg: RaceLeg): string {
  const sport = SESSION_SPORTS[leg.sport]
  if (leg.distance_m !== null) {
    return `${sport} · ${formatDistance(leg.distance_m, leg.sport)}`
  }
  if (leg.duration_seconds !== null) {
    return `${sport} · ${formatDuration(leg.duration_seconds)}`
  }
  return sport
}

/** A threshold that is not set, as a sentence names it. */
const THRESHOLD_NAMES: Record<RaceThreshold, string> = {
  ftp: 'the FTP',
  lthr: "the bike's LTHR",
  threshold_pace: "the run's threshold pace",
  run_lthr: "the run's LTHR",
  css: 'the CSS',
}

/** "the FTP", "the FTP and the bike's LTHR", "a, b and c". */
function inWords(names: string[]): string {
  if (names.length <= 1) return names.join('')
  return `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`
}

/**
 * What stays on one line inside a figure: a range of numbers with its unit
 * ("185–199 W", "(77–83%"), a number with its unit ("153 bpm"), and each end
 * of a range of times. A narrow column breaks between them, never inside one,
 * as a browser otherwise may after an en dash.
 */
const WHOLE =
  /(\S*–\S*(?: W| bpm| m)?|\d+ (?:h|min|s)(?: \d+ (?:h|min|s))*|\d+ (?:W|bpm))/

function unbroken(value: string) {
  return value.split(WHOLE).map((part, index) =>
    index % 2 === 1 ? (
      <span key={index} className={own.whole}>
        {part}
      </span>
    ) : (
      part
    ),
  )
}

/**
 * One leg: its range, what it comes from, a ride's power beside it, a run's
 * ceiling, the times at the two ends of its paces; then the server's
 * sentences, and where a threshold that is missing is set.
 */
function Leg({ leg }: { leg: RaceLeg }) {
  const nameId = useId()
  const figures: { name: string; value: string }[] = []
  if (leg.target !== null) {
    figures.push({
      name: 'Range',
      value: rangeOf(leg.target) ?? 'Not worked out',
    })
    figures.push({ name: 'From', value: shareOf(leg.target) })
    const power = powerOf(leg.target)
    if (power !== null) figures.push({ name: 'Power equivalent', value: power })
  }
  if (leg.hr_ceiling !== null) {
    const share = `${formatShare(leg.hr_ceiling.share_of_run_lthr)} of the run's LTHR`
    figures.push({
      name: 'Heart rate ceiling',
      value:
        leg.hr_ceiling.ceiling_bpm === null
          ? share
          : `${formatHeartRate(leg.hr_ceiling.ceiling_bpm)} (${share})`,
    })
  }
  if (leg.time_seconds !== null) {
    const [fast, slow] = leg.time_seconds
    figures.push({
      name: 'Time',
      value:
        fast === slow
          ? formatDurationToTheSecond(fast)
          : `${formatDurationToTheSecond(fast)} to ${formatDurationToTheSecond(slow)}`,
    })
  }

  return (
    <li aria-labelledby={nameId} className={own.leg}>
      <h3 id={nameId} className={own.legName}>
        {legTitle(leg)}
      </h3>
      {figures.length > 0 && (
        <dl className={styles.numbers}>
          {figures.map(({ name, value }) => (
            <div key={name} className={styles.number}>
              <dt>{name}</dt>
              <dd>{unbroken(value)}</dd>
            </div>
          ))}
        </dl>
      )}
      {leg.sentences.map((sentence) => (
        <p key={sentence} className={own.said}>
          {sentence}
        </p>
      ))}
      <p className={own.said}>{leg.published_sentence}</p>
      {leg.published_at !== null && (
        <p className={own.said}>
          Last sent on {formatDateTime(leg.published_at)}.
        </p>
      )}
      {leg.missing.length > 0 && (
        <p className={own.settings}>
          <Link to="/settings#thresholds">
            Set {inWords(leg.missing.map((one) => THRESHOLD_NAMES[one]))} in
            Settings
          </Link>
        </p>
      )}
    </li>
  )
}

/** The warm-up in one sport: its length, its steps, and the server's sentences. */
function Warmup({ warmup }: { warmup: RaceWarmup }) {
  const nameId = useId()
  return (
    <div role="group" aria-labelledby={nameId} className={own.warmup}>
      <h3 id={nameId} className={own.legName}>
        {SESSION_SPORTS[warmup.sport]} · {formatDuration(warmup.seconds)}
      </h3>
      <RaceSteps steps={warmup.steps} />
      {warmup.sentences.map((sentence) => (
        <p key={sentence} className={own.said}>
          {sentence}
        </p>
      ))}
    </div>
  )
}
