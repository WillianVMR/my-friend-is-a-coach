import { useId } from 'react'
import { Link, useParams } from 'react-router'
import {
  usePlannedSession,
  type PlannedSessionDetail,
  type SessionRepeat,
  type SessionStep,
} from '../api/plan'
import type { StepKind } from '../api/types'
import { Pending } from '../components/Pending'
import { Problem } from '../components/Problem'
import {
  formatDateTime,
  formatDay,
  formatDuration,
  formatHeartRate,
  formatNumber,
  formatRange,
  formatWatts,
  formatWeekday,
} from '../format'
import styles from './calendar/activity.module.css'
import own from './calendar/planned.module.css'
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

/** Where the session is ridden, in words. */
const WHERE = {
  trainer: 'On the trainer',
  outdoor: 'Outdoors',
} as const

/** What a step is for, in words: the screen's, not the server's. */
const KIND_WORDS: Record<StepKind, string> = {
  warmup: 'Warm-up',
  work: 'Work',
  recovery: 'Recovery',
  cooldown: 'Cool-down',
}

/** The unit of a target, and the threshold its percentage is of, by its anchor. */
const ANCHORS = {
  ftp: { unit: ' W', of: 'FTP' },
  lthr: { unit: ' bpm', of: 'LTHR' },
} as const

/**
 * What is said in place of the text when the server wrote none: a session
 * whose steps are against both FTP and LTHR (spec 14.3). A ruling of step 12:
 * the words are the screen's, the fact is the server's.
 */
const NO_TEXT =
  'This session has targets of two kinds, so no workout text can be written for it.'

function Detail({ session }: { session: PlannedSessionDetail }) {
  const stepsId = useId()
  const sentId = useId()
  const what = [
    'Planned',
    `${formatWeekday(session.day)} ${formatDay(session.day)}, ${session.start}`,
    WHERE[session.environment],
  ].join(' · ')
  const { ftp, lthr } = session.snapshot

  return (
    <>
      <h1 className={titles.title}>{session.title}</h1>
      <p className={styles.what}>{what}</p>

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
            <div className={styles.number}>
              <dt>FTP</dt>
              <dd>{ftp === null ? 'None' : formatWatts(ftp)}</dd>
            </div>
            <div className={styles.number}>
              <dt>LTHR</dt>
              <dd>{lthr === null ? 'None' : formatHeartRate(lthr)}</dd>
            </div>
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
              <Repeat key={index} repeat={item} />
            ) : (
              <Step key={index} step={item} />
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
        {session.text === null ? (
          <p className={styles.said}>{NO_TEXT}</p>
        ) : (
          <pre className={own.text}>{session.text}</pre>
        )}
      </section>
    </>
  )
}

/** One step: its kind in words, its length, its target and the share of its threshold. */
function Step({ step }: { step: SessionStep }) {
  const { unit, of } = ANCHORS[step.anchor]
  const [low, high] = step.target
  const [lowPercent, highPercent] = step.percent
  return (
    <li className={own.step}>
      <span className={own.kind}>{KIND_WORDS[step.kind]}</span>
      {' · '}
      {formatDuration(step.seconds)}
      {' · '}
      {formatRange(low, high, unit)}
      {' · '}
      <span className={own.share}>
        {formatRange(lowPercent, highPercent, '%')} of {of}
      </span>
    </li>
  )
}

/** Steps done a number of times over: the count, and the steps under it. */
function Repeat({ repeat }: { repeat: SessionRepeat }) {
  const countId = useId()
  return (
    <li className={own.repeat}>
      <p id={countId} className={own.count}>
        {repeat.count} ×
      </p>
      <ol aria-labelledby={countId} className={own.steps}>
        {repeat.steps.map((step, index) => (
          <Step key={index} step={step} />
        ))}
      </ol>
    </li>
  )
}
