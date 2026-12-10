import { useId } from 'react'
import { Link, useParams } from 'react-router'
import {
  plannedSessionKey,
  usePlannedSession,
  type PlannedSessionDetail,
  type SessionRepeat,
  type SessionStep,
} from '../api/plan'
import type {
  Anchor,
  PlannedEnvironment,
  PlannedSport,
  SessionBrick,
  SessionHrCeiling,
  SessionSnapshot,
  StepKind,
} from '../api/types'
import { Pending } from '../components/Pending'
import { Problem } from '../components/Problem'
import {
  formatDateTime,
  formatDay,
  formatDistance,
  formatDuration,
  formatHeartRate,
  formatNumber,
  formatPace,
  formatRange,
  formatWatts,
  formatWeekday,
} from '../format'
import styles from './calendar/activity.module.css'
import own from './calendar/planned.module.css'
import { useAnswerFocus } from './planning/answerFocus'
import { OutsideAnswers } from './planning/OutsideAnswers'
import {
  BRICK_NAMES,
  doubleSentence,
  SESSION_SPORTS,
  sessionMarks,
} from './planning/words'
import titles from './Screen.module.css'

/**
 * One planned session (spec 4.1 and 14.3, step 12): when and where it is,
 * how long, its planned load, why it is in its week, its steps with their
 * targets, the workout text that would be sent to Intervals.icu, and whether
 * it is published (step 13).
 *
 * It belongs to the Calendar, like the page of an activity, and stays marked
 * in the navigation. The way back names the session's day, so it returns to
 * the month on a wide screen and to the week on a phone; a second way leads
 * to Planning.
 *
 * Every number is the server's, the percentages beside a target included;
 * nothing here works one out (decisions D1 and D2).
 */
export function PlannedSessionPage() {
  const { id = '' } = useParams()
  const asked = usePlannedSession(id)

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
          <h1 className={titles.title}>Planned session</h1>
          <Pending />
        </>
      ) : asked.isError ? (
        <>
          <h1 className={titles.title}>Planned session</h1>
          <Problem
            error={asked.error}
            retrying={asked.isFetching}
            onRetry={() => void asked.refetch()}
          />
        </>
      ) : (
        <Detail session={asked.data} />
      )}
      <p className={styles.out}>
        <Link to="/planning">Open Planning</Link>
      </p>
    </>
  )
}

/** Where the session is done, in words. */
const WHERE: Record<PlannedEnvironment, string> = {
  trainer: 'On the trainer',
  outdoor: 'Outdoors',
  treadmill: 'On the treadmill',
  pool: 'In the pool',
  open_water: 'In open water',
}

/** What a step is for, in words: the screen's, not the server's. */
const KIND_WORDS: Record<StepKind, string> = {
  warmup: 'Warm-up',
  work: 'Work',
  recovery: 'Recovery',
  cooldown: 'Cool-down',
}

/**
 * The unit of a target, the threshold its percentage is of, and whether it is
 * a pace (seconds written as minutes and seconds), by its anchor. A step
 * against CSS has no percentage.
 */
const ANCHORS: Record<Anchor, { unit: string; of: string; pace: boolean }> = {
  ftp: { unit: ' W', of: 'FTP', pace: false },
  lthr: { unit: ' bpm', of: 'LTHR', pace: false },
  threshold_pace: { unit: '/km', of: 'threshold speed', pace: true },
  css: { unit: '/100 m', of: 'CSS', pace: true },
}

/**
 * What is said in place of the text when the server wrote none: a session
 * whose steps are against both FTP and LTHR (spec 14.3). A ruling of step 12:
 * the words are the screen's, the fact is the server's.
 */
const NO_TEXT =
  'This session has targets of two kinds, so no workout text can be written for it.'

/** What the page says of a leg of a brick: its place and the brick's kind, the server's. */
const legSentence = ({ kind, leg, legs }: SessionBrick) =>
  `Leg ${leg} of ${legs} of a brick: ${BRICK_NAMES[kind].toLowerCase()}. Each leg starts when the one before it ends.`

/** Whose LTHR a heart rate ceiling is below, by the session's sport, inside a sentence. */
const WHOSE_LTHR: Record<PlannedSport, string> = {
  bike: "the bike's",
  run: "the run's",
  swim: "the swim's",
}

/** "5 beats", or "1 beat". */
const beatsInWords = (beats: number) =>
  `${beats} ${beats === 1 ? 'beat' : 'beats'}`

/**
 * A heart rate ceiling in words (the Norwegian step of stage 3): its beats
 * per minute and how far below LTHR, both the server's; without the beats,
 * how far below LTHR and where the LTHR is confirmed to see them.
 */
