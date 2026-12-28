import { type ReactNode, useId } from 'react'
import type { EditedSession, PlanSession, PreviewSide } from '../../api/types'
import {
  formatDuration,
  formatHours,
  formatNumber,
  formatShare,
  formatWeekdayAndDay,
} from '../../format'
import { useWords } from '../../words/useLanguage'
import { Intensity } from '../calendar/Intensity'
import { sharedCalendarWords } from '../calendar/sharedCalendarWords'
import { changeWords } from './changeWords'
import { planSportWords } from './planWords'
import styles from './planning.module.css'
import { changedSessionMarkWords, previewWords } from './previewWords'
import { sessionMarkWords } from './sessionWords'
import { ViolationList } from './violations'
import { violationWords } from './violationWords'
import { weekFigureWords } from './weekWords'
import { sessionMarkCodes } from './words'

/**
 * The parts of a preview of a change that read its two sides alone, as the
 * server answered them: the sessions it touches, the week's figures now and
 * after, its time in the zones, and the rules broken. Planning's impact panel
 * (`ImpactPanel`) shows them under a change previewed there, and the coach's
 * panel under a change the coach proposes (step 9 of stage 4). They compute
 * and compare nothing: which sessions are touched is the server's `changed`,
 * which rules are new its `new`.
 */

export interface Sides {
  before: PreviewSide
  after: PreviewSide
}

/** What the coach's card marks a session with that the change adds or deletes. */
type ChangedSessionMark = 'added' | 'deleted'

/** One part of the panel, under its own heading. */
function Part({ name, children }: { name: string; children: ReactNode }) {
  const id = useId()
  return (
    <div role="group" aria-labelledby={id} className={styles.impactPart}>
      <h4 id={id} className={styles.warningsHeading}>
        {name}
      </h4>
      {children}
    </div>
  )
}

/**
 * The sessions the change touches on each side, as the server marks them.
 * With `saysAddedAndDeleted` (the coach's panel), a session the change adds is
 * marked "Added" in words, read from its id, which the server leaves null for
 * one; and a session touched now and listed after under no id of its own is
 * marked "Deleted". Planning shows them as before, without those words.
 */
export function Sessions({
  before,
  after,
  saysAddedAndDeleted = false,
}: Sides & { saysAddedAndDeleted?: boolean }) {
  const words = useWords(previewWords)
  const sides = useWords(changeWords)
  const kept = new Set(after.sessions.map((one) => one.id))
  const addedOrDeleted = (
    side: 'before' | 'after',
    one: EditedSession,
  ): ChangedSessionMark[] => {
    if (!saysAddedAndDeleted) return []
    if (side === 'after') return one.id === null ? ['added'] : []
    return kept.has(one.id) ? [] : ['deleted']
  }
  return (
    <Part name={words.sessions}>
      <div className={styles.impactSides}>
        <SessionsOf
          name={sides.now}
          sessions={before.sessions}
          marksOf={(one) => addedOrDeleted('before', one)}
        />
        <SessionsOf
          name={sides.after}
          sessions={after.sessions}
          marksOf={(one) => addedOrDeleted('after', one)}
        />
      </div>
    </Part>
  )
}

function SessionsOf({
  name,
  sessions,
  marksOf,
}: {
  name: string
  sessions: EditedSession[]
  marksOf: (one: EditedSession) => ChangedSessionMark[]
}) {
  const words = useWords(previewWords)
  const id = useId()
  const touched = sessions.filter((one) => one.changed)
  return (
    <div className={styles.impactSide}>
      <p id={id} className={styles.impactSideName}>
        {name}
      </p>
      {touched.length === 0 ? (
        <p className={styles.says}>{words.noSessions}</p>
      ) : (
        <ul aria-labelledby={id} className={styles.sessions}>
          {touched.map((one, index) => (
            <SessionLine
              key={`${index} ${one.id}`}
              session={one}
              also={marksOf(one)}
            />
          ))}
        </ul>
      )}
    </div>
  )
}

/**
 * A session as a week's line shows it: day and start, name, length, load and
 * its marks, and the marks `also` gives, first. The History writes a session
 * of a change the same way (step 13 of stage 3).
 */
