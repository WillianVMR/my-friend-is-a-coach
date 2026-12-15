import { useId } from 'react'
import { Link } from 'react-router'
import type { ActivityPlanned, SessionDone } from '../../api/types'
import {
  formatDay,
  formatDuration,
  formatNumber,
  formatWeekday,
  formatWeekdayAndDay,
} from '../../format'
import styles from './activity.module.css'
import { matchWords, ratioWords } from './match'
import own from './planned.module.css'

/** The words that stand in for a title the device did not give. */
const UNTITLED = 'Untitled'

/** "of 1 h 3 min planned, 95.2%": the planned number, and the server's ratio when it gave one. */
function ofPlanned(planned: string, ratio: number | null): string {
  const percent = ratioWords(ratio)
  return `of ${planned} planned${percent === null ? '' : `, ${percent}`}`
}

/** "95.2% done", or nothing when the server gave no ratio. */
function doneShare(ratio: number | null): string | null {
  const percent = ratioWords(ratio)
  return percent === null ? null : `${percent} done`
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
  const headingId = useId()
  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        What was done
      </h2>
      <p className={own.done}>
        <Link to={`/calendar/activity/${done.activity_id}`}>
          {done.activity_name ?? UNTITLED}
        </Link>{' '}
        <span className={styles.theirs}>
          {formatWeekday(done.activity_day)} {formatDay(done.activity_day)},{' '}
          {done.start}
        </span>
      </p>
      <p className={own.marks}>
        <span>{matchWords(done.kind)}</span>
      </p>
      {done.adjacent && (
        <p className={styles.said}>
          Done on {formatWeekdayAndDay(done.activity_day)}, not on the day it
          was planned for.
        </p>
      )}
      <dl className={styles.numbers}>
        <div className={styles.number}>
          <dt>Time done</dt>
          <dd>
            {done.seconds === null
              ? 'Not recorded'
              : formatDuration(done.seconds)}{' '}
            <span className={`${styles.theirs} ${own.ofPlanned}`}>
              {ofPlanned(formatDuration(seconds), done.time_ratio)}
            </span>
          </dd>
        </div>
        <div className={styles.number}>
          <dt>Load done</dt>
          <dd>
            {done.load === null
              ? 'None'
              : `${formatNumber(done.load)}${done.load_source === 'intervals' ? ', from Intervals.icu' : ''}`}{' '}
            <span className={`${styles.theirs} ${own.ofPlanned}`}>
              {ofPlanned(formatNumber(load), done.load_ratio)}
            </span>
          </dd>
        </div>
      </dl>
    </section>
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
  const headingId = useId()
  const timeDone = doneShare(planned.time_ratio)
  const loadDone = doneShare(planned.load_ratio)
  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        Planned as
      </h2>
      <p className={own.done}>
        <Link to={`/calendar/planned/${planned.session_id}`}>
          {planned.session_title}
        </Link>{' '}
        <span className={styles.theirs}>
          {formatWeekday(planned.session_day)} {formatDay(planned.session_day)},{' '}
          {planned.start}
        </span>
      </p>
      <p className={own.marks}>
        <span>{matchWords(planned.kind)}</span>
      </p>
      {planned.adjacent && (
        <p className={styles.said}>
          Planned for {formatWeekdayAndDay(planned.session_day)}, not for the
          day it was done.
        </p>
      )}
      <dl className={styles.numbers}>
        <div className={styles.number}>
          <dt>Time planned</dt>
          <dd>
            {formatDuration(planned.seconds)}
            {timeDone !== null && (
              <>
                {' '}
                <span className={`${styles.theirs} ${own.ofPlanned}`}>
                  {timeDone}
                </span>
              </>
            )}
          </dd>
        </div>
        <div className={styles.number}>
          <dt>Load planned</dt>
          <dd>
            {formatNumber(planned.load)}
            {loadDone !== null && (
              <>
                {' '}
                <span className={`${styles.theirs} ${own.ofPlanned}`}>
                  {loadDone}
                </span>
              </>
            )}
          </dd>
        </div>
      </dl>
    </section>
  )
}