function HrCeilingLine({
  ceiling,
  sport,
}: {
  ceiling: SessionHrCeiling
  sport: PlannedSport
}) {
  const below = beatsInWords(ceiling.below_lthr)
  return ceiling.beats === null ? (
    <p className={own.ceiling}>
      Heart rate at least {below} below your LTHR.{' '}
      <Link to="/settings#thresholds">
        Confirm {WHOSE_LTHR[sport]} LTHR in Settings
      </Link>{' '}
      to see it in beats.
    </p>
  ) : (
    <p className={own.ceiling}>
      Heart rate at or below {formatHeartRate(ceiling.beats)} ({below} below
      LTHR).
    </p>
  )
}

/** Whether two ceilings say the same, so a repeat says its ceiling once. */
const sameCeiling = (one: SessionHrCeiling, other: SessionHrCeiling) =>
  one.below_lthr === other.below_lthr && one.beats === other.beats

function Detail({ session }: { session: PlannedSessionDetail }) {
  const stepsId = useId()
  const sentId = useId()
  // An answer to an edit outside asks the session again; the focus moves once it is shown.
  const returnFocus = useAnswerFocus(plannedSessionKey(session.id), session)
  // Changed by hand, locked, skipped, breaking a rule, edited outside: words
  // read from the server's fields (rulings approved with the plan, step 12
  // of stage 3).
  const marks = sessionMarks(session)
  const what = [
    `Planned ${SESSION_SPORTS[session.sport].toLowerCase()}`,
    `${formatWeekday(session.day)} ${formatDay(session.day)}, ${session.start}`,
    WHERE[session.environment],
  ].join(' · ')

  return (
    <>
      <h1 className={titles.title}>{session.title}</h1>
      <p className={styles.what}>{what}</p>
      {session.brick !== null && (
        <p className={own.leg}>{legSentence(session.brick)}</p>
      )}
      {session.double !== null && (
        <p className={own.leg}>{doubleSentence(session.double)}</p>
      )}
      {marks.length > 0 && (
        <p className={own.marks}>
          {marks.map((mark) => (
            <span key={mark}>{mark}</span>
          ))}
        </p>
      )}
      {/* Editing lives on Planning (spec 4.1): every planned session leads there. */}
      <p className={own.change}>
        <Link to="/planning">Change it on Planning</Link>
      </p>

      <div role="group" aria-label="Numbers" className={styles.section}>
        <dl className={styles.numbers}>
          <div className={styles.number}>
            <dt>Length</dt>
            <dd>{formatDuration(session.seconds)}</dd>
          </div>
          <div className={styles.number}>
            <dt>Planned load</dt>
            <dd>{formatNumber(session.load)}</dd>
          </div>
        </dl>
        {session.key && <p className={own.key}>Key session</p>}
        <p className={styles.note}>{session.reason.sentence}</p>
        {/*
         * A marker goal's threshold test (step 16 of stage 3, part 2): what to
         * do once it is done, the server's sentence as given, and where the
         * thresholds are confirmed. Nothing confirms itself.
         */}
        {session.test !== null && (
          <p className={own.after}>
            {session.test.after}{' '}
            <Link to="/settings#thresholds">Thresholds in Settings</Link>
          </p>
        )}
      </div>

      <section aria-labelledby={stepsId} className={styles.section}>
        <h2 id={stepsId} className={styles.heading}>
          Steps
        </h2>
        <div
          role="group"
          aria-label="The thresholds the targets came from"
          className={own.thresholds}
        >
          <p className={own.from}>Targets worked out from</p>
          <dl className={styles.numbers}>
            {thresholdsOf(session).map(({ name, value }) => (
              <div key={name} className={styles.number}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </div>
        {/*
         * A list, not a table: a screen reader says how many steps there are
         * and where it is among them, and a repeat is an item that holds its
         * own list, so its steps are heard as inside it. A table has no
         * way to hold rows under a row.
         */}
        <ol aria-label="Steps" className={own.steps}>
          {session.steps.map((item, index) =>
            'count' in item ? (
              <Repeat key={index} repeat={item} sport={session.sport} />
            ) : (
              <Step key={index} step={item} sport={session.sport} />
            ),
          )}
        </ol>
      </section>

      <section aria-labelledby={sentId} className={styles.section}>
        <h2 id={sentId} className={styles.heading}>
          To be sent
        </h2>
        {/*
         * Decided by the athlete on 2026-12-04 (step 13 of stage 2):
         * "Published" with the time it was last sent, in place of "Not
         * published". The heading stays "To be sent", a ruling of step 13:
         * the text is what a publish sends, now or again.
         */}
        <p className={own.status}>
          {session.published
            ? session.published_at === null
              ? 'Published'
              : `Published on ${formatDateTime(session.published_at)}`
            : 'Not published'}
        </p>
        {/* The verdict is the server's: the screen compares no lengths. */}
        {session.length_agrees === false && session.remote_seconds !== null && (
          <p className={styles.said}>
            Intervals.icu read this workout as another length:{' '}
            {formatDuration(session.remote_seconds)} there,{' '}
            {formatDuration(session.seconds)} here.
          </p>
        )}
        {/*
         * Edited outside (spec 14.4, step 21 of stage 3): what the check
         * found and the two answers, all the server's; neither answer when
         * the server says a publish no longer sends the session.
         */}
        {session.edited_outside !== null && (
          <OutsideAnswers
            id={session.id}
            outside={session.edited_outside}
            takesAnswer={session.edited_outside.takes_answer}
            returnFocus={returnFocus}
          />
        )}
        {session.text === null ? (
          <p className={styles.said}>{NO_TEXT}</p>
        ) : (
          <pre className={own.text}>{session.text}</pre>
        )}
      </section>
    </>
  )
}

/**
 * The thresholds of the session's own sport that its targets came from: the
 * bike's FTP and LTHR for a ride, the threshold pace for a run, the CSS for a
 * swim. A plan of several sports holds them all; a session reads its own.
 */
function thresholdsOf(session: PlannedSessionDetail) {
  const {
    ftp,
    lthr,
    threshold_pace: pace,
    css,
    run_lthr: runLthr,
  }: SessionSnapshot = session.snapshot
  switch (session.sport) {
    case 'bike':
      return [
        { name: 'FTP', value: ftp === null ? 'None' : formatWatts(ftp) },
        {
          name: 'LTHR',
          value: lthr === null ? 'None' : formatHeartRate(lthr),
        },
      ]
    case 'run':
      return [
        {
          name: 'Threshold pace',
          value: pace === null ? 'None' : `${formatPace(pace)}/km`,
        },
        // The run's LTHR only when the snapshot holds it: only a run's heart
        // rate ceiling reads it (the Norwegian step of stage 3).
        ...(runLthr === null
          ? []
          : [{ name: 'LTHR', value: formatHeartRate(runLthr) }]),
      ]
    case 'swim':
      return [
        {
          name: 'CSS',
          value: css === null ? 'None' : `${formatPace(css)}/100 m`,
        },
      ]
  }
}

/**
 * One step: its kind in words, its length, its target and the share of its
 * threshold, and under it its heart rate ceiling unless its repeat says it.
 */
function Step({
  step,
  sport,
  ceiling = true,
}: {
  step: SessionStep
  sport: PlannedSport
  ceiling?: boolean
}) {
  const { unit, of, pace } = ANCHORS[step.anchor]
  const [low, high] = step.target
  // A pace's ends come from the server, the faster first.
  const target = pace
    ? low === high
      ? `${formatPace(low)}${unit}`
      : `${formatPace(low)}–${formatPace(high)}${unit}`
    : formatRange(low, high, unit)
  return (
    <li className={own.step}>
      <span className={own.kind}>{KIND_WORDS[step.kind]}</span>
      {' · '}
      {step.metres === null
        ? formatDuration(step.seconds)
        : // Only a swim's step is by distance.
          formatDistance(step.metres, 'swim')}
      {' · '}
      {target}
      {step.percent !== null && (
        <>
          {' · '}
          <span className={own.share}>
            {formatRange(step.percent[0], step.percent[1], '%')} of {of}
          </span>
        </>
      )}
      {ceiling && step.hr_ceiling !== null && (
        <HrCeilingLine ceiling={step.hr_ceiling} sport={sport} />
      )}
    </li>
  )
}

/**
 * Steps done a number of times over: the count, and the steps under it. When
 * more than one of its steps has a heart rate ceiling and all have the same,
 * it is said once, under the steps; otherwise each step says its own, so a
 * repeat with one work step says it under that step.
 */
function Repeat({
  repeat,
  sport,
}: {
  repeat: SessionRepeat
  sport: PlannedSport
}) {
  const countId = useId()
  const ceilings = repeat.steps.flatMap((step) =>
    step.hr_ceiling === null ? [] : [step.hr_ceiling],
  )
  const [first] = ceilings
  const shared =
    first !== undefined &&
    ceilings.length > 1 &&
    ceilings.every((one) => sameCeiling(one, first))
      ? first
      : null
  return (
    <li className={own.repeat}>
      <p id={countId} className={own.count}>
        {repeat.count} ×
      </p>
      <ol aria-labelledby={countId} className={own.steps}>
        {repeat.steps.map((step, index) => (
          <Step
            key={index}
            step={step}
            sport={sport}
            ceiling={shared === null}
          />
        ))}
      </ol>
      {shared !== null && <HrCeilingLine ceiling={shared} sport={sport} />}
    </li>
  )
}
