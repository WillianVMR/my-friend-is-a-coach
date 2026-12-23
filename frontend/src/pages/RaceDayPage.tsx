import { useId } from 'react'
import { Link, useParams } from 'react-router'
import {
  useRaceDay,
  type RaceDay,
  type RaceLeg,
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
import { frameWords } from '../layout/frameWords'
import { listOf } from '../words/intl'
import { useWords } from '../words/useLanguage'
import styles from './calendar/activity.module.css'
import own from './calendar/race.module.css'
import {
  missingThresholdWords,
  raceDayWords,
  raceSportWords,
} from './calendar/raceDayWords'
import { RaceSteps } from './calendar/RaceSteps'
import { powerOf, rangeOf, shareOf } from './calendar/raceWords'
import { sharedCalendarWords } from './calendar/sharedCalendarWords'
import type { PlanningSectionId } from './planning/sections'
import { disciplineWords, triathlonFormatWords } from './settings/eventWords'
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
  const words = useWords(raceDayWords)
  const shared = useWords(sharedCalendarWords)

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
          {shared.backToCalendar}
        </Link>
      </p>
      {asked.isPending ? (
        <>
          <h1 className={titles.title}>{words.raceDay}</h1>
          <Pending />
        </>
      ) : asked.isError ? (
        <>
          <h1 className={titles.title}>{words.raceDay}</h1>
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
  const words = useWords(raceDayWords)
  const shared = useWords(sharedCalendarWords)
  const discipline = useWords(disciplineWords)[race.discipline]
  const formats = useWords(triathlonFormatWords)
  const { planning } = useWords(frameWords)
  const legsId = useId()
  const warmupsId = useId()
  const what = [
    formatDayInFull(race.date),
    race.format === null
      ? discipline
      : `${discipline}, ${formats[race.format]}`,
    shared.priority(race.priority),
  ].join(' · ')

  return (
    <>
      <h1 className={titles.title}>{race.name}</h1>
      <p className={styles.what}>
        <span className={own.raceDay}>{words.raceDay}</span> · {what}
      </p>

      <section aria-labelledby={legsId} className={styles.section}>
        <h2 id={legsId} className={styles.heading}>
          {words.legs(race.legs.length)}
        </h2>
        <ol className={own.legs}>
          {race.legs.map((leg, index) => (
            <Leg key={index} leg={leg} />
          ))}
        </ol>
        <p className={own.settings}>
          <Link to={`/planning#${'publish' satisfies PlanningSectionId}`}>
            {words.publishFrom(planning)}
          </Link>
        </p>
      </section>

      {race.warmups.length > 0 && (
        <section aria-labelledby={warmupsId} className={styles.section}>
          <h2 id={warmupsId} className={styles.heading}>
            {words.warmups(race.warmups.length)}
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
function legTitle(leg: RaceLeg, sport: string): string {
  if (leg.distance_m !== null) {
    return `${sport} · ${formatDistance(leg.distance_m, leg.sport)}`
  }
  if (leg.duration_seconds !== null) {
    return `${sport} · ${formatDuration(leg.duration_seconds)}`
  }
  return sport
}

/**
 * What stays on one line inside a figure: a range of numbers with its unit
 * ("185–199 W", "(77–83%", in Spanish "(77–83 %"), a number with its unit
 * ("153 bpm"), and each end of a range of times. A narrow column breaks
 * between them, never inside one, as a browser otherwise may after an en dash.
 */
const WHOLE =
  /(\S*–\S*(?: W| bpm| m|\u00a0%)?|\d+ (?:h|min|s)(?: \d+ (?:h|min|s))*|\d+ (?:W|bpm))/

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
  const words = useWords(raceDayWords)
  const shared = useWords(sharedCalendarWords)
  const sports = useWords(raceSportWords)
  const thresholds = useWords(missingThresholdWords)
  const { settings } = useWords(frameWords)
  const nameId = useId()
  const figures: { name: string; value: string }[] = []
  if (leg.target !== null) {
    figures.push({
      name: words.range,
      value: rangeOf(leg.target) ?? words.notWorkedOut,
    })
    figures.push({ name: words.from, value: shareOf(leg.target) })
    const power = powerOf(leg.target)
    if (power !== null)
      figures.push({ name: words.powerEquivalent, value: power })
  }
  if (leg.hr_ceiling !== null) {
    const share = words.shareOfRunLthr(
      formatShare(leg.hr_ceiling.share_of_run_lthr),
    )
    figures.push({
      name: shared.heartRateCeiling,
      value:
        leg.hr_ceiling.ceiling_bpm === null
          ? share
          : `${formatHeartRate(leg.hr_ceiling.ceiling_bpm)} (${share})`,
    })
  }
  if (leg.time_seconds !== null) {
    const [fast, slow] = leg.time_seconds
    figures.push({
      name: words.time,
      value:
        fast === slow
          ? formatDurationToTheSecond(fast)
          : words.timeRange(
              formatDurationToTheSecond(fast),
              formatDurationToTheSecond(slow),
            ),
    })
  }

  return (
    <li aria-labelledby={nameId} className={own.leg}>
      <h3 id={nameId} className={own.legName}>
        {legTitle(leg, sports[leg.sport])}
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
          {words.lastSent(formatDateTime(leg.published_at))}
        </p>
      )}
      {leg.missing.length > 0 && (
        <p className={own.settings}>
          <Link to="/settings#thresholds">
            {words.setIn(
              listOf(leg.missing.map((one) => thresholds[one])),
              settings,
            )}
          </Link>
        </p>
      )}
    </li>
  )
}

/** The warm-up in one sport: its length, its steps, and the server's sentences. */
function Warmup({ warmup }: { warmup: RaceWarmup }) {
  const sports = useWords(raceSportWords)
  const nameId = useId()
  return (
    <div role="group" aria-labelledby={nameId} className={own.warmup}>
      <h3 id={nameId} className={own.legName}>
        {sports[warmup.sport]} · {formatDuration(warmup.seconds)}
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
