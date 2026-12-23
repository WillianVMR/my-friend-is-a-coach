import { type ReactNode, useId } from 'react'
import { Link } from 'react-router'
import type {
  ActivityPlanned,
  SessionCeiling,
  SessionCeilingUnchecked,
  SessionDone,
  SessionWork,
  SessionWorkUnmeasured,
} from '../../api/types'
import {
  formatDuration,
  formatDurationToTheSecond,
  formatHeartRate,
  formatNumber,
  formatShare,
  formatWeekdayAndDate,
  formatWeekdayAndDay,
} from '../../format'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import styles from './activity.module.css'
import { matchWords, ratioWords } from './match'
import { matchedWords, workChannelWords } from './matchedWords'
import own from './planned.module.css'
import { sharedCalendarWords } from './sharedCalendarWords'

/** "of 1 h 3 min planned, 95.2%": the planned number, and the server's ratio when it gave one. */
function ofPlanned(planned: string, ratio: number | null): string {
  const words = wordsNow(matchedWords)
  const percent = ratioWords(ratio)
  return percent === null
    ? words.ofPlanned(planned)
    : words.ofPlannedWithShare(planned, percent)
}

/**
 * What was done of a planned session, on its page (spec 13.1, stage 4 step
 * 2): the activity that carried it out, which leads to its page, with its
 * day and start, then the class of the pair in words, and its time and load
 * beside the session's with the server's ratios as percents. An activity done on the day
 * before or after says that day plainly.
 *
 * Every number and the class are the server's; the screen only writes them.
 */
export function WhatWasDone({
  done,
  seconds,
  load,
}: {
  done: SessionDone
  /** The session's own planned time and load. */
  seconds: number
  load: number
}) {
  const words = useWords(matchedWords)
  const shared = useWords(sharedCalendarWords)
  const headingId = useId()
  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        {words.whatWasDone}
      </h2>
      <p className={own.done}>
        <Link to={`/calendar/activity/${done.activity_id}`}>
          {done.activity_name ?? shared.untitled}
        </Link>{' '}
        <span className={styles.theirs}>
          {formatWeekdayAndDate(done.activity_day)}, {done.start}
        </span>
      </p>
      <p className={own.marks}>
        <span>{matchWords(done.kind)}</span>
      </p>
      {done.adjacent && (
        <p className={styles.said}>
          {words.doneOn(formatWeekdayAndDay(done.activity_day))}
        </p>
      )}
      <dl className={styles.numbers}>
        <div className={styles.number}>
          <dt>{words.timeDone}</dt>
          <dd>
            {done.seconds === null
              ? words.timeNotRecorded
              : formatDuration(done.seconds)}{' '}
            <span className={`${styles.theirs} ${own.ofPlanned}`}>
              {ofPlanned(formatDuration(seconds), done.time_ratio)}
            </span>
          </dd>
        </div>
        <div className={styles.number}>
          <dt>{words.loadDone}</dt>
          <dd>
            {done.load === null
              ? words.noLoad
              : `${formatNumber(done.load)}${done.load_source === 'intervals' ? shared.fromIntervals : ''}`}{' '}
            <span className={`${styles.theirs} ${own.ofPlanned}`}>
              {ofPlanned(formatNumber(load), done.load_ratio)}
            </span>
          </dd>
        </div>
        {done.work !== null ? (
          <Row name={words.workInRange} wide>
            <WorkInRange work={done.work} />
          </Row>
        ) : (
          done.work_unmeasured !== null && (
            <Row name={words.workInRange} wide>
              <Unsaid verdict={words.notMeasured} why={done.work_unmeasured} />
            </Row>
          )
        )}
        {done.ceiling !== null ? (
          <Row name={shared.heartRateCeiling}>
            <CeilingChecked ceiling={done.ceiling} />
          </Row>
        ) : (
          done.ceiling_unchecked !== null && (
            <Row name={shared.heartRateCeiling}>
              <Unsaid verdict={words.notChecked} why={done.ceiling_unchecked} />
            </Row>
          )
        )}
      </dl>
    </section>
  )
}

/**
 * One row of what was done: its name and what it says. A wide one takes the
 * whole width on a phone, where half of it would break its lines apart.
 */
function Row({
  name,
  wide = false,
  children,
}: {
  name: string
  wide?: boolean
  children: ReactNode
}) {
  return (
    <div className={wide ? `${styles.number} ${own.wide}` : styles.number}>
      <dt>{name}</dt>
      <dd>{children}</dd>
    </div>
  )
}

/** A time measured against the plan, to the second (48 s is never a minute), never broken in two. */
const time = (seconds: number) => (
  <span className={own.whole}>{formatDurationToTheSecond(seconds)}</span>
)

