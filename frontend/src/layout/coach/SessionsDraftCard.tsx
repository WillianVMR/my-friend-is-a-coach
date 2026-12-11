import { useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { Link } from 'react-router'
import { applySessionsDraft } from '../../api/coach'
import { explain } from '../../api/explain'
import type {
  SessionsDraftSession,
  SessionsDraftWarning,
  ShownSessionsDraft,
} from '../../api/types'
import {
  formatDay,
  formatDayOfWeek,
  formatDuration,
  formatHours,
  formatNumber,
  formatWeekdayAndDay,
} from '../../format'
import { StepList } from '../../pages/calendar/Steps'
import {
  BRICK_NAMES,
  SESSION_MARKS,
  SESSION_SPORTS,
  SPORT_NAMES,
} from '../../pages/planning/words'
import { byDay } from './byDay'
import styles from './coach.module.css'

type State =
  { phase: 'idle' } | { phase: 'sending' } | { phase: 'failed'; error: unknown }

/** What a draft of sessions says of itself once it is no longer offered. */
const SESSIONS_DRAFT_SAYS = {
  used: 'This week uses these sessions.',
  replaced: 'A newer draft replaced this one.',
  past: 'The week changed since this draft.',
} as const

/** The heading of the rules the week would break, in Planning's words for a week's. */
const RULES_HEADING = 'Rules this week breaks'

/**
 * A draft of a week's sessions by the coach (step C4 of the coach), under the
 * reply of its turn, drawn from the conversation as stored: the coach's
 * reason, the sessions it takes away, the week as it would stand with each
 * session the coach wrote open to its purpose and steps, the week's sums, the
 * rules it would break, and what can be done with it now.
 *
 * Where it stands is the server's, worked out at each read (`standing`): this
 * card judges nothing, and every number is the server's, formatted. "Use this
 * week" sends no body; the server reads the sessions from the stored draft
 * and lists what it takes away, so no question is asked first. A refusal is
 * the server's sentence, through `explain`, and stays until the next press,
 * while the conversation and the plan are asked again.
 */
export function SessionsDraftCard({
  conversationId,
  draft,
  onLeave,
}: {
  conversationId: string
  draft: ShownSessionsDraft
  /** The athlete follows the link to Planning. */
  onLeave: () => void
}) {
  const headingId = useId()
  const removedId = useId()
  const client = useQueryClient()
  const [state, setState] = useState<State>({ phase: 'idle' })
  const week = `the week of ${formatDay(draft.week_start)} to ${formatDay(draft.week_end)}`

  // The refusal of the last press, in words, said once: left out when it is
  // the very sentence the card now says of where the draft stands, and said
  // in its place when it begins with it (a week changed since the draft).
  const standingSays =
    draft.standing === 'offered' ? null : SESSIONS_DRAFT_SAYS[draft.standing]
  const said = state.phase === 'failed' ? explain(state.error) : null
  const refusal = said === standingSays ? null : said
  const saysStanding =
    standingSays !== null &&
    (refusal === null || !refusal.startsWith(standingSays))

  async function use() {
    setState({ phase: 'sending' })
    try {
      await applySessionsDraft(client, conversationId, draft.id)
      setState({ phase: 'idle' })
    } catch (error) {
      setState({ phase: 'failed', error })
    }
  }

  return (
    <article aria-labelledby={headingId} className={styles.draft}>
      <h3 id={headingId}>The coach&apos;s sessions for {week}</h3>
      <p>
        <span className={styles.draftName}>Why:</span> {draft.why}
      </p>
      {draft.removed.length > 0 && (
        <>
          <p id={removedId} className={styles.draftName}>
            Takes away:
          </p>
          <ul aria-labelledby={removedId} className={styles.draftList}>
            {draft.removed.map((one) => (
              <li key={one.id}>
                {formatDayOfWeek(one.day)}: {one.title}
              </li>
            ))}
          </ul>
        </>
      )}
      {/* A used draft's week is on Planning, as stored: the link leads there. */}
      {draft.standing !== 'used' && <WrittenWeek draft={draft} />}
      {draft.standing === 'offered' && (
        <button
          type="button"
          className="button"
          disabled={state.phase === 'sending'}
          onClick={() => void use()}
        >
          {state.phase === 'sending' ? 'Using…' : 'Use this week'}
        </button>
      )}
      {saysStanding && <p>{standingSays}</p>}
      {draft.standing === 'used' && (
        <p>
          <Link to="/planning" onClick={onLeave}>
            See it on Planning
          </Link>
        </p>
      )}
      {refusal !== null && (
        <p role="alert" className={styles.problem}>
          {refusal}
        </p>
      )}
    </article>
  )
}

/**
 * The week as the draft would leave it, as the server gave it: its figures,
 * each sport's time and load in a week of several, each day that holds a
 * session in the server's order, and the rules it would break. Nothing is
 * added up here.
 */
function WrittenWeek({ draft }: { draft: ShownSessionsDraft }) {
  const headingId = useId()
  // A week of the bike alone says no sport beside its sessions, as Planning's.
  const sayTheSport = draft.by_sport.some((one) => one.sport !== 'bike')
  const figures = [
    { name: 'Target load', value: formatNumber(draft.target_load) },
    { name: 'Planned load', value: formatNumber(draft.load) },
    { name: 'Time', value: formatHours(draft.planned_seconds) },
  ]
  return (
    <section aria-labelledby={headingId}>
      <h4 id={headingId}>The week this makes</h4>
      <div role="group" aria-label="The week in numbers">
        <dl className={styles.draftFigures}>
          {figures.map(({ name, value }) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
      {draft.by_sport.length > 1 && (
        <div role="group" aria-label="The week by sport">
          <dl className={styles.draftFigures}>
            {draft.by_sport.map((one) => (
              <div key={one.sport}>
                <dt>{SPORT_NAMES[one.sport]}</dt>
                <dd>
                  {formatHours(one.planned_seconds)}, load{' '}
                  {formatNumber(one.load)}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      <ol aria-label="Days of the week" className={styles.draftDays}>
        {byDay(draft.sessions).map(({ day, sessions }) => (
          <li key={day}>
            <p className={styles.draftDay}>{formatDayOfWeek(day)}</p>
            <ul className={styles.draftSessions}>
              {sessions.map((one, index) => (
                <WrittenSession
                  key={one.id ?? `added ${index}`}
                  session={one}
                  sayTheSport={sayTheSport}
                />
              ))}
            </ul>
          </li>
        ))}
      </ol>
      {draft.warnings.length > 0 && <Warnings warnings={draft.warnings} />}
    </section>
  )
}

/**
 * A session of the week as the draft would leave it: what, when, how long and
 * its load; a key session, a brick's leg and a session the coach wrote in
 * words. One the coach wrote opens, from its own button, to its purpose and
 * its steps, as the session's page shows them.
 */
function WrittenSession({
  session,
  sayTheSport,
}: {
  session: SessionsDraftSession
  sayTheSport: boolean
}) {
  const openedId = useId()
  const [open, setOpen] = useState(false)
  return (
    <li>
      <p className={styles.draftTitle}>{session.title}</p>
      <p className={styles.draftNumbers}>
        {sayTheSport && <span>{SESSION_SPORTS[session.sport]}</span>}
        {session.brick_kind !== null && (
          <span>
            Brick: {BRICK_NAMES[session.brick_kind].toLowerCase()}, leg{' '}
            {session.brick_leg} of {session.brick_legs}
          </span>
        )}
        <span>{session.start}</span>
        <span>{formatDuration(session.length_seconds)}</span>
        <span>Load {formatNumber(session.load)}</span>
      </p>
      {(session.key || session.written) && (
        <p className={styles.draftMarks}>
          {session.key && <span>Key session</span>}
          {session.written && <span>{SESSION_MARKS.written}</span>}
        </p>
      )}
      {session.written && (
        <>
          <button
            type="button"
            className={styles.draftOpen}
            aria-expanded={open}
            aria-controls={openedId}
            onClick={() => setOpen((was) => !was)}
          >
            Purpose and steps{' '}
            <span className={styles.hidden}>of {session.title}</span>
          </button>
          <div id={openedId} hidden={!open} className={styles.draftOpened}>
            {session.purpose !== null && <p>{session.purpose}</p>}
            <StepList steps={session.steps} sport={session.sport} />
          </div>
        </>
      )}
    </li>
  )
}

/** Where a rule is broken, before its sentence, as Planning says it. */
function whereOf({ day, start }: SessionsDraftWarning): string {
  if (day === null) return ''
  return start === null
    ? `${formatWeekdayAndDay(day)}: `
    : `${formatWeekdayAndDay(day)}, ${start}: `
}

/** The rules the week would break: where, then the server's sentence, one line a rule. */
function Warnings({ warnings }: { warnings: SessionsDraftWarning[] }) {
  const headingId = useId()
  return (
    <>
      <h4 id={headingId}>{RULES_HEADING}</h4>
      <ul aria-labelledby={headingId} className={styles.draftList}>
        {warnings.map((one, index) => (
          <li key={index}>
            {whereOf(one)}
            {one.sentence}
          </li>
        ))}
      </ul>
    </>
  )
}
