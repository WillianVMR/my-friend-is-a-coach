import { useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { Link } from 'react-router'
import { applySessionsDraft } from '../../api/coach'
import { explain } from '../../api/explain'
import type { SessionsDraftSession, ShownSessionsDraft } from '../../api/types'
import {
  formatDayOfWeek,
  formatDuration,
  formatHours,
  formatNumber,
} from '../../format'
import { plannedSessionWords } from '../../pages/calendar/plannedSessionWords'
import { sharedCalendarWords } from '../../pages/calendar/sharedCalendarWords'
import { StepList } from '../../pages/calendar/Steps'
import { summaryWords } from '../../pages/calendar/summaryWords'
import {
  brickInLineWords,
  planSportWords,
} from '../../pages/planning/planWords'
import {
  sessionMarkWords,
  sessionSportWords,
} from '../../pages/planning/sessionWords'
import { weekFigureWords, weekWords } from '../../pages/planning/weekWords'
import { useWords } from '../../words/useLanguage'
import { frameWords } from '../frameWords'
import { byDay } from './byDay'
import styles from './coach.module.css'
import { DraftWarnings } from './DraftWarnings'
import {
  draftButtonWords,
  draftHeadingWords,
  draftStandingWords,
  draftWords,
} from './draftWords'

type State =
  { phase: 'idle' } | { phase: 'sending' } | { phase: 'failed'; error: unknown }

/** What a draft of sessions says of itself once it is no longer offered, by the name of its words. */
const SESSIONS_DRAFT_SAYS = {
  used: 'sessionsUsed',
  replaced: 'replaced',
  past: 'weekChanged',
} as const

/**
 * A draft of a week's sessions by the coach (step C4 of the coach), under the
 * reply of its turn, drawn from the conversation as stored: the coach's
 * reason, the sessions it takes away, the week as it would stand with each
 * session the coach wrote open to its purpose and steps, the week's sums, the
 * rules it would break, and what can be done with it now.
 *
 * Where it stands is the server's, worked out at each read (`standing`), and
 * so is whether its week has started (`under_way`), which an offered draft
 * says under its heading: this card judges nothing, and every number is the
 * server's, formatted. "Use this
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
  const words = useWords(draftWords)
  const headings = useWords(draftHeadingWords)
  const standings = useWords(draftStandingWords)
  const buttons = useWords(draftButtonWords)
  const { seeIt } = useWords(summaryWords)
  const { planning } = useWords(frameWords)
  const ofTheWeek = useWords(weekWords)
  const headingId = useId()
  const removedId = useId()
  const client = useQueryClient()
  const [state, setState] = useState<State>({ phase: 'idle' })

  // The refusal of the last press, in words, said once: left out when it is
  // the very sentence the card now says of where the draft stands, and said
  // in its place when it begins with it (a week changed since the draft).
  const standingSays =
    draft.standing === 'offered'
      ? null
      : standings[SESSIONS_DRAFT_SAYS[draft.standing]]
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
      <h3 id={headingId}>
        {headings.sessions(draft.week_start, draft.week_end)}
      </h3>
      {/* The server says whether the week has started; the card only says so. */}
      {draft.under_way && draft.standing === 'offered' && (
        <p>{standings.underWay}</p>
      )}
      <p>
        <span className={styles.draftName}>
          {ofTheWeek.briefLine(ofTheWeek.why)}
        </span>{' '}
        {draft.why}
      </p>
      {draft.removed.length > 0 && (
        <>
          <p id={removedId} className={styles.draftName}>
            {words.takesAway}
          </p>
          <ul aria-labelledby={removedId} className={styles.draftList}>
            {draft.removed.map((one) => (
              <li key={one.id}>
                {words.takenAway(formatDayOfWeek(one.day), one.title)}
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
          {state.phase === 'sending' ? buttons.using : buttons.use}
        </button>
      )}
      {saysStanding && <p>{standingSays}</p>}
      {draft.standing === 'used' && (
        <p>
          <Link to="/planning" onClick={onLeave}>
            {seeIt(planning)}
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
  const words = useWords(draftWords)
  const names = useWords(weekFigureWords)
  const ofTheWeek = useWords(weekWords)
  const { plannedLoad } = useWords(plannedSessionWords)
  const sports = useWords(planSportWords)
  const headingId = useId()
  // A week of the bike alone says no sport beside its sessions, as Planning's.
  const sayTheSport = draft.by_sport.some((one) => one.sport !== 'bike')
  const figures = [
    {
      code: 'target',
      name: names.targetLoad,
      value: formatNumber(draft.target_load),
    },
    { code: 'load', name: plannedLoad, value: formatNumber(draft.load) },
    {
      code: 'time',
      name: names.time,
      value: formatHours(draft.planned_seconds),
    },
  ]
  return (
    <section aria-labelledby={headingId}>
      <h4 id={headingId}>{words.weekItMakes}</h4>
      <div role="group" aria-label={ofTheWeek.inNumbers}>
        <dl className={styles.draftFigures}>
          {figures.map(({ code, name, value }) => (
            <div key={code}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
      {draft.by_sport.length > 1 && (
        <div role="group" aria-label={ofTheWeek.bySport}>
          <dl className={styles.draftFigures}>
            {draft.by_sport.map((one) => (
              <div key={one.sport}>
                <dt>{sports[one.sport]}</dt>
                <dd>
                  {words.timeAndLoad(
                    formatHours(one.planned_seconds),
                    formatNumber(one.load),
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      <ol aria-label={ofTheWeek.days} className={styles.draftDays}>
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
      <DraftWarnings warnings={draft.warnings} />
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
  const words = useWords(draftWords)
  const sports = useWords(sessionSportWords)
  const bricks = useWords(brickInLineWords)
  const shared = useWords(sharedCalendarWords)
  const marks = useWords(sessionMarkWords)
  const openedId = useId()
  const [open, setOpen] = useState(false)
  return (
    <li>
      <p className={styles.draftTitle}>{session.title}</p>
      <p className={styles.draftNumbers}>
        {sayTheSport && <span>{sports[session.sport]}</span>}
        {session.brick_kind !== null &&
          session.brick_leg !== null &&
          session.brick_legs !== null && (
            <span>
              {words.brickLeg(
                bricks[session.brick_kind],
                session.brick_leg,
                session.brick_legs,
              )}
            </span>
          )}
        <span>{session.start}</span>
        <span>{formatDuration(session.length_seconds)}</span>
        <span>{shared.load(formatNumber(session.load))}</span>
      </p>
      {(session.key || session.written) && (
        <p className={styles.draftMarks}>
          {session.key && <span>{shared.keySession}</span>}
          {session.written && <span>{marks.written}</span>}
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
            {words.purposeAndSteps(session.title)}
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