/**
 * The planned work time against its target range (stage 4 step 3): the time
 * in range of the planned work time with the server's share, what it was read
 * by (for a run, by which pace, in the server's sentence), then below the range, above it, and not done or not read, each only
 * when it is not zero. Every number is the server's, the rest included.
 */
function WorkInRange({ work }: { work: SessionWork }) {
  const words = useWords(matchedWords)
  const channels = useWords(workChannelWords)
  const parts: [string, number][] = [
    [words.belowRange, work.below],
    [words.aboveRange, work.above],
    [words.notDone, work.rest],
  ]
  return (
    <>
      {time(work.in_range)}{' '}
      <span className={`${styles.theirs} ${own.ofPlanned}`}>
        {words.ofWork(time(work.seconds), formatShare(work.in_share))}
      </span>{' '}
      <span className={`${styles.theirs} ${own.ofPlanned}`}>
        {/* By which pace a run's work was read: the server's sentence as sent. */}
        {work.pace_read === null
          ? channels[work.channel]
          : work.pace_read.sentence}
      </span>
      {parts
        .filter(([, seconds]) => seconds !== 0)
        .map(([name, seconds]) => (
          <span key={name} className={own.part}>
            {' '}
            {name} {time(seconds)}
          </span>
        ))}
    </>
  )
}

/**
 * The heart rate ceiling of the work steps (stage 4 step 3): the server's
 * verdict as a word, Held. or Over., then the time above the ceiling and its
 * share of the work. "Over." is said, never shown by color alone.
 */
function CeilingChecked({ ceiling }: { ceiling: SessionCeiling }) {
  const words = useWords(matchedWords)
  const above = time(ceiling.above)
  const share = formatShare(ceiling.share_above)
  return (
    <>
      {ceiling.over ? (
        <strong className={own.over}>{words.over}</strong>
      ) : (
        words.held
      )}{' '}
      <span className={`${styles.theirs} ${own.ofPlanned}`}>
        {ceiling.beats === null
          ? words.aboveCeiling(above, share)
          : words.aboveBeats(above, formatHeartRate(ceiling.beats), share)}
      </span>
    </>
  )
}

/** A row the server did not measure: the screen's word, then the server's sentence as sent. */
function Unsaid({
  verdict,
  why,
}: {
  verdict: string
  why: SessionWorkUnmeasured | SessionCeilingUnchecked
}) {
  return (
    <>
      {verdict}{' '}
      <span className={`${styles.theirs} ${own.ofPlanned}`}>
        {why.sentence}
      </span>
    </>
  )
}

/**
 * The planned session an activity carried out, on the activity's page (spec
 * 13.1, stage 4 step 2): its title, which leads to its page, its day and
 * start, the class of the pair in words, and the session's planned time and
 * load with the server's ratios as percents of them done. A session planned
 * for the day before or after says that day plainly.
 */
export function PlannedAs({ planned }: { planned: ActivityPlanned }) {
  const words = useWords(matchedWords)
  const headingId = useId()
  const timeDone = ratioWords(planned.time_ratio)
  const loadDone = ratioWords(planned.load_ratio)
  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        {words.plannedAs}
      </h2>
      <p className={own.done}>
        <Link to={`/calendar/planned/${planned.session_id}`}>
          {planned.session_title}
        </Link>{' '}
        <span className={styles.theirs}>
          {formatWeekdayAndDate(planned.session_day)}, {planned.start}
        </span>
      </p>
      <p className={own.marks}>
        <span>{matchWords(planned.kind)}</span>
      </p>
      {planned.adjacent && (
        <p className={styles.said}>
          {words.plannedFor(formatWeekdayAndDay(planned.session_day))}
        </p>
      )}
      <dl className={styles.numbers}>
        <div className={styles.number}>
          <dt>{words.timePlanned}</dt>
          <dd>
            {formatDuration(planned.seconds)}
            {timeDone !== null && (
              <>
                {' '}
                <span className={`${styles.theirs} ${own.ofPlanned}`}>
                  {words.shareOfTimeDone(timeDone)}
                </span>
              </>
            )}
          </dd>
        </div>
        <div className={styles.number}>
          <dt>{words.loadPlanned}</dt>
          <dd>
            {formatNumber(planned.load)}
            {loadDone !== null && (
              <>
                {' '}
                <span className={`${styles.theirs} ${own.ofPlanned}`}>
                  {words.shareOfLoadDone(loadDone)}
                </span>
              </>
            )}
          </dd>
        </div>
      </dl>
    </section>
  )
}