export function SessionLine({
  session,
  also = [],
}: {
  session: Pick<
    PlanSession,
    | 'key'
    | 'skipped'
    | 'title'
    | 'day'
    | 'start'
    | 'seconds'
    | 'load'
    | 'origin'
    | 'locked'
    | 'warned'
    | 'edited_outside'
    | 'written'
  >
  also?: ChangedSessionMark[]
}) {
  const shared = useWords(sharedCalendarWords)
  const changedNames = useWords(changedSessionMarkWords)
  const names = useWords(sessionMarkWords)
  const marks = [
    ...also.map((code) => ({ code, name: changedNames[code] })),
    ...sessionMarkCodes(session).map((code) => ({ code, name: names[code] })),
  ]
  return (
    <li className={session.key ? styles.keySession : styles.session}>
      <p className={styles.sessionTitle}>
        {session.skipped ? <s>{session.title}</s> : session.title}
      </p>
      {marks.length > 0 && (
        <p className={styles.marks}>
          {marks.map(({ code, name }) => (
            <span key={code} className={styles.mark}>
              {name}
            </span>
          ))}
        </p>
      )}
      <p className={styles.sessionNumbers}>
        <span>{formatWeekdayAndDay(session.day)}</span>
        <span>{session.start}</span>
        <span>{formatDuration(session.seconds)}</span>
        <span>{shared.load(formatNumber(session.load))}</span>
      </p>
    </li>
  )
}

/**
 * The week's figures now and after, one row each, as the week writes them. A
 * sport's row is there only in a week of two sports or more, as the week's
 * own sums by sport (a ruling of step 10 of stage 3).
 */
export function Figures({ before, after }: Sides) {
  const words = useWords(previewWords)
  const sides = useWords(changeWords)
  const { time } = useWords(weekFigureWords)
  const sports = useWords(planSportWords)
  const timeOf = (one: { seconds: number; share: number }) =>
    words.timeAndShare(formatHours(one.seconds), formatShare(one.share))
  const rows: { key: string; name: string; now: string; then: string }[] = [
    {
      key: 'load',
      name: words.load,
      now: formatNumber(before.load),
      then: formatNumber(after.load),
    },
    {
      key: 'time',
      name: time,
      now: formatHours(before.seconds),
      then: formatHours(after.seconds),
    },
  ]
  if (before.by_sport.length >= 2) {
    for (const one of before.by_sport) {
      const later = after.by_sport.find((each) => each.sport === one.sport)
      rows.push({
        key: one.sport,
        name: sports[one.sport],
        now: timeOf(one),
        then: later === undefined ? '–' : timeOf(later),
      })
    }
  }
  rows.push(
    {
      key: 'fitness',
      name: words.fitness,
      now: formatNumber(before.fitness),
      then: formatNumber(after.fitness),
    },
    {
      key: 'fatigue',
      name: words.fatigue,
      now: formatNumber(before.fatigue),
      then: formatNumber(after.fatigue),
    },
    {
      key: 'form',
      name: words.form,
      now: formatNumber(before.form),
      then: formatNumber(after.form),
    },
  )
  return (
    <table className={styles.impactTable}>
      <caption>{words.weekTable}</caption>
      <thead>
        <tr>
          <td />
          <th scope="col">{sides.now}</th>
          <th scope="col">{sides.after}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((one) => (
          <tr key={one.key}>
            <th scope="row">{one.name}</th>
            <td>{one.now}</td>
            <td>{one.then}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** Each side's planned time in the zones, as the Calendar's week shows a planned week's. */
export function Zones({ before, after }: Sides) {
  const words = useWords(previewWords)
  const sides = useWords(changeWords)
  return (
    <Part name={words.zones}>
      <div className={styles.impactSides}>
        {[
          { key: 'before', name: sides.now, side: before },
          { key: 'after', name: sides.after, side: after },
        ].map(({ key, name, side }) =>
          side.intensity === null ? (
            <div key={key} className={styles.impactSide}>
              <p className={styles.impactSideName}>{name}</p>
              <p className={styles.says}>{words.noTime}</p>
            </div>
          ) : (
            <div key={key} className={styles.impactSide}>
              <Intensity intensity={side.intensity} name={name} />
            </div>
          ),
        )}
      </div>
    </Part>
  )
}

/**
 * The rules broken after the change, a new one marked "New", and those broken
 * now when there are any; a broken rule warns and never blocks (decided in
 * step 11 of stage 3), which it says while the change can still be applied
 * (`applicable`; a draft of the coach's no longer offered cannot be).
 */
export function Rules({
  before,
  after,
  applicable = true,
}: Sides & { applicable?: boolean }) {
  const words = useWords(violationWords)
  return (
    <div className={styles.impactPart}>
      <ViolationList
        heading={words.afterTheChange}
        level={4}
        violations={after.violations}
        marksNew
      />
      {before.violations.length > 0 && (
        <ViolationList
          heading={words.now}
          level={4}
          violations={before.violations}
        />
      )}
      {applicable && <p className={styles.says}>{words.canApply}</p>}
    </div>
  )
}
